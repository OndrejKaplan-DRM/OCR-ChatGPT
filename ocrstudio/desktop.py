"""Desktop shell for the same local-only application used by the headless tests."""

import json
import os
import sys
import threading
from tempfile import TemporaryDirectory
from pathlib import Path

from .service import ROOT, StudioServer


def run_desktop(server: StudioServer, smoke=False):
    if smoke:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu")
    from PySide6.QtCore import QEvent, QTimer, QUrl, Qt
    from PySide6.QtGui import QIcon
    from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import QApplication, QFileDialog, QMainWindow, QMessageBox

    app = QApplication([sys.argv[0]])
    app.setApplicationName("OCR Studio")
    app.setWindowIcon(QIcon(str(ROOT / "static/mark.svg")))
    url = QUrl(f"http://127.0.0.1:{server.server_port}/")

    class StudioPage(QWebEnginePage):
        def acceptNavigationRequest(self, target, navigation_type, main_frame):
            if main_frame:
                return target == url and navigation_type != QWebEnginePage.NavigationType.NavigationTypeReload
            return False

    class Window(QMainWindow):
        dirty = False

        def closeEvent(self, event):
            if self.dirty and not smoke:
                choice = QMessageBox.question(
                    self, "Ukončit OCR Studio", "Zavřením aplikace se zahodí pracovní úpravy. Ukončit?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if choice != QMessageBox.StandardButton.Yes:
                    event.ignore()
                    return
            event.accept()

    window = Window()
    window.resize(1360, 900)
    window.setMinimumSize(820, 600)
    window.setWindowTitle("OCR Studio")
    profile = QWebEngineProfile(window)  # memory-only, scoped to this process
    view = QWebEngineView(window)
    page = StudioPage(profile, view)
    view.setPage(page)
    window.setCentralWidget(view)
    view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
    page.settings().setAttribute(QWebEngineSettings.WebAttribute.NavigateOnDropEnabled, False)
    page.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False)

    def title_changed(title):
        window.dirty = title.startswith("*")
        window.setWindowTitle(title)

    def save(item):
        filename = Path(item.suggestedFileName()).name
        suffix = Path(filename).suffix
        if smoke:
            target = Path(directory.name) / ("probe" + suffix)
        else:
            target, _ = QFileDialog.getSaveFileName(window, "Uložit výstup", filename, f"Soubor (*{suffix})")
        if not target:
            item.cancel()
            return
        path = Path(target)
        item.setDownloadDirectory(str(path.parent))
        item.setDownloadFileName(path.name)

        def finished():
            if smoke and suffix == ".docx":
                from docx import Document
                try:
                    valid = bool(Document(path).tables)
                except Exception:
                    valid = False
                if not valid:
                    app.exit(4)
                    return
                QTimer.singleShot(100, lambda: page.runJavaScript(
                    "setTab('tables');saveProject();document.querySelector('#commit-project').click();"))
            elif item.state().name == "DownloadCompleted":
                key = json.dumps(item.url().toString())
                page.runJavaScript(f"window.downloadComplete?.({key})")
                if smoke:
                    from .project import open_project
                    try:
                        documents, _ = open_project(path.read_bytes())
                        if not documents[0].results[0]["tables"]:
                            app.exit(5)
                            return
                    except Exception:
                        app.exit(5)
                        return
                    page.runJavaScript(
                        "Boolean(current().project && !isDirty(current()) && document.querySelector('#cell-edit'))",
                        lambda valid: app.exit(0 if valid else 6))
            elif item.state().name == "DownloadInterrupted":
                if smoke:
                    app.exit(7)
                else:
                    QMessageBox.warning(window, "Uložení selhalo", item.interruptReasonString())

        item.isFinishedChanged.connect(finished)
        item.accept()

    profile.downloadRequested.connect(save)
    page.titleChanged.connect(title_changed)
    if smoke:
        # Exercise the embedded renderer, export and native save path after relocation.
        directory = TemporaryDirectory()

        def export_demo(ready):
            if ready and poll.isActive():
                poll.stop()
                page.runJavaScript("setTab('export'); state.format='docx'; download();")

        def verify():
            page.runJavaScript(
                "Boolean(document.querySelector('.output .line-box') && document.querySelector('[data-tab=pdf]')"
                " && [...document.styleSheets].some(s => s.href?.endsWith('/studio.css') && s.cssRules.length))",
                export_demo,
            )
        poll = QTimer(window)
        poll.timeout.connect(verify)
        poll.start(300)
        QTimer.singleShot(30000, lambda: app.exit(3))

    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        view.load(url)
        window.show()
        return app.exec()
    finally:
        server.shutdown()
        worker.join()
        # The profile must outlive the page and any pending download objects.
        window.takeCentralWidget()
        view.deleteLater()
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        if smoke:
            directory.cleanup()
