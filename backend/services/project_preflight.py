"""Pure offline service for validating project readiness before export."""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any

from core.config import DATA_DIR, DUB_DIR, OUTPUTS_DIR, VOICES_DIR
from core.db import db_conn
from core.path_security import UnsafePath, portable_filename, resolve_within
from schemas.preflight import (
    PreflightAction,
    PreflightCategory,
    PreflightIssue,
    PreflightProjectKind,
    PreflightReport,
    PreflightRequest,
    PreflightSeverity,
    PreflightSummary,
    PreflightTarget,
)

# All 14 canonical rule codes map deterministically to these i18n keys so
# static source-key checks detect every key cleanly without dynamic composition.
_ISSUE_MESSAGE_KEYS: dict[str, str] = {
    "missing_source_media": "preflight.issues.missing_source_media",
    "missing_segment_audio": "preflight.issues.missing_segment_audio",
    "empty_audio_file": "preflight.issues.empty_audio_file",
    "unsafe_asset_path": "preflight.issues.unsafe_asset_path",
    "failed_job": "preflight.issues.failed_job",
    "active_job_in_progress": "preflight.issues.active_job_in_progress",
    "stale_segment_audio": "preflight.issues.stale_segment_audio",
    "missing_voice_profile": "preflight.issues.missing_voice_profile",
    "unassigned_speaker": "preflight.issues.unassigned_speaker",
    "empty_translation": "preflight.issues.empty_translation",
    "caption_overlap": "preflight.issues.caption_overlap",
    "dub_timing_overflow": "preflight.issues.dub_timing_overflow",
    "duplicate_output_name": "preflight.issues.duplicate_output_name",
    "unsafe_output_name": "preflight.issues.unsafe_output_name",
}

_SEVERITY_ORDER: dict[PreflightSeverity, int] = {
    "error": 0,
    "warning": 1,
    "info": 2,
}

_WINDOWS_RESERVED = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
)
_FORBIDDEN_FILENAME_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_SPEAKER_TAG_RE = re.compile(r"^\s*\[([^\]:\n]+)\]\s*:", re.MULTILINE)
_MARKUP_TAGS = frozenset({"pause", "emotion", "sfx", "break", "chapter", "note"})
_WAV_HEADER_BYTES = 44
_ACTIVE_DUB_PHASES = frozenset(
    {
        "preparing",
        "transcribing",
        "translating",
        "generating",
        "importing",
        "cleaning",
        "mirroring",
    }
)
_AUTOMATIC_VOICE_PREFIXES = ("preset:", "auto:", "auto-seg:")


def _safe_label(raw: object, fallback: str = "file") -> str:
    """Return a non-path display label so absolute OS paths never leak."""
    if not isinstance(raw, str) or not raw.strip():
        return fallback
    cleaned = raw.replace("\\", "/").rstrip("/")
    return cleaned.rsplit("/", 1)[-1] or fallback


def _is_unsafe_output_name(name: str) -> bool:
    """Check filename safety uniformly across macOS, Windows, and Linux."""
    if not name or not name.strip():
        return True
    if name != name.strip() or name.endswith("."):
        return True
    if _FORBIDDEN_FILENAME_RE.search(name):
        return True
    stem = name.split(".", 1)[0].strip().upper()
    return stem in _WINDOWS_RESERVED


def _is_empty_audio(path: Path) -> bool:
    try:
        size = path.stat().st_size
    except OSError:
        return False
    if size == 0:
        return True
    if path.suffix.lower() == ".wav" and size <= _WAV_HEADER_BYTES:
        return True
    return False


class _IssueCollector:
    """Deterministic collector deduplicating identical issue IDs."""

    def __init__(self) -> None:
        self._items: list[PreflightIssue] = []
        self._seen_ids: set[str] = set()

    def add(
        self,
        *,
        code: str,
        severity: PreflightSeverity,
        category: PreflightCategory,
        key_suffix: str,
        message_params: dict[str, str | int | float] | None = None,
        target: PreflightTarget | None = None,
        action: PreflightAction | None = None,
    ) -> None:
        issue_id = f"{code}:{key_suffix}"
        if issue_id in self._seen_ids:
            return
        self._seen_ids.add(issue_id)
        self._items.append(
            PreflightIssue(
                id=issue_id,
                code=code,
                severity=severity,
                category=category,
                message_key=_ISSUE_MESSAGE_KEYS[code],
                message_params=message_params or {},
                target=target,
                action=action,
            )
        )

    def build_report(
        self,
        *,
        project_id: str | None,
        project_kind: PreflightProjectKind,
        project_name: str,
    ) -> PreflightReport:
        sorted_issues = sorted(
            self._items,
            key=lambda item: _SEVERITY_ORDER[item.severity],
        )
        error_count = sum(1 for item in sorted_issues if item.severity == "error")
        warning_count = sum(1 for item in sorted_issues if item.severity == "warning")
        info_count = sum(1 for item in sorted_issues if item.severity == "info")
        summary = PreflightSummary(
            ok=(error_count == 0 and warning_count == 0),
            blocking=(error_count > 0),
            error_count=error_count,
            warning_count=warning_count,
            info_count=info_count,
            checked_at=time.time(),
        )
        return PreflightReport(
            project_id=project_id,
            project_kind=project_kind,
            project_name=project_name,
            summary=summary,
            issues=sorted_issues,
        )


