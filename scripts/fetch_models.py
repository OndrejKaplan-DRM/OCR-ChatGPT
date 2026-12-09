"""Install the pinned OCR weights once, before running or freezing the application."""
from __future__ import annotations

import argparse
import hashlib
import shutil
import tempfile
from pathlib import Path
from urllib.request import urlopen


MODEL_ROOT = Path(__file__).resolve().parents[1] / "ocrstudio" / "models"
TESSDATA = (
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/"
    "87416418657359cb625c412a48b6e1d6d41c29bd"
)
LATIN = "latin_PP-OCRv5_rec_mobile.onnx"
FILES = (
    ("tessdata/ces.traineddata", f"{TESSDATA}/ces.traineddata",
     "934bcaf97ef3348413263331131c9fa7f55f30db333c711929c124fb635f7e1b"),
    ("tessdata/eng.traineddata", f"{TESSDATA}/eng.traineddata",
     "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2"),
    (LATIN, f"https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv5/rec/{LATIN}",
     "b20bd37c168a570f583afbc8cd7925603890efbcdc000a59e22c269d160b5f5a"),
)


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def install(destination: Path, check_only: bool) -> None:
    for relative, url, expected in FILES:
        path = destination / relative
        if path.is_file() and digest(path) == expected:
            print(f"OK {relative}")
            continue
        if check_only:
            raise SystemExit(f"Missing or invalid SHA-256: {path}")
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=path.parent) as temp:
            download = Path(temp) / "download"
            with urlopen(url, timeout=90) as response, download.open("wb") as stream:
                shutil.copyfileobj(response, stream)
            if digest(download) != expected:
                raise SystemExit(f"SHA-256 mismatch: {url}")
            download.replace(path)
        print(f"Installed {relative}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", type=Path, default=MODEL_ROOT)
    parser.add_argument("--check", action="store_true", help="Verify existing files offline")
    args = parser.parse_args()
    install(args.dest, args.check)
