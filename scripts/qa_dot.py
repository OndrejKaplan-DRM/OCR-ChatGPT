"""Run Dot's separately supplied regression ZIP through OCR Studio's conversion CLI."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import platform
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pypdfium2 as pdfium
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ocrstudio.benchmark import distance


def predict(pages):
    """Project OCR observations into Dot's format, without reading reference values."""
    lines = []
    cells = []
    crit, review = {}, {}
    labels = {"id": "ID", "kód vzorku": "ID", "sample code": "ID", "změna": "DELTA"}
    reviewed = False

    def record(key, value, evidence, page_num, page):
        if not key or key in crit:
            return
        crit[key] = value
        suspect = next((line for line in evidence if line["status"] != "agree" and line["reasons"]), None)
        if suspect:
            x0, y0, x1, y1 = suspect["box"]
            box = [x0 / page["width"], y0 / page["height"], x1 / page["width"], y1 / page["height"]]
            if 0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1:
                review[key] = {"page": page_num, "box": box, "reason": " ".join(suspect["reasons"])}

    for index, page in enumerate(pages, 1):
        lookup = {line["id"]: line for line in page["lines"]}
        reviewed |= bool(page["regions"])
        for line in page["lines"]:
            text = line["text"]
            lines.append(text)
            reviewed |= line["status"] != "agree"
            key, sep, contents = text.partition(":")
            if sep and contents.split():
                record(labels.get(key.casefold().strip()), contents.split()[0], [line], index, page)
        for table in page["tables"]:
            cells.extend(table["rows"])
            if len(table["cells"]) >= 2:
                for head, cell in zip(table["cells"][0], table["cells"][1]):
                    record(labels.get(head["text"].casefold()), cell["text"],
                           [lookup[i] for i in cell["line_ids"]], index, page)
    status = "review" if reviewed else ("recognized" if lines else "blank")
    return {"lines": lines, "cells": cells, "critical": crit, "review": review, "status": status}


def convert(cli, input_path, output_path):
    started = time.monotonic()
    proc = subprocess.run([*cli, "--convert", str(input_path), "-o", str(output_path)],
                          cwd=ROOT, capture_output=True, timeout=300)
    if proc.returncode:
        raise RuntimeError(f"Conversion failed ({input_path.name}, {proc.returncode}): "
                           + proc.stderr.decode(errors="replace")[-1400:])
    return round(time.monotonic() - started, 3)


def inspect_workbook(path):
    book = load_workbook(path, data_only=False)
    try:
        sheet = book.active
        rows = [[cell.value if cell.value is not None else "" for cell in row] for row in sheet]
        types = {cell.coordinate: cell.data_type for row in sheet for cell in row}
        notes = {cell.coordinate: cell.comment.text for row in sheet for cell in row if cell.comment}
    finally:
        book.close()
    with ZipFile(path) as archive:
        formula_count = sum(len(ET.fromstring(archive.read(name)).findall(".//{*}f"))
                            for name in archive.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", name))
    return {"values": rows, "types": types, "comments": notes, "formulas": formula_count}


def strip_text(data):
    """Remove PDF text objects from a copy and verify the visible raster is identical."""
    output = io.BytesIO()
    def fingerprint(page):
        bitmap = page.render(scale=220 / 72)
        try:
            return hashlib.sha256(bitmap.to_pil().convert("RGB").tobytes()).digest()
        finally:
            bitmap.close()
    with pdfium.PdfDocument(data) as document:
        page = document[0]
        before = fingerprint(page)
        textpage = page.get_textpage()
        native = textpage.get_text_bounded()
        textpage.close()
        for obj in list(page.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_TEXT])):
            page.remove_obj(obj)
            obj.close()
        page.gen_content()
        document.save(output)
        page.close()
    with pdfium.PdfDocument(output.getvalue()) as updated:
        page = updated[0]
        same = before == fingerprint(page)
        textpage = page.get_textpage()
        empty = not textpage.get_text_bounded().strip()
        textpage.close()
        page.close()
    return output.getvalue(), {"stale_native_id": "00999" in native, "removed_native_text": empty,
                               "identical_pixels": same}


