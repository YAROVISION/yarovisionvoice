"""Project Revision History service: snapshots, structural diff, and restore."""
from __future__ import annotations

import json
from pathlib import Path
import time
from typing import Any
import uuid

from core.config import DATA_DIR, DUB_DIR, OUTPUTS_DIR
from core.db import db_conn
from core.path_security import UnsafePath, resolve_within
from schemas.revisions import (
    ProjectRevisionCreate,
    ProjectRevisionDetail,
    ProjectRevisionSummary,
    RevisionAudioRef,
    RevisionCompareResult,
    RevisionRestoreResult,
    RevisionSegmentChange,
)
from services.project_bundle import clean_document, digest


class RevisionError(Exception):
    """Base error for project revision operations."""


class RevisionNotFoundError(RevisionError):
    """Raised when a project or revision does not exist."""


def _audio_roots() -> tuple[Path, ...]:
    return (Path(OUTPUTS_DIR), Path(DUB_DIR), Path(DATA_DIR))


def _resolve_sanctioned_audio(raw_path: object) -> tuple[str, Path] | None:
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None
    text = raw_path.strip()
    candidate = Path(text)
    for root in _audio_roots():
        root_resolved = root.resolve()
        try:
            if candidate.is_absolute():
                rel = candidate.relative_to(root_resolved)
                resolved = resolve_within(root_resolved, str(rel))
            else:
                rel = Path(text)
                resolved = resolve_within(root_resolved, text)
        except (UnsafePath, ValueError):
            continue
        return rel.as_posix(), resolved
    return None


def _collect_audio_refs(state: dict[str, Any]) -> list[RevisionAudioRef]:
    refs: list[RevisionAudioRef] = []
    seen: set[str] = set()

    def add_candidate(raw: object) -> None:
        resolved_pair = _resolve_sanctioned_audio(raw)
        if not resolved_pair:
            return
        rel_str, resolved = resolved_pair
        if rel_str in seen:
            return
        seen.add(rel_str)
        exists = resolved.is_file() and not resolved.is_symlink()
        sha = digest(resolved) if exists else None
        refs.append(RevisionAudioRef(path=rel_str, sha256=sha, exists=exists))

    for key in ("output", "output_path", "dubbed_audio_path", "audio_path"):
        add_candidate(state.get(key))

    raw_outputs = state.get("outputs")
    if isinstance(raw_outputs, list):
        for item in raw_outputs:
            add_candidate(item)

    job_id = state.get("dubJobId") or state.get("jobId")
    if isinstance(job_id, str) and job_id.strip():
        try:
            job_dir = resolve_within(DUB_DIR, job_id.strip())
        except UnsafePath:
            job_dir = None
        if job_dir and job_dir.is_dir():
            for name in ("dubbed.wav", "mixed.wav", "output.wav", "final.wav"):
                candidate = job_dir / name
                if candidate.is_file() and not candidate.is_symlink():
                    rel_str = candidate.resolve().relative_to(Path(DUB_DIR).resolve()).as_posix()
                    if rel_str not in seen:
                        seen.add(rel_str)
                        refs.append(
                            RevisionAudioRef(
                                path=rel_str,
                                sha256=digest(candidate),
                                exists=True,
                            )
                        )
    return refs


def _check_ref_exists(rel_path: str) -> bool:
    for root in _audio_roots():
        try:
            resolved = resolve_within(root.resolve(), rel_path)
        except UnsafePath:
            continue
        if resolved.is_file() and not resolved.is_symlink():
            return True
    return False


def _load_dub_project_state(project_id: str) -> dict[str, Any] | None:
    with db_conn() as conn:
        row = conn.execute(
            "SELECT state_json FROM studio_projects WHERE id = ?",
            (project_id,),
        ).fetchone()
    if row is None:
        return None
    raw = row["state_json"]
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    return {}


def _row_to_summary(row: Any) -> ProjectRevisionSummary:
    try:
        refs = json.loads(row["audio_refs_json"] or "[]")
        audio_count = len(refs) if isinstance(refs, list) else 0
    except json.JSONDecodeError:
        audio_count = 0
    return ProjectRevisionSummary(
        id=row["id"],
        project_id=row["project_id"],
        project_kind=row["project_kind"],
        revision_number=int(row["revision_number"]),
        label=row["label"],
        note=row["note"],
        source=row["source"],
        audio_count=audio_count,
        created_at=float(row["created_at"]),
    )


