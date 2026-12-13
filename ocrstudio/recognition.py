"""Local OCR adapters. Coordinates always refer to the unmodified input image."""
from __future__ import annotations

import logging
import math
import os
import re
from functools import lru_cache
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from threading import Lock

import numpy as np
from PIL import Image, ImageOps

LOG = logging.getLogger(__name__)
LATIN_MODEL = "latin_PP-OCRv5_rec_mobile.onnx"
RAPID_LOCK = Lock()


class OCRUnavailable(RuntimeError):
    """No requested engine could process this image."""


def _model_root() -> Path:
    return Path(os.environ.get("OCRSTUDIO_MODELS", Path(__file__).resolve().parent / "models"))


def _languages(value: str) -> list[str]:
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_]+(?:\+[a-zA-Z0-9_]+)*", value):
        raise ValueError("Neplatný seznam jazyků OCR.")
    return list(dict.fromkeys(value.split("+")))


def _tessdata(requested: list[str]) -> tuple[Path, list[str]]:
    candidates = [_model_root() / "tessdata"]
    if os.environ.get("TESSDATA_PREFIX"):
        candidates.append(Path(os.environ["TESSDATA_PREFIX"]))
    candidates.extend(Path(p) for p in ("/usr/share/tesseract-ocr/5/tessdata",
                                        "/usr/share/tessdata", "/usr/local/share/tessdata"))
    choices = [(path, [lang for lang in requested if (path / f"{lang}.traineddata").is_file()])
               for path in candidates]
    return max(choices, key=lambda pair: len(pair[1]))


def diagnostics(languages: str = "ces+eng") -> dict:
    path, available = _tessdata(_languages(languages))
    versions = {}
    for package in ("tesserocr", "rapidocr-onnxruntime", "onnxruntime"):
        try:
            versions[package] = version(package)
        except PackageNotFoundError:
            versions[package] = None
    latin = (_model_root() / LATIN_MODEL).is_file()
    engines = []
    if versions["tesserocr"] and available:
        engines.append("Tesseract")
    if versions["rapidocr-onnxruntime"] and versions["onnxruntime"] and latin:
        engines.append("RapidOCR")
    return {"versions": versions, "tessdata": str(path), "languages": available,
            "latin_model": latin, "engines": engines}


def _recognize_tesseract(image: Image.Image, path: Path, languages: list[str]) -> list[dict]:
    from tesserocr import PSM, RIL, PyTessBaseAPI

    with PyTessBaseAPI(path=str(path), lang="+".join(languages), psm=PSM.AUTO) as api:
        api.SetImage(image)
        api.SetSourceResolution(300)
        api.Recognize()
        # Single short crops can be rejected as an empty page by automatic layout.
        if not api.GetUTF8Text().strip():
            api.SetPageSegMode(PSM.SPARSE_TEXT)
            api.Recognize()
        iterator = api.GetIterator()
        lines: list[dict] = []
        line = None
        while iterator is not None:
            if iterator.Empty(RIL.WORD) is False:
                if line is None or iterator.IsAtBeginningOf(RIL.TEXTLINE):
                    line = _tess_record(iterator, RIL.TEXTLINE)
                    line["words"] = []
                    lines.append(line)
                line["words"].append(_tess_record(iterator, RIL.WORD))
            if not iterator.Next(RIL.WORD):
                break
        # Iterate actual symbol boxes; never interpolate character positions.
        symbols = api.GetIterator()
        words = iter(w for line in lines for w in line["words"])
        word = None
        while symbols is not None:
            if not symbols.Empty(RIL.SYMBOL):
                if word is None or symbols.IsAtBeginningOf(RIL.WORD):
                    word = next(words, None)
                    if word is None:
                        break
                    word["symbols"] = []
                word["symbols"].append(_tess_record(symbols, RIL.SYMBOL))
            if not symbols.Next(RIL.SYMBOL):
                break
    return [line for line in lines if line["text"]]


def _tess_record(iterator, level) -> dict:
    return {"text": iterator.GetUTF8Text(level).strip(),
            "box": list(iterator.BoundingBox(level)),
            "confidence": max(0.0, min(1.0, iterator.Confidence(level) / 100.0))}


@lru_cache(maxsize=1)
def _rapid_engine(model: Path):
    import onnxruntime
    from rapidocr_onnxruntime import RapidOCR

    if not model.is_file():
        raise FileNotFoundError("Chybí model PP-OCRv5 Latin. Spusťte scripts/fetch_models.py.")
    onnxruntime.disable_telemetry_events()
    return RapidOCR(rec_model_path=str(model), intra_op_num_threads=min(4, os.cpu_count() or 1),
                    inter_op_num_threads=1, text_score=0.0)


