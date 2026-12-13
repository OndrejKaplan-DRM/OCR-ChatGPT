"""Roundtrip checks for projects, independent reviews and native document structure."""
from copy import deepcopy
from io import BytesIO
import json
import unittest
from zipfile import ZipFile

from docx import Document
from openpyxl import Workbook, load_workbook
from PIL import Image, ImageDraw

from ocrstudio.documents import DocumentError, Source
from ocrstudio.exports import export_document
from ocrstudio.layout import analyze_page
from ocrstudio.project import open_project, save_project
from ocrstudio.recheck import reread, target_box
from ocrstudio.review import edit_pages
from ocrstudio.service import Library, RequestError, ROOT


def binary(doc):
    output = BytesIO()
    doc.save(output)
    return output.getvalue()


def sample_book():
    book = Workbook()
    sheet = book.active
    sheet.append(["Kód", "Text", "Cena"])
    sheet.append(["00107", "A\tB\nDruhý", None])
    sheet.append(["00108", "C", 32.5])
    return binary(book)


def modified(data, change):
    with ZipFile(BytesIO(data)) as archive:
        members = {n: archive.read(n) for n in archive.namelist()}
    manifest = json.loads(members["studio.json"])
    change(manifest, members)
    members["studio.json"] = json.dumps(manifest).encode()
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        for name, value in members.items():
            archive.writestr(name, value)
    return output.getvalue()


