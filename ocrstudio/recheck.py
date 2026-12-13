"""Re-read one bounded source region on request. No writes or automatic approvals."""
from __future__ import annotations

from PIL import Image, ImageOps

from .documents import DocumentError
from .review import area_target, table_cell


def target_box(page, body):
    if "area" in body:
        return area_target(page, body["area"])
    if "cell" in body:
        target = table_cell(page, body["cell"])
    else:
        target = next((line for line in page["lines"] if line["id"] == body.get("line")), None)
        if not target:
            raise DocumentError("Vybraný řádek není k dispozici.")
    return target


def _crop(image, page, target, cell):
    from .recognition import _rotate
    if page.get("rotation") and target.get("layout_box"):
        image, _ = _rotate(image, page["rotation"])
    left, top, right, bottom = map(int, target.get("layout_box", target["box"]))
    h = bottom - top
    pad = -min(3, h//10, (right-left)//10) if cell else max(3, h//4)
    rect = max(0, left-pad), max(0, top-pad), min(image.width, right+pad), min(image.height, bottom+pad)
    if rect[2] <= rect[0] or rect[3] <= rect[1]:
        raise DocumentError("Oblast nemá platné rozměry.")
    crop = ImageOps.grayscale(image.crop(rect))
    scale = min(4, max(1, 88 / crop.height), 2400/crop.width, 1200/crop.height)
    crop = crop.resize((max(1, round(crop.width*scale)), max(1, round(crop.height*scale))),
                       Image.Resampling.LANCZOS)
    return ImageOps.expand(crop, border=16, fill=255)


def reread(image, page, body):
    from .recognition import _languages, _tessdata, _recognize_rapid

    target = target_box(page, body)
    crop = _crop(image, page, target, "cell" in body)
    lang = body.get("languages", "ces+eng")
    if not isinstance(lang, str) or len(lang) > 15:
        raise DocumentError("Neplatný výběr jazyků OCR.")
    try:
        path, available = _tessdata(_languages(lang))
    except ValueError as exc:
        raise DocumentError("Neplatný výběr jazyků OCR.") from exc
    variants, warnings = {}, []

    def add(text, method):
        value = " ".join(text.split())
        if value and len(value) <= 16000:
            variants.setdefault(value, []).append(method)

    if available:
        from tesserocr import PSM, PyTessBaseAPI
        import cv2
        import numpy as np
        try:
            with PyTessBaseAPI(path=str(path), lang="+".join(available)) as api:
                binary = cv2.threshold(np.asarray(crop), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
                for label, pixels, mode in [
                    ("Tesseract · zvětšení", crop, PSM.SINGLE_LINE),
                    ("Tesseract · práh Otsu", Image.fromarray(binary), PSM.RAW_LINE),
                ]:
                    api.SetPageSegMode(mode)
                    api.SetImage(pixels)
                    api.SetSourceResolution(300)
                    add(api.GetUTF8Text(), label)
        except RuntimeError:
            warnings.append("Lokální čtení Tesseractu se nepodařilo.")
    else:
        warnings.append("Tesseract nemá potřebná jazyková data.")
    if body.get("second", True):
        try:
            readings = _recognize_rapid(crop.convert("RGB"))
            add(" ".join(record["text"] for record in readings), "RapidOCR · výřez")
        except Exception:
            warnings.append("Druhé čtení není dostupné.")
    return dict(variants=[dict(text=v, methods=m) for v, m in variants.items()], warnings=warnings,
                box=target["box"])
