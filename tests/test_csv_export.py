"""CSV 导出：BOM、列头、行数、姓名还原、Excel 兼容性。"""

from __future__ import annotations

import csv
import io

from app.services.content import ActionItem, CSV_HEADERS, ExportPayload
from app.services.csv_writer import build_action_items_csv
from tests.helpers import codes_in, csv_rows


def _export(client, draft_id):
    response = client.get(
        f"/api/ops/meeting-summaries/{draft_id}/action-items.csv"
    )
    assert response.status_code == 200, response.text
    return response


def test_first_three_bytes_are_utf8_bom(client, seeded):
    response = _export(client, seeded["confidential"])
    assert response.content[:3] == b"\xef\xbb\xbf"


def test_header_matches_the_scope_columns_exactly(client, seeded):
    rows = csv_rows(_export(client, seeded["confidential"]).content)
    assert rows[0] == list(CSV_HEADERS) == ["任务", "负责人", "截止日期", "优先级", "来源分段"]


def test_one_row_per_action_item_of_the_final_draft(client, seeded):
    rows = csv_rows(_export(client, seeded["confidential"]).content)
    assert len(rows) == 1 + 7


def test_owner_column_has_names_not_codes(client, seeded):
    rows = csv_rows(_export(client, seeded["confidential"]).content)
    owners = [row[1] for row in rows[1:]]
    assert "S2" not in owners
    assert owners[0] == "李文珺（招商一部）"
    assert codes_in("\n".join("\t".join(row) for row in rows)) == []


def test_priority_is_high_medium_low(client, seeded):
    rows = csv_rows(_export(client, seeded["confidential"]).content)
    assert {row[3] for row in rows[1:]} == {"高", "中", "低"}


def test_due_dates_are_iso(client, seeded):
    rows = csv_rows(_export(client, seeded["confidential"]).content)
    for row in rows[1:]:
        assert len(row[2]) == 10
        assert row[2].count("-") == 2


def test_source_section_is_present_for_every_row(client, seeded):
    rows = csv_rows(_export(client, seeded["confidential"]).content)
    sources = {row[4] for row in rows[1:]}
    assert sources == {
        "四、决议第 2 条",
        "四、决议第 3 条",
        "四、决议第 1 条",
        "会后补充",
        "三、要点第 6 条",
        "三、要点第 2 条",
    }


def test_content_decodes_as_utf8_without_replacement_characters(client, seeded):
    content = _export(client, seeded["confidential"]).content
    text = content.decode("utf-8-sig")
    assert "\ufffd" not in text
    assert "完成三家意向会员企业的二次拜访" in text


def test_lines_end_with_crlf_for_excel(client, seeded):
    content = _export(client, seeded["confidential"]).content
    assert b"\r\n" in content
    body = content[3:]
    assert body.count(b"\n") == body.count(b"\r\n")


def test_csv_content_type_and_filename(client, seeded):
    response = _export(client, seeded["confidential"])
    assert response.headers["Content-Type"].startswith("text/csv")
    disposition = response.headers["Content-Disposition"]
    assert 'filename="action-items-MS-2026-1203-r1.csv"' in disposition
    assert "filename*=UTF-8''" in disposition


def test_commas_and_quotes_are_escaped_by_the_writer():
    payload = ExportPayload(
        meeting_no="MS-2026-0001",
        title="示例",
        meeting_at="2026-12-01 10:00",
        location="A",
        host="张三",
        attendees="张三",
        summary="",
        action_items=[
            ActionItem(
                task='确认"联合活动"档期，含场地与物料',
                owner="李文珺",
                due_date="2026-12-12",
                priority="高",
                source_section="四、决议",
            )
        ],
    )
    content = build_action_items_csv(payload)
    rows = list(csv.reader(io.StringIO(content.decode("utf-8-sig"))))
    assert rows[1][0] == '确认"联合活动"档期，含场地与物料'
    assert content.startswith(b"\xef\xbb\xbf")


def test_final_draft_rows_are_used_for_an_older_effective_draft(client, seeded):
    rows = csv_rows(_export(client, seeded["plain_v1"]).content)
    assert len(rows) == 1 + 3
    assert "把会员服务费用结算提前到次月 3 日" in [row[0] for row in rows[1:]]


def test_export_is_stable_between_calls(client, seeded):
    first = _export(client, seeded["confidential"])
    second = _export(client, seeded["confidential"])
    assert first.content == second.content
