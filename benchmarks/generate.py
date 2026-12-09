"""Rebuild the synthetic Czech regression fixtures with Pillow and DejaVu fonts."""
import argparse
import json
import math
from pathlib import Path
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent


class Sheet:
    def __init__(self, case, title, size, fonts):
        self.image = Image.new("L", size, 255)
        self.draw = ImageDraw.Draw(self.image)
        self.fonts = fonts
        self.record = {
            "id": case, "description": title, "image": f"images/{case}.png",
            "lines": [], "tables": [],
        }

    def write(self, xy, text, size=28, family="DejaVuSans", field=None):
        font = ImageFont.truetype(str(self.fonts / (family + ".ttf")), size)
        self.draw.text(xy, text, font=font, fill=18)
        line = {"text": text, "box": list(self.draw.textbbox(xy, text, font=font))}
        if field:
            line["field"] = field
        self.record["lines"].append(line)

    def simulate_scan(self, angle):
        # PIL's positive angle turns counter-clockwise in screen coordinates.
        cx, cy = self.image.width / 2, self.image.height / 2
        sin, cos = math.sin(math.radians(angle)), math.cos(math.radians(angle))
        for line in self.record["lines"]:
            left, top, right, bottom = line["box"]
            corners = [(cx + cos * (x-cx) + sin * (y-cy),
                        cy - sin * (x-cx) + cos * (y-cy))
                       for x in (left, right) for y in (top, bottom)]
            xx, yy = zip(*corners)
            line["box"] = [math.floor(min(xx)), math.floor(min(yy)),
                           math.ceil(max(xx)), math.ceil(max(yy))]
        rotated = self.image.rotate(angle, resample=Image.Resampling.BICUBIC,
                                    fillcolor=255).filter(ImageFilter.GaussianBlur(0.65))
        rng = random.Random(14791)
        # Sparse dust and reduced contrast, representative of a mild degradation.
        data = bytearray(round(value * 0.81 + 29) for value in rotated.tobytes())
        for _ in range(len(data) // 165):
            idx = rng.randrange(len(data))
            data[idx] = rng.randrange(70, 215)
        self.image = Image.frombytes("L", self.image.size, bytes(data))

    def save(self):
        self.image.save(ROOT / self.record["image"], optimize=True)
        return self.record


def build(fonts):
    pages = []
    ordinary = Sheet("cesky-dopis", "Čistý český dopis se dvěma odstavci", (1100, 545), fonts)
    ordinary.write((55, 43), "Zápis z kontroly", 46, "DejaVuSans-Bold")
    ordinary.write((55, 140), "Příští měření proběhne ve čtvrtek.")
    ordinary.write((55, 187), "Řidič převzal klíče, účtenku i přílohu.")
    ordinary.write((55, 272), "Věra Žáková ověřila číslo šarže.")
    ordinary.write((55, 319), "Podpis doplní až po návratu z dílny.")
    pages.append(ordinary.save())

    fields = Sheet("citlive-hodnoty", "Částky, desetinná čárka a podobné identifikátory",
                   (960, 552), fonts)
    fields.write((54, 39), "Předávací údaje", 40, "DejaVuSans-Bold")
    for row, (label, value, key) in enumerate([
        ("Objednávka", "CZ-001708", "objednavka"),
        ("Variabilní symbol", "00010815", "variabilni_symbol"),
        ("Kontrolní kód", "IO1-0O8", "kod"),
        ("Základ", "19 809,05 Kč", "zaklad"),
        ("Dobropis", "−1 280,70 Kč", "dobropis"),
    ]):
        y = 132 + row * 74
        fields.write((54, y), label, 28)
        fields.write((460, y), value, 30, "DejaVuSansMono", key)
    pages.append(fields.save())

    table = Sheet("mrizka", "Ohraničená tabulka včetně prázdné buňky", (1040, 465), fonts)
    table.write((45, 28), "Přehled zásob", 40, "DejaVuSans-Bold")
    rows = [["Položka", "Kód", "Počet"], ["Pásek", "0062", "16"],
            ["Čidlo", "0801", "3"], ["Kryt", "", "27"]]
    xs, ys = [44, 454, 718, 993], [119, 191, 263, 335, 407]
    for x in xs:
        table.draw.line((x, ys[0], x, ys[-1]), fill=38, width=3)
    for y in ys:
        table.draw.line((xs[0], y, xs[-1], y), fill=38, width=3)
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            if value:
                key = f"radek_{r}_{c}" if r and c else None
                table.write((xs[c]+20, ys[r]+16), value, 28,
                            "DejaVuSans-Bold" if r == 0 else "DejaVuSans", key)
    table.record["tables"] = [{"box": [xs[0], ys[0], xs[-1], ys[-1]], "rows": rows}]
    pages.append(table.save())

    columns = Sheet("dva-sloupce", "Dva samostatné textové sloupce pod titulkem",
                    (1230, 535), fonts)
    columns.write((48, 37), "Terénní poznámky", 44, "DejaVuSerif-Bold")
    for x, entries in [(48, ["Severní trasa", "Na hrázi přibylo zábradlí.",
                            "Povrch zůstává suchý.", "Vzorek odebrala Eva."]),
                       (686, ["Jižní trasa", "U lesa opravili chodník.",
                              "Voda odtéká do strouhy.", "Měření zopakuje Petr."])]:
        for i, value in enumerate(entries):
            columns.write((x, 148 + i*65), value, 32 if i == 0 else 26,
                          "DejaVuSerif-Bold" if i == 0 else "DejaVuSerif")
    pages.append(columns.save())

    scan = Sheet("sikmy-sum", "Tisk pootočený o 3 stupně s rozostřením a šumem",
                 (1040, 512), fonts)
    scan.write((94, 65), "Protokol o zkoušce", 43, "DejaVuSans-Bold")
    scan.write((94, 164), "Zápis pořídil správce skladu.")
    scan.write((94, 219), "Přístroj zaznamenal dvě odchylky.")
    scan.write((94, 304), "Teplota vzorku")
    scan.write((440, 304), "18,05 °C", field="teplota")
    scan.write((94, 363), "Čas odběru")
    scan.write((440, 363), "09.18", field="cas")
    scan.simulate_scan(3)
    pages.append(scan.save())
    pages.append(Sheet("prazdna", "Prázdný list pro kontrolu vloženého textu",
                       (760, 420), fonts).save())
    return {"schema": 1, "unit": "NFC code point", "cases": pages}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--font-dir", type=Path, default=Path("/usr/share/fonts/truetype/dejavu"))
    args = parser.parse_args()
    (ROOT / "images").mkdir(exist_ok=True)
    (ROOT / "corpus.json").write_text(json.dumps(build(args.font_dir), ensure_ascii=False,
                                                indent=2) + "\n", encoding="utf-8")
