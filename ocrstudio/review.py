"""Resolve candidates and apply a complete, validated edit batch to immutable OCR evidence."""

from collections import Counter
from copy import deepcopy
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


def _refresh(page):
    by_id = {line["id"]: line for line in page["lines"]}
    page["status_counts"] = dict(Counter(line["status"] for line in by_id.values()))
    for block in page["blocks"]:
        if block["type"] == "paragraph":
            block["text"] = " ".join(by_id[key]["text"] for key in block["line_ids"])
    for table in page["tables"]:
        for row in table["cells"]:
            for cell in row:
                lines = [by_id[key] for key in cell["line_ids"]]
                if cell.get("native"):
                    cell.setdefault("source_text", cell["text"])
                if not cell.get("native") or any("original" in l for l in lines):
                    cell["text"] = " ".join(l["text"] for l in lines)
                else:
                    cell["text"] = cell["source_text"]
        table["rows"] = [[c["text"] for c in row] for row in table["cells"]]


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
        if not isinstance(key, str) or key not in lookups[index] or (index, key) in seen:
            raise DocumentError("Neplatný nebo opakovaný řádek opravy.")
        seen.add((index, key))
        line = lookups[index][key]
        if change.get("reset"):
            if "original" in line:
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
            line["reasons"] = [*line["original"]["reasons"], "Po nahrazení zkontrolujte celý řádek."]
        else:
            line.update(status="approved", risk="low", reasons=[])
    for index in lookups:
        _refresh(updated[index])
    return updated
