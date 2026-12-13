"""Non-destructive page composition. Coordinates in drafts refer to the displayed crop."""

import io
import math

from pypdf import PdfReader, PdfWriter
from pypdf.annotations import Text, Highlight
from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, FloatObject, NameObject, NumberObject

from .documents import DocumentError, MAX_PAGES


def _numbers(values):
    return ArrayObject(FloatObject(float(v)) for v in values)


def _point(page, pair):
    if not isinstance(pair, list) or len(pair) != 2 or not all(
        type(n) in (float, int) and math.isfinite(n) and 0 <= n <= 1 for n in pair
    ):
        raise DocumentError("Souřadnice poznámky jsou mimo stránku.")
    x, y = pair
    # Undo the PDF viewer's clockwise /Rotate in top-left coordinates first.
    for _ in range((page.rotation % 360) // 90):
        x, y = y, 1 - x
    crop = page.cropbox
    return float(crop.left) + x * float(crop.width), float(crop.top) - y * float(crop.height)


def _annotate(writer, page, mark):
    if not isinstance(mark, dict):
        raise DocumentError("Neplatná poznámka.")
    if mark.get("kind") == "comment":
        text = mark.get("text")
        if not isinstance(text, str) or not text.strip() or len(text) > 4000:
            raise DocumentError("Komentář musí mít 1 až 4 000 znaků.")
        x, y = _point(page, mark.get("at"))
        obj = Text(rect=(x - 8, y - 8, x + 8, y + 8), text=text, open=False)
        obj[NameObject("/Name")] = NameObject("/Comment")
        obj[NameObject("/C")] = _numbers([.05, .6, .43])
        writer.add_annotation(page, obj)
        return
    points = mark.get("points")
    if mark.get("kind") != "highlight" or not isinstance(points, list) or not 4 <= len(points) <= 128:
        raise DocumentError("Neplatný tah zvýrazňovače.")
    polygon = [_point(page, pt) for pt in points]
    xs, ys = zip(*polygon)
    left, bottom, right, top = min(xs), min(ys), max(xs), max(ys)
    if right <= left or top <= bottom:
        raise DocumentError("Zvýraznění musí mít nenulovou plochu.")
    quad = [polygon[0], polygon[len(points)//2 - 1], polygon[-1], polygon[len(points)//2]]
    obj = Highlight(rect=(left, bottom, right, top), quad_points=_numbers(n for p in quad for n in p),
                    highlight_color="FFDE38")
    obj[NameObject("/F")] = NumberObject(4)
    obj[NameObject("/CA")] = FloatObject(.46)
    annotation = writer.add_annotation(page, obj)
    # A custom appearance preserves the chisel-tip shape and uneven edge in readers.
    graphics = DictionaryObject({NameObject("/ca"): FloatObject(.46), NameObject("/BM"): NameObject("/Multiply")})
    appearance = DecodedStreamObject()
    appearance.update({
        NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Form"),
        NameObject("/BBox"): _numbers([0, 0, right-left, top-bottom]),
        NameObject("/Resources"): DictionaryObject({
            NameObject("/ExtGState"): DictionaryObject({NameObject("/Ink"): graphics})
        })
    })
    path = " ".join(f"{x-left:.3f} {y-bottom:.3f} {'l' if i else 'm'}" for i, (x, y) in enumerate(polygon))
    appearance.set_data(f"q /Ink gs 1 .86 .12 rg {path} h f Q".encode("ascii"))
    annotation[NameObject("/AP")] = DictionaryObject({NameObject("/N"): writer._add_object(appearance)})


def compose_pdf(specs, lookup):
    if not isinstance(specs, list) or not 1 <= len(specs) <= MAX_PAGES:
        raise DocumentError(f"Zvolte 1 až {MAX_PAGES} stran pro výsledné PDF.")
    writer = PdfWriter()
    readers = {}
    seen = set()
    for spec in specs:
        if not isinstance(spec, dict) or not isinstance(spec.get("id"), str):
            raise DocumentError("Chybí zdroj stránky.")
        doc = lookup(spec["id"])
        index = spec.get("index")
        angle = spec.get("rotation", 0)
        if type(index) is not int or not 0 <= index < len(doc.source.pages):
            raise DocumentError("Neplatné číslo stránky.")
        if type(angle) is not int or angle not in (0, 90, 180, 270):
            raise DocumentError("Stranu lze otočit po 90 stupních.")
        source = doc.source
        if source.is_pdf:
            if doc.id not in readers:
                readers[doc.id] = PdfReader(io.BytesIO(source.data))
            reader = readers[doc.id]
            # Share fonts/resources across pages but isolate repeated annotations.
            if (doc.id, index) in seen:
                writer.reset_translation(reader)
            seen.add((doc.id, index))
            page = writer.add_page(reader.pages[index])
        else:
            stream = io.BytesIO()
            source.render(index).save(stream, "PDF", resolution=180, quality=95)
            page = writer.add_page(PdfReader(stream).pages[0])
        if angle:
            page.rotate(angle)
        marks = spec.get("marks", [])
        if not isinstance(marks, list) or len(marks) > 1000:
            raise DocumentError("Na stránce je příliš mnoho poznámek.")
        for mark in marks:
            _annotate(writer, page, mark)
    data = io.BytesIO()
    writer.write(data)
    return data.getvalue()
