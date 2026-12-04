"""导出服务：生效校验、最终稿选取、渲染、审计写入。

两个接口共用这里，保证「只有 effective 能导出」「内容取最终稿」两条规则只有一处实现。
"""

from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import load_settings
from app.errors import ApiError
from app.models import ExportAudit, MeetingSummaryDraft
from app.services.content import ExportPayload, build_payload
from app.services.csv_writer import build_action_items_csv
from app.services.docx_writer import build_document

DOCX_MEDIA = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
CSV_MEDIA = "text/csv; charset=utf-8"

_SAFE_NAME = re.compile(r"[^0-9A-Za-z._-]+")


@dataclass(frozen=True)
class ExportResult:
    content: bytes
    filename: str
    display_name: str
    media_type: str
    sha256: str
    byte_size: int
    draft_id: uuid.UUID
    version_used: uuid.UUID
    meeting_id: uuid.UUID
    revision: int
    audit_id: uuid.UUID
    has_confidential: bool
    watermark_applied: bool
    action_item_count: int


def _safe(meeting_no: str) -> str:
    cleaned = _SAFE_NAME.sub("-", meeting_no).strip("-.")
    return cleaned or "summary"


def _digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


class MeetingSummaryExporter:
    """一次导出 = 一次读 + 一次渲染 + 一行审计。"""

    def __init__(self, session: Session, *, actor: str | None = None,
                 org_id: uuid.UUID | None = None) -> None:
        self._session = session
        self._actor = (actor or "").strip() or load_settings().default_actor
        self._org_id = org_id

    # -- 读 ---------------------------------------------------------------
    def _load(self, draft_id: uuid.UUID) -> MeetingSummaryDraft:
        draft = self._session.get(MeetingSummaryDraft, draft_id)
        if draft is None or draft.deleted_at is not None:
            raise ApiError(
                404,
                "draft_not_found",
                "会后总结草稿不存在或已删除",
                {"draft_id": str(draft_id)},
            )
        if self._org_id is not None and draft.org_id != self._org_id:
            # 越权访问不提示「存在但不属于你」，一律按不存在处理
            raise ApiError(
                404,
                "draft_not_found",
                "会后总结草稿不存在或已删除",
                {"draft_id": str(draft_id)},
            )
        return draft

    def _final_version(self, draft: MeetingSummaryDraft) -> MeetingSummaryDraft:
        rows = self._session.scalars(
            select(MeetingSummaryDraft)
            .where(
                MeetingSummaryDraft.org_id == draft.org_id,
                MeetingSummaryDraft.meeting_id == draft.meeting_id,
                MeetingSummaryDraft.status == "effective",
                MeetingSummaryDraft.deleted_at.is_(None),
            )
            .order_by(
                MeetingSummaryDraft.revision.desc(),
                MeetingSummaryDraft.effective_at.desc(),
            )
        ).all()
        return rows[0] if rows else draft

    # -- 审计 -------------------------------------------------------------
    def _deny(self, draft: MeetingSummaryDraft, fmt: str, reason: str) -> None:
        audit = ExportAudit(
            org_id=draft.org_id,
            site_id=draft.site_id,
            created_by=self._actor,
            draft_id=draft.id,
            version_used=None,
            meeting_id=draft.meeting_id,
            export_format=fmt,
            result="denied",
            deny_reason=reason,
            actor=self._actor,
            has_confidential=bool(draft.has_confidential),
            watermark_applied=False,
        )
        self._session.add(audit)
        self._session.commit()

    def _record(self, draft: MeetingSummaryDraft, final: MeetingSummaryDraft,
                fmt: str, content: bytes, payload: ExportPayload) -> ExportAudit:
        audit = ExportAudit(
            org_id=draft.org_id,
            site_id=draft.site_id,
            created_by=self._actor,
            draft_id=draft.id,
            version_used=final.id,
            meeting_id=final.meeting_id,
            export_format=fmt,
            result="exported",
            deny_reason=None,
            actor=self._actor,
            has_confidential=bool(payload.has_confidential),
            watermark_applied=bool(payload.has_confidential and fmt == "docx"),
            byte_size=len(content),
            sha256=_digest(content),
            action_item_count=len(payload.action_items),
        )
        self._session.add(audit)
        self._session.commit()
        return audit

    # -- 导出 -------------------------------------------------------------
    def export(self, draft_id: uuid.UUID, fmt: str) -> ExportResult:
        draft = self._load(draft_id)
        if draft.status != "effective":
            # 未生效的草稿不允许导出；拒绝也要留痕
            self._deny(draft, fmt, "draft_not_effective")
            raise ApiError(
                409,
                "draft_not_effective",
                "只有已生效（effective）的会后总结可以导出",
                {
                    "draft_id": str(draft.id),
                    "status": draft.status,
                    "required_status": "effective",
                },
            )

        final = self._final_version(draft)
        payload = build_payload(final)
        if fmt == "docx":
            content = build_document(payload, final.updated_at)
            display_name = f"会议纪要-{_safe(final.meeting_no)}-r{final.revision}.docx"
            filename = f"meeting-summary-{_safe(final.meeting_no)}-r{final.revision}.docx"
            media_type = DOCX_MEDIA
        elif fmt == "csv":
            content = build_action_items_csv(payload)
            display_name = f"行动项-{_safe(final.meeting_no)}-r{final.revision}.csv"
            filename = f"action-items-{_safe(final.meeting_no)}-r{final.revision}.csv"
            media_type = CSV_MEDIA
        else:  # pragma: no cover - 路由里只有这两种
            raise ApiError(400, "unsupported_format", f"不支持的导出格式：{fmt}")

        audit = self._record(draft, final, fmt, content, payload)
        return ExportResult(
            content=content,
            filename=filename,
            display_name=display_name,
            media_type=media_type,
            sha256=_digest(content),
            byte_size=len(content),
            draft_id=draft.id,
            version_used=final.id,
            meeting_id=final.meeting_id,
            revision=final.revision,
            audit_id=audit.id,
            has_confidential=bool(payload.has_confidential),
            watermark_applied=bool(payload.has_confidential and fmt == "docx"),
            action_item_count=len(payload.action_items),
        )
