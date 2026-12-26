"""YouTube uploads. Every Short is its own cut that asks viewers to subscribe
(yt_short.py, bhajan.py, serial.py, story_daily.py, through schedule_short() / upload()).

Copying the Facebook Reel itself is off, because that video asks people to
follow (user's rule, Dec 25 2026: YouTube gets YouTube asks only). A Short that
could not be uploaded is made again by schedule_ahead.fill_shorts() on its next
run. YT_COPY=on brings the copying below back.

The copy runs in the same workflow as instagram.py (a few minutes after the 13:35 and
20:35 IST Reels, plus the 23:10 catch-up). It finds Reels that went live in
the last YT_LOOKBACK_HOURS (default 36) and aren't on YouTube yet, downloads
the video from Facebook and uploads it with the YouTube Data API v3 (free
quota: 10,000 units a day; one upload uses at most 1,600, two a day are made).

The video is marked as altered/synthetic content (YouTube's AI label) and the
description keeps the Facebook caption, which already carries the AI note.

Needs repo secrets YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN (OAuth
client + refresh token with the youtube.upload scope). Without them the step
just says so and exits. YT_POST=off turns it off. YT_PRIVACY (default public)
sets the privacy; uploads from an API project that hasn't passed Google's free
audit are forced to private by YouTube until the audit is approved.

    python youtube.py            # upload what's missing
    python youtube.py --check    # only show what would be uploaded
"""
import argparse
import json
import os
import re
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

import instagram  # reuse the Facebook helpers

ROOT = Path(__file__).resolve().parent
STATE = ROOT / "yt_state.json"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3/videos"


def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    since = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    return {"since": since, "done": {}, "tries": {}}


def access_token():
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": os.environ["YT_CLIENT_ID"],
        "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ["YT_REFRESH_TOKEN"],
        "grant_type": "refresh_token",
    }, timeout=60).json()
    if "access_token" not in r:
        raise RuntimeError(f"Google sign-in failed: {r.get('error_description') or r}")
    return r["access_token"]


def due(now, st):
    back = now - timedelta(hours=float(os.environ.get("YT_LOOKBACK_HOURS") or 36))
    if st.get("since"):  # never copy Reels from before YouTube was switched on
        back = max(back, datetime.fromisoformat(st["since"]))
    out = []
    for p in instagram._read("state.json").get("posted", []):
        t, fid = p.get("slot_time"), p.get("reel_id")
        if p.get("serial"):  # serial.py uploads the story parts, in order
            continue
        if p.get("yt_id"):  # already scheduled on YouTube as its own Short
            continue
        if t and fid and back <= datetime.fromisoformat(t) <= now:
            out.append((fid, t, p.get("id")))
    tries = st.get("tries", {})
    return [d for d in sorted(out, key=lambda d: d[1])
            if d[0] not in st["done"] and tries.get(d[0], 0) < 4]


def topic(tid):
    import hooks
    data = instagram._read("content/topics.json")
    items = data if isinstance(data, list) else data.get("topics", [])
    t = next((x for x in items if x.get("id") == tid), {})
    return hooks.apply(t) if t else t


def _clean(s):
    return s.replace("<", "").replace(">", "")  # YouTube rejects angle brackets


def metadata(tid, caption):
    tp = topic(tid)
    first = next((l for l in caption.splitlines() if l.strip()), "")
    title = (tp.get("title") or first or "मन की बात").strip()
    title = _clean(title)[:90].rstrip() + " #Shorts"
    desc = re.sub(r"(रोज़ ऐसी काम की बातों के लिए )?(हमारे )?पेज को फ़ॉलो (करें|कीजिए)[^\n]*",
                  "👍 लाइक करें, 💬 कमेंट में राय लिखें और 🔔 चैनल को सब्सक्राइब करें",
                  _clean(caption))[:4900]
    if "#Shorts" not in desc:
        desc += "\n\n#Shorts"
    tags = [h.lstrip("#") for h in tp.get("hashtags", []) + re.findall(r"#([^\s#]+)", caption)]
    tags = list(dict.fromkeys(t for t in tags if t))[:15]
    return {
        "snippet": {"title": title, "description": desc, "tags": tags,
                    "categoryId": "27", "defaultLanguage": "hi",
                    "defaultAudioLanguage": "hi"},
        "status": {"privacyStatus": os.environ.get("YT_PRIVACY") or "public",
                   "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": True,
                   "embeddable": True},
    }


def trendify(meta, topic):
    """Copy what works in this group's trending Shorts (yt_trends.py): up to 2
    of its shared hashtags in the title and its shared tags in the hidden tags.
    Only the same group's trends are used, so the words still fit the video."""
    try:
        import yt_trends
        sn = meta["snippet"]
        title = sn["title"]
        for h in yt_trends.title_tags(topic):
            if h.lower() in title.lower():
                continue
            new = title.replace(" #Shorts", f" {h} #Shorts") if " #Shorts" in title else f"{title} {h}"
            if len(new) <= 100:
                title = new
        sn["title"] = title
        tags = list(dict.fromkeys((sn.get("tags") or []) + yt_trends.extra_tags(topic)))
        while tags and sum(len(t) + 3 for t in tags) > 450:  # YouTube's 500-character tag limit
            tags.pop()
        sn["tags"] = tags
    except Exception as exc:  # never block an upload over trends
        print(f"  trend tags skipped: {exc}")
    return meta


