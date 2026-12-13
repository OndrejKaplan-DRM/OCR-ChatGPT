"""Reproduce the two opposing slopes and curved right margin on one Czech page."""
from pathlib import Path
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ocrstudio.recognition import recognize_image
from ocrstudio.layout import analyze_page


REFERENCE = [
    "První řádek jde mírně do kopce 1702",
    "Další řádek tu míří dolů 6501",
    "Na konci řádku uhýbají dvě slova",
    "Další věta s číslem faktury 00025",
]


def fixture():
    font = ImageFont.truetype(str(ROOT / "ocrstudio/assets/DejaVuSans.ttf"), 38)
    image = Image.new("RGB", (1100, 650), "white")
    xs, ys = np.meshgrid(np.arange(1050, dtype=np.float32), np.arange(138, dtype=np.float32))
    offsets = [.071*(xs-400), -.06*(xs-400), .00036*np.clip(xs-425, 0, 350)**2, np.zeros_like(xs)]
    for i, (text, offset) in enumerate(zip(REFERENCE, offsets, strict=True)):
        line = Image.new("RGB", (1050, 138), "white")
        ImageDraw.Draw(line).text((40, 43), text, fill="black", font=font)
        warped = cv2.remap(np.array(line), xs, ys+offset, cv2.INTER_CUBIC, borderValue=(255, 255, 255))
        image.paste(Image.fromarray(warped), (16, 28+150*i))
    return image


def main():
    image = fixture()
    page = analyze_page(image, recognize_image(image, "ces+eng", True, True))
    lines = page["lines"]
    print("Engines:", page["engines"], "page rotation:", page["rotation"])
    print("Detected / expected lines:", len(lines), "/", len(REFERENCE))
    for key in ["text", "suggestion"]:
        matches = sum(line[key] == expected for line, expected in zip(lines, REFERENCE))
        print(f"Exact {key} in reading order: {matches}/{len(REFERENCE)}")
    if len(lines) != len(REFERENCE) or len(page["engines"]) != 2:
        return 1
    return int(any(line["status"] == "agree" and line["text"] != expected
                   for line, expected in zip(lines, REFERENCE, strict=True)))


if __name__ == "__main__":
    raise SystemExit(main())
