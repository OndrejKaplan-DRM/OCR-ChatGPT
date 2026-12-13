"""Portable document exports from analyzed pages, in their established reading order."""

import io
import json
import re
from decimal import Decimal
from statistics import median

from docx import Document
from docx.oxml import OxmlElement
from docx.shared import Emu, Pt, Mm
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH
from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, Side, PatternFill
from openpyxl.utils import get_column_letter


def _xml_text(text):
    """Use a visible replacement for code points that Office XML cannot represent."""
    return "".join(ch if ch in "\t\n\r" or 32 <= ord(ch) <= 0xD7FF
                   or 0xE000 <= ord(ch) <= 0xFFFD or 0x10000 <= ord(ch) <= 0x10FFFF
                   else "\uFFFD" for ch in text)


def _paragraph_text(block, by_id):
    return "".join(by_id[key].get("prefix", " " if i else "") + by_id[key]["text"]
                   for i, key in enumerate(block["line_ids"]))


def _cell_rows(table, by_id):
    return [[cell["text"] if cell.get("native") else " ".join(by_id[i]["text"] for i in cell["line_ids"]) for cell in row]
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


COLORS = {"high": "FFD2CE", "medium": "FFF0B9", "low": "E3F4E9"}


def _color(lines):
    levels = {l.get("risk") for l in lines}
    return next((color for level, color in COLORS.items() if level in levels), None)


def _shade(element, color):
    if color:
        fill = OxmlElement("w:shd")
        fill.set(qn("w:fill"), color)
        element.append(fill)


def _box(item):
    return item.get("layout_box") or item.get("box") or [0, 0, 1, 24]


def _height(item):
    box = _box(item)
    return max(1, box[3] - box[1])


class Typography:
    """One font, up to three size bands per page, robust against isolated tall glyphs."""
    def __init__(self, page, content_width):
        self.by_id = {line["id"]: line for line in page["lines"]}
        self.scale = content_width.pt / max(1, page.get("layout_width") or page.get("width", 1400))
        heights = [_height(line) for line in page["lines"] if line.get("text")]
        self.median = median(heights or [24])
        self.base = min(13, max(9, round(self.median * self.scale * 1.24)))
        self.left = min((_box(l)[0] for l in page["lines"]), default=0)

    def format(self, paragraph, lines, in_cell=False):
        if not lines:
            return
        ratio = median(_height(l) for l in lines) / self.median
        size = self.base
        if ratio > 1.38:
            size = round(self.base * 1.55)
        elif ratio < .78:
            size = max(8, self.base - 2)
        gaps = [(_box(b)[1] - _box(a)[1]) * self.scale for a, b in zip(lines, lines[1:])]
        leading = median(gaps) if gaps else size * 1.22
        fmt = paragraph.paragraph_format
        fmt.line_spacing = Pt(round(max(size * 1.16, min(leading, size * 1.75)), 1))
        fmt.space_after = Pt(0 if in_cell else size * .5)
        if not in_cell:
            fmt.left_indent = Pt(min(185, max(0, (_box(lines[0])[0] - self.left) * self.scale)))
        paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
        for i, line in enumerate(lines):
            text = line.get("prefix", " " if i else "") + line["text"]
            run = paragraph.add_run(_xml_text(text))
            run.font.size = Pt(size)
            run.bold = ratio > 1.38
            if not in_cell:
                _shade(run._r.get_or_add_rPr(), _color([line]))


def _word(pages, stream):
    document = Document()
    document.styles["Normal"].font.name = "Calibri"
    document.styles["Normal"].font.size = Pt(11)
    section = document.sections[0]
    section.page_width, section.page_height = Mm(210), Mm(297)
    section.left_margin = section.right_margin = Mm(16)
    section.top_margin = section.bottom_margin = Mm(15)
    content_width = Emu(section.page_width - section.left_margin - section.right_margin)
    for i, page in enumerate(pages):
        style = Typography(page, content_width)
        if i:
            document.add_page_break()
        for block, data in _page_blocks(page):
            if block["type"] == "paragraph":
                style.format(document.add_paragraph(), [style.by_id[k] for k in block["line_ids"]])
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
            ys = table.get("y_edges")
            for r, row in enumerate(grid.rows):
                if ys:
                    row.height = Pt(max(12, min(160, (ys[r+1] - ys[r]) * style.scale)))
                for c, (width, cell) in enumerate(zip(widths, row.cells)):
                    cell.width = width
                    source = table["cells"][r][c]
                    lines = [style.by_id[k] for k in source["line_ids"]]
                    if source.get("native") and data[r][c]:
                        cell.text = _xml_text(data[r][c])
                    else:
                        style.format(cell.paragraphs[0], lines, in_cell=True)
                    _shade(cell._tc.get_or_add_tcPr(), _color(lines))
                row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
            for r, c, bottom, right in table.get("merges", []):
                grid.cell(r, c).merge(grid.cell(bottom, right))
    document.save(stream)


_NUMBER = re.compile(r"([+−–—-]?)(0|[1-9][0-9]*)(?:([.,])([0-9]+))?")
_ID_HEADER = re.compile(r"\b(id|ičo|dič|iban|kód|code|vs|symbol|telefon|tel|psč)\b", re.I)


def _number(text):
    number = _NUMBER.fullmatch(text)
    if not number:
        return None
    sign, integer, _, fraction = number.groups()
    # Leave ambiguous grouping (e.g. 1.275), leading zeros and >15 digits as text.
    if len(integer + (fraction or "")) > 15 or (fraction and len(fraction) == 3 and integer != "0"):
        return None
    negative = sign in {"−", "-", "–", "—"}
    value = Decimal(("-" if negative else "") + integer + ("." + fraction if fraction else ""))
    return value, ("0." + "0" * len(fraction) if fraction else "0")


def _excel_value(cell, text, table_data=False, header="", evidence=()):
    # openpyxl infers formulas and Excel error types when assigning raw strings.
    clean = _xml_text(text)
    if len(clean.encode("utf-16-le")) // 2 > 32767:
        raise ValueError("Text buňky překračuje limit Excelu (32 767 znaků). Použijte export JSON.")
    cell.value = clean
    cell.data_type = "s"
    cell.number_format = "@"
    parsed = _number(clean) if table_data and not _ID_HEADER.search(header) else None
    if parsed:
        # A conflicting digit or sign stays textual. Different dash glyphs with
        # identical digits have one numeric interpretation and retain their audit note.
        alternatives = [line["alternative"] for line in evidence if line.get("alternative") is not None and line.get("status") != "approved"]
        if all((peer := _number(alt)) and peer[0] == parsed[0] for alt in alternatives):
            cell.value, cell.number_format = parsed
    reasons = [reason for line in evidence for reason in line.get("reasons", [])]
    if clean[:1] in {"–", "—"} and cell.data_type == "n":
        reasons.append("Pomlčka před číslem byla v číselném exportu vyložena jako mínus.")
    for line in evidence:
        if line.get("original"):
            state = "Schváleno" if line["status"] == "approved" else "Nahrazeno, ověřte"
            reasons.append(state + ". Původní přepis " + line["original"]["text"])
    if reasons:
        note = "Přepis: " + clean + "\n" + "\n".join(dict.fromkeys(reasons))
        cell.comment = Comment(_xml_text(note), "OCR Studio")
    color = _color(evidence)
    if color:
        cell.fill = PatternFill("solid", fgColor="FF" + color)
    cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)