def upload(token, path, meta):
    import rules, safety  # family-safe, all-account links, like + comment + subscribe
    sn = meta["snippet"]
    if safety.problems(sn["title"]):
        raise rules.RuleBroken(f"YouTube title failed the family-safe check: {safety.problems(sn['title'])}")
    sn["description"] = _clean(rules.finalize(sn["description"], "youtube"))
    size = path.stat().st_size
    start = requests.post(
        UPLOAD, params={"uploadType": "resumable", "part": "snippet,status"},
        headers={"Authorization": f"Bearer {token}",
                 "Content-Type": "application/json; charset=UTF-8",
                 "X-Upload-Content-Type": "video/mp4",
                 "X-Upload-Content-Length": str(size)},
        data=json.dumps(meta), timeout=60)
    if not start.ok:
        raise RuntimeError(f"YouTube refused the upload: {start.status_code} {start.text[:300]}")
    with open(path, "rb") as f:
        r = requests.put(start.headers["Location"], data=f, timeout=900,
                         headers={"Authorization": f"Bearer {token}",
                                  "Content-Type": "video/mp4"})
    if not r.ok:
        raise RuntimeError(f"YouTube upload failed: {r.status_code} {r.text[:300]}")
    v = r.json()
    return v["id"], (v.get("status") or {}).get("privacyStatus")


def enabled():
    return os.environ.get("YT_POST", "on") != "off" and all(
        os.environ.get(k) for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))


def schedule_short(path, topic, publish_at):
    """Upload the YouTube cut (yt_short.py) right away, set to go public at
    publish_at (same minute as the Facebook Reel). Returns the video id."""
    import yt_short
    meta = metadata(topic["id"], "")
    meta["snippet"]["title"] = yt_short.title(topic)
    meta["snippet"]["description"] = yt_short.description(topic)[:4900]
    if topic.get("_serial"):  # nightly story part
        import serial
        meta["snippet"]["title"], meta["snippet"]["description"] = serial.youtube_text(topic)
        meta["snippet"]["tags"] = [h.lstrip("#") for h in __import__("captions").hashtags(topic)]
        trendify(meta, {"id": topic["id"], "group": "kahani"})
    else:
        trendify(meta, topic)
    meta["status"]["privacyStatus"] = "private"
    meta["status"]["publishAt"] = publish_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    import safety
    text = meta["snippet"]["title"] + " " + meta["snippet"]["description"]
    if not safety.is_clean(text):
        raise RuntimeError(f"YouTube text failed the family-safe check: {safety.problems(text)}")
    vid, _ = upload(access_token(), Path(path), meta)
    return vid


def delete(vid):
    r = requests.delete("https://www.googleapis.com/youtube/v3/videos", params={"id": vid},
                        headers={"Authorization": f"Bearer {access_token()}"}, timeout=60)
    print(f"  removed YouTube video {vid}: {r.status_code}")


def post_one(token, fid, tid):
    m = instagram.media_for("reel", fid)
    if not m:
        return None
    url, caption = m
    import safety
    if not safety.is_clean(caption):
        raise RuntimeError(f"caption failed the family-safe check: {safety.problems(caption)}")
    tmp = Path(tempfile.mkdtemp()) / "short.mp4"
    with requests.get(url, stream=True, timeout=300) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    return upload(token, tmp, trendify(metadata(tid, caption), topic(tid) or {"id": tid}))


def sync(now=None, check=False):
    if os.environ.get("YT_POST", "on") == "off":
        print("YouTube posting is off (YT_POST=off)")
        return 0
    if not all(os.environ.get(k) for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")):
        print("YouTube skipped: YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN not set")
        return 0
    if os.environ.get("YT_COPY", "off") != "on":
        print("YouTube gets its own Shorts from the scheduling run, Facebook Reels are not copied")
        return 0
    now = now or datetime.now(timezone.utc)
    first = not STATE.exists()
    st = load_state()
    if first:
        STATE.write_text(json.dumps(st, indent=1), encoding="utf-8")
    todo = due(now, st)
    print(f"YouTube: {len(todo)} Reel(s) to copy")
    if check or not todo:
        for d in todo:
            print("  ", d)
        return 0
    token = access_token()
    failed = 0
    for fid, t, tid in todo:
        try:
            res = post_one(token, fid, tid)
            if res is None:
                print(f"  {fid} ({t}): not live on Facebook yet, later")
                continue
            vid, privacy = res
            st["done"][fid] = vid
            print(f"  {fid} ({t}) -> https://youtube.com/shorts/{vid} ({privacy})")
        except Exception as exc:
            failed += 1
            st.setdefault("tries", {})[fid] = st.get("tries", {}).get(fid, 0) + 1
            print(f"  {fid} ({t}) failed: {exc}")
            if "quotaExceeded" in str(exc):
                break
        STATE.write_text(json.dumps(st, indent=1), encoding="utf-8")
    if len(st["done"]) > 300:
        st["done"] = dict(list(st["done"].items())[-200:])
    STATE.write_text(json.dumps(st, indent=1), encoding="utf-8")
    return failed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--since", help="ISO time to start copying from (first run only)")
    a = ap.parse_args()
    try:
        from make_video import load_env
        load_env()
    except Exception:
        pass
    if a.since and not STATE.exists():
        STATE.write_text(json.dumps({"since": a.since, "done": {}, "tries": {}}, indent=1),
                         encoding="utf-8")
    sync(check=a.check)


if __name__ == "__main__":
    main()
