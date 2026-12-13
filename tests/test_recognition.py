import json
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont

from ocrstudio import recognition as ocr


def sample_page():
    image = Image.new("RGB", (640, 300), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=24)
    for y in (16, 63, 111, 178, 219):
        draw.text((24, y), "Measurement 120 USD 0048.", fill="black", font=font)
    return image


def line(text, confidence, box=(20, 20, 220, 48)):
    return {"text": text, "confidence": confidence, "box": list(box)}


class RecognitionTests(unittest.TestCase):
    def setUp(self):
        self.page = sample_page()

    def test_horizontal_and_tilted_pages(self):
        self.assertEqual(ocr._estimate_rotation(self.page), 0)
        for degrees in (-3, 3):
            tilted = self.page.rotate(degrees, expand=True, fillcolor="white",
                                      resample=Image.Resampling.BICUBIC)
            self.assertAlmostEqual(ocr._estimate_rotation(tilted), -degrees, delta=.5)
        self.assertEqual(ocr._estimate_rotation(Image.new("RGB", (600, 400), "white")), 0)

    def test_eight_degree_gray_scanner_margins_do_not_hide_the_text_bands(self):
        for tilt in (-8, 8):
            with self.subTest(tilt=tilt):
                image = self.page.rotate(tilt, expand=True, fillcolor="#bfbfbf",
                                         resample=Image.Resampling.BICUBIC)
                self.assertAlmostEqual(ocr._estimate_rotation(image), -tilt, delta=0.5)

    def test_orthogonal_rotation_maps_box_edges_exactly_back_to_the_source(self):
        image = Image.new("RGB", (380, 151), "white")
        ImageDraw.Draw(image).rectangle((82, 0, 139, 34), fill="black")
        for angle in (-90, 90, 180):
            with self.subTest(angle=angle):
                upright, inverse = ocr._rotate(image, angle)
                box = upright.convert("L").point(lambda p: 255 if p == 0 else 0).getbbox()
                result = line("A", .95, box)
                result["words"] = [line("A", .95, box)]
                ocr._source_boxes([result], inverse, image.size)
                self.assertEqual(result["box"], [82, 0, 140, 35])
                self.assertEqual(result["words"][0]["box"], result["box"])
                self.assertEqual(result["layout_box"], list(box))

    def test_rotated_layout_reads_upright_and_preserves_source_highlights(self):
        from ocrstudio.layout import analyze_page
        from ocrstudio.benchmark import iou

        normal = Image.new("RGB", (920, 420), "white")
        draw = ImageDraw.Draw(normal)
        font = ImageFont.load_default(size=38)
        lines = ["First reading 157", "Next reading 268", "Last reading 379"]
        refs = []
        for i, text in enumerate(lines):
            xy = (60, 65 + i * 95)
            draw.text(xy, text, fill="black", font=font)
            refs.append(draw.textbbox(xy, text, font=font))
        if "Tesseract" not in ocr.diagnostics("eng")["engines"]:
            self.skipTest("Tesseract with English weights required")
        for transpose, correction in [(Image.Transpose.ROTATE_270, 90), (Image.Transpose.ROTATE_90, -90)]:
            with self.subTest(correction=correction):
                source = normal.transpose(transpose)
                reading = ocr.recognize_image(source, languages="eng", second_engine=False)
                page = analyze_page(source, reading)
                self.assertEqual(page["rotation"], correction)
                self.assertEqual((page["layout_width"], page["layout_height"]), normal.size)
                self.assertEqual([l["text"] for l in page["lines"]], lines)
                word = page["lines"][0]["words"][0]
                symbol = word["symbols"][0]
                self.assertEqual(symbol["text"], "F")
                for key in ("box", "layout_box"):
                    a, b, c, d = word[key]
                    x, y, r, s = symbol[key]
                    self.assertTrue(a-1 <= x < r <= c+1 and b-1 <= y < s <= d+1, (key, word[key], symbol[key]))
                for observed, ref in zip(page["lines"], refs):
                    left, top, right, bottom = ref
                    if correction == 90:
                        original = [normal.height - bottom, left, normal.height - top, right]
                    else:
                        original = [top, normal.width - right, bottom, normal.width - left]
                    self.assertGreater(iou(observed["layout_box"], ref), 0.8)
                    self.assertGreater(iou(observed["box"], original), 0.8)

    def test_inverse_rotation_matches_original_ink_in_both_axes(self):
        image = Image.new("RGB", (360, 140), "white")
        ImageDraw.Draw(image).rectangle((258, 22, 303, 40), fill="black")
        rotated, inverse = ocr._rotate(image, -5)
        mask = rotated.convert("L").point(lambda value: int(value < 128) * 255)
        box = mask.getbbox()
        result = line("A", .9, box)
        result["words"] = [line("A", .9, box)]
        ocr._source_boxes([result], inverse, image.size)
        x0, y0, x1, y1 = result["box"]
        self.assertTrue(253 <= x0 <= 259 and 16 <= y0 <= 23)
        self.assertTrue(303 <= x1 <= 309 and 40 <= y1 <= 47)
        self.assertEqual(result["words"][0]["box"], result["box"])

    def test_deskew_retains_source_on_coverage_loss_or_tie(self):
        source = [line("Model 17", .75)]
        self.assertFalse(ocr._prefer_deskewed(source, [line("17", .98)]))
        self.assertFalse(ocr._prefer_deskewed(source, [line("Model 17", .75)]))
        self.assertTrue(ocr._prefer_deskewed(source, [line("Model 17", .85)]))
        self.assertFalse(ocr._prefer_deskewed(source, []))

    def test_unavailable_second_engine_leaves_single_valid_reading(self):
        with patch.object(ocr, "_tessdata", return_value=(Path("."), ["eng"])), \
             patch.object(ocr, "_recognize_tesseract", return_value=[line("ABC", .91)]), \
             patch.object(ocr, "_recognize_rapid", side_effect=FileNotFoundError("weights")):
            result = ocr.recognize_image(self.page, deskew=False)
        self.assertEqual(result["engines"], ["Tesseract"])
        self.assertEqual(result["secondary"], [])
        self.assertEqual(result["primary"][0]["text"], "ABC")
        self.assertTrue(any("ces" in warning for warning in result["warnings"]))
        self.assertTrue(any("RapidOCR" in warning for warning in result["warnings"]))

    def test_primary_unavailable_falls_back_to_real_secondary_or_fails(self):
        with patch.object(ocr, "_tessdata", return_value=(Path("."), [])), \
             patch.object(ocr, "_recognize_rapid", return_value=[line("ABC", .89)]) as rapid:
            fallback = ocr.recognize_image(self.page)
            with self.assertRaises(ocr.OCRUnavailable):
                ocr.recognize_image(self.page, second_engine=False)
        self.assertEqual(fallback["engines"], ["RapidOCR"])
        self.assertEqual(fallback["primary"][0]["text"], "ABC")
        self.assertEqual(fallback["secondary"], [])
        rapid.assert_called_once()

    def test_bad_language_name_rejected_before_backend(self):
        with self.assertRaises(ValueError):
            ocr.recognize_image(self.page, languages="../eng")

    def test_installed_engines_produce_serializable_observations(self):
        engines = ocr.diagnostics("eng")["engines"]
        if set(engines) != {"Tesseract", "RapidOCR"}:
            self.skipTest("Install dependencies and run scripts/fetch_models.py for native OCR smoke test")
        result = ocr.recognize_image(self.page, languages="eng", deskew=False)
        self.assertEqual(result["engines"], ["Tesseract", "RapidOCR"])
        self.assertEqual(result["warnings"], [])
        self.assertEqual(json.loads(json.dumps(result)), result)
        for reading in (result["primary"], result["secondary"]):
            self.assertTrue(any("120" in item["text"] for item in reading))
            for item in reading:
                x0, y0, x1, y1 = item["box"]
                self.assertTrue(0 <= x0 < x1 <= self.page.width)
                self.assertTrue(0 <= y0 < y1 <= self.page.height)
                self.assertTrue(0 <= item["confidence"] <= 1)
        self.assertTrue(all(item["words"] for item in result["primary"]))