def _recognize_rapid(image: Image.Image) -> list[dict]:
    # The upstream detector mutates shared session state during inference.
    with RAPID_LOCK:
        output, _ = _rapid_engine(_model_root() / LATIN_MODEL)(image)
    records = []
    for polygon, text, confidence in output or []:
        if text.strip():
            x, y = zip(*polygon)
            records.append({"text": text.strip(), "confidence": float(confidence), "polygon": np.asarray(polygon).tolist(),
                            "box": [math.floor(min(x)), math.floor(min(y)),
                                    math.ceil(max(x)), math.ceil(max(y))]})
    return records


def _estimate_rotation(image: Image.Image) -> float:
    """Find a text baseline near horizontal or vertical, ignoring scanner margins."""
    import cv2

    preview = ImageOps.grayscale(image)
    preview.thumbnail((850, 850), Image.Resampling.LANCZOS)
    mask = cv2.threshold(np.asarray(preview), 0, 1, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]
    if mask.mean() > 0.5:
        mask = 1 - mask
    # A rotated scan can contain a large, flat gray wedge. Otsu may include
    # it as ink; its straight outer edge would then dominate the projection.
    if mask.mean() > 0.12:
        count, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
        for label in range(1, count):
            x0, y0, w, h, area = stats[label]
            at_edge = x0 == 0 or y0 == 0 or x0 + w == mask.shape[1] or y0 + h == mask.shape[0]
            if at_edge and area > 0.02 * mask.size:
                mask[labels == label] = 0
    y, x = np.nonzero(mask)
    if len(x) < 70 or len(x) > mask.size * 0.38:
        return 0.0
    stride = max(1, len(x) // 60000)
    x, y = x[::stride], y[::stride]

    def score(angle: float) -> float:
        rad = math.radians(angle)
        bins = np.rint(y * math.cos(rad) - x * math.sin(rad)).astype(np.int32)
        profile = np.bincount(bins - bins.min()).astype(float)
        return float(profile @ profile)

    coarse = max([*range(-12, 13), *range(78, 103)], key=score)
    fine = np.arange(coarse - 1, coarse + 1.01, 0.2)
    best = round(float(max(fine, key=score)), 1)
    if abs(best) < 0.4 or score(best) < score(0.0) * 1.07:
        return 0.0
    return best


def _rotate(image: Image.Image, angle: float):
    import cv2

    w, h = image.size
    # Transpose orthogonal pages without interpolation. Matrices map pixel
    # boundaries (including right/bottom endpoints) back into source space.
    orthogonal = {
        90: (Image.Transpose.ROTATE_90, [[0, -1, w], [1, 0, 0]]),
        -90: (Image.Transpose.ROTATE_270, [[0, 1, 0], [-1, 0, h]]),
        180: (Image.Transpose.ROTATE_180, [[-1, 0, w], [0, -1, h]]),
    }
    if angle in orthogonal:
        op, inverse = orthogonal[angle]
        return image.transpose(op), np.array(inverse, dtype=float)
    matrix = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    cosine, sine = abs(matrix[0, 0]), abs(matrix[0, 1])
    width, height = math.ceil(w * cosine + h * sine), math.ceil(w * sine + h * cosine)
    matrix[:, 2] += [(width - w) / 2, (height - h) / 2]
    frame = cv2.warpAffine(np.asarray(image), matrix, (width, height),
                           flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255))
    return Image.fromarray(frame), cv2.invertAffineTransform(matrix)


def _source_boxes(records: list[dict], inverse: np.ndarray, size: tuple[int, int]) -> None:
    for record in records:
        x0, y0, x1, y1 = record["box"]
        corners = np.array([[x0, y0, 1], [x1, y0, 1], [x1, y1, 1], [x0, y1, 1]]) @ inverse.T
        low = np.clip(np.floor(corners.min(axis=0)), (0, 0), size).astype(int).tolist()
        high = np.clip(np.ceil(corners.max(axis=0)), (0, 0), size).astype(int).tolist()
        record["layout_box"] = record["box"]
        record["box"] = low + high
        if record.get("words"):
            _source_boxes(record["words"], inverse, size)
        if record.get("symbols"):
            _source_boxes(record["symbols"], inverse, size)


def _reading_quality(lines: list[dict]) -> tuple[int, float]:
    total = sum(len(line["text"].replace(" ", "")) for line in lines)
    score = sum(len(line["text"].replace(" ", "")) * (line["confidence"] or 0) for line in lines)
    return total, score / total if total else 0.0


def _prefer_deskewed(original: list[dict], corrected: list[dict]) -> bool:
    before, base_score = _reading_quality(original)
    after, new_score = _reading_quality(corrected)
    # Confidence is an engine heuristic. Require retained text coverage, and a
    # measurable improvement. Preserve the source reading in a tie.
    return after >= before and after > 0 and new_score >= base_score + 0.005