def _load_voice_profiles() -> dict[str, dict[str, Any]]:
    with db_conn() as conn:
        rows = conn.execute(
            "SELECT id, name, ref_audio_path, locked_audio_path FROM voice_profiles"
        ).fetchall()
    return {str(row["id"]): dict(row) for row in rows}


def _validate_voice_id(
    voice_id: object,
    profiles: dict[str, dict[str, Any]],
    collector: _IssueCollector,
    *,
    target: PreflightTarget,
    key_suffix: str,
) -> None:
    if not isinstance(voice_id, str) or not voice_id.strip():
        return
    clean_id = voice_id.strip()
    if clean_id.startswith(_AUTOMATIC_VOICE_PREFIXES):
        return
    profile = profiles.get(clean_id)
    if profile is None:
        collector.add(
            code="missing_voice_profile",
            severity="error",
            category="voices",
            key_suffix=f"profile:{clean_id}:{key_suffix}",
            message_params={"voice": clean_id},
            target=target,
            action="reassign_voice",
        )
        return

    voice_name = str(profile.get("name") or clean_id)
    for field_name in ("ref_audio_path", "locked_audio_path"):
        rel_path = profile.get(field_name)
        if not isinstance(rel_path, str) or not rel_path.strip():
            continue
        try:
            resolved = resolve_within(VOICES_DIR, rel_path.strip())
        except UnsafePath:
            collector.add(
                code="unsafe_asset_path",
                severity="error",
                category="files",
                key_suffix=f"voice-path:{clean_id}:{field_name}",
                message_params={"name": voice_name},
                target=PreflightTarget(kind="voice", id=clean_id, label=voice_name),
                action="relink_media",
            )
            return
        if not resolved.is_file():
            collector.add(
                code="missing_voice_profile",
                severity="error",
                category="voices",
                key_suffix=f"voice-ref:{clean_id}:{field_name}",
                message_params={"voice": voice_name},
                target=PreflightTarget(kind="voice", id=clean_id, label=voice_name),
                action="reassign_voice",
            )
            return
        if _is_empty_audio(resolved):
            collector.add(
                code="empty_audio_file",
                severity="error",
                category="files",
                key_suffix=f"voice-empty:{clean_id}:{field_name}",
                message_params={"name": _safe_label(resolved.name, voice_name)},
                target=PreflightTarget(kind="voice", id=clean_id, label=voice_name),
                action="regenerate",
            )
            return


def _check_duplicate_names(
    entries: list[tuple[str, PreflightTarget]],
    collector: _IssueCollector,
) -> None:
    seen: dict[str, tuple[str, PreflightTarget]] = {}
    for raw_name, target in entries:
        stem = portable_filename(raw_name, default="file").casefold()
        if stem in seen:
            collector.add(
                code="duplicate_output_name",
                severity="warning",
                category="naming",
                key_suffix=f"{stem}:{target.id or target.index or target.label or 'dup'}",
                message_params={"name": _safe_label(raw_name)},
                target=target,
                action="rename",
            )
        else:
            seen[stem] = (raw_name, target)


def _check_retained_assets(handoff: object, collector: _IssueCollector) -> None:
    if not isinstance(handoff, dict):
        return
    assets = handoff.get("assets")
    if not isinstance(assets, list):
        return
    for idx, asset in enumerate(assets):
        if not isinstance(asset, dict):
            continue
        source = asset.get("source")
        label = _safe_label(asset.get("path") or source, f"asset-{idx + 1}")
        if not isinstance(source, str) or not source.strip():
            collector.add(
                code="missing_segment_audio",
                severity="error",
                category="files",
                key_suffix=f"retained:{idx}",
                message_params={"name": label},
                target=PreflightTarget(kind="asset", index=idx + 1, label=label),
                action="relink_media",
            )
            continue
        try:
            resolved = resolve_within(OUTPUTS_DIR, source.strip())
        except UnsafePath:
            collector.add(
                code="unsafe_asset_path",
                severity="error",
                category="files",
                key_suffix=f"retained-unsafe:{idx}",
                message_params={"name": label},
                target=PreflightTarget(kind="asset", index=idx + 1, label=label),
                action="relink_media",
            )
            continue
        if not resolved.is_file():
            collector.add(
                code="missing_segment_audio",
                severity="error",
                category="files",
                key_suffix=f"retained-missing:{idx}",
                message_params={"name": label},
                target=PreflightTarget(kind="asset", index=idx + 1, label=label),
                action="relink_media",
            )
        elif _is_empty_audio(resolved):
            collector.add(
                code="empty_audio_file",
                severity="error",
                category="files",
                key_suffix=f"retained-empty:{idx}",
                message_params={"name": label},
                target=PreflightTarget(kind="asset", index=idx + 1, label=label),
                action="regenerate",
            )


