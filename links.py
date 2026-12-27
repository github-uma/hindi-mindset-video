"""Links to all our accounts, added to every caption so people on one app can
find the others. Override with repo variables FB_LINK / IG_LINK / YT_LINK."""
import functools
import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HEAD = "📲 महान लोगों की सीख के सभी अकाउंट:"  # the Page name is in every caption this way
FB_USERNAME = "mahanlogonkiseekh"  # the Page's username
OLD_FB_USERNAMES = ("parivartanshala",)  # until Dec 27 2026; this address no longer opens
YT_DEFAULT = "https://www.youtube.com/@umashanker7834"  # used when the lookup fails


@functools.lru_cache(maxsize=1)
def youtube_link():
    if os.environ.get("YT_LINK"):
        return os.environ["YT_LINK"]
    try:  # find the channel from any of our uploaded videos (public oEmbed, no key)
        import requests
        ids = list(json.loads((ROOT / "yt_state.json").read_text()).get("done", {}).values())
        for vid in reversed(ids[-5:]):
            r = requests.get("https://www.youtube.com/oembed",
                             params={"url": f"https://www.youtube.com/watch?v={vid}", "format": "json"}, timeout=10)
            if r.ok and r.json().get("author_url"):
                return r.json()["author_url"]
    except Exception:
        pass
    return YT_DEFAULT


def current(text):
    """Point any old address of our Page in a caption at the current one, and
    swap the old brand hashtag for the new one."""
    text = re.sub(r"#Parivartanshala\b", "#MahanLogonKiSeekh", text)
    old = "|".join(map(re.escape, OLD_FB_USERNAMES))
    return re.sub(rf"((?:facebook|fb)\.com/)(?:{old})(?![\w.-])", rf"\g<1>{FB_USERNAME}", text)


def follow_links():
    fb = os.environ.get("FB_LINK") or f"https://www.facebook.com/{FB_USERNAME}"
    ig = os.environ.get("IG_LINK") or "https://www.instagram.com/umashanker4340"
    return "\n".join([HEAD, f"Facebook: {fb}", f"Instagram: {ig}", f"YouTube: {youtube_link()}"])
