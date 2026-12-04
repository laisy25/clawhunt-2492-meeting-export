"""会后总结草稿与导出审计

Revision ID: 0001
Revises:
Create Date: 2026-12-05
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | None = None
depends_on: str | None = None

JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "ops_meeting_summary_draft",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("org_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("site_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("meeting_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("meeting_no", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("meeting_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("location", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("host_code", sa.String(length=16), nullable=False, server_default=""),
        sa.Column("attendee_codes", JSON_TYPE, nullable=False, server_default="[]"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="draft"),
        sa.Column("has_confidential", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("speaker_legend", JSON_TYPE, nullable=False, server_default="{}"),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("key_points", JSON_TYPE, nullable=False, server_default="[]"),
        sa.Column("resolutions", JSON_TYPE, nullable=False, server_default="[]"),
        sa.Column("action_items", JSON_TYPE, nullable=False, server_default="[]"),
        sa.Column("leads", JSON_TYPE, nullable=False, server_default="[]"),
        sa.Column("open_questions", JSON_TYPE, nullable=False, server_default="[]"),
        sa.Column("effective_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("created_by", sa.String(length=64), nullable=False, server_default="system"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('draft', 'pending_review', 'effective', 'superseded')",
            name="ck_ops_meeting_status",
        ),
        sa.UniqueConstraint("org_id", "meeting_id", "revision", name="uq_ops_meeting_revision"),
    )
    op.create_index(
        "ix_ops_meeting_final",
        "ops_meeting_summary_draft",
        ["org_id", "meeting_id", "status", "revision"],
    )

    op.create_table(
        "ops_export_audit",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("org_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("site_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("draft_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("version_used", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("meeting_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("export_format", sa.String(length=8), nullable=False),
        sa.Column("result", sa.String(length=16), nullable=False),
        sa.Column("deny_reason", sa.String(length=40), nullable=True),
        sa.Column("actor", sa.String(length=64), nullable=False),
        sa.Column("has_confidential", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("watermark_applied", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("byte_size", sa.Integer(), nullable=True),
        sa.Column("sha256", sa.String(length=64), nullable=True),
        sa.Column("action_item_count", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("created_by", sa.String(length=64), nullable=False, server_default="system"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("export_format IN ('docx', 'csv')", name="ck_ops_export_format"),
        sa.CheckConstraint("result IN ('exported', 'denied')", name="ck_ops_export_result"),
    )
    op.create_index(
        "ix_ops_export_audit_draft", "ops_export_audit", ["draft_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_ops_export_audit_draft", table_name="ops_export_audit")
    op.drop_table("ops_export_audit")
    op.drop_index("ix_ops_meeting_final", table_name="ops_meeting_summary_draft")
    op.drop_table("ops_meeting_summary_draft")
