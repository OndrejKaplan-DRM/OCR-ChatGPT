"""Single-user loopback HTTP application. Document contents live in process memory."""

from __future__ import annotations

import io
import json
import logging
import mimetypes
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

from .documents import MAX_FILE, DocumentError, Source

ROOT = Path(__file__).resolve().parent
LOG = logging.getLogger("ocrstudio")
ENGINE_SLOT = threading.BoundedSemaphore(1)
EXPORT_TYPES = {
    "txt": "text/plain; charset=utf-8",
    "json": "application/json",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


class RequestError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


@dataclass
class Session:
    name: str
    source: Source
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    lock: threading.RLock = field(default_factory=threading.RLock)
    results: list = field(init=False)
    revision: int = 0
    undo: list = field(default_factory=list)
    redo: list = field(default_factory=list)

    def __post_init__(self):
        self.results = self.source.native or [None] * len(self.source.pages)

    def update(self, results):
        # Pages are copy-on-write. Undo one logical action, including a multi-page
        # replace, without making fresh copies of unchanged pages or source images.
        self.undo.append(self.results)
        del self.undo[:-20]
        self.redo.clear()
        self.results = results
        self.revision += 1

    def restore(self, direction):
        past, future = (self.undo, self.redo) if direction == "undo" else (self.redo, self.undo)
        if not past:
            raise DocumentError("Žádná další změna k obnovení.")
        future.append(self.results)
        self.results = past.pop()
        self.revision += 1

    def describe(self):
        with self.lock:
            return dict(
                id=self.id, name=self.name, results=list(self.results), revision=self.revision,
                can_undo=bool(self.undo), can_redo=bool(self.redo),
                pages=[dict(width=p.width, height=p.height, image=f"/api/image/{self.id}/{i}")
                       for i, p in enumerate(self.source.pages)],
            )


class Library:
    def __init__(self):
        self.items = {}
        self.lock = threading.RLock()
        self.demo_id = None

    def add(self, name, data):
        session = Session(name[:240], Source(data))
        self.register([session])
        return session

    def register(self, sessions):
        with self.lock:
            total = sum(len(item.source.data) for item in self.items.values())
            if total + sum(len(s.source.data) for s in sessions) > 256 * 1024**2 or len(self.items)+len(sessions) > 100:
                raise RequestError(409, "Pracovní prostor je plný. Zavřete dříve otevřené dokumenty.")
            self.items.update((s.id, s) for s in sessions)

    def get(self, key):
        with self.lock:
            if key not in self.items:
                raise RequestError(404, "Dokument už není v pracovním prostoru.")
            return self.items[key]

    def demo(self):
        with self.lock:
            if self.demo_id not in self.items:
                doc = self.add("Dodací list DL-2026-041.png", (ROOT / "assets/dodaci-list.png").read_bytes())
                measured = ROOT / "assets/dodaci-list.ocr.json"
                if measured.exists():
                    from .review import assess
                    doc.results[0] = json.loads(measured.read_text("utf-8"))
                    for line in doc.results[0]["lines"]:
                        assess(line)
                self.demo_id = doc.id
            return self.items[self.demo_id]


class StudioServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address=("127.0.0.1", 0)):
        self.library = Library()
        super().__init__(address, Handler)


