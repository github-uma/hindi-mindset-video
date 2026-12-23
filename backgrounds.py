"""Free stock-footage backgrounds from Pixabay or Pexels.

Set PIXABAY_API_KEY (https://pixabay.com/api/docs/, free, shown after login)
or PEXELS_API_KEY. Both sites' footage is free for commercial use. Without a
key the video maker uses plain colour slides.
"""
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
}


def place_ok(text):
    """False when a history clip is tagged with a recognisable foreign/famous place."""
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


def fetch(query, used_ids, min_seconds=5, creator=None):
    """Download one background clip for query. Returns a local path or None."""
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
