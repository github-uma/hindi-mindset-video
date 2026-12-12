"""Prepare posts in advance and let Facebook publish them exactly on time.

For every posting slot in the next AHEAD_HOURS (default 48) that isn't
prepared yet, this renders the video (or poster) now and uploads it to
Facebook as a SCHEDULED Reel / photo. Facebook then publishes it at the exact
minute, so a late GitHub run can't delay a post.

    python schedule_ahead.py            # prepare and schedule
    python schedule_ahead.py --plan     # only list the slots that need work

Slots (IST): videos 08:05, 13:35, 20:35 · poster 09:05. Change with
VIDEO_SLOTS / POSTER_SLOTS (comma list of HH:MM). Stories can't be scheduled
by Facebook, so this mode posts Reels and photos only.
"""
import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import growth
from growth import IST

MIN_LEAD = timedelta(minutes=20)  # Facebook needs at least ~10 min lead time


def slots(kind, now, ahead_h):
    env = {"video": ("VIDEO_SLOTS", "08:05,13:35,20:35"), "poster": ("POSTER_SLOTS", "09:05")}[kind]
    times = [t.strip() for t in os.environ.get(env[0], env[1]).split(",") if t.strip()]
    start, end = now + MIN_LEAD, now + timedelta(hours=ahead_h)
    day = start.astimezone(IST).date()
    out = []
    while True:
        for t in times:
            h, m = map(int, t.split(":"))
            dt = datetime(day.year, day.month, day.day, h, m, tzinfo=IST)
            if start <= dt <= end:
                out.append(dt)
        if datetime(day.year, day.month, day.day, tzinfo=IST) > end:
            return sorted(out)
        day += timedelta(days=1)


def _read(name, default):
    from pathlib import Path
    f = Path(__file__).resolve().parent / name
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else default


def todo(now, ahead_h):
    """Stdlib only, so the workflow can check before installing video tools."""
    state = _read("state.json", {"posted": []})
    done_v = {p.get("slot_time") for p in state["posted"]}
    pstate = _read("poster_state.json", {})
    done_p = set(pstate.get("scheduled", []))
    return ([s for s in slots("video", now, ahead_h) if s.isoformat() not in done_v],
            [s for s in slots("poster", now, ahead_h) if s.isoformat() not in done_p])


def schedule_video(slot_time):
    from make_video import ROOT, load_topics, make_video, build_description
    from post_facebook import _rupload
    from run_daily import load_state, STATE
    topics, state = load_topics(), load_state()
    done = {p["id"] for p in state["posted"] if p.get("published", True)}
    left = [t for t in topics if t["id"] not in done] or topics
    topic = growth.pick_topic(left, now=slot_time)
    counts = state.setdefault("counts", {})
    cat = growth.category(topic)
    topic = dict(topic, _hook=growth.hook(topic, counts.get("hook", 0)),
                 _series=growth.series_title(topic, counts.get(cat, 0) + 1))
    if os.environ.get("MIX", "on") != "off":
        os.environ["STYLE"], os.environ["BACKGROUND"] = growth.mix_for(slot_time)
    else:
        os.environ["STYLE"] = growth.style_for(slot_time)
    print(f"[{slot_time:%a %d %b %H:%M} IST] {topic['id']} | style {os.environ['STYLE']}", flush=True)
    mp4 = make_video(topic, ROOT / "output", os.environ.get("TTS_ENGINE", "edge"),
                     os.environ.get("TTS_VOICE", "hi-IN-MadhurNeural"))
    desc = build_description(topic)
    r = _rupload(os.environ["FB_PAGE_ID"], os.environ["FB_PAGE_TOKEN"], "video_reels", str(mp4),
                 {"video_state": "SCHEDULED", "description": desc,
                  "scheduled_publish_time": str(int(slot_time.timestamp()))})
    print(f"  scheduled reel {r.get('video_id')}: {r.get('message', r)}", flush=True)
    try:
        from post_facebook import mark_ai
        if r.get("video_id"):
            mark_ai(r["video_id"])
    except Exception as exc:
        print(f"  AI label skipped: {exc}")
    record = {"id": topic["id"], "at": slot_time.astimezone(timezone.utc).isoformat(),
              "slot_time": slot_time.isoformat(), "scheduled": True,
              "category": cat, "hook": topic["_hook"], "style": os.environ.get("STYLE", "slides"),
              "slot": growth.slot(slot_time), "published": True, "reel_id": r.get("video_id")}
    counts["hook"] = counts.get("hook", 0) + 1
    counts[cat] = counts.get(cat, 0) + 1
    state["posted"].append(record)
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        import share
        share.write_share_files(topic["title"], f"https://www.facebook.com/reel/{record['reel_id']}")
    except Exception as exc:
        print(f"  share text skipped: {exc}")