def evaluate(case, pages, prediction, workbook):
    text = "\n".join(prediction["lines"])
    fields = {}
    failures = []
    for key, want in case.get("critical", {}).items():
        value = prediction["critical"].get(key)
        flag = prediction["review"].get(key)
        fields[key] = {"actual": value, "exact": value == want, "review": flag}
        if value != want and not flag:
            failures.append("unflagged field " + key)
    if any(v in text or v in prediction["critical"].values() for v in case.get("forbidden", [])):
        failures.append("forbidden value")
    if case.get("status", prediction["status"]) != prediction["status"]:
        failures.append("page status")
    if case.get("status") == "blank" and text.strip():
        failures.append("text on blank page")
    info = {"failures": failures, "fields": fields, "pages": len(pages),
            "rotations": [p["rotation"] for p in pages],
            "review_lines": sum(line["status"] != "agree" for p in pages for line in p["lines"]),
            "line_count": len(prediction["lines"]), "status": prediction["status"]}
    if any(set(page["engines"]) != {"Tesseract", "RapidOCR"} for page in pages):
        failures.append("missing independent OCR")
    if case["id"].startswith("11_"):
        expected_by_page = [case["lines"][:1], case["lines"][1:]]
        actual_by_page = [[line["text"] for line in page["lines"]] for page in pages]
        info["page_line_counts"] = [len(lines) for lines in actual_by_page]
        native = expected_by_page[0][0]
        if (len(pages) != 2 or actual_by_page[0] != [native] or native in actual_by_page[1]
                or len(actual_by_page[1]) != len(expected_by_page[1]) or "00123" not in " ".join(actual_by_page[1])):
            failures.append("mixed PDF page loss or duplication")
    if "cells" in case:
        expected = case["cells"]
        actual = prediction["cells"]
        count = sum(r < len(actual) and c < len(actual[r]) and actual[r][c] == value
                    for r, row in enumerate(expected) for c, value in enumerate(row))
        info["table_shapes"] = [[len(t["rows"]), len(t["rows"][0])] for p in pages for t in p["tables"]]
        info["exact_cells"] = count
        info["expected_cells"] = sum(map(len, expected))
        if actual != expected or len(info["table_shapes"]) != 1:
            failures.append("table values or geometry")
        info["xlsx"] = workbook
        # Spreadsheet numbers have a distinct semantic contract from the raw transcript.
        rows = workbook["values"]
        shaped = len(rows) == len(expected) and all(len(r) == len(expected[i]) for i, r in enumerate(rows))
        type_map = workbook["types"]
        correct = shaped
        if shaped:
            for r, row in enumerate(expected):
                for c, target in enumerate(row):
                    value = rows[r][c]
                    if r and c == 1 and isinstance(value, (int, float)):
                        correct &= value == float(target.replace("−", "-").replace(",", "."))
                    else:
                        correct &= value == target
        numeric_delta = shaped and type_map.get("B2") == "n" and rows[1][1] == -0.05
        literal_id_formula = all(type_map.get(coord) == "s" for coord in ("A2", "A3", "A4", "C4"))
        info["xlsx_semantics_ok"] = bool(correct and numeric_delta and literal_id_formula and not workbook["formulas"])
        if not info["xlsx_semantics_ok"]:
            failures.append("XLSX layout, type or formula")
    else:
        want = unicodedata.normalize("NFC", "\n".join(case["lines"]))
        info["edits"] = distance(want, text)
        info["reference_chars"] = len(want)
        info["exact_lines"] = prediction["lines"] == case["lines"]
    return info


