"""Daily Hindi quote poster (1080x1350) posted as a Page photo.

    python poster.py --dry-run     # only make output/poster.png
    python poster.py               # make and post

Quotes live in content/quotes.json (original lines, or with "author" for
correctly attributed classics). Progress is kept in poster_state.json; when all
quotes are used it starts again.
"""
import argparse
import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path

import requests
from PIL import Image, ImageDraw

from make_video import HINDI_BLOCKED, ROOT, font, load_env, wrap
from post_facebook import api_version, check

PW, PH = 1080, 1350
STATE = ROOT / "poster_state.json"
PALETTES = [
    ((255, 153, 102), (255, 94, 98)), ((67, 206, 162), (24, 90, 157)), ((247, 151, 30), (255, 210, 0)),
    ((142, 45, 226), (74, 0, 224)), ((17, 153, 142), (56, 239, 125)), ((252, 74, 26), (247, 183, 51)),
    ((44, 62, 80), (76, 161, 175)), ((238, 9, 121), (255, 106, 0)),
]
CTA = "रोज़ ऐसी बातों के लिए पेज को फ़ॉलो करें"


def make_poster(q, idx, out):
    a, b = PALETTES[idx % len(PALETTES)]
    img = Image.new("RGB", (PW, PH))
    d = ImageDraw.Draw(img)
    for y in range(PH):  # diagonal-ish gradient
        k = y / PH
        d.line([(0, y), (PW, y)], fill=tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3)))
    deco = Image.new("RGBA", (PW, PH), (0, 0, 0, 0))
    dd = ImageDraw.Draw(deco)
    for i in range(6):  # soft circles
        r = 120 + 60 * i
        cx, cy = int(PW * (0.1 + 0.8 * ((idx * 37 + i * 53) % 100) / 100)), int(PH * ((i * 0.19) % 1))
        dd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 255, 255, 22))
    dd.rounded_rectangle((60, 170, PW - 60, PH - 230), 50, fill=(0, 0, 0, 90))
    img = Image.alpha_composite(img.convert("RGBA"), deco)
    d = ImageDraw.Draw(img)
    label = "जीवन का सच" if idx % 2 else "आज की प्रेरणा"
    d.text((PW // 2, 105), label, font=font(54), fill=(255, 255, 255), anchor="mm",
           stroke_width=3, stroke_fill=(0, 0, 0))
    d.text((150, 270), "“", font=font(200), fill=(255, 230, 150), anchor="mm")
    size = 78
    while True:
        f = font(size)
        parts = q["text"].replace("। ", "।\n").split("\n") if q.get("author") else [q["text"]]
        lines = [ln for part in parts for ln in wrap(d, part, f, PW - 220)]
        if len(lines) * size * 1.55 < PH - 620 or size <= 46:
            break
        size -= 4
    lh = int(size * 1.55)
    top = (170 + PH - 230) // 2 - len(lines) * lh // 2 - (30 if q.get("author") else 0)
    for i, ln in enumerate(lines):
        d.text((PW // 2, top + i * lh + lh // 2), ln, font=f, fill="white", anchor="mm",
               stroke_width=2, stroke_fill=(0, 0, 0))
    if q.get("author"):
        d.text((PW // 2, top + len(lines) * lh + 50), "— " + q["author"], font=font(44),
               fill=(255, 230, 150), anchor="mm", stroke_width=2, stroke_fill=(0, 0, 0))
    # CTA band
    d.rounded_rectangle((90, PH - 190, PW - 90, PH - 80), 55, fill=(255, 255, 255))
    d.text((PW // 2, PH - 135), CTA, font=font(44), fill=(30, 30, 40), anchor="mm")
    page = os.environ.get("PAGE_NAME", "")
    if page:
        d.text((PW // 2, PH - 40), page, font=font(32), fill=(255, 255, 255), anchor="mm",
               stroke_width=2, stroke_fill=(0, 0, 0))
    img.convert("RGB").save(out, quality=92)


def caption(q):
    by = f"\n— {q['author']}" if q.get("author") else ""
    return (f"{q['text']}{by}\n\nक्या आप इस बात से सहमत हैं? कमेंट में 'हाँ' या 'ना' लिखिए 👇\n"
            f"दोस्तों के साथ शेयर कीजिए और रोज़ ऐसी बातों के लिए पेज को फ़ॉलो करें ✅\n\n"
            "#सुविचार #मोटिवेशन #जीवन #हिंदी #Motivation")


def post_photo(path, message):
    url = f"https://graph.facebook.com/{api_version()}/{os.environ['FB_PAGE_ID']}/photos"
    with open(path, "rb") as f:
        return check(requests.post(url, data={"access_token": os.environ["FB_PAGE_TOKEN"],
                                              "message": message, "published": "true"},
                                   files={"source": ("poster.jpg", f, "image/jpeg")}, timeout=120))


def main():
    load_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    quotes = json.loads((ROOT / "content" / "quotes.json").read_text(encoding="utf-8"))
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {"next": 0}
    idx = state["next"] % len(quotes)
    q = quotes[idx]
    if any(w in q["text"] for w in HINDI_BLOCKED):
        raise SystemExit("Quote failed the family-friendly check")
    out = ROOT / "output" / "poster.jpg"
    out.parent.mkdir(exist_ok=True)
    make_poster(q, idx, out)
    print(f"Poster {idx}: {q['text']}")
    # Copy for WhatsApp status: open the repo on your phone > share > download.
    share = ROOT / "share"
    share.mkdir(exist_ok=True)
    Image.open(out).save(share / "latest_poster.jpg", quality=80)
    if a.dry_run:
        return
    res = post_photo(out, caption(q))
    print(f"Posted: {res}")
    state["next"] = idx + 1
    state["last"] = {"index": idx, "id": res.get("post_id") or res.get("id"),
                     "at": datetime.now(timezone.utc).isoformat()}
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
