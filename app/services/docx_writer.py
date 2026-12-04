"""Word 导出：页眉、七个章节、行动项表，以及「含不公开内容」整页水印。

水印按 Word 的标准做法放在页眉的 VML 形状里（position:absolute + 居中 + -45 度），
页眉对这一节的每一页生效，所以水印是每页都有，不需要逐页插。
"""

from __future__ import annotations

import io
from datetime import datetime, timezone
from xml.sax.saxutils import escape

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from app.services.content import ACTION_ITEM_HEADERS, ExportPayload

HEADER_NOTE = "内部纪要，不对外"
WATERMARK_TEXT = "含不公开内容"
BODY_FONT = "宋体"

# python-docx 的 nsmap 里没有 VML 的 v/o 前缀，水印元素自带命名空间声明
_VML_DECLS = (
    'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
    'xmlns:v="urn:schemas-microsoft-com:vml" '
    'xmlns:o="urn:schemas-microsoft-com:office:office"'
)

_WATERMARK_XML = """
<w:pict {decls}>
  <v:shapetype id="_x0000_t136" coordsize="21600,21600" o:spt="136" adj="10800"
               path="m@7,l@8,m@5,21600l@6,21600e">
    <v:formulas>
      <v:f eqn="sum #0 0 10800"/><v:f eqn="prod #0 2 1"/><v:f eqn="sum 21600 0 @1"/>
      <v:f eqn="sum 0 0 @2"/><v:f eqn="sum 21600 0 @3"/><v:f eqn="if @0 @3 0"/>
      <v:f eqn="if @0 21600 @1"/><v:f eqn="if @0 0 @2"/><v:f eqn="if @0 @4 21600"/>
      <v:f eqn="mid @5 @6"/><v:f eqn="mid @8 @5"/><v:f eqn="mid @7 @8"/>
      <v:f eqn="mid @6 @7"/><v:f eqn="sum @6 0 @5"/>
    </v:formulas>
    <v:path textpathok="t" o:connecttype="custom"
            o:connectlocs="@9,0;@10,10800;@11,21600;@12,10800"
            o:connectangles="270,180,90,0"/>
    <v:textpath on="t" fitshape="t"/>
  </v:shapetype>
  <v:shape id="PowerPlusWaterMarkObject2492" o:spid="_x0000_s2049" type="#_x0000_t136"
           style="position:absolute;margin-left:0;margin-top:0;width:467.9pt;height:104.4pt;
                  rotation:-45;z-index:-251658752;mso-position-horizontal:center;
                  mso-position-horizontal-relative:margin;mso-position-vertical:center;
                  mso-position-vertical-relative:margin"
           o:allowincell="f" fillcolor="#c0c0c0" stroked="f">
    <v:textpath style="font-family:&quot;宋体&quot;;font-size:1pt" string="{text}"/>
  </v:shape>
</w:pict>
"""


def _font(run, name: str = BODY_FONT, size: float | None = None, bold: bool | None = None,
          color: str | None = None) -> None:
    run.font.name = name
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    if color:
        run.font.color.rgb = RGBColor.from_string(color)
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), name)
    rfonts.set(qn("w:ascii"), name)
    rfonts.set(qn("w:hAnsi"), name)


def _bottom_border(paragraph) -> None:
    ppr = paragraph._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), "A6A6A6")
    borders.append(bottom)
    ppr.append(borders)


def _field(paragraph, instruction: str, placeholder: str = "1") -> None:
    run = paragraph.add_run()
    _font(run, size=9, color="808080")
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = instruction
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = placeholder
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    for node in (begin, instr, separate, text, end):
        run._r.append(node)


def _shade(cell, fill: str = "F2F2F2") -> None:
    tcpr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcpr.append(shd)


def _cell_text(cell, text: str, *, bold: bool = False, size: float = 10.5) -> None:
    cell.text = ""
    paragraph = cell.paragraphs[0]
    paragraph.paragraph_format.space_before = Pt(2)
    paragraph.paragraph_format.space_after = Pt(2)
    run = paragraph.add_run(text)
    _font(run, size=size, bold=bold)


def _heading(document, text: str):
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(14)
    paragraph.paragraph_format.space_after = Pt(6)
    paragraph.paragraph_format.keep_with_next = True
    run = paragraph.add_run(text)
    _font(run, size=13, bold=True, color="1F3864")
    return paragraph


def _body(document, text: str, *, indent: bool = False):
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(4)
    paragraph.paragraph_format.line_spacing = 1.35
    if indent:
        paragraph.paragraph_format.first_line_indent = Pt(0)
        paragraph.paragraph_format.left_indent = Cm(0.9)
    run = paragraph.add_run(text)
    _font(run, size=10.5)
    return paragraph


def _numbered(document, items: list[str], prefix: str = "") -> None:
    if not items:
        _body(document, "（无）")
        return
    for index, item in enumerate(items, start=1):
        _body(document, f"{prefix}{index}. {item}", indent=True)


def _add_watermark(document, section) -> None:
    header = section.header
    header.is_linked_to_previous = False
    paragraph = header.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run()
    pict = parse_xml(_WATERMARK_XML.format(decls=_VML_DECLS, text=escape(WATERMARK_TEXT)))
    run._r.append(pict)


