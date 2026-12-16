"""Schemas for client-ready Delivery ZIP packages."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from schemas.preflight import PreflightProjectKind, PreflightReport

DeliverySubtitleFormat = Literal["srt", "vtt"]
DeliveryFileKind = Literal["audio", "subtitles", "notes", "manifest"]


class DeliveryPackageFileEntry(BaseModel):
    """Metadata and SHA-256 digest for a file inside a delivery package."""

    archive_path: str
    kind: DeliveryFileKind
    size_bytes: int
    sha256: str


class DeliveryManifest(BaseModel):
    """Machine-readable manifest written to manifest.json inside the ZIP."""

    format: Literal["yarovision.delivery"] = "yarovision.delivery"
    version: int = 1
    created_at: float
    project_id: str | None = None
    project_name: str
    project_kind: PreflightProjectKind
    preflight_status: Literal["passed", "warnings", "skipped"]
    files: list[DeliveryPackageFileEntry]


class DeliveryPackageRequest(BaseModel):
    """Request body for building a client delivery ZIP package."""

    kind: PreflightProjectKind
    project_id: str | None = None
    project_name: str | None = None
    snapshot: dict[str, Any] = Field(default_factory=dict)
    include_audio: bool = True
    subtitle_formats: list[DeliverySubtitleFormat] = Field(default_factory=lambda: ["srt", "vtt"])
    include_notes: bool = True
    notes: str | None = None
    run_preflight: bool = True
    allow_warnings: bool = True


class DeliveryPackageResponse(BaseModel):
    """Result returned after building a client delivery ZIP package."""

    package_id: str
    filename: str
    size_bytes: int
    download_url: str
    manifest: DeliveryManifest
    preflight: PreflightReport | None = None


class DeliveryPackageListItem(BaseModel):
    """Summary entry for a retained delivery package on disk."""

    package_id: str
    filename: str
    size_bytes: int
    created_at: float
    project_name: str
    project_kind: PreflightProjectKind
    download_url: str
