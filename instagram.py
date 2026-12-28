"""Copy each Facebook post to Instagram once Facebook has published it.

Instagram's API can't schedule posts, so this runs a few minutes after each
slot (13:35, 20:35 Reels and the 09:05 card, IST): it finds Facebook posts that
went live in the last IG_LOOKBACK_HOURS (default 36) and aren't on Instagram
yet, and posts them there with the same caption. Reels go to Instagram as
Reels (also shown in the feed); cards (1080x1350) as photo posts.

Needs the same FB_PAGE_ID / FB_PAGE_TOKEN, with instagram_basic and
instagram_content_publish added, and an Instagram professional account
linked to the Page. IG_USER_ID is optional (found from the Page).
IG_POST=off turns it off.

    python instagram.py            # post what's missing
    python instagram.py --check    # only show what would be posted
"""
import argparse
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

import serial

ROOT = Path(__file__).resolve().parent
STATE = ROOT / "ig_state.json"
V = os.environ.get("FB_API_VERSION", "v26.0")
G = f"https://graph.facebook.com/{V}"


def _get(path, **params):
    params["access_token"] = os.environ["FB_PAGE_TOKEN"]
    r = requests.get(f"{G}/{path}", params=params, timeout=60).json()
    if "error" in r:
        raise RuntimeError(r["error"].get("message", r))
    return r


def _post(path, **data):
    data["access_token"] = os.environ["FB_PAGE_TOKEN"]
    r = requests.post(f"{G}/{path}", data=data, timeout=120).json()
    if "error" in r:
        e = r["error"]
        raise RuntimeError(e.get("error_user_msg") or e.get("message") or r)
    return r


def ig_user_id():
    if os.environ.get("IG_USER_ID"):
        return os.environ["IG_USER_ID"]
    r = _get(os.environ["FB_PAGE_ID"], fields="instagram_business_account")
    ig = (r.get("instagram_business_account") or {}).get("id")
    if not ig:
        raise RuntimeError("No Instagram professional account is linked to the Page")
    return ig


def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    since = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    return {"since": since, "done": {}, "tries": {}}


def _read(name):
    f = ROOT / name
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def due(now, st):
    """Facebook posts whose time has passed (inside the lookback) and that
    aren't on Instagram yet: [(kind, fb_id, slot_time)]."""
    back = now - timedelta(hours=float(os.environ.get("IG_LOOKBACK_HOURS") or 36))
    if st.get("since"):  # never copy posts from before Instagram was switched on
        back = max(back, datetime.fromisoformat(st["since"]))
    out = []
    for p in _read("state.json").get("posted", []):
        t, fid = p.get("slot_time"), p.get("reel_id")
        if p.get("serial"):  # story parts go strictly in order, see below
            continue
        if t and fid and back <= datetime.fromisoformat(t) <= now:
            out.append(("reel", fid, t))
    for h in _read("poster_state.json").get("history", []):
        t, fid = h.get("at"), h.get("id")
        if t and fid and back <= datetime.fromisoformat(t) <= now:
            out.append(("card", fid, t))
    tries = st.get("tries", {})
    out = [d for d in out if d[1] not in st["done"] and tries.get(d[1], 0) < 4]
    # Only the oldest missing part of each story, for as long as it takes: the
    # next part must never appear before it.
    for part in serial.waiting(_read("state.json").get("posted", []), st["done"], now):
        out.append(("reel", part["reel_id"], part["slot_time"]))
        if tries.get(part["reel_id"], 0) >= 4:
            print(f"::warning::Instagram: {part['id']} failed {tries[part['reel_id']]} times, later parts wait")
    return sorted(out, key=lambda d: d[2])


def _wait_ready(container, kind):
    """Instagram fetches and processes the media first; poll until done."""
    for _ in range(60 if kind == "reel" else 12):
        s = _get(container, fields="status_code,status")
        code = s.get("status_code")
        if code == "FINISHED":
            return
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram couldn't process the media: {s.get('status')}")
        time.sleep(10)
    raise RuntimeError("Instagram took too long to process the media")


def record_for(fid):
    """What we saved about this post when it was scheduled."""
    for p in _read("state.json").get("posted", []):
        if p.get("reel_id") == fid:
            return p
    return next((h for h in _read("poster_state.json").get("history", []) if h.get("id") == fid), {})


def own_card(fid):
    """Public URL of the Instagram version of a card (poster.save_instagram), or None."""
    path = record_for(fid).get("ig_image")
    if not path or not (ROOT / path).exists():
        return None
    repo = os.environ.get("GITHUB_REPOSITORY") or "github-uma/hindi-mindset-video"
    return f"https://raw.githubusercontent.com/{repo}/main/{path}"


def media_for(kind, fid):
    """(public media URL, caption) of a published Facebook post, or None if
    Facebook hasn't published it yet."""
    if kind == "reel":
        r = _get(fid, fields="source,description,status")
        if not r.get("source") or (r.get("status") or {}).get("video_status") not in (None, "ready"):
            return None
        return r["source"], r.get("description", "")
    r = _get(fid, fields="is_published,message,full_picture,attachments{target{id}}")
    if not r.get("is_published"):
        return None
    url = r.get("full_picture")
    try:  # the original photo, not Facebook's resized preview
        pid = r["attachments"]["data"][0]["target"]["id"]
        imgs = _get(pid, fields="images").get("images") or []
        if imgs:
            url = max(imgs, key=lambda i: i.get("width", 0))["source"]
    except (KeyError, IndexError, RuntimeError):
        pass
    return (url, r.get("message", "")) if url else None


