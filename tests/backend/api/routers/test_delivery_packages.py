"""API tests for /delivery-packages endpoints."""
from __future__ import annotations

import contextlib
import sqlite3
import zipfile

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from api.routers import delivery_packages as router_mod
from services import delivery_package as svc
from services import project_preflight


@pytest.fixture()
def delivery_client(tmp_path, monkeypatch):
    outputs_dir = tmp_path / "outputs"
    voices_dir = tmp_path / "voices"
    dub_dir = tmp_path / "dub"
    data_dir = tmp_path / "data"
    for folder in (outputs_dir, voices_dir, dub_dir, data_dir):
        folder.mkdir(parents=True, exist_ok=True)

    db_path = tmp_path / "router_test.sqlite3"
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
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

    @contextlib.contextmanager
    def _fake_db_conn():
        yield conn

    for mod in (svc, project_preflight):
        monkeypatch.setattr(mod, "OUTPUTS_DIR", outputs_dir)
        monkeypatch.setattr(mod, "DATA_DIR", data_dir)
        monkeypatch.setattr(mod, "DUB_DIR", dub_dir)
        monkeypatch.setattr(mod, "VOICES_DIR", voices_dir)
        monkeypatch.setattr(mod, "db_conn", _fake_db_conn)

    app = FastAPI()
    app.include_router(router_mod.router)
    client = TestClient(app, client=("127.0.0.1", 50000))
    try:
        yield client, outputs_dir
    finally:
        conn.close()


def test_delivery_packages_create_list_download(delivery_client, tmp_path):
    client, outputs_dir = delivery_client
    wav = outputs_dir / "final.wav"
    wav.write_bytes(b"RIFF" + b"\x00" * 64)

    resp = client.post(
        "/delivery-packages",
        json={
            "kind": "audiobook",
            "project_name": "Client Delivery",
            "snapshot": {
                "title": "Client Delivery",
                "script": "Line one",
                "output": "final.wav",
                "chapters": [{"id": "c1", "title": "Chapter 1", "text": "Line one"}],
                "segments": [{"id": "1", "start": 0.0, "end": 1.5, "text": "Line one"}],
            },
            "notes": "Ready for QA",
        },
    )
    assert resp.status_code == 200, resp.text
    payload = resp.json()
    pkg_id = payload["package_id"]

    listed = client.get("/delivery-packages")
    assert listed.status_code == 200
    assert any(item["package_id"] == pkg_id for item in listed.json())

    download = client.get(payload["download_url"])
    assert download.status_code == 200
    assert download.headers["content-type"] == "application/zip"

    archive_path = tmp_path / "downloaded.zip"
    archive_path.write_bytes(download.content)
    with zipfile.ZipFile(archive_path, "r") as zf:
        assert "audio/final.wav" in zf.namelist()
        assert "NOTES.md" in zf.namelist()
        assert "manifest.json" in zf.namelist()


def test_delivery_package_returns_409_when_preflight_blocks(delivery_client):
    client, _ = delivery_client
    resp = client.post(
        "/delivery-packages",
        json={
            "kind": "audiobook",
            "project_name": "Blocked",
            "snapshot": {"output": "../bad.wav"},
            "run_preflight": True,
        },
    )
    assert resp.status_code == 409
    assert resp.json()["detail"]["preflight"]["summary"]["blocking"] is True


def test_delivery_package_download_not_found(delivery_client):
    client, _ = delivery_client
    resp = client.get("/delivery-packages/not-a-valid-uuid/download")
    assert resp.status_code == 404
