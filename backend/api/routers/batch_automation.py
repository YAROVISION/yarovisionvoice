"""API routes for Batch Automation presets and run reports."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse

from api.dependencies import require_consumer_reads_admin_writes
from schemas.batch_automation import (
    BatchPreset,
    BatchPresetCreate,
    BatchReportFormat,
    BatchRunReport,
    BatchRunReportListItem,
    BatchRunReportRequest,
)
from services.batch_automation import (
    BatchAutomationError,
    BatchAutomationNotFoundError,
    build_batch_report,
    delete_preset,
    list_batch_reports,
    list_presets,
    resolve_report_file,
    save_preset,
)

router = APIRouter(
    prefix="/batch",
    tags=["Batch automation"],
    dependencies=[Depends(require_consumer_reads_admin_writes)],
)


@router.get("/presets", response_model=list[BatchPreset])
async def get_batch_presets():
    """List saved batch processing presets."""
    return list_presets()


@router.post("/presets", response_model=BatchPreset)
async def upsert_batch_preset(body: BatchPresetCreate):
    """Create or update a batch processing preset."""
    try:
        return save_preset(body)
    except BatchAutomationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/presets/{preset_id}")
async def remove_batch_preset(preset_id: str):
    """Delete a saved batch preset."""
    if not delete_preset(preset_id):
        raise HTTPException(status_code=404, detail="Batch preset not found")
    return {"deleted": True}


@router.post("/reports", response_model=BatchRunReport)
async def create_batch_report(body: BatchRunReportRequest):
    """Generate and persist a JSON/CSV/HTML batch run report."""
    return build_batch_report(body)


@router.get("/reports", response_model=list[BatchRunReportListItem])
async def get_batch_reports():
    """List retained batch run reports."""
    return list_batch_reports()


@router.get("/reports/{report_id}/download")
async def download_batch_report(
    report_id: str,
    format: BatchReportFormat = Query("json"),
):
    """Download a persisted batch run report as JSON, CSV, or HTML."""
    try:
        file_path, filename, media_type = resolve_report_file(report_id, format)
    except BatchAutomationNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return FileResponse(file_path, media_type=media_type, filename=filename)