def upload_reel(ig, url, caption, poll=None):
    """Download the Reel from Facebook, then send the bytes to Instagram
    (resumable upload). Asking Instagram to fetch Facebook's own video URL
    fails with error 2207076."""
    import tempfile
    tmp = Path(tempfile.mkdtemp()) / "reel.mp4"
    with requests.get(url, stream=True, timeout=300) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    if poll:  # the quiz (riddle.py): choices as buttons. Refused? Then it goes without them.
        try:
            c = send_reel(ig, tmp, caption, poll_attachment=poll)
            _wait_ready(c["id"], "reel")
            return c
        except Exception as exc:
            print(f"  reel with poll failed, sending it without: {exc}")
    return send_reel(ig, tmp, caption)


def send_reel(ig, tmp, caption, **extra):
    """A video file on this machine -> an Instagram container, not public yet."""
    c = _post(f"{ig}/media", media_type="REELS", upload_type="resumable",
              caption=caption, share_to_feed="true", **extra)
    size = Path(tmp).stat().st_size
    with open(tmp, "rb") as f:
        up = requests.post(c.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{V}/{c['id']}",
                           headers={"Authorization": f"OAuth {os.environ['FB_PAGE_TOKEN']}",
                                    "offset": "0", "file_size": str(size)}, data=f, timeout=600)
    if not up.ok or not up.json().get("success", True):
        raise RuntimeError(f"Instagram upload failed: {up.status_code} {up.text[:200]}")
    return c


FB_CTA = re.compile(r"(हमारे )?पेज को फ़ॉलो (करें|कीजिए)")


def ig_caption(caption):
    """Facebook captions ask to follow the Page; on Instagram ask to follow
    the account instead."""
    caption = re.sub(rf"^{serial.PREV_MARK}.*\n?", "", caption, flags=re.M)  # a Facebook link
    return FB_CTA.sub(r"हमें Instagram पर फ़ॉलो \2", caption)


def already_on_ig(ig, caption):
    """Guard against double posts (two runs copying the same post at once):
    if one of the last few Instagram posts has the same caption start, return
    its id instead of posting again."""
    try:
        recent = _get(f"{ig}/media", fields="id,caption", limit=8).get("data", [])
    except Exception:
        return None
    head = caption[:160]
    return next((m["id"] for m in recent if (m.get("caption") or "")[:160] == head), None)


def card_container(ig, own, fb_url, caption):
    """Card with our Instagram name (own), else the Facebook card."""
    if own:
        try:
            c = _post(f"{ig}/media", image_url=own, caption=caption)
            _wait_ready(c["id"], "card")
            return c
        except Exception as exc:
            print(f"  own card failed, using the Facebook one: {exc}")
    return _post(f"{ig}/media", image_url=fb_url, caption=caption)


def post_one(ig, kind, fid):
    m = media_for(kind, fid)
    if not m:
        return None
    url, caption = m
    import rules  # family-safe, all-account links, like + comment + follow, 2,200 chars
    import apps
    rec = record_for(fid)
    name = apps.poster_type(rec.get("kind")) if kind == "card" else apps.video_type(rec.get("category"))
    caption = rules.finalize(ig_caption(caption), "instagram", name, poster=kind == "card")
    dup = already_on_ig(ig, caption)
    if dup:
        print(f"  {kind} {fid}: same caption already on Instagram ({dup}), not posting again")
        return dup
    if kind == "reel":
        c = upload_reel(ig, url, caption, rec.get("poll"))
    else:
        c = card_container(ig, own_card(fid), url, caption)
    _wait_ready(c["id"], kind)
    res = _post(f"{ig}/media_publish", creation_id=c["id"])
    if res.get("caption_add_on_attachment_status"):  # only sent when the poll did not attach
        print(f"::warning::Instagram posted {fid} without its poll: {res['caption_add_on_attachment_status']}")
    return res["id"]


def sync(now=None, check=False):
    if os.environ.get("IG_POST", "on") == "off":
        print("Instagram posting is off (IG_POST=off)")
        return 0
    now = now or datetime.now(timezone.utc)
    first = not STATE.exists()
    st = load_state()
    if first:  # remember when Instagram copying started
        STATE.write_text(json.dumps(st, indent=1), encoding="utf-8")
    todo = due(now, st)
    print(f"Instagram: {len(todo)} post(s) to copy")
    if check or not todo:
        for d in todo:
            print("  ", d)
        return 0
    try:
        ig = ig_user_id()
    except Exception as exc:
        print(f"Instagram skipped: {exc}")
        return 0
    failed = 0
    for kind, fid, t in todo:
        try:
            media_id = post_one(ig, kind, fid)
            if media_id is None:
                print(f"  {kind} {fid} ({t}): not live on Facebook yet, later")
                continue
            st["done"][fid] = media_id
            print(f"  {kind} {fid} ({t}) -> Instagram {media_id}")
        except Exception as exc:
            failed += 1
            st.setdefault("tries", {})[fid] = st.get("tries", {}).get(fid, 0) + 1
            print(f"  {kind} {fid} ({t}) failed: {exc}")
        STATE.write_text(json.dumps(st, indent=1), encoding="utf-8")
    # keep the file small
    if len(st["done"]) > 300:
        st["done"] = dict(list(st["done"].items())[-200:])
        STATE.write_text(json.dumps(st, indent=1), encoding="utf-8")
    return failed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    try:
        from make_video import load_env
        load_env()
    except Exception:
        pass
    sync(check=a.check)


if __name__ == "__main__":
    main()
