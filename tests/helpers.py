"""测试用的小工具：把 docx / csv 读回成可断言的结构。"""

from __future__ import annotations

import csv
import io
import re

from docx import Document

CODE_IN_TEXT = re.compile(r"(?<![A-Za-z0-9])S\d{1,2}(?!\d)")


def document_from_bytes(content: bytes) -> Document:
    return Document(io.BytesIO(content))


def document_text(document: Document) -> str:
    """正文段落 + 所有表格单元格 + 页眉页脚，拼成一段文本。"""

    chunks: list[str] = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            chunks.extend(cell.text for cell in row.cells)
    for section in document.sections:
        chunks.extend(paragraph.text for paragraph in section.header.paragraphs)
        chunks.extend(paragraph.text for paragraph in section.footer.paragraphs)
    return "\n".join(chunks)


def table_rows(table) -> list[list[str]]:
    return [[cell.text for cell in row.cells] for row in table.rows]


def find_table(document: Document, first_header: str):
    """按表头首列找到表格。"""

    for table in document.tables:
        rows = table_rows(table)
        if rows and rows[0] and rows[0][0] == first_header:
            return table
    raise AssertionError(f"找不到表头为 {first_header!r} 的表格")


def csv_rows(content: bytes) -> list[list[str]]:
    text = content.decode("utf-8-sig")
    return list(csv.reader(io.StringIO(text)))


def codes_in(text: str) -> list[str]:
    return CODE_IN_TEXT.findall(text)
