"""Decode immutable document bytes to the upright RGB pixels used by both views."""

from __future__ import annotations

import io
import math
import threading
from contextlib import contextmanager
from dataclasses import dataclass

import pypdfium2 as pdfium
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_FILE = 64 * 1024**2
MAX_PAGES = 200
MAX_INPUT_PIXELS = 55_000_000
MAX_PAGE_PIXELS = 9_000_000
MAX_EDGE = 6000
DPI = 220
PDF_LOCK = threading.RLock()  # PDFium cannot run concurrently, even across documents.
SUPPORTED = {"PNG", "JPEG", "TIFF", "BMP", "WEBP"}


class DocumentError(ValueError):
    """A problem the user can resolve by choosing another input."""


@dataclass(frozen=True)
class PageInfo:
    width: int
    height: int
    scale: float = 1.0


def _fit(width, height, desired=1.0):
    if not all(math.isfinite(x) and x > 0 for x in (width, height)):
        raise DocumentError("Stránka má neplatné rozměry.")
    scale = min(desired, MAX_EDGE / max(width, height), math.sqrt(MAX_PAGE_PIXELS / (width * height)))
    return PageInfo(max(1, math.ceil(width * scale)), max(1, math.ceil(height * scale)), scale)


@contextmanager
def _pdf(data):
    with PDF_LOCK:
        try:
            document = pdfium.PdfDocument(data)
        except pdfium.PdfiumError as exc:
            raise DocumentError("PDF nelze otevřít. Zkontrolujte poškození souboru nebo ochranu heslem.") from exc
        try:
            yield document
        finally:
            document.close()


@contextmanager
def _raster(data):
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.format not in SUPPORTED:
                raise DocumentError("Podporované formáty jsou PDF, PNG, JPEG, TIFF, BMP a WebP.")
            yield image
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, SyntaxError) as exc:
        raise DocumentError("Obrázek nelze načíst. Je poškozený, příliš velký nebo má nepodporovaný formát.") from exc


class Source:
    def __init__(self, data: bytes):
        if not data or len(data) > MAX_FILE:
            raise DocumentError("Vyberte neprázdný soubor o velikosti nejvýše 64 MiB.")
        self.native = None
        if data.startswith(b"PK\x03\x04"):
            from .office import render_office
            data, self.native = render_office(data)
        self.data = data
        self.is_pdf = b"%PDF-" in data[:1024] and not data.startswith((b"\x89PNG", b"\xff\xd8", b"II", b"MM"))
        self.pages: list[PageInfo] = []
        if self.is_pdf:
            with _pdf(data) as document:
                self._count(len(document))
                self.pages = [_fit(*document.get_page_size(i), DPI / 72) for i in range(len(document))]
                if self.native:
                    for result, info in zip(self.native, self.pages, strict=True):
                        result.update(width=info.width, height=info.height)
        else:
            with _raster(data) as image:
                self._count(image.n_frames if image.format == "TIFF" else 1)
                for i in range(image.n_frames if image.format == "TIFF" else 1):
                    image.seek(i)
                    w, h = image.size
                    if w * h > MAX_INPUT_PIXELS:
                        raise DocumentError("Jedna strana obrázku překračuje limit 55 megapixelů.")
                    orientation = image.getexif().get(274)
                    # Pillow applies TIFF Orientation during load, including its reported size.
                    if image.format != "TIFF" and orientation in (5, 6, 7, 8):
                        w, h = h, w
                    self.pages.append(_fit(w, h))

    @staticmethod
    def _count(n):
        if not 1 <= n <= MAX_PAGES:
            raise DocumentError(f"Dokument musí obsahovat 1 až {MAX_PAGES} stran.")

    def render(self, index: int) -> Image.Image:
        if not 0 <= index < len(self.pages):
            raise DocumentError("Strana v dokumentu neexistuje.")
        info = self.pages[index]
        if self.is_pdf:
            with _pdf(self.data) as document:
                page = document[index]
                try:
                    bitmap = page.render(scale=info.scale, draw_annots=True)
                    try:
                        return bitmap.to_pil().convert("RGB")
                    finally:
                        bitmap.close()
                finally:
                    page.close()
        with _raster(self.data) as image:
            image.seek(index)
            image = ImageOps.exif_transpose(image)
            if image.size != (info.width, info.height):
                image = image.resize((info.width, info.height), Image.Resampling.LANCZOS)
            if "A" in image.getbands() or "transparency" in image.info:
                opaque = Image.new("RGB", image.size, "white")
                rgba = image.convert("RGBA")
                opaque.paste(rgba, mask=rgba.getchannel("A"))
                return opaque
            return image.convert("RGB")
