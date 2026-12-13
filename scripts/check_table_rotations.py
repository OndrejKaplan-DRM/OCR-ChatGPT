"""Measure two synthetic tables at all four PDF rotations, including project and XLSX roundtrips."""
from __future__ import annotations

from io import BytesIO
from pathlib import Path
import sys

from openpyxl import load_workbook
from pypdf import PdfReader, PdfWriter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ocrstudio.__main__ import _process
from ocrstudio.exports import export_document
from ocrstudio.project import open_project, save_project
from ocrstudio.recheck import reread
from ocrstudio.service import Library


def batch(start):
    rows = [["Kód", "Položka", "Množství", "Cena za kus"]]
    return rows + [[f"{i:05d}", f"Papír A{i%5}", str(i), f"{i*3},20"] for i in range(start, start+5)]


REFERENCE = [batch(12), batch(65)]


def fixture():
    pdfmetrics.registerFont(TTFont("test", str(ROOT / "ocrstudio/assets/DejaVuSans.ttf")))
    stream = BytesIO()
    canvas = Canvas(stream, pagesize=(595, 842), invariant=True)
    canvas.setFont("test", 20)
    canvas.drawString(40, 760, "Přehled zásilek")
    canvas.setFont("test", 11)
    xs = [40, 138, 318, 420, 551]
    for top, rows in zip([690, 365], REFERENCE, strict=True):
        for x in xs:
            canvas.line(x, top, x, top-26*len(rows))
        for j in range(len(rows)+1):
            canvas.line(xs[0], top-26*j, xs[-1], top-26*j)
        for j, row in enumerate(rows):
            for x, text in zip(xs[:-1], row, strict=True):
                canvas.drawString(x+6, top-j*26-17, text)
    canvas.showPage()
    canvas.save()
    return PdfReader(BytesIO(stream.getvalue()))


def check(pdf, angle):
    stream = BytesIO()
    writer = PdfWriter()
    writer.add_page(pdf.pages[0]).rotate(angle)
    writer.write(stream)
    library = Library()
    doc = library.add("zásilky.pdf", stream.getvalue())
    doc.update(list(_process(doc.source, "ces+eng", True, True)))
    snapshot = save_project(doc, dict(revision=doc.revision), library.get)
    (reopened,), _ = open_project(snapshot)
    page = reopened.results[0]
    tables = page["tables"]
    if tables != doc.results[0]["tables"]:
        raise RuntimeError("The project changed a table")
    if len(tables) != 2 or any(len(t["rows"]) != 6 or any(len(r) != 4 for r in t["rows"]) for t in tables):
        print(f"{angle:3d}° · expected two 6 × 4 tables")
        return False

    indexed = {line["id"]: line for line in page["lines"]}
    errors = unflagged = 0
    for table, wanted in zip(tables, REFERENCE, strict=True):
        for cells, ref in zip(table["cells"], wanted, strict=True):
            for cell, value in zip(cells, ref, strict=True):
                if value != cell["text"]:
                    errors += 1
                    if not any(indexed[key]["status"] in ("review", "single") for key in cell["line_ids"]):
                        unflagged += 1

    retry = reread(reopened.source.render(0), page, dict(cell=[1, 4, 0]))
    candidates = [v["text"] for v in retry["variants"]]
    book = load_workbook(BytesIO(export_document(reopened.results, "xlsx")))
    try:
        # Title, separator, six rows, separator, then the second table starts at A10.
        code = book.active["A14"].value
    finally:
        book.close()
    print(f"{angle:3d}° · corrected by {page['rotation']:g}° · exact {48-errors}/48 · "
          f"unflagged errors {unflagged} · crop {candidates} · XLSX A14 {code!r}")
    return (set(page["engines"]) == {"Tesseract", "RapidOCR"} and errors <= 2 and unflagged == 0
            and "00068" in candidates and code == "00068")


def main():
    pdf = fixture()
    return int(not all([check(pdf, angle) for angle in (0, 90, 180, 270)]))


if __name__ == "__main__":
    raise SystemExit(main())
