"""Launch the local workspace, convert a file or verify a portable distribution."""

from __future__ import annotations

import argparse
import io
import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from zipfile import ZipFile

from .documents import MAX_FILE, DocumentError, Source
from .service import EXPORT_TYPES, ROOT, StudioServer


def _process(source, languages, deskew, second):
    from .layout import analyze_page
    from .recognition import recognize_image

    if source.native:
        yield from source.native
        return
    for page in range(len(source.pages)):
        image = source.render(page)
        yield analyze_page(image, recognize_image(image, languages, deskew, second))


def self_test():
    from .exports import export_document
    from PIL import Image

    # Exercise the native PDFium, Tesseract and ONNX libraries through real pixels.
    pdf = io.BytesIO()
    with Image.open(ROOT / "assets/dodaci-list.png") as image:
        image.save(pdf, "PDF", resolution=220)
    pages = list(_process(Source(pdf.getvalue()), "ces+eng", True, True))
    page = pages[0]
    if set(page["engines"]) != {"Tesseract", "RapidOCR"}:
        raise RuntimeError(f"Selhal test motorů. {page['warnings']}")
    if not any("Dodací list" in line["text"] for line in page["lines"]):
        raise RuntimeError("Rozpoznání nadpisu testovací stránky selhalo.")
    if not page["tables"]:
        raise RuntimeError("Test struktury tabulky selhal.")
    for fmt in EXPORT_TYPES:
        content = export_document(pages, fmt)
        if not content:
            raise RuntimeError(f"Prázdný export {fmt}")
        if fmt in {"docx", "xlsx"}:
            with ZipFile(io.BytesIO(content)) as archive:
                if archive.testzip() is not None:
                    raise RuntimeError(f"Poškozený export {fmt}")
            reopened = Source(content)
            if not reopened.native or not reopened.native[0]["lines"]:
                raise RuntimeError(f"Nelze znovu načíst text z {fmt}")
            reopened.render(0)
    # This separate two-page fixture checks machine-readable data after reopening
    # a real workbook. Its second page has a deliberately stale invisible PDF ID.
    from openpyxl import load_workbook
    mixed = list(_process(Source((ROOT / "assets/kontrola-exportu.pdf").read_bytes()), "ces+eng", True, True))
    if len(mixed) != 2 or [line["text"] for line in mixed[0]["lines"]] != ["Batch 871"]:
        raise RuntimeError("Smíšené PDF má chybné pořadí nebo duplicitní obsah.")
    if any(set(pg["engines"]) != {"Tesseract", "RapidOCR"} for pg in mixed):
        raise RuntimeError("Při kontrole smíšeného PDF chybí nezávislé čtení.")
    if any("00200" in line["text"] for pg in mixed for line in pg["lines"]):
        raise RuntimeError("Do přepisu pronikla zastaralá skrytá vrstva PDF.")
    with io.BytesIO(export_document(mixed, "xlsx")) as stream:
        workbook = load_workbook(stream)
        try:
            sheet = workbook.worksheets[1]
            expected = {"A2": ("00731", "s"), "B2": (-0.05, "n"), "C4": ("=1+1", "s")}
            if any((sheet[addr].value, sheet[addr].data_type) != value for addr, value in expected.items()):
                raise RuntimeError("Typ, hodnota nebo poloha kontrolní buňky po otevření XLSX nesouhlasí.")
            if sheet["C3"].value is not None:
                raise RuntimeError("Prázdná buňka nezůstala prázdná.")
            cell = mixed[1]["tables"][0]["cells"][1][1]
            raw_line = next(l for l in mixed[1]["lines"] if l["id"] in cell["line_ids"])
            if raw_line["text"] != "−0,05" and not (raw_line["status"] == "review" and sheet["B2"].comment):
                raise RuntimeError("OCR propustilo zaměněné znaménko bez upozornění.")
        finally:
            workbook.close()
    print("OK mixed PDF: 2 pages, stale ID excluded, XLSX reopened: A2 text ID, B2 numeric -0.05, C3 blank, C4 literal.")
    from .pdf import compose_pdf
    from .service import Library
    library = Library()
    session = library.add("fixture.pdf", pdf.getvalue())
    combined = compose_pdf([dict(id=session.id, index=0, rotation=90, marks=[
        dict(kind="comment", at=[.25, .6], text="Kontrola")
    ]), dict(id=session.id, index=0)], library.get)
    if len(Source(combined).pages) != 2:
        raise RuntimeError("Chyba sestavení PDF.")
    from .project import open_project, save_project
    from .recheck import reread
    session.update(pages)
    restored, _ = open_project(save_project(session, dict(revision=1), library.get))
    line = next(l for l in restored[0].results[0]["lines"] if "Dodací list" in l["text"])
    retry = reread(restored[0].source.render(0), page, dict(line=line["id"], second=False))
    if not retry["variants"] or restored[0].results[0]["tables"][0]["rows"] != page["tables"][0]["rows"]:
        raise RuntimeError("Chyba obnovení projektu nebo lokálního čtení.")
    print("OK restored project, table and local OCR.")
    for asset in ("index.html", "app.js", "views.js", "inspector.js", "library.js",
                  "review.js", "scan.js", "pdf.js", "style.css", "studio.css",
                  "project.js", "tables.js", "areas.js", "workspace.css"):
        if not (ROOT / "static" / asset).is_file():
            raise RuntimeError(f"Chybí rozhraní {asset}")
    print(f"OK PDF, {', '.join(page['engines'])}, {len(page['lines'])} řádků, tabulka, TXT/JSON/DOCX/XLSX a UI.")


