"""Prepare posts in advance and let Facebook publish them exactly on time.

For every posting slot in the next AHEAD_HOURS (default 48) that isn't
prepared yet, this renders the video (or poster) now and uploads it to
Facebook as a SCHEDULED Reel / photo. Facebook then publishes it at the exact
minute, so a late GitHub run can't delay a post.

    python schedule_ahead.py            # prepare and schedule
    python schedule_ahead.py --plan     # only list the slots that need work

Slots (IST): bhakti verse 06:05 (BHAJAN_SLOTS, bhajan.py) · finance story 06:35 (FINANCE_SLOTS) · business strategy case 07:35 (STRATEGY_SLOTS) · society-change history 18:35 (SAMAJ_SLOTS) · videos 13:35, 20:35 (20:35 = nightly story part while that serial runs, serial.py) · second story serial 21:35 (only while it has parts left) · poster 09:05 (cut from ~10 posts/day on Dec 12:
each post reached about 1 person, so volume was only diluting the Page). Change with
VIDEO_SLOTS / POSTER_SLOTS (comma list of HH:MM). Stories can't be scheduled
by Facebook, so this mode posts Reels and photos only.
"""
import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import growth
import serial
from growth import IST

MIN_LEAD = timedelta(minutes=20)  # Facebook needs at least ~10 min lead time

# Extra cards on fixed days only, to reach a Facebook weekly "new public posts"
# target. Past dates do nothing, so this needs no switching off.
EXTRA_POSTERS = {
    "2026-12-24": ["12:05", "17:05"],
    "2026-12-25": ["12:05", "17:05"],
    "2026-12-26": ["12:05", "17:05"],
}

# Daily quiz (riddle.py), every evening from this day on, at the same time on all
# three apps (user's ask, Dec 28 2026). QUIZ=off stops it.
QUIZ_TIME, QUIZ_FROM = "20:05", "2026-12-28"


def quiz_on(day):
    return os.environ.get("QUIZ", "on") != "off" and day >= QUIZ_FROM


def quiz_for(when):
    """(today's question, yesterday's or None), in file order, then from the start."""
    from datetime import date
    every = _read("content/riddles.json", [])
    n = (when.astimezone(IST).date() - date.fromisoformat(QUIZ_FROM)).days
    return every[n % len(every)], every[(n - 1) % len(every)] if n > 0 else None


def extra_times(day):
    return EXTRA_POSTERS.get(day, []) + ([QUIZ_TIME] if quiz_on(day) else [])


def slots(kind, now, ahead_h):
    times = growth.poster_times() if kind == "poster" else [
        t.strip() for t in os.environ.get("VIDEO_SLOTS", "13:35,20:35").split(",") if t.strip()]
    if kind == "video":
        # growth only (stdlib): this also runs in the plan step, before numpy is installed
        times += (growth.finance_slots() + growth.strategy_slots() + growth.bhajan_slots()
                  + growth.samaj_slots())
        times += [t for t in serial.slot_times() if t not in times]
    start, end = now + MIN_LEAD, now + timedelta(hours=ahead_h)
    day = start.astimezone(IST).date()
    out = []
    while True:
        extra = extra_times(day.isoformat()) if kind == "poster" else []
        for t in times + extra:
            h, m = map(int, t.split(":"))
            dt = datetime(day.year, day.month, day.day, h, m, tzinfo=IST)
            if start <= dt <= end and not growth.paused(dt):
                out.append(dt)
        if datetime(day.year, day.month, day.day, tzinfo=IST) > end:
            return sorted(out)
        day += timedelta(days=1)


def _read(name, default):
    from pathlib import Path
    f = Path(__file__).resolve().parent / name
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else default


def _normal(slot_time):
    """False for a time that exists only for a serial (21:35): nothing else goes there."""
    return slot_time.strftime("%H:%M") in _allowed_times(serials=False)


def todo(now, ahead_h):
    """Stdlib only, so the workflow can check before installing video tools."""
    state = _read("state.json", {"posted": []})
    done_v = {p.get("slot_time") for p in state["posted"]}
    pstate = _read("poster_state.json", {})
    done_p = set(pstate.get("scheduled", [])) | done_v  # sher posters are Reels, kept in state.json
    return ([s for s in slots("video", now, ahead_h) if s.isoformat() not in done_v
             and (_normal(s) or serial.has_part(state["posted"], s))],
            [s for s in slots("poster", now, ahead_h) if s.isoformat() not in done_p])


