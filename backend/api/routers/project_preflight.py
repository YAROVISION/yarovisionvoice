"""API routes for offline Project Preflight validation."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from api.dependencies import require_consumer_reads_admin_writes
from schemas.preflight import PreflightReport, PreflightRequest
from services.project_preflight import (
    preflight_snapshot,
    preflight_stored_dub_project,
)

router = APIRouter(dependencies=[Depends(require_consumer_reads_admin_writes)])


@router.post("/projects/preflight", response_model=PreflightReport)
async def check_project_snapshot_preflight(body: PreflightRequest):
    """Run local preflight checks on an unsaved project snapshot."""
    return preflight_snapshot(body)


@router.get("/projects/{project_id}/preflight", response_model=PreflightReport)
async def check_stored_project_preflight(project_id: str):
    """Run local preflight checks on a persisted Dub project in studio_projects."""
    report = preflight_stored_dub_project(project_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return report
