"""API router tests for GET /projects/{id}/preflight and POST /projects/preflight."""
from __future__ import annotations

import contextlib
import sqlite3
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.routers import projects
from services import project_preflight


@pytest.fixture()
def preflight_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    outputs_dir = tmp_path / "outputs"
    voices_dir = tmp_path / "voices"
    dub_dir = tmp_path / "dub"
    data_dir = tmp_path / "data"
    for folder in (outputs_dir, voices_dir, dub_dir, data_dir):
        folder.mkdir(parents=True, exist_ok=True)

    db_path = tmp_path / "router_test.sqlite3"
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE voice_profiles (
            id TEXT PRIMARY KEY,
            name TEXT,
            ref_audio_path TEXT,
            locked_audio_path TEXT
        );
        CREATE TABLE studio_projects (
            id TEXT PRIMARY KEY,
            name TEXT,
            video_path TEXT,
            audio_path TEXT,
            duration REAL,
            state_json TEXT,
            created_at REAL,
            updated_at REAL
        );
        """
    )
    video_file = tmp_path / "input.mp4"
    video_file.write_bytes(b"video-bytes")
    ref_file = voices_dir / "v1.wav"
    ref_file.write_bytes(b"RIFF" + b"\x00" * 100)
    conn.execute(
        "INSERT INTO voice_profiles (id, name, ref_audio_path, locked_audio_path) VALUES (?,?,?,?)",
        ("v1", "Narrator", "v1.wav", None),
    )
    conn.execute(
        "INSERT INTO studio_projects (id, name, video_path, audio_path, duration, state_json, created_at, updated_at) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (
            "dub-1",
            "Sample Project",
            str(video_file),
            None,
            12.0,
            '{"dubLangCode": "uk", "dubSegments": [{"id": "s1", "start": 0, "end": 1, "text_original": "Hi", "translations": {"uk": "Привіт"}, "profile_id": "v1"}]}',
            1.0,
            1.0,
        ),
    )
    conn.commit()
    conn.close()

    @contextlib.contextmanager
    def _fake_db():
        c = sqlite3.connect(str(db_path))
        c.row_factory = sqlite3.Row
        try:
            yield c
            c.commit()
        finally:
            c.close()

    monkeypatch.setattr(project_preflight, "OUTPUTS_DIR", str(outputs_dir))
    monkeypatch.setattr(project_preflight, "VOICES_DIR", str(voices_dir))
    monkeypatch.setattr(project_preflight, "DUB_DIR", str(dub_dir))
    monkeypatch.setattr(project_preflight, "DATA_DIR", str(data_dir))
    monkeypatch.setattr(project_preflight, "db_conn", _fake_db)
    monkeypatch.setattr(projects, "db_conn", _fake_db)

    from services import dub_pipeline

    monkeypatch.setattr(dub_pipeline, "get_job", lambda _jid: None)
    monkeypatch.setattr(dub_pipeline, "has_active_procs", lambda _jid: False)

    app = FastAPI()
    app.include_router(projects.router)
    app.dependency_overrides[projects.require_consumer_reads_admin_writes] = lambda: None
    return TestClient(app), tmp_path


def test_get_stored_project_preflight_ok_and_404(preflight_client):
    client, _tmp = preflight_client

    ok_res = client.get("/projects/dub-1/preflight")
    assert ok_res.status_code == 200
    body = ok_res.json()
    assert body["project_id"] == "dub-1"
    assert body["project_kind"] == "dub"
    assert body["summary"]["ok"] is True
    assert body["summary"]["blocking"] is False

    missing_res = client.get("/projects/nonexistent/preflight")
    assert missing_res.status_code == 404


def test_post_preflight_prevents_path_existence_oracle(preflight_client):
    client, tmp_path = preflight_client
    secret_file = tmp_path / "host_secret.wav"
    secret_file.write_bytes(b"RIFF" + b"\x00" * 100)

    # Untrusted client absolute path in snapshot must NEVER probe existence on host FS
    res_existing = client.post(
        "/projects/preflight",
        json={
            "kind": "stories",
            "project_name": "OracleTest",
            "snapshot": {
                "voice": "v1",
                "output": str(secret_file),
                "lines": [{"id": "l1", "text": "Hello", "profileId": "v1"}],
            },
        },
    )
    res_absent = client.post(
        "/projects/preflight",
        json={
            "kind": "stories",
            "project_name": "OracleTest",
            "snapshot": {
                "voice": "v1",
                "output": str(tmp_path / "does_not_exist.wav"),
                "lines": [{"id": "l1", "text": "Hello", "profileId": "v1"}],
            },
        },
    )
    assert res_existing.status_code == 200
    assert res_absent.status_code == 200
    assert [i["code"] for i in res_existing.json()["issues"]] == ["unsafe_asset_path"]
    assert [i["code"] for i in res_absent.json()["issues"]] == ["unsafe_asset_path"]
    assert str(tmp_path) not in res_existing.text
    assert str(tmp_path) not in res_absent.text


def test_post_preflight_validates_payload_kind(preflight_client):
    client, _tmp = preflight_client
    bad = client.post("/projects/preflight", json={"kind": "invalid", "snapshot": {}})
    assert bad.status_code == 422