def schedule_video(slot_time):
    from make_video import ROOT, load_topics, make_video, build_description
    from post_facebook import _rupload
    from run_daily import load_state, STATE
    import bhajan
    if bhajan.is_slot(slot_time):  # daily bhakti verse, its own video maker
        return bhajan.schedule(slot_time)
    topics, state = load_topics(), load_state()
    if serial.is_slot(slot_time):  # tonight's part of the running story, if one is left
        part = serial.facebook_topic(state["posted"], slot_time)
        if part:
            return schedule_serial(part, slot_time)
        if not _normal(slot_time):
            return print(f"[{slot_time:%a %d %b %H:%M} IST] the story is finished, nothing to post")
    done = {p["id"] for p in state["posted"] if p.get("published", True)}
    finance = growth.is_finance_slot(slot_time)
    strategy = growth.is_strategy_slot(slot_time)
    samaj = growth.is_samaj_slot(slot_time)
    if samaj:  # daily society-change history ("बदलता समाज"), real footage per line
        topic = growth.pick_samaj(topics, state["posted"])
    elif strategy:  # daily business case: finance + marketing logic, real footage
        topic = growth.pick_strategy(topics, state["posted"])
    elif finance:  # early-morning finance story, real footage matched to each line
        topic = growth.pick_finance(topics, state["posted"])
    else:  # the finance stories and business cases are kept for their own slots
        rest = [t for t in topics if not growth.is_finance_story(t)
                and not growth.is_strategy_story(t) and not growth.is_samaj_story(t)]
        left = [t for t in rest if t["id"] not in done] or rest
        # "first": a script the user asked for takes the next free slot, once
        first = [t for t in left if t.get("first") and t["id"] not in done]
        if first:
            topic = first[0]
        elif growth.in_focus(slot_time):  # two-week business-and-money test
            topic = growth.pick_focus(topics, state["posted"], slot_time)
            finance = growth.is_finance_story(topic)  # real footage matched to each line
            strategy = growth.is_strategy_story(topic)  # same look and pace as at 07:35
        else:
            topic = growth.pick_topic(left, now=slot_time)
    counts = state.setdefault("counts", {})
    cat = growth.category(topic)
    topic = dict(growth.with_hook(topic, counts.get("hook", 0)),
                 _series=growth.series_title(topic, counts.get(cat, 0) + 1))
    # Business cases: numbers and terms must be heard clearly, so no 1.3x speed-up.
    # The other slots keep the normal VOICE_SPEED (saved once, restored per video).
    base = os.environ.setdefault("_VOICE_SPEED_ALL", os.environ.get("VOICE_SPEED", ""))
    # History episodes too: years and numbers must be heard clearly.
    os.environ["VOICE_SPEED"] = ((os.environ.get("STRATEGY_VOICE_SPEED") or "1.0") if strategy
                                 else (os.environ.get("SAMAJ_VOICE_SPEED") or "1.0") if samaj else base)
    if strategy and os.environ.get("STRATEGY_STYLE", "explainer") == "explainer":
        # Business cases: flat-cartoon shop explainer (the user's Dec 17 sample look).
        # STRATEGY_STYLE=story (env) brings back the real-footage version.
        os.environ["STYLE"], os.environ["BACKGROUND"] = "explainer", "slides"
    elif finance or strategy or samaj or growth.category(topic) == "law":
        os.environ["STYLE"], os.environ["BACKGROUND"] = "story", "video"
    elif os.environ.get("MIX", "on") != "off":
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
              "category": cat, "hook": topic.get("_hook_kind") or topic["_hook"], "style": os.environ.get("STYLE", "slides"),
              "slot": growth.slot(slot_time), "published": True, "reel_id": r.get("video_id")}
    if os.environ.get("YT_CUSTOM", "off") == "on":
        try:
            import youtube
            import yt_short
            if youtube.enabled():
                short = yt_short.make_short(topic, ROOT / "output" / "yt")
                record["yt_id"] = youtube.schedule_short(short, topic, slot_time)
                print(f"  scheduled YouTube Short {record['yt_id']}", flush=True)
        except Exception as exc:  # fill_shorts() tries again on the next run
            print(f"  YouTube Short skipped: {exc}", flush=True)
    counts["hook"] = counts.get("hook", 0) + 1
    counts[cat] = counts.get(cat, 0) + 1
    state["posted"].append(record)
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        import share
        share.write_share_files(topic["title"], f"https://www.facebook.com/reel/{record['reel_id']}")
    except Exception as exc:
        print(f"  share text skipped: {exc}")


