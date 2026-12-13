"""Optional integration check with Playwright against a disposable local studio instance."""
from __future__ import annotations

import argparse
import tempfile
from pathlib import Path

from docx import Document
from openpyxl import Workbook, load_workbook
from playwright.sync_api import sync_playwright
from pypdf import PdfReader
from reportlab.pdfgen.canvas import Canvas

ASSETS = Path(__file__).resolve().parents[1] / "ocrstudio/assets"


def exercise(page, tmp, captures):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("dialog", lambda dialog: dialog.accept())
    page.set_default_timeout(7000)

    def capture(name):
        if captures:
            page.wait_for_timeout(350)
            page.screenshot(path=captures / (name + ".png"))

    def tab(name):
        page.click(f".tabs [data-tab={name}]")

    def action(name):
        page.click(f"[data-action={name}]")

    def save(selector):
        with page.expect_download() as download:
            page.click(selector)
        out = tmp / download.value.suggested_filename
        download.value.save_as(out)
        return out

    def upload(path):
        page.set_input_files("#file-picker", path)
        page.wait_for_function("name => document.querySelector('#crumb-file').textContent === name", arg=path.name)

    try:
        page.wait_for_selector(".output .line-box")
        capture("porovnani")
        line = page.locator(".output .line-box").first
        line.click(button="right")
        page.click("#context-menu button")
        assert page.locator("#line-edit").evaluate("i=>i===document.activeElement")
        page.fill("#line-edit", "Zkouška č. 2")
        page.press("#line-edit", "Enter")
        page.wait_for_selector(".line-box.approved")
        action("revert")
        page.wait_for_selector(".line-box.approved", state="detached")
        line.dblclick()
        assert page.locator("#line-edit").evaluate("i=>i===document.activeElement")
        tab("review")
        page.locator(".review-row").first.click()
        capture("kontrola")
        tab("export")
        book = load_workbook(save("[data-sheet]"))
        assert book.active.max_column >= 2
        book.close()
        page.check("input[value=docx]")
        assert Document(save("[data-action=download]")).tables
        print("Review, undo, context menu, double click, individual XLSX and DOCX OK", flush=True)

        docx = tmp / "Český text.docx"
        word = Document()
        word.add_paragraph("Dodávka 00123")
        word.add_page_break()
        word.add_paragraph("Dodávka 2 a Dodávka 3")
        word.save(docx)
        upload(docx)
        page.keyboard.press("Control+h")
        page.fill("#find-text", "Dodávka")
        page.fill("#replace-text", "Výdej")
        assert "1 / 3" in page.inner_text("#matches")
        page.click("#replace-all")
        page.wait_for_selector("#dialog", state="hidden")
        tab("export")
        text = "\n".join(p.text for p in Document(save("[data-action=download]")).paragraphs)
        assert text.count("Výdej") == 3 and "00123" in text
        xlsx = tmp / "Tabulka.xlsx"
        book = Workbook()
        book.active.append(["Kód", "Text"])
        book.active.append(["00123", "=2+3"])
        book.save(xlsx)
        upload(xlsx)
        tab("export")
        assert page.is_checked("input[value=xlsx]")
        sheet = load_workbook(save("[data-sheet]")).active
        assert sheet["A2"].value == "00123" and sheet["B2"].data_type == "s"
        print("Native imports, batch replace and spreadsheet text OK", flush=True)

        pdf = tmp / "Průvodka.pdf"
        writer = Canvas(str(pdf))
        for title in ("First sheet", "Second sheet"):
            writer.drawString(50, 765, title)
            writer.showPage()
        writer.save()
        upload(pdf)
        tab("pdf")
        action("pdf-add")
        page.set_input_files("#pdf-picker", [ASSETS / "dodaci-list.png", pdf])
        page.wait_for_selector("[data-page-index='4']")
        action("pdf-next")
        action("pdf-remove")
        action("pdf-undo")
        page.locator(".pdf-thumb").first.click(button="right")
        page.get_by_text("Otočit stránku", exact=True).click()
        assert "90deg" in page.locator("#pdf-paper img").get_attribute("style")
        page.locator(".pdf-thumb").nth(2).click()
        page.locator("#pdf-paper").dblclick(position=dict(x=330,y=280))
        page.fill("#note-content", "Ověřit množství")
        page.click("#commit-note")
        action("pdf-highlight")
        rect = page.locator("#pdf-paper").bounding_box()
        x, y = rect["x"], rect["y"]
        page.mouse.move(x+54, y+281)
        page.mouse.down()
        page.mouse.move(x+282, y+278, steps=10)
        page.mouse.up()
        page.wait_for_selector(".stroke")
        capture("pdf")
        result = PdfReader(save("[data-action=pdf-save]"))
        assert len(result.pages) == 5 and result.pages[0].rotation == 90
        assert "First sheet" in result.pages[0].extract_text()
        assert [a.get_object()["/Subtype"] for a in result.pages[2].annotations] == ["/Text","/Highlight"]
        action("pdf-open")
        page.wait_for_selector(".compare")
        assert "5" in page.inner_text("#page-status")
        print("PDF composition, rotate, comment, highlight and reopening OK", flush=True)

        upload(ASSETS / "dodaci-list.png")
        page.click("#recognize")
        page.wait_for_selector("#trace-events button", timeout=25000)
        page.locator("#finish-scan", has_text="Zobrazit výsledek").wait_for(timeout=45000)
        page.select_option("#granularity", "symbols")
        assert int(page.get_attribute("#trace-seek", "max")) > 100
        page.locator("#trace-seek").evaluate("i=>{i.value=40;i.dispatchEvent(new Event('input'))}")
        page.wait_for_selector("#trace-boxes rect")
        capture("prubeh")
        page.click("#finish-scan")
        page.wait_for_selector(".output .line-box")
        capture("vysledek")
        assert not errors, errors
        print("OCR, recorded symbols, playback, comparison OK", flush=True)
    except Exception:
        capture("fault")
        print("JS errors", errors, "alert", page.inner_text("#alert"), flush=True)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--chromium")
    parser.add_argument("--captures", type=Path)
    args = parser.parse_args()
    with sync_playwright() as pw, tempfile.TemporaryDirectory() as tmp:
        engine = pw.chromium.launch(executable_path=args.chromium)
        try:
            page = engine.new_page(viewport={"width": 1360, "height": 900}, accept_downloads=True)
            page.goto(f"http://127.0.0.1:{args.port}/")
            exercise(page, Path(tmp), args.captures)
        finally:
            engine.close()


if __name__ == "__main__":
    main()
