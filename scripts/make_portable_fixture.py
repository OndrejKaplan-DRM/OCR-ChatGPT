"""Generate the public, fictional two-page regression PDF used by --self-test."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

ASSETS = Path(__file__).resolve().parents[1] / "ocrstudio" / "assets"


def make():
    sheet = Image.new("RGB", (1100, 540), "white")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 37)
    xs = [70, 385, 665, 1030]
    ys = [75, 170, 265, 360, 455]
    for x in xs:
        draw.line((x, ys[0], x, ys[-1]), fill="#454545", width=2)
    for y in ys:
        draw.line((xs[0], y, xs[-1], y), fill="#454545", width=2)
    rows = [("ID", "Změna", "Zápis"), ("00731", "−0,05", "OK"), ("00018", "1,20", ""), ("00094", "0", "=1+1")]
    for y, row in zip(ys, rows):
        for x, text in zip(xs, row):
            draw.text((x+28, y+20), text, "black", font=font)
    doc = Canvas(str(ASSETS / "kontrola-exportu.pdf"), pagesize=(550, 270), invariant=1)
    doc.setFont("Helvetica", 26)
    doc.drawString(40, 190, "Batch 871")
    doc.showPage()
    doc.drawImage(ImageReader(sheet), 0, 0, width=550, height=270)
    hidden = doc.beginText(50, 150)
    hidden.setTextRenderMode(3)
    hidden.textLine("00200")
    doc.drawText(hidden)
    doc.save()


if __name__ == "__main__":
    make()
