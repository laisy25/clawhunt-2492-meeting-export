"""运行期配置：只从环境变量读取，代码里不放任何密钥、连接串或客户信息。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DEFAULT_SQLITE = "sqlite+pysqlite:///./var/ops_meeting.sqlite3"


@dataclass(frozen=True)
class Settings:
    """进程级配置。每个值都对应一个环境变量，改配置不需要改代码。"""

    database_url: str
    default_actor: str
    display_timezone: str
    service_name: str


def _clean(value: str | None) -> str:
    return (value or "").strip()


@lru_cache(maxsize=1)
def load_settings() -> Settings:
    """读取环境变量。SQLite 只用于本机演示，生产用 OPS_DATABASE_URL 指向 PostgreSQL。"""

    database_url = _clean(os.environ.get("OPS_DATABASE_URL")) or DEFAULT_SQLITE
    if database_url.startswith("sqlite") and "///" in database_url:
        # 相对路径的 SQLite 文件要先建目录，否则连接时直接报 unable to open database file
        raw_path = database_url.split("///", 1)[1]
        if raw_path and raw_path != ":memory:" and not raw_path.startswith("file:"):
            Path(raw_path).parent.mkdir(parents=True, exist_ok=True)
    return Settings(
        database_url=database_url,
        default_actor=_clean(os.environ.get("OPS_EXPORT_ACTOR_DEFAULT")) or "ops-console",
        display_timezone=_clean(os.environ.get("OPS_DISPLAY_TIMEZONE")) or "Asia/Shanghai",
        service_name="ops-meeting-summary-export",
    )
