"""Regression cases for editing, page geometry, office round-trips and local skew."""
import io
import unittest

import numpy as np
from docx import Document
from docx.oxml.ns import qn
from openpyxl import Workbook, load_workbook
from PIL import Image, ImageDraw
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen.canvas import Canvas

from ocrstudio.documents import DocumentError, Source
from ocrstudio.exports import COLORS, export_document
from ocrstudio.layout import _make_line, analyze_page
from ocrstudio.local_skew import _slope, _strip, _word_curve
from ocrstudio.pdf import compose_pdf
from ocrstudio.review import edit_pages
from ocrstudio.service import Library


def source_file(document):
    stream = io.BytesIO()
    document.save(stream)
    return Source(stream.getvalue())


def grid():
    primary = []
    secondary = []
    rows = (("ID", "Celkem", "Popis"), ("007", "—0,05", "Text"), ("008", "12", ""), ("009", "18", "=1+1"))
    for i, row in enumerate(rows):
        for j, value in enumerate(row):
            if not value:
                continue
            x, y = 50+160*j, 30+55*i
            record = dict(text=value, box=[x, y, x+75, y+20], confidence=.95)
            primary.append(record)
            secondary.append({**record, "text": value.replace("—", "–")})
    return analyze_page(Image.new("RGB", (580, 280), "white"),
                        dict(primary=primary, secondary=secondary, engines=["a", "b"]))


class ReviewTests(unittest.TestCase):
    def test_irregular_grid_has_blank_cell_and_minus_proposal(self):
        p = grid()
        table, = p["tables"]
        self.assertTrue(table["inferred"])
        self.assertEqual(table["rows"][2], ["008", "12", ""])
        minus = p["lines"][4]
        self.assertEqual((minus["text"], minus["suggestion"], minus["risk"]), ("—0,05", "−0,05", "high"))
        self.assertEqual(minus["status"], "review")

    def test_text_columns_not_inferred_as_numeric_grid(self):
        records = [dict(text="Text", box=[x,y,x+72,y+18], confidence=.99)
                   for x in (20, 200, 400) for y in (30, 65, 103, 140)]
        p = analyze_page(Image.new("RGB", (580, 280), "white"),
                         dict(primary=records, secondary=records, engines=["a", "b"]))
        self.assertFalse(p["tables"])

    def test_whole_batch_is_atomic_and_approval_can_be_undone(self):
        page = grid()
        edit = dict(page=0, line="L5", text="−0,05")
        for bad in (dict(page=0, line="unknown", text="0"), edit, dict(page=1, line="L1", text="\x00")):
            with self.assertRaises(DocumentError):
                edit_pages([page, page], [edit, bad])
            self.assertEqual(page["tables"][0]["rows"][1][1], "—0,05")
        changed = edit_pages([page], [{**edit, "replace": True}])
        self.assertEqual(changed[0]["lines"][4]["status"], "review")
        fixed = edit_pages(changed, [edit])
        self.assertEqual(fixed[0]["lines"][4]["status"], "approved")
        self.assertIn(b"\xe2\x88\x920,05", export_document(fixed, "txt"))
        self.assertEqual(fixed[0]["tables"][0]["rows"][1][1], "−0,05")
        reset = edit_pages(fixed, [dict(page=0, line="L5", reset=True)])
        self.assertEqual(reset[0], page)

    def test_risk_attributes_in_real_office_archives(self):
        page = grid()
        book = load_workbook(io.BytesIO(export_document([page], "xlsx")))
        sheet = book.active
        self.assertEqual(sheet["B2"].value, -.05)
        self.assertEqual(sheet["B2"].fill.fgColor.rgb, "FF"+COLORS["high"])
        self.assertEqual(sheet["B2"].alignment.horizontal, "left")
        self.assertTrue(sheet["B2"].comment)
        self.assertEqual(sheet["A2"].value, "007")
        self.assertEqual(sheet["C4"].data_type, "s")
        self.assertEqual(sheet["C3"].value, None)
        book.close()
        doc = Document(io.BytesIO(export_document([page], "docx")))
        table, = doc.tables
        self.assertEqual(table.cell(1,1)._tc.tcPr.find(qn("w:shd")).get(qn("w:fill")), COLORS["high"])
        self.assertEqual(table.cell(1,1).text, "—0,05")
        self.assertGreater(table.rows[1].height.pt, 0)

    def test_office_original_text_and_cells_survive_undo(self):
        book = Workbook()
        sheet = book.active
        sheet.append(["ID", "Text"])
        sheet.append([27, "Dva\nřádky"])
        sheet["A2"].number_format = "00000"
        sheet.append(["=3+4", "Účet"])
        book.create_sheet("Druhá").append(["Ověřit"])
        source = source_file(book)
        self.assertEqual(len(source.pages), 2)
        original = source.native[0]["tables"][0]["rows"]
        self.assertEqual(original[1], ["00027", "Dva\nřádky"])
        self.assertEqual(original[2][0], "=3+4")
        changed = edit_pages(source.native, [dict(page=0, line="L4", text="Tři")])
        restored = edit_pages(changed, [dict(page=0, line="L4", reset=True)])
        self.assertEqual(restored[0]["tables"][0]["rows"], original)
        self.assertEqual(source.render(1).width, source.pages[1].width)

    def test_word_no_ocr_and_style_bands(self):
        doc = Document()
        doc.add_heading("Česká zpráva", 1)
        for i in range(8):
            doc.add_paragraph(f"Zde je záznam {i}")
        doc.add_table(rows=2, cols=2).cell(1, 0).text = "001"
        native = source_file(doc).native
        self.assertEqual(native[0]["lines"][0]["status"], "native")
        copy = Document(io.BytesIO(export_document(native, "docx")))
        self.assertEqual(copy.paragraphs[0].text, "Česká zpráva")
        self.assertTrue(copy.paragraphs[0].runs[0].bold)
        self.assertLessEqual(len({r.font.size for p in copy.paragraphs for r in p.runs}), 3)
        self.assertEqual(copy.tables[0].cell(1,0).text, "001")

    def test_excessive_spreadsheet_dimensions_rejected(self):
        book = Workbook()
        book.active.cell(1, 41, "Too wide")
        with self.assertRaisesRegex(DocumentError, "40 sloupců"):
            source_file(book)


