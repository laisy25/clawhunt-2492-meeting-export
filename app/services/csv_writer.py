"""CSV 导出：UTF-8 带 BOM、CRLF、列头固定，Excel 双击打开不乱码。"""

from __future__ import annotations

import csv
import io

from app.services.content import CSV_HEADERS, ExportPayload


def build_action_items_csv(payload: ExportPayload) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\r\n", quoting=csv.QUOTE_MINIMAL)
    writer.writerow(CSV_HEADERS)
    for item in payload.action_items:
        writer.writerow(
            (
                item.task,
                item.owner,
                item.due_date,
                item.priority,
                item.source_section,
            )
        )
    # \ufeff 必须写在编码结果的最前面，否则 Excel 会按本地代码页解码成乱码
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")
