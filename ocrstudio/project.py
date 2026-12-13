"""Portable, explicit, data-only checkpoints. Never extract paths or load Python objects."""
from __future__ import annotations

import hashlib
import io
import json
import math
import re
from zipfile import ZIP_DEFLATED, ZipFile

from .documents import DocumentError, MAX_FILE, MAX_PAGES, Source
from .pdf import compose_pdf

MAX_PROJECT = 160 * 1024**2
MAX_METADATA = 64 * 1024**2
FORMAT = "ocrstudio-1"
ERROR = "Projekt je poškozený nebo má nepodporovaný formát."


def _require(ok):
    if not ok:
        raise DocumentError(ERROR)


def _index(n, size):
    _require(type(n) is int and 0 <= n < size)
    return n


def _box(record):
    for key in ("box", "layout_box"):
        if key == "layout_box" and key not in record:
            continue
        coords = record[key]
        _require(isinstance(coords, list) and len(coords) == 4 and all(
            type(n) in (float, int) and math.isfinite(n) and 0 <= n <= 20000 for n in coords
        ))


def _check_line(line, key):
    _box(line)
    _require(line["id"] == key and isinstance(line["text"], str))
    _require(line["status"] in ("review", "agree", "single", "native", "approved"))
    _require(line["risk"] in ("high", "medium", "low", "native"))
    _require(isinstance(line["reasons"], list) and all(isinstance(s, str) for s in line["reasons"]))
    for field in ("prefix", "alternative", "suggestion"):
        if line.get(field) is not None:
            _require(isinstance(line[field], str))
    for field in ("words", "local_readings", "fragments", "differences"):
        _require(isinstance(line.get(field, []), list))
        for item in line.get(field, []):
            _require(isinstance(item, dict))
            if field == "words":
                _box(item)
            if field != "differences":
                _require(isinstance(item["text"], str))


def _check_page(page, info):
    if page is None:
        return
    _require((page["width"], page["height"]) == (info.width, info.height))
    _require(type(page["rotation"]) in (int, float) and abs(page["rotation"]) <= 360)
    _require(isinstance(page["engines"], list) and all(isinstance(s, str) for s in page["engines"]))
    _require(isinstance(page["warnings"], list) and all(isinstance(s, str) for s in page["warnings"]))
    for field in ("lines", "tables", "blocks", "regions"):
        _require(isinstance(page[field], list))
    if "layout_width" in page or "layout_height" in page:
        _require(_index(page["layout_width"], 20001) and _index(page["layout_height"], 20001))
    if "sheet_offset" in page:
        _index(page["sheet_offset"], 50000)
    if "sheet_name" in page:
        _require(isinstance(page["sheet_name"], str) and 0 < len(page["sheet_name"]) <= 255)
        _require(not re.search(r"[\\/*?:\[\]]", page["sheet_name"]))
    line_ids = set()
    for line in page["lines"]:
        key = line["id"]
        _require(re.fullmatch(r"[A-Za-z0-9_-]{1,60}", key) and key not in line_ids)
        line_ids.add(key)
        _check_line(line, key)
        if "original" in line:
            _check_line(line["original"], key)
            _require("original" not in line["original"])
    for region in page["regions"]:
        _box(region)
    references, tables = [], []
    for block in page["blocks"]:
        _box(block)
        if block["type"] == "paragraph":
            _require(isinstance(block["line_ids"], list) and isinstance(block["text"], str))
            references.extend(block["line_ids"])
        else:
            _require(block["type"] == "table")
            tables.append(_index(block["table_index"], len(page["tables"])))
    _require(sorted(tables) == list(range(len(page["tables"]))))
    for table in page["tables"]:
        _box(table)
        columns = len(table["x_edges"])-1
        rows = len(table["y_edges"])-1
        _require(0 < rows <= 50000 and 0 < columns <= 256 and rows * columns <= 50000)
        _require(len(table["cells"]) == rows)
        for edges in (table["x_edges"], table["y_edges"]):
            _require(all(type(x) is int and 0 <= x <= 20000 for x in edges))
            _require(all(x < y for x, y in zip(edges, edges[1:])))
        for row in table["cells"]:
            _require(len(row) == columns)
            for cell in row:
                _box(cell)
                _require(isinstance(cell["text"], str) and isinstance(cell["line_ids"], list))
                _require(isinstance(cell.get("source_text", ""), str))
                references.extend(cell["line_ids"])
        table["rows"] = [[c["text"] for c in row] for row in table["cells"]]
        covered = set()
        for r, c, bottom, right in table.get("merges", []):
            _require(_index(r, rows) <= _index(bottom, rows) and _index(c, columns) <= _index(right, columns))
            for i in range(r, bottom+1):
                for j in range(c, right+1):
                    _require((i, j) not in covered)
                    covered.add((i, j))
                    _require((i, j) == (r, c) or not table["cells"][i][j]["text"])
    _require(len(references) == len(line_ids) and set(references) == line_ids)


