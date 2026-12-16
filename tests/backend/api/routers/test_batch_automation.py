"""API tests for /batch/presets and /batch/reports endpoints."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from api.routers import batch_automation as router_mod
from services import batch_automation as svc


@pytest.fixture()
def batch_client(tmp_path, monkeypatch):
    monkeypatch.setattr(svc, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(svc, "OUTPUTS_DIR", tmp_path / "outputs")
    monkeypatch.setattr(
        svc,
        "_load_server_batch_jobs",
        lambda _ids: [
            {
                "id": "job-1",
                "filename": "intro.mp4",
                "status": "done",
                "langs": ["uk"],
                "voice_id": "v1",
                "started_at": 100.0,
                "finished_at": 112.0,
            }
        ],
    )

    app = FastAPI()
    app.include_router(router_mod.router)
    return TestClient(app, client=("127.0.0.1", 50000))


def test_presets_api_lifecycle(batch_client):
    resp = batch_client.post(
        "/batch/presets",
        json={
            "name": "Podcast Dub",
            "project_name": "pod",
            "target_langs": ["uk", "es"],
            "naming_template": "{project}_{lang}_{index}",
        },
    )
    assert resp.status_code == 200, resp.text
    preset_id = resp.json()["id"]

    listed = batch_client.get("/batch/presets")
    assert listed.status_code == 200
    assert any(item["id"] == preset_id for item in listed.json())

    deleted = batch_client.delete(f"/batch/presets/{preset_id}")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True

    missing = batch_client.delete(f"/batch/presets/{preset_id}")
    assert missing.status_code == 404


def test_reports_api_create_list_and_download(batch_client):
    resp = batch_client.post(
        "/batch/reports",
        json={"project_name": "Demo Batch", "naming_template": "{project}_{speaker}_{index}"},
    )
    assert resp.status_code == 200, resp.text
    report = resp.json()
    assert report["summary"]["done"] == 1

    listed = batch_client.get("/batch/reports")
    assert listed.status_code == 200
    assert any(item["report_id"] == report["report_id"] for item in listed.json())

    for fmt in ("json", "csv", "html"):
        dl = batch_client.get(report["download_urls"][fmt])
        assert dl.status_code == 200
        assert len(dl.content) > 0
