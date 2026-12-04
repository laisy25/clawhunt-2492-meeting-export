"""跑 pytest 并把完整输出写成 UTF-8 的 evidence/tests.txt。

    python scripts/run_tests.py
"""

from __future__ import annotations

import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def main() -> int:
    result = subprocess.run(
        [sys.executable, "-m", "pytest"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    output = result.stdout + result.stderr
    evidence = ROOT / "evidence"
    evidence.mkdir(exist_ok=True)
    (evidence / "tests.txt").write_text(output, encoding="utf-8")
    print("\n".join(output.strip().splitlines()[-6:]))
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