def _draft_page(spec, page_count):
    """Whitelist the fields that can later reach the page editor or a PDF annotation."""
    index = _index(spec["index"], page_count)
    angle = spec["rotation"]
    _require(type(angle) is int and angle in (0, 90, 180, 270))
    raw = spec["marks"]
    _require(isinstance(raw, list) and len(raw) <= 1000)
    marks = []
    for mark in raw:
        if mark["kind"] == "comment":
            _require(isinstance(mark["text"], str) and 0 < len(mark["text"].strip()) <= 4000)
            points = [mark["at"]]
            marks.append(dict(kind="comment", at=mark["at"], text=mark["text"]))
        else:
            points = mark["points"]
            _require(mark["kind"] == "highlight" and isinstance(points, list) and 4 <= len(points) <= 128)
            marks.append(dict(kind="highlight", points=points))
        for pt in points:
            _require(isinstance(pt, list) and len(pt) == 2 and all(
                type(n) in (int, float) and 0 <= n <= 1 for n in pt))
    return dict(index=index, rotation=angle, marks=marks)


def save_project(doc, body, lookup):
    with doc.lock:
        if body.get("revision") != doc.revision:
            raise DocumentError("Přepis se mezitím změnil. Zopakujte uložení.")
        payload = dict(format=FORMAT, name=doc.name, results=list(doc.results),
                       page=_index(body.get("page", 0), len(doc.results)))
    # For Office keep the exact generated page images (PDF) and extracted native
    # structures, so pagination cannot change with the next font or library update.
    blobs = {"source.bin": doc.source.data}
    draft = body.get("draft")
    if draft:
        _require(isinstance(draft["pages"], list) and 1 <= len(draft["pages"]) <= MAX_PAGES)
        pages, inserted = [], {}
        for spec in draft["pages"]:
            source = lookup(spec["id"])
            entry = _draft_page(spec, len(source.results))
            if source.id != doc.id:
                # Carry only inserted pages. Do not copy entire unrelated documents.
                key = (source.id, entry["index"])
                entry.update(index=inserted.setdefault(key, len(inserted)), extra=True)
            pages.append(entry)
        payload["draft"] = dict(index=_index(draft["index"], len(pages)), pages=pages)
        if inserted:
            blobs["inserted.pdf"] = compose_pdf([dict(id=key, index=i) for key, i in inserted], lookup)
    payload["sha256"] = {name: hashlib.sha256(data).hexdigest() for name, data in blobs.items()}
    encoded = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    if len(encoded) > MAX_METADATA or any(len(b) > MAX_FILE for b in blobs.values()):
        raise DocumentError("Projekt je příliš velký. Rozdělte sestavu na menší dokumenty.")
    out = io.BytesIO()
    with ZipFile(out, "w", compression=ZIP_DEFLATED, compresslevel=4) as archive:
        archive.writestr("studio.json", encoded)
        for name, blob in blobs.items():
            archive.writestr(name, blob)
    if out.tell() > MAX_PROJECT:
        raise DocumentError("Projekt přesahuje 160 MiB. Rozdělte sestavu na menší dokumenty.")
    return out.getvalue()


def _open(data):
    from .service import Session
    _require(0 < len(data) <= MAX_PROJECT)
    with ZipFile(io.BytesIO(data)) as archive:
        names = archive.namelist()
        _require(len(set(names)) == len(names) and set(names) <= {"source.bin", "studio.json", "inserted.pdf"})
        for info in archive.infolist():
            _require(0 < info.file_size <= (MAX_METADATA if info.filename == "studio.json" else MAX_FILE))
        meta = json.loads(archive.read("studio.json"))
        _require(meta["format"] == FORMAT and isinstance(meta["name"], str))
        _require(set(meta["sha256"]) == set(names) - {"studio.json"})
        docs = []
        for name in ("source.bin", "inserted.pdf"):
            if name == "inserted.pdf" and name not in names:
                continue
            raw = archive.read(name)
            _require(hashlib.sha256(raw).hexdigest() == meta["sha256"][name])
            _require(not raw.startswith(b"PK\x03\x04"))
            docs.append(Session(meta["name"][:240] if not docs else "Vložené strany.pdf", Source(raw)))
    root = docs[0]
    _require(isinstance(meta["results"], list) and len(meta["results"]) == len(root.results))
    for page, info in zip(meta["results"], root.source.pages, strict=True):
        _check_page(page, info)
    root.results = meta["results"]
    restored = dict(page=_index(meta["page"], len(root.results)))
    if "draft" in meta:
        draft = meta["draft"]
        _require(isinstance(draft["pages"], list) and 1 <= len(draft["pages"]) <= MAX_PAGES)
        manifest = []
        for item in draft["pages"]:
            owner = docs[1 if item.get("extra") else 0]
            manifest.append(dict(id=owner.id, **_draft_page(item, len(owner.results))))
        restored["draft"] = dict(index=_index(draft["index"], len(manifest)), pages=manifest)
    return docs, restored


def open_project(data):
    try:
        return _open(data)
    except DocumentError:
        raise
    except Exception as exc:
        raise DocumentError(ERROR) from exc
