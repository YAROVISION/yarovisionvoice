"""Unit tests for the offline Project Preflight validation service."""
from __future__ import annotations

import contextlib
import sqlite3
from pathlib import Path

import pytest

from schemas.preflight import PreflightRequest
from services import project_preflight


@pytest.fixture()
def preflight_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    outputs_dir = tmp_path / "outputs"
    voices_dir = tmp_path / "voices"
    dub_dir = tmp_path / "dub"
    data_dir = tmp_path / "data"
    for folder in (outputs_dir, voices_dir, dub_dir, data_dir):
        folder.mkdir(parents=True, exist_ok=True)

    db_path = tmp_path / "test.sqlite3"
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
    valid_ref = voices_dir / "v1.wav"
    valid_ref.write_bytes(b"RIFF" + b"\x00" * 120)
    conn.execute(
        "INSERT INTO voice_profiles (id, name, ref_audio_path, locked_audio_path) VALUES (?,?,?,?)",
        ("v1", "Alice", "v1.wav", None),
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

    from api.routers import batch as batch_router
    from services import dub_pipeline

    monkeypatch.setattr(batch_router, "_jobs", {})
    monkeypatch.setattr(batch_router, "_batch_root", lambda: str(data_dir / "batch"))
    monkeypatch.setattr(dub_pipeline, "get_job", lambda _jid: None)
    monkeypatch.setattr(dub_pipeline, "has_active_procs", lambda _jid: False)

    return {
        "tmp_path": tmp_path,
        "outputs": outputs_dir,
        "voices": voices_dir,
        "dub": dub_dir,
        "data": data_dir,
        "db_conn": _fake_db,
    }


def _codes(report) -> list[str]:
    return [issue.code for issue in report.issues]


def test_clean_snapshots_return_ok(preflight_env):
    dub_report = project_preflight.preflight_snapshot(
        PreflightRequest(
            kind="dub",
            project_name="Demo Dub",
            snapshot={
                "tracks": ["uk"],
                "dubLangCode": "uk",
                "subtitleOnly": True,
                "segments": [
                    {
                        "id": "s1",
                        "start": 0.0,
                        "end": 2.0,
                        "text_original": "Hello",
                        "text": "Привіт",
                        "profile_id": "v1",
                    }
                ],
            },
        )
    )
    assert dub_report.summary.ok is True
    assert dub_report.summary.blocking is False
    assert dub_report.issues == []

    out_wav = preflight_env["outputs"] / "story.wav"
    out_wav.write_bytes(b"RIFF" + b"\x00" * 128)
    story_report = project_preflight.preflight_snapshot(
        PreflightRequest(
            kind="stories",
            project_name="Clean Story",
            snapshot={
                "voice": "v1",
                "output": "story.wav",
                "outputScript": "First spoken line.",
                "lines": [{"id": "l1", "text": "First spoken line.", "profileId": "v1"}],
            },
        )
    )
    assert story_report.summary.ok is True
    assert story_report.issues == []


def test_files_checks_and_path_containment(preflight_env, tmp_path: Path):
    outside_secret = tmp_path / "secret.wav"
    outside_secret.write_bytes(b"RIFF" + b"\x00" * 100)

    report = project_preflight.preflight_snapshot(
        PreflightRequest(
            kind="stories",
            project_name="PathEscape",
            snapshot={
                "voice": "v1",
                "output": "../secret.wav",
                "lines": [{"id": "l1", "text": "Line", "profileId": "v1"}],
            },
        )
    )
    assert "unsafe_asset_path" in _codes(report)
    assert str(tmp_path) not in report.model_dump_json()

    empty_wav = preflight_env["outputs"] / "empty.wav"
    empty_wav.write_bytes(b"")
    empty_report = project_preflight.preflight_snapshot(
        PreflightRequest(
            kind="audiobook",
            project_name="EmptyBook",
            snapshot={"voice": "v1", "output": "empty.wav", "script": "Chapter text"},
        )
    )
    assert "empty_audio_file" in _codes(empty_report)
    assert empty_report.summary.blocking is True


def test_dub_segment_files_jobs_voices_captions_and_naming(preflight_env):
    job_dir = preflight_env["dub"] / "job-1"
    job_dir.mkdir(parents=True, exist_ok=True)
    # Segment s1 has an existing valid WAV, s2 is missing WAV & translation & voice
    (job_dir / "seg_uk_s1.wav").write_bytes(b"RIFF" + b"\x00" * 120)

    report = project_preflight.preflight_snapshot(
        PreflightRequest(
            kind="dub",
            project_name="CON",
            snapshot={
                "jobId": "job-1",
                "tracks": ["uk"],
                "dubLangCode": "uk",
                "phase": "generating",
                "staleSegmentIds": ["s1"],
                "lastGenerationError": {"code": "err", "reason": "fail", "language": "uk", "revision": "1"},
                "cuePlaybackByLang": {"uk": {"s1": {"duration": 5.0}}},
                "segments": [
                    {
                        "id": "s1",
                        "start": 0.0,
                        "end": 1.0,
                        "text_original": "One",
                        "translations": {"uk": "Один"},
                        "profile_id": "v1",
                    },
                    {
                        "id": "s2",
                        "start": 0.5,
                        "end": 2.0,
                        "text_original": "Two",
                        "translations": {"uk": "   "},
                        "profile_id": "missing-profile",
                    },
                ],
            },
        )
    )
    codes = set(_codes(report))
    assert {
        "unsafe_output_name",
        "failed_job",
        "active_job_in_progress",
        "stale_segment_audio",
        "missing_segment_audio",
        "missing_voice_profile",
        "empty_translation",
        "caption_overlap",
        "dub_timing_overflow",
    }.issubset(codes)
    assert report.summary.blocking is True


def test_unassigned_speaker_and_duplicate_chapters(preflight_env):
    report = project_preflight.preflight_snapshot(
        PreflightRequest(
            kind="audiobook",
            project_name="Book",
            snapshot={
                "script": "# Intro\n[Alice]: Hello world.\n# Intro\n[Bob]: Bye.",
                "voiceCast": {"Alice": "v1"},
            },
        )
    )
    codes = set(_codes(report))
    assert "duplicate_output_name" in codes
    assert "unassigned_speaker" in codes


def test_stored_dub_project_checks_trusted_source_media(preflight_env, tmp_path: Path):
    missing_video = tmp_path / "missing_source.mp4"
    with preflight_env["db_conn"]() as conn:
        conn.execute(
            "INSERT INTO studio_projects (id, name, video_path, audio_path, duration, state_json, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (
                "proj-1",
                "Stored Dub",
                str(missing_video),
                None,
                10.0,
                '{"dubLangCode": "uk", "dubSegments": [{"id": "s1", "start": 0, "end": 1, "text_original": "Hi", "translations": {"uk": "Привіт"}}]}',
                1.0,
                1.0,
            ),
        )

    assert project_preflight.preflight_stored_dub_project("unknown") is None
    report = project_preflight.preflight_stored_dub_project("proj-1")
    assert report is not None
    assert "missing_source_media" in _codes(report)
    # Absolute parent directory must never leak into the serialized report
    assert str(tmp_path) not in report.model_dump_json()


def test_batch_checks_failed_jobs_missing_media_and_collisions(preflight_env, tmp_path: Path):
    from api.routers import batch as batch_router

    missing_input = tmp_path / "absent.mp4"
    batch_router._jobs["b1"] = {
        "id": "b1",
        "filename": "clip.mp4",
        "video_path": str(missing_input),
        "status": "failed",
        "langs": ["uk"],
    }
    report = project_preflight.preflight_snapshot(
        PreflightRequest(
            kind="batch",
            project_name="Batch",
            snapshot={
                "job_ids": ["b1"],
                "staged_files": ["clip.mp4", "bad:file?.mp4"],
                "target_langs": ["uk"],
            },
        )
    )
    codes = set(_codes(report))
    assert "failed_job" in codes
    assert "missing_source_media" in codes
    assert "duplicate_output_name" in codes
    assert "unsafe_output_name" in codes
    assert str(tmp_path) not in report.model_dump_json()
