"""Portable, bounded preview of ordinary DOCX paragraphs, grids, pictures and XLSX sheets.

Construct both the visible PDF and exact text coordinates in the same pass.
No external converter, macro execution or re-OCR of native text is required.
"""

from __future__ import annotations

import io
import re
import threading
from datetime import datetime
from pathlib import Path
from zipfile import ZipFile

from defusedxml.ElementTree import iterparse
from docx import Document
from docx.table import Table
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter, range_boundaries
from PIL import Image
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from .documents import DPI, MAX_PAGES, DocumentError

FONT = "StudioSans"
WIDTH, HEIGHT, MARGIN = 595, 842, 38
LOCK = threading.Lock()
UNIT = DPI / 72


def _fit_lines(text, width, size):
    """Wrap words at actual glyph advances, including long IDs without blanks."""
    limit = max(8, width - 8)
    for logical in text.split("\n"):
        segment = ""
        used = 0
        for word in re.findall(r"\S+\s*|\s+", logical):
            advance = pdfmetrics.stringWidth(word.expandtabs(4), FONT, size)
            if segment and used + advance > limit:
                yield segment.rstrip()
                segment, used = "", 0
            if advance > limit:
                for char in word:
                    glyph = pdfmetrics.stringWidth(char.expandtabs(4), FONT, size)
                    if segment and used + glyph > limit:
                        yield segment
                        segment, used = "", 0
                    segment += char
                    used += glyph
            else:
                segment += word
                used += advance
        yield segment.rstrip()


def _box(x, y, w, h):
    return [round(v * UNIT) for v in (x, y, x + w, y + h)]


def _row_groups(rows, widths, spans, size):
    """Keep connected vertical merges together when sharing a preview sheet."""
    group, end = [], -1
    for number, row in enumerate(rows):
        values = list(row) + [""] * (len(widths)-len(row))
        if len(values) != len(widths):
            raise DocumentError("Počet buněk přesahuje počet sloupců v tabulce.")
        visible = list(widths)
        for c in range(len(widths)):
            if (number, c) in spans:
                _, _, bottom, right = spans[number, c]
                end = max(end, bottom)
                visible[c] = sum(widths[c:right+1])
        wraps = [list(_fit_lines(t, w, size)) for t, w in zip(values, visible)]
        h = max(map(len, wraps)) * size * 1.3 + 9
        group.append((number, values, wraps, visible, h))
        if number >= end:
            height = sum(item[-1] for item in group)
            if height > HEIGHT - 2 * MARGIN:
                raise DocumentError("Buňka nebo sloučená oblast je vyšší než strana náhledu. Rozdělte tabulku.")
            for i, item in enumerate(group):
                yield (*item, height if not i else 0)
            group = []
    if group:
        raise DocumentError("Sloučená oblast přesahuje konec tabulky.")