def _existing_segment_wav(job_dir: Path, lang: str, seg_id: str, index: int) -> Path | None:
    safe_lang = re.sub(r"[^A-Za-z0-9._-]", "_", lang)
    safe_id = re.sub(r"[^A-Za-z0-9._-]", "_", seg_id)
    candidates = [
        f"seg_{safe_lang}_{safe_id}.wav",
        f"seg_{safe_lang}_{index}.wav",
        f"seg_{safe_id}.wav",
        f"seg_{index}.wav",
    ]
    try:
        entries = {
            entry.name: Path(entry.path)
            for entry in os.scandir(job_dir)
            if not entry.is_symlink() and entry.is_file(follow_symlinks=False)
        }
    except OSError:
        return None
    for name in candidates:
        match = entries.get(name)
        if match is not None:
            return match
    return None


def _dub_translation_text(seg: dict[str, Any], lang: str, active_lang: str | None) -> str:
    translations = seg.get("translations")
    if isinstance(translations, dict):
        val = translations.get(lang)
        if isinstance(val, str):
            return val.strip()
    if active_lang and lang == active_lang:
        text = seg.get("text")
        if isinstance(text, str):
            return text.strip()
    return ""


def _trusted_dub_job(job_id: str | None) -> tuple[Path | None, dict[str, Any] | None]:
    if not job_id:
        return None, None
    try:
        job_dir = resolve_within(DUB_DIR, job_id)
    except UnsafePath:
        return None, None
    from services import dub_pipeline

    return job_dir, dub_pipeline.get_job(job_id)