class WorkspaceChecks(unittest.TestCase):
    def setUp(self):
        self.library = Library()
        self.doc = self.library.add("Přehled.xlsx", sample_book())

    def test_project_keeps_native_text_only_selected_insert_and_marks(self):
        extra = self.library.add("private.pdf", (ROOT / "assets/kontrola-exportu.pdf").read_bytes())
        mark = dict(kind="comment", at=[.25, .6], text="Ověřit")
        pages = [dict(id=extra.id, index=1, rotation=90, marks=[mark]),
                 dict(id=self.doc.id, index=0, rotation=0, marks=[]),
                 dict(id=extra.id, index=1, rotation=0, marks=[])]
        self.doc.update(edit_pages(self.doc.results, [dict(page=0, line="L1", text="ID")]))
        data = save_project(self.doc, dict(revision=1, draft=dict(pages=pages, index=2)), self.library.get)
        (restored, inserted), state = open_project(data)
        self.assertNotEqual(restored.id, self.doc.id)
        self.assertEqual(restored.name, self.doc.name)
        self.assertEqual(restored.results, self.doc.results)
        self.assertEqual(restored.undo, [])
        self.assertEqual(len(inserted.results), 1)
        self.assertEqual(state["draft"]["index"], 2)
        a, b, c = state["draft"]["pages"]
        self.assertEqual([a["id"], b["id"], c["id"]], [inserted.id, restored.id, inserted.id])
        self.assertEqual((a["marks"], a["rotation"], c["index"]), ([mark], 90, 0))
        self.assertTrue(restored.source.data.startswith(b"%PDF-"))

    def test_damaged_and_unsupported_projects_rejected(self):
        data = save_project(self.doc, dict(revision=0), self.library.get)
        with self.assertRaises(DocumentError):
            save_project(self.doc, dict(revision=2), self.library.get)
        for change in (
            lambda m, files: files.update({"../unrelated": b"x"}),
            lambda m, files: files.update({"source.bin": b"damaged"}),
            lambda m, files: m.update(page=-1),
            lambda m, files: m["results"][0]["lines"][0].update(risk="fake"),
            lambda m, files: m["results"][0]["tables"][0].update(merges=[[0, 0, 10000000, 1]]),
            lambda m, files: m["results"][0]["tables"][0]["cells"][1][0].update(line_ids=["unknown"]),
        ):
            with self.subTest(change=change), self.assertRaises(DocumentError):
                open_project(modified(data, change))
        with self.assertRaises(DocumentError):
            open_project(data[:30])

    def test_register_set_is_atomic(self):
        addition = self.library.demo()
        duplicate = Library().demo()
        self.library.items.update({str(i): addition for i in range(97)})
        before = set(self.library.items)
        with self.assertRaises(RequestError):
            self.library.register([duplicate, Library().demo()])
        self.assertEqual(set(self.library.items), before)

    def test_empty_cell_is_reversible_and_cannot_overwrite_occupied_cell(self):
        old = self.doc.results
        change = dict(page=0, cell=[0, 1, 2], text="−0,05", replace=True)
        changed = edit_pages(old, [change])
        inserted = next(l for l in changed[0]["lines"] if l.get("empty_cell"))
        self.assertEqual(inserted["status"], "review")
        self.assertEqual(changed[0]["tables"][0]["rows"][1][2], "−0,05")
        self.assertEqual(old[0]["tables"][0]["rows"][1][2], "")
        self.doc.update(changed)
        (loaded,), _ = open_project(save_project(self.doc, dict(revision=1), self.library.get))
        for cell in ([0, 1, 2], [0, -1, 0], [1, 0, 0], [0, True, 0]):
            with self.subTest(cell=cell), self.assertRaises(DocumentError):
                edit_pages(loaded.results, [dict(change, cell=cell)])
        key = inserted["id"]
        approved = edit_pages(loaded.results, [dict(page=0, line=key, text="−0,05")])
        sheet = load_workbook(BytesIO(export_document(approved, "xlsx"))).active
        self.assertEqual(sheet["C2"].value, -0.05)
        empty = edit_pages(approved, [dict(page=0, line=key, reset=True)])
        self.assertEqual(empty[0]["lines"], old[0]["lines"])
        self.assertEqual(empty[0]["tables"][0]["rows"], old[0]["tables"][0]["rows"])

    def test_edited_hard_breaks_and_tabs_survive(self):
        grid = self.doc.results[0]["tables"][0]
        key = grid["cells"][1][1]["line_ids"][-1]
        updated = edit_pages(self.doc.results, [dict(page=0, line=key, text="Upraveno")])
        self.assertEqual(updated[0]["tables"][0]["rows"][1][1], "A\tB\nUpraveno")
        self.assertEqual(load_workbook(BytesIO(export_document(updated, "xlsx"))).active["B2"].value, "A\tB\nUpraveno")

    def test_history_is_limited_and_new_edit_discards_redo(self):
        for i in range(25):
            self.doc.update(edit_pages(self.doc.results, [dict(page=0, line="L1", text=str(i))]))
        self.assertEqual(len(self.doc.undo), 20)
        self.doc.restore("undo")
        self.assertEqual(self.doc.results[0]["lines"][0]["text"], "23")
        self.doc.restore("redo")
        self.assertEqual(self.doc.results[0]["lines"][0]["text"], "24")
        self.doc.restore("undo")
        self.doc.update(edit_pages(self.doc.results, [dict(page=0, line="L1", text="Nový")]))
        self.assertEqual(self.doc.revision, 29)
        with self.assertRaises(DocumentError):
            self.doc.restore("redo")

    def test_reread_has_no_side_effect_on_approval_or_input(self):
        from ocrstudio.recognition import diagnostics
        if "Tesseract" not in diagnostics("eng")["engines"]:
            self.skipTest("Tesseract not installed")
        demo = self.library.demo()
        page = demo.results[0]
        before = deepcopy(page)
        rerun = reread(demo.source.render(0), page, dict(cell=[0, 1, 1], second=False, languages="eng"))
        self.assertTrue(rerun["variants"])
        self.assertTrue(all("Tesseract" in m for v in rerun["variants"] for m in v["methods"]))
        self.assertEqual(rerun["box"], page["tables"][0]["cells"][1][1]["box"])
        self.assertEqual(page, before)
        with self.assertRaises(DocumentError):
            target_box(page, {"line": "missing"})