def _row_to_detail(row: Any) -> ProjectRevisionDetail:
    summary = _row_to_summary(row)
    try:
        state = json.loads(row["state_json"] or "{}")
        if not isinstance(state, dict):
            state = {}
    except json.JSONDecodeError:
        state = {}

    refs: list[RevisionAudioRef] = []
    try:
        raw_refs = json.loads(row["audio_refs_json"] or "[]")
        if isinstance(raw_refs, list):
            for entry in raw_refs:
                if isinstance(entry, dict) and isinstance(entry.get("path"), str):
                    refs.append(
                        RevisionAudioRef(
                            path=entry["path"],
                            sha256=entry.get("sha256"),
                            exists=_check_ref_exists(entry["path"]),
                        )
                    )
    except json.JSONDecodeError:
        pass

    return ProjectRevisionDetail(
        **summary.model_dump(),
        state=state,
        audio_refs=refs,
    )


def create_revision(project_id: str, payload: ProjectRevisionCreate) -> ProjectRevisionSummary:
    """Persist a new revision snapshot for a project."""
    if payload.snapshot is not None:
        raw_state = dict(payload.snapshot)
    elif payload.kind == "dub":
        loaded = _load_dub_project_state(project_id)
        if loaded is None:
            raise RevisionNotFoundError("Project not found")
        raw_state = loaded
    else:
        raw_state = {}

    sanitized_state = clean_document(raw_state)
    if not isinstance(sanitized_state, dict):
        sanitized_state = {}

    audio_refs = _collect_audio_refs(sanitized_state)
    rev_id = str(uuid.uuid4())
    now = time.time()
    label = payload.label.strip() if payload.label and payload.label.strip() else None
    note = payload.note.strip() if payload.note and payload.note.strip() else None

    with db_conn() as conn:
        row = conn.execute(
            "SELECT COALESCE(MAX(revision_number), 0) AS max_rev "
            "FROM project_revisions WHERE project_id = ?",
            (project_id,),
        ).fetchone()
        next_num = int(row["max_rev"]) + 1 if row else 1
        conn.execute(
            """
            INSERT INTO project_revisions (
                id, project_id, project_kind, revision_number,
                label, note, source, state_json, audio_refs_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rev_id,
                project_id,
                payload.kind,
                next_num,
                label,
                note,
                payload.source,
                json.dumps(sanitized_state),
                json.dumps([r.model_dump() for r in audio_refs]),
                now,
            ),
        )
        conn.commit()
        saved = conn.execute(
            "SELECT * FROM project_revisions WHERE id = ?",
            (rev_id,),
        ).fetchone()
    return _row_to_summary(saved)


def list_revisions(project_id: str) -> list[ProjectRevisionSummary]:
    """Return all revisions for a project sorted newest-first."""
    with db_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM project_revisions WHERE project_id = ? "
            "ORDER BY revision_number DESC, created_at DESC",
            (project_id,),
        ).fetchall()
    return [_row_to_summary(row) for row in rows]


def get_revision(project_id: str, revision_id: str) -> ProjectRevisionDetail:
    """Return a single revision with its state snapshot and audio refs."""
    with db_conn() as conn:
        row = conn.execute(
            "SELECT * FROM project_revisions WHERE id = ? AND project_id = ?",
            (revision_id, project_id),
        ).fetchone()
    if row is None:
        raise RevisionNotFoundError("Revision not found")
    return _row_to_detail(row)


def delete_revision(project_id: str, revision_id: str) -> bool:
    """Delete a revision by ID; returns True if a row was deleted."""
    with db_conn() as conn:
        cur = conn.execute(
            "DELETE FROM project_revisions WHERE id = ? AND project_id = ?",
            (revision_id, project_id),
        )
        conn.commit()
        return cur.rowcount > 0


def _extract_items_map(state: dict[str, Any]) -> dict[str, tuple[str | None, dict[str, Any]]]:
    items: dict[str, tuple[str | None, dict[str, Any]]] = {}
    for key in ("dubSegments", "segments", "chapters"):
        raw = state.get(key)
        if not isinstance(raw, list):
            continue
        for idx, entry in enumerate(raw):
            if not isinstance(entry, dict):
                continue
            item_id = str(entry.get("id") or f"{key}:{idx}")
            label = str(entry.get("title") or entry.get("text") or f"#{idx + 1}")[:64]
            items[item_id] = (label, entry)
        if items:
            break
    return items


def compare_revisions(
    project_id: str,
    from_id: str,
    to_id: str,
) -> RevisionCompareResult:
    """Compute a structural diff between two revisions of the same project."""
    from_rev = get_revision(project_id, from_id)
    to_rev = get_revision(project_id, to_id)

    metadata_keys = (
        "title",
        "dubLangCode",
        "targetCode",
        "voice_id",
        "defaultVoice",
        "generatedTiming",
        "timingStrategy",
        "output",
        "script",
    )
    metadata_changes = [
        key for key in metadata_keys if from_rev.state.get(key) != to_rev.state.get(key)
    ]

    from_items = _extract_items_map(from_rev.state)
    to_items = _extract_items_map(to_rev.state)
    segment_changes: list[RevisionSegmentChange] = []

    compare_fields = (
        "text",
        "text_original",
        "translations",
        "start",
        "end",
        "profile_id",
        "speaker_id",
        "title",
        "voice",
    )

    for item_id, (label, to_entry) in to_items.items():
        if item_id not in from_items:
            segment_changes.append(
                RevisionSegmentChange(id=item_id, change_type="added", label=label)
            )
            continue
        _, from_entry = from_items[item_id]
        changed = [f for f in compare_fields if from_entry.get(f) != to_entry.get(f)]
        if changed:
            segment_changes.append(
                RevisionSegmentChange(
                    id=item_id,
                    change_type="modified",
                    label=label,
                    fields_changed=changed,
                )
            )

    for item_id, (label, _) in from_items.items():
        if item_id not in to_items:
            segment_changes.append(
                RevisionSegmentChange(id=item_id, change_type="removed", label=label)
            )

    from_audio = {r.path for r in from_rev.audio_refs}
    to_audio = {r.path for r in to_rev.audio_refs}
    missing_on_disk = sorted(r.path for r in to_rev.audio_refs if not r.exists)

    return RevisionCompareResult(
        project_id=project_id,
        from_revision=ProjectRevisionSummary(**from_rev.model_dump(exclude={"state", "audio_refs"})),
        to_revision=ProjectRevisionSummary(**to_rev.model_dump(exclude={"state", "audio_refs"})),
        metadata_changes=metadata_changes,
        segment_changes=segment_changes,
        added_audio=sorted(to_audio - from_audio),
        removed_audio=sorted(from_audio - to_audio),
        missing_audio_on_disk=missing_on_disk,
    )


def restore_revision(project_id: str, revision_id: str) -> RevisionRestoreResult:
    """Restore a project to a saved revision, auto-backing up current dub state first."""
    target = get_revision(project_id, revision_id)
    backup_summary: ProjectRevisionSummary | None = None

    if target.project_kind == "dub":
        current_state = _load_dub_project_state(project_id)
        if current_state is not None:
            backup_summary = create_revision(
                project_id,
                ProjectRevisionCreate(
                    kind="dub",
                    label=f"Auto backup before v{target.revision_number}",
                    note=f"Automatic snapshot before restoring revision {target.revision_number}",
                    source="auto_before_restore",
                    snapshot=current_state,
                ),
            )
            with db_conn() as conn:
                conn.execute(
                    "UPDATE studio_projects SET state_json = ?, updated_at = ? WHERE id = ?",
                    (json.dumps(target.state), time.time(), project_id),
                )
                conn.commit()

    missing_audio = [r.path for r in target.audio_refs if not r.exists]
    return RevisionRestoreResult(
        restored_revision=ProjectRevisionSummary(
            **target.model_dump(exclude={"state", "audio_refs"})
        ),
        backup_revision=backup_summary,
        state=target.state,
        missing_audio=missing_audio,
    )
