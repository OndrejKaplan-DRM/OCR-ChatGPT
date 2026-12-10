import io
import json
import unittest

from docx import Document
from openpyxl import load_workbook

from ocrstudio.exports import export_document


def fixture():
    values = ["Jeden řádek", "a druhý.", "00015", "=1+2", "ř\x00ád", "#REF!"]
    return {
        "lines": [{"id": i, "text": t} for i, t in enumerate(values)],
        "tables": [{"x_edges": [1, 120, 270], "cells": [
            [{"line_ids": [2]}, {"line_ids": [3]}], [{"line_ids": [4]}, {"line_ids": []}],
            [{"line_ids": [5]}, {"line_ids": []}]]}],
        "blocks": [{"type": "paragraph", "line_ids": [0, 1]}, {"type": "table", "table_index": 0}]
    }


class ExportTests(unittest.TestCase):
    def test_word_round_trip_has_one_paragraph_and_actual_grid(self):
        doc = Document(io.BytesIO(export_document([fixture(), fixture()], "docx")))
        self.assertEqual(doc.paragraphs[0].text, "Jeden řádek a druhý.")
        self.assertEqual(len(doc.tables), 2)
        self.assertEqual(doc.tables[0].cell(0, 0).text, "00015")
        self.assertEqual(doc.tables[0].cell(1, 0).text, "ř\uFFFDád")
        self.assertEqual(doc.tables[0].cell(1, 1).text, "")

    def test_excel_round_trip_preserves_values_and_disables_formulas(self):
        book = load_workbook(io.BytesIO(export_document([fixture(), fixture()], "xlsx")))
        self.assertEqual(book.sheetnames, ["Strana 1", "Strana 2"])
        tab = book.active
        for address, expected in [("A3", "00015"), ("B3", "=1+2"), ("A4", "ř\uFFFDád"), ("A5", "#REF!")]:
            self.assertEqual((tab[address].value, tab[address].data_type), (expected, "s"))
        self.assertIsNone(tab["B4"].value)
        self.assertEqual(tab["B4"].border.left.style, "thin")

    def test_signed_decimal_only_in_excel_preserves_ids_and_formula_literals(self):
        for raw in ["−0,05", "-0,05", "—0,05", "–0,05"]:
            page = fixture()
            for i, t in zip([2, 3, 4, 5], ["ID", "Změna", "00123", "=1+1"]):
                page["lines"][i]["text"] = t
            page["lines"].append({"id": 6, "text": raw, "alternative": "-0,05", "reasons": ["Ověřit znaménko."]})
            page["tables"][0]["cells"][1][1]["line_ids"] = [6]
            tab = load_workbook(io.BytesIO(export_document([page], "xlsx"))).active
            self.assertEqual((tab["A4"].data_type, tab["A4"].value), ("s", "00123"))
            self.assertEqual((tab["B4"].data_type, tab["B4"].value), ("n", -0.05))
            self.assertEqual((tab["A5"].data_type, tab["A5"].value), ("s", "=1+1"))
            self.assertIn(raw, tab["B4"].comment.text)
            self.assertIn(raw, export_document([page], "txt").decode())
            page["lines"][-1]["alternative"] = "0,05"
            tab = load_workbook(io.BytesIO(export_document([page], "xlsx"))).active
            self.assertEqual((tab["B4"].data_type, tab["B4"].value), ("s", raw))

    def test_txt_pages_cells_and_json_audit_evidence(self):
        page = fixture()
        page["lines"][2]["text"] = "006"
        txt = export_document([page, page], "txt").decode()
        self.assertIn("Jeden řádek a druhý.\n\n006\t=1+2", txt)
        self.assertEqual(txt.count("\f"), 1)
        self.assertEqual(json.loads(export_document([page], "json"))["pages"][0], page)

    def test_oversize_excel_cell_and_empty_document_raise(self):
        page = fixture()
        page["lines"][0]["text"] = "𐀀" * 17000
        with self.assertRaisesRegex(ValueError, "Excelu"):
            export_document([page], "xlsx")
        for fmt in ("docx", "xlsx", "json", "txt"):
            with self.assertRaises(ValueError):
                export_document([], fmt)
