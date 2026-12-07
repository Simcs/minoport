"""구글 시트(CSV/XLSX) 미리보기 및 원자적 이관 라우터."""
from __future__ import annotations

from dataclasses import asdict
import json
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from sqlalchemy.orm import Session

from app.core.deps import get_current_admin, get_db
from app.models import AdminUser
from app.schemas.sheet_import import SheetExecuteOut, SheetPreviewOut
from app.services.sheet_import_export_service import SheetImportExportService

router = APIRouter(prefix="/api/data/sheet-import", tags=["sheet-import"])


def _format_error(err: dict) -> str:
    row = err.get("row", "?")
    col = err.get("column", "")
    msg = err.get("message", str(err))
    return f"행 {row} ({col}): {msg}" if col else f"행 {row}: {msg}"


@router.post("/preview", response_model=SheetPreviewOut)
async def preview_sheet_import(
    file: UploadFile = File(...),
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    data = await file.read()
    res, summary = SheetImportExportService(db).preview_sheet_import(data, file.filename or "")
    return SheetPreviewOut(
        portfolios=[asdict(p) for p in res.portfolios],
        accounts=[asdict(a) for a in res.accounts],
        snapshots=[asdict(s) for s in res.snapshots],
        snapshot_count=len(res.snapshots),
        summary=summary,
        warnings=res.warnings,
        errors=[_format_error(e) for e in res.errors],
        error_details=res.errors,
    )


@router.post("/execute", response_model=SheetExecuteOut)
async def execute_sheet_import(
    file: UploadFile = File(...),
    mode: str = Form("REPLACE"),
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    data = await file.read()
    result = SheetImportExportService(db).execute_sheet_import(data, file.filename or "", mode)
    return SheetExecuteOut(**result)


export_router = APIRouter(prefix="/api/data", tags=["data-export"])


@export_router.get("/export")
def export_backup_data(
    format: Literal["json", "csv"] = Query(default="json"),
    target: Literal["all", "holdings", "snapshots", "trades"] = Query(default="all"),
    _: AdminUser = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    svc = SheetImportExportService(db)
    if format == "json":
        payload = svc.export_backup_json()
        raw = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        return Response(
            content=raw,
            media_type="application/json; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="minoport-backup.json"'},
        )
    content, media_type, filename = svc.export_backup_csv(target=target)
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
