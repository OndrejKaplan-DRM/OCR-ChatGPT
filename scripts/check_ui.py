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
        for width, height in ((820,600), (1024,768), (1360,900)):
            page.set_viewport_size(dict(width=width, height=height))
            left = page.locator(".source .paper").bounding_box()
            right = page.locator(".output .paper").bounding_box()
            assert abs(left["y"] - right["y"]) <= 1 and abs(left["width"] - right["width"]) <= 1
            assert page.evaluate("document.body.scrollWidth <= window.innerWidth")
        print("Source and result aligned at 820, 1024 and 1360 px OK",flush=True)
        capture("porovnani")
        page.click("#new-line")
        paper = page.locator(".source .paper").bounding_box()
        x, y = paper["x"], paper["y"]
        page.mouse.move(x+18,y+20)
        page.mouse.down()
        page.mouse.move(x+320,y+80,steps=6)
        page.mouse.up()
        page.wait_for_selector("#insert-row + .reread-list .reread-variant",timeout=30000)
        page.fill("#area-text","Doplněný řádek")
        page.select_option("#insert-at","0")
        page.click("#insert-row [type=submit]")
        page.wait_for_selector(".output .line-box[title='Doplněný řádek']")
        action("undo")
        page.wait_for_selector(".output .line-box[title='Doplněný řádek']",state="detached")
        print("Source selection, local OCR and missing line insertion OK",flush=True)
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
        original = page.input_value("#line-edit")
        page.click("#edit-form [data-recheck]")
        page.wait_for_selector(".reread-variant", timeout=30000)
        assert page.input_value("#line-edit") == original
        assert not page.locator(".line-box.approved").count()
        tab("tables")
        page.wait_for_selector(".cell-crop[data-ready]")
        page.locator("[data-grid='1/1']").click()
        capture("tabulky")
        page.click(".cell-form [data-recheck]")
        page.wait_for_selector(".reread-variant",timeout=30000)
        page.locator(".reread-variant").first.click()
        assert page.input_value("#cell-edit").strip()
        if page.is_visible("#pending"):
            action("pending-drop")
        print("Read-only row and cell OCR, proposal selection OK", flush=True)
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
        action("undo")
        page.wait_for_selector("[data-action=redo]:enabled")
        assert page.locator("#review-count").text_content() == "0"
        action("redo")
        page.wait_for_function("() => document.querySelector('#review-count').textContent==='2'")
        tab("export")
        text = "\n".join(p.text for p in Document(save("[data-action=download]")).paragraphs)
        assert text.count("Výdej") == 3 and "00123" in text
        xlsx = tmp / "Tabulka.xlsx"
        book = Workbook()
        book.active.append(["Kód", "Text"])
        book.active.append(["00123", "=2+3"])
        book.active.append(["007", None])
        book.active.append(["Součet", None])
        book.active.merge_cells("A4:B4")
        book.save(xlsx)
        upload(xlsx)
        tab("tables")
        assert page.locator(".sheet-grid td[colspan='2']").count()==1
        page.locator("[data-grid='2/0']").click()
        page.keyboard.press("ArrowRight")
        page.keyboard.press("F2")
        assert page.locator("#cell-edit").evaluate("i=>i===document.activeElement")
        page.fill("#cell-edit","Nová položka")
        tab("export")
        action("pending-show")
        assert page.input_value("#cell-edit")=="Nová položka"
        page.press("#cell-edit","Enter")
        page.wait_for_selector(".sheet-entry:text-is('Nová položka')")
        page.keyboard.press("Control+z")
        page.wait_for_selector("[data-grid='2/1'].blank")
        page.keyboard.press("Control+y")
        page.wait_for_selector(".sheet-entry:text-is('Nová položka')")
        assert load_workbook(save("#save-sheet")).active["B3"].value=="Nová položka"
        print("Merged grid, keyboard navigation, empty cell, undo/redo and export OK",flush=True)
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
        page.keyboard.press("Control+s")
        assembly = save("#commit-project")
        assert assembly.suffix == ".ocrstudio"
        before = page.locator(".pdf-thumb").count()
        action("pdf-reset")
        page.wait_for_function("() => document.querySelectorAll('.pdf-thumb').length===2")
        page.set_input_files("#file-picker", assembly)
        page.wait_for_selector(".compare")
        tab("pdf")
        assert page.locator(".pdf-thumb").count() == before
        assert page.locator(".note-row").count() == 2
        result = PdfReader(save("[data-action=pdf-save]"))
        assert len(result.pages[2].annotations) == 2
        print("Saved project restored PDF draft, page order, embedded page and marks OK", flush=True)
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
        page.locator(".output .line-box").first.dblclick()
        page.fill("#line-edit", "Přepis z rozepsaného řádku")
        tab("export")
        page.click("#pending [data-action=pending-show]")
        assert page.input_value("#line-edit") == "Přepis z rozepsaného řádku"
        page.keyboard.press("Control+s")
        project = save("#commit-project")
        page.set_input_files("#file-picker",project)
        page.wait_for_function("() => current()?.project && !state.busy && !current().sample")
        tab("review")
        page.locator(".review-row", has_text="Přepis z rozepsaného řádku").first.click()
        assert page.input_value("#line-edit") == "Přepis z rozepsaného řádku"
        print("Pending input saved without false approval, reopened as review OK", flush=True)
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
