"""Resolve candidates and apply a complete, validated edit batch to immutable OCR evidence."""

from collections import Counter
from copy import deepcopy
import math
import re
import unicodedata

from .documents import DocumentError


def assess(line):
    if line["status"] in ("approved", "agree", "native"):
        line["risk"] = "native" if line["status"] == "native" else "low"
    else:
        text = line["text"]
        alt = line.get("alternative")
        sensitive = re.findall(r"[0-9]+", text) != re.findall(r"[0-9]+", alt or "")
        uncertain = line.get("confidence") is None or line["confidence"] < .65
        line["risk"] = "high" if sensitive or uncertain or line.get("context_checks") else "medium"
    # Scores from different models are not calibrated against one another.
    # Only prefer the second automatically as a *proposal* with a large gap.
    candidate = line["text"]
    if line.get("alternative") and (line.get("alternative_confidence") or 0) >= .9 and (
        (line.get("confidence") or 0) < .7
    ):
        candidate = line["alternative"]
    if line.get("local_candidate"):
        candidate = line["local_candidate"]
    if line.get("context_checks"):
        candidate = re.sub(r"(?<![\w/])[-‐‑‒–—](?=\s*\d)", "−", candidate)
    line["suggestion"] = candidate


def table_cell(page, address):
    if not isinstance(address, list) or len(address) != 3 or not all(type(i) is int and i >= 0 for i in address):
        raise DocumentError("Neplatná adresa buňky.")
    t, r, c = address
    try:
        table = page["tables"][t]
        cell = table["cells"][r][c]
    except IndexError as exc:
        raise DocumentError("Buňka na stránce neexistuje.") from exc
    for top, left, bottom, right in table.get("merges", []):
        if top <= r <= bottom and left <= c <= right and (r, c) != (top, left):
            raise DocumentError("Upravte první buňku sloučené oblasti.")
    return cell


