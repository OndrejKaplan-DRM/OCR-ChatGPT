"""Entry point for PyInstaller's standalone executable."""
import multiprocessing
import os
import sys

from ocrstudio.__main__ import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    # Third-party OCR adapters write diagnostics even in a Windows GUI build.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    raise SystemExit(main())
