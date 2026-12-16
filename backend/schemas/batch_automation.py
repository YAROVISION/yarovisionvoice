"""Schemas for Batch Automation: presets, naming templates, and run reports."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

BatchReportFormat = Literal["json", "csv", "html"]
DEFAULT_NAMING_TEMPLATE = "{project}_{speaker}_{index}"


class BatchPresetCreate(BaseModel):
    """Payload to create or update a reusable batch processing preset."""

    id: str | None = None
    name: str
    description: str | None = None
    project_name: str | None = None
    target_langs: list[str] = Field(default_factory=lambda: ["es"])
    voice_id: str | None = None
    naming_template: str = DEFAULT_NAMING_TEMPLATE
    separate_background: bool = True
    watch_rule: dict[str, Any] | None = None


class BatchPreset(BatchPresetCreate):
    """Persisted batch processing preset."""

    id: str
    created_at: float
    updated_at: float


class BatchRunReportRequest(BaseModel):
    """Request to generate a JSON/CSV/HTML report for batch jobs."""

    job_ids: list[str] | None = None
    project_name: str | None = None
    preset_id: str | None = None
    naming_template: str | None = None


class BatchRunReportItem(BaseModel):
    """Single job row inside a batch run report (no OS paths or secrets)."""

    job_id: str
    input_name: str
    output_name: str
    status: str
    target_langs: list[str]
    voice_id: str | None = None
    duration_s: float | None = None
    error_summary: str | None = None


class BatchRunReportSummary(BaseModel):
    """Aggregated counts and duration for a batch run report."""

    total: int
    done: int
    failed: int
    cancelled: int
    running: int
    pending: int
    total_duration_s: float


class BatchRunReport(BaseModel):
    """Structured batch run report persisted as JSON, CSV, and HTML."""

    report_id: str
    created_at: float
    project_name: str
    preset_name: str | None = None
    naming_template: str
    summary: BatchRunReportSummary
    items: list[BatchRunReportItem]
    download_urls: dict[str, str]


class BatchRunReportListItem(BaseModel):
    """Summary item when listing retained batch run reports."""

    report_id: str
    created_at: float
    project_name: str
    total: int
    done: int
    failed: int
    download_urls: dict[str, str]
