"""API routes for Project Revision History (snapshots, diff, restore)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from api.dependencies import require_consumer_reads_admin_writes
from schemas.revisions import (
    ProjectRevisionCreate,
    ProjectRevisionDetail,
    ProjectRevisionSummary,
    RevisionCompareResult,
    RevisionRestoreResult,
)
from services.project_revisions import (
    RevisionNotFoundError,
    compare_revisions,
    create_revision,
    delete_revision,
    get_revision,
    list_revisions,
    restore_revision,
)

router = APIRouter(
    prefix="/projects/{project_id}/revisions",
    tags=["Project revisions"],
    dependencies=[Depends(require_consumer_reads_admin_writes)],
)


@router.get("", response_model=list[ProjectRevisionSummary])
async def list_project_revisions(project_id: str):
    """List saved revisions for a project sorted newest-first."""
    return list_revisions(project_id)


@router.post("", response_model=ProjectRevisionSummary)
async def create_project_revision(project_id: str, body: ProjectRevisionCreate):
    """Create a new revision snapshot for a project."""
    try:
        return create_revision(project_id, body)
    except RevisionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/compare", response_model=RevisionCompareResult)
async def compare_project_revisions(
    project_id: str,
    from_id: str = Query(..., description="Base revision ID"),
    to_id: str = Query(..., description="Target revision ID"),
):
    """Compare two saved revisions of a project."""
    try:
        return compare_revisions(project_id, from_id, to_id)
    except RevisionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{revision_id}", response_model=ProjectRevisionDetail)
async def get_project_revision(project_id: str, revision_id: str):
    """Get a single revision including its state snapshot and audio refs."""
    try:
        return get_revision(project_id, revision_id)
    except RevisionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{revision_id}/restore", response_model=RevisionRestoreResult)
async def restore_project_revision(project_id: str, revision_id: str):
    """Restore a project to a saved revision (creating an automatic backup first)."""
    try:
        return restore_revision(project_id, revision_id)
    except RevisionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/{revision_id}")
async def delete_project_revision(project_id: str, revision_id: str):
    """Delete a saved revision by ID."""
    if not delete_revision(project_id, revision_id):
        raise HTTPException(status_code=404, detail="Revision not found")
    return {"deleted": True}