class Preview:
    def __init__(self):
        if FONT not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(FONT, str(Path(__file__).parent / "assets/DejaVuSans.ttf")))
        self.stream = io.BytesIO()
        self.pdf = Canvas(self.stream, pagesize=(WIDTH, HEIGHT), invariant=True)
        self.pages = []
        self.new_page()

    def new_page(self):
        if len(self.pages) >= MAX_PAGES:
            raise DocumentError("Dokument Office přesahuje 200 stran náhledu.")
        if self.pages:
            self.pdf.showPage()
        self.page = dict(lines=[], tables=[], blocks=[], regions=[], rotation=0, engines=["Office"],
                         warnings=["Zjednodušený náhled Office. Text pochází přímo ze souboru."])
        self.pages.append(self.page)
        self.cursor = MARGIN

    def ensure(self, space):
        if self.cursor + space > HEIGHT - MARGIN:
            self.new_page()

    def line(self, text, x, y, size, width):
        self.pdf.setFont(FONT, size)
        self.pdf.drawString(x, HEIGHT - y - size, text.expandtabs(4))
        key = f"L{len(self.page['lines']) + 1}"
        length = min(width, pdfmetrics.stringWidth(text.expandtabs(4), FONT, size))
        self.page["lines"].append(dict(id=key, text=text, box=_box(x, y, max(1, length), size * 1.15),
                                       status="native", source="primary", words=[], confidence=None,
                                       alternative=None, alternative_count=None, char_count=len(text),
                                       reasons=[], differences=[], risk="native"))
        return key

    def paragraph(self, text, size=11):
        width = WIDTH - 2 * MARGIN
        block = previous = None
        end = 0
        for part in _fit_lines(text, width, size):
            self.ensure(1.38 * size)
            if part:
                if self.page is not previous:
                    previous = self.page
                    block = dict(type="paragraph", text="", line_ids=[], native=True, box=_box(MARGIN, self.cursor, width, size))
                    self.page["blocks"].append(block)
                block["line_ids"].append(self.line(part, MARGIN, self.cursor, size, width))
                position = text.index(part, end)
                separator = text[end:position]
                self.page["lines"][-1]["prefix"] = separator
                block["text"] += separator + part
                end = position + len(part)
                block["box"][3] = round((self.cursor + size * 1.15) * UNIT)
            self.cursor += size * 1.38
        self.cursor += size * .5

    def picture(self, blob):
        with Image.open(io.BytesIO(blob)) as img:
            if img.width * img.height > 55_000_000:
                raise DocumentError("Obrázek v dokumentu Office je příliš velký.")
            ratio = min((WIDTH - 2 * MARGIN) / img.width, (HEIGHT - 2 * MARGIN) / img.height, 1)
            w, h = ratio * img.width, ratio * img.height
            self.ensure(h)
            self.pdf.drawImage(ImageReader(io.BytesIO(blob)), MARGIN, HEIGHT-self.cursor-h, w, h, mask="auto")
            self.page["regions"].append(dict(type="untranscribed", box=_box(MARGIN, self.cursor, w, h)))
            self.page["warnings"].append("Vložený obrázek lze přečíst tlačítkem Rozpoznat na této straně.")
            self.cursor += h + 8

    def grid(self, rows, weights, merges=(), sheet_name=None, text_cells=()):
        if not weights:
            return
        if len(weights) > 40:
            raise DocumentError("Náhled podporuje až 40 sloupců v jedné tabulce.")
        widths = [(WIDTH - 2 * MARGIN) * w / sum(weights) for w in weights]
        size = min(10, max(5, 65 / len(widths)))
        spans = {}
        for r, c, bottom, right in merges:
            for y in range(r, bottom+1):
                for x in range(c, right+1):
                    if (y, x) in spans:
                        raise DocumentError("Sloučené buňky se překrývají.")
                    spans[y, x] = (r, c, bottom, right)
        table = None
        for number, values, wraps, spans_width, h, reserve in _row_groups(rows, widths, spans, size):
            if reserve and self.cursor + reserve > HEIGHT - MARGIN:
                self.new_page()
                table = None
            if table is None:
                first = number
                if sheet_name:
                    self.page.update(sheet_name=sheet_name, sheet_offset=number)
                edges = [MARGIN]
                for w in widths:
                    edges.append(edges[-1] + w)
                table = dict(box=_box(MARGIN, self.cursor, sum(widths), 0), rows=[], cells=[], merges=[],
                             x_edges=[round(x * UNIT) for x in edges], y_edges=[round(self.cursor * UNIT)])
                self.page["blocks"].append(dict(type="table", table_index=len(self.page["tables"]), box=table["box"]))
                self.page["tables"].append(table)
            cells = []
            x = MARGIN
            for c, (value, lines, width) in enumerate(zip(values, wraps, widths)):
                self.pdf.setLineWidth(.55)
                self.pdf.setStrokeColorRGB(.35, .43, .40)
                span = spans.get((number,c))
                visible_width = width
                if span:
                    top, left, bottom, right = span
                    if number == top and c == left:
                        visible_width = spans_width[c]
                        table["merges"].append([top-first, left, bottom-first, right])
                    base = HEIGHT-self.cursor
                    if c == left:
                        self.pdf.line(x, base, x, base-h)
                    if c == right:
                        self.pdf.line(x+width, base, x+width, base-h)
                    if number == top or number == first:
                        self.pdf.line(x, base, x+width, base)
                    if number == bottom:
                        self.pdf.line(x, base-h, x+width, base-h)
                else:
                    self.pdf.rect(x, HEIGHT-self.cursor-h, width, h)
                ids = []
                if value:
                    for j, part in enumerate(lines):
                        ids.append(self.line(part, x+4, self.cursor+4+j*size*1.3, size, visible_width-6))
                cells.append(dict(text=value, box=_box(x, self.cursor, visible_width, h),
                                  line_ids=ids, native=True))
                if (number, c) in text_cells:
                    cells[-1]["explicit_text"] = True
                x += width
            table["rows"].append(values)
            table["cells"].append(cells)
            self.cursor += h
            table["box"][3] = round(self.cursor * UNIT)
            table["y_edges"].append(table["box"][3])
        self.cursor += 12

    def finish(self):
        from .context import check_context
        from .review import assess
        for page in self.pages:
            for table in page["tables"]:
                for span in table["merges"]:
                    table["cells"][span[0]][span[1]]["box"][3] = table["y_edges"][span[2]+1]
                table["merges"] = [s for s in table["merges"] if s[:2] != s[2:]]
            check_context(page["lines"])
            for line in page["lines"]:
                assess(line)
            page["status_counts"] = {s: sum(l["status"] == s for l in page["lines"]) for s in ("native", "review")}
        self.pdf.showPage()
        self.pdf.save()
        return self.stream.getvalue(), self.pages


