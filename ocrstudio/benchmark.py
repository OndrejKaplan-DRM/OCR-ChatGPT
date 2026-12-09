"""Measure the production OCR pipeline against annotated page images."""
import argparse
from collections import Counter
import hashlib
from importlib.metadata import PackageNotFoundError, version
import json
from pathlib import Path
import platform
import sys
import unicodedata

from PIL import Image


def nfc(value):
    return unicodedata.normalize("NFC", value)


def distance(expected, observed):
    """Levenshtein edits on NFC code points, with O(shorter string) memory."""
    left, right = nfc(expected), nfc(observed)
    if len(left) < len(right):
        left, right = right, left
    last = list(range(len(right) + 1))
    for i, first in enumerate(left, 1):
        current = [i]
        for j, second in enumerate(right, 1):
            current.append(min(last[j] + 1, current[j - 1] + 1,
                               last[j - 1] + (first != second)))
        last = current
    return last[-1]


def reading_text(lines):
    # Physical line endings are formatting in this measure. Keep line/field
    # comparisons separate and strict, including internal spaces.
    return " ".join(nfc(" ".join(line["text"] for line in lines)).split())


def iou(first, second):
    left, top = max(first[0], second[0]), max(first[1], second[1])
    right, bottom = min(first[2], second[2]), min(first[3], second[3])
    overlap = max(0, right - left) * max(0, bottom - top)
    def area(box):
        return max(0, box[2]-box[0]) * max(0, box[3]-box[1])
    union = area(first) + area(second) - overlap
    return overlap / union if union else 0


def match_regions(expected, observed):
    """Greedy one-to-one pairing by image geometry, independent of transcript."""
    candidates = []
    for i, ref in enumerate(expected):
        for j, out in enumerate(observed):
            score = iou(ref["box"], out["box"])
            if score >= 0.30:
                candidates.append((-score, i, j))
    used = set()
    mapping = {}
    for _, i, j in sorted(candidates):
        if i not in mapping and j not in used:
            mapping[i] = j
            used.add(j)
    return mapping


def localized_readings(lines, output):
    """Read each reference area using only OCR text and geometry, never its label."""
    buckets = [[] for _ in lines]
    extras = []
    for line in output:
        words = line.get("words", [])
        # Word boxes are trustworthy for scoring only when they reconstruct
        # the actual selected output. Otherwise score the intact output line.
        chunks = words if words and " ".join(w["text"] for w in words) == line["text"] else [line]
        for chunk in chunks:
            box = chunk["box"]
            x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            candidates = [(iou(source["box"], box), i) for i, source in enumerate(lines)
                          if source["box"][0] <= x <= source["box"][2]
                          and source["box"][1] <= y <= source["box"][3]]
            token = (nfc(chunk["text"]), line["status"])
            if candidates:
                _, index = max(candidates)
                buckets[index].append(token)
            else:
                extras.append(token)
    return buckets, extras


def evaluate(case, page):
    lines, output = case["lines"], page["lines"]
    reference, result = reading_text(lines), reading_text(output)
    counts = Counter(document_chars=len(reference), document_edits=distance(reference, result),
                     reference_lines=len(lines), output_lines=len(output))
    matches = match_regions(lines, output)
    buckets, extras = localized_readings(lines, output)
    counts["review_lines"] = sum(l["status"] == "review" for l in output)
    counts["single_lines"] = sum(l["status"] == "single" for l in output)
    issues, field_issues = [], []
    for i, line in enumerate(lines):
        expected = nfc(line["text"])
        counts["label_chars"] += len(expected)
        other = output[matches[i]] if i in matches else None
        observed = nfc(other["text"]) if other else ""
        exact = bool(other and observed == expected)
        counts["matched_lines"] += int(other is not None)
        counts["exact_lines"] += int(exact)
        tokens = buckets[i]
        region_text = " ".join(text for text, _ in tokens)
        region_exact = bool(tokens and region_text == expected)
        agreed = bool(tokens and all(status == "agree" for _, status in tokens))
        if "field" in line:
            counts["reference_fields"] += 1
            counts["exact_fields"] += int(region_exact)
            if not region_exact:
                field_issues.append({"field": line["field"], "expected": expected,
                                     "observed": region_text, "agreed": agreed})
        if agreed:
            counts["agreed_regions"] += 1
            counts["agreed_ref_chars"] += len(expected)
            counts["agreed_edits"] += distance(expected, region_text)
            counts["incorrect_agreed_regions"] += int(not region_exact)
        if not exact:
            issues.append({"line": i + 1, "field": line.get("field"),
                           "expected": expected, "observed": observed,
                           "status": other["status"] if other else "missing"})
    for text, status in extras:
        if status == "agree":
            counts["extra_agreed_chunks"] += 1
            counts["agreed_edits"] += len(text)
    claimed = set(matches.values())
    for i, other in enumerate(output):
        if i not in claimed:
            counts["extra_lines"] += 1
            if other["status"] == "agree":
                counts["extra_agreed_lines"] += 1
            issues.append({"line": None, "expected": "", "observed": other["text"],
                           "status": "extra-" + other["status"]})

    tables = case.get("tables", [])
    found = page.get("tables", [])
    table_matches = match_regions(tables, found)
    counts.update(reference_tables=len(tables), found_tables=len(found),
                  extra_tables=len(found) - len(table_matches), matched_tables=len(table_matches))
    for i, target in enumerate(tables):
        rows = target["rows"]
        actual = found[table_matches[i]]["rows"] if i in table_matches else []
        counts["correct_table_shapes"] += int([len(r) for r in rows] == [len(r) for r in actual])
        for r, row in enumerate(rows):
            for c, expected in enumerate(row):
                counts["reference_cells"] += 1
                if r < len(actual) and c < len(actual[r]) and nfc(actual[r][c]) == nfc(expected):
                    counts["exact_cells"] += 1
    return {"id": case["id"], "counts": dict(counts), "engines": page["engines"],
            "warnings": page["warnings"], "rotation": page["rotation"],
            "text_expected": reference, "text_observed": result, "line_differences": issues,
            "field_differences": field_issues}


