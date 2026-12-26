"""Free stock-footage backgrounds from Pixabay or Pexels.

Set PIXABAY_API_KEY (https://pixabay.com/api/docs/, free, shown after login)
or PEXELS_API_KEY. Both sites' footage is free for commercial use. Without a
key the video maker uses plain colour slides.
"""
import json
import os
import random
from pathlib import Path

import requests

API = "https://api.pexels.com/videos/search"
CACHE = Path(__file__).resolve().parent / "output" / "bg_cache"

# Family-friendly guard. Any clip whose tags/description or search term contains
# one of these words is skipped, on top of the site's own safe-search filter.
BLOCKED_WORDS = {
    "sexy", "sex", "sexual", "erotic", "nude", "nudity", "naked", "topless", "bikini",
    "lingerie", "underwear", "bra", "panties", "swimsuit", "swimwear", "beachwear",
    "kiss", "kissing", "romance", "romantic", "couple", "lovers", "love", "date", "dating",
    "bed", "bedroom", "bath", "bathtub", "shower", "sensual", "seductive", "flirt",
    "hot", "body", "skin", "legs", "cleavage", "pole", "stripper", "strip", "club",
    "nightclub", "party", "alcohol", "beer", "wine", "whisky", "cocktail", "drunk",
    "smoking", "cigarette", "vape", "drugs", "weapon", "gun", "blood", "violence",
    "fight", "horror", "religion", "temple", "church", "mosque", "flag", "politics",
}


# Famous places a viewer would recognise as "not India / not that era". History
# episodes ("बदलता समाज", PLACES_CHECK=on) skip any clip tagged with one, so a
# Harappa story never shows the Colosseum. Places of worship are skipped too.
FAMOUS_PLACES = {
    "rome", "roman", "colosseum", "coliseum", "italy", "venice", "florence", "pisa", "prague", "paris",
    "eiffel", "london", "big", "ben", "england", "athens", "acropolis", "greece", "greek", "egypt",
    "pyramid", "pyramids", "sphinx", "petra", "jordan", "angkor", "cambodia", "machu", "picchu", "peru",
    "mexico", "maya", "mayan", "aztec", "york", "liberty", "dubai", "china", "beijing", "japan", "tokyo",
    "kyoto", "spain", "barcelona", "germany", "berlin", "france", "turkey", "istanbul", "russia", "moscow",
    "usa", "america", "american", "europe", "european", "castle", "church", "cathedral", "mosque",
    "temple", "monastery", "chapel", "basilica", "pagoda", "shrine", "stonehenge", "vatican", "taj", "mahal",
    # not places, but wrong for a calm history episode (a wheat field clip once had a tornado)
    "tornado", "storm", "hurricane", "cyclone", "lightning", "disaster", "explosion", "mask", "masked",
    "horror", "zombie", "halloween", "graffiti", "apocalypse",
    # nothing religious in a neutral history episode (a "beads" search once gave a deity statue)
    "buddha", "buddhist", "buddhism", "statue", "god", "goddess", "deity", "idol", "hindu", "hinduism",
    "jesus", "christ", "christian", "cross", "islam", "islamic", "muslim", "sikh", "religion",
    "religious", "prayer", "praying", "worship", "monk", "lama", "guru", "spiritual", "tibet", "tibetan",
    "rosary", "mala",
}


# The nightly serial (serial.py) plays around 1815-1838: skip clips tagged with
# anything modern (ERA_CHECK=on).
MODERN = {
    "car", "cars", "traffic", "phone", "smartphone", "mobile", "laptop", "computer", "keyboard",
    "office", "skyscraper", "skyscrapers", "neon", "airplane", "plane", "train", "metro", "subway",
    "bus", "motorcycle", "bicycle", "bike", "highway", "television", "tv", "digital", "technology",
    "robot", "futuristic", "cyberpunk", "selfie", "headphones", "jeans", "gym", "fitness", "basketball",
    "football", "soccer", "electric", "bulb", "bitcoin", "crypto", "dollar", "dollars", "euro", "yacht",
    "speedboat", "cruise", "container", "cargo", "surfing", "surfer", "cartoon", "anime", "halloween",
    "zombie", "ghost", "skull", "santa", "christmas", "covid", "medical",
    # sea life and divers: a turtle once swam through the escape from the prison
    "turtle", "fish", "fishes", "diver", "diving", "scuba", "snorkeling", "dolphin", "shark", "whale",
    "coral", "jellyfish", "aquarium", "pool", "swimming",
}