def _rectify(source, path, languages, original):
    estimate = _estimate_rotation(source)
    count, confidence = _reading_quality(original)
    if estimate > 45:
        # The projection finds an axis; Tesseract selects its direction.
        candidates = [estimate, estimate - 180]
    elif estimate:
        candidates = [estimate]
    elif count >= 8 and confidence < 0.70:
        candidates = [180]
    else:
        return source, None, original, 0.0

    tall_chars = sum(len(line["text"].replace(" ", "")) for line in original
                     if line["box"][3] - line["box"][1] > 1.5 * (line["box"][2] - line["box"][0]))
    sideways = estimate > 45 and count and tall_chars > 0.65 * count
    best, best_score = (source, None, original, 0.0), -1.0
    for angle in candidates:
        frame, inverse = _rotate(source, angle)
        reading = _recognize_tesseract(frame, path, languages)
        after, score = _reading_quality(reading)
        # Some engines already read sideways text. A quality tie is usable if
        # the source lines stand upright on their ends and character count holds.
        near_tie = sideways and after >= count and score >= max(0.75, confidence - 0.01)
        # Upside-down glyphs can split into extra noise. A strong recovery may
        # discard a few garbage characters; retain at least 90% of the reading.
        recovery = abs(angle) > 45 and after >= 0.90 * count and score >= max(0.80, confidence + 0.12)
        accepted = _prefer_deskewed(original, reading) or near_tie or recovery
        LOG.info("deskew angle=%.1f accepted=%s", angle, bool(accepted))
        if accepted and score > best_score:
            best, best_score = (frame, inverse, reading, angle), score
    return best


def recognize_image(image: Image.Image, languages: str = "ces+eng", deskew: bool = True,
                    second_engine: bool = True, progress=None) -> dict:
    """Return original-pixel line boxes and the independent readings used for review."""
    def report(step, box=None, text=""):
        if progress:
            if box and inverse is not None:
                item = {"box": box}
                _source_boxes([item], inverse, source.size)
                box = item["box"]
            progress(step, box, text)

    requested = _languages(languages)
    source = image if image.mode == "RGB" else image.convert("RGB")
    path, available = _tessdata(requested)
    warnings: list[str] = []
    engines: list[str] = []
    primary: list[dict] = []
    secondary: list[dict] = []
    angle = 0.0
    inverse = None
    frame = source

    try:
        if not available:
            raise FileNotFoundError("Chybí jazyková data Tesseract. Spusťte scripts/fetch_models.py.")
        report("Tesseract · hledám text a čtu stránku")
        primary = _recognize_tesseract(source, path, available)
        engines.append("Tesseract")
        missing = [lang for lang in requested if lang not in available]
        if missing:
            warnings.append(f"Tesseract použil {'+'.join(available)}. Chybějící jazyky: {', '.join(missing)}.")
    except Exception as exc:
        warnings.append(f"Tesseract není dostupný ({type(exc).__name__}: {exc}).")

    if deskew and engines:
        try:
            report("Ověřuji náklon a orientaci stránky")
            frame, inverse, primary, angle = _rectify(source, path, available, primary)
        except Exception as exc:
            warnings.append(f"Narovnání nebylo možné ověřit ({type(exc).__name__}). Použit původní snímek.")

    if progress:
        report("Orientace · " + (f"korekce {angle}°" if angle else "původní obraz"))
        for line in primary:
            report("Tesseract · řádek", line["box"], line["text"])
            for word in line.get("words", []):
                report("Tesseract · slovo", word["box"], word["text"])
                for symbol in word.get("symbols", []):
                    report("Tesseract · znak", symbol["box"], symbol["text"])
    if second_engine:
        try:
            report("RapidOCR · vyhledávám a čtu oblasti")
            reading = _recognize_rapid(frame)
            if engines:
                secondary = reading
            else:
                primary = reading
            engines.append("RapidOCR")
            for region in reading:
                report("RapidOCR · oblast", region["box"], region["text"])
        except Exception as exc:
            warnings.append(f"RapidOCR není dostupný ({type(exc).__name__}: {exc}).")
    if not engines:
        raise OCRUnavailable(" ".join(warnings))
    if deskew and "Tesseract" in engines:
        from .local_skew import inspect_strips
        try:
            inspect_strips(frame, primary, secondary, path, available, report)
        except Exception as exc:
            warnings.append(f"Lokální sklon se nepodařilo ověřit ({type(exc).__name__}).")
    if inverse is not None:
        _source_boxes(primary, inverse, source.size)
        _source_boxes(secondary, inverse, source.size)
    if not primary and not secondary:
        warnings.append("Na stránce nebyl rozpoznán text.")
    LOG.info("recognition engines=%s lines=%d/%d rotation=%.1f warnings=%d",
             ",".join(engines), len(primary), len(secondary), angle, len(warnings))
    return {"width": source.width, "height": source.height, "engines": engines,
            "warnings": warnings, "rotation": angle, "primary": primary, "secondary": secondary}
