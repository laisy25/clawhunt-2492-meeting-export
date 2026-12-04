from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import get_db
from app.fixtures import seed
from app.main import create_app
from app.models import Base


@pytest.fixture()
def session_factory():
    """每个用例一个独立的内存库；StaticPool 让多个会话看到同一份数据。"""

    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    yield factory
    engine.dispose()


@pytest.fixture()
def session(session_factory):
    with session_factory() as db:
        yield db


@pytest.fixture()
def client(session_factory):
    app = create_app()

    def _override():
        with session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = _override
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def seeded(session_factory):
    with session_factory() as db:
        ids = seed(db)
        db.commit()
    return ids


@pytest.fixture()
def docx_of(client, seeded):
    """取一次 confidential 样例会直接返回 (response, Document)。"""

    def _fetch(draft_id, headers=None):
        response = client.get(
            f"/api/ops/meeting-summaries/{draft_id}/export.docx", headers=headers or {}
        )
        assert response.status_code == 200, response.text
        from docx import Document

        return response, Document(io.BytesIO(response.content))

    return _fetch
