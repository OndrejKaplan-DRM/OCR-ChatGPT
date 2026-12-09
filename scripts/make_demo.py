"""Generate the fictional, redistributable Czech delivery note in the welcome view."""

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
ASSETS = ROOT / "ocrstudio" / "assets"


def make():
    sheet = Image.new("RGB", (1100, 1300), "#fffefa")
    draw = ImageDraw.Draw(sheet)
    ink, gray, teal, rule = "#26363c", "#4d6067", "#176d69", "#61777b"

    def label(x, y, value, size=27, bold=False, fill=ink):
        font = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
        draw.text((x, y), value, font=ImageFont.truetype(str(FONT_DIR / font), size), fill=fill, anchor="lt")

    # A fictional supplier's stationery. The green device is a monogram in the original.
    draw.rounded_rectangle((76, 80, 146, 150), radius=13, fill=teal)
    draw.polygon([(90,130),(90,102),(102,102),(112,116),(122,102),(134,102),(134,130),(122,130),(122,120),(112,132),(101,120),(101,130)], fill="#fbfffc")
    label(164, 87, "MORAVA PAPÍR", 33, True)
    label(166, 132, "Papírenské potřeby", 20, fill=gray)
    draw.line((76, 196, 1024, 196), fill=ink, width=3)
    label(76, 251, "Dodací list", 78, True)
    label(80, 366, "DL-2026-041", 35, fill=teal)
    label(76, 502, "Odběratel", 23, True, gray)
    label(655, 502, "Datum dodání", 23, True, gray)
    label(76, 552, "Ateliér Sever s.r.o.", 31)
    label(655, 552, "08. 12. 2026", 31)
    label(76, 601, "Brno", 27)
    xs = [76, 568, 812, 1024]
    ys = [713, 787, 863, 939, 1015]
    draw.rectangle((xs[0], ys[0], xs[-1], ys[1]), fill="#e2ece9")
    for x in xs:
        draw.line((x, ys[0], x, ys[-1]), fill=rule, width=2)
    for y in ys:
        draw.line((xs[0], y, xs[-1], y), fill=rule, width=2)
    rows = [("Položka", "Kód", "Počet"), ("Papír A4", "MP-041", "12 bal."), ("Obálky C5", "MP-018", "8 bal."), ("Desky modré", "MP-112", "24 ks")]
    for i, row in enumerate(rows):
        for j, value in enumerate(row):
            label(xs[j]+20, ys[i]+23, value, 27, i == 0)
    label(76, 1114, "Poznámka", 22, True, gray)
    label(76, 1161, "Zboží převzato v pořádku.", 29)
    ASSETS.mkdir(exist_ok=True)
    sheet.save(ASSETS / "dodaci-list.png", optimize=True)


if __name__ == "__main__":
    make()
