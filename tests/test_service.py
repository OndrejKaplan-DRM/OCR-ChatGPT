import io
import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from PIL import Image
from docx import Document

from ocrstudio.service import StudioServer


class ServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = StudioServer()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def fetch(self, path, data=None, headers=None):
        with urlopen(Request(self.base + path, data=data, headers=headers or {}), timeout=10) as response:
            return response.read()

    def test_sample_to_source_to_word(self):
        info = json.loads(self.fetch("/api/demo"))
        with Image.open(io.BytesIO(self.fetch(info["pages"][0]["image"]))) as image:
            self.assertEqual(image.width, info["results"][0]["width"])
        content = self.fetch("/api/export?id=" + info["id"] + "&format=docx")
        document = Document(io.BytesIO(content))
        self.assertIn("Dodací list", " ".join(p.text for p in document.paragraphs))
        self.assertGreater(len(document.tables), 0)

    def test_select_whole_worksheet_from_second_preview_page(self):
        from openpyxl import Workbook, load_workbook
        book = Workbook()
        for i in range(1, 86):
            book.active.append([str(i).zfill(4), i+.25])
        book.create_sheet("Other").append(["Nesdílet"])
        stream = io.BytesIO()
        book.save(stream)
        info = json.loads(self.fetch("/api/import?filename=long.xlsx", stream.getvalue()))
        path = "/api/export?format=xlsx&page=1&table=0&id=" + info["id"]
        loaded = load_workbook(io.BytesIO(self.fetch(path)))
        self.assertEqual(len(loaded.worksheets), 1)
        self.assertEqual(loaded.active["A1"].value, "0001")
        self.assertEqual(loaded.active["B85"].value, 85.25)

    def test_import_failed_recognition_does_not_create_export_and_close_reclaims_document(self):
        data = io.BytesIO()
        Image.new("RGB", (20, 20)).save(data, "BMP")
        info = json.loads(self.fetch("/api/import?filename=one.bmp", data.getvalue()))
        self.assertEqual(info["name"], "one.bmp")
        key = info["id"]
        self.assertEqual(info["results"], [None])
        with self.assertRaises(HTTPError) as err:
            self.fetch("/api/recognize?id=" + key + "&page=4", b"")
        self.assertEqual(err.exception.code, 400)
        with self.assertRaises(HTTPError) as err:
            self.fetch("/api/export?id=" + key)
        self.assertEqual(err.exception.code, 409)
        self.assertEqual(json.loads(self.fetch("/api/forget?id=" + key, b"")), {"ok": True})
        with self.assertRaises(HTTPError) as err:
            self.fetch(info["pages"][0]["image"])
        self.assertEqual(err.exception.code, 404)

    def test_reject_cross_site_and_nonlocal_host(self):
        for headers in ({"Host": "invalid.example"}, {"Origin": "https://invalid.example"}):
            with self.subTest(headers=headers), self.assertRaises(HTTPError) as err:
                self.fetch("/api/demo", headers=headers)
            self.assertEqual(err.exception.code, 403)

    def test_corrupt_file_has_actionable_diagnostic(self):
        with self.assertRaises(HTTPError) as err:
            self.fetch("/api/import?name=test.png", b"not an image")
        self.assertEqual(err.exception.code, 422)
        self.assertTrue(json.load(err.exception)["error"])

    def test_edit_protects_against_stale_writes_and_ocr_overwrite(self):
        file = io.BytesIO()
        doc = Document()
        doc.add_paragraph("Řádek")
        doc.save(file)
        info = json.loads(self.fetch("/api/import?filename=text.docx", file.getvalue()))
        path = "/api/edit?id=" + info["id"]
        body = json.dumps(dict(revision=0, changes=[dict(page=0, line="L1", text="Potvrzeno")])).encode()
        saved = json.loads(self.fetch(path, body))
        self.assertEqual(saved["revision"], 1)
        for endpoint in (path, "/api/recognize?id=" + info["id"]):
            with self.assertRaises(HTTPError) as err:
                self.fetch(endpoint, body)
            self.assertEqual(err.exception.code, 409)
        self.assertEqual(self.fetch("/api/export?id=" + info["id"]), b"Potvrzeno")
        self.assertTrue(saved["can_undo"])
        after = json.loads(self.fetch(path, b'{"revision":1,"history":"undo"}'))
        self.assertEqual(after["results"][0]["lines"][0]["text"], "Řádek")
        self.assertTrue(after["can_redo"])
        with self.assertRaises(HTTPError) as err:
            self.fetch(path, b'{"revision":1,"history":"redo"}')
        self.assertEqual(err.exception.code, 409)

    def test_timeline_and_table_export_before_last_page(self):
        from ocrstudio.service import ROOT
        from ocrstudio.recognition import diagnostics
        from openpyxl import load_workbook
        if "Tesseract" not in diagnostics("eng")["engines"]:
            self.skipTest("Tesseract is required for symbol checks")
        info = json.loads(self.fetch("/api/import", (ROOT / "assets/kontrola-exportu.pdf").read_bytes()))
        raw = self.fetch("/api/recognize?stream=1&second=0&page=1&id=" + info["id"], b"")
        events = [json.loads(row) for row in raw.splitlines()]
        self.assertEqual(events[-1]["revision"], 1)
        times = [e["ms"] for e in events]
        self.assertEqual(times, sorted(times))
        for level in ("řádek", "slovo", "znak"):
            observed = next(e for e in events if e.get("step") == "Tesseract · " + level)
            self.assertTrue(observed["text"])
            self.assertEqual(len(observed["box"]), 4)
        xlsx = self.fetch("/api/export?format=xlsx&page=1&table=0&id=" + info["id"])
        book = load_workbook(io.BytesIO(xlsx))
        self.assertEqual((book.active.max_row, book.active.max_column), (4,3))
        book.close()
