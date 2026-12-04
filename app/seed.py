"""本机演示用建表 + 灌虚构数据。

    python -m app.seed            # 建表并写入虚构草稿
"""

from __future__ import annotations

import sys

from app.db import create_all, get_session_factory
from app.fixtures import seed


def main() -> int:
    create_all()
    factory = get_session_factory()
    with factory() as session:
        ids = seed(session)
        session.commit()
    for name, value in ids.items():
        print(f"{name:14s} {value}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
