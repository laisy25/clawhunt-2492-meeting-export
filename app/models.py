"""数据模型：会后总结草稿与导出审计。

业务表统一带 id(UUID)/org_id/site_id/created_at/created_by/updated_at/deleted_at，
金额本单不涉及；软删除统一用 deleted_at，不做物理删除。
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# PostgreSQL 用 JSONB（可索引、可校验），SQLite 测试时退化成 JSON
JSONType = JSON().with_variant(JSONB(), "postgresql")

DRAFT_STATUSES = ("draft", "pending_review", "effective", "superseded")
EXPORT_FORMATS = ("docx", "csv")
AUDIT_RESULTS = ("exported", "denied")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class OrgScopedMixin:
    """统一业务列。"""

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    created_by: Mapped[str] = mapped_column(String(64), default="system", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class MeetingSummaryDraft(OrgScopedMixin, Base):
    """AI 生成、经复核后才生效的会后总结草稿。

    同一场会议有多轮稿：meeting_id 相同、revision 递增；只有 status=effective 的可以导出，
    导出内容取该链上 revision 最大的 effective 稿（最终稿）。
    """

    __tablename__ = "ops_meeting_summary_draft"
    __table_args__ = (
        UniqueConstraint("org_id", "meeting_id", "revision", name="uq_ops_meeting_revision"),
        CheckConstraint(
            "status IN ('draft', 'pending_review', 'effective', 'superseded')",
            name="ck_ops_meeting_status",
        ),
        Index(
            "ix_ops_meeting_final",
            "org_id",
            "meeting_id",
            "status",
            "revision",
        ),
    )

    meeting_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    meeting_no: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    meeting_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    location: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    host_code: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    attendee_codes: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    has_confidential: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # 发言人代号到姓名的映射，例如 {"S1": "张启明（运营部）"}；导出时由系统还原
    speaker_legend: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    key_points: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    resolutions: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    action_items: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    leads: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    open_questions: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    effective_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class ExportAudit(OrgScopedMixin, Base):
    """每次导出（含被拒绝的导出）写一行审计，供合规复核与对账。"""

    __tablename__ = "ops_export_audit"
    __table_args__ = (
        CheckConstraint(
            "export_format IN ('docx', 'csv')", name="ck_ops_export_format"
        ),
        CheckConstraint(
            "result IN ('exported', 'denied')", name="ck_ops_export_result"
        ),
        Index("ix_ops_export_audit_draft", "draft_id", "created_at"),
    )

    # draft_id 是请求里带的那个草稿；version_used 是真正被渲染的最终稿
    draft_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    version_used: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    meeting_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    export_format: Mapped[str] = mapped_column(String(8), nullable=False)
    result: Mapped[str] = mapped_column(String(16), nullable=False)
    deny_reason: Mapped[str | None] = mapped_column(String(40), nullable=True)
    actor: Mapped[str] = mapped_column(String(64), nullable=False)
    has_confidential: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    watermark_applied: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    byte_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    action_item_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