def schedule_serial(topic, slot_time):
    """One part of the nightly serial (serial.py): Facebook now, then YouTube in order."""
    from make_video import ROOT, build_description
    from post_facebook import _rupload, mark_ai
    from run_daily import load_state, STATE
    print(f"[{slot_time:%a %d %b %H:%M} IST] {topic['id']} | serial", flush=True)
    os.environ["STYLE"], os.environ["BACKGROUND"] = "story", "video"
    mp4 = serial.make(topic, ROOT / "output")
    r = _rupload(os.environ["FB_PAGE_ID"], os.environ["FB_PAGE_TOKEN"], "video_reels", str(mp4),
                 {"video_state": "SCHEDULED", "description": build_description(topic),
                  "scheduled_publish_time": str(int(slot_time.timestamp()))})
    print(f"  scheduled reel {r['video_id']}: {r.get('message', r)}", flush=True)
    state = load_state()
    state["posted"].append(serial.record(topic, slot_time, r["video_id"]))
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    mark_ai(r["video_id"])
    serial.fill_youtube(datetime.now(timezone.utc))


def missing_shorts(now):
    """Reels that still lack their own YouTube Short: queued ones first, soonest
    first, then those that went out in the last YT_LOOKBACK_HOURS (default 36)."""
    if os.environ.get("YT_CUSTOM", "off") != "on" or os.environ.get("YT_POST", "on") == "off":
        return []
    back = now - timedelta(hours=float(os.environ.get("YT_LOOKBACK_HOURS") or 36))
    copied = _read("yt_state.json", {}).get("done", {})  # copies made before Dec 25
    todo = [p for p in _read("state.json", {}).get("posted", [])
            if p.get("reel_id") and not p.get("yt_id") and p.get("slot_time")
            and not p.get("serial")  # serial.py uploads those, in order
            and p.get("category") != "riddle"  # fill_riddle_shorts() does those
            and p["reel_id"] not in copied
            # a thought poster doesn't age, so it may wait a week for YouTube's daily limit
            and datetime.fromisoformat(p["slot_time"]) > (back - timedelta(days=6) if p.get("style") == "ghazal" else back)]
    return sorted(todo, key=lambda p: (datetime.fromisoformat(p["slot_time"]) <= now,
                                       datetime.fromisoformat(p["slot_time"])))


def fill_shorts(now):
    """Give every Reel without one its YouTube cut (Subscribe ending). YouTube
    never gets the Facebook video, because that one asks people to follow."""
    import bhajan
    import ghazal
    import youtube
    import yt_short
    from make_video import ROOT, load_topics
    from run_daily import load_state, STATE
    if not youtube.enabled() or not missing_shorts(now):
        return
    topics = {t["id"]: t for t in load_topics()}
    verses = {bhajan.record_id(b): b for b in bhajan.load()}
    shers = {ghazal.record_id(g): g for g in ghazal.posters()}
    state = load_state()
    by_reel = {p.get("reel_id"): p for p in state["posted"]}
    for todo in missing_shorts(now):
        p = by_reel[todo["reel_id"]]
        if all(p.get("id") not in known for known in (topics, verses, shers)):
            continue
        # its own slot, or soon if that has passed
        when = max(datetime.fromisoformat(p["slot_time"]), datetime.now(timezone.utc) + timedelta(minutes=20))
        try:
            if p["id"] in verses:
                p["yt_id"] = bhajan.schedule_short(verses[p["id"]], when)
            elif p["id"] in shers:
                p["yt_id"] = ghazal.schedule_short(shers[p["id"]], when)
            else:
                t = growth.with_hook(topics[p["id"]], 0)
                short = yt_short.make_short(t, ROOT / "output" / "yt")
                p["yt_id"] = youtube.schedule_short(short, t, when)
            print(f"  YouTube Short for {p['id']}: {p['yt_id']}", flush=True)
            STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as exc:
            print(f"  YouTube Short for {p['id']} skipped: {exc}", flush=True)
            if "uploadLimitExceeded" in str(exc) or "quotaExceeded" in str(exc):
                print("  YouTube's daily limit is reached, the next run carries on", flush=True)
                return