def _insert_empty(page, address):
    cell = table_cell(page, address)
    if cell["line_ids"] or cell["text"]:
        raise DocumentError("Buňka již má text. Otevřete původní řádek.")
    key = "C%d_%d_%d" % tuple(address)
    x, y, right, bottom = cell.get("layout_box", cell["box"])
    h = max(1, min(48, int((bottom-y)*.60)))
    pad = min(6, max(0, (right-x)//10))
    top = (bottom+y-h)//2
    line = dict(id=key, text="", status="review", risk="medium", source="manual",
                box=cell["box"], layout_box=[x+pad, top, right-pad, top+h],
                char_count=0, reasons=[], words=[], alternative=None, differences=[],
                confidence=None, empty_cell=address)
    page["lines"].append(line)
    cell["line_ids"] = [key]
    return line


def area_target(page, box):
    """Map a manually selected source rectangle into the deskewed reference frame."""
    if not (isinstance(box, list) and len(box) == 4 and all(type(n) is int for n in box)
            and 0 <= box[0] < box[2] <= page["width"] and 0 <= box[1] < box[3] <= page["height"]
            and min(box[2]-box[0], box[3]-box[1]) >= 4):
        raise DocumentError("Vyberte větší výřez uvnitř stránky.")
    if not page.get("rotation") or not page.get("layout_height"):
        return dict(box=box)
    angle = math.radians(page["rotation"])
    a, b = math.cos(angle), math.sin(angle)
    width, height = page["layout_width"], page["layout_height"]
    points = [(x - page["width"]/2, y - page["height"]/2) for x in box[::2] for y in box[1::2]]
    xs = [round(a*x+b*y+width/2) for x, y in points]
    ys = [round(a*y-b*x+height/2) for x, y in points]
    return dict(box=box, layout_box=[max(0, min(xs)), max(0, min(ys)), min(width, max(xs)), min(height, max(ys))])


def _insert_area(page, change, lookup):
    target = area_target(page, change["area"])
    at = change.get("position")
    if type(at) is not int or not 0 <= at <= len(page["blocks"]):
        raise DocumentError("Vyberte místo pro vložení odstavce.")
    x, y, right, bottom = target.get("layout_box", target["box"])
    for table in page["tables"]:
        a, b, c, d = table.get("layout_box", table["box"])
        if a <= (x+right)/2 < c and b <= (y+bottom)/2 < d:
            raise DocumentError("Místo je uvnitř tabulky. Otevřete kartu Tabulky a upravte příslušnou buňku.")
    key = next(f"M{i}" for i in range(1, len(lookup)+2) if f"M{i}" not in lookup)
    line = dict(id=key, text="", status="review", risk="medium", source="manual",
                char_count=0, reasons=[], words=[], alternative=None, differences=[],
                confidence=None, manual_area=True, **target)
    page["blocks"].insert(at, dict(type="paragraph", text="", line_ids=[key], **target))
    page["lines"].append(line)
    return line


def _native_text(cell, lines):
    """Keep hard returns, tabs and soft-wrapped IDs while editing another part."""
    source = cell.setdefault("source_text", cell["text"])
    if not any("original" in line for line in lines):
        return source
    parts = []
    start = 0
    for line in lines:
        before = line.get("original", line)["text"]
        at = source.find(before, start)
        if at < 0:
            return " ".join(l["text"] for l in lines)
        parts.extend((source[start:at], line["text"]))
        start = at+len(before)
    return "".join(parts) + source[start:]


def _refresh(page):
    by_id = {line["id"]: line for line in page["lines"]}
    page["status_counts"] = dict(Counter(line["status"] for line in by_id.values()))
    for block in page["blocks"]:
        if block["type"] == "paragraph":
            block["text"] = "".join(by_id[key].get("prefix", " " if i else "") + by_id[key]["text"]
                                    for i, key in enumerate(block["line_ids"]))
    for table in page["tables"]:
        for row in table["cells"]:
            for cell in row:
                lines = [by_id[key] for key in cell["line_ids"]]
                cell["text"] = (_native_text(cell, lines) if cell.get("native")
                                else " ".join(l["text"] for l in lines))
        table["rows"] = [[c["text"] for c in row] for row in table["cells"]]
    order = []
    for block in page["blocks"]:
        if block["type"] == "paragraph":
            order.extend(block["line_ids"])
        else:
            for row in page["tables"][block["table_index"]]["cells"]:
                for cell in row:
                    order.extend(cell["line_ids"])
    if len(order) == len(by_id) and set(order) == by_id.keys():
        page["lines"] = [by_id[key] for key in order]


def edit_pages(pages, changes):
    if not isinstance(changes, list) or not 1 <= len(changes) <= 50000:
        raise DocumentError("Vyberte jeden nebo více řádků k opravě.")
    updated = list(pages)
    lookups = {}
    seen = set()
    for change in changes:
        if not isinstance(change, dict):
            raise DocumentError("Neplatná oprava.")
        index, key = change.get("page"), change.get("line")
        if type(index) is not int or not 0 <= index < len(pages) or pages[index] is None:
            raise DocumentError("Opravovaná strana není dostupná.")
        if index not in lookups:
            updated[index] = deepcopy(pages[index])
            lookups[index] = {l["id"]: l for l in updated[index]["lines"]}
        if "cell" in change or "area" in change:
            if (key is not None or change.get("reset") or not str(change.get("text", "")).strip()
                    or ("cell" in change and "area" in change)):
                raise DocumentError("Zadejte chybějící text pro jednu oblast.")
            inserted = (_insert_empty(updated[index], change["cell"]) if "cell" in change
                        else _insert_area(updated[index], change, lookups[index]))
            key = inserted["id"]
            if key in lookups[index]:
                raise DocumentError("Řádek již existuje.")
            lookups[index][key] = inserted
        if not isinstance(key, str) or key not in lookups[index] or (index, key) in seen:
            raise DocumentError("Neplatný nebo opakovaný řádek opravy.")
        seen.add((index, key))
        line = lookups[index][key]
        if change.get("reset"):
            if "empty_cell" in line or line.get("manual_area"):
                if "empty_cell" in line:
                    table_cell(updated[index], line["empty_cell"])["line_ids"] = []
                else:
                    updated[index]["blocks"] = [b for b in updated[index]["blocks"] if b.get("line_ids") != [key]]
                updated[index]["lines"].remove(line)
                del lookups[index][key]
            elif "original" in line:
                original = line["original"]
                line.clear()
                line.update(original)
            continue
        value = change.get("text")
        if not isinstance(value, str) or len(value) > 16000 or any(
            unicodedata.category(c) in {"Cc", "Cs"} and c != "\t" for c in value
        ):
            raise DocumentError("Zadejte jeden řádek do 16 000 znaků bez řídicích znaků.")
        value = unicodedata.normalize("NFC", value)
        if "original" not in line:
            line["original"] = dict(line)
        line.update(text=value, char_count=len(value), suggestion=value)
        if change.get("replace"):
            # A single search hit says nothing about other glyphs on this line.
            line.update(status="review", risk="high" if line.get("risk") == "high" else "medium")
            line["reasons"] = [*line["original"]["reasons"], "Po úpravě zkontrolujte celý řádek."]
        else:
            line.update(status="approved", risk="low", reasons=[])
    for index in lookups:
        _refresh(updated[index])
    return updated
