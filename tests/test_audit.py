"""审计：每次导出（含被拒绝）留一行，字段可对账。"""

from __future__ import annotations

import hashlib
import uuid

import pytest
from sqlalchemy import select

from app.models import ExportAudit


@pytest.fixture()
def audits(session_factory):
    def _read():
        with session_factory() as db:
            return list(
                db.scalars(
                    select(ExportAudit).order_by(ExportAudit.created_at, ExportAudit.id)
                )
            )

    return _read


def _get(client, draft_id, fmt, headers=None):
    return client.get(
        f"/api/ops/meeting-summaries/{draft_id}/{fmt}", headers=headers or {}
    )


def test_docx_export_writes_one_audit_row(client, seeded, audits):
    response = _get(client, seeded["confidential"], "export.docx",
                    {"X-Operator": "ops-zhang"})
    assert response.status_code == 200
    rows = audits()
    assert len(rows) == 1
    row = rows[0]
    assert row.result == "exported"
    assert row.export_format == "docx"
    assert row.actor == "ops-zhang"
    assert row.draft_id == seeded["confidential"]
    assert row.version_used == seeded["confidential"]
    assert row.meeting_id
    assert row.has_confidential is True
    assert row.watermark_applied is True
    assert row.byte_size == len(response.content)
    assert row.sha256 == hashlib.sha256(response.content).hexdigest()
    assert row.action_item_count == 7
    assert str(row.id) == response.headers["X-Export-Audit-Id"]


def test_csv_export_writes_audit_without_watermark(client, seeded, audits):
    response = _get(client, seeded["confidential"], "action-items.csv")
    assert response.status_code == 200
    row = audits()[0]
    assert row.export_format == "csv"
    assert row.result == "exported"
    assert row.watermark_applied is False
    assert row.byte_size == len(response.content)
    assert row.action_item_count == 7


def test_denied_export_is_audited_with_reason(client, seeded, audits):
    response = _get(client, seeded["draft"], "export.docx")
    assert response.status_code == 409
    row = audits()[0]
    assert row.result == "denied"
    assert row.deny_reason == "draft_not_effective"
    assert row.version_used is None
    assert row.byte_size is None
    assert row.sha256 is None
    assert row.draft_id == seeded["draft"]


def test_not_found_export_writes_no_audit(client, seeded, audits):
    response = _get(client, uuid.uuid4(), "export.docx")
    assert response.status_code == 404
    assert audits() == []


def test_each_export_writes_its_own_row(client, seeded, audits):
    _get(client, seeded["confidential"], "export.docx")
    _get(client, seeded["confidential"], "action-items.csv")
    _get(client, seeded["confidential"], "export.docx")
    rows = audits()
    assert len(rows) == 3
    assert [row.export_format for row in rows] == ["docx", "csv", "docx"]


def test_default_actor_comes_from_configuration(client, seeded, audits):
    _get(client, seeded["confidential"], "export.docx")
    assert audits()[0].actor == "ops-console"


def test_operator_header_overrides_actor(client, seeded, audits):
    _get(client, seeded["confidential"], "action-items.csv", {"X-Operator": "ops-li"})
    assert audits()[0].actor == "ops-li"


def test_audit_keeps_org_and_site_from_the_draft(client, seeded, audits, session):
    from app.fixtures import ORG_ID, SITE_A

    _get(client, seeded["confidential"], "export.docx")
    row = audits()[0]
    assert row.org_id == ORG_ID
    assert row.site_id == SITE_A
