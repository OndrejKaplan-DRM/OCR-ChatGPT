"""Reconcile local OCR observations in the original image's pixel coordinates."""

from __future__ import annotations

import math
import re
import unicodedata
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from datetime import date
from difflib import SequenceMatcher
from statistics import median

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .context import check_context


MIN_CONFIDENCE = 0.75
MAX_TABLE_CELLS = 2500


def _text(value):
    return unicodedata.normalize("NFC", value).strip()


def _union(boxes):
    return [min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes)]


def _overlap(a0, a1, b0, b1):
    return max(0, min(a1, b1) - max(a0, b0))


def _height(box):
    return max(1, box[3] - box[1])


def _confidence(observations):
    scores = [item.get("confidence") for item in observations]
    if not scores or any(s is None or not math.isfinite(s) for s in scores):
        return None
    return min(scores)


def _rule_segments(mask, minimum):
    """Collapse adjacent thin dark runs into (axis, start, end) grid rules."""
    candidates = []
    active = []
    for axis, row in enumerate(mask):
        transitions = np.flatnonzero(np.diff(row, prepend=False, append=False))
        spans = [(int(a), int(b - 1)) for a, b in zip(transitions[::2], transitions[1::2])
                 if b - a >= minimum]
        current = []
        for left, right in spans:
            matches = [r for r in active if abs(left - r[2]) <= 4 and abs(right - r[3]) <= 4]
            if matches:
                r = matches[0]
                active.remove(r)
                current.append((r[0], axis, min(r[2], left), max(r[3], right)))
            else:
                current.append((axis, axis, left, right))
        candidates.extend(active)
        active = current
    candidates.extend(active)
    rules = sorted(((a + b) / 2, left, right) for a, b, left, right in candidates if b - a <= 8)
    axes = [r[0] for r in rules]
    distinct = []
    for i, (axis, left, right) in enumerate(rules):
        # PDF rasterization can break the antialiased edge of a solid rule into
        # several short spans. The intact neighbouring row already represents it.
        first, last = bisect_left(axes, axis - 2), bisect_right(axes, axis + 2)
        covered = any(
            other_left <= left and right <= other_right
            and (other_right - other_left > right - left or j < i)
            for j in range(first, last)
            for _, other_left, other_right in (rules[j],)
        )
        if not covered:
            distinct.append((axis, left, right))
    return distinct


def _grid_tables(image):
    # Bound scan costs independently of scanner DPI, retain original coordinates.
    gray = image.convert("L")
    gray.thumbnail((1400, 1400), Image.Resampling.BOX)
    arr = np.asarray(gray)
    sx, sy = image.width / gray.width, image.height / gray.height
    # Ragged/interrupted rules and borderless material stay visible for review.
    ink = arr < 170
    hs = _rule_segments(ink, max(24, gray.width * .07))
    vs = _rule_segments(ink.T, max(18, gray.height * .027))
    if len(hs) * len(vs) > 160000:
        return [], ["Příliš mnoho linií pro spolehlivé určení tabulek."]
    neighbors = defaultdict(set)
    for i, (y, left, right) in enumerate(hs):
        for j, (x, top, bottom) in enumerate(vs):
            if left - 3 <= x <= right + 3 and top - 3 <= y <= bottom + 3:
                neighbors[i].add(~j)
                neighbors[~j].add(i)
    tables, warnings = [], []
    while neighbors:
        pending = [next(iter(neighbors))]
        group = set()
        while pending:
            key = pending.pop()
            if key not in group:
                group.add(key)
                pending.extend(neighbors.pop(key, ()))
        horizontal = [hs[i] for i in group if i >= 0]
        vertical = [vs[~i] for i in group if i < 0]
        if len(horizontal) < 3 or len(vertical) < 3:
            continue
        xs = sorted(v[0] for v in vertical)
        ys = sorted(h[0] for h in horizontal)
        # All rows and columns must close. A merged cell cannot safely be guessed.
        if (len(xs) - 1) * (len(ys) - 1) > MAX_TABLE_CELLS or (
            min(np.diff(xs)) < 4 or min(np.diff(ys)) < 4
            or any(l > xs[0] + 3 or r < xs[-1] - 3 for _, l, r in horizontal)
            or any(t > ys[0] + 3 or b < ys[-1] - 3 for _, t, b in vertical)
        ):
            warnings.append("Neúplná nebo složitá mřížka vyžaduje kontrolu rozložení.")
            continue
        xs = [round(x * sx) for x in xs]
        ys = [round(y * sy) for y in ys]
        cells = [[{"box": [l, t, r, b], "text": "", "line_ids": []}
                  for l, r in zip(xs, xs[1:])] for t, b in zip(ys, ys[1:])]
        tables.append({"box": [xs[0], ys[0], xs[-1], ys[-1]],
                       "x_edges": xs, "y_edges": ys, "cells": cells})
    if len(tables) > 15:
        warnings.append("Neobvykle vysoký počet tabulek. Zkontrolujte rozdělení stránky.")
    return sorted(tables, key=lambda t: (t["box"][1], t["box"][0])), warnings


