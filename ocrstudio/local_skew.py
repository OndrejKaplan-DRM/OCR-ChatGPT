"""Check individual skewed text strips using the second detector's quadrilaterals."""

from __future__ import annotations

import math
from itertools import chain

import numpy as np
from PIL import Image


def _strip(frame, polygon):
    import cv2

    tl, tr, br, bl = np.asarray(polygon, dtype=np.float32)
    width = round(max(np.linalg.norm(tr-tl), np.linalg.norm(br-bl)))
    height = round(max(np.linalg.norm(bl-tl), np.linalg.norm(br-tr)))
    if height < 7 or width < 1.5 * height:
        return None
    target = np.float32([[0, 0], [width-1, 0], [width-1, height-1], [0, height-1]])
    matrix = cv2.getPerspectiveTransform(np.float32(polygon), target)
    pixels = cv2.warpPerspective(np.asarray(frame), matrix, (width, height),
                                 flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255))
    return Image.fromarray(cv2.copyMakeBorder(pixels, 7, 7, 7, 7, cv2.BORDER_CONSTANT, value=(255,255,255)))


def _slope(polygon):
    a, b, c, d = polygon
    return math.degrees(math.atan2(b[1]+c[1]-a[1]-d[1], b[0]+c[0]-a[0]-d[0]))


def _word_curve(line, frame):
    """Use word bottoms to detect a bent baseline near the edge of a shot."""
    import cv2

    boxes = [w["box"] for w in line.get("words", []) if len(w["text"]) > 1]
    if len(boxes) < 4:
        return None
    char_height = float(np.median([b[3] - b[1] for b in boxes]))
    if char_height < 8:
        return None
    centers = [(b[0]+b[2])/2 for b in boxes]
    values = np.array([b[3] for b in boxes])
    if not all(b > a for a, b in zip(centers, centers[1:])):
        return None
    gaps = np.diff(centers)
    if max(gaps) > 18 * char_height or np.ptp(values) < .48 * char_height:
        return None
    slopes = np.diff(values) / gaps
    if np.max(np.abs(slopes)) < .045 or np.max(np.abs(slopes)) > .45:
        return None
    x0, y0, x1, y1 = line["box"]
    crop = np.asarray(frame.crop((x0, max(0, y0-3), x1, min(frame.height, y1+3))))
    h, w = crop.shape[:2]
    dx = np.arange(w, dtype=np.float32)
    offsets = np.interp(x0 + dx, centers, values) - np.median(values)
    step = math.ceil(max(abs(offsets))) + 4
    xs, ys = np.meshgrid(dx, np.arange(-step, h + step, dtype=np.float32))
    remapped = cv2.remap(crop, xs, ys + offsets.astype(np.float32), cv2.INTER_CUBIC,
                         borderMode=cv2.BORDER_CONSTANT, borderValue=(255,255,255))
    return Image.fromarray(remapped)


def inspect_strips(frame, primary, secondary, path, languages, report):
    from tesserocr import PSM, PyTessBaseAPI

    def candidates():
        pixels = None
        for record in secondary:
            quad = record.get("polygon")
            if quad and 1.6 <= abs(_slope(quad)) <= 32:
                if pixels is None:
                    pixels = np.asarray(frame)
                crop = _strip(pixels, quad)
                if crop is not None:
                    yield record, crop, round(_slope(quad), 1)
        for record in primary:
            crop = _word_curve(record, frame)
            if crop is not None:
                yield record, crop, None

    pending = candidates()
    first = next(pending, None)
    if first is None:
        return
    with PyTessBaseAPI(path=str(path), lang="+".join(languages), psm=PSM.SINGLE_LINE) as api:
        for record, crop, angle in chain([first], pending):
            report("lokální sklon", record["box"], f"{angle}°" if angle is not None else "zakřivený řádek")
            api.SetImage(crop)
            text = api.GetUTF8Text().strip()
            score = api.MeanTextConf() / 100
            record["local_read"] = {"text": text, "confidence": score, "angle": angle}