def _preflight_dub(
    *,
    project_id: str | None,
    project_name: str,
    state: dict[str, Any],
    trusted_video_path: str | None,
    trusted_audio_path: str | None,
) -> PreflightReport:
    collector = _IssueCollector()
    profiles = _load_voice_profiles()

    if _is_unsafe_output_name(project_name):
        collector.add(
            code="unsafe_output_name",
            severity="warning",
            category="naming",
            key_suffix="project-name",
            message_params={"name": project_name or "project"},
            target=PreflightTarget(kind="export", label=project_name or "project"),
            action="rename",
        )

    subtitle_only = bool(state.get("subtitleOnly"))
    raw_job_id = state.get("dubJobId") or state.get("jobId")
    job_id = raw_job_id.strip() if isinstance(raw_job_id, str) and raw_job_id.strip() else None

    job_dir: Path | None = None
    job_record: dict[str, Any] | None = None
    if job_id is not None:
        try:
            resolve_within(DUB_DIR, job_id)
        except UnsafePath:
            collector.add(
                code="unsafe_asset_path",
                severity="error",
                category="files",
                key_suffix="dub-job-dir",
                message_params={"name": _safe_label(job_id, "job")},
                target=PreflightTarget(kind="job", label="job"),
                action="relink_media",
            )
        else:
            job_dir, job_record = _trusted_dub_job(job_id)

    # Trusted source media checks ONLY use server SQLite / job store paths.
    if not subtitle_only:
        source_candidates: list[str] = []
        for candidate in (
            trusted_video_path,
            trusted_audio_path,
            job_record.get("video_path") if isinstance(job_record, dict) else None,
            job_record.get("audio_path") if isinstance(job_record, dict) else None,
        ):
            if isinstance(candidate, str) and candidate.strip():
                source_candidates.append(candidate.strip())
                break
        if source_candidates:
            src_path = Path(source_candidates[0])
            if not src_path.is_file():
                label = _safe_label(source_candidates[0], "source")
                collector.add(
                    code="missing_source_media",
                    severity="error",
                    category="files",
                    key_suffix="trusted-source",
                    message_params={"name": label},
                    target=PreflightTarget(kind="asset", label=label),
                    action="relink_media",
                )

    _check_retained_assets(state.get("handoff"), collector)

    # Check active or failed generation state
    phase = str(state.get("phase") or state.get("dubStep") or "").strip().lower()
    if state.get("lastGenerationError") or (
        isinstance(job_record, dict)
        and (job_record.get("status") == "failed" or job_record.get("error"))
    ):
        collector.add(
            code="failed_job",
            severity="error",
            category="jobs",
            key_suffix=f"dub-failed:{job_id or 'session'}",
            message_params={"name": project_name},
            target=PreflightTarget(kind="job", id=job_id, label=project_name),
            action="retry_job",
        )

    from services import dub_pipeline

    if phase in _ACTIVE_DUB_PHASES or (job_id and dub_pipeline.has_active_procs(job_id)):
        collector.add(
            code="active_job_in_progress",
            severity="warning",
            category="jobs",
            key_suffix=f"dub-active:{job_id or 'session'}",
            message_params={"name": project_name},
            target=PreflightTarget(kind="job", id=job_id, label=project_name),
            action="locate",
        )

    stale_ids = state.get("staleSegmentIds")
    if isinstance(stale_ids, list):
        for seg_id in stale_ids:
            if isinstance(seg_id, str) and seg_id.strip():
                collector.add(
                    code="stale_segment_audio",
                    severity="warning",
                    category="jobs",
                    key_suffix=f"stale:{seg_id}",
                    message_params={"id": seg_id},
                    target=PreflightTarget(kind="segment", id=seg_id),
                    action="regenerate",
                )

    raw_segments = state.get("dubSegments")
    if not isinstance(raw_segments, list):
        raw_segments = state.get("segments")
    if not isinstance(raw_segments, list) and isinstance(job_record, dict):
        raw_segments = job_record.get("segments")
    segments: list[dict[str, Any]] = (
        [seg for seg in raw_segments if isinstance(seg, dict)]
        if isinstance(raw_segments, list)
        else []
    )

    tracks_raw = state.get("dubTracks")
    if not isinstance(tracks_raw, list):
        tracks_raw = state.get("tracks")
    rendered_tracks = [
        code.strip()
        for code in (tracks_raw if isinstance(tracks_raw, list) else [])
        if isinstance(code, str) and code.strip() and code.strip() != "original"
    ]

    active_lang_raw = state.get("dubLangCode") or state.get("targetCode")
    active_lang = (
        active_lang_raw.strip()
        if isinstance(active_lang_raw, str) and active_lang_raw.strip() and active_lang_raw.strip() != "original"
        else None
    )

    target_langs: list[str] = list(rendered_tracks)
    if active_lang and active_lang not in target_langs:
        target_langs.append(active_lang)

    if len(rendered_tracks) > 1:
        _check_duplicate_names(
            [
                (
                    f"{project_name}_{lang}",
                    PreflightTarget(kind="export", language=lang, label=f"{project_name}_{lang}"),
                )
                for lang in rendered_tracks
            ],
            collector,
        )

    cue_playback = state.get("cuePlaybackByLang")
    generated_timing = str(state.get("generatedTiming") or state.get("timingStrategy") or "")

    timed_segments: list[tuple[float, float, str, int]] = []
    speaker_clones = job_record.get("speaker_clones") if isinstance(job_record, dict) else None
    segment_clones = job_record.get("segment_clones") if isinstance(job_record, dict) else None

    for idx, seg in enumerate(segments):
        seg_id = str(seg.get("id") if seg.get("id") is not None else idx)
        gain = seg.get("gain")
        is_muted = gain == 0
        seg_target = PreflightTarget(kind="segment", id=seg_id, index=idx + 1)

        # Voice checks
        profile_id = seg.get("profile_id")
        if isinstance(profile_id, str) and profile_id.strip():
            _validate_voice_id(
                profile_id,
                profiles,
                collector,
                target=seg_target,
                key_suffix=f"seg:{seg_id}",
            )
        elif not subtitle_only and not is_muted:
            speaker_id = seg.get("speaker_id")
            has_clone = (
                (isinstance(segment_clones, dict) and seg_id in segment_clones)
                or (isinstance(speaker_clones, dict) and isinstance(speaker_id, str) and speaker_id in speaker_clones)
            )
            if not speaker_id and not has_clone:
                collector.add(
                    code="unassigned_speaker",
                    severity="warning",
                    category="voices",
                    key_suffix=f"unassigned:{seg_id}",
                    message_params={"index": idx + 1},
                    target=seg_target,
                    action="reassign_voice",
                )

        # Caption overlap input collection
        start = seg.get("start")
        end = seg.get("end")
        if isinstance(start, (int, float)) and isinstance(end, (int, float)):
            if end <= start:
                collector.add(
                    code="caption_overlap",
                    severity="warning",
                    category="captions",
                    key_suffix=f"bounds:{seg_id}",
                    message_params={"index": idx + 1},
                    target=seg_target,
                    action="locate",
                )
            else:
                timed_segments.append((float(start), float(end), seg_id, idx))

        silent_langs = seg.get("silentTranslationLanguages")
        silent_set = (
            {item for item in silent_langs if isinstance(item, str)}
            if isinstance(silent_langs, list)
            else set()
        )
        orig_text = str(seg.get("text_original") or seg.get("text") or "").strip()

        # Empty translations across target languages
        if orig_text and not is_muted:
            for lang in target_langs:
                if lang in silent_set:
                    continue
                if not _dub_translation_text(seg, lang, active_lang):
                    collector.add(
                        code="empty_translation",
                        severity="error",
                        category="captions",
                        key_suffix=f"{lang}:{seg_id}",
                        message_params={"index": idx + 1, "language": lang},
                        target=PreflightTarget(
                            kind="segment", id=seg_id, index=idx + 1, language=lang
                        ),
                        action="locate",
                    )

        # Rendered segment audio file presence & non-empty check
        if not subtitle_only and not is_muted and orig_text and job_dir is not None and job_dir.is_dir():
            for lang in rendered_tracks:
                if lang in silent_set:
                    continue
                wav_path = _existing_segment_wav(job_dir, lang, seg_id, idx)
                if wav_path is None:
                    collector.add(
                        code="missing_segment_audio",
                        severity="error",
                        category="files",
                        key_suffix=f"{lang}:{seg_id}",
                        message_params={"name": f"#{idx + 1} ({lang})"},
                        target=PreflightTarget(
                            kind="segment", id=seg_id, index=idx + 1, language=lang
                        ),
                        action="regenerate",
                    )
                elif _is_empty_audio(wav_path):
                    collector.add(
                        code="empty_audio_file",
                        severity="error",
                        category="files",
                        key_suffix=f"{lang}:{seg_id}",
                        message_params={"name": wav_path.name},
                        target=PreflightTarget(
                            kind="segment", id=seg_id, index=idx + 1, language=lang
                        ),
                        action="regenerate",
                    )

        # Timing overflow check
        if generated_timing != "stretch_video" and isinstance(start, (int, float)) and isinstance(end, (int, float)) and end > start:
            slot = float(end) - float(start)
            overflow = bool(seg.get("qc_flagged"))
            measured = None
            if isinstance(cue_playback, dict) and active_lang:
                lang_map = cue_playback.get(active_lang)
                if isinstance(lang_map, dict) and isinstance(lang_map.get(seg_id), dict):
                    dur = lang_map[seg_id].get("duration")
                    if isinstance(dur, (int, float)):
                        measured = float(dur)
            if measured is None:
                m_start = seg.get("qc_measured_start")
                m_end = seg.get("qc_measured_end")
                if isinstance(m_start, (int, float)) and isinstance(m_end, (int, float)) and m_end > m_start:
                    measured = float(m_end) - float(m_start)
            if overflow or (measured is not None and measured > slot * 1.15):
                collector.add(
                    code="dub_timing_overflow",
                    severity="warning",
                    category="captions",
                    key_suffix=f"overflow:{seg_id}",
                    message_params={"index": idx + 1},
                    target=seg_target,
                    action="locate",
                )

    # Check adjacent caption overlaps
    timed_segments.sort(key=lambda item: (item[0], item[1], item[3]))
    for i in range(1, len(timed_segments)):
        prev_start, prev_end, _prev_id, _prev_idx = timed_segments[i - 1]
        cur_start, _cur_end, cur_id, cur_idx = timed_segments[i]
        if cur_start < prev_end - 0.005 and cur_start >= prev_start:
            collector.add(
                code="caption_overlap",
                severity="warning",
                category="captions",
                key_suffix=f"overlap:{cur_id}",
                message_params={"index": cur_idx + 1},
                target=PreflightTarget(kind="segment", id=cur_id, index=cur_idx + 1),
                action="locate",
            )

    return collector.build_report(
        project_id=project_id,
        project_kind="dub",
        project_name=project_name,
    )


