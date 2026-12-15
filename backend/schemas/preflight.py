"""Schemas for local offline Project Preflight validation."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

PreflightSeverity = Literal["error", "warning", "info"]
PreflightCategory = Literal["files", "jobs", "voices", "captions", "naming"]
PreflightProjectKind = Literal["dub", "audiobook", "stories", "batch"]
PreflightAction = Literal[
    "locate",
    "regenerate",
    "reassign_voice",
    "rename",
    "retry_job",
    "relink_media",
]
PreflightTargetKind = Literal[
    "segment",
    "chapter",
    "line",
    "voice",
    "job",
    "asset",
    "export",
]


class PreflightTarget(BaseModel):
    """Coordinates identifying the item affected by a preflight issue."""

    kind: PreflightTargetKind
    id: str | None = None
    index: int | None = None
    language: str | None = None
    label: str | None = None


class PreflightIssue(BaseModel):
    """Single actionable finding produced by Project Preflight."""

    id: str
    code: str
    severity: PreflightSeverity
    category: PreflightCategory
    message_key: str
    message_params: dict[str, str | int | float] = Field(default_factory=dict)
    target: PreflightTarget | None = None
    action: PreflightAction | None = None


class PreflightSummary(BaseModel):
    """Aggregated readiness counts and export gate flag."""

    ok: bool
    blocking: bool
    error_count: int
    warning_count: int
    info_count: int
    checked_at: float


class PreflightReport(BaseModel):
    """Complete preflight report returned by backend validation endpoints."""

    project_id: str | None = None
    project_kind: PreflightProjectKind
    project_name: str
    summary: PreflightSummary
    issues: list[PreflightIssue]


class PreflightRequest(BaseModel):
    """Request body for validating an unsaved client project snapshot."""

    kind: PreflightProjectKind
    project_id: str | None = None
    project_name: str | None = None
    snapshot: dict[str, Any] = Field(default_factory=dict)