def place_ok(text):
    """False when a history clip is tagged with a recognisable foreign/famous place."""
    if os.environ.get("ERA_CHECK") == "on" and _words(text) & MODERN:
        return False
    if os.environ.get("PLACES_CHECK", "off") != "on":
        return True
    words = {w for w in "".join(c.lower() if c.isalnum() else " " for c in text).split()}
    return not (words & FAMOUS_PLACES)


def is_safe(text):
    words = {w for w in "".join(c.lower() if c.isalnum() else " " for c in text).split()}
    return not (words & BLOCKED_WORDS)


def provider():
    if os.environ.get("BACKGROUND", "video") == "slides":
        return None
    if os.environ.get("PIXABAY_API_KEY"):
        return "Pixabay"
    if os.environ.get("PEXELS_API_KEY"):
        return "Pexels"
    return None


def _words(text):
    words = set("".join(c.lower() if c.isalnum() else " " for c in text).split())
    # "coins" matches "coin", "bills" matches "bill"
    return words | {w[:-1] for w in words if len(w) > 3 and w.endswith("s")}


def relevance(query, hit):
    """How many words of the search appear in the clip's own tags."""
    return len(_words(query) & _words(hit.get("tags", "")))


def enabled():
    return provider() is not None


def _download(url, path):
    if not path.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        with requests.get(url, stream=True, timeout=120) as dl:
            dl.raise_for_status()
            with open(path, "wb") as out:
                for chunk in dl.iter_content(1 << 20):
                    out.write(chunk)
    return str(path)


def _pixabay_hits(params):
    r = requests.get("https://pixabay.com/api/videos/", timeout=30, params=params)
    r.raise_for_status()
    return r.json().get("hits", [])


def best_creator(queries):
    """Pixabay user id whose clips match the most scene queries (same actor/series)."""
    if provider() != "Pixabay" or not queries:
        return None
    from collections import Counter
    votes = Counter()
    for q in queries:
        try:
            hits = _pixabay_hits({"key": os.environ["PIXABAY_API_KEY"], "q": q[:100],
                                  "safesearch": "true", "category": "people", "per_page": 50})
        except Exception:
            continue
        for uid in {h["user_id"] for h in hits if is_safe(h.get("tags", ""))}:
            votes[uid] += 1
    return votes.most_common(1)[0][0] if votes else None


