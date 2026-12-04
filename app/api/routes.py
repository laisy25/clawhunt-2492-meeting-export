"""两个导出接口。

GET /api/ops/meeting-summaries/{draft_id}/export.docx
GET /api/ops/meeting-summaries/{draft_id}/action-items.csv

只有 effective 草稿可导出，否则 409；导出内容取同一 meeting 链上的最终稿。
每次导出（含被拒绝的）都写审计。
"""

from __future__ import annotations

import uuid
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import ApiError
from app.services.export_service import (
    CSV_MEDIA,
    DOCX_MEDIA,
    ExportResult,
    MeetingSummaryExporter,
)

router = APIRouter(prefix="/api/ops/meeting-summaries", tags=["ops-meeting-summaries"])

_ERRORS = {
    404: {"description": "草稿不存在或已软删除"},
    409: {"description": "草稿未生效（非 effective）"},
}


def _org_id(request: Request) -> uuid.UUID | None:
    raw = (request.headers.get("X-Org-Id") or "").strip()
    if not raw:
        return None
    try:
        return uuid.UUID(raw)
    except ValueError as exc:
        raise ApiError(400, "invalid_org_header", "X-Org-Id 不是合法 UUID") from exc


def _actor(request: Request) -> str:
    return (request.headers.get("X-Operator") or "").strip()


def _respond(request: Request, db: Session, draft_id: uuid.UUID, fmt: str) -> Response:
    exporter = MeetingSummaryExporter(
        db, actor=_actor(request), org_id=_org_id(request)
    )
    result: ExportResult = exporter.export(draft_id, fmt)
    disposition = (
        f'attachment; filename="{result.filename}"; '
        f"filename*=UTF-8''{quote(result.display_name)}"
    )
    return Response(
        content=result.content,
        media_type=result.media_type,
        headers={
            "Content-Disposition": disposition,
            "Content-Length": str(result.byte_size),
            "X-Export-Audit-Id": str(result.audit_id),
            "X-Export-Version": f"r{result.revision}",
            "X-Export-Version-Id": str(result.version_used),
            "X-Export-Sha256": result.sha256,
            "X-Export-Confidential": "true" if result.has_confidential else "false",
            "X-Export-Watermark": "true" if result.watermark_applied else "false",
            "Cache-Control": "no-store",
        },
    )


@router.get(
    "/{draft_id}/export.docx",
    summary="导出内部纪要 Word（仅 effective）",
    response_class=Response,
    responses={
        200: {"content": {DOCX_MEDIA: {}}, "description": "Word 文件"},
        **_ERRORS,
    },
)
def export_docx(
    draft_id: uuid.UUID, request: Request, db: Session = Depends(get_db)
) -> Response:
    return _respond(request, db, draft_id, "docx")


@router.get(
    "/{draft_id}/action-items.csv",
    summary="导出行动项 CSV（仅 effective，UTF-8 BOM）",
    response_class=Response,
    responses={200: {"content": {CSV_MEDIA: {}}}, **_ERRORS},
)
def export_action_items_csv(
    draft_id: uuid.UUID, request: Request, db: Session = Depends(get_db)
) -> Response:
    return _respond(request, db, draft_id, "csv")
