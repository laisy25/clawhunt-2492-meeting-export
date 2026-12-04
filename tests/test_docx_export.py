"""Word 导出：页眉、章节顺序、姓名还原、行动项表、水印、文件名与响应头。"""

from __future__ import annotations

import hashlib
import io
import zipfile

import pytest

from app.fixtures import LEGEND
from app.services.docx_writer import HEADER_NOTE, WATERMARK_TEXT
from tests.helpers import codes_in, document_text, find_table, table_rows

DOCX_MEDIA = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
SECTION_ORDER = (
    "一、会议信息",
    "二、概要",
    "三、要点",
    "四、决议",
    "五、行动项表",
    "六、对接线索",
    "七、待确认问题",
)


def _export(client, draft_id, headers=None):
    response = client.get(
        f"/api/ops/meeting-summaries/{draft_id}/export.docx", headers=headers or {}
    )
    assert response.status_code == 200, response.text
    return response


def test_export_returns_word_content_type_and_headers(client, seeded):
    response = _export(client, seeded["confidential"])
    assert response.headers["Content-Type"] == DOCX_MEDIA
    disposition = response.headers["Content-Disposition"]
    assert disposition.startswith("attachment;")
    assert 'filename="meeting-summary-MS-2026-1203-r1.docx"' in disposition
    assert "filename*=UTF-8''" in disposition
    assert response.headers["X-Export-Version"] == "r1"
    assert response.headers["X-Export-Confidential"] == "true"
    assert response.headers["X-Export-Watermark"] == "true"
    assert response.headers["X-Export-Sha256"] == hashlib.sha256(response.content).hexdigest()
    assert response.headers["X-Export-Audit-Id"]


def test_payload_is_a_valid_docx_package(client, seeded):
    response = _export(client, seeded["confidential"])
    with zipfile.ZipFile(io.BytesIO(response.content)) as package:
        names = package.namelist()
    assert "word/document.xml" in names
    assert "word/header1.xml" in names
    assert "[Content_Types].xml" in names


def test_page_header_says_internal_minutes_not_for_external(client, seeded, docx_of):
    _, document = docx_of(seeded["confidential"])
    header_paragraphs = [
        paragraph.text for paragraph in document.sections[0].header.paragraphs
    ]
    assert HEADER_NOTE in header_paragraphs


def test_sections_appear_in_the_required_order(client, seeded, docx_of):
    _, document = docx_of(seeded["confidential"])
    texts = [paragraph.text.strip() for paragraph in document.paragraphs]
    positions = []
    for title in SECTION_ORDER:
        assert title in texts, f"缺少章节 {title}"
        positions.append(texts.index(title))
    assert positions == sorted(positions), "章节顺序与 scope 不一致"


def test_meeting_info_table_carries_id_time_and_location(client, seeded, docx_of):
    _, document = docx_of(seeded["confidential"])
    table = find_table(document, "会议编号")
    rows = dict(table_rows(table))
    assert rows["会议编号"] == "MS-2026-1203"
    assert rows["会议时间"] == "2026-12-03 14:00"
    assert rows["会议地点"] == "A 座 3 层 会员空间·云杉厅"
    assert rows["密级"] == "内部·含不公开内容"


def test_action_table_uses_the_four_required_columns(client, seeded, docx_of):
    _, document = docx_of(seeded["confidential"])
    table = find_table(document, "任务")
    assert table_rows(table)[0] == ["任务", "负责人", "截止", "优先级"]


def test_action_table_has_one_row_per_action_item(client, seeded, docx_of):
    _, document = docx_of(seeded["confidential"])
    table = find_table(document, "任务")
    assert len(table_rows(table)) == 1 + 7


def test_owner_column_uses_legend_names_instead_of_codes(client, seeded, docx_of):
    _, document = docx_of(seeded["confidential"])
    rows = table_rows(find_table(document, "任务"))[1:]
    owners = [row[1] for row in rows]
    assert owners == [
        "李文珺（招商一部）",
        "王海栋（会员服务部）",
        "张启明（运营部）",
        "赵宁（品牌市场部）",
        "陈思远（数字化组）",
        "周雨桐（财务部）",
        "李文珺（招商一部）",
    ]
    assert all(name in LEGEND.values() for name in owners)


def test_document_contains_no_speaker_codes_anywhere(client, seeded, docx_of):
    _, document = docx_of(seeded["confidential"])
    text = document_text(document)
    assert codes_in(text) == [], f"导出文件里仍有代号：{codes_in(text)}"


def test_host_and_attendees_are_restored_from_legend(client, seeded, docx_of):
    _, document = docx_of(seeded["confidential"])
    rows = dict(table_rows(find_table(document, "会议编号")))
    assert rows["主持人"] == "张启明（运营部）"
    assert rows["参会人"] == "、".join(LEGEND.values())


def test_inline_codes_in_resolutions_are_restored(client, seeded, docx_of):
    _, document = docx_of(seeded["confidential"])
    text = document_text(document)
    assert "由李文珺（招商一部）牵头" in text
    assert "由张启明（运营部）复核" in text


def test_priority_column_is_normalized_to_high_medium_low(client, seeded, docx_of):
    _, document = docx_of(seeded["confidential"])
    rows = table_rows(find_table(document, "任务"))[1:]
    assert {row[3] for row in rows} == {"高", "中", "低"}


def test_due_dates_are_iso_dates(client, seeded, docx_of):
    _, document = docx_of(seeded["confidential"])
    rows = table_rows(find_table(document, "任务"))[1:]
    for row in rows:
        assert len(row[2]) == 10 and row[2][4] == "-" and row[2][7] == "-"


def test_confidential_export_carries_watermark_on_the_header(client, seeded, docx_of):
    _, document = docx_of(seeded["confidential"])
    header_xml = document.sections[0].header.part.blob.decode("utf-8")
    assert "textpath" in header_xml
    assert f'string="{WATERMARK_TEXT}"' in header_xml
    assert "rotation:-45" in header_xml.replace(" ", "")


def test_non_confidential_export_has_no_watermark(client, seeded, docx_of):
    _, document = docx_of(seeded["plain_v2"])
    header_xml = document.sections[0].header.part.blob.decode("utf-8")
    assert "textpath" not in header_xml
    assert WATERMARK_TEXT not in header_xml


def test_plain_export_reports_watermark_false(client, seeded):
    response = _export(client, seeded["plain_v2"])
    assert response.headers["X-Export-Watermark"] == "false"
    assert response.headers["X-Export-Confidential"] == "false"


def test_empty_section_renders_placeholder_not_missing_heading(client, seeded, docx_of):
    _, document = docx_of(seeded["plain_v2"])
    texts = [paragraph.text.strip() for paragraph in document.paragraphs]
    index = texts.index("六、对接线索")
    assert texts[index + 1] == "（无）"


def test_export_is_byte_identical_when_repeated(client, seeded):
    first = _export(client, seeded["confidential"])
    second = _export(client, seeded["confidential"])
    assert first.content == second.content
    assert first.headers["X-Export-Sha256"] == second.headers["X-Export-Sha256"]


def test_core_properties_mark_the_document_internal(client, seeded, docx_of):
    _, document = docx_of(seeded["confidential"])
    assert document.core_properties.subject == HEADER_NOTE
    assert document.core_properties.author == "会员空间平台 · 运营辅助"


def test_csv_export_does_not_carry_watermark_header(client, seeded):
    response = client.get(
        f"/api/ops/meeting-summaries/{seeded['confidential']}/action-items.csv"
    )
    assert response.status_code == 200
    assert response.headers["X-Export-Watermark"] == "false"