def run(cli, archive_path, selected):
    report = {"platform": platform.platform(), "runner": str(cli[0]),
              "sha256_zip": hashlib.sha256(archive_path.read_bytes()).hexdigest(), "cases": {}}
    report["config"] = {"languages": "ces+eng", "deskew": True, "second_engine": True}
    if len(cli) == 1:
        with Path(cli[0]).open("rb") as binary:
            report["launcher_sha256"] = hashlib.file_digest(binary, "sha256").hexdigest()
    else:
        report["source_sha256"] = {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT / "ocrstudio").glob("*.py")}
        report["versions"] = {}
        for package in ("tesserocr", "rapidocr-onnxruntime", "onnxruntime", "pypdfium2"):
            try:
                report["versions"][package] = version(package)
            except PackageNotFoundError:
                report["versions"][package] = None
    predictions = {}
    with ZipFile(archive_path) as archive, tempfile.TemporaryDirectory(prefix="OCR Dot žlutý ") as temp:
        dest = Path(temp)
        cases = json.loads(archive.read("ocr-qa/manifest.json"))["cases"]
        all_ids = {c["id"][:2] for c in cases}
        if selected and set(selected) - all_ids:
            raise ValueError(f"Unknown cases: {set(selected) - all_ids}")
        for case in cases:
            name = case["id"]
            if selected and name[:2] not in selected:
                continue
            if not re.fullmatch(r"[a-z0-9_]+", name):
                raise ValueError("Invalid case id")
            data = archive.read("ocr-qa/" + case["path"])
            digest = hashlib.sha256(data).hexdigest()
            if digest != case["sha256"]:
                raise ValueError(f"Hash mismatch: {name}")
            src = dest / (name + Path(case["path"]).suffix)
            src.write_bytes(data)
            json_out = src.with_suffix(".json")
            seconds = convert(cli, src, json_out)
            pages = json.loads(json_out.read_bytes())["pages"]
            pred = predict(pages)
            predictions[name] = pred
            workbook = None
            if "cells" in case:
                path = src.with_suffix(".xlsx")
                convert(cli, src, path)
                workbook = inspect_workbook(path)
            result = evaluate(case, pages, pred, workbook)
            if name.startswith("01_") and not result["fields"]["DELTA"]["exact"]:
                evidence = result["fields"]["DELTA"]["review"] or {}
                if "znaménk" not in evidence.get("reason", "").casefold():
                    result["failures"].append("ambiguous numeric sign without a sign-specific review")
            if name.startswith("10_"):
                stripped, checks = strip_text(data)
                clean = dest / "removed.pdf"
                clean.write_bytes(stripped)
                output = clean.with_suffix(".json")
                convert(cli, clean, output)
                checks["same_output_without_layer"] = pages == json.loads(output.read_bytes())["pages"]
                result["stale_layer"] = checks
                if not all(checks.values()):
                    result["failures"].append("stale PDF layer")
            if hashlib.sha256(src.read_bytes()).hexdigest() != digest:
                result["failures"].append("input modified")
            result["seconds_json_cli"] = seconds
            report["cases"][name] = result
    return report, predictions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--cases", nargs="+", help="Two-digit case numbers (default: all)")
    parser.add_argument("--executable", type=Path, help="Unpacked OCR Studio executable")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--predictions", type=Path, help="Local transcription for Dot's evaluator")
    args = parser.parse_args()
    cli = [str(args.executable.resolve())] if args.executable else [sys.executable, "-m", "ocrstudio"]
    try:
        report, predictions = run(cli, args.archive, args.cases)
    except (ValueError, KeyError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(2, f"{error}\n")
    report["hard_gate_pass"] = not any(c["failures"] for c in report["cases"].values())
    formatted = json.dumps(report, indent=2, ensure_ascii=False)
    if args.report:
        args.report.write_text(formatted + "\n", encoding="utf-8")
    else:
        print(json.dumps(report, indent=2))
    if args.predictions:
        args.predictions.write_text(json.dumps(predictions, ensure_ascii=False, indent=2), encoding="utf-8")
    return int(not report["hard_gate_pass"])


if __name__ == "__main__":
    raise SystemExit(main())