class Handler(BaseHTTPRequestHandler):
    server: StudioServer
    server_version = "OCR-Studio"
    sys_version = ""

    def log_message(self, fmt, *args):
        pass  # The default request log includes local filenames in query strings.

    def reply(self, body, content_type, status=200, disposition=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
        if disposition:
            self.send_header("Content-Disposition", disposition)
        self.end_headers()
        self.wfile.write(body)

    def respond(self, obj, status=200):
        self.reply(json.dumps(obj, ensure_ascii=False, allow_nan=False).encode(), "application/json; charset=utf-8", status)

    def run_route(self, method):
        try:
            self.check_client()
            url = urlsplit(self.path)
            query = {key: values[-1] for key, values in parse_qs(url.query).items()}
            self.route(method, url.path, query)
        except (BrokenPipeError, ConnectionResetError):
            return
        except RequestError as exc:
            self.respond({"error": str(exc)}, exc.status)
        except DocumentError as exc:
            self.respond({"error": str(exc)}, 422)
        except Exception:
            LOG.exception("Operace selhala")
            self.respond({"error": "Zpracování selhalo. Podrobnosti jsou v diagnostickém logu."}, 500)

    def check_client(self):
        port = self.server.server_port
        permitted = {f"127.0.0.1:{port}", f"localhost:{port}"}
        host = self.headers.get("Host", "").lower()
        if host not in permitted:
            raise RequestError(403, "Tato aplikace přijímá místní požadavky.")
        origin = self.headers.get("Origin")
        if (origin and origin != "http://" + host) or self.headers.get("Sec-Fetch-Site") == "cross-site":
            raise RequestError(403, "Požadavek přišel z jiné stránky.")

    def do_GET(self):
        self.run_route("GET")

    def do_POST(self):
        self.run_route("POST")

    def page_index(self, value, doc):
        if not value.isascii() or not value.isdigit() or len(value) > 4 or int(value) >= len(doc.results):
            raise RequestError(400, "Neplatné číslo strany.")
        return int(value)

    def read_json(self):
        length = self.headers.get("Content-Length", "")
        if not length.isascii() or not length.isdigit() or len(length) > 10 or int(length) > 8 * 1024**2:
            raise RequestError(413, "Požadavek je příliš velký.")
        try:
            obj = json.loads(self.rfile.read(int(length)))
        except (ValueError, RecursionError) as exc:
            raise RequestError(400, "Nelze přečíst data požadavku.") from exc
        if not isinstance(obj, dict):
            raise RequestError(400, "Neplatný požadavek.")
        return obj

    def recognize(self, doc, page, q):
        from .layout import analyze_page
        from .recognition import recognize_image

        languages = q.get("languages", "ces+eng")
        if not re.fullmatch(r"[a-z]{3}(?:\+[a-z]{3}){0,3}", languages):
            raise RequestError(400, "Neplatný výběr jazyků OCR.")
        stream = q.get("stream") == "1"
        with doc.lock:
            revision = doc.revision
            old = doc.results[page]
            if str(revision) != q.get("revision", str(revision)):
                raise RequestError(409, "Dokument se mezitím změnil.")
            if old and ("Office" in old["engines"] or any("original" in l for l in old["lines"])) and q.get("replace") != "1":
                raise RequestError(409, "Nejprve potvrďte nahrazení původních řádků novým OCR.")
        if stream:
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
        started = time.monotonic()

        def event(**fields):
            if stream:
                fields["ms"] = round((time.monotonic() - started) * 1000)
                self.wfile.write((json.dumps(fields, ensure_ascii=False, allow_nan=False) + "\n").encode())
                self.wfile.flush()

        def progress(step, box=None, text=""):
            event(step=step, box=box, text=text)

        try:
            progress("Čekám na volný OCR motor")
            with ENGINE_SLOT:
                progress("Načítám obraz stránky")
                img = doc.source.render(page)
                recognized = recognize_image(img, languages, q.get("deskew", "1") != "0",
                                             q.get("second", "1") != "0", progress=progress if stream else None)
                progress("Porovnávám přepisy, hledám sloupce a tabulky")
                result = analyze_page(img, recognized)
                for table in result["tables"]:
                    label = "Tabulka bez linek · ověřit" if table.get("inferred") else "Tabulka"
                    progress(label, table["box"], f'{len(table["rows"])} × {len(table["x_edges"])-1}')
                for line in result["lines"]:
                    progress("Kontrola · " + ("shoda" if line["status"] == "agree" else "ověřit"),
                             line["box"], line["text"])
                with doc.lock:
                    if doc.revision != revision:
                        raise RequestError(409, "Dokument se během rozpoznání změnil. Zopakujte akci.")
                    updated = list(doc.results)
                    updated[page] = result
                    if old is not None:
                        doc.update(updated)
                    else:
                        # A new page must survive undoing a previous edit elsewhere.
                        for saved in [*doc.undo, *doc.redo]:
                            saved[page] = result
                        doc.results = updated
                        doc.revision += 1
                    revision = doc.revision
                    history = dict(can_undo=bool(doc.undo), can_redo=bool(doc.redo))
            LOG.info("Strana %d rozpoznána, motory %s, řádky %d", page+1, result["engines"], len(result["lines"]))
            if stream:
                event(result=result, revision=revision, **history)
            else:
                self.respond(result)
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception as exc:
            known = isinstance(exc, (ValueError, RuntimeError, RequestError))
            if not known:
                LOG.exception("Chyba při rozpoznávání")
            message = str(exc) if known else "Rozpoznání selhalo. Zkontrolujte diagnostický log."
            if stream:
                event(error=message)
            else:
                raise RequestError(getattr(exc, "status", 422), message) from exc

    def route(self, method, path, q):
        library = self.server.library
        if method == "GET" and (path == "/" or path.startswith("/static/")):
            static = ROOT / "static"
            name = "index.html" if path == "/" else path.removeprefix("/static/")
            file = (static / name).resolve()
            if static not in file.parents or not file.is_file():
                raise RequestError(404, "Soubor se nenašel.")
            # Windows file associations can label JS as text/plain, which a
            # browser correctly refuses to execute with nosniff enabled.
            ui_types = {".js": "text/javascript", ".css": "text/css", ".html": "text/html", ".svg": "image/svg+xml"}
            content_type = ui_types.get(file.suffix) or mimetypes.guess_type(name)[0] or "application/octet-stream"
            return self.reply(file.read_bytes(), content_type)

        if method == "GET" and path == "/api/demo":
            return self.respond(library.demo().describe())
        if method == "GET" and path == "/api/status":
            from .recognition import diagnostics
            return self.respond(diagnostics())
        if method == "POST" and path == "/api/project":
            from .project import save_project
            doc = library.get(q.get("id"))
            try:
                data = save_project(doc, self.read_json(), library.get)
            except (TypeError, KeyError, IndexError) as exc:
                raise DocumentError("Neplatná sestava projektu.") from exc
            return self.reply(data, "application/octet-stream", disposition='attachment; filename="Dokument.ocrstudio"')
        if method == "POST" and path in ("/api/import", "/api/project/open"):
            from .project import MAX_PROJECT, open_project
            length = self.headers.get("Content-Length", "")
            limit = MAX_PROJECT if path.endswith("/open") else MAX_FILE
            if not length.isascii() or not length.isdigit() or len(length) > 10 or not 0 < int(length) <= limit:
                raise RequestError(413, f"Vyberte neprázdný soubor o velikosti nejvýše {limit//1024**2} MiB.")
            data = self.rfile.read(int(length))
            if len(data) != int(length):
                raise RequestError(400, "Přenos souboru se přerušil.")
            if path.endswith("/open"):
                sessions, restored = open_project(data)
                response = dict(sessions[0].describe(), restored=restored,
                                related=[item.describe() for item in sessions[1:]])
                # Reject malformed JSON values before changing the workspace.
                try:
                    json.dumps(response, ensure_ascii=False, allow_nan=False).encode()
                except (ValueError, RecursionError) as exc:
                    raise DocumentError("Projekt obsahuje neplatná data.") from exc
                library.register(sessions)
                return self.respond(response, 201)
            return self.respond(library.add(q.get("name") or q.get("filename") or "Dokument", data).describe(), 201)
        if method == "POST" and path == "/api/forget":
            doc = library.get(q.get("id"))
            with library.lock:
                library.items.pop(doc.id, None)
            return self.respond({"ok": True})
        if method == "GET" and path.startswith("/api/image/"):
            match = re.fullmatch(r"/api/image/([a-f0-9]{32})/([0-9]{1,4})", path)
            if not match:
                raise RequestError(404, "Obraz se nenašel.")
            doc = library.get(match[1])
            page = self.page_index(match[2], doc)
            img = doc.source.render(page)
            stream = io.BytesIO()
            img.save(stream, format="PNG", compress_level=2)
            return self.reply(stream.getvalue(), "image/png")
        if method == "POST" and path == "/api/recognize":
            doc = library.get(q.get("id"))
            return self.recognize(doc, self.page_index(q.get("page", "0"), doc), q)
        if method == "POST" and path == "/api/recheck":
            from .recheck import reread
            doc = library.get(q.get("id"))
            index = self.page_index(q.get("page", ""), doc)
            body = self.read_json()
            with doc.lock:
                page = doc.results[index]
                if page is None or body.get("revision") != doc.revision:
                    raise RequestError(409, "Obsah stránky už není aktuální.")
            with ENGINE_SLOT:
                options = reread(doc.source.render(index), page, body)
            return self.respond(options)
        if method == "POST" and path == "/api/edit":
            from .review import edit_pages
            doc = library.get(q.get("id"))
            body = self.read_json()
            with doc.lock:
                if body.get("revision") != doc.revision:
                    raise RequestError(409, "Dokument se mezitím změnil. Načtěte jeho aktuální stav.")
                if body.get("history") in ("undo", "redo"):
                    doc.restore(body["history"])
                else:
                    doc.update(edit_pages(doc.results, body.get("changes")))
                snapshot = doc.describe()
            return self.respond(snapshot)
        if method == "GET" and path == "/api/document":
            return self.respond(library.get(q.get("id")).describe())
        if method == "POST" and path == "/api/pdf":
            from .pdf import compose_pdf
            data = compose_pdf(self.read_json().get("pages"), library.get)
            if q.get("open") == "1":
                return self.respond(library.add("Sestavený dokument.pdf", data).describe(), 201)
            return self.reply(data, "application/pdf", disposition='attachment; filename="Dokument.pdf"')
        if method == "GET" and path == "/api/export":
            from .exports import export_document
            doc = library.get(q.get("id"))
            fmt = q.get("format", "txt")
            if fmt not in EXPORT_TYPES:
                raise RequestError(400, "Neznámý formát exportu.")
            with doc.lock:
                pages = list(doc.results)
                if "table" in q and fmt == "xlsx":
                    page = pages[self.page_index(q.get("page", ""), doc)]
                    num = q["table"]
                    if page is None or not re.fullmatch("[0-9]{1,4}", num) or int(num) >= len(page["tables"]):
                        raise RequestError(400, "Zvolená tabulka neexistuje.")
                    if page.get("sheet_name"):
                        # A native worksheet remains one logical table across preview pages.
                        pages = [p for p in pages if p and p.get("sheet_name") == page["sheet_name"]]
                    else:
                        pages = [{**page, "blocks": [{"type": "table", "table_index": int(num)}]}]
                if any(page is None for page in pages):
                    raise RequestError(409, "Před exportem rozpoznejte všechny strany dokumentu.")
                try:
                    data = export_document(pages, fmt)
                except ValueError as exc:
                    raise RequestError(422, str(exc)) from exc
            name = Path(doc.name.replace("\\", "/")).stem + "." + fmt
            return self.reply(data, EXPORT_TYPES[fmt], disposition="attachment; filename*=UTF-8''" + quote(name, safe=""))
        raise RequestError(HTTPStatus.NOT_FOUND, "Požadovaná stránka se nenašla.")