def _cell_at(box, tables):
    x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    for i, table in enumerate(tables):
        xs, ys = table["x_edges"], table["y_edges"]
        if xs[0] <= x < xs[-1] and ys[0] <= y < ys[-1]:
            col, row = bisect_right(xs, x) - 1, bisect_right(ys, y) - 1
            if (xs[col] - 3 <= box[0] and box[2] <= xs[col + 1] + 3
                    and ys[row] - 3 <= box[1] and box[3] <= ys[row + 1] + 3):
                return i, row, col
    return None


def _word_gutters(items):
    # Repeated wide gaps ending at a common tab stop are evidence for columns.
    # Require two different baselines, so expanded/justified word spacing alone
    # cannot split a line into independent observations.
    stops = []
    for item in items:
        words = item.get("words", [])
        heights = [_height(w["box"]) for w in words]
        h = median(heights) if heights else 0
        for a, b in zip(words, words[1:]):
            if b["box"][0] - a["box"][2] >= max(12, 2.4 * h):
                stops.append((b["box"][0], (a["box"][1] + a["box"][3]) / 2, h))
    stops.sort()
    positions = [s[0] for s in stops]
    repeated = set()
    for x, y, h in stops:
        lo, hi = bisect_left(positions, x - h), bisect_right(positions, x + h)
        if any(abs(other_y - y) > h for _, other_y, _ in stops[lo:hi]):
            repeated.add(x)
    return repeated


def _observations(items, tables):
    observations = []
    gutters = _word_gutters(items)
    for item in items:
        if not _text(item["text"]):
            continue
        words = item.get("words", [])
        groups = defaultdict(list)
        for word in words:
            groups[_cell_at(word["box"], tables)].append(word)
        partitions = []
        if len(groups) > 1 and None not in groups:
            partitions = list(groups.values())
        elif words:
            parts = [words[0]]
            for a, b in zip(words, words[1:]):
                if (b["box"][0] in gutters
                        and b["box"][0] - a["box"][2] >= 2.4 * min(_height(a["box"]), _height(b["box"]))):
                    partitions.append(parts)
                    parts = []
                parts.append(b)
            partitions.append(parts)
        if len(partitions) > 1:
            for parts in partitions:
                observations.append({"text": _text(" ".join(w["text"] for w in parts)),
                                     "box": _union([w["box"] for w in parts]),
                                     "confidence": _confidence(parts), "words": parts})
        else:
            observations.append({**item, "text": _text(item["text"])})
    return observations


def _pair_score(a, b):
    # RapidOCR can return several fragments of one Tesseract line.
    aw, bw = max(1, a[2] - a[0]), max(1, b[2] - b[0])
    ah, bh = _height(a), _height(b)
    x = _overlap(a[0], a[2], b[0], b[2])
    y = _overlap(a[1], a[3], b[1], b[3])
    if (y < .55 * min(ah, bh) or x < .55 * min(aw, bw)
            or abs((a[1] + a[3]) - (b[1] + b[3])) > 1.15 * max(ah, bh)):
        return 0
    return x * y / (aw * ah + bw * bh - x * y)