def _word_grid(block, preview):
    # python-docx repeats the same XML cell at every position of a merge.
    # Identity matters. Separate cells with identical amounts must remain distinct.
    widths = [max(1, c.width.pt if c.width else 40) for c in block.columns]
    if len(widths) > 40 or len(block.rows) * len(widths) > 50000:
        raise DocumentError("Tabulka přesahuje limit 40 sloupců nebo 50 000 buněk.")
    anchors = {}
    rows = []
    for r, row in enumerate(block.rows):
        values = [""] * row.grid_cols_before
        for cell in row.cells:
            c = len(values)
            if cell._tc in anchors:
                loc = anchors[cell._tc]
                loc[2], loc[3] = r, max(loc[3], c)
                values.append("")
            else:
                anchors[cell._tc] = [r, c, r, c]
                values.append(cell.text)
        rows.append(values)
    preview.grid(rows, widths, [loc for loc in anchors.values() if loc[:2] != loc[2:]])


def _word(data, preview):
    doc = Document(io.BytesIO(data))
    for block in doc.iter_inner_content():
        if isinstance(block, Table):
            _word_grid(block, preview)
        else:
            title = block.style.name.startswith(("Heading", "Title")) if block.style else False
            if block.text or not block.runs:
                preview.paragraph(block.text, 16 if title else 11)
            for drawing in block._p.xpath(".//a:blip"):
                rel = drawing.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed")
                if rel:
                    preview.picture(doc.part.related_parts[rel].blob)
            if block._p.xpath('.//w:br[@w:type="page"]'):
                preview.new_page()


def _value(cell):
    value = cell.value
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, int) and re.fullmatch("0{2,}", cell.number_format):
        return str(value).zfill(len(cell.number_format))
    return str(value)


def _excel(data, preview):
    workbook = load_workbook(io.BytesIO(data), data_only=False, keep_links=False)
    try:
        for i, sheet in enumerate(workbook.worksheets):
            if sheet.max_column > 40 or sheet.max_row * sheet.max_column > 50000:
                raise DocumentError("List přesahuje limit 40 sloupců nebo 50 000 buněk.")
            if i:
                preview.new_page()
            preview.page["sheet_name"] = sheet.title
            widths = [min(60, max(5, sheet.column_dimensions[get_column_letter(c)].width))
                      for c in range(1, sheet.max_column+1)]
            merges = [[a.min_row-1, a.min_col-1, a.max_row-1, a.max_col-1] for a in sheet.merged_cells.ranges]
            text_cells = {(c.row-1, c.column-1) for row in sheet.iter_rows() for c in row
                          if c.value is not None and c.data_type in ("s", "inlineStr", "f")}
            preview.grid(([_value(c) for c in row] for row in sheet.iter_rows()), widths, merges, sheet.title, text_cells)
            for picture in sheet._images:
                preview.picture(picture._data())
    finally:
        workbook.close()


def _check_spreadsheets(archive, paths):
    # openpyxl expands a merge during import, before max_row can be checked.
    for path in paths:
        if not (path.startswith("xl/worksheets/") and path.endswith(".xml")):
            continue
        covered = 0
        with archive.open(path) as file:
            for _, element in iterparse(file, events=("end",)):
                if element.tag.endswith("}mergeCell"):
                    l, top, r, bottom = range_boundaries(element.attrib["ref"])
                    covered += (bottom-top+1) * (r-l+1)
                    if not (1 <= l <= r <= 40 and 1 <= top <= bottom and r*bottom <= 50000 and covered <= 50000):
                        raise DocumentError("Sloučená oblast přesahuje limit 40 sloupců nebo 50 000 buněk.")
                element.clear()


def render_office(data):
    try:
        with ZipFile(io.BytesIO(data)) as archive:
            members = archive.infolist()
            if len(members) > 5000 or sum(f.file_size for f in members) > 96 * 1024**2:
                raise DocumentError("Rozbalený dokument Office je příliš velký.")
            names = archive.namelist()
            if "xl/workbook.xml" in names:
                _check_spreadsheets(archive, names)
        with LOCK:
            preview = Preview()
            if "word/document.xml" in names:
                _word(data, preview)
            elif "xl/workbook.xml" in names:
                _excel(data, preview)
            else:
                raise DocumentError("Vyberte soubor DOCX nebo XLSX.")
            return preview.finish()
    except DocumentError:
        raise
    except Exception as exc:
        raise DocumentError("Dokument Office nelze načíst. Ověřte jeho formát, ochranu a vložené obrázky.") from exc