def fetch_pixabay(query, used_ids, min_seconds=5, creator=None):
    if not is_safe(query):
        print(f"Skipping unsafe search term: {query}")
        return None
    params = {"key": os.environ["PIXABAY_API_KEY"], "q": query[:100], "safesearch": "true",
              "video_type": "film", "per_page": 20}
    raw = []
    # Real people on screen first (Pixabay "people" category), then any clip.
    if os.environ.get("PEOPLE_FIRST", "on") != "off":
        r = requests.get("https://pixabay.com/api/videos/", timeout=30,
                         params=dict(params, category="people"))
        r.raise_for_status()
        raw = r.json().get("hits", [])
    if not raw:
        r = requests.get("https://pixabay.com/api/videos/", timeout=30, params=params)
        r.raise_for_status()
        raw = r.json().get("hits", [])
    best = max((relevance(query, h) for h in raw), default=0)
    if creator:  # that creator's clips first, keeping the same actor on screen
        try:
            more = _pixabay_hits(dict(params, category="people", per_page=50))
        except Exception:
            more = []
        # ...but only when they match the scene as well as the best clip does,
        # so the picture always fits the line being spoken.
        mine = [h for h in more + raw if h.get("user_id") == creator
                and relevance(query, h) >= best]
        if mine:
            raw = mine
    hits = [h for h in raw
            if h["id"] not in used_ids and h.get("duration", 0) >= min_seconds
            and is_safe(h.get("tags", "") + " " + h.get("pageURL", ""))
            and place_ok(h.get("tags", "") + " " + h.get("pageURL", ""))]
    random.shuffle(hits)
    # Most relevant first: clips whose tags contain the most search words.
    hits.sort(key=lambda h: relevance(query, h), reverse=True)
    for h in hits:
        v = h.get("videos", {})
        # medium is ~1920x1080 and always present; small as backup. Skip 4K "large".
        f = v.get("medium") if v.get("medium", {}).get("url") else v.get("small")
        # Sharper vertical crop: 4K/2K "large" when HQ_FOOTAGE=1 (story style).
        if os.environ.get("HQ_FOOTAGE") == "1" and v.get("large", {}).get("url"):
            f = v["large"]
        if not f or not f.get("url"):
            continue
        path = _download(f["url"], CACHE / f"pixabay_{h['id']}_{f.get('width', 0)}.mp4")
        used_ids.add(h["id"])
        return path
    return None


# Real archive photos for history episodes ("बदलता समाज"): a scene written as
# "wiki:<search>" looks up a free photo on Wikimedia Commons (public domain or
# CC licence, free to use with credit), e.g. a real Mohenjo-daro or Harappan
# seal photo instead of random stock ruins, and slowly zooms into it. Credits
# are collected in CREDITS and added to the caption.
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
COMMONS_UA = ("HindiHistoryShorts/1.1 (non-commercial educational Hindi history videos; "
              "one photo per scene, cached) python-requests")
FREE_LICENCES = ("public domain", "pd", "cc0", "cc by", "cc-by")
CREDITS = []


def _strip_html(text):
    import re
    return re.sub(r"<[^>]+>", "", text or "").strip()


