"""把落库草稿整理成导出用的内容模型：姓名已还原、日期已格式化、字段已归位。

导出器只认这里的结构，不直接读 ORM 行，这样 Word/CSV 两条导出链路共用同一份口径。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.models import MeetingSummaryDraft
from app.services.legend import Legend
from app.timeutil import format_date, format_datetime

PRIORITY_LABELS = {
    "high": "高",
    "medium": "中",
    "low": "低",
    "p0": "高",
    "p1": "中",
    "p2": "低",
    "urgent": "高",
    "normal": "中",
    "高": "高",
    "中": "中",
    "低": "低",
}

ACTION_ITEM_HEADERS = ("任务", "负责人", "截止", "优先级")
CSV_HEADERS = ("任务", "负责人", "截止日期", "优先级", "来源分段")
SECTION_TITLES = ("会议信息", "概要", "要点", "决议", "行动项表", "对接线索", "待确认问题")


def priority_label(raw: Any) -> str:
    """优先级统一成 高/中/低；无法识别的原样保留，不吞信息。"""

    text = str(raw or "").strip()
    if not text:
        return "中"
    return PRIORITY_LABELS.get(text.lower(), text)


def _text(value: Any) -> str:
    return str(value or "").strip()


@dataclass(frozen=True)
class ActionItem:
    task: str
    owner: str
    due_date: str
    priority: str
    source_section: str


@dataclass(frozen=True)
class Lead:
    partner: str
    topic: str
    contact: str
    status: str


@dataclass(frozen=True)
class ExportPayload:
    meeting_no: str
    title: str
    meeting_at: str
    location: str
    host: str
    attendees: str
    summary: str
    key_points: list[str] = field(default_factory=list)
    resolutions: list[str] = field(default_factory=list)
    action_items: list[ActionItem] = field(default_factory=list)
    leads: list[Lead] = field(default_factory=list)
    open_questions: list[str] = field(default_factory=list)
    has_confidential: bool = False
    legend: dict[str, str] = field(default_factory=dict)


def build_payload(draft: MeetingSummaryDraft) -> ExportPayload:
    legend = Legend(draft.speaker_legend)

    def _lines(values: Any) -> list[str]:
        if not values:
            return []
        if isinstance(values, str):
            values = [values]
        return [legend.resolve_text(item) for item in values if _text(item)]

    action_items: list[ActionItem] = []
    for raw in draft.action_items or []:
        if not isinstance(raw, dict):
            continue
        owner_code = _text(raw.get("owner_code") or raw.get("owner"))
        owner = legend.display_name(owner_code, fallback="待确认")
        action_items.append(
            ActionItem(
                task=legend.resolve_text(_text(raw.get("task"))),
                owner=owner,
                due_date=format_date(raw.get("due_date")),
                priority=priority_label(raw.get("priority")),
                source_section=legend.resolve_text(
                    _text(raw.get("source_section")) or "行动项"
                ),
            )
        )

    leads: list[Lead] = []
    for raw in draft.leads or []:
        if not isinstance(raw, dict):
            continue
        leads.append(
            Lead(
                partner=legend.resolve_text(_text(raw.get("partner"))),
                topic=legend.resolve_text(_text(raw.get("topic"))),
                contact=legend.display_name(
                    _text(raw.get("contact_code")), fallback="待确认"
                ),
                status=_text(raw.get("status")),
            )
        )

    open_questions = _lines(draft.open_questions)
    # 没登记的代号进待确认，不静默丢掉
    for code in sorted(legend.unresolved):
        question = f"代号 {code} 未在 speaker_legend 登记，需确认对应人员"
        if question not in open_questions:
            open_questions.append(question)

    return ExportPayload(
        meeting_no=_text(draft.meeting_no),
        title=_text(draft.title),
        meeting_at=format_datetime(draft.meeting_at),
        location=_text(draft.location),
        host=legend.display_name(_text(draft.host_code), fallback=""),
        attendees=legend.resolve_codes(list(draft.attendee_codes or [])),
        summary=legend.resolve_text(draft.summary),
        key_points=_lines(draft.key_points),
        resolutions=_lines(draft.resolutions),
        action_items=action_items,
        leads=leads,
        open_questions=open_questions,
        has_confidential=bool(draft.has_confidential),
        legend=dict(legend._names),  # noqa: SLF001 - 审计与调试需要原始映射
    )