def is_quiz(slot_time):
    return f"{slot_time:%H:%M}" == QUIZ_TIME and quiz_on(f"{slot_time:%Y-%m-%d}")


def old_riddles(now):
    """Queued quiz posts made before the current look (riddle.LOOK): Reels in
    state.json, and photo posters from before Dec 29 in poster_state.json."""
    import re
    from pathlib import Path
    src = (Path(__file__).resolve().parent / "riddle.py").read_text(encoding="utf-8")
    look = int(re.search(r"^LOOK = (\d+)", src, re.M).group(1))  # riddle.py needs Pillow, the plan step has none
    queued = lambda x: datetime.fromisoformat(x["at"]) > now + timedelta(hours=4)
    return ([h for h in _read("poster_state.json", {}).get("history", []) if h.get("kind") == "riddle" and queued(h)]
            + [p for p in _read("state.json", {}).get("posted", [])
               if p.get("category") == "riddle" and p.get("look") != look and queued(p)])


def remake_riddles(now):
    """Take old-look quiz posts off Facebook's queue so this run makes them
    again for the same time. One that can't be removed stays, never doubled."""
    import requests
    import poster
    from post_facebook import api_version
    from run_daily import load_state, STATE
    for h in old_riddles(now):
        fid = h.get("reel_id") or h["id"]
        r = requests.delete(f"https://graph.facebook.com/{api_version()}/{fid}",
                            params={"access_token": os.environ["FB_PAGE_TOKEN"]}, timeout=60)
        print(f"  old quiz post for {h['at']} removed: {r.status_code} {r.text[:120]}", flush=True)
        if not r.ok:
            continue
        _drop_yt(h)
        if h.get("reel_id"):
            state = load_state()
            state["posted"] = [p for p in state["posted"] if p.get("reel_id") != fid]
            STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
            continue
        st = json.loads(poster.STATE.read_text(encoding="utf-8"))
        st["history"] = [x for x in st["history"] if x["id"] != h["id"]]
        st["scheduled"] = [t for t in st.get("scheduled", []) if t != h["at"]]
        poster.STATE.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")


def missing_riddle_shorts(now):
    """Quiz posts that still lack their YouTube Short. When YouTube's daily limit
    was closed, one may still follow until shortly before the next quiz."""
    if os.environ.get("YT_CUSTOM", "off") != "on" or os.environ.get("YT_POST", "on") == "off":
        return []
    return [p for p in _read("state.json", {}).get("posted", [])
            if p.get("category") == "riddle" and not p.get("yt_id")
            and datetime.fromisoformat(p["slot_time"]) > now - timedelta(hours=20)]


def fill_riddle_shorts(now):
    import riddle
    import youtube
    from run_daily import load_state, STATE
    if not youtube.enabled():
        return
    for todo_ in missing_riddle_shorts(now):
        when = datetime.fromisoformat(todo_["slot_time"])
        r, prev = quiz_for(when)
        try:
            vid = riddle.schedule_short(r, prev, when, max(when, datetime.now(timezone.utc) + MIN_LEAD))
        except Exception as exc:  # the next run tries again
            print(f"  YouTube Short for the quiz at {when:%d %b %H:%M} skipped: {exc}", flush=True)
            if "uploadLimitExceeded" in str(exc) or "quotaExceeded" in str(exc):
                return
            continue
        state = load_state()
        next(p for p in state["posted"] if p.get("reel_id") == todo_["reel_id"])["yt_id"] = vid
        STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  YouTube Short for the quiz at {when:%d %b %H:%M}: {vid}", flush=True)


def _allowed(t):
    """Is this moment one of the current slots (or an extra card on its day)?"""
    t = t.astimezone(IST)
    hm = t.strftime("%H:%M")
    return hm in _allowed_times() or hm in extra_times(t.date().isoformat())


def _allowed_times(serials=True):
    vs = os.environ.get("VIDEO_SLOTS", "13:35,20:35")
    return ({t.strip() for t in vs.split(",") if t.strip()} | set(growth.poster_times())
            | set(growth.finance_slots()) | set(growth.strategy_slots())
            | set(growth.bhajan_slots()) | set(growth.samaj_slots())
            | set(serial.slot_times() if serials else []))