class CompositionTests(unittest.TestCase):
    def setUp(self):
        stream = io.BytesIO()
        painter = Canvas(stream, pagesize=(300, 240))
        painter.drawString(75, 120, "Vector text")
        painter.save()
        # A cropped, previously rotated page exercises both coordinate transforms.
        out = PdfWriter()
        page = out.add_page(PdfReader(stream).pages[0])
        page.cropbox.lower_left = (20, 12)
        page.cropbox.upper_right = (280, 220)
        page.rotate(90)
        data = io.BytesIO()
        out.write(data)
        self.library = Library()
        self.source = self.library.add("test.pdf", data.getvalue())
        self.page = dict(id=self.source.id, index=0, rotation=0)

    def test_cropped_rotated_pages_keep_content_and_independent_annotations(self):
        marks = [dict(kind="comment", at=[.75,.2], text="Žlutá"),
                 dict(kind="highlight", points=[[.12,.26],[.44,.25],[.43,.32],[.11,.33]])]
        specs = [{**self.page, "rotation": a, "marks": marks} for a in range(0,360,90)] + [self.page]
        pdf = compose_pdf(specs, self.library.get)
        document = PdfReader(io.BytesIO(pdf))
        self.assertEqual(len(document.pages), 5)
        self.assertFalse(document.pages[-1].annotations)
        output = Source(pdf)
        for i, page in enumerate(document.pages[:4]):
            self.assertEqual(page.rotation%360, (i+1)*90%360)
            self.assertIn("Vector text", page.extract_text())
            comment, marker = (a.get_object() for a in page.annotations)
            self.assertEqual(comment["/Contents"], "Žlutá")
            self.assertEqual(marker["/Subtype"], "/Highlight")
            self.assertIn("/AP", marker)
            raster = output.render(i)
            pixel = raster.getpixel((round(.25*raster.width), round(.29*raster.height)))
            self.assertGreater(pixel[0]-pixel[2], 40, (i, pixel))
        self.assertFalse(PdfReader(io.BytesIO(self.source.source.data)).pages[0].annotations)

    def test_invalid_page_and_outside_marks_rejected(self):
        for entry in [dict(index=1), dict(rotation=11), dict(marks=[dict(kind="comment", at=[1.1,0], text="A")])]:
            with self.assertRaises(DocumentError):
                compose_pdf([{**self.page, **entry}], self.library.get)


class LocalSkewTests(unittest.TestCase):
    def test_opposite_slopes_correct_independently(self):
        frame = Image.new("RGB", (280, 180), "white")
        quads = [[[10,10],[250,42],[250,64],[10,32]], [[10,140],[250,110],[250,132],[10,162]]]
        self.assertLess(_slope(quads[0])*_slope(quads[1]), 0)
        for quad in quads:
            draw = ImageDraw.Draw(frame)
            draw.line([(x,y+11) for x,y in quad[:2]], width=3, fill="black")
            normalized = _strip(frame, quad)
            ink_y = np.where(np.asarray(normalized.convert("L")) < 90)[0]
            self.assertLess(np.ptp(ink_y), 6)

    def test_two_words_bend_up_at_corner(self):
        frame = Image.new("RGB", (560,140), "white")
        words = []
        for i, bottom in enumerate((90,90,90,80,62)):
            x = 20 + 100*i
            words.append(dict(text="word", box=[x,bottom-24,x+46,bottom]))
            ImageDraw.Draw(frame).line([(x+20,bottom-1), (x+26,bottom-1)], width=2, fill="black")
        corrected = _word_curve(dict(words=words, box=[20,38,466,90]), frame)
        self.assertLess(np.ptp(np.where(np.asarray(corrected.convert("L")) < 90)[0]), 5)
        self.assertIsNone(_word_curve(dict(words=words[:3]), frame))

    def test_local_retry_is_only_a_suggestion(self):
        primary = dict(text="Zprava", confidence=.59, box=[1,1,100,16])
        retry = dict(text="Zpráva", confidence=.93, angle=3.0)
        p = _make_line({**primary, "local_read":retry}, [primary], 2)
        self.assertEqual((p["text"], p["local_candidate"], p["status"]), ("Zprava","Zpráva","review"))
        split = _make_line(primary, [primary, {**primary, "local_read":retry}], 2)
        self.assertFalse(split["local_readings"])
