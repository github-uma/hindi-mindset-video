"""Free stock-footage backgrounds from Pexels (https://www.pexels.com/api/).

Pexels videos are free to use, including commercially, with no attribution
required. Set PEXELS_API_KEY to turn this on; without it the video maker uses
the plain colour slides.
"""
import os
import random
from pathlib import Path

import requests

API = "https://api.pexels.com/videos/search"
CACHE = Path(__file__).resolve().parent / "output" / "bg_cache"


def enabled():
    return bool(os.environ.get("PEXELS_API_KEY")) and os.environ.get("BACKGROUND", "video") != "slides"


def _best_file(video):
    """Pick a portrait MP4 rendition close to 1080x1920, avoiding huge 4K files."""
    files = [f for f in video.get("video_files", [])
             if f.get("file_type") == "video/mp4" and f.get("width") and f.get("height")]
    portrait = [f for f in files if f["height"] > f["width"] and f["height"] >= 1280]
    pool = portrait or [f for f in files if f["height"] >= 720]
    if not pool:
        return None
    return min(pool, key=lambda f: abs(f["height"] - 1920))


def fetch(query, used_ids, min_seconds=5):
    """Download one background clip for query. Returns a local path or None."""
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        return None
    try:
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
            CACHE.mkdir(parents=True, exist_ok=True)
            path = CACHE / f"pexels_{v['id']}.mp4"
            if not path.exists():
                with requests.get(f["link"], stream=True, timeout=120) as dl:
                    dl.raise_for_status()
                    with open(path, "wb") as out:
                        for chunk in dl.iter_content(1 << 20):
                            out.write(chunk)
            used_ids.add(v["id"])
            return str(path)
    except Exception as exc:  # fall back to colour slide for this line
        print(f"Pexels background for '{query}' failed: {exc}")
    return None
