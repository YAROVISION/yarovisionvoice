"""Schemas for Project Revision History (snapshots, diff, restore)."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from schemas.preflight import PreflightProjectKind

RevisionKind = Literal["dub", "audiobook", "stories"]
RevisionSource = Literal["user", "agent", "auto_before_restore"]


class RevisionAudioRef(BaseModel):
    """Reference to a generated audio artifact tracked by a revision."""

    path: str
    sha256: str | None = None
    exists: bool = True


class ProjectRevisionCreate(BaseModel):
    """Request body to create a new revision snapshot."""

    kind: RevisionKind = "dub"
    label: str | None = None
    note: str | None = None
    source: RevisionSource = "user"
    snapshot: dict[str, Any] | None = None


class ProjectRevisionSummary(BaseModel):
    """Lightweight revision metadata returned in lists."""

    id: str
    project_id: str
    project_kind: PreflightProjectKind | RevisionKind
    revision_number: int
    label: str | None = None
    note: str | None = None
    source: RevisionSource
    audio_count: int = 0
    created_at: float


class ProjectRevisionDetail(ProjectRevisionSummary):
    """Full revision record including state snapshot and audio refs."""

    state: dict[str, Any] = Field(default_factory=dict)
    audio_refs: list[RevisionAudioRef] = Field(default_factory=list)


class RevisionSegmentChange(BaseModel):
    """Single changed/added/removed segment or chapter between two revisions."""

    id: str
    change_type: Literal["added", "removed", "modified"]
    label: str | None = None
    fields_changed: list[str] = Field(default_factory=list)


class RevisionCompareResult(BaseModel):
    """Structural diff between two saved revisions."""

    project_id: str
    from_revision: ProjectRevisionSummary
    to_revision: ProjectRevisionSummary
    metadata_changes: list[str] = Field(default_factory=list)
    segment_changes: list[RevisionSegmentChange] = Field(default_factory=list)
    added_audio: list[str] = Field(default_factory=list)
    removed_audio: list[str] = Field(default_factory=list)
    missing_audio_on_disk: list[str] = Field(default_factory=list)


class RevisionRestoreResult(BaseModel):
    """Result returned after restoring a previous project revision."""

    restored_revision: ProjectRevisionSummary
    backup_revision: ProjectRevisionSummary | None = None
    state: dict[str, Any] = Field(default_factory=dict)
    missing_audio: list[str] = Field(default_factory=list)