def _preflight_longform(
    *,
    kind: PreflightProjectKind,
    project_id: str | None,
    project_name: str,
    snapshot: dict[str, Any],
) -> PreflightReport:
    collector = _IssueCollector()
    profiles = _load_voice_profiles()

    effective_name = project_name or str(snapshot.get("title") or "").strip() or kind
    if _is_unsafe_output_name(effective_name):
        collector.add(
            code="unsafe_output_name",
            severity="warning",
            category="naming",
            key_suffix="longform-name",
            message_params={"name": effective_name},
            target=PreflightTarget(kind="export", label=effective_name),
            action="rename",
        )

    # Retained handoff assets
    _check_retained_assets(snapshot.get("handoff"), collector)

    # Output audio presence / integrity (within OUTPUTS_DIR only)
    output_rel = snapshot.get("output")
    if isinstance(output_rel, str) and output_rel.strip():
        output_label = _safe_label(output_rel, effective_name)
        try:
            resolved_out = resolve_within(OUTPUTS_DIR, output_rel.strip())
        except UnsafePath:
            collector.add(
                code="unsafe_asset_path",
                severity="error",
                category="files",
                key_suffix="longform-output",
                message_params={"name": output_label},
                target=PreflightTarget(kind="asset", label=output_label),
                action="relink_media",
            )
        else:
            if not resolved_out.is_file():
                collector.add(
                    code="missing_segment_audio",
                    severity="error",
                    category="files",
                    key_suffix="longform-output-missing",
                    message_params={"name": output_label},
                    target=PreflightTarget(kind="asset", label=output_label),
                    action="regenerate",
                )
            elif _is_empty_audio(resolved_out):
                collector.add(
                    code="empty_audio_file",
                    severity="error",
                    category="files",
                    key_suffix="longform-output-empty",
                    message_params={"name": output_label},
                    target=PreflightTarget(kind="asset", label=output_label),
                    action="regenerate",
                )

    # Active & failed chapter render states
    if snapshot.get("active"):
        collector.add(
            code="active_job_in_progress",
            severity="warning",
            category="jobs",
            key_suffix="longform-active",
            message_params={"name": effective_name},
            target=PreflightTarget(kind="job", label=effective_name),
            action="locate",
        )

    failed_chapters = snapshot.get("outputFailedChapters")
    chapters_raw = snapshot.get("outputChapters") or snapshot.get("chapters")
    failed_found = isinstance(failed_chapters, int) and failed_chapters > 0
    chapter_names: list[tuple[str, PreflightTarget]] = []

    if isinstance(chapters_raw, list):
        for idx, ch in enumerate(chapters_raw):
            if not isinstance(ch, dict):
                continue
            ch_title = str(ch.get("title") or f"Chapter {idx + 1}")
            chapter_names.append(
                (ch_title, PreflightTarget(kind="chapter", index=idx + 1, label=ch_title))
            )
            if ch.get("status") == "failed":
                failed_found = True
                collector.add(
                    code="failed_job",
                    severity="error",
                    category="jobs",
                    key_suffix=f"chapter:{idx}",
                    message_params={"name": ch_title},
                    target=PreflightTarget(kind="chapter", index=idx + 1, label=ch_title),
                    action="retry_job",
                )

    if failed_found and not any(
        item.code == "failed_job" for item in collector._items
    ):
        collector.add(
            code="failed_job",
            severity="error",
            category="jobs",
            key_suffix="longform-failed",
            message_params={"name": effective_name},
            target=PreflightTarget(kind="job", label=effective_name),
            action="retry_job",
        )

    script_text = str(snapshot.get("script") or "")
    lines_raw = snapshot.get("lines")
    lines = [line for line in lines_raw if isinstance(line, dict)] if isinstance(lines_raw, list) else []

    if kind == "audiobook":
        # Collect markdown heading chapters if outputChapters is empty
        if not chapter_names:
            for idx, line in enumerate(script_text.splitlines()):
                stripped = line.strip()
                if stripped.startswith("#"):
                    heading = stripped.lstrip("#").strip()
                    if heading:
                        chapter_names.append(
                            (heading, PreflightTarget(kind="chapter", index=idx + 1, label=heading))
                        )
    else:
        for idx, line in enumerate(lines):
            txt = str(line.get("text") or "").strip()
            if txt.startswith("#"):
                heading = txt.lstrip("#").strip()
                if heading:
                    chapter_names.append(
                        (heading, PreflightTarget(kind="chapter", index=idx + 1, label=heading))
                    )

    if len(chapter_names) > 1:
        _check_duplicate_names(chapter_names, collector)

    # Stale output detection
    output_script = str(snapshot.get("outputScript") or "").strip()
    current_script = (
        script_text.strip()
        if kind == "audiobook"
        else "\n".join(str(line.get("text") or "") for line in lines).strip()
    )
    if isinstance(output_rel, str) and output_rel.strip() and output_script and current_script and current_script != output_script:
        collector.add(
            code="stale_segment_audio",
            severity="warning",
            category="jobs",
            key_suffix="longform-stale",
            message_params={"id": effective_name},
            target=PreflightTarget(kind="asset", label=effective_name),
            action="regenerate",
        )

    # Voice profile checks
    default_voice = snapshot.get("voice")
    if isinstance(default_voice, str) and default_voice.strip():
        _validate_voice_id(
            default_voice,
            profiles,
            collector,
            target=PreflightTarget(kind="voice", id=default_voice.strip()),
            key_suffix="default",
        )

    voice_cast = snapshot.get("voiceCast")
    if isinstance(voice_cast, dict):
        for role_name, voice_id in voice_cast.items():
            if isinstance(voice_id, str) and voice_id.strip():
                _validate_voice_id(
                    voice_id,
                    profiles,
                    collector,
                    target=PreflightTarget(kind="voice", id=voice_id.strip(), label=str(role_name)),
                    key_suffix=f"cast:{role_name}",
                )

    cast_list = snapshot.get("cast")
    cast_by_name: dict[str, str | None] = {}
    if isinstance(cast_list, list):
        for idx, char in enumerate(cast_list):
            if not isinstance(char, dict):
                continue
            cname = str(char.get("name") or "").strip()
            cid = char.get("profileId")
            profile_str = cid.strip() if isinstance(cid, str) and cid.strip() else None
            if cname:
                cast_by_name[cname] = profile_str
            if profile_str:
                _validate_voice_id(
                    profile_str,
                    profiles,
                    collector,
                    target=PreflightTarget(kind="voice", id=profile_str, label=cname or f"#{idx + 1}"),
                    key_suffix=f"story-cast:{idx}",
                )

    if kind == "audiobook":
        spoken_text = "\n".join(
            ln for ln in script_text.splitlines() if ln.strip() and not ln.strip().startswith("#")
        ).strip()
        if not spoken_text:
            collector.add(
                code="empty_translation",
                severity="error",
                category="captions",
                key_suffix="audiobook-empty-script",
                message_params={"index": 1, "language": "script"},
                target=PreflightTarget(kind="chapter", index=1, label=effective_name),
                action="locate",
            )
        has_default_voice = isinstance(default_voice, str) and bool(default_voice.strip())
        speakers = [
            tag.strip()
            for tag in _SPEAKER_TAG_RE.findall(script_text)
            if tag.strip().lower() not in _MARKUP_TAGS
        ]
        cast_map = voice_cast if isinstance(voice_cast, dict) else {}
        for spk in speakers:
            assigned = cast_map.get(spk)
            if (not isinstance(assigned, str) or not assigned.strip()) and not has_default_voice:
                collector.add(
                    code="unassigned_speaker",
                    severity="warning",
                    category="voices",
                    key_suffix=f"speaker:{spk}",
                    message_params={"index": 1, "speaker": spk},
                    target=PreflightTarget(kind="voice", label=spk),
                    action="reassign_voice",
                )
        if spoken_text and not has_default_voice and not speakers:
            collector.add(
                code="unassigned_speaker",
                severity="warning",
                category="voices",
                key_suffix="audiobook-narrator",
                message_params={"index": 1},
                target=PreflightTarget(kind="voice", label=effective_name),
                action="reassign_voice",
            )
    else:
        spoken_lines = 0
        has_default = isinstance(default_voice, str) and bool(default_voice.strip())
        for idx, line in enumerate(lines):
            line_id = str(line.get("id") or idx)
            txt = str(line.get("text") or "").strip()
            if txt.startswith("#"):
                continue
            if not txt:
                collector.add(
                    code="empty_translation",
                    severity="warning",
                    category="captions",
                    key_suffix=f"story-empty-line:{line_id}",
                    message_params={"index": idx + 1, "language": "story"},
                    target=PreflightTarget(kind="line", id=line_id, index=idx + 1),
                    action="locate",
                )
                continue
            spoken_lines += 1
            line_voice = line.get("profileId")
            if isinstance(line_voice, str) and line_voice.strip():
                _validate_voice_id(
                    line_voice,
                    profiles,
                    collector,
                    target=PreflightTarget(kind="line", id=line_id, index=idx + 1),
                    key_suffix=f"line:{line_id}",
                )
            else:
                char_name = str(line.get("character") or "").strip()
                mapped = cast_by_name.get(char_name) if char_name else None
                if not mapped and not has_default:
                    collector.add(
                        code="unassigned_speaker",
                        severity="warning",
                        category="voices",
                        key_suffix=f"story-line:{line_id}",
                        message_params={"index": idx + 1},
                        target=PreflightTarget(kind="line", id=line_id, index=idx + 1),
                        action="reassign_voice",
                    )
        if spoken_lines == 0:
            collector.add(
                code="empty_translation",
                severity="error",
                category="captions",
                key_suffix="stories-empty",
                message_params={"index": 1, "language": "story"},
                target=PreflightTarget(kind="line", index=1),
                action="locate",
            )

    return collector.build_report(
        project_id=project_id,
        project_kind=kind,
        project_name=effective_name,
    )


