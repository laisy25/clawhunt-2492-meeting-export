"""生效门禁：未生效草稿两个导出接口都返回 409；不存在/越权/软删除返回 404。"""

from __future__ import annotations

import uuid

import pytest


@pytest.mark.parametrize("fmt", ["export.docx", "action-items.csv"])
@pytest.mark.parametrize("status_key", ["draft", "pending_review", "superseded"])
def test_non_effective_drafts_return_409(client, seeded, status_key, fmt):
    response = client.get(f"/api/ops/meeting-summaries/{seeded[status_key]}/{fmt}")
    assert response.status_code == 409, response.text
    body = response.json()
    assert body["error"]["code"] == "draft_not_effective"
    assert body["error"]["details"]["required_status"] == "effective"
    assert body["error"]["details"]["draft_id"] == str(seeded[status_key])
    assert "filename" not in response.headers.get("Content-Disposition", "")


@pytest.mark.parametrize("fmt", ["export.docx", "action-items.csv"])
def test_effective_draft_is_exportable(client, seeded, fmt):
    response = client.get(f"/api/ops/meeting-summaries/{seeded['confidential']}/{fmt}")
    assert response.status_code == 200
    assert response.content


def test_missing_draft_returns_404(client, seeded):
    response = client.get(
        f"/api/ops/meeting-summaries/{uuid.uuid4()}/export.docx"
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "draft_not_found"


def test_soft_deleted_draft_returns_404(client, seeded):
    response = client.get(f"/api/ops/meeting-summaries/{seeded['deleted']}/export.docx")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "draft_not_found"


def test_other_org_sees_404_not_403(client, seeded):
    response = client.get(
        f"/api/ops/meeting-summaries/{seeded['confidential']}/export.docx",
        headers={"X-Org-Id": str(uuid.UUID("00000000-0000-4000-8000-00000000dead"))},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "draft_not_found"


def test_matching_org_header_is_accepted(client, seeded, session):
    from app.fixtures import ORG_ID

    response = client.get(
        f"/api/ops/meeting-summaries/{seeded['confidential']}/export.docx",
        headers={"X-Org-Id": str(ORG_ID)},
    )
    assert response.status_code == 200


def test_invalid_org_header_returns_400(client, seeded):
    response = client.get(
        f"/api/ops/meeting-summaries/{seeded['confidential']}/export.docx",
        headers={"X-Org-Id": "not-a-uuid"},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_org_header"


def test_denied_export_does_not_leak_content(client, seeded):
    response = client.get(f"/api/ops/meeting-summaries/{seeded['draft']}/export.docx")
    assert response.status_code == 409
    assert b"PK" != response.content[:2]
    assert response.headers["Content-Type"].startswith("application/json")
