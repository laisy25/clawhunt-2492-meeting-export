"""最终稿：请求老版本 effective 草稿时，导出的必须是同链上最新 effective 稿。

并且门禁只看被请求的那一稿：链上存在 effective 兄弟稿，也不能让未生效的稿子导出。
"""

from __future__ import annotations

from app.fixtures import plain_v1
from app.models import MeetingSummaryDraft
from app.services.content import build_payload
from tests.helpers import document_from_bytes, document_text


def test_older_effective_draft_exports_the_newest_version(client, seeded, session):
    response = client.get(
        f"/api/ops/meeting-summaries/{seeded['plain_v1']}/export.docx"
    )
    assert response.status_code == 200
    assert response.headers["X-Export-Version"] == "r2"
    assert response.headers["X-Export-Version-Id"] == str(seeded["plain_v2"])

    document = document_from_bytes(response.content)
    text = document_text(document)
    assert "提前两天" in text  # 只有 r2 的概要里有
    assert "把会员服务费用结算提前到次月 3 日" in text


def test_both_entry_points_produce_the_same_bytes(client, seeded):
    via_old = client.get(f"/api/ops/meeting-summaries/{seeded['plain_v1']}/export.docx")
    via_new = client.get(f"/api/ops/meeting-summaries/{seeded['plain_v2']}/export.docx")
    assert via_old.content == via_new.content


def test_audit_distinguishes_requested_draft_from_used_version(client, seeded, session):
    from sqlalchemy import select

    from app.models import ExportAudit

    client.get(f"/api/ops/meeting-summaries/{seeded['plain_v1']}/export.docx")
    row = session.scalars(select(ExportAudit)).all()[0]
    assert row.draft_id == seeded["plain_v1"]
    assert row.version_used == seeded["plain_v2"]


def test_non_effective_draft_cannot_ride_on_an_effective_sibling(
    client, seeded, session
):
    import uuid

    pending_id = seeded["pending_review"]
    pending = session.get(MeetingSummaryDraft, pending_id)
    sibling = plain_v1()
    sibling.id = uuid.uuid5(uuid.NAMESPACE_URL, "clawhunt-2492/sibling-effective")
    sibling.meeting_id = pending.meeting_id
    sibling.revision = 2
    sibling.status = "effective"
    session.add(sibling)
    session.commit()

    response = client.get(f"/api/ops/meeting-summaries/{pending_id}/export.docx")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "draft_not_effective"


def test_payload_builder_resolves_every_field_of_the_confidential_draft(session):
    from app.fixtures import confidential_draft

    payload = build_payload(confidential_draft())
    assert payload.has_confidential is True
    assert payload.host == "张启明（运营部）"
    assert payload.attendees.count("、") == 5
    assert [item.owner for item in payload.action_items][0] == "李文珺（招商一部）"
    assert payload.action_items[0].due_date == "2026-12-12"
    assert all(item.owner.startswith("S") is False for item in payload.action_items)
    assert payload.open_questions and len(payload.open_questions) == 4
    assert not any("未在 speaker_legend 登记" in question for question in payload.open_questions)
