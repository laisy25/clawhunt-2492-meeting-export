"""发言人代号还原的单元用例：映射、未登记、误伤排查。"""

from __future__ import annotations

from app.services.legend import Legend, normalize_legend


def test_legend_keys_are_normalized_to_upper_s_number():
    legend = normalize_legend({"s1": "张三", "S02": "李四", "x9": "王五", "S3": "  "})
    assert legend == {"S1": "张三", "S2": "李四"}


def test_name_for_resolves_registered_code():
    legend = Legend({"S2": "李文珺（招商一部）"})
    assert legend.name_for("S2") == "李文珺（招商一部）"
    assert legend.unresolved == set()


def test_name_for_records_unregistered_code():
    legend = Legend({"S1": "张启明（运营部）"})
    assert legend.name_for("S9") is None
    assert legend.unresolved == {"S9"}


def test_resolve_text_replaces_inline_codes_and_tightens_chinese_spacing():
    legend = Legend({"S2": "李文珺（招商一部）"})
    assert legend.resolve_text("由 S2 牵头，12 月 12 日前完成拜访。") == (
        "由李文珺（招商一部）牵头，12 月 12 日前完成拜访。"
    )


def test_resolve_text_handles_two_digit_and_zero_padded_codes():
    legend = Legend({"S2": "李文珺", "S12": "陈思远"})
    assert legend.resolve_text("S02 与 S12 共同跟进") == "李文珺与陈思远共同跟进"


def test_resolve_text_does_not_touch_sku_or_document_numbers():
    legend = Legend({"S1": "张启明"})
    text = "SKU12 与 MS-2026-1203 都不是代号"
    assert legend.resolve_text(text) == text
    assert legend.unresolved == set()


def test_resolve_text_keeps_unregistered_code_and_records_it():
    legend = Legend({"S1": "张启明"})
    assert legend.resolve_text("由 S8 跟进") == "由 S8 跟进"
    assert legend.unresolved == {"S8"}


def test_display_name_falls_back_for_missing_code():
    legend = Legend({})
    assert legend.display_name("", fallback="待确认") == "待确认"
    assert legend.display_name("S4", fallback="待确认") == "S4"
    assert legend.unresolved == {"S4"}


def test_resolve_codes_joins_attendee_names():
    legend = Legend({"S1": "张启明", "S3": "王海栋"})
    assert legend.resolve_codes(["S1", "S3", ""]) == "张启明、王海栋"


def test_legend_does_not_resolve_empty_or_non_code_values():
    legend = Legend({"S1": "张启明"})
    assert legend.name_for("") is None
    assert legend.name_for("主持人") is None
    assert legend.unresolved == set()
