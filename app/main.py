"""应用装配。"""

from __future__ import annotations

from fastapi import FastAPI

from app.api.routes import router
from app.config import load_settings
from app.errors import install_error_handlers


def create_app() -> FastAPI:
    settings = load_settings()
    app = FastAPI(
        title="会员空间平台 · 运营辅助 · 会后总结导出",
        version="1.0.0",
        description="GET /api/ops/meeting-summaries/{draft_id}/export.docx 与 action-items.csv",
    )
    install_error_handlers(app)
    app.include_router(router)

    @app.get("/healthz", tags=["ops"], summary="存活探针")
    def healthz() -> dict:
        return {"status": "ok", "service": settings.service_name}

    return app


app = create_app()
