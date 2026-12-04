"""生成虚构样例导出文件（一份 Word + 一份 CSV + 一份不含密级的 Word）。

    python scripts/make_samples.py

输出在 samples/，数据来自 app/fixtures.py，全部虚构。
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.fixtures import seed  # noqa: E402
from app.models import Base  # noqa: E402
from app.services.export_service import MeetingSummaryExporter  # noqa: E402

SAMPLES = ROOT / "samples"
VAR = ROOT / "var"


def main() -> int:
    SAMPLES.mkdir(exist_ok=True)
    VAR.mkdir(exist_ok=True)
    db_path = VAR / "samples.sqlite3"
    if db_path.exists():
        db_path.unlink()
    engine = create_engine(f"sqlite+pysqlite:///{db_path.as_posix()}", future=True)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)

    with factory() as session:
        ids = seed(session)
        session.commit()

        confidential_docx = MeetingSummaryExporter(
            session, actor="ops-zhang"
        ).export(ids["confidential"], "docx")
        (SAMPLES / "sample-internal-summary-confidential.docx").write_bytes(
            confidential_docx.content
        )

        confidential_csv = MeetingSummaryExporter(
            session, actor="ops-zhang"
        ).export(ids["confidential"], "csv")
        (SAMPLES / "sample-action-items.csv").write_bytes(confidential_csv.content)

        plain_docx = MeetingSummaryExporter(session, actor="ops-zhang").export(
            ids["plain_v2"], "docx"
        )
        (SAMPLES / "sample-internal-summary.docx").write_bytes(plain_docx.content)

    for path in sorted(SAMPLES.glob("sample-*")):
        print(f"{path.name:44s} {path.stat().st_size:>7d} bytes")
    print(f"confidential docx sha256 = {confidential_docx.sha256}")
    print(f"confidential csv  sha256 = {confidential_csv.sha256}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