def _setup_section(document) -> object:
    section = document.sections[0]
    section.orientation = WD_ORIENT.PORTRAIT
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.2)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.4)
    section.right_margin = Cm(2.4)
    section.different_first_page_header_footer = False

    header = section.header
    header.is_linked_to_previous = False
    paragraph = header.paragraphs[0] if header.paragraphs else header.add_paragraph()
    paragraph.text = ""
    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run = paragraph.add_run(HEADER_NOTE)
    _font(run, size=9, bold=True, color="8C1C13")
    _bottom_border(paragraph)

    footer = section.footer
    footer.is_linked_to_previous = False
    fparagraph = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
    fparagraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    prefix = fparagraph.add_run("第 ")
    _font(prefix, size=9, color="808080")
    _field(fparagraph, " PAGE ")
    middle = fparagraph.add_run(" 页 / 共 ")
    _font(middle, size=9, color="808080")
    _field(fparagraph, " NUMPAGES ")
    suffix = fparagraph.add_run(" 页")
    _font(suffix, size=9, color="808080")
    return section


def _meeting_info(document, payload: ExportPayload) -> None:
    rows = [
        ("会议编号", payload.meeting_no),
        ("会议主题", payload.title),
        ("会议时间", payload.meeting_at),
        ("会议地点", payload.location),
        ("主持人", payload.host),
        ("参会人", payload.attendees),
        ("密级", "内部·含不公开内容" if payload.has_confidential else "内部"),
    ]
    table = document.add_table(rows=len(rows), cols=2)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    for index, (label, value) in enumerate(rows):
        left, right = table.rows[index].cells
        left.width = Cm(3.2)
        right.width = Cm(12.6)
        _cell_text(left, label, bold=True)
        _shade(left)
        _cell_text(right, value or "—")


def _action_table(document, payload: ExportPayload) -> None:
    table = document.add_table(rows=1, cols=len(ACTION_ITEM_HEADERS))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    widths = (Cm(7.2), Cm(4.0), Cm(2.6), Cm(1.8))
    header_cells = table.rows[0].cells
    for cell, title, width in zip(header_cells, ACTION_ITEM_HEADERS, widths):
        cell.width = width
        _cell_text(cell, title, bold=True)
        _shade(cell, "DCE6F1")
    if not payload.action_items:
        row = table.add_row().cells
        row[0].merge(row[-1])
        _cell_text(table.rows[-1].cells[0], "（本次会议未形成行动项）")
        return
    for item in payload.action_items:
        cells = table.add_row().cells
        values = (item.task, item.owner, item.due_date or "—", item.priority)
        for cell, value, width in zip(cells, values, widths):
            cell.width = width
            _cell_text(cell, value)


def _leads_table(document, payload: ExportPayload) -> None:
    if not payload.leads:
        _body(document, "（无）")
        return
    headers = ("线索对象", "事项", "对接人", "状态")
    widths = (Cm(4.6), Cm(6.4), Cm(3.0), Cm(1.8))
    table = document.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    for cell, title, width in zip(table.rows[0].cells, headers, widths):
        cell.width = width
        _cell_text(cell, title, bold=True)
        _shade(cell, "DCE6F1")
    for lead in payload.leads:
        cells = table.add_row().cells
        for cell, value, width in zip(cells, (lead.partner, lead.topic, lead.contact, lead.status), widths):
            cell.width = width
            _cell_text(cell, value or "—")


def build_document(payload: ExportPayload, source_updated_at: datetime | None = None) -> bytes:
    """生成 docx 字节。同样的数据 + 同样的更新时间 → 字节完全一致（便于对账）。"""

    document = Document()
    section = _setup_section(document)

    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_before = Pt(6)
    title_run = title.add_run("会议纪要")
    _font(title_run, size=20, bold=True, color="1F3864")

    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle_run = subtitle.add_run(f"{payload.title}　·　{payload.meeting_no}")
    _font(subtitle_run, size=10.5, color="595959")

    _heading(document, "一、会议信息")
    _meeting_info(document, payload)

    _heading(document, "二、概要")
    _body(document, payload.summary or "（无）")

    _heading(document, "三、要点")
    _numbered(document, payload.key_points)

    _heading(document, "四、决议")
    _numbered(document, payload.resolutions)

    _heading(document, "五、行动项表")
    _action_table(document, payload)

    _heading(document, "六、对接线索")
    _leads_table(document, payload)

    _heading(document, "七、待确认问题")
    _numbered(document, payload.open_questions)

    properties = document.core_properties
    properties.title = f"会议纪要 {payload.meeting_no}"
    properties.subject = "内部纪要，不对外"
    properties.author = "会员空间平台 · 运营辅助"
    properties.last_modified_by = "会员空间平台 · 运营辅助"
    properties.category = "会后总结导出"
    properties.comments = "内部纪要，不对外"
    stamp = source_updated_at or datetime(2026, 1, 1, tzinfo=timezone.utc)
    if stamp.tzinfo is None:
        # SQLite 读回来没有 tzinfo，库内时间一律按 UTC 认
        stamp = stamp.replace(tzinfo=timezone.utc)
    stamp = stamp.astimezone(timezone.utc)
    properties.created = stamp
    properties.modified = stamp

    if payload.has_confidential:
        _add_watermark(document, section)

    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()
