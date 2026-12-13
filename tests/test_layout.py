import unittest

from PIL import Image, ImageDraw

from ocrstudio.layout import analyze_page


def record(text, box=(12, 12, 105, 26), confidence=.98, **extra):
    return {"text": text, "box": list(box), "confidence": confidence, **extra}


def analyze(primary=(), secondary=(), engines=("Tesseract", "RapidOCR"), image=None):
    if image is None:
        image = Image.new("L", (500, 300), 255)
    return analyze_page(image, {"engines": list(engines), "primary": list(primary),
                                "secondary": list(secondary), "rotation": 0, "warnings": []})


class LayoutTests(unittest.TestCase):
    def test_exact_unicode_and_character_counts(self):
        same = analyze([record("r\u030cád")], [record("řád")])["lines"][0]
        self.assertEqual((same["text"], same["status"], same["char_count"]), ("řád", "agree", 3))
        for peer, alt_count in [("O67", 3), ("0067", 4), ("0 67", 4)]:
            line = analyze([record("067")], [record(peer)])["lines"][0]
            self.assertEqual((line["status"], line["alternative_count"]), ("review", alt_count))
            self.assertTrue(line["differences"])

    def test_missing_region_and_unknown_confidence_are_reviewed(self):
        page = analyze([record("A")], [record("A", confidence=None), record("B", (5, 75, 120, 91))])
        self.assertEqual([(l["text"], l["status"]) for l in page["lines"]],
                         [("A", "review"), ("B", "review")])
        self.assertEqual(analyze([record("A")], engines=["Tesseract"])["lines"][0]["status"], "single")
        self.assertEqual(analyze([record("A")])["lines"][0]["status"], "review")

    def test_ambiguous_spanning_peer_does_not_confirm_either_cell(self):
        page = analyze([record("A", (0, 0, 40, 20)), record("B", (60, 0, 100, 20))],
                       [record("A B", (0, 0, 100, 20))])
        self.assertEqual([l["status"] for l in page["lines"]], ["review", "review"])

    def test_sloped_fragment_retry_neither_duplicates_text_nor_joins_distinct_cells(self):
        retry = dict(text="Dvě slova 123", confidence=.96, angle=-4.5)
        peer = record(retry["text"], (30, 8, 460, 71), local_read=retry)
        parts = [record("Dvě slov", (30, 19, 375, 66)), record("va 123", (160, 9, 455, 44))]
        merged, = analyze(parts, [peer])["lines"]
        self.assertEqual((merged["text"], merged["status"]), (retry["text"], "review"))
        self.assertEqual(merged["fragments"], parts)
        cells = [record("Dvě slova", (30, 19, 230, 66)), record("123", (245, 9, 455, 44))]
        self.assertEqual(len(analyze(cells, [peer])["lines"]), 2)
        retry["text"] = "Jiný text"
        self.assertEqual(len(analyze(parts, [peer])["lines"]), 2)

    def test_multiple_peer_fragments_and_foreign_control(self):
        same = analyze([record("kůň 15")],
                       [record("15", (80, 12, 102, 26)), record("kůň", (14, 12, 70, 26))])
        self.assertEqual(same["lines"][0]["status"], "agree")
        raw = record("A\x01B")
        self.assertEqual(analyze([raw], [raw])["lines"][0]["status"], "review")

    def test_field_checks_override_equal_ocr_without_correcting_content(self):
        for text in ["IČO: 12345678", "IBAN: CZ6608000000192000145398", "Datum: 31. 2. 2025"]:
            with self.subTest(text=text):
                row = analyze([record(text)], [record(text)])["lines"][0]
                self.assertEqual((row["text"], row["status"]), (text, "review"))
        for text in ["IČO: 00006947", "IBAN: CZ65 0800 0000 1920 0014 5399", "Datum: 29. 2. 2024"]:
            with self.subTest(text=text):
                self.assertEqual(analyze([record(text)], [record(text)])["lines"][0]["status"], "agree")

    def test_recurring_word_gap_splits_columns_and_preserves_label_value_order(self):
        def merged(left, right, y):
            a = record(left, (10, y, 80, y + 15))
            b = record(right, (240, y, 345, y + 15))
            return record(left + " " + right, (10, y, 345, y + 15), words=[a, b])
        for rows, expected in [
            ([("První", "Druhý"), ("Vlevo", "Vpravo")], ["První", "Vlevo", "Druhý", "Vpravo"]),
            ([("IČO", "12345678"), ("Kód", "007")], ["IČO", "12345678", "Kód", "007"]),
        ]:
            primary = [merged(a, b, y) for (a, b), y in zip(rows, [45, 70])]
            secondary = [word for p in primary for word in p["words"]]
            lines = analyze(primary, secondary)["lines"]
            self.assertEqual([l["text"] for l in lines], expected)
            if expected[0] == "IČO":
                self.assertEqual(lines[1]["status"], "review")

    def test_short_left_aligned_footnote_follows_both_columns(self):
        primary = [record(text, (x, y, x + 120, y + 20)) for text, x, y in
                   [("L1", 10, 50), ("P1", 270, 50), ("L2", 10, 78), ("P2", 270, 78),
                    ("Poznámka", 10, 230)]]
        # Use prose labels to distinguish independent columns from a numeric form.
        for item, text in zip(primary, ["Levá", "Pravá", "Další", "Závěr", "Poznámka"]):
            item["text"] = text
        self.assertEqual([l["text"] for l in analyze(primary)["lines"]],
                         ["Levá", "Další", "Pravá", "Závěr", "Poznámka"])

    def test_rule_is_not_table_and_signature_stays_visible(self):
        image = Image.new("L", (500, 300), 255)
        draw = ImageDraw.Draw(image)
        draw.line((5, 30, 475, 30), fill=0)
        draw.line([(10, 160), (60, 100), (100, 145), (150, 94), (220, 147)], fill=0, width=3)
        page = analyze(image=image)
        self.assertEqual(page["tables"], [])
        self.assertTrue(page["regions"])
        self.assertEqual(page["lines"], [])

    def test_ruled_table_geometry_empty_cells_and_merged_primary_rows(self):
        image = Image.new("L", (500, 300), 255)
        draw = ImageDraw.Draw(image)
        for x in (20, 220, 380):
            draw.line((x, 30, x, 180), fill=0, width=2)
        for y in (30, 105, 180):
            draw.line((20, y, 380, y), fill=0, width=2)
        a = record("Kód", (30, 45, 100, 63))
        b = record("Částka", (225, 45, 300, 63))
        c = record("0001", (30, 120, 110, 141))
        page = analyze([record("Kód Částka", (30, 45, 300, 63), words=[a, b]), c], [a, b, c], image=image)
        table, = page["tables"]
        self.assertEqual(table["rows"], [["Kód", "Částka"], ["0001", ""]])
        self.assertEqual(page["blocks"][0]["type"], "table")
        self.assertEqual(table["cells"][1][1]["line_ids"], [])
        self.assertEqual([l["status"] for l in page["lines"]], ["agree"] * 3)