def prune_queue(now):
    """Remove posts already scheduled on Facebook at times that are no longer
    slots (e.g. the old 08:05 Reel and the 4-hourly Status photos), so cutting
    slots takes effect right away instead of after the queue drains."""
    import requests
    from post_facebook import api_version
    from run_daily import load_state, STATE
    tok, page, v = os.environ["FB_PAGE_TOKEN"], os.environ["FB_PAGE_ID"], api_version()
    soon = now + timedelta(minutes=30)
    state = load_state()
    keep, n = [], 0
    for p in state["posted"]:
        st = p.get("slot_time")
        if st and p.get("scheduled") and datetime.fromisoformat(st) > soon \
                and not _allowed(datetime.fromisoformat(st)):
            if p.get("reel_id"):
                requests.delete(f"https://graph.facebook.com/{v}/{p['reel_id']}",
                                params={"access_token": tok}, timeout=60)
            _drop_yt(p)
            n += 1
            continue
        keep.append(p)
    if n:
        state["posted"] = keep
        STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        r = requests.get(f"https://graph.facebook.com/{v}/{page}/scheduled_posts",
                         params={"access_token": tok, "fields": "id,scheduled_publish_time", "limit": 100},
                         timeout=60).json()
        for item in r.get("data", []):
            t = datetime.fromtimestamp(int(item.get("scheduled_publish_time") or 0), timezone.utc)
            if t > soon and not _allowed(t):
                requests.delete(f"https://graph.facebook.com/{v}/{item['id']}",
                                params={"access_token": tok}, timeout=60)
                n += 1
    except Exception as exc:
        print(f"Queue check skipped: {exc}")
    print(f"Pruned {n} scheduled posts outside the current slots")


def drop_repeats(now):
    """Take a queued thought poster off again when the same one was published by
    hand after all (samples.yml post_ghazal). Its slot then gets another thought."""
    import requests
    from post_facebook import api_version
    from run_daily import load_state, STATE
    state = load_state()
    out = {p["id"] for p in state["posted"] if p.get("style") == "ghazal" and p.get("manual")}
    for p in list(state["posted"]):
        if p.get("scheduled") and p["id"] in out and datetime.fromisoformat(p["slot_time"]) > now + timedelta(minutes=10):
            r = requests.delete(f"https://graph.facebook.com/{api_version()}/{p['reel_id']}",
                                params={"access_token": os.environ["FB_PAGE_TOKEN"]}, timeout=60)
            print(f"  {p['id']} is already out, removed from {p['slot_time']}: {r.status_code} {r.text[:120]}", flush=True)
            if r.ok:
                _drop_yt(p)
                state["posted"].remove(p)
                STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def old_cards(now):
    """Queued picture cards at a time that now belongs to the thought posters."""
    return [h for h in _read("poster_state.json", {}).get("history", [])
            if h.get("kind") != "riddle" and h.get("at") and datetime.fromisoformat(h["at"]) > now + MIN_LEAD
            and growth.is_ghazal_slot(datetime.fromisoformat(h["at"]))]


def drop_old_cards(now):
    """Take those cards off Facebook's queue, so this run puts a thought poster
    there. One that can't be removed stays, never doubled."""
    import requests
    import poster
    from post_facebook import api_version
    for h in old_cards(now):
        r = requests.delete(f"https://graph.facebook.com/{api_version()}/{h['id']}",
                            params={"access_token": os.environ["FB_PAGE_TOKEN"]}, timeout=60)
        print(f"  old card for {h['at']} removed: {r.status_code} {r.text[:120]}", flush=True)
        if not r.ok:
            continue
        st = json.loads(poster.STATE.read_text(encoding="utf-8"))
        st["history"] = [x for x in st["history"] if x["id"] != h["id"]]
        st["scheduled"] = [t for t in st.get("scheduled", []) if t != h["at"]]
        poster.STATE.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")


