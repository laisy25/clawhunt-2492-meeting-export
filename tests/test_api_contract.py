"""HTTP 契约：路由、OpenAPI、响应头、健康检查。"""

from __future__ import annotations

import hashlib
import uuid


def test_healthz(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "ops-meeting-summary-export",
    }


def test_openapi_lists_both_export_paths(client):
    spec = client.get("/openapi.json").json()
    paths = spec["paths"]
    assert "/api/ops/meeting-summaries/{draft_id}/export.docx" in paths
    assert "/api/ops/meeting-summaries/{draft_id}/action-items.csv" in paths
    docx_op = paths["/api/ops/meeting-summaries/{draft_id}/export.docx"]["get"]
    assert "409" in docx_op["responses"]
    assert "404" in docx_op["responses"]


def test_export_sets_no_store_cache_control(client, seeded):
    response = client.get(
        f"/api/ops/meeting-summaries/{seeded['confidential']}/export.docx"
    )
    assert response.headers["Cache-Control"] == "no-store"


def test_export_version_headers_are_consistent(client, seeded):
    response = client.get(
        f"/api/ops/meeting-summaries/{seeded['confidential']}/action-items.csv"
    )
    assert response.headers["X-Export-Version"] == "r1"
    assert uuid.UUID(response.headers["X-Export-Version-Id"]) == seeded["confidential"]
    assert response.headers["X-Export-Sha256"] == hashlib.sha256(
        response.content
    ).hexdigest()
    assert int(response.headers["Content-Length"]) == len(response.content)


def test_unknown_draft_returns_json_error_shape(client):
    response = client.get(f"/api/ops/meeting-summaries/{uuid.uuid4()}/action-items.csv")
    assert response.status_code == 404
    body = response.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message", "details"}
    assert body["error"]["code"] == "draft_not_found"
