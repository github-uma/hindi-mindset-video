"""Cut the pencil sketches for the sher posters out of an old Indian book.

"Beast and Man in India" (London, 1891) by John Lockwood Kipling (1837-1911),
who ran the art school in Lahore. In the public domain; scans from Project
Gutenberg, book 40708. Run by hand only when a sketch should change:

    python tools/make_ghazal_sketches.py <folder with the book's images>
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "ghazal" / "sketch"
W, H = 820, 520
# sher id: (picture in the book, shape). "round" pictures carry English verses
# in their corners, "frame" ones a printed border: both are cut away.
# Never use a picture with an unclothed child in it (021, 040).
PICK = {
    "ghalib-hazaron-khwahishen": ("062", "frame"), "hali-mehnat": ("031", "frame"),
    "iqbal-sitaron-se-aage": ("069", "open"), "ghalib-har-ek-baat": ("074", "open"),
    "akbar-kharidar-nahin": ("050", "frame"), "ghalib-ranj-se-khugar": ("032", "round"),
    "hali-faraghat": ("038", "open"), "zauq-takalluf": ("045", "open"), "iqbal-shaheen": ("09", "frame"),
    "ghalib-aah-ko-chahiye": ("033", "round"), "iqbal-amal": ("014", "open"), "mir-yaad-raho": ("08a", "open"),
    "hali-khoob-tar": ("052", "frame"), "ghalib-dushwar": ("064", "open"), "iqbal-khudi": ("047", "open"),
    "zauq-shamma": ("039", "open"), "iqbal-dhoondta": ("051", "round"), "ghalib-taalluq": ("072", "frame"),
    "zafar-burai": ("053", "open"), "iqbal-dil-se": ("04", "frame"), "mir-insaan": ("030", "frame"),
    "iqbal-umeed": ("035", "frame"), "mir-raah": ("028", "open"), "ghalib-qatra": ("078", "open"),
}


def cut(src, shape):
    im = Image.open(src).convert("L")
    w, h = im.size
    mask = Image.new("L", im.size, 0)
    d = ImageDraw.Draw(mask)
    if shape == "round":
        r = min(w, h) * .455
        d.ellipse((w / 2 - r, h / 2 - r, w / 2 + r, h / 2 + r), fill=255)
        mask = mask.filter(ImageFilter.GaussianBlur(9))
    elif shape == "frame":
        m = max(w, h) * .062
        d.rectangle((m, m, w - m, h - m), fill=255)
        mask = mask.filter(ImageFilter.GaussianBlur(13))
    else:
        mask.paste(255, (0, 0, w, h))
    im = ImageChops.composite(im, Image.new("L", im.size, 255), mask)
    im = im.crop(ImageChops.invert(im).point(lambda v: 255 if v > 60 else 0).getbbox())
    k = min(W / im.width, H / im.height)
    im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    # printing ink to soft pencil: lift the blacks, keep the paper white
    a = np.asarray(im, np.float32) / 255
    return Image.fromarray(((.16 + .84 * a ** .85) * 255).clip(0, 255).astype(np.uint8))


def main():
    book = Path(sys.argv[1])
    OUT.mkdir(parents=True, exist_ok=True)
    for g in json.loads((ROOT / "content" / "ghazals.json").read_text(encoding="utf-8")):
        name, shape = PICK[g["id"]]
        src = book / f"image_{name}.jpg"
        cut(src, shape).save(OUT / f"{g['id']}.jpg", quality=88)


if __name__ == "__main__":
    main()