def redo_videos(now, ahead_h):
    """Delete already-scheduled (not yet published) Reels in the window so they
    get rendered again with the current settings. Only slots 40+ min away."""
    import requests
    from post_facebook import api_version
    from run_daily import load_state, STATE
    state = load_state()
    keep, n = [], 0
    for p in state["posted"]:
        st = p.get("slot_time")
        if st and p.get("scheduled"):
            t = datetime.fromisoformat(st)
            if now + timedelta(minutes=40) <= t <= now + timedelta(hours=ahead_h):
                if p.get("reel_id"):
                    r = requests.delete(f"https://graph.facebook.com/{api_version()}/{p['reel_id']}",
                                        params={"access_token": os.environ["FB_PAGE_TOKEN"]}, timeout=60)
                    print(f"  removed old scheduled reel {p['reel_id']} ({st}): {r.status_code} {r.text[:120]}")
                n += 1
                continue
        keep.append(p)
    state["posted"] = keep
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Redo: {n} scheduled videos will be made again")


def schedule_poster(slot_time):
    import requests
    import poster
    from make_video import HINDI_BLOCKED
    from post_facebook import api_version, check
    quotes = json.loads((poster.ROOT / "content" / "quotes.json").read_text(encoding="utf-8"))
    st = json.loads(poster.STATE.read_text(encoding="utf-8")) if poster.STATE.exists() else {"next": 0}
    idx = st.get("next", 0) % len(quotes)
    q = quotes[idx]
    if any(w in q["text"] for w in HINDI_BLOCKED):
        st["next"] = idx + 1
        poster.STATE.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
        return
    out = poster.ROOT / "output" / f"poster_{slot_time:%Y%m%d}.jpg"
    out.parent.mkdir(exist_ok=True)
    poster.make_poster(q, idx, out)
    url = f"https://graph.facebook.com/{api_version()}/{os.environ['FB_PAGE_ID']}/photos"
    with open(out, "rb") as f:
        res = check(requests.post(url, data={
            "access_token": os.environ["FB_PAGE_TOKEN"], "message": poster.caption(q),
            "published": "false", "scheduled_publish_time": str(int(slot_time.timestamp()))},
            files={"source": ("poster.jpg", f, "image/jpeg")}, timeout=120))
    print(f"[{slot_time:%a %d %b %H:%M} IST] poster {idx} scheduled: {res}", flush=True)
    from PIL import Image
    (poster.ROOT / "share").mkdir(exist_ok=True)
    Image.open(out).save(poster.ROOT / "share" / "latest_poster.jpg", quality=80)
    st["next"] = idx + 1
    st.setdefault("scheduled", []).append(slot_time.isoformat())
    st["scheduled"] = st["scheduled"][-60:]
    st["last"] = {"index": idx, "id": res.get("id"), "at": slot_time.isoformat()}
    poster.STATE.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", action="store_true")
    a = ap.parse_args()
    redo = os.environ.get("REDO_VIDEOS") == "1"
    ahead = float(os.environ.get("AHEAD_HOURS") or 48)
    vids, posters = todo(datetime.now(timezone.utc), ahead)
    print(f"Need: {len(vids)} videos, {len(posters)} posters (next {ahead:.0f} h)")
    for s in vids + posters:
        print(f"  {s:%a %d %b %H:%M} IST")
    if a.plan:
        # For the workflow: skip installing video tools when nothing is due.
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as f:
                f.write(f"work={'yes' if vids or posters or redo else 'no'}\n")
        return
    from make_video import load_env
    load_env()
    if os.environ.get("REDO_VIDEOS") == "1":
        redo_videos(datetime.now(timezone.utc), ahead)
        vids, posters = todo(datetime.now(timezone.utc), ahead)
    failed = 0
    for s in posters:
        try:
            schedule_poster(s)
        except Exception as exc:
            failed += 1
            print(f"Poster for {s} failed: {exc}")
    for s in vids:
        try:
            schedule_video(s)
        except Exception as exc:
            failed += 1
            print(f"Video for {s} failed: {exc}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