def summarize(results):
    counts = Counter()
    for entry in results:
        counts.update(entry["counts"])
    def ratio(a, b):
        return counts[a] / counts[b] if counts[b] else None
    return {
        "counts": dict(sorted(counts.items())),
        "character_error_rate": ratio("document_edits", "document_chars"),
        "aligned_agreed_character_error_rate": ratio("agreed_edits", "agreed_ref_chars"),
        "aligned_agreed_character_coverage": ratio("agreed_ref_chars", "label_chars"),
        "exact_line_rate": ratio("exact_lines", "reference_lines"),
        "exact_field_rate": ratio("exact_fields", "reference_fields"),
        "exact_cell_rate": ratio("exact_cells", "reference_cells"),
    }


def run(corpus, second_engine, deskew=True):
    from .layout import analyze_page
    from .recognition import recognize_image

    raw = corpus.read_bytes()
    source_digest = hashlib.sha256(raw)
    results = []
    for case in json.loads(raw)["cases"]:
        print(case["id"], file=sys.stderr, flush=True)
        path = corpus.parent / case["image"]
        source_digest.update(path.read_bytes())
        with Image.open(path) as file:
            image = file.convert("RGB")
        recognized = recognize_image(image, languages="ces+eng", deskew=deskew,
                                     second_engine=second_engine)
        page = analyze_page(image, recognized)
        results.append(evaluate(case, page))
    versions = {"python": platform.python_version(), "platform": platform.platform()}
    for package in ["pillow", "tesserocr", "rapidocr-onnxruntime", "onnxruntime", "opencv-python"]:
        try:
            versions[package] = version(package)
        except PackageNotFoundError:
            pass
    try:
        from tesserocr import tesseract_version
        versions["tesseract"] = tesseract_version().splitlines()[0]
    except (ImportError, OSError):
        pass
    return {"schema": 1, "corpus_sha256": source_digest.hexdigest(),
            "settings": {"languages": "ces+eng", "deskew": deskew,
                         "second_engine_requested": second_engine},
            "runtime": versions, "summary": summarize(results), "cases": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=Path("benchmarks/corpus.json"))
    parser.add_argument("--output", type=Path, help="Save complete UTF-8 JSON with per-case differences.")
    parser.add_argument("--no-deskew", action="store_true", help="Measure the original image only.")
    parser.add_argument("--primary-only", action="store_true", help="Run the same set without the second engine.")
    parser.add_argument("--require-dual", action="store_true",
                        help="Fail if any nonblank page reports fewer than two engines.")
    parser.add_argument("--max-cer", type=float, help="Fail when aggregate CER exceeds this fraction.")
    args = parser.parse_args()
    if args.primary_only and args.require_dual:
        parser.error("--require-dual and --primary-only are mutually exclusive")
    if args.max_cer is not None and not 0 <= args.max_cer <= 1:
        parser.error("--max-cer must be in [0,1]")
    report = run(args.corpus, not args.primary_only, not args.no_deskew)
    if args.output:
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                               encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    if args.require_dual and any(c["counts"]["reference_lines"] and len(c["engines"]) < 2
                                 for c in report["cases"]):
        return 2
    cer = report["summary"]["character_error_rate"]
    return int(args.max_cer is not None and (cer is None or cer > args.max_cer))


if __name__ == "__main__":
    raise SystemExit(main())