def _make_line(observation, peers, engine_count, ambiguous=False, secondary_only=False):
    text = observation["text"]
    peers = sorted(peers, key=lambda p: p["box"][0])
    alternative = " ".join(p["text"] for p in peers) if peers else None
    reasons = []
    if ambiguous:
        reasons.append("Metody rozdělily oblast na různé řádky nebo buňky.")
    if alternative is None and engine_count >= 2:
        reasons.append("Oblast přečetla pouze jedna ze dvou metod.")
    if alternative is not None and alternative != text:
        reasons.append("Přepisy se liší.")
        if len(text) != len(alternative):
            reasons.append("Počty znaků na řádku se liší.")
    confidence = _confidence([observation])
    alt_confidence = _confidence(peers)
    if confidence is None or confidence < MIN_CONFIDENCE or (
        peers and (alt_confidence is None or alt_confidence < MIN_CONFIDENCE)
    ):
        reasons.append("Nízká nebo neznámá jistota OCR.")
    if any(ch == "\ufffd" or unicodedata.category(ch) in {"Cc", "Co", "Cs"}
           for ch in text + (alternative or "")):
        reasons.append("Přepis obsahuje řídicí, soukromý nebo náhradní znak.")
    status = "review" if reasons else "agree" if peers else "single"
    differences = []
    if alternative is not None and text != alternative and max(len(text), len(alternative)) <= 4000:
        differences = [
            {"op": tag, "start": i, "end": j, "alternative_start": k, "alternative_end": l}
            for tag, i, j, k, l in SequenceMatcher(None, text, alternative).get_opcodes()
            if tag != "equal"
        ]
    return {"text": text, "box": observation["box"], "words": observation.get("words", []),
            "confidence": confidence, "alternative_confidence": alt_confidence,
            "alternative": alternative, "status": status, "reasons": reasons,
            "char_count": len(text), "alternative_count": len(alternative) if peers else None,
            "differences": differences, "source": "secondary" if secondary_only else "primary"}


