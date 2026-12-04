"""把含密级的样例 docx 交给本机 Word 转 PDF，再逐页渲染成 PNG，证明每页都有水印。

    python scripts/render_watermark_png.py

产物：
    evidence/watermark-page{N}.png   每页截图（150 dpi）
    evidence/watermark-detail.png    第 2 页水印局部放大（200 dpi）
    evidence/sample-confidential.pdf Word 导出的原始 PDF
    evidence/watermark-pages.txt     逐页校验记录（水印像素分 + 同内容对照组）

校验方法：水印是 #C0C0C0 的 WordArt。Word 导出 PDF 时可能把字形转成矢量路径，
所以除了抽文字，还按颜色找「水印灰」并做形态学腐蚀（去掉正文抗锯齿的 1–2 像素灰边），
再数剩下的笔画像素。对照组是同一份内容、仅 has_confidential=false 的导出，
它的分数必须接近 0，用来证明这个分数确实来自水印而不是正文。
"""

from __future__ import annotations

import dataclasses
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.fixtures import confidential_draft  # noqa: E402
from app.services.content import build_payload  # noqa: E402
from app.services.docx_writer import WATERMARK_TEXT, build_document  # noqa: E402

EVIDENCE = ROOT / "evidence"
VAR = ROOT / "var"
DOCX = ROOT / "samples" / "sample-internal-summary-confidential.docx"
PDF = EVIDENCE / "sample-confidential.pdf"
CONTROL_DOCX = VAR / "control-same-content.docx"
CONTROL_PDF = VAR / "control-same-content.pdf"
PS_SCRIPT = ROOT / "scripts" / "docx_to_pdf.ps1"

WATERMARK_RGB = (192, 192, 192)
COLOR_TOLERANCE = 8
SCORE_THRESHOLD = 100


def _powershell() -> str:
    """优先 PowerShell 7，本机没装就用系统自带的 5.1。"""

    for name in ("pwsh", "powershell"):
        found = shutil.which(name)
        if found:
            return found
    raise SystemExit("找不到 PowerShell，无法调用 Word 转 PDF")


def convert(source: pathlib.Path, target: pathlib.Path) -> None:
    if not source.exists():
        raise SystemExit(f"先跑 python scripts/make_samples.py 生成 {source.name}")
    target.unlink(missing_ok=True)
    result = subprocess.run(
        [
            _powershell(),
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(PS_SCRIPT),
            "-In",
            str(source),
            "-Out",
            str(target),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
    )
    if result.returncode != 0 or not target.exists():
        raise SystemExit(f"Word 转 PDF 失败：{result.stdout}\n{result.stderr}")


def watermark_score(png_path: pathlib.Path) -> int:
    """水印灰像素做两次 5x5 腐蚀后剩下的笔画像素数。"""

    import numpy as np
    from PIL import Image, ImageFilter

    array = np.asarray(Image.open(png_path).convert("RGB")).astype(int)
    distance = np.abs(array - np.array(WATERMARK_RGB)).max(axis=2)
    mask = (distance <= COLOR_TOLERANCE).astype(np.uint8) * 255
    image = Image.fromarray(mask)
    for _ in range(2):
        image = image.filter(ImageFilter.MinFilter(5))
    return int((np.asarray(image) > 0).sum())


def build_control() -> None:
    """同内容、仅去掉密级标记的对照组。"""

    payload = build_payload(confidential_draft())
    control = dataclasses.replace(payload, has_confidential=False)
    CONTROL_DOCX.write_bytes(build_document(control, confidential_draft().updated_at))


def main() -> int:
    import fitz  # PyMuPDF

    EVIDENCE.mkdir(exist_ok=True)
    VAR.mkdir(exist_ok=True)
    convert(DOCX, PDF)
    build_control()
    convert(CONTROL_DOCX, CONTROL_PDF)

    lines = [
        f"source= samples/{DOCX.name}",
        f"pdf= evidence/{PDF.name}",
        f"watermark= {WATERMARK_TEXT}",
        f"detector= eroded near-#C0C0C0 stroke pixels >= {SCORE_THRESHOLD} (or text extraction hit)",
        "",
    ]
    document = fitz.open(PDF)
    all_hit = True
    for index in range(document.page_count):
        page = document[index]
        pixmap = page.get_pixmap(dpi=150)
        image = EVIDENCE / f"watermark-page{index + 1}.png"
        pixmap.save(image)
        text_hit = WATERMARK_TEXT in page.get_text()
        score = watermark_score(image)
        hit = text_hit or score >= SCORE_THRESHOLD
        all_hit = all_hit and hit
        lines.append(
            f"page {index + 1}: {image.name} {pixmap.width}x{pixmap.height}px "
            f"text_hit={text_hit} watermark_score={score} watermark={hit}"
        )

    control = fitz.open(CONTROL_PDF)
    control_scores = []
    for index in range(control.page_count):
        image = VAR / f"control-page{index + 1}.png"
        control[index].get_pixmap(dpi=150).save(image)
        control_scores.append(watermark_score(image))
        image.unlink(missing_ok=True)
    control_ok = all(score < SCORE_THRESHOLD for score in control_scores)

    # 第 2 页局部放大，方便肉眼确认水印压在表格上
    from PIL import Image

    zoom_path = VAR / "page2-200.png"
    fitz.open(PDF)[1].get_pixmap(dpi=200).save(zoom_path)
    picture = Image.open(zoom_path)
    width, height = picture.size
    picture.crop(
        (int(width * 0.12), int(height * 0.28), int(width * 0.88), int(height * 0.72))
    ).save(EVIDENCE / "watermark-detail.png")
    zoom_path.unlink(missing_ok=True)

    lines.extend(
        [
            "",
            "control= same content, has_confidential=false",
            f"control_watermark_scores= {control_scores}",
            f"control_below_threshold= {control_ok}",
            f"page_count= {document.page_count}",
            f"every_page_has_watermark= {all_hit and control_ok}",
        ]
    )
    output = "\n".join(lines) + "\n"
    (EVIDENCE / "watermark-pages.txt").write_text(output, encoding="utf-8")
    print(output)
    if not (all_hit and control_ok):
        print("警告：水印校验未全部通过，请人工核对截图", file=sys.stderr)
    return 0 if (all_hit and control_ok) else 1


if __name__ == "__main__":
    sys.exit(main())
