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

from docx import Document
from docx.table import Table
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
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
    for logical in text.expandtabs(4).split("\n"):
        segment = ""
        used = 0
        for word in re.findall(r"\S+\s*|\s+", logical):
            advance = pdfmetrics.stringWidth(word, FONT, size)
            if segment and used + advance > limit:
                yield segment.rstrip()
                segment, used = "", 0
            if advance > limit:
                for char in word:
                    glyph = pdfmetrics.stringWidth(char, FONT, size)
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
        self.pdf.drawString(x, HEIGHT - y - size, text)
        key = f"L{len(self.page['lines']) + 1}"
        length = min(width, pdfmetrics.stringWidth(text, FONT, size))
        self.page["lines"].append(dict(id=key, text=text, box=_box(x, y, max(1, length), size * 1.15),
                                       status="native", source="primary", words=[], confidence=None,
                                       alternative=None, alternative_count=None, char_count=len(text),
                                       reasons=[], differences=[], risk="native"))
        return key

    def paragraph(self, text, size=11):
        width = WIDTH - 2 * MARGIN
        block = previous = None
        for part in _fit_lines(text, width, size):
            self.ensure(1.38 * size)
            if part:
                if self.page is not previous:
                    previous = self.page
                    block = dict(type="paragraph", text="", line_ids=[], box=_box(MARGIN, self.cursor, width, size))
                    self.page["blocks"].append(block)
                block["line_ids"].append(self.line(part, MARGIN, self.cursor, size, width))
                block["text"] = (block["text"] + " " + part).strip()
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

    def grid(self, rows, weights):
        if not weights:
            return
        if len(weights) > 40:
            raise DocumentError("Náhled podporuje až 40 sloupců v jedné tabulce.")
        widths = [(WIDTH - 2 * MARGIN) * w / sum(weights) for w in weights]
        size = min(10, max(5, 65 / len(widths)))
        table = None
        for row in rows:
            values = list(row) + [""] * (len(widths)-len(row))
            wraps = [list(_fit_lines(t, w, size)) for t, w in zip(values, widths)]
            h = max(map(len, wraps)) * size * 1.3 + 9
            if h > HEIGHT - 2 * MARGIN:
                raise DocumentError("Příliš dlouhý obsah buňky pro jednostránkový náhled.")
            if self.cursor + h > HEIGHT - MARGIN:
                self.new_page()
                table = None
            if table is None:
                edges = [MARGIN]
                for w in widths:
                    edges.append(edges[-1] + w)
                table = dict(box=_box(MARGIN, self.cursor, sum(widths), 0), rows=[], cells=[],
                             x_edges=[round(x * UNIT) for x in edges], y_edges=[round(self.cursor * UNIT)])
                self.page["blocks"].append(dict(type="table", table_index=len(self.page["tables"]), box=table["box"]))
                self.page["tables"].append(table)
            cells = []
            x = MARGIN
            for value, lines, width in zip(values, wraps, widths):
                self.pdf.setLineWidth(.55)
                self.pdf.setStrokeColorRGB(.35, .43, .40)
                self.pdf.rect(x, HEIGHT-self.cursor-h, width, h)
                ids = []
                if value:
                    for j, part in enumerate(lines):
                        ids.append(self.line(part, x+4, self.cursor+4+j*size*1.3, size, width-6))
                cells.append(dict(text=value, box=_box(x, self.cursor, width, h), line_ids=ids, native=True))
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
            check_context(page["lines"])
            for line in page["lines"]:
                assess(line)
            page["status_counts"] = {s: sum(l["status"] == s for l in page["lines"]) for s in ("native", "review")}
        self.pdf.showPage()
        self.pdf.save()
        return self.stream.getvalue(), self.pages


def _word(data, preview):
    doc = Document(io.BytesIO(data))
    for block in doc.iter_inner_content():
        if isinstance(block, Table):
            widths = [max(1, c.width.pt if c.width else 40) for c in block.columns]
            preview.grid(([c.text for c in row.cells] for row in block.rows), widths)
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
            preview.grid(([_value(c) for c in row] for row in sheet.iter_rows()), widths)
            for picture in sheet._images:
                preview.picture(picture._data())
    finally:
        workbook.close()


def render_office(data):
    try:
        with ZipFile(io.BytesIO(data)) as archive:
            members = archive.infolist()
            if len(members) > 5000 or sum(f.file_size for f in members) > 96 * 1024**2:
                raise DocumentError("Rozbalený dokument Office je příliš velký.")
            names = archive.namelist()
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
