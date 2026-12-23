"""One-off helper: download candidate Wikimedia Commons photos for every
"wiki:" scene in the बदलता समाज episodes, slowly (Wikimedia rate-limits fast
bots), into assets/history/candidates/ with a contact sheet per episode, so
the right photo can be chosen by eye and stored in the repo. Renders then use
the stored photo (no live downloads, no 429 errors, no surprise pictures)."""
import json
import sys
import time
from pathlib import Path

import requests
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import backgrounds as b  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "history" / "candidates"
OUT.mkdir(parents=True, exist_ok=True)
H = {"User-Agent": b.COMMONS_UA}


def search(q):
    params = {"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
              "gsrsearch": f"filetype:bitmap {q}", "gsrlimit": 10, "prop": "imageinfo",
              "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1080}
    r = requests.get(b.COMMONS_API, params=params, timeout=30, headers=H)
    r.raise_for_status()
    pages = sorted((r.json().get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    out = []
    for p in pages:
        info = (p.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata") or {}
        lic = b._strip_html((meta.get("LicenseShortName") or {}).get("value", ""))
        if info.get("mime") in ("image/jpeg", "image/png") and info.get("width", 0) >= 700 \
                and lic.lower().startswith(b.FREE_LICENCES) and b.is_safe(p["title"]):
            out.append({"title": p["title"], "url": info.get("thumburl") or info["url"], "licence": lic,
                        "artist": b._strip_html((meta.get("Artist") or {}).get("value", ""))[:80],
                        "page": info.get("descriptionurl", "")})
    return out[:3]


def get(url):
    for wait in (6, 20, 45, 90):
        time.sleep(wait)
        r = requests.get(url, timeout=60, headers=H)
        if r.status_code != 429:
            r.raise_for_status()
            return r.content
    return None


index = {}
topics = [t for t in json.loads((ROOT / "content" / "topics.json").read_text(encoding="utf-8"))
          if t.get("category") == "samaj"]
for t in topics:
    sheet = []
    for i, scene in enumerate(t["story_scenes"]):
        for alt in [a for a in scene.split("|") if a.startswith("wiki:")]:
            q = alt[5:]
            try:
                cands = search(q)
            except Exception as exc:
                print("search failed", q, exc)
                continue
            for k, c in enumerate(cands):
                name = f"{t['id']}_{i}_{abs(hash(alt)) % 1000}_{k}.jpg"
                data = get(c["url"])
                if not data:
                    print("429", c["title"])
                    continue
                (OUT / name).write_bytes(data)
                index[name] = dict(c, query=q, topic=t["id"], line=i)
                sheet.append(name)
                print("ok", name, c["title"], c["licence"], flush=True)
    if sheet:  # contact sheet: 4 per row, labelled with file name
        tiles = []
        for n in sheet:
            im = Image.open(OUT / n).convert("RGB")
            im.thumbnail((300, 300))
            tile = Image.new("RGB", (300, 330), "white")
            tile.paste(im, (0, 0))
            ImageDraw.Draw(tile).text((4, 305), n.replace(t["id"] + "_", ""), fill="black")
            tiles.append(tile)
        rows = (len(tiles) + 3) // 4
        cs = Image.new("RGB", (1200, rows * 330), "white")
        for j, tile in enumerate(tiles):
            cs.paste(tile, ((j % 4) * 300, (j // 4) * 330))
        cs.save(OUT / f"_sheet_{t['id']}.jpg", quality=70)
    (OUT / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