class StructureChecks(unittest.TestCase):
    def test_insert_missing_line_in_order_and_remove(self):
        doc = Document()
        doc.add_paragraph("První")
        doc.add_paragraph("Třetí")
        pages = Source(binary(doc)).native
        change = dict(page=0, area=[10, 30, 200, 55], position=1, text="Druhý")
        updated = edit_pages(pages, [change])
        self.assertEqual([l["text"] for l in updated[0]["lines"]], ["První", "Druhý", "Třetí"])
        self.assertEqual(export_document(updated, "txt").decode(), "První\n\nDruhý\n\nTřetí")
        key = updated[0]["lines"][1]["id"]
        undone = edit_pages(updated, [dict(page=0, line=key, reset=True)])
        self.assertEqual(undone[0]["blocks"], pages[0]["blocks"])
        for box in [[-2, 0, 40, 50], [2, 2, 2, 2], [0, 0, 50000, 50]]:
            with self.assertRaises(DocumentError):
                edit_pages(pages, [dict(change, area=box)])

    def test_original_region_maps_to_rotated_page(self):
        page = dict(width=230, height=150, layout_width=150, layout_height=230, rotation=90)
        region = target_box(page, {"area": [80, 20, 120, 115]})
        self.assertEqual(region["layout_box"], [20, 110, 115, 150])
        table_page = Source(sample_book()).native
        box = table_page[0]["tables"][0]["cells"][1][1]["box"]
        with self.assertRaises(DocumentError):
            edit_pages(table_page, [dict(page=0, position=0, text="Duplicitní", area=box)])

    def test_duplicate_equal_values_are_not_word_merges(self):
        doc = Document()
        grid = doc.add_table(rows=3, cols=3)
        grid.cell(0, 0).merge(grid.cell(0, 2)).text = "Celkem"
        grid.cell(1, 0).merge(grid.cell(2, 0)).text = "12 000"
        grid.cell(1, 1).text = grid.cell(1, 2).text = "2"
        pages = Source(binary(doc)).native
        table = pages[0]["tables"][0]
        self.assertEqual(table["rows"], [["Celkem", "", ""], ["12 000", "2", "2"], ["", "", ""]])
        self.assertEqual(table["merges"], [[0, 0, 0, 2], [1, 0, 2, 0]])
        with self.assertRaises(DocumentError):
            edit_pages(pages, [dict(page=0, cell=[0, 0, 1], text="chyba")])
        for ext in ["docx", "xlsx"]:
            loaded = Source(export_document(pages, ext)).native[0]["tables"][0]
            self.assertEqual(sorted(loaded["merges"]), table["merges"])
            self.assertEqual(loaded["rows"], table["rows"])

    def test_paginated_xlsx_preserves_number_types_and_spanning_address(self):
        book = Workbook()
        sheet = book.active
        sheet.title = "Faktury"
        sheet.append(["Kód", "Údaj", "Cena"])
        for i in range(2, 86):
            sheet.append([str(i).zfill(5), "12345", i+.25])
        sheet.merge_cells("B33:B36")
        pages = Source(binary(book)).native
        self.assertGreater(len(pages), 1)
        self.assertEqual(pages[1]["sheet_offset"], 32)
        again = load_workbook(BytesIO(export_document(pages, "xlsx")))
        self.assertEqual(again.sheetnames, ["Faktury"])
        self.assertEqual(again.active.max_row, 85)
        self.assertIn("B33:B36", again.active.merged_cells)
        self.assertEqual([c.value for c in again.active[85]], ["00085", "12345", 85.25])

    def test_print_keeps_columns_together_and_preserves_vertical_pagination(self):
        for n in (3, 8):
            source = Workbook()
            source.active.append([f"Pole {i}" for i in range(n)])
            source.active.append([str(i) for i in range(n)])
            pages = Source(binary(source)).native
            sheet = load_workbook(BytesIO(export_document(pages, "xlsx"))).active
            self.assertTrue(sheet.sheet_properties.pageSetUpPr.fitToPage)
            self.assertEqual((sheet.page_setup.fitToWidth, sheet.page_setup.fitToHeight), (1, 0))
            self.assertEqual(sheet.page_setup.orientation == "landscape", n > 6)

    def test_long_id_in_word_paragraph_is_not_split_by_fake_spaces(self):
        doc = Document()
        text = "Kód\t" + "1023456789"*22 + "\nCelkem"
        doc.add_paragraph(text)
        pages = Source(binary(doc)).native
        self.assertEqual(export_document(pages, "txt").decode(), text)
        self.assertEqual(Document(BytesIO(export_document(pages, "docx"))).paragraphs[0].text, text)

    def test_two_separate_data_bands_with_or_without_ruled_first_table(self):
        for ruled in (False, True):
            img = Image.new("L", (600, 400), 255)
            if ruled:
                draw = ImageDraw.Draw(img)
                for x in (10, 180, 350, 520):
                    draw.line((x, 20, x, 140), fill=0, width=2)
                for y in (20, 60, 100, 140):
                    draw.line((10, y, 520, y), fill=0, width=2)
            records = [dict(text=str(y+x), confidence=.99, box=[x, y, x+70, y+18])
                       for y in (30, 70, 110, 230, 270, 310) for x in (30, 200, 370)]
            page = analyze_page(img, dict(engines=["Tesseract"], primary=records, secondary=[], rotation=0))
            with self.subTest(ruled=ruled):
                self.assertEqual(len(page["tables"]), 2)
                self.assertEqual([t["rows"][0][0] for t in page["tables"]], ["60", "260"])
                self.assertEqual(sum(bool(t.get("inferred")) for t in page["tables"]), 2-int(ruled))
                self.assertEqual(len(page["lines"]), 18)
