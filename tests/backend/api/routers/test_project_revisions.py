"""API tests for /projects/{project_id}/revisions endpoints."""
from __future__ import annotations

import contextlib
import json
import sqlite3

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from api.routers import project_revisions as router_mod
from services import project_revisions as svc


@pytest.fixture()
def revisions_client(tmp_path, monkeypatch):
    outputs_dir = tmp_path / "outputs"
    dub_dir = tmp_path / "dub"
    data_dir = tmp_path / "data"
    for folder in (outputs_dir, dub_dir, data_dir):
        folder.mkdir(parents=True, exist_ok=True)

    db_path = tmp_path / "revisions_router.sqlite3"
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
    conn.execute(
        "INSERT INTO studio_projects (id, name, state_json, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?)",
        ("dub-1", "Demo", json.dumps({"dubLangCode": "uk", "dubSegments": []}), 100.0, 100.0),
    )
    conn.commit()

    @contextlib.contextmanager
    def _fake_db_conn():
        yield conn

    monkeypatch.setattr(svc, "OUTPUTS_DIR", outputs_dir)
    monkeypatch.setattr(svc, "DUB_DIR", dub_dir)
    monkeypatch.setattr(svc, "DATA_DIR", data_dir)
    monkeypatch.setattr(svc, "db_conn", _fake_db_conn)

    app = FastAPI()
    app.include_router(router_mod.router)
    client = TestClient(app, client=("127.0.0.1", 50000))
    try:
        yield client
    finally:
        conn.close()


def test_revisions_api_lifecycle(revisions_client):
    r1 = revisions_client.post(
        "/projects/dub-1/revisions",
        json={"kind": "dub", "label": "v1", "note": "First"},
    )
    assert r1.status_code == 200, r1.text
    rev1_id = r1.json()["id"]

    r2 = revisions_client.post(
        "/projects/dub-1/revisions",
        json={
            "kind": "dub",
            "label": "v2",
            "snapshot": {"dubLangCode": "es", "dubSegments": [{"id": "s1", "text": "Hola"}]},
        },
    )
    assert r2.status_code == 200, r2.text
    rev2_id = r2.json()["id"]

    listed = revisions_client.get("/projects/dub-1/revisions")
    assert listed.status_code == 200
    assert len(listed.json()) == 2

    diff = revisions_client.get(
        f"/projects/dub-1/revisions/compare?from_id={rev1_id}&to_id={rev2_id}"
    )
    assert diff.status_code == 200
    assert "dubLangCode" in diff.json()["metadata_changes"]
    assert len(diff.json()["segment_changes"]) == 1

    restored = revisions_client.post(f"/projects/dub-1/revisions/{rev1_id}/restore")
    assert restored.status_code == 200
    assert restored.json()["restored_revision"]["id"] == rev1_id
    assert restored.json()["backup_revision"]["source"] == "auto_before_restore"

    deleted = revisions_client.delete(f"/projects/dub-1/revisions/{rev2_id}")
    assert deleted.status_code == 200
    assert revisions_client.get(f"/projects/dub-1/revisions/{rev2_id}").status_code == 404
