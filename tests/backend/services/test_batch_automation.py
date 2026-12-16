"""Unit tests for backend.services.batch_automation."""
from __future__ import annotations

import pytest

from schemas.batch_automation import BatchPresetCreate, BatchRunReportRequest
from services import batch_automation as svc


def test_resolve_output_filename_template_and_deduplication():
    used: set[str] = set()
    first = svc.resolve_output_filename(
        "{project}_{speaker}_{index}",
        project="My Project",
        speaker="Narrator",
        lang="uk",
        index=1,
        ext=".mp4",
        used=used,
    )
    second = svc.resolve_output_filename(
        "{project}_{speaker}_{index}",
        project="My Project",
        speaker="Narrator",
        lang="uk",
        index=1,
        ext=".mp4",
        used=used,
    )
    assert first == "My_Project_Narrator_001.mp4"
    assert second == "My_Project_Narrator_001_2.mp4"


def test_resolve_output_filename_handles_unknown_tokens_and_traversal():
    name = svc.resolve_output_filename(
        "../../{unknown}_{stem}_{lang}",
        stem="clip",
        lang="en",
    )
    assert "/" not in name
    assert ".." not in name
    assert name == "clip_en.mp4"


def test_presets_crud(tmp_path, monkeypatch):
    monkeypatch.setattr(svc, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(svc, "OUTPUTS_DIR", tmp_path / "outputs")

    created = svc.save_preset(
        BatchPresetCreate(
            name="YouTube UK",
            project_name="yt_uk",
            target_langs=["uk"],
            voice_id="v1",
            naming_template="{project}_{lang}_{index}",
        )
    )
    assert created.name == "YouTube UK"
    assert any(p.id == created.id for p in svc.list_presets())
    assert svc.get_preset(created.id) is not None
    assert svc.delete_preset(created.id) is True
    assert svc.delete_preset(created.id) is False


def test_build_batch_report_escapes_csv_and_html(tmp_path, monkeypatch):
    monkeypatch.setattr(svc, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(svc, "OUTPUTS_DIR", tmp_path / "outputs")
    monkeypatch.setattr(
        svc,
        "_load_server_batch_jobs",
        lambda _ids: [
            {
                "id": "job-1",
                "filename": "=cmd|<script>alert(1)</script>.mp4",
                "status": "failed",
                "langs": ["uk"],
                "voice_id": "v1",
                "started_at": 10.0,
                "finished_at": 14.5,
                "error": "=HYPERLINK(\"http://evil\") & <b>boom</b>",
            }
        ],
    )

    report = svc.build_batch_report(
        BatchRunReportRequest(
            project_name="QA <Run>",
            naming_template="{project}_{speaker}_{index}",
        )
    )
    assert report.summary.total == 1
    assert report.summary.failed == 1
    assert report.summary.total_duration_s == 4.5

    csv_path, _, _ = svc.resolve_report_file(report.report_id, "csv")
    csv_text = csv_path.read_text(encoding="utf-8")
    assert "'=HYPERLINK" in csv_text

    html_path, _, _ = svc.resolve_report_file(report.report_id, "html")
    html_text = html_path.read_text(encoding="utf-8")
    assert "<script>" not in html_text
    assert "&lt;b&gt;boom&lt;/b&gt;" in html_text

    with pytest.raises(svc.BatchAutomationNotFoundError):
        svc.resolve_report_file("not-a-uuid", "json")