def refresh_captions():
    """Swap the old "comment yes or no" line in cards that are already queued."""
    import requests
    import poster
    from post_facebook import api_version
    tok, page, v = os.environ["FB_PAGE_TOKEN"], os.environ["FB_PAGE_ID"], api_version()
    r = requests.get(f"https://graph.facebook.com/{v}/{page}/scheduled_posts",
                     params={"access_token": tok, "fields": "id,message", "limit": 100}, timeout=60).json()
    for item in r.get("data", []):
        msg = item.get("message") or ""
        if poster.OLD_YES_NO in msg:
            new = msg.replace(poster.OLD_YES_NO, poster.open_question(msg))
            res = requests.post(f"https://graph.facebook.com/{v}/{item['id']}",
                                data={"access_token": tok, "message": new}, timeout=60)
            print(f"  caption updated on {item['id']}: {res.status_code} {res.text[:160]}", flush=True)


def _drop_yt(p):
    if p.get("yt_id"):
        try:
            import youtube
            youtube.delete(p["yt_id"])
        except Exception as exc:
            print(f"  YouTube delete skipped: {exc}")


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
                _drop_yt(p)
                n += 1
                continue
        keep.append(p)
    state["posted"] = keep
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Redo: {n} scheduled videos will be made again")


def schedule_poster(slot_time):
    if growth.is_ghazal_slot(slot_time):  # the poster with sound
        import ghazal
        return ghazal.schedule(slot_time)
    if is_quiz(slot_time):  # the quiz, also with sound
        import riddle
        return riddle.schedule(*quiz_for(slot_time), slot_time)
    import requests
    import poster
    st = json.loads(poster.STATE.read_text(encoding="utf-8")) if poster.STATE.exists() else {"next": 0}
    q, idx = poster.next_card(st, slot_time)
    out = poster.ROOT / "output" / f"poster_{slot_time:%Y%m%d_%H%M}.jpg"
    out.parent.mkdir(exist_ok=True)
    poster.make_poster(q, idx, out)
    from post_facebook import schedule_photo
    res = schedule_photo(str(out), poster.caption(q), slot_time.timestamp())
    print(f"[{slot_time:%a %d %b %H:%M} IST] {q['kind']} card scheduled: {res}", flush=True)
    from PIL import Image
    (poster.ROOT / "share").mkdir(exist_ok=True)
    Image.open(out).save(poster.ROOT / "share" / "latest_poster.jpg", quality=80)
    try:
        ig_image = poster.save_instagram(q, idx, slot_time)
    except Exception as exc:  # Instagram then gets the Facebook card
        ig_image = None
        print(f"  Instagram card skipped: {exc}")
    poster.record_card(st, q, res.get("post_id") or res.get("id"), slot_time.isoformat(), ig_image)
    st.setdefault("scheduled", []).append(slot_time.isoformat())
    st["scheduled"] = st["scheduled"][-60:]
    poster.STATE.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")


def queued_times():
    """Publish times (unix seconds) already queued on Facebook, so a slot that is
    queued but missing from state.json (e.g. a run whose save step failed) is not
    scheduled twice. Also deletes exact duplicates (same time, same kind)."""
    import requests
    from post_facebook import api_version
    tok, page, v = os.environ["FB_PAGE_TOKEN"], os.environ["FB_PAGE_ID"], api_version()
    times = set()
    for edge, fields in (("scheduled_posts", "id,scheduled_publish_time"),
                         ("videos", "id,scheduled_publish_time,published")):
        seen = {}
        try:
            r = requests.get(f"https://graph.facebook.com/{v}/{page}/{edge}",
                             params={"access_token": tok, "fields": fields, "limit": 100},
                             timeout=60).json()
        except Exception as exc:
            print(f"Queue read ({edge}) skipped: {exc}")
            continue
        for item in r.get("data", []):
            t = int(item.get("scheduled_publish_time") or 0)
            if not t or item.get("published") is True:
                continue
            if t in seen:
                d = requests.delete(f"https://graph.facebook.com/{v}/{item['id']}",
                                    params={"access_token": tok}, timeout=60)
                print(f"  removed duplicate {edge} {item['id']} at {t}: {d.status_code}", flush=True)
                continue
            seen[t] = item["id"]
            times.add(t)
    return times