def fetch_commons(query, used_ids, min_seconds=5):
    params = {"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
              "gsrsearch": f"filetype:bitmap {query}", "gsrlimit": 12, "prop": "imageinfo",
              "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1600}
    r = requests.get(COMMONS_API, params=params, timeout=30, headers={"User-Agent": COMMONS_UA})
    r.raise_for_status()
    pages = sorted((r.json().get("query") or {}).get("pages", {}).values(),
                   key=lambda p: p.get("index", 99))
    for p in pages:
        info = (p.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata") or {}
        lic = _strip_html((meta.get("LicenseShortName") or {}).get("value", "")).lower()
        title = p.get("title", "")
        desc = _strip_html((meta.get("ImageDescription") or {}).get("value", ""))[:300]
        if (title in used_ids or info.get("mime") not in ("image/jpeg", "image/png")
                or info.get("width", 0) < 800 or not lic.startswith(FREE_LICENCES)
                or not is_safe(title + " " + desc)):
            continue
        url = info.get("thumburl") or info.get("url")
        img = CACHE / ("commons_" + "".join(c if c.isalnum() else "_" for c in title)[:80] + ".jpg")
        CACHE.mkdir(parents=True, exist_ok=True)
        if not img.exists():
            img.write_bytes(_commons_get(url))
        clip = img.with_suffix(".mp4")
        if not clip.exists():
            _ken_burns(str(img), str(clip), max(20, min_seconds + 2))
        used_ids.add(title)
        artist = _strip_html((meta.get("Artist") or {}).get("value", ""))[:60] or "unknown"
        CREDITS.append(f"{title[5:].rsplit('.', 1)[0][:60]} ({artist}, {lic.upper()})")
        print(f"Commons photo for '{query}': {title} [{lic}]")
        return str(clip)
    return None


def photo_clip(name, min_seconds=5):
    """Slow-zoom clip of a photo kept in assets/history/ (chosen by hand from
    Wikimedia Commons; licence + author in assets/history/credits.json)."""
    folder = Path(__file__).resolve().parent / "assets" / "history"
    img = folder / name
    if not img.exists():
        print(f"Photo missing: {img}")
        return None
    CACHE.mkdir(parents=True, exist_ok=True)
    clip = CACHE / f"photo_{img.stem}.mp4"
    if not clip.exists():
        _ken_burns(str(img), str(clip), max(20, min_seconds + 2))
    try:
        c = json.loads((folder / "credits.json").read_text(encoding="utf-8")).get(name, {})
        CREDITS.append(f"{c.get('title', name)[5:].rsplit('.', 1)[0][:50]} ({c.get('artist', '')[:40]}, "
                       f"{c.get('licence', '')})")
    except Exception:
        pass
    return str(clip)


def _commons_get(url):
    """Wikimedia's image server answers 429 when asked too fast: go slowly and
    wait as it asks (Retry-After), up to about a minute in all."""
    import time
    for wait in (2, 8, 20, 40):
        time.sleep(wait)
        dl = requests.get(url, timeout=60, headers={"User-Agent": COMMONS_UA})
        if dl.status_code != 429:
            dl.raise_for_status()
            return dl.content
        try:
            time.sleep(min(int(dl.headers.get("Retry-After", "0")), 30))
        except ValueError:
            pass
    dl.raise_for_status()


def _ken_burns(img, out, seconds):
    """Whole photo on a blurred copy of itself, with a slow zoom (documentary look)."""
    import subprocess
    frames = int(seconds * 30)
    vf = ("[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=24:2[bg];"
          "[0:v]scale=1080:1920:force_original_aspect_ratio=decrease[fg];"
          "[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1,"
          f"zoompan=z='1+0.12*on/{frames}':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
          ":s=1080x1920:fps=30,format=yuv420p[v]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", "30", "-i", img,
                    "-filter_complex", vf, "-map", "[v]", "-frames:v", str(frames),
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", out], check=True)


# Stories whose old pictures are paintings: colours stay, black-and-white
# drawings get a moonlit tint. Other stories keep the brown old-book look.
PAINTED = {"chandrakanta": ((12, 16, 38), (232, 212, 168))}


def _is_colour(im):
    small = im.convert("HSV").resize((60, 90))
    return sum(s for _, s, _ in small.getdata()) / 5400 > 25


def art_clip(name, min_seconds=5):
    """Moving clip of a book drawing in assets/serial/ (the nightly story): the
    drawing large in the lower part, room for the words above it, slow zoom; a wide
    drawing also glides sideways."""
    import subprocess
    from PIL import Image, ImageEnhance, ImageFilter, ImageOps
    src = Path(__file__).resolve().parent / "assets" / "serial" / name
    if not src.exists():
        print(f"Drawing missing: {src}")
        return None
    CACHE.mkdir(parents=True, exist_ok=True)
    clip = CACHE / ("art_" + name.replace("/", "_").rsplit(".", 1)[0] + ".mp4")
    if clip.exists():
        return str(clip)
    w, h, top, secs = 1080, 1920, 560, 12
    im = Image.open(src).convert("RGB")
    im = im.crop((int(im.width * .02), int(im.height * .02), int(im.width * .98), int(im.height * .94)))  # printed caption
    tint = PAINTED.get(name.split("/")[0])
    if tint:  # these scans have a wider white edge
        im = im.crop((int(im.width * .02), int(im.height * .015), int(im.width * .98), im.height))
    if tint and _is_colour(im):
        im = ImageEnhance.Color(ImageOps.autocontrast(im, cutoff=1, preserve_tone=True)).enhance(1.15)
    else:
        im = ImageOps.colorize(ImageOps.autocontrast(im.convert("L"), cutoff=1), *(tint or ((24, 16, 12), (240, 220, 184))))
    back = ImageOps.fit(im, (w // 4, h // 4)).filter(ImageFilter.GaussianBlur(14))
    back = ImageEnhance.Brightness(back).enhance(.32).resize((w, h))
    scale = max((h - top) / im.height, w / im.width)
    art = im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS)
    art = art.crop((0, 0, art.width, min(art.height, h - top)))
    mask = Image.new("L", art.size, 255)  # soft upper edge, so it melts into the dark
    fade = Image.linear_gradient("L").resize((art.width, 200))
    mask.paste(fade, (0, 0))
    art.putalpha(mask)
    b, a = clip.with_suffix(".b.png"), clip.with_suffix(".a.png")
    back.save(b)
    art.save(a)
    extra, n = art.width - w, secs * 30
    glide = f"-{extra}*(0.15+0.7*n/{n})"
    # painted stories: every second picture slowly pulls back instead of moving in
    zoom = f"1.10-0.10*on/{n}" if tint and sum(map(ord, name)) % 2 else f"1+0.10*on/{n}"
    vf = (f"[0:v][1:v]overlay=x='{glide}':y={h - art.height}:format=auto,scale=2160:3840,"
          f"zoompan=z='{zoom}':d=1:x='iw/2-(iw/zoom/2)':y='ih*0.62-(ih/zoom*0.62)'"
          f":s={w}x{h}:fps=30,format=yuv420p[v]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", "30", "-i", str(b),
                    "-loop", "1", "-framerate", "30", "-i", str(a), "-filter_complex", vf, "-map", "[v]",
                    "-frames:v", str(n), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", str(clip)],
                   check=True)
    b.unlink()
    a.unlink()
    return str(clip)


def fetch(query, used_ids, min_seconds=5, creator=None):
    """Download one background clip for query. Returns a local path or None."""
    if query.startswith("img:"):  # a stored archive photo (assets/history/), credited
        return photo_clip(query[4:].strip(), min_seconds)
    if query.startswith("art:"):  # a drawing from the story's own old book (assets/serial/)
        return art_clip(query[4:].strip(), min_seconds)
    if query.startswith("wiki:"):
        try:
            return fetch_commons(query[5:].strip(), used_ids, min_seconds)
        except Exception as exc:
            print(f"Commons photo for '{query}' failed: {exc}")
            return None
    try:
        if provider() == "Pixabay":
            return fetch_pixabay(query, used_ids, min_seconds, creator)
        if provider() == "Pexels":
            return fetch_pexels(query, used_ids, min_seconds)
    except Exception as exc:  # fall back to colour slide for this line
        print(f"{provider()} background for '{query}' failed: {exc}")
    return None


def _best_file(video):
    """Pick a portrait MP4 rendition close to 1080x1920, avoiding huge 4K files."""
    files = [f for f in video.get("video_files", [])
             if f.get("file_type") == "video/mp4" and f.get("width") and f.get("height")]
    portrait = [f for f in files if f["height"] > f["width"] and f["height"] >= 1280]
    pool = portrait or [f for f in files if f["height"] >= 720]
    if not pool:
        return None
    return min(pool, key=lambda f: abs(f["height"] - 1920))


def fetch_pexels(query, used_ids, min_seconds=5):
    if not is_safe(query):
        print(f"Skipping unsafe search term: {query}")
        return None
    key = os.environ["PEXELS_API_KEY"]
    r = requests.get(API, headers={"Authorization": key}, timeout=30, params={
        "query": query, "orientation": "portrait", "size": "medium", "per_page": 15,
        "safe_search": "true"})
    r.raise_for_status()
    videos = [v for v in r.json().get("videos", [])
              if v["id"] not in used_ids and v.get("duration", 0) >= min_seconds
              and is_safe(v.get("url", ""))]
    random.shuffle(videos)
    for v in videos:
        f = _best_file(v)
        if not f:
            continue
        path = _download(f["link"], CACHE / f"pexels_{v['id']}.mp4")
        used_ids.add(v["id"])
        return path
    return None
