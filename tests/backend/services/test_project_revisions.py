"""Unit tests for backend.services.project_revisions."""
from __future__ import annotations

import contextlib
import json
import sqlite3

import pytest

from schemas.revisions import ProjectRevisionCreate
from services import project_revisions as svc


@pytest.fixture()
def revisions_env(tmp_path, monkeypatch):
    outputs_dir = tmp_path / "outputs"
    dub_dir = tmp_path / "dub"
    data_dir = tmp_path / "data"
    for folder in (outputs_dir, dub_dir, data_dir):
        folder.mkdir(parents=True, exist_ok=True)

    db_path = tmp_path / "revisions_test.sqlite3"
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE studio_projects (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            video_path TEXT,
            audio_path TEXT,
            duration REAL,
            state_json TEXT,
            created_at REAL,
            updated_at REAL
        );
        CREATE TABLE project_revisions (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            project_kind TEXT NOT NULL DEFAULT 'dub',
            revision_number INTEGER NOT NULL,
            label TEXT,
            note TEXT,
            source TEXT NOT NULL DEFAULT 'user',
            state_json TEXT NOT NULL,
            audio_refs_json TEXT NOT NULL DEFAULT '[]',
            created_at REAL NOT NULL
        );
        """
    )

    initial_state = {
        "dubLangCode": "uk",
        "output": "take_v1.wav",
        "dubSegments": [
            {"id": "s1", "start": 0.0, "end": 2.0, "text": "Hello", "profile_id": "v1"}
        ],
    }
    conn.execute(
        "INSERT INTO studio_projects (id, name, state_json, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?)",
        ("dub-1", "Test Dub", json.dumps(initial_state), 100.0, 100.0),
    )
    conn.commit()

    @contextlib.contextmanager
    def _fake_db_conn():
        yield conn

    monkeypatch.setattr(svc, "OUTPUTS_DIR", outputs_dir)
    monkeypatch.setattr(svc, "DUB_DIR", dub_dir)
    monkeypatch.setattr(svc, "DATA_DIR", data_dir)
    monkeypatch.setattr(svc, "db_conn", _fake_db_conn)

    try:
        yield conn, outputs_dir
    finally:
        conn.close()


def test_create_compare_and_restore_revision(revisions_env):
    conn, outputs_dir = revisions_env
    (outputs_dir / "take_v1.wav").write_bytes(b"RIFF" + b"\x00" * 64)
    (outputs_dir / "take_v2.wav").write_bytes(b"RIFF" + b"\x01" * 64)

    r1 = svc.create_revision(
        "dub-1",
        ProjectRevisionCreate(kind="dub", label="v1", note="Initial take", source="user"),
    )
    assert r1.revision_number == 1
    assert r1.audio_count == 1

    # Mutate studio_projects to v2
    v2_state = {
        "dubLangCode": "uk",
        "output": "take_v2.wav",
        "dubSegments": [
            {"id": "s1", "start": 0.0, "end": 2.0, "text": "Updated", "profile_id": "v2"},
            {"id": "s2", "start": 2.0, "end": 4.0, "text": "Added", "profile_id": "v2"},
        ],
    }
    conn.execute(
        "UPDATE studio_projects SET state_json = ?, updated_at = ? WHERE id = ?",
        (json.dumps(v2_state), 200.0, "dub-1"),
    )
    conn.commit()

    r2 = svc.create_revision(
        "dub-1",
        ProjectRevisionCreate(kind="dub", label="v2", note="Faster voice", source="agent"),
    )
    assert r2.revision_number == 2
    assert r2.source == "agent"

    diff = svc.compare_revisions("dub-1", r1.id, r2.id)
    assert "output" in diff.metadata_changes
    assert len(diff.segment_changes) == 2
    assert diff.added_audio == ["take_v2.wav"]
    assert diff.removed_audio == ["take_v1.wav"]

    restored = svc.restore_revision("dub-1", r1.id)
    assert restored.restored_revision.id == r1.id
    assert restored.backup_revision is not None
    assert restored.backup_revision.source == "auto_before_restore"
    assert restored.missing_audio == []

    row = conn.execute("SELECT state_json FROM studio_projects WHERE id = 'dub-1'").fetchone()
    current = json.loads(row["state_json"])
    assert current["output"] == "take_v1.wav"
    assert len(current["dubSegments"]) == 1

    all_revs = svc.list_revisions("dub-1")
    assert len(all_revs) == 3
    assert svc.delete_revision("dub-1", r2.id) is True
    assert svc.delete_revision("dub-1", r2.id) is False


def test_create_revision_missing_project_raises(revisions_env):
    with pytest.raises(svc.RevisionNotFoundError):
        svc.create_revision("missing-id", ProjectRevisionCreate(kind="dub"))
