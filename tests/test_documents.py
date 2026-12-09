import io
import unittest

from PIL import Image, ImageDraw

from ocrstudio.documents import DocumentError, Source


def encoded(image, fmt, **options):
    out = io.BytesIO()
    image.save(out, fmt, **options)
    return out.getvalue()


class SourceTests(unittest.TestCase):
    def test_scanned_pdf_uses_each_page_and_returns_declared_dimensions(self):
        first = Image.new("RGB", (240, 150), "white")
        second = Image.new("RGB", (125, 275), "black")
        source = Source(encoded(first, "PDF", save_all=True, append_images=[second], resolution=101))
        self.assertTrue(source.is_pdf)
        self.assertEqual(len(source.pages), 2)
        for i, pixel in enumerate((255, 0)):
            img = source.render(i)
            self.assertEqual(img.size, (source.pages[i].width, source.pages[i].height))
            self.assertAlmostEqual(img.getpixel((20, 20))[0], pixel, delta=3)

    def test_jpeg_exif_is_also_used_by_display_geometry(self):
        image = Image.new("RGB", (120, 45), "white")
        ImageDraw.Draw(image).rectangle((0, 0, 30, 45), fill="black")
        exif = Image.Exif()
        exif[274] = 6
        source = Source(encoded(image, "JPEG", exif=exif))
        self.assertEqual((source.pages[0].width, source.pages[0].height), (45, 120))
        rendered = source.render(0)
        self.assertEqual(rendered.size, (45, 120))
        self.assertLess(rendered.getpixel((10, 10))[0], 5)

    def test_multiframe_tiff_and_transparency(self):
        first = Image.new("RGB", (40, 20), "red")
        second = Image.new("RGB", (20, 60), "blue")
        source = Source(encoded(first, "TIFF", save_all=True, append_images=[second]))
        self.assertEqual(source.render(1).size, second.size)
        transparent = Source(encoded(Image.new("RGBA", (30, 30), (0, 0, 0, 0)), "PNG"))
        self.assertEqual(transparent.render(0).getpixel((0, 0)), (255, 255, 255))

    def test_unreadable_inputs_and_invalid_page(self):
        for data in (b"", b"random data", b"%PDF-1.6\ninvalid"):
            with self.subTest(data=data), self.assertRaises(DocumentError):
                Source(data)
        source = Source(encoded(Image.new("RGB", (3, 5)), "BMP"))
        with self.assertRaises(DocumentError):
            source.render(-1)

    def test_jpeg_in_pdf_keeps_the_same_grid_as_lossless_input(self):
        from pathlib import Path
        from ocrstudio.layout import _grid_tables

        path = Path(__file__).resolve().parents[1] / "ocrstudio/assets/dodaci-list.png"
        with Image.open(path) as sample:
            original = _grid_tables(sample)[0]
            compressed = _grid_tables(Source(encoded(sample, "PDF", resolution=220)).render(0))[0]
        self.assertEqual(len(original), 1)
        self.assertEqual(len(compressed), 1)
        for key in ("x_edges", "y_edges"):
            self.assertEqual(len(original[0][key]), len(compressed[0][key]))
            self.assertTrue(all(abs(a-b) <= 2 for a, b in zip(original[0][key], compressed[0][key])))