def configure_log(directory=None):
    if directory is None and getattr(sys, "frozen", False):
        directory = Path(sys.executable).parent / "logs"
    handlers = [logging.StreamHandler()] if sys.stderr else []
    if directory:
        try:
            directory.mkdir(parents=True, exist_ok=True)
            handlers.append(RotatingFileHandler(directory / "ocrstudio.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8"))
        except OSError:
            print("Diagnostický log nelze zapsat do zvolené složky.", file=sys.stderr)
    logging.basicConfig(level=logging.INFO, handlers=handlers, format="%(asctime)s %(levelname)s %(name)s %(message)s")


def main(argv=None):
    parser = argparse.ArgumentParser(description="OCR Studio – místní porovnání dokumentů")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--desktop-test", action="store_true", help=argparse.SUPPRESS)
    mode.add_argument("--self-test", action="store_true", help="ověří obě OCR, PDF a exporty")
    mode.add_argument("--convert", type=Path, metavar="VSTUP", help="rozpozná celý soubor bez prohlížeče")
    parser.add_argument("-o", "--output", type=Path, help="nový soubor .txt, .json, .xlsx nebo .docx")
    parser.add_argument("--languages", default="ces+eng")
    parser.add_argument("--no-deskew", action="store_true")
    parser.add_argument("--single-engine", action="store_true")
    parser.add_argument("--no-browser", action="store_true", help="vypíše lokální adresu bez otevření prohlížeče")
    parser.add_argument("--port", type=int, default=0, help="port na 127.0.0.1 (0 = automaticky)")
    parser.add_argument("--log-dir", type=Path, help="složka pro diagnostický log")
    args = parser.parse_args(argv)
    if args.output and not args.convert:
        parser.error("--output vyžaduje --convert.")
    configure_log(args.log_dir)
    try:
        if args.self_test:
            self_test()
            return 0
        if args.convert:
            from .exports import export_document
            if not args.output or args.output.suffix.lower()[1:] not in EXPORT_TYPES:
                parser.error("--convert vyžaduje --output s příponou .txt, .json, .xlsx nebo .docx.")
            if args.output.exists():
                parser.error("Výstupní soubor již existuje. Zvolte jiný název.")
            if args.convert.stat().st_size > MAX_FILE:
                raise DocumentError("Soubor překračuje limit 64 MiB.")
            pages = list(_process(Source(args.convert.read_bytes()), args.languages, not args.no_deskew, not args.single_engine))
            result = export_document(pages, args.output.suffix.lower()[1:])
            with args.output.open("xb") as stream:
                stream.write(result)
            return 0
        with StudioServer(("127.0.0.1", args.port)) as server:
            if not args.no_browser:
                try:
                    from .desktop import run_desktop
                    import PySide6
                except ImportError as exc:
                    raise RuntimeError('Pro desktop nainstalujte python -m pip install ".[desktop]".') from exc
                return run_desktop(server, smoke=args.desktop_test)
            url = f"http://127.0.0.1:{server.server_port}/"
            print(f"OCR Studio   {url}\nPro ukončení zavřete toto okno nebo stiskněte Ctrl+C.", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError, RuntimeError) as exc:
        logging.getLogger("ocrstudio").error("%s", exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