def _excel(pages, stream):
    book = Workbook()
    rule = Side(style="thin", color="C5CAD0")
    border = Border(top=rule, bottom=rule, left=rule, right=rule)
    previous_name = None
    for i, page in enumerate(pages):
        name = page.get("sheet_name")
        # A long spreadsheet is paginated for display only. Do not lose cell
        # addresses or interpret row 35 as a new header on the second page.
        if not name or previous_name != name or not page.get("sheet_offset"):
            sheet = book.active if i == 0 else book.create_sheet()
            sheet.title = name or f"Strana {i + 1}"
            # Keep each row together in Excel and Calc print previews. A long
            # sheet may span multiple pages vertically without shrinking to one.
            sheet.sheet_properties.pageSetUpPr.fitToPage = True
            sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
            sheet.page_setup.fitToWidth = 1
            sheet.page_setup.fitToHeight = 0
            widths = {}
            headers = {}
        previous_name = name
        at = page.get("sheet_offset", 0) + 1 if len(pages) > 1 else 1
        by_id = {line["id"]: line for line in page["lines"]}
        for block, data in _page_blocks(page):
            rows = data if block["type"] == "table" else [[data]]
            is_table = block["type"] == "table"
            if is_table:
                table = page["tables"][block["table_index"]]
                start = at
                if at == 1 or not name:
                    headers = dict(enumerate(rows[0], 1))
                xs, ys = table["x_edges"], table.get("y_edges")
                span = max(1, xs[-1] - xs[0])
                for col, (a, b) in enumerate(zip(xs, xs[1:]), 1):
                    widths[col] = max(widths.get(col, 0), min(75, max(8, (b-a)*100/span)))
            for row_idx, row in enumerate(rows):
                if is_table and ys:
                    sheet.row_dimensions[at].height = max(16, min(200, 520 * (ys[row_idx+1]-ys[row_idx]) / span))
                for col, value in enumerate(row, start=1):
                    cell = sheet.cell(at, col)
                    if is_table:
                        grid = page["tables"][block["table_index"]]["cells"]
                        source = grid[row_idx][col - 1]
                        evidence = [by_id[i] for i in source["line_ids"]]
                        _excel_value(cell, value, not source.get("explicit_text"), headers.get(col, ""), evidence)
                    else:
                        evidence = [by_id[key] for key in block["line_ids"]]
                        _excel_value(cell, value, evidence=evidence)
                    if is_table:
                        cell.border = border
                    cell.font = Font(name="Calibri", size=11)
                    if not is_table and not page["tables"]:
                        widths[col] = min(85, max(widths.get(col, 12), len(value) + 2))
                if not is_table and page["tables"]:
                    n = max(len(t["x_edges"]) - 1 for t in page["tables"])
                    if n > 1:
                        sheet.merge_cells(start_row=at, end_row=at, start_column=1, end_column=n)
                at += 1
            if is_table:
                for r, c, bottom, right in table.get("merges", []):
                    sheet.merge_cells(start_row=start+r, start_column=c+1,
                                      end_row=start+bottom, end_column=right+1)
            at += 1
        for col, width in widths.items():
            sheet.column_dimensions[get_column_letter(col)].width = width
        if len(widths) > 6:
            sheet.page_setup.orientation = sheet.ORIENTATION_LANDSCAPE
    book.save(stream)


def export_document(pages, format):
    """Export a nonempty sequence of analyzed pages; convert unambiguous table values to numbers only in XLSX."""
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
