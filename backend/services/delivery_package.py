"""Build client-ready Delivery ZIP packages (audio + SRT/VTT + notes + SHA-256 manifest)."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
import shutil
import threading
import time
from typing import Any
import uuid
import zipfile

from core.config import DATA_DIR, DUB_DIR, OUTPUTS_DIR, VOICES_DIR
from core.db import db_conn
from core.path_security import UnsafePath, resolve_within, safe_filename
from schemas.delivery_package import (
    DeliveryManifest,
    DeliveryPackageFileEntry,
    DeliveryPackageListItem,
    DeliveryPackageRequest,
    DeliveryPackageResponse,
)
from schemas.preflight import PreflightProjectKind, PreflightReport, PreflightRequest
from services.project_bundle import MAX_FILES, MAX_MEMBER, MAX_TOTAL, archive_path, digest
from services.project_preflight import (
    _load_server_batch_jobs,
    preflight_snapshot,
    preflight_stored_dub_project,
)
from services.srt_parser import escape_webvtt_text, format_cue_timestamp

EXPORT_RETENTION_SECONDS = 24 * 60 * 60
MAX_RETAINED_EXPORTS = 20
MAX_RETAINED_EXPORT_BYTES = 2 * MAX_TOTAL
_AUDIO_EXTS = {".wav", ".mp3", ".m4a", ".m4b", ".ogg", ".flac", ".aac", ".aiff", ".opus"}
_SUBTITLE_EXTS = {".srt", ".vtt"}
_PACKAGE_LOCK = threading.RLock()


class DeliveryPackageError(Exception):
    """Base error for delivery package creation."""


class DeliveryPackageNotFoundError(DeliveryPackageError):
    """Raised when a requested stored project or package does not exist."""


class DeliveryPreflightBlockedError(DeliveryPackageError):
    """Raised when preflight finds blocking issues before packaging."""

    def __init__(self, report: PreflightReport) -> None:
        self.report = report
        super().__init__(
            f"Preflight blocked delivery package ({report.summary.error_count} errors, "
            f"{report.summary.warning_count} warnings)"
        )


class DeliveryEmptyPackageError(DeliveryPackageError):
    """Raised when no deliverables (audio, subtitles, or notes) could be collected."""


def delivery_root() -> Path:
    """Return the root directory where retained delivery packages are stored."""
    root = (Path(OUTPUTS_DIR) / "delivery_packages").resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _slugify(name: str, fallback: str = "project") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", (name or "").strip()).strip("._-")
    return (cleaned[:64] or fallback).lower()


def _unique_archive_name(folder: str, filename: str, used: set[str]) -> str:
    safe_name = safe_filename(filename) or "artifact"
    stem = Path(safe_name).stem or "artifact"
    suffix = Path(safe_name).suffix
    candidate = archive_path(f"{folder}/{safe_name}")
    counter = 2
    while candidate in used:
        candidate = archive_path(f"{folder}/{stem}_{counter}{suffix}")
        counter += 1
    used.add(candidate)
    return candidate


def _resolve_sanctioned_file(raw_path: object, roots: tuple[Path, ...]) -> Path | None:
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None
    text = raw_path.strip()
    candidate = Path(text)
    for root in roots:
        root_resolved = Path(root).resolve()
        try:
            if candidate.is_absolute():
                resolved = resolve_within(root_resolved, str(candidate.relative_to(root_resolved)))
            else:
                resolved = resolve_within(root_resolved, text)
        except (UnsafePath, ValueError):
            continue
        if resolved.is_file() and not resolved.is_symlink():
            return resolved
    return None


def _load_stored_dub_project(project_id: str) -> dict[str, Any] | None:
    with db_conn() as conn:
        row = conn.execute(
            "SELECT id, name, video_path, audio_path, duration, state_json, updated_at "
            "FROM studio_projects WHERE id = ?",
            (project_id,),
        ).fetchone()
    if row is None:
        return None
    state: dict[str, Any] = {}
    raw_state = row["state_json"]
    if isinstance(raw_state, str) and raw_state.strip():
        try:
            parsed = json.loads(raw_state)
            if isinstance(parsed, dict):
                state = parsed
        except json.JSONDecodeError:
            state = {}
    return {
        "id": row["id"],
        "name": row["name"],
        "video_path": row["video_path"],
        "audio_path": row["audio_path"],
        "duration": row["duration"],
        "state": state,
    }


def _extract_subtitle_cues(snapshot: dict[str, Any]) -> list[tuple[float, float, str]]:
    raw_segments = snapshot.get("segments")
    if not isinstance(raw_segments, list):
        return []
    active_lang = snapshot.get("dubLangCode") or snapshot.get("targetCode")
    cues: list[tuple[float, float, str]] = []
    for seg in raw_segments:
        if not isinstance(seg, dict):
            continue
        try:
            start = float(seg.get("start"))
            end = float(seg.get("end"))
        except (TypeError, ValueError):
            continue
        if not (math.isfinite(start) and math.isfinite(end)) or end <= start or start < 0:
            continue
        text = ""
        translations = seg.get("translations")
        if isinstance(active_lang, str) and isinstance(translations, dict):
            val = translations.get(active_lang)
            if isinstance(val, str) and val.strip():
                text = val.strip()
        if not text:
            raw_text = seg.get("text")
            if isinstance(raw_text, str) and raw_text.strip():
                text = raw_text.strip()
        if text:
            cues.append((start, end, text))
    return cues


def _render_srt(cues: list[tuple[float, float, str]]) -> str:
    blocks: list[str] = []
    for idx, (start, end, text) in enumerate(cues, start=1):
        blocks.append(
            f"{idx}\n"
            f"{format_cue_timestamp(start, ',')} --> {format_cue_timestamp(end, ',')}\n"
            f"{text}\n"
        )
    return "\n".join(blocks).rstrip() + "\n"


def _render_vtt(cues: list[tuple[float, float, str]]) -> str:
    lines = ["WEBVTT", ""]
    for idx, (start, end, text) in enumerate(cues, start=1):
        lines.extend(
            [
                str(idx),
                f"{format_cue_timestamp(start, '.')} --> {format_cue_timestamp(end, '.')}",
                escape_webvtt_text(text),
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def _render_notes(
    *,
    project_name: str,
    kind: PreflightProjectKind,
    created_at: float,
    preflight_status: str,
    user_notes: str | None,
    audio_entries: list[str],
    subtitle_entries: list[str],
) -> str:
    iso_time = datetime.fromtimestamp(created_at, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    lines = [
        f"# {project_name}",
        "",
        f"- **Type:** {kind}",
        f"- **Created:** {iso_time}",
        f"- **Preflight:** {preflight_status}",
        f"- **Audio files:** {len(audio_entries)}",
        f"- **Subtitle files:** {len(subtitle_entries)}",
        "",
    ]
    if user_notes and user_notes.strip():
        lines.extend(["## Notes", "", user_notes.strip(), ""])
    if audio_entries or subtitle_entries:
        lines.extend(["## Included Deliverables", ""])
        for item in audio_entries + subtitle_entries:
            lines.append(f"- `{item}`")
        lines.append("")
    return "\n".join(lines)


def _collect_dub_artifacts(
    snapshot: dict[str, Any],
    stored: dict[str, Any] | None,
) -> tuple[list[Path], list[tuple[float, float, str]]]:
    audio_files: list[Path] = []
    seen_paths: set[Path] = set()
    roots = (Path(OUTPUTS_DIR), Path(DUB_DIR), Path(DATA_DIR), Path(VOICES_DIR))

    def add_audio(path: Path | None) -> None:
        if path and path.suffix.lower() in _AUDIO_EXTS and path not in seen_paths:
            seen_paths.add(path)
            audio_files.append(path)

    for key in ("output", "output_path", "dubbed_audio_path", "audio_path"):
        add_audio(_resolve_sanctioned_file(snapshot.get(key), roots))

    job_id = snapshot.get("dubJobId") or snapshot.get("jobId")
    if isinstance(job_id, str) and job_id.strip():
        try:
            job_dir = resolve_within(DUB_DIR, job_id.strip())
        except UnsafePath:
            job_dir = None
        if job_dir and job_dir.is_dir():
            for candidate_name in ("dubbed.wav", "mixed.wav", "output.wav", "final.wav"):
                candidate = job_dir / candidate_name
                if candidate.is_file() and not candidate.is_symlink():
                    add_audio(candidate.resolve())

    if stored and isinstance(stored.get("audio_path"), str) and stored["audio_path"].strip():
        trusted_audio = Path(stored["audio_path"].strip())
        if trusted_audio.is_file() and not trusted_audio.is_symlink():
            add_audio(trusted_audio.resolve())

    cues = _extract_subtitle_cues(snapshot)
    return audio_files, cues


def _collect_longform_artifacts(
    snapshot: dict[str, Any],
) -> tuple[list[Path], list[tuple[float, float, str]]]:
    audio_files: list[Path] = []
    seen_paths: set[Path] = set()
    roots = (Path(OUTPUTS_DIR), Path(DATA_DIR))

    def add_audio(path: Path | None) -> None:
        if path and path.suffix.lower() in _AUDIO_EXTS and path not in seen_paths:
            seen_paths.add(path)
            audio_files.append(path)

    add_audio(_resolve_sanctioned_file(snapshot.get("output"), roots))
    raw_outputs = snapshot.get("outputs")
    if isinstance(raw_outputs, list):
        for item in raw_outputs:
            add_audio(_resolve_sanctioned_file(item, roots))

    cues = _extract_subtitle_cues(snapshot)
    return audio_files, cues


def _collect_batch_artifacts(
    snapshot: dict[str, Any],
) -> tuple[list[Path], list[tuple[float, float, str]]]:
    audio_files: list[Path] = []
    seen_paths: set[Path] = set()
    roots = (Path(OUTPUTS_DIR), Path(DUB_DIR), Path(DATA_DIR))

    raw_ids = snapshot.get("job_ids")
    requested_ids = (
        [jid for jid in raw_ids if isinstance(jid, str) and jid.strip()]
        if isinstance(raw_ids, list)
        else None
    )
    for job in _load_server_batch_jobs(requested_ids):
        if str(job.get("status") or "") != "done":
            continue
        out = _resolve_sanctioned_file(job.get("output_path"), roots)
        if out and out.suffix.lower() in _AUDIO_EXTS and out not in seen_paths:
            seen_paths.add(out)
            audio_files.append(out)

    cues = _extract_subtitle_cues(snapshot)
    return audio_files, cues


def _valid_index(value: object) -> bool:
    if not isinstance(value, dict):
        return False
    created = value.get("created_at")
    return (
        isinstance(created, (int, float))
        and not isinstance(created, bool)
        and math.isfinite(created)
        and isinstance(value.get("filename"), str)
    )


def prune_delivery_packages(active_dirs: set[Path] | None = None) -> None:
    """Apply retention policy to completed delivery packages on disk."""
    active = active_dirs or set()
    with _PACKAGE_LOCK:
        root = delivery_root()
        packages: list[tuple[float, Path, int]] = []
        for directory in root.iterdir():
            if not directory.is_dir() or directory.is_symlink():
                continue
            index_path = directory / "index.json"
            if index_path.is_symlink() or not index_path.is_file():
                continue
            try:
                index = json.loads(index_path.read_text(encoding="utf-8"))
                if not _valid_index(index):
                    continue
                zip_path = resolve_within(directory, index["filename"])
                if zip_path.is_symlink() or not zip_path.is_file():
                    continue
                packages.append((float(index["created_at"]), directory, zip_path.stat().st_size))
            except (OSError, ValueError, TypeError, KeyError, UnsafePath):
                continue

        retained_bytes = 0
        retained_count = 0
        now = time.time()
        for created_at, directory, size in sorted(packages, reverse=True):
            keep = (
                now - created_at <= EXPORT_RETENTION_SECONDS
                and retained_count < MAX_RETAINED_EXPORTS
                and retained_bytes + size <= MAX_RETAINED_EXPORT_BYTES
            )
            if keep:
                retained_bytes += size
                retained_count += 1
            elif directory not in active:
                shutil.rmtree(directory, ignore_errors=True)


def list_delivery_packages() -> list[DeliveryPackageListItem]:
    """List retained delivery packages sorted newest-first."""
    with _PACKAGE_LOCK:
        prune_delivery_packages()
        items: list[DeliveryPackageListItem] = []
        for directory in delivery_root().iterdir():
            if not directory.is_dir() or directory.is_symlink():
                continue
            try:
                index = json.loads((directory / "index.json").read_text(encoding="utf-8"))
                if not _valid_index(index):
                    continue
                pkg_id = directory.name
                items.append(
                    DeliveryPackageListItem(
                        package_id=pkg_id,
                        filename=index["filename"],
                        size_bytes=int(index["size_bytes"]),
                        created_at=float(index["created_at"]),
                        project_name=str(index.get("project_name") or "project"),
                        project_kind=index.get("project_kind") or "dub",
                        download_url=f"/delivery-packages/{pkg_id}/download",
                    )
                )
            except (OSError, ValueError, TypeError, KeyError):
                continue
        items.sort(key=lambda item: item.created_at, reverse=True)
        return items


def resolve_delivery_package_file(package_id: str) -> tuple[Path, str]:
    """Resolve a delivery package ZIP path and safe download filename by ID."""
    try:
        if str(uuid.UUID(package_id)) != package_id:
            raise ValueError()
        directory = resolve_within(delivery_root(), package_id)
    except (ValueError, UnsafePath) as exc:
        raise DeliveryPackageNotFoundError("Invalid delivery package id") from exc

    index_path = directory / "index.json"
    if not index_path.is_file() or index_path.is_symlink():
        raise DeliveryPackageNotFoundError("Delivery package not found")
    try:
        index = json.loads(index_path.read_text(encoding="utf-8"))
        filename = safe_filename(str(index["filename"])) or "delivery.zip"
        zip_path = resolve_within(directory, filename)
    except (OSError, ValueError, KeyError, UnsafePath) as exc:
        raise DeliveryPackageNotFoundError("Delivery package not found") from exc
    if not zip_path.is_file() or zip_path.is_symlink():
        raise DeliveryPackageNotFoundError("Delivery package archive missing")
    return zip_path, filename


def build_delivery_package(request: DeliveryPackageRequest) -> DeliveryPackageResponse:
    """Validate, assemble, and persist a client-ready delivery ZIP package."""
    stored_dub: dict[str, Any] | None = None
    effective_snapshot = dict(request.snapshot or {})

    if request.kind == "dub" and request.project_id and not effective_snapshot:
        stored_dub = _load_stored_dub_project(request.project_id)
        if stored_dub is None:
            raise DeliveryPackageNotFoundError("Project not found")
        effective_snapshot = dict(stored_dub["state"])

    project_name = (
        (request.project_name or "").strip()
        or (stored_dub["name"] if stored_dub else "")
        or str(effective_snapshot.get("title") or "").strip()
        or request.kind
    )

    preflight_report: PreflightReport | None = None
    preflight_status: str = "skipped"
    if request.run_preflight:
        if stored_dub is not None and request.project_id:
            preflight_report = preflight_stored_dub_project(request.project_id)
        else:
            preflight_report = preflight_snapshot(
                PreflightRequest(
                    kind=request.kind,
                    project_id=request.project_id,
                    project_name=project_name,
                    snapshot=effective_snapshot,
                )
            )
        if preflight_report is not None:
            if preflight_report.summary.blocking or (
                not request.allow_warnings and preflight_report.summary.warning_count > 0
            ):
                raise DeliveryPreflightBlockedError(preflight_report)
            preflight_status = (
                "warnings" if preflight_report.summary.warning_count > 0 else "passed"
            )

    if request.kind == "dub":
        audio_paths, cues = _collect_dub_artifacts(effective_snapshot, stored_dub)
    elif request.kind in ("audiobook", "stories"):
        audio_paths, cues = _collect_longform_artifacts(effective_snapshot)
    else:
        audio_paths, cues = _collect_batch_artifacts(effective_snapshot)

    used_names: set[str] = set()
    disk_files: list[tuple[str, str, Path]] = []
    memory_files: list[tuple[str, str, bytes]] = []

    if request.include_audio:
        for path in audio_paths:
            arc = _unique_archive_name("audio", path.name, used_names)
            disk_files.append((arc, "audio", path))

    if cues and request.subtitle_formats:
        base_slug = _slugify(project_name, fallback="subtitles")
        for fmt in dict.fromkeys(request.subtitle_formats):
            if fmt == "srt":
                arc = _unique_archive_name("subtitles", f"{base_slug}.srt", used_names)
                memory_files.append((arc, "subtitles", _render_srt(cues).encode("utf-8")))
            elif fmt == "vtt":
                arc = _unique_archive_name("subtitles", f"{base_slug}.vtt", used_names)
                memory_files.append((arc, "subtitles", _render_vtt(cues).encode("utf-8")))

    created_at = time.time()
    audio_arc_names = [arc for arc, _, _ in disk_files]
    sub_arc_names = [arc for arc, _, _ in memory_files]

    if request.include_notes:
        notes_text = _render_notes(
            project_name=project_name,
            kind=request.kind,
            created_at=created_at,
            preflight_status=preflight_status,
            user_notes=request.notes,
            audio_entries=audio_arc_names,
            subtitle_entries=sub_arc_names,
        )
        used_names.add("NOTES.md")
        memory_files.append(("NOTES.md", "notes", notes_text.encode("utf-8")))

    if not disk_files and not memory_files:
        raise DeliveryEmptyPackageError("No deliverables found for this project")

    file_entries: list[DeliveryPackageFileEntry] = []
    total_bytes = 0
    for arc, kind_label, src_path in disk_files:
        size = src_path.stat().st_size
        if size > MAX_MEMBER:
            raise DeliveryPackageError(f"Deliverable exceeds max member size: {arc}")
        total_bytes += size
        file_entries.append(
            DeliveryPackageFileEntry(
                archive_path=arc,
                kind=kind_label,  # type: ignore[arg-type]
                size_bytes=size,
                sha256=digest(src_path),
            )
        )

    for arc, kind_label, payload in memory_files:
        size = len(payload)
        total_bytes += size
        import hashlib

        file_entries.append(
            DeliveryPackageFileEntry(
                archive_path=arc,
                kind=kind_label,  # type: ignore[arg-type]
                size_bytes=size,
                sha256=hashlib.sha256(payload).hexdigest(),
            )
        )

    if len(file_entries) + 1 > MAX_FILES or total_bytes > MAX_TOTAL:
        raise DeliveryPackageError("Delivery package exceeds size or file count limits")

    manifest = DeliveryManifest(
        created_at=created_at,
        project_id=request.project_id,
        project_name=project_name,
        project_kind=request.kind,
        preflight_status=preflight_status,  # type: ignore[arg-type]
        files=file_entries,
    )
    manifest_bytes = manifest.model_dump_json(indent=2).encode("utf-8")

    package_id = str(uuid.uuid4())
    stamp = datetime.fromtimestamp(created_at, tz=timezone.utc).strftime("%Y%m%d_%H%M%S")
    zip_filename = safe_filename(f"{_slugify(project_name)}_delivery_{stamp}.zip")
    pkg_dir = delivery_root() / package_id
    pkg_dir.mkdir(parents=True, exist_ok=True)
    zip_path = pkg_dir / zip_filename
    tmp_path = pkg_dir / f".{zip_filename}.tmp"

    try:
        with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("manifest.json", manifest_bytes)
            for arc, _, src_path in disk_files:
                zf.write(src_path, arcname=arc)
            for arc, _, payload in memory_files:
                zf.writestr(arc, payload)
        tmp_path.replace(zip_path)
        size_bytes = zip_path.stat().st_size
        index_data = {
            "package_id": package_id,
            "filename": zip_filename,
            "size_bytes": size_bytes,
            "created_at": created_at,
            "project_name": project_name,
            "project_kind": request.kind,
        }
        (pkg_dir / "index.json").write_text(json.dumps(index_data), encoding="utf-8")
    except Exception:
        shutil.rmtree(pkg_dir, ignore_errors=True)
        raise

    prune_delivery_packages()

    return DeliveryPackageResponse(
        package_id=package_id,
        filename=zip_filename,
        size_bytes=size_bytes,
        download_url=f"/delivery-packages/{package_id}/download",
        manifest=manifest,
        preflight=preflight_report,
    )
