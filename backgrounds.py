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


def provider():
    if os.environ.get("BACKGROUND", "video") == "slides":
        return None
    if os.environ.get("PIXABAY_API_KEY"):
        return "Pixabay"
    if os.environ.get("PEXELS_API_KEY"):
        return "Pexels"
    return None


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


def fetch_pixabay(query, used_ids, min_seconds=5):
    r = requests.get("https://pixabay.com/api/videos/", timeout=30, params={
        "key": os.environ["PIXABAY_API_KEY"], "q": query[:100], "safesearch": "true",
        "video_type": "film", "per_page": 20})
    r.raise_for_status()
    hits = [h for h in r.json().get("hits", [])
            if h["id"] not in used_ids and h.get("duration", 0) >= min_seconds]
    random.shuffle(hits)
    for h in hits:
        v = h.get("videos", {})
        # medium is ~1920x1080 and always present; small as backup. Skip 4K "large".
        f = v.get("medium") if v.get("medium", {}).get("url") else v.get("small")
        if not f or not f.get("url"):
            continue
        path = _download(f["url"], CACHE / f"pixabay_{h['id']}.mp4")
        used_ids.add(h["id"])
        return path
    return None


def fetch(query, used_ids, min_seconds=5):
    """Download one background clip for query. Returns a local path or None."""
    try:
        if provider() == "Pixabay":
            return fetch_pixabay(query, used_ids, min_seconds)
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
    key = os.environ["PEXELS_API_KEY"]
    r = requests.get(API, headers={"Authorization": key}, timeout=30, params={
        "query": query, "orientation": "portrait", "size": "medium", "per_page": 15})
    r.raise_for_status()
    videos = [v for v in r.json().get("videos", [])
              if v["id"] not in used_ids and v.get("duration", 0) >= min_seconds]
    random.shuffle(videos)
    for v in videos:
        f = _best_file(v)
        if not f:
            continue
        path = _download(f["link"], CACHE / f"pexels_{v['id']}.mp4")
        used_ids.add(v["id"])
        return path
    return None
