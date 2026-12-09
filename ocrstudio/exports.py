"""Portable document exports from analyzed pages, in their established reading order."""

import io
import json

from docx import Document
from docx.oxml import OxmlElement
from docx.shared import Emu, Pt
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, Side
from openpyxl.utils import get_column_letter


def _xml_text(text):
    """Use a visible replacement for code points that Office XML cannot represent."""
    return "".join(ch if ch in "\t\n\r" or 32 <= ord(ch) <= 0xD7FF
                   or 0xE000 <= ord(ch) <= 0xFFFD or 0x10000 <= ord(ch) <= 0x10FFFF
                   else "\uFFFD" for ch in text)


def _paragraph_text(block, by_id):
    return " ".join(by_id[i]["text"] for i in block["line_ids"])


def _cell_rows(table, by_id):
    return [[" ".join(by_id[i]["text"] for i in cell["line_ids"]) for cell in row]
            for row in table["cells"]]


def _page_blocks(page):
    # Resolve from the current lines so a reviewed text also reaches each export.
    by_id = {line["id"]: line for line in page["lines"]}
    for block in page["blocks"]:
        if block["type"] == "table":
            table = page["tables"][block["table_index"]]
            yield block, _cell_rows(table, by_id)
        else:
            yield block, _paragraph_text(block, by_id)


def _plain(page):
    output = []
    for block, data in _page_blocks(page):
        if block["type"] == "table":
            output.append("\n".join("\t".join(row) for row in data))
        else:
            output.append(data)
    return "\n\n".join(output)


def _word(pages, stream):
    document = Document()
    document.styles["Normal"].font.name = "Calibri"
    document.styles["Normal"].font.size = Pt(11)
    section = document.sections[0]
    content_width = section.page_width - section.left_margin - section.right_margin
    for i, page in enumerate(pages):
        if i:
            document.add_page_break()
        for block, data in _page_blocks(page):
            if block["type"] == "paragraph":
                document.add_paragraph(_xml_text(data))
                continue
            table = page["tables"][block["table_index"]]
            edges = table["x_edges"]
            widths = [Emu(round(content_width * (b - a) / (edges[-1] - edges[0])))
                      for a, b in zip(edges, edges[1:])]
            grid = document.add_table(rows=len(data), cols=len(widths))
            grid.style = "Table Grid"
            grid.autofit = False
            for column, width in zip(grid.columns, widths):
                column.width = width
            for values, row in zip(data, grid.rows):
                for value, width, cell in zip(values, widths, row.cells):
                    cell.width = width
                    cell.text = _xml_text(value)
                row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
    document.save(stream)


def _excel_value(cell, text):
    # openpyxl infers formulas and Excel error types when assigning raw strings.
    clean = _xml_text(text)
    if len(clean.encode("utf-16-le")) // 2 > 32767:
        raise ValueError("Text buňky překračuje limit Excelu (32 767 znaků). Použijte export JSON.")
    cell.value = clean
    cell.data_type = "s"
    cell.number_format = "@"
    cell.alignment = Alignment(vertical="top", wrap_text=True)


def _excel(pages, stream):
    book = Workbook()
    rule = Side(style="thin", color="C5CAD0")
    border = Border(top=rule, bottom=rule, left=rule, right=rule)
    for i, page in enumerate(pages):
        sheet = book.active if i == 0 else book.create_sheet()
        sheet.title = f"Strana {i + 1}"
        at = 1
        widths = {}
        for block, data in _page_blocks(page):
            rows = data if block["type"] == "table" else [[data]]
            for row in rows:
                for col, value in enumerate(row, start=1):
                    cell = sheet.cell(at, col)
                    _excel_value(cell, value)
                    if block["type"] == "table":
                        cell.border = border
                    cell.font = Font(name="Calibri", size=11)
                    widths[col] = min(85, max(widths.get(col, 12), len(value) + 2))
                at += 1
            at += 1
        for col, width in widths.items():
            sheet.column_dimensions[get_column_letter(col)].width = width
    book.save(stream)


def export_document(pages, format):
    """Export a nonempty sequence of analyzed pages; all OCR cell values remain strings."""
    pages = list(pages)
    if not pages:
        raise ValueError("Pro export vyberte alespoň jednu stránku.")
    if format == "json":
        # ensure_ascii preserves any isolated surrogate in a forensic transcript.
        return json.dumps({"schema_version": 1, "pages": pages}, ensure_ascii=True,
                          allow_nan=False, indent=2).encode("utf-8")
    if format == "txt":
        return "\n\f\n".join(_plain(page) for page in pages).encode("utf-8", errors="replace")
    stream = io.BytesIO()
    if format == "docx":
        _word(pages, stream)
    elif format == "xlsx":
        _excel(pages, stream)
    else:
        raise ValueError("Podporované formáty jsou TXT, JSON, DOCX a XLSX.")
    return stream.getvalue()
