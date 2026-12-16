"""API routes for client-ready Delivery ZIP packages."""
from __future__ import annotations

from pathlib import Path
import threading

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from api.dependencies import require_consumer_reads_admin_writes
from schemas.delivery_package import (
    DeliveryPackageListItem,
    DeliveryPackageRequest,
    DeliveryPackageResponse,
)
from services.delivery_package import (
    DeliveryEmptyPackageError,
    DeliveryPackageError,
    DeliveryPackageNotFoundError,
    DeliveryPreflightBlockedError,
    build_delivery_package,
    list_delivery_packages,
    prune_delivery_packages,
    resolve_delivery_package_file,
)

router = APIRouter(
    prefix="/delivery-packages",
    tags=["Delivery packages"],
    dependencies=[Depends(require_consumer_reads_admin_writes)],
)

_transfer_lock = threading.RLock()
_active_transfers: dict[Path, int] = {}


class _DeliveryArchiveResponse(FileResponse):
    """Keep a retained delivery ZIP alive until its last in-flight download finishes."""

    def __init__(self, path: Path, **kwargs):
        super().__init__(path, **kwargs)
        self.directory = path.parent
        with _transfer_lock:
            _active_transfers[self.directory] = _active_transfers.get(self.directory, 0) + 1

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            with _transfer_lock:
                count = _active_transfers.get(self.directory, 1) - 1
                if count > 0:
                    _active_transfers[self.directory] = count
                else:
                    _active_transfers.pop(self.directory, None)
                prune_delivery_packages(set(_active_transfers.keys()))


@router.post("", response_model=DeliveryPackageResponse)
async def create_delivery_package(body: DeliveryPackageRequest):
    """Build a client delivery ZIP package from project outputs."""
    try:
        return build_delivery_package(body)
    except DeliveryPackageNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DeliveryPreflightBlockedError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "message": str(exc),
                "preflight": exc.report.model_dump(),
            },
        ) from exc
    except DeliveryEmptyPackageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except DeliveryPackageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("", response_model=list[DeliveryPackageListItem])
async def get_delivery_packages():
    """List retained delivery packages."""
    return list_delivery_packages()


@router.get("/{package_id}/download")
async def download_delivery_package(package_id: str):
    """Download a retained delivery ZIP package."""
    try:
        zip_path, filename = resolve_delivery_package_file(package_id)
    except DeliveryPackageNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return _DeliveryArchiveResponse(
        zip_path,
        media_type="application/zip",
        filename=filename,
    )