def _reconcile(primary, secondary, engine_count):
    matches = defaultdict(list)
    ambiguous, unpaired = set(), []
    # Spatial bins avoid comparing every receipt line to every other line.
    bins = defaultdict(list)
    size = max(8, round(median([_height(p["box"]) for p in primary] or [16])))
    for i, p in enumerate(primary):
        for bucket in range(int(p["box"][1]) // size, int(p["box"][3]) // size + 1):
            bins[bucket].append(i)
    for s in secondary:
        candidates = set()
        for bucket in range(int(s["box"][1]) // size, int(s["box"][3]) // size + 1):
            candidates.update(bins[bucket])
        scores = sorted(((value, i) for i in candidates
                         if (value := _pair_score(primary[i]["box"], s["box"])) > 0),
                        reverse=True)
        if not scores:
            unpaired.append(s)
            continue
        # A secondary line spanning several source lines cannot verify any of them.
        relevant = [i for value, i in scores if value >= .4 * scores[0][0]]
        if len(relevant) > 1:
            ambiguous.update(relevant)
        for i in relevant:
            matches[i].append(s)
    lines = [_make_line(p, matches[i], engine_count, i in ambiguous)
             for i, p in enumerate(primary)]
    lines.extend(_make_line(s, [], engine_count, secondary_only=True) for s in unpaired)
    return lines


def _separators(items, axis):
    intervals = sorted((i["box"][axis], i["box"][axis + 2]) for i in items)
    end = intervals[0][1]
    result = []
    for start, stop in intervals[1:]:
        if start > end:
            result.append((start - end, (start + end) / 2))
        end = max(end, stop)
    return sorted(result, reverse=True)


def _form_order(left, right, height):
    """Distinguish aligned field/value pairs from two independent prose columns."""
    if len(right) < 2 or any(i["type"] != "line" for i in [*left, *right]):
        return None
    numeric = lambda item: any(c.isdigit() for c in item["line"]["text"])
    if sum(map(numeric, right)) < .65 * len(right) or sum(map(numeric, left)) > .3 * len(left):
        return None
    center = lambda i: (i["box"][1] + i["box"][3]) / 2
    labels = sorted(left, key=center)
    ys = [center(i) for i in labels]
    pairs = {}
    for value in right:
        y = center(value)
        pos = bisect_left(ys, y)
        index = min((i for i in (pos - 1, pos) if 0 <= i < len(ys)), key=lambda i: abs(ys[i] - y))
        if abs(ys[index] - y) > height or index in pairs:
            return None
        pairs[index] = value
    ordered = []
    for index, label in enumerate(labels):
        ordered.append(label)
        if index in pairs:
            ordered.append(pairs[index])
    return ordered


def _ordered(items, line_height, depth=0):
    """Column-major recursive whitespace cuts, with spanning headings isolated."""
    visual = sorted(items, key=lambda i: (i["box"][1], i["box"][0]))
    if len(items) < 2 or depth > 30:
        return visual
    for gap, cut in _separators(items, 0):
        if gap < 1.3 * line_height:
            break
        left = [i for i in items if i["box"][2] <= cut]
        right = [i for i in items if i["box"][0] >= cut]
        a, b = _union([i["box"] for i in left]), _union([i["box"] for i in right])
        if _overlap(a[1], a[3], b[1], b[3]) >= .5 * line_height:
            form = _form_order(left, right, line_height)
            if form is not None:
                return form
            return _ordered(left, line_height, depth + 1) + _ordered(right, line_height, depth + 1)
    # Isolate single full-width section headings before cutting a lower column band.
    bounds = _union([i["box"] for i in items])
    has_parallel = any(a["box"][3] > b["box"][1] + .3 * line_height
                       and (a["box"][2] < b["box"][0] or b["box"][2] < a["box"][0])
                       for a, b in zip(visual, visual[1:]))
    if has_parallel:
        wide = [i for i in visual if i["box"][2] - i["box"][0] > .7 * (bounds[2] - bounds[0])]
        for item in wide:
            top = [i for i in visual if i["box"][3] <= item["box"][1]]
            bottom = [i for i in visual if i["box"][1] >= item["box"][3]]
            if len(top) + len(bottom) + 1 == len(visual):
                return (_ordered(top, line_height, depth + 1) + [item]
                        + _ordered(bottom, line_height, depth + 1))
        gaps = _separators(items, 1)
        if gaps and gaps[0][0] >= .6 * line_height:
            cut = gaps[0][1]
            return (_ordered([i for i in visual if i["box"][3] <= cut], line_height, depth + 1)
                    + _ordered([i for i in visual if i["box"][1] >= cut], line_height, depth + 1))
    return visual


def _continues(previous, current, height):
    a, b = previous["box"], current["box"]
    # A reset to the top of the next column or a paragraph indent starts a block.
    return (b[1] >= a[1] + .55 * height and b[1] - a[3] <= .9 * height
            and abs(b[0] - a[0]) <= 1.25 * height
            and max(_height(a), _height(b)) <= min(_height(a), _height(b)) * 1.55)


def _field_issue(label, value):
    """Only apply structural checks when a Czech form explicitly labels the field."""
    if label.casefold() == "ičo":
        if not re.fullmatch(r"[0-9]{8}", value):
            return "Pole IČO nemá osm číslic."
        check = (11 - sum(int(n) * w for n, w in zip(value[:7], range(8, 1, -1))) % 11) % 10
        if check != int(value[-1]):
            return "Kontrolní číslice IČO nevychází."
    if label.casefold() == "iban":
        number = "".join(value.upper().split())
        if not re.fullmatch(r"[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}", number):
            return "Formát čísla IBAN je neplatný."
        if number[:2] in {"CZ", "SK"} and len(number) != 24:
            return "Délka českého nebo slovenského čísla IBAN nesouhlasí."
        rotated = number[4:] + number[:4]
        decimal = "".join(c if c.isdigit() else str(ord(c) - ord("A") + 10) for c in rotated)
        if int(decimal) % 97 != 1:
            return "Kontrolní součet IBAN nevychází."
    if label.casefold().startswith("datum"):
        match = re.fullmatch(r"([0-9]{1,2})\.\s*([0-9]{1,2})\.\s*([0-9]{4})", value)
        if match:
            day, month, year = map(int, match.groups())
            try:
                date(year, month, day)
            except ValueError:
                return "Datum v tomto kalendáři neexistuje."
    return None


_FIELD = re.compile(r"(IČO|IBAN|Datum(?: vystavení| splatnosti| narození)?)\b\s*:?\s*(.*)", re.I)


def _check_fields(lines):
    for i, line in enumerate(lines):
        match = _FIELD.fullmatch(line["text"])
        if not match:
            continue
        label, value = match.groups()
        target = line
        if not value:
            if i + 1 == len(lines):
                continue
            target = lines[i + 1]
            a, b = line["box"], target["box"]
            if b[0] < a[2] or _overlap(a[1], a[3], b[1], b[3]) < .4 * min(_height(a), _height(b)):
                continue
            value = target["text"]
        issue = _field_issue(label, value)
        if issue:
            target["reasons"].append(issue)
            target["status"] = "review"


def _remaining_regions(image, lines, tables):
    """Flag untranscribed ink, including possible seals and signatures, without labeling it."""
    page = image.convert("L")
    page.thumbnail((360, 360), Image.Resampling.BOX)
    sx, sy = page.width / image.width, page.height / image.height
    draw = ImageDraw.Draw(page)
    for line in lines:
        x0, y0, x1, y1 = line["box"]
        draw.rectangle((x0 * sx - 1, y0 * sy - 1, x1 * sx + 1, y1 * sy + 1), fill=255)
    for table in tables:
        x0, y0, x1, y1 = table["box"]
        for x in table["x_edges"]:
            draw.line((x * sx, y0 * sy, x * sx, y1 * sy), fill=255, width=3)
        for y in table["y_edges"]:
            draw.line((x0 * sx, y * sy, x1 * sx, y * sy), fill=255, width=3)
    dark = page.point(lambda p: 255 if p < 183 else 0)
    mask = np.array(dark.filter(ImageFilter.MaxFilter(5)), dtype=bool)
    regions = []
    for row, col in zip(*np.nonzero(mask)):
        if not mask[row, col]:
            continue
        mask[row, col] = False
        pending = [(row, col)]
        x0 = x1 = col
        y0 = y1 = row
        while pending:
            y, x = pending.pop()
            x0, x1 = min(x0, x), max(x1, x)
            y0, y1 = min(y0, y), max(y1, y)
            for yy, xx in ((y + 1, x), (y - 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= yy < mask.shape[0] and 0 <= xx < mask.shape[1] and mask[yy, xx]:
                    mask[yy, xx] = False
                    pending.append((yy, xx))
        if (x1 - x0 >= max(10, page.width * .035) and y1 - y0 >= 6
                and (x1 - x0) * (y1 - y0) > max(100, page.width * page.height * .0009)):
            regions.append({"box": [int(x0 / sx), int(y0 / sy),
                                    min(image.width, math.ceil((x1 + 1) / sx)),
                                    min(image.height, math.ceil((y1 + 1) / sy))],
                            "type": "untranscribed"})
    return regions


def analyze_page(image, recognition):
    """Build comparison lines, row-major table cells and reading-order blocks."""
    tables, issues = _grid_tables(image)
    primary = _observations(recognition["primary"], tables)
    secondary = _observations(recognition["secondary"], tables)
    lines = _reconcile(primary, secondary, len(recognition["engines"]))
    height = median([_height(l["box"]) for l in lines] or [12])
    cell_lines = defaultdict(list)
    flow = []
    for line in lines:
        cell = _cell_at(line["box"], tables)
        if cell is None:
            flow.append({"type": "line", "box": line["box"], "line": line})
        else:
            cell_lines[cell].append(line)
    flow.extend({"type": "table", "box": table["box"], "table_index": i}
                for i, table in enumerate(tables))
    ordered_lines, blocks = [], []

    def register(line):
        line["id"] = f"L{len(ordered_lines) + 1}"
        ordered_lines.append(line)
        return line["id"]

    for item in _ordered(flow, height):
        if item["type"] == "table":
            idx = item["table_index"]
            table = tables[idx]
            for r, row in enumerate(table["cells"]):
                for c, cell in enumerate(row):
                    contents = sorted(cell_lines[idx, r, c], key=lambda l: (l["box"][1], l["box"][0]))
                    cell["line_ids"] = [register(l) for l in contents]
                    cell["text"] = " ".join(l["text"] for l in contents)
            table["rows"] = [[c["text"] for c in r] for r in table["cells"]]
            blocks.append(item)
        else:
            line = item["line"]
            if blocks and blocks[-1]["type"] == "paragraph" and _continues(ordered_lines[-1], line, height):
                block = blocks[-1]
                block["text"] += " " + line["text"]
                block["line_ids"].append(register(line))
                block["box"] = _union([block["box"], line["box"]])
            else:
                blocks.append({"type": "paragraph", "text": line["text"], "box": line["box"],
                               "line_ids": [register(line)]})

    _check_fields(ordered_lines)
    regions = _remaining_regions(image, lines, tables)
    if regions:
        issues.append("Zdroj obsahuje obrazové oblasti bez přepisu. Mohou obsahovat text, podpis nebo razítko.")
    check_context(lines)
    suspicious = Counter(l["status"] for l in lines)
    return {"width": image.width, "height": image.height, "engines": recognition["engines"],
            "warnings": list(dict.fromkeys([*recognition.get("warnings", []), *issues])),
            "rotation": recognition.get("rotation", 0), "lines": ordered_lines, "tables": tables,
            "blocks": blocks, "regions": regions, "status_counts": dict(suspicious)}
