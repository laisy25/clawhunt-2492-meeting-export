"""虚构测试数据。

企业名、人名、会议编号全部虚构，不对应任何真实个人或企业；仅用于本工单的导出演示。
数据里刻意保留 S1/S2 这类发言人代号，用来验证导出时由系统还原成姓名。
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models import MeetingSummaryDraft

ORG_ID = uuid.UUID("00000000-0000-4000-8000-000000000492")
SITE_A = uuid.UUID("00000000-0000-4000-8000-000000000a01")
SITE_B = uuid.UUID("00000000-0000-4000-8000-000000000a02")

LEGEND = {
    "S1": "张启明（运营部）",
    "S2": "李文珺（招商一部）",
    "S3": "王海栋（会员服务部）",
    "S4": "赵宁（品牌市场部）",
    "S5": "陈思远（数字化组）",
    "S6": "周雨桐（财务部）",
}


def _id(tag: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"clawhunt-2492/{tag}")


# 2026-12-03 14:00 +08:00
MEETING_AT = datetime(2026, 12, 3, 6, 0, tzinfo=timezone.utc)
UPDATED_AT = datetime(2026, 12, 3, 9, 30, tzinfo=timezone.utc)


def confidential_draft() -> MeetingSummaryDraft:
    return MeetingSummaryDraft(
        id=_id("draft-confidential-r1"),
        org_id=ORG_ID,
        site_id=SITE_A,
        created_by="ai.draft.effective",
        meeting_id=_id("meeting-confidential"),
        revision=1,
        meeting_no="MS-2026-1203",
        title="十二月会员资源对接会（第一期）",
        meeting_at=MEETING_AT,
        location="A 座 3 层 会员空间·云杉厅",
        host_code="S1",
        attendee_codes=["S1", "S2", "S3", "S4", "S5", "S6"],
        status="effective",
        has_confidential=True,
        speaker_legend=dict(LEGEND),
        summary=(
            "本次会议围绕四季度会员资源对接与空间档期安排展开。运营部通报了 11 月场地"
            "使用率与会员到访数据，招商一部汇报了三家意向会员企业的跟进进度，会员服务部"
            "提出服务响应时效的整改方案。会议确认继续以「资源对接会 + 月度走访」为主线"
            "推进，并对跨部门交付时间做了明确分工。"
        ),
        key_points=[
            "11 月场地使用率 68%，较 10 月上升 9 个百分点，周末档期仍是瓶颈。",
            "三家意向会员企业均进入方案确认阶段，其中两家明确要求联合举办活动。",
            "会员服务平均首次响应 4.2 小时，目标压到 2 小时以内。",
            "资源对接会从每季度一场调整为每月一场，单场控制在 40 人以内。",
            "空间档期与招商活动需要在同一张表里排期，避免撞期。",
            "数字化组负责把会后总结的行动项接入待办模块，先行联调。",
        ],
        resolutions=[
            "确认四季度资源对接会按每月一场执行，首场定在 12 月 18 日。",
            "由 S2 牵头，12 月 12 日前完成三家意向会员的二次拜访并给出合作方案。",
            "会员服务部在 12 月 10 日前上线首次响应 2 小时的内部考核口径。",
            "空间档期统一由运营部在共享排期表登记，招商活动需提前 5 个工作日报备。",
            "会后总结导出后由 S1 复核，含不公开内容的版本只在内部流转。",
        ],
        action_items=[
            {
                "task": "完成三家意向会员企业的二次拜访并提交合作方案",
                "owner_code": "S2",
                "due_date": "2026-12-12",
                "priority": "high",
                "source_section": "四、决议第 2 条",
            },
            {
                "task": "上线首次响应 2 小时的内部考核口径",
                "owner_code": "S3",
                "due_date": "2026-12-10",
                "priority": "high",
                "source_section": "四、决议第 3 条",
            },
            {
                "task": "把 12 月 18 日资源对接会排进共享档期表",
                "owner_code": "S1",
                "due_date": "2026-12-08",
                "priority": "medium",
                "source_section": "四、决议第 1 条",
            },
            {
                "task": "输出资源对接会执行清单（含场地、物料、邀约话术）",
                "owner_code": "S4",
                "due_date": "2026-12-14",
                "priority": "medium",
                "source_section": "会后补充",
            },
            {
                "task": "会后总结行动项接入待办模块的联调",
                "owner_code": "S5",
                "due_date": "2026-12-20",
                "priority": "medium",
                "source_section": "三、要点第 6 条",
            },
            {
                "task": "核算四季度活动预算并报批",
                "owner_code": "S6",
                "due_date": "2026-12-16",
                "priority": "low",
                "source_section": "会后补充",
            },
            {
                "task": "整理会员走访记录，补全 CRM 中的企业标签",
                "owner_code": "S2",
                "due_date": "2026-12-22",
                "priority": "low",
                "source_section": "三、要点第 2 条",
            },
        ],
        leads=[
            {
                "partner": "晨帆智能（虚构）",
                "topic": "联合举办会员开放日，场地由会员空间提供",
                "contact_code": "S2",
                "status": "待对接",
            },
            {
                "partner": "北辰新材料（虚构）",
                "topic": "产业资源对接专场，拟邀 20 家上下游企业",
                "contact_code": "S1",
                "status": "方案确认中",
            },
            {
                "partner": "澜图设计（虚构）",
                "topic": "会员空间视觉升级与活动物料共建",
                "contact_code": "S4",
                "status": "待报价",
            },
        ],
        open_questions=[
            "12 月 18 日首场活动的预算上限尚未确定，需财务部给出额度。",
            "三家意向会员中是否有一家需要签署保密协议，待法务确认。",
            "共享排期表是否对会员企业开放只读权限，需运营部决定。",
            "CRM 企业标签的口径与既有数据迁移方案待数字化组评估。",
        ],
        effective_at=datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc),
        updated_at=UPDATED_AT,
    )


def plain_v1() -> MeetingSummaryDraft:
    return MeetingSummaryDraft(
        id=_id("draft-plain-r1"),
        org_id=ORG_ID,
        site_id=SITE_B,
        created_by="ai.draft.effective",
        meeting_id=_id("meeting-plain"),
        revision=1,
        meeting_no="MS-2026-1126",
        title="会员服务月度复盘",
        meeting_at=datetime(2026, 11, 26, 2, 0, tzinfo=timezone.utc),
        location="B 座 2 层 洽谈室 2",
        host_code="S3",
        attendee_codes=["S3", "S6"],
        status="effective",
        has_confidential=False,
        speaker_legend={"S3": "王海栋（会员服务部）", "S6": "周雨桐（财务部）"},
        summary="复盘 11 月会员服务工单与费用结算，确认两项流程调整。",
        key_points=[
            "11 月会员服务工单 126 条，闭环 121 条，未闭环 5 条集中在场地设备报修。",
            "设备报修平均处理时长 2.6 天，需要与物业建立固定对接人。",
        ],
        resolutions=["设备报修改为工单直派物业，由 S3 每周汇总未闭环清单。"],
        action_items=[
            {
                "task": "与物业确认设备报修固定对接人",
                "owner_code": "S3",
                "due_date": "2026-12-05",
                "priority": "high",
                "source_section": "四、决议第 1 条",
            },
            {
                "task": "整理 11 月会员服务费用结算表",
                "owner_code": "S6",
                "due_date": "2026-12-09",
                "priority": "medium",
                "source_section": "会后补充",
            },
        ],
        leads=[],
        open_questions=["设备报修是否需要区分会员企业自费与平台承担，待财务确认。"],
        effective_at=datetime(2026, 11, 26, 5, 0, tzinfo=timezone.utc),
        updated_at=datetime(2026, 11, 26, 5, 0, tzinfo=timezone.utc),
    )


def plain_v2() -> MeetingSummaryDraft:
    """同一场会议的最终稿：比 r1 多一条行动项、概要改写。"""

    draft = plain_v1()
    draft.id = _id("draft-plain-r2")
    draft.revision = 2
    draft.summary = (
        "复盘 11 月会员服务工单与费用结算，确认设备报修直派物业、月度结算提前两天"
        "两项流程调整。"
    )
    draft.resolutions = [
        "设备报修改为工单直派物业，由 S3 每周汇总未闭环清单。",
        "会员服务费用结算从次月 5 日提前到次月 3 日完成。",
    ]
    draft.action_items = list(draft.action_items) + [
        {
            "task": "把会员服务费用结算提前到次月 3 日",
            "owner_code": "S6",
            "due_date": "2026-12-03",
            "priority": "medium",
            "source_section": "四、决议第 2 条",
        }
    ]
    draft.effective_at = datetime(2026, 11, 27, 1, 0, tzinfo=timezone.utc)
    draft.updated_at = datetime(2026, 11, 27, 1, 0, tzinfo=timezone.utc)
    return draft


def draft_status_row() -> MeetingSummaryDraft:
    row = plain_v1()
    row.id = _id("draft-status-draft")
    row.meeting_id = _id("meeting-draft")
    row.meeting_no = "MS-2026-1204"
    row.revision = 1
    row.status = "draft"
    row.title = "待复核的会后总结"
    row.effective_at = None
    return row


def pending_review_row() -> MeetingSummaryDraft:
    row = plain_v1()
    row.id = _id("draft-status-pending")
    row.meeting_id = _id("meeting-pending")
    row.meeting_no = "MS-2026-1205"
    row.revision = 1
    row.status = "pending_review"
    row.title = "复核中的会后总结"
    row.effective_at = None
    return row


def superseded_row() -> MeetingSummaryDraft:
    row = plain_v1()
    row.id = _id("draft-status-superseded")
    row.meeting_id = _id("meeting-superseded")
    row.meeting_no = "MS-2026-1206"
    row.revision = 2
    row.status = "superseded"
    row.title = "已被替代的会后总结"
    return row


def soft_deleted_row() -> MeetingSummaryDraft:
    row = plain_v1()
    row.id = _id("draft-status-deleted")
    row.meeting_id = _id("meeting-deleted")
    row.meeting_no = "MS-2026-1207"
    row.revision = 1
    row.status = "effective"
    row.deleted_at = datetime(2026, 12, 4, 1, 0, tzinfo=timezone.utc)
    return row


FACTORIES = (
    confidential_draft,
    plain_v1,
    plain_v2,
    draft_status_row,
    pending_review_row,
    superseded_row,
    soft_deleted_row,
)


def seed(session: Session) -> dict[str, uuid.UUID]:
    rows = [factory() for factory in FACTORIES]
    session.add_all(rows)
    session.flush()
    return {
        "confidential": confidential_draft().id,
        "plain_v1": plain_v1().id,
        "plain_v2": plain_v2().id,
        "draft": draft_status_row().id,
        "pending_review": pending_review_row().id,
        "superseded": superseded_row().id,
        "deleted": soft_deleted_row().id,
    }
