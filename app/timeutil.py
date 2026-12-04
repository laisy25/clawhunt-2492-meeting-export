"""展示用时间格式化。库内统一存 UTC，展示按配置时区。"""

from __future__ import annotations

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from app.config import load_settings

_CN_DATE = "{y:04d}-{m:02d}-{d:02d}"


def display_timezone() -> ZoneInfo:
    return ZoneInfo(load_settings().display_timezone)


def to_local(value: datetime) -> datetime:
    """库里的时间是 UTC；SQLite 读回来会丢 tzinfo，这里按 UTC 认。"""

    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(display_timezone())


def format_datetime(value: datetime | None) -> str:
    if value is None:
        return ""
    return to_local(value).strftime("%Y-%m-%d %H:%M")


def format_date(value: date | datetime | str | None) -> str:
    """截止日期统一 YYYY-MM-DD；已是字符串的按 ISO 解析，坏数据原样返回。"""

    if value is None:
        return ""
    if isinstance(value, datetime):
        return format_datetime(value)[:10]
    if isinstance(value, date):
        return _CN_DATE.format(y=value.year, m=value.month, d=value.day)
    text = str(value).strip()
    if not text:
        return ""
    try:
        return date.fromisoformat(text[:10]).isoformat()
    except ValueError:
        return text
