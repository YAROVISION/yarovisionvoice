"""Unit tests for backend.services.delivery_package."""
from __future__ import annotations

import contextlib
import hashlib
import json
import sqlite3
import zipfile

import pytest

from schemas.delivery_package import DeliveryPackageRequest
from services import delivery_package as svc
from services import project_preflight


@pytest.fixture()
def delivery_env(tmp_path, monkeypatch):
    outputs_dir = tmp_path / "outputs"
    voices_dir = tmp_path / "voices"
    dub_dir = tmp_path / "dub"
    data_dir = tmp_path / "data"
    for folder in (outputs_dir, voices_dir, dub_dir, data_dir):
        folder.mkdir(parents=True, exist_ok=True)

    db_path = tmp_path / "delivery_test.sqlite3"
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

    @contextlib.contextmanager
    def _fake_db_conn():
        yield conn

    for mod in (svc, project_preflight):
        monkeypatch.setattr(mod, "OUTPUTS_DIR", outputs_dir)
        monkeypatch.setattr(mod, "DATA_DIR", data_dir)
        monkeypatch.setattr(mod, "DUB_DIR", dub_dir)
        monkeypatch.setattr(mod, "VOICES_DIR", voices_dir)
        monkeypatch.setattr(mod, "db_conn", _fake_db_conn)

    try:
        yield outputs_dir
    finally:
        conn.close()


def test_build_delivery_package_with_audio_subtitles_and_notes(delivery_env):
    audio_file = delivery_env / "chapter_one.wav"
    audio_bytes = b"RIFF" + b"\x00" * 100
    audio_file.write_bytes(audio_bytes)

    request = DeliveryPackageRequest(
        kind="audiobook",
        project_name="My Demo Book",
        snapshot={
            "title": "My Demo Book",
            "script": "Hello world\nSecond line",
            "output": "chapter_one.wav",
            "chapters": [{"id": "c1", "title": "Chapter 1", "text": "Hello world"}],
            "segments": [
                {"id": "1", "start": 0.0, "end": 2.5, "text": "Hello world"},
                {"id": "2", "start": 2.5, "end": 5.0, "text": "Second line"},
            ],
        },
        include_audio=True,
        subtitle_formats=["srt", "vtt"],
        include_notes=True,
        notes="Delivered for client review.",
        run_preflight=True,
    )

    result = svc.build_delivery_package(request)
    assert result.filename.endswith(".zip")
    assert result.manifest.format == "yarovision.delivery"
    assert result.manifest.project_name == "My Demo Book"

    zip_path, dl_name = svc.resolve_delivery_package_file(result.package_id)
    assert dl_name == result.filename
    assert zip_path.is_file()

    with zipfile.ZipFile(zip_path, "r") as zf:
        names = set(zf.namelist())
        assert "manifest.json" in names
        assert "NOTES.md" in names
        assert "audio/chapter_one.wav" in names
        assert "subtitles/my_demo_book.srt" in names
        assert "subtitles/my_demo_book.vtt" in names

        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        assert manifest["format"] == "yarovision.delivery"
        entries = {item["archive_path"]: item for item in manifest["files"]}
        assert entries["audio/chapter_one.wav"]["sha256"] == hashlib.sha256(audio_bytes).hexdigest()

        srt_text = zf.read("subtitles/my_demo_book.srt").decode("utf-8")
        assert "00:00:00,000 --> 00:00:02,500" in srt_text
        assert "Hello world" in srt_text

        vtt_text = zf.read("subtitles/my_demo_book.vtt").decode("utf-8")
        assert vtt_text.startswith("WEBVTT")
        assert "00:00:00.000 --> 00:00:02.500" in vtt_text

        notes_text = zf.read("NOTES.md").decode("utf-8")
        assert "Delivered for client review." in notes_text

    listed = svc.list_delivery_packages()
    assert any(item.package_id == result.package_id for item in listed)


def test_build_delivery_package_blocks_on_preflight_error(delivery_env):
    request = DeliveryPackageRequest(
        kind="audiobook",
        project_name="Broken Book",
        snapshot={
            "title": "Broken Book",
            "output": "../outside_secret.wav",
        },
        run_preflight=True,
    )

    with pytest.raises(svc.DeliveryPreflightBlockedError) as exc_info:
        svc.build_delivery_package(request)
    assert exc_info.value.report.summary.blocking is True


def test_build_delivery_package_ignores_unsafe_path_when_preflight_skipped(delivery_env, tmp_path):
    secret_file = tmp_path / "secret.wav"
    secret_file.write_bytes(b"SECRET")

    request = DeliveryPackageRequest(
        kind="audiobook",
        project_name="Unsafe Path",
        snapshot={"output": "../secret.wav"},
        include_audio=True,
        subtitle_formats=[],
        include_notes=False,
        run_preflight=False,
    )

    with pytest.raises(svc.DeliveryEmptyPackageError):
        svc.build_delivery_package(request)
