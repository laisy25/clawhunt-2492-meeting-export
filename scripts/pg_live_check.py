"""真 PostgreSQL 16 上的落库与导出复核（Alembic 建表 → 灌虚构数据 → 走接口 → 查审计）。

用法：
    set OPS_DATABASE_URL=postgresql+psycopg://postgres@127.0.0.1:55621/ops2492
    alembic upgrade head
    python scripts/pg_live_check.py

结果写 evidence/pg-live.txt。脚本只在空库里写虚构数据，结束时清表。
"""

from __future__ import annotations

import io
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.exc import IntegrityError  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.db import get_db  # noqa: E402
from app.errors import install_error_handlers  # noqa: E402
from app.fixtures import ORG_ID, confidential_draft, plain_v2, seed  # noqa: E402
from app.main import create_app  # noqa: E402

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")


def main() -> int:
    url = os.environ.get("OPS_DATABASE_URL", "")
    if not url.startswith("postgresql"):
        print("需要 PostgreSQL 连接串（环境变量 OPS_DATABASE_URL）")
        return 2

    from docx import Document
    from fastapi.testclient import TestClient

    engine = create_engine(url, future=True)
    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)

    with engine.connect() as connection:
        version = connection.execute(text("SHOW server_version")).scalar_one()
        check("服务端版本为 PostgreSQL 16", version.startswith("16."), version)

        revision = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one_or_none()
        check("Alembic 迁移已执行", revision == "0001", f"version_num={revision}")

        tables = {
            row[0]
            for row in connection.execute(
                text(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema='public'"
                )
            )
        }
        check(
            "两张表存在",
            {"ops_meeting_summary_draft", "ops_export_audit"} <= tables,
            ", ".join(sorted(tables)),
        )

        jsonb_columns = {
            row[0]
            for row in connection.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name='ops_meeting_summary_draft' AND data_type='jsonb'"
                )
            )
        }
        check(
            "JSON 列在 PG 上是 jsonb",
            {
                "speaker_legend",
                "attendee_codes",
                "key_points",
                "resolutions",
                "action_items",
                "leads",
                "open_questions",
            }
            <= jsonb_columns,
            ", ".join(sorted(jsonb_columns)),
        )

        uuid_columns = {
            row[0]
            for row in connection.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name IN ('ops_meeting_summary_draft','ops_export_audit') "
                    "AND data_type='uuid'"
                )
            )
        }
        check(
            "ID 与 org/site 列是 uuid",
            {"id", "org_id", "site_id", "meeting_id", "draft_id", "version_used"}
            <= uuid_columns,
            f"{len(uuid_columns)} 个 uuid 列",
        )

        soft_delete = connection.execute(
            text(
                "SELECT count(*) FROM information_schema.columns "
                "WHERE table_name='ops_meeting_summary_draft' AND column_name='deleted_at'"
            )
        ).scalar_one()
        check("软删除列 deleted_at 存在", soft_delete == 1)

        indexes = {
            row[0]
            for row in connection.execute(
                text("SELECT indexname FROM pg_indexes WHERE schemaname='public'")
            )
        }
        check(
            "最终稿与审计索引已建",
            {"ix_ops_meeting_final", "ix_ops_export_audit_draft"} <= indexes,
            ", ".join(sorted(indexes)),
        )

    # 清表后灌虚构数据
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM ops_export_audit"))
        connection.execute(text("DELETE FROM ops_meeting_summary_draft"))

    with factory() as session:
        ids = seed(session)
        session.commit()

    with engine.connect() as connection:
        jsonb_read = connection.execute(
            text(
                "SELECT action_items->0->>'owner_code' FROM ops_meeting_summary_draft "
                "WHERE has_confidential IS TRUE"
            )
        ).scalar_one()
        check("jsonb 路径查询可用", jsonb_read == "S2", f"action_items[0].owner_code={jsonb_read}")

    bad_status_rejected = False
    with engine.begin() as connection:
        try:
            connection.execute(
                text(
                    "INSERT INTO ops_meeting_summary_draft "
                    "(id, org_id, site_id, meeting_id, revision, meeting_no, title, meeting_at, "
                    " status, has_confidential, speaker_legend, attendee_codes, key_points, "
                    " resolutions, action_items, leads, open_questions, created_at, created_by, "
                    " updated_at) VALUES (gen_random_uuid(), :org, gen_random_uuid(), "
                    " gen_random_uuid(), 99, 'MS-X', 'x', now(), 'not_a_status', false, '{}', "
                    " '[]', '[]', '[]', '[]', '[]', '[]', now(), 'test', now())"
                ),
                {"org": ORG_ID},
            )
        except IntegrityError as exc:
            bad_status_rejected = "ck_ops_meeting_status" in str(exc)
    check("CHECK 约束拦住非法 status", bad_status_rejected)

    duplicate_rejected = False
    with engine.begin() as connection:
        try:
            connection.execute(
                text(
                    "INSERT INTO ops_meeting_summary_draft "
                    "(id, org_id, site_id, meeting_id, revision, meeting_no, title, meeting_at, "
                    " status, has_confidential, speaker_legend, attendee_codes, key_points, "
                    " resolutions, action_items, leads, open_questions, created_at, created_by, "
                    " updated_at) SELECT gen_random_uuid(), org_id, site_id, meeting_id, revision, "
                    " 'MS-DUP', title, meeting_at, status, has_confidential, speaker_legend, "
                    " attendee_codes, key_points, resolutions, action_items, leads, "
                    " open_questions, now(), 'test', now() FROM ops_meeting_summary_draft "
                    "WHERE has_confidential IS TRUE"
                )
            )
        except IntegrityError as exc:
            duplicate_rejected = "uq_ops_meeting_revision" in str(exc)
    check("唯一约束拦住重复 revision", duplicate_rejected)

    # 走真接口：PG 会话注入 FastAPI
    app = create_app()
    install_error_handlers(app)

    def _override():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override
    with TestClient(app) as client:
        docx_response = client.get(
            f"/api/ops/meeting-summaries/{ids['confidential']}/export.docx",
            headers={"X-Operator": "ops-pg-check"},
        )
        check("PG 上 export.docx 返回 200", docx_response.status_code == 200,
              f"{len(docx_response.content)} bytes")
        document = Document(io.BytesIO(docx_response.content))
        body = "\n".join(
            [paragraph.text for paragraph in document.paragraphs]
            + [cell.text for table in document.tables for row in table.rows for cell in row.cells]
        )
        check(
            "Word 中负责人已还原为姓名",
            "李文珺（招商一部）" in body and "S2" not in body,
            "owner=李文珺（招商一部）",
        )
        header_xml = document.sections[0].header.part.blob.decode("utf-8")
        check("含密级导出带水印形状", 'string="含不公开内容"' in header_xml)

        csv_response = client.get(
            f"/api/ops/meeting-summaries/{ids['confidential']}/action-items.csv"
        )
        first_line = csv_response.content.decode("utf-8-sig").splitlines()[0]
        check("PG 上 CSV 前 3 字节是 BOM", csv_response.content[:3] == b"\xef\xbb\xbf")
        check(
            "CSV 列头与 scope 一致",
            first_line == "任务,负责人,截止日期,优先级,来源分段",
            first_line,
        )

        denied = client.get(f"/api/ops/meeting-summaries/{ids['draft']}/export.docx")
        check(
            "未生效草稿返回 409",
            denied.status_code == 409
            and denied.json()["error"]["code"] == "draft_not_effective",
            denied.json()["error"]["code"],
        )

        old = client.get(f"/api/ops/meeting-summaries/{ids['plain_v1']}/export.docx")
        check(
            "老版本请求取最终稿 r2",
            old.headers.get("X-Export-Version") == "r2"
            and old.headers.get("X-Export-Version-Id") == str(ids["plain_v2"]),
            f"version={old.headers.get('X-Export-Version')}",
        )

    with engine.connect() as connection:
        audit_rows = connection.execute(
            text(
                "SELECT export_format, result, actor, byte_size, watermark_applied, "
                "draft_id, version_used FROM ops_export_audit ORDER BY created_at"
            )
        ).all()
        check("审计写入 PG", len(audit_rows) == 4, f"{len(audit_rows)} 行")
        check(
            "审计区分 draft_id 与 version_used",
            any(
                row.draft_id == ids["plain_v1"] and row.version_used == ids["plain_v2"]
                for row in audit_rows
            ),
        )
        check(
            "拒绝导出也留痕",
            any(row.result == "denied" for row in audit_rows),
            ", ".join(f"{row.export_format}/{row.result}" for row in audit_rows),
        )
        check(
            "docx 审计记了水印与字节数",
            any(
                row.export_format == "docx"
                and row.result == "exported"
                and row.watermark_applied is True
                and (row.byte_size or 0) > 10000
                for row in audit_rows
            ),
        )

    with engine.begin() as connection:
        connection.execute(text("DELETE FROM ops_export_audit"))
        connection.execute(text("DELETE FROM ops_meeting_summary_draft"))
    engine.dispose()

    failed = [name for name, ok, _ in RESULTS if not ok]
    lines = [
        f"database= PostgreSQL {version}",
        f"url_host= {url.split('@')[-1]}",
        "",
    ]
    lines += [f"{'PASS' if ok else 'FAIL'}  {name}  {detail}" for name, ok, detail in RESULTS]
    lines += ["", f"total= {len(RESULTS)}  failed= {len(failed)}",
              f"result= {'ALL PASS' if not failed else 'FAILED: ' + ', '.join(failed)}"]
    output = "\n".join(lines) + "\n"
    (ROOT / "evidence").mkdir(exist_ok=True)
    (ROOT / "evidence" / "pg-live.txt").write_text(output, encoding="utf-8")
    print()
    print(output)
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
