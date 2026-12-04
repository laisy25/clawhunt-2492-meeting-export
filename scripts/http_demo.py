"""真 HTTP 演示：起 uvicorn、走真端口，把两个接口和 409 都跑一遍。

    python scripts/http_demo.py

结果写 evidence/http-demo.txt（含状态码、响应头、字节数、审计行数）。
"""

from __future__ import annotations

import json
import pathlib
import socket
import sqlite3
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

EVIDENCE = ROOT / "evidence"
VAR = ROOT / "var"
DB = VAR / "demo.sqlite3"


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def main() -> int:
    import httpx
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.fixtures import seed
    from app.models import Base

    EVIDENCE.mkdir(exist_ok=True)
    VAR.mkdir(exist_ok=True)
    if DB.exists():
        DB.unlink()
    engine = create_engine(f"sqlite+pysqlite:///{DB.as_posix()}", future=True)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    with factory() as session:
        ids = seed(session)
        session.commit()
    engine.dispose()

    port = free_port()
    env = dict(**__import__("os").environ)
    env["OPS_DATABASE_URL"] = f"sqlite+pysqlite:///{DB.as_posix()}"
    env["PYTHONPATH"] = str(ROOT)
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
         "--port", str(port), "--log-level", "warning"],
        cwd=ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    lines: list[str] = [f"uvicorn 127.0.0.1:{port}", ""]
    try:
        # 本机回环不要把系统代理带进来
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=20, trust_env=False) as client:
            for _ in range(100):
                try:
                    if client.get("/healthz").status_code == 200:
                        break
                except httpx.HTTPError:
                    time.sleep(0.1)
            else:
                raise SystemExit("服务没起来")

            lines.append(f"GET /healthz -> {client.get('/healthz').status_code} "
                         f"{client.get('/healthz').text}")

            docx = client.get(
                f"/api/ops/meeting-summaries/{ids['confidential']}/export.docx"
            )
            lines.append(f"GET export.docx (effective) -> {docx.status_code}")
            for key in ("Content-Type", "Content-Disposition", "Content-Length",
                        "X-Export-Version", "X-Export-Audit-Id", "X-Export-Sha256",
                        "X-Export-Confidential", "X-Export-Watermark"):
                lines.append(f"    {key}: {docx.headers.get(key)}")
            lines.append(f"    bytes={len(docx.content)} zip_magic={docx.content[:2]!r}")

            csv_response = client.get(
                f"/api/ops/meeting-summaries/{ids['confidential']}/action-items.csv"
            )
            lines.append(f"GET action-items.csv (effective) -> {csv_response.status_code}")
            lines.append(f"    Content-Type: {csv_response.headers.get('Content-Type')}")
            lines.append(f"    first3bytes: {csv_response.content[:3]!r}")
            lines.append("    first line: " + csv_response.content.decode("utf-8-sig").splitlines()[0])

            denied = client.get(
                f"/api/ops/meeting-summaries/{ids['draft']}/export.docx"
            )
            lines.append(f"GET export.docx (draft) -> {denied.status_code} "
                         f"{json.dumps(denied.json(), ensure_ascii=False)}")

            denied_csv = client.get(
                f"/api/ops/meeting-summaries/{ids['pending_review']}/action-items.csv"
            )
            lines.append(f"GET action-items.csv (pending_review) -> {denied_csv.status_code} "
                         f"code={denied_csv.json()['error']['code']}")

            missing = client.get(
                "/api/ops/meeting-summaries/00000000-0000-4000-8000-000000000000/export.docx"
            )
            lines.append(f"GET export.docx (unknown) -> {missing.status_code} "
                         f"code={missing.json()['error']['code']}")

            old = client.get(
                f"/api/ops/meeting-summaries/{ids['plain_v1']}/export.docx"
            )
            lines.append(f"GET export.docx (old effective draft) -> {old.status_code} "
                         f"version={old.headers.get('X-Export-Version')} "
                         f"version_id={old.headers.get('X-Export-Version-Id')}")
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()

    with sqlite3.connect(DB) as connection:
        rows = connection.execute(
            "SELECT export_format, result, deny_reason, actor, byte_size, action_item_count "
            "FROM ops_export_audit ORDER BY created_at"
        ).fetchall()
    lines.append("")
    lines.append(f"audit rows = {len(rows)}")
    for row in rows:
        lines.append(f"  {row}")
    output = "\n".join(lines) + "\n"
    (EVIDENCE / "http-demo.txt").write_text(output, encoding="utf-8")
    print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
