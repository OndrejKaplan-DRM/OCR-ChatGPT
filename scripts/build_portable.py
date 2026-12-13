"""Build and smoke-test a self-contained CPU distribution on its target platform."""
from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import sysconfig
import tarfile
import tempfile
import tomllib
import zipfile
from importlib.metadata import distribution
from pathlib import Path

from packaging.requirements import Requirement

from fetch_models import FILES, MODEL_ROOT, install

ROOT = Path(__file__).resolve().parents[1]
APP = "OCR-Studio"
WINDOWS = sys.platform == "win32"


def windows_runtime() -> Path:
    """Find the Visual Studio *redistributable* CRT directory on the build host."""
    vswhere = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft Visual Studio/Installer/vswhere.exe"
    installs = subprocess.check_output(
        [str(vswhere), "-all", "-products", "*", "-property", "installationPath"],
        encoding="utf-8",
    ).splitlines()
    directories = [folder for path in installs for folder in
                   Path(path.strip()).glob("VC/Redist/MSVC/*/x64/Microsoft.VC*.CRT")
                   if (folder / "msvcp140.dll").is_file()]
    if not directories:
        raise RuntimeError("Visual Studio x64 redistributable CRT directory was not found.")
    return max(directories, key=lambda p: tuple(int(n) for n in p.parents[1].name.split(".")))


def freeze():
    options = [
        "--onedir", "--noconfirm", "--noupx", "--name", APP, "--paths", str(ROOT),
        "--python-option", "X utf8",
        "--specpath", str(ROOT / "build"), "--workpath", str(ROOT / "build/portable"),
        "--distpath", str(ROOT / "dist"),
        "--collect-data", "rapidocr_onnxruntime", "--collect-data", "docx",
        "--copy-metadata", "rapidocr-onnxruntime", "--copy-metadata", "onnxruntime",
        "--copy-metadata", "tesserocr",
    ]
    for name in ("static", "assets", "models"):
        options.extend(["--add-data", f"{ROOT / 'ocrstudio' / name}:ocrstudio/{name}"])
    tesseract_libraries = distribution("tesserocr").locate_file("tesserocr.libs")
    for library in sorted(tesseract_libraries.iterdir()):
        kind = "--add-data" if library.name.startswith(".load-order") else "--add-binary"
        if library.is_file():
            options.extend([kind, f"{library}:tesserocr.libs"])
    if WINDOWS:
        options.extend(["--windowed", "--icon", str(ROOT / "packaging/app.ico")])
        for dll in sorted(windows_runtime().glob("*.dll")):
            options.extend(["--add-binary", f"{dll}:."])
    subprocess.run(
        [sys.executable, "-m", "PyInstaller", *options, str(ROOT / "packaging/launcher.py")],
        cwd=ROOT, check=True,
    )


def notices(destination: Path):
    destination.mkdir(parents=True, exist_ok=True)
    for name in ("THIRD-PARTY.md", "Apache-2.0.txt", "LGPL-3.0.txt", "GPL-3.0.txt"):
        shutil.copy2(ROOT / "packaging" / name, destination)
    shutil.copy2(ROOT / "ocrstudio/assets/DejaVu-LICENSE.txt", destination)
    python_license = Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"
    if not python_license.is_file():
        python_license = Path(sys.base_prefix) / "LICENSE.txt"
    shutil.copy2(python_license, destination / "CPython-LICENSE.txt")
    with (destination / "models.json").open("w", encoding="utf-8") as file:
        json.dump([dict(file=file, url=url, sha256=sha) for file, url, sha in FILES], file, indent=2)
    with (ROOT / "pyproject.toml").open("rb") as file:
        pending = list(tomllib.load(file)["project"]["dependencies"])
    pending.extend(["PySide6", "pyinstaller"])  # bootloader licence and exception
    versions = {}
    while pending:
        req = Requirement(pending.pop())
        if req.marker and not req.marker.evaluate({"extra": ""}):
            continue
        dist = distribution(req.name)
        if dist.name in versions:
            continue
        versions[dist.name] = dist.version
        if dist.name.lower() != "pyinstaller":
            pending.extend(dist.requires or [])
        for entry in dist.files or []:
            if ".." in entry.parts:
                continue
            if not any(("licen" in part or "notice" in part or "copying" in part or "copyright" in part)
                       for part in str(entry).lower().split("/")):
                continue
            source = dist.locate_file(entry)
            if source.is_file():
                target = destination / "wheels" / dist.name / entry
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
    (destination / "versions.txt").write_text(
        f"Python {platform.python_version()}\n" +
        "".join(f"{name}=={version}\n" for name, version in sorted(versions.items())),
        encoding="utf-8",
    )


def make_archive(folder: Path) -> Path:
    if WINDOWS:
        archive = folder.parent / f"{APP}-Windows-x64.zip"
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=5) as zip_file:
            for file in sorted(folder.rglob("*")):
                if file.is_file():
                    zip_file.write(file, file.relative_to(folder.parent))
    else:
        archive = folder.parent / f"{APP}-Linux-x64.tar.gz"
        with tarfile.open(archive, "w:gz", compresslevel=5) as tar:
            tar.add(folder, arcname=APP)
    return archive


def verify_archive(archive: Path):
    with tempfile.TemporaryDirectory(prefix="OCR Studio ") as temp:
        target = Path(temp)
        if WINDOWS:
            with zipfile.ZipFile(archive) as zip_file:
                zip_file.extractall(target)
        else:
            with tarfile.open(archive) as tar:
                tar.extractall(target, filter="data")
        exe = target / APP / (f"{APP}.exe" if WINDOWS else APP)
        # A relocated bundle must find its own language data and native libraries.
        env = os.environ.copy()
        for key in ("PYTHONPATH", "PYTHONHOME", "TESSDATA_PREFIX", "OCRSTUDIO_MODELS", "LD_LIBRARY_PATH"):
            env.pop(key, None)
        for probe in ("--self-test", "--desktop-test"):
            print(f"Testing relocated {exe.name} {probe}", flush=True)
            subprocess.run([str(exe), probe, "--log-dir", str(target / "test-logs")],
                           cwd=target, env=env, check=True, timeout=300)


def main():
    if sys.platform not in {"win32", "linux"} or platform.machine().lower() not in {"amd64", "x86_64"}:
        raise SystemExit("Supported build targets: Windows x64, Linux x64.")
    install(MODEL_ROOT, check_only=False)
    freeze()
    folder = ROOT / "dist" / APP
    notices(folder / "licenses")
    shutil.copy2(ROOT / "docs/PORTABLE.md", folder / "CTI-ME.md")
    archive = make_archive(folder)
    verify_archive(archive)
    with archive.open("rb") as file:
        checksum = hashlib.file_digest(file, "sha256").hexdigest()
    print(f"{archive.name}  {archive.stat().st_size:,} bytes  SHA-256 {checksum}", flush=True)
    archive.with_name(archive.name + ".sha256").write_text(
        f"{checksum}  {archive.name}\n", encoding="ascii",
    )


if __name__ == "__main__":
    main()
