"""SQLAlchemy 2 会话与引擎。生产 PostgreSQL 16，测试可用 SQLite。"""

from __future__ import annotations

from collections.abc import Iterator
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import load_settings
from app.models import Base

_engine = None
_session_factory: sessionmaker[Session] | None = None


def get_engine():
    global _engine
    if _engine is None:
        settings = load_settings()
        url = settings.database_url
        kwargs: dict = {"future": True, "pool_pre_ping": True}
        if url.startswith("sqlite"):
            kwargs["connect_args"] = {"check_same_thread": False}
        _engine = create_engine(url, **kwargs)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(bind=get_engine(), expire_on_commit=False, future=True)
    return _session_factory


def get_db() -> Iterator[Session]:
    """FastAPI 依赖：请求级会话。"""

    factory = get_session_factory()
    session = factory()
    try:
        yield session
    finally:
        session.close()


def create_all() -> None:
    """本机演示用建表；生产走 Alembic。"""

    Base.metadata.create_all(get_engine())


def reset_engine_cache() -> None:
    """测试切换数据库时清掉进程级缓存。"""

    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None