def adopt_cards(slots_):
    """Record cards that are queued on Facebook but missing from
    poster_state.json (their run's save failed), so they are copied to
    Instagram and their quotes don't repeat."""
    import requests
    import poster
    from post_facebook import api_version
    tok, page, v = os.environ["FB_PAGE_TOKEN"], os.environ["FB_PAGE_ID"], api_version()
    r = requests.get(f"https://graph.facebook.com/{v}/{page}/scheduled_posts",
                     params={"access_token": tok, "fields": "id,message,scheduled_publish_time", "limit": 100},
                     timeout=60).json()
    by_time = {int(i.get("scheduled_publish_time") or 0): i for i in r.get("data", [])}
    quotes = _read("content/quotes.json", [])
    st = _read("poster_state.json", {"next": 0})
    for slot_time in sorted(slots_):
        item = by_time.get(int(slot_time.timestamp()))
        idx = next((i for i, q in enumerate(quotes) if item and q["text"] in (item.get("message") or "")), None)
        if idx is None:
            continue
        st["next"] = max(st.get("next", 0), idx + 1)
        st["cards_made"] = st.get("cards_made", 0) + 1
        poster.record_card(st, {"kind": "truth"}, item["id"], slot_time.isoformat())
        st["scheduled"] = (st.get("scheduled", []) + [slot_time.isoformat()])[-60:]
        print(f"  {slot_time:%a %d %b %H:%M} IST card recorded from Facebook's queue: {item['id']}")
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
                import status
                need_status = bool(status.missing(datetime.now(timezone.utc), ahead))
                need_yt = bool(missing_shorts(datetime.now(timezone.utc)) or missing_riddle_shorts(datetime.now(timezone.utc))
                               or serial.youtube_due(_read("state.json", {}).get("posted", [])))
                f.write(f"work={'yes' if vids or posters or redo or old_cards(datetime.now(timezone.utc)) or old_riddles(datetime.now(timezone.utc)) or need_status or need_yt else 'no'}\n")
        return
    from make_video import load_env
    load_env()
    if os.environ.get("REDO_VIDEOS") == "1":
        redo_videos(datetime.now(timezone.utc), ahead)
        vids, posters = todo(datetime.now(timezone.utc), ahead)
    try:
        if old_riddles(datetime.now(timezone.utc)):
            remake_riddles(datetime.now(timezone.utc))
            vids, posters = todo(datetime.now(timezone.utc), ahead)
    except Exception as exc:
        print(f"Quiz posts not remade: {exc}")
    try:
        drop_repeats(datetime.now(timezone.utc))
        drop_old_cards(datetime.now(timezone.utc))
        vids, posters = todo(datetime.now(timezone.utc), ahead)
    except Exception as exc:
        print(f"Repeat check failed: {exc}")
    try:
        queued = queued_times()
        skip = [x for x in vids + posters if int(x.timestamp()) in queued]
        for x in skip:
            print(f"  {x:%a %d %b %H:%M} IST is already queued on Facebook, skipping")
        adopt_cards([x for x in posters if x in skip])
        serial.adopt([x for x in vids if x in skip])
        vids = [x for x in vids if x not in skip]
        posters = [x for x in posters if x not in skip]
    except Exception as exc:
        print(f"Queue check failed: {exc}")
    if os.environ.get("POSTERS_ONLY") == "1":   # a slot that is close: nothing slow before it
        for s in posters:
            schedule_poster(s)
        return
    try:
        prune_queue(datetime.now(timezone.utc))
    except Exception as exc:
        print(f"Prune failed: {exc}")
    try:
        refresh_captions()
    except Exception as exc:
        print(f"Caption refresh failed: {exc}")
    failed = 0
    for s in [s for s in posters if is_quiz(s)]:
        posters.remove(s)
        try:
            schedule_poster(s)
        except Exception as exc:
            failed += 1
            print(f"Quiz for {s} failed: {exc}")
    try:  # date-bound, so ahead of everything else in YouTube's daily upload limit
        fill_riddle_shorts(datetime.now(timezone.utc))
    except Exception as exc:
        print(f"Question Shorts failed: {exc}")
    try:  # next in line for that limit
        serial.fill_youtube(datetime.now(timezone.utc))
    except Exception as exc:
        print(f"Serial YouTube catch-up failed: {exc}")
    try:
        fill_shorts(datetime.now(timezone.utc))
    except Exception as exc:
        print(f"YouTube Shorts fill failed: {exc}")
    try:  # WhatsApp Status posters (every 4 h), saved in share/status/
        import status
        status.fill(datetime.now(timezone.utc), ahead)
    except Exception as exc:
        print(f"Status posters failed: {exc}")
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