def _load_server_batch_jobs(requested_ids: list[str] | None) -> list[dict[str, Any]]:
    from api.routers import batch as batch_router

    seen: dict[str, dict[str, Any]] = {}
    for jid, record in list(batch_router._jobs.items()):
        if isinstance(record, dict):
            seen[jid] = dict(record)

    batch_root = Path(batch_router._batch_root())
    if batch_root.is_dir():
        for entry in batch_root.iterdir():
            if not entry.name.endswith(batch_router._RECORD_SUFFIX) or entry.is_symlink():
                continue
            try:
                data = json.loads(entry.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if isinstance(data, dict) and isinstance(data.get("id"), str):
                seen.setdefault(data["id"], data)

    if requested_ids is not None:
        return [seen[jid] for jid in requested_ids if jid in seen]
    return list(seen.values())


def _preflight_batch(
    *,
    project_id: str | None,
    project_name: str,
    snapshot: dict[str, Any],
) -> PreflightReport:
    collector = _IssueCollector()
    profiles = _load_voice_profiles()

    raw_ids = snapshot.get("job_ids")
    requested_ids = (
        [jid for jid in raw_ids if isinstance(jid, str) and jid.strip()]
        if isinstance(raw_ids, list)
        else None
    )
    server_jobs = _load_server_batch_jobs(requested_ids)

    voice_id = snapshot.get("voice_id")
    if isinstance(voice_id, str) and voice_id.strip():
        _validate_voice_id(
            voice_id,
            profiles,
            collector,
            target=PreflightTarget(kind="voice", id=voice_id.strip()),
            key_suffix="batch-default",
        )

    output_candidates: list[tuple[str, PreflightTarget]] = []

    for job in server_jobs:
        jid = str(job.get("id") or "")
        fname = _safe_label(job.get("filename"), jid or "video")
        status = str(job.get("status") or "")
        job_target = PreflightTarget(kind="job", id=jid, label=fname)

        if _is_unsafe_output_name(fname):
            collector.add(
                code="unsafe_output_name",
                severity="warning",
                category="naming",
                key_suffix=f"batch-name:{jid}",
                message_params={"name": fname},
                target=job_target,
                action="rename",
            )

        job_voice = job.get("voice_id")
        if isinstance(job_voice, str) and job_voice.strip():
            _validate_voice_id(
                job_voice,
                profiles,
                collector,
                target=PreflightTarget(kind="voice", id=job_voice.strip(), label=fname),
                key_suffix=f"batch-job:{jid}",
            )

        if status == "failed":
            collector.add(
                code="failed_job",
                severity="error",
                category="jobs",
                key_suffix=f"batch-failed:{jid}",
                message_params={"name": fname},
                target=job_target,
                action="retry_job",
            )
        elif status in {"queued", "running"}:
            collector.add(
                code="active_job_in_progress",
                severity="warning",
                category="jobs",
                key_suffix=f"batch-active:{jid}",
                message_params={"name": fname},
                target=job_target,
                action="locate",
            )

        # Trusted server batch input check
        vpath = job.get("video_path")
        if status in {"queued", "running", "failed"} and isinstance(vpath, str) and vpath.strip():
            if not Path(vpath).is_file():
                collector.add(
                    code="missing_source_media",
                    severity="error",
                    category="files",
                    key_suffix=f"batch-input:{jid}",
                    message_params={"name": fname},
                    target=job_target,
                    action="relink_media",
                )

        # Completed batch outputs
        outputs = job.get("outputs")
        if status == "done" and isinstance(outputs, dict):
            for lang, out_path in outputs.items():
                if not isinstance(out_path, str) or not out_path.strip():
                    collector.add(
                        code="missing_segment_audio",
                        severity="error",
                        category="files",
                        key_suffix=f"batch-out-missing:{jid}:{lang}",
                        message_params={"name": f"{fname} ({lang})"},
                        target=PreflightTarget(kind="export", id=jid, language=str(lang), label=fname),
                        action="regenerate",
                    )
                    continue
                resolved = Path(out_path)
                if not resolved.is_file():
                    collector.add(
                        code="missing_segment_audio",
                        severity="error",
                        category="files",
                        key_suffix=f"batch-out-missing:{jid}:{lang}",
                        message_params={"name": f"{fname} ({lang})"},
                        target=PreflightTarget(kind="export", id=jid, language=str(lang), label=fname),
                        action="regenerate",
                    )
                elif _is_empty_audio(resolved):
                    collector.add(
                        code="empty_audio_file",
                        severity="error",
                        category="files",
                        key_suffix=f"batch-out-empty:{jid}:{lang}",
                        message_params={"name": resolved.name},
                        target=PreflightTarget(kind="export", id=jid, language=str(lang), label=fname),
                        action="regenerate",
                    )

        langs = job.get("langs")
        stem = fname.rsplit(".", 1)[0]
        if isinstance(langs, list):
            for lang in langs:
                if isinstance(lang, str) and lang.strip():
                    out_label = f"{stem}_{lang.strip()}.mp4"
                    output_candidates.append(
                        (
                            out_label,
                            PreflightTarget(kind="export", id=jid, language=lang.strip(), label=out_label),
                        )
                    )

    # Also validate staged client file names & target languages for output collisions
    staged_files = snapshot.get("staged_files")
    target_langs = snapshot.get("target_langs")
    if isinstance(staged_files, list):
        langs_list = (
            [lang.strip() for lang in target_langs if isinstance(lang, str) and lang.strip()]
            if isinstance(target_langs, list)
            else []
        )
        for idx, raw_name in enumerate(staged_files):
            if not isinstance(raw_name, str) or not raw_name.strip():
                continue
            fname = _safe_label(raw_name, f"video-{idx + 1}")
            if _is_unsafe_output_name(fname):
                collector.add(
                    code="unsafe_output_name",
                    severity="warning",
                    category="naming",
                    key_suffix=f"staged-name:{idx}:{fname}",
                    message_params={"name": fname},
                    target=PreflightTarget(kind="asset", index=idx + 1, label=fname),
                    action="rename",
                )
            stem = fname.rsplit(".", 1)[0]
            if langs_list:
                for lang in langs_list:
                    out_label = f"{stem}_{lang}.mp4"
                    output_candidates.append(
                        (
                            out_label,
                            PreflightTarget(kind="export", index=idx + 1, language=lang, label=out_label),
                        )
                    )
            else:
                output_candidates.append(
                    (stem, PreflightTarget(kind="export", index=idx + 1, label=fname))
                )

    _check_duplicate_names(output_candidates, collector)

    return collector.build_report(
        project_id=project_id,
        project_kind="batch",
        project_name=project_name,
    )


def preflight_stored_dub_project(project_id: str) -> PreflightReport | None:
    """Validate a persisted Dub project from `studio_projects` by ID."""
    with db_conn() as conn:
        row = conn.execute("SELECT * FROM studio_projects WHERE id = ?", (project_id,)).fetchone()
    if not row:
        return None
    record = dict(row)
    raw_state = record.get("state_json")
    try:
        state = json.loads(raw_state) if isinstance(raw_state, str) and raw_state else {}
    except json.JSONDecodeError:
        state = {}
    if not isinstance(state, dict):
        state = {}
    return _preflight_dub(
        project_id=str(record["id"]),
        project_name=str(record.get("name") or "Project"),
        state=state,
        trusted_video_path=record.get("video_path"),
        trusted_audio_path=record.get("audio_path"),
    )


def preflight_snapshot(request: PreflightRequest) -> PreflightReport:
    """Validate an in-memory client project snapshot without external oracle probing."""
    snapshot = request.snapshot if isinstance(request.snapshot, dict) else {}
    project_name = (request.project_name or "").strip()

    if request.kind == "dub":
        trusted_video: str | None = None
        trusted_audio: str | None = None
        if request.project_id:
            with db_conn() as conn:
                row = conn.execute(
                    "SELECT name, video_path, audio_path FROM studio_projects WHERE id = ?",
                    (request.project_id,),
                ).fetchone()
            if row:
                project_name = project_name or str(row["name"] or "Project")
                trusted_video = row["video_path"]
                trusted_audio = row["audio_path"]
        if not project_name:
            project_name = _safe_label(snapshot.get("filename"), "Dub project")
        return _preflight_dub(
            project_id=request.project_id,
            project_name=project_name,
            state=snapshot,
            trusted_video_path=trusted_video,
            trusted_audio_path=trusted_audio,
        )

    if request.kind in {"audiobook", "stories"}:
        if not project_name:
            project_name = str(snapshot.get("title") or "").strip() or request.kind
        return _preflight_longform(
            kind=request.kind,
            project_id=request.project_id,
            project_name=project_name,
            snapshot=snapshot,
        )

    return _preflight_batch(
        project_id=request.project_id,
        project_name=project_name or "Batch queue",
        snapshot=snapshot,
    )
