"""महाकथा: one world classic told part by part, one part every night (user ask, Dec 24 2026).

Each part (content/serials.json) opens on a hook, gives a one-line "अब तक", tells
5 short lines and stops on a cliffhanger. It takes over the 20:35 IST Reel
(SERIAL_SLOTS), so the Page doesn't get an extra post a day. When every part of
every serial has been told, the slot goes back to the normal topics.

Parts must never come out of order, on any app:
  * Facebook   next_part() looks at the parts queued before AND after a slot, so
               a slot that is filled late never gets a part that belongs later.
  * Instagram  instagram.py copies only the oldest part that isn't there yet, and
               keeps trying it; later parts wait.
  * YouTube    fill_youtube() uploads the parts in order with its own Subscribe
               ending. If YouTube refuses one (daily limit), it stops, and the
               next scheduling run carries on from the same part.

    python serial.py --part 1 --out samples/serial   # both cuts, nothing posted
    python serial.py --lengths                       # spoken length of every part

SERIAL=off turns it off.
"""
import argparse
import json
import os
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CATEGORY = "serial"
MAX_CHARS = 540  # hook + recap + story + cliffhanger; keeps a part under 60 s
PREV_MARK = "⏮️ पिछला भाग यहाँ देखें:"
YT_GAP = timedelta(hours=1)  # late parts go public at least this far apart


def serials():
    f = ROOT / "content" / "serials.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else []


def _nfc(text):
    return unicodedata.normalize("NFC", text)  # one spelling for dotted letters


# ---------- which part goes in which slot (stdlib only) ----------

def is_slot(when):
    from growth import IST
    if os.environ.get("SERIAL", "on") == "off":
        return False
    times = (os.environ.get("SERIAL_SLOTS") or "20:35").split(",")
    return when.astimezone(IST).strftime("%H:%M") in [t.strip() for t in times]


def records(posted, sid=None):
    """Serial parts in state.json, in story order."""
    order = {s["id"]: i for i, s in enumerate(serials())}
    recs = [p for p in posted if p.get("serial") and p.get("slot_time") and sid in (None, p["serial"])]
    return sorted(recs, key=lambda p: (order.get(p["serial"], 99), p["part"]))


def next_part(posted, slot_time):
    """(serial, part number) for this slot, or None when no part fits here
    without breaking the order (the slot then gets a normal topic)."""
    for s in serials():
        recs = [(datetime.fromisoformat(p["slot_time"]), p["part"]) for p in records(posted, s["id"])]
        before = max((n for t, n in recs if t < slot_time), default=0)
        after = min((n for t, n in recs if t > slot_time), default=None)
        n = before + 1
        if after is not None:
            return (s, n) if n < after else None
        if n <= len(s["parts"]):
            return s, n
    return None


# ---------- the video ----------

def topic_for(serial, n, app="facebook", prev_link=""):
    """A normal topic dict, so make_video, the captions and the analyser work as usual."""
    p, total = serial["parts"][n - 1], len(serial["parts"])
    label = f"भाग {n}/{total}"
    ask = ("लाइक और सब्सक्राइब कीजिए, और घंटी दबा दीजिए।" if app == "youtube"
           else "लाइक और फ़ॉलो कीजिए, और नोटिफ़िकेशन ऑन कर दीजिए।")
    if n < total:
        end = f"{p['question']} कमेंट में बताइए। भाग {n + 1} कल रात। {ask}"
    else:
        end = f"{p['question']} कमेंट में बताइए। कहानी दोस्तों को शेयर कीजिए। {ask}"
    slides = [(f"{p['open']}\n{label}", p["open"], True)]
    if p["recap"]:
        slides.append((p["recap"], p["recap"], False))
    slides += [(x, x, False) for x in p["story"]]
    slides += [(p["cliff"], p["cliff"], False), (end, end, False)]
    return {
        "id": f"{serial['id']}-{n:02d}", "category": CATEGORY, "title": p["title"],
        "lines": p["story"], "story": p["story"], "recap": p["lesson"], "question": p["question"],
        "source": serial["source"], "hashtags": serial["tags"],
        "story_queries": [q.strip() for q in p["open_scene"].split("|")],
        # the last screen (comment + follow) teases the next part's opening picture
        "story_scenes": p["scenes"] + [(serial["parts"][n] if n < total else p)["open_scene"]],
        "_text_y": 0.21,  # words above, the drawing below
        "_slides": slides, "_series": f"{serial['name']} | {label}",
        "_hook": p["open"], "_hook_kind": p["kind"], "_hooked": True,
        "_serial": serial["id"], "_part": n, "_total": total, "_so_far": p["recap"],
        "_pictures": serial["pictures"], "_emoji": serial["emoji"], "_prev_link": prev_link,
    }


def make(topic, out_dir, limit=None):
    """Render one cut in the real-footage story style."""
    import make_video as mv
    saved = {k: os.environ.get(k) for k in ("STYLE", "BACKGROUND")}
    os.environ["STYLE"], os.environ["BACKGROUND"] = "story", "video"
    try:
        mp4 = mv.make_video(topic, out_dir, os.environ.get("TTS_ENGINE", "edge"),
                            os.environ.get("TTS_VOICE", "hi-IN-MadhurNeural"))
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    if limit and mv.duration(str(mp4)) > limit:
        import yt_short
        yt_short._trim(mp4)
    return mp4


# ---------- captions ----------

def caption(topic, links="", notes=(), app="facebook"):
    import apps
    import captions
    n, total = topic["_part"], topic["_total"]
    follow = ("👍 लाइक करें, 💬 कमेंट में राय लिखें और 🔔 चैनल को सब्सक्राइब करें" if app == "youtube"
              else "रोज़ रात नया भाग देखने के लिए पेज को फ़ॉलो करें ✅ 👍 लाइक और 💬 कमेंट ज़रूर करें")
    parts = [f"{topic['title']} {topic['_emoji']}", apps.type_line(apps.video_type(CATEGORY), app), f"📖 {topic['_series']}", ""]
    if topic["_so_far"]:
        parts.append(topic["_so_far"])
    parts.append(topic["story"][0])
    parts += ["", f"⏭️ भाग {n + 1}: कल रात" if n < total else "🏁 यह आखिरी भाग है। पूरी कहानी पहले भाग से देखिए।"]
    if topic.get("_prev_link"):
        parts.append(f"{PREV_MARK} {topic['_prev_link']}")
    parts += ["", f"🎯 सीख: {topic['recap']}", f"💬 {topic['question']} 👇",
              "📌 Save कर लो, और कहानी पसंद करने वाले दोस्त को भेजो 📤", follow, "",
              f"📚 मूल कहानी: {topic['source']}। हमारे अपने शब्दों में, छोटे रूप में।",
              f"🖼️ {topic['_pictures']}"]
    parts += [x for x in notes if x]
    if links:
        parts += ["", links]
    parts += ["", " ".join(captions.hashtags(topic))]
    return "\n".join(parts)


def youtube_text(topic):
    """(title, description) of the YouTube Short."""
    import make_video as mv
    title = f"{topic['title']} | भाग {topic['_part']}/{topic['_total']} #Shorts"
    notes = ["Video footage: Pixabay", mv.AI_NOTE]
    desc = caption(topic, mv.follow_links(), notes, app="youtube") + " #Shorts"
    return title[:100], re.sub(r"[<>]", "", desc)


# ---------- posting ----------

def prev_record(posted, sid, n):
    return next((p for p in records(posted, sid) if p["part"] == n - 1), {})


def facebook_topic(posted, slot_time):
    """The part for this Facebook slot (with a link to the part before), or None."""
    hit = next_part(posted, slot_time)
    if not hit:
        return None
    s, n = hit
    rid = prev_record(posted, s["id"], n).get("reel_id")
    return topic_for(s, n, prev_link=f"https://www.facebook.com/reel/{rid}" if rid else "")


def waiting(posted, done, now):
    """The oldest part that is due but not copied to an app yet, or None."""
    for p in records(posted):
        if p.get("reel_id") and p["reel_id"] not in done:
            return p if datetime.fromisoformat(p["slot_time"]) <= now else None
    return None


def youtube_due(posted):
    if os.environ.get("YT_POST", "on") == "off":
        return []
    return [p for p in records(posted) if p.get("reel_id") and not p.get("yt_id")]


def youtube_time(slot, prev_at, now):
    """When a part goes public: its own slot, or as soon as possible if that has
    passed, but always after the part before it."""
    when = max(slot, now + timedelta(minutes=20))
    return max(when, prev_at + YT_GAP) if prev_at else when


def fill_youtube(now):
    import youtube
    from run_daily import load_state, STATE
    state = load_state()
    todo = youtube_due(state["posted"])
    if not todo or not youtube.enabled():
        return
    by_id = {s["id"]: s for s in serials()}
    for p in todo:
        before = prev_record(state["posted"], p["serial"], p["part"])
        prev_at = datetime.fromisoformat(before["yt_at"]) if before.get("yt_at") else None
        link = f"https://youtube.com/shorts/{before['yt_id']}" if before.get("yt_id") else ""
        topic = topic_for(by_id[p["serial"]], p["part"], "youtube", link)
        try:
            import yt_short
            mp4 = make(topic, ROOT / "output" / "yt", yt_short.LIMIT)
            when = youtube_time(datetime.fromisoformat(p["slot_time"]), prev_at,
                                datetime.now(timezone.utc))
            p["yt_id"] = youtube.schedule_short(mp4, topic, when)
            p["yt_at"] = when.isoformat()
        except Exception as exc:  # keep the order: later parts wait for this one
            print(f"::warning::YouTube {p['id']} failed, later parts wait: {exc}", flush=True)
            return
        print(f"  YouTube {p['id']}: {p['yt_id']} public at {when:%d %b %H:%M} UTC", flush=True)
        STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def adopt(slots):
    """Record parts that are queued on Facebook but missing from state.json (their
    run's save failed), so the next slot doesn't tell the same part again."""
    import requests
    from post_facebook import api_version
    from run_daily import load_state, STATE
    slots = sorted(s for s in slots if is_slot(s))
    if not slots:
        return
    items = requests.get(f"https://graph.facebook.com/{api_version()}/{os.environ['FB_PAGE_ID']}/videos",
                         params={"access_token": os.environ["FB_PAGE_TOKEN"], "limit": 100,
                                 "fields": "id,description,scheduled_publish_time"}, timeout=60).json()
    by_time = {int(i.get("scheduled_publish_time") or 0): i for i in items.get("data", [])}
    state = load_state()
    for slot_time in slots:
        item = by_time.get(int(slot_time.timestamp())) or {}
        for s in serials():
            m = re.search(re.escape(_nfc(s["name"])) + r" \| भाग (\d+)/", _nfc(item.get("description") or ""))
            if m:
                topic = topic_for(s, int(m.group(1)))
                state["posted"].append(record(topic, slot_time, item["id"]))
                print(f"  {topic['id']} recorded from Facebook's queue: {item['id']}")
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def record(topic, slot_time, reel_id):
    import growth
    return {"id": topic["id"], "at": slot_time.astimezone(timezone.utc).isoformat(),
            "slot_time": slot_time.isoformat(), "scheduled": True, "category": CATEGORY,
            "hook": topic["_hook_kind"], "style": "story", "slot": growth.slot(slot_time),
            "published": True, "reel_id": reel_id, "serial": topic["_serial"], "part": topic["_part"]}


# ---------- checks (rules.py) ----------

def problems():
    import backgrounds
    import hooks
    import safety
    out = []
    for s in serials():
        for i, p in enumerate(s["parts"], 1):
            key = f"serials/{s['id']}/{i}"
            text = " ".join([p["title"], p["open"], p["recap"], *p["story"], p["cliff"], p["question"], p["lesson"]])
            spoken = len("".join([p["open"], p["recap"], *p["story"], p["cliff"]]))
            if p["part"] != i:
                out.append(f"{key}: part number is {p['part']}")
            if safety.problems(text) or safety.sensitive(text):
                out.append(f"{key}: not family-safe {safety.problems(text) + safety.sensitive(text)}")
            if spoken > MAX_CHARS:
                out.append(f"{key}: {spoken} characters, over {MAX_CHARS} (must stay under 60 s)")
            if len(p["open"]) > 75 or len(p["title"]) > 70 or any(b in p["open"] for b in hooks.BANNED_OPENERS):
                out.append(f"{key}: opening line or title breaks the hook rules")
            if i > 1 and not p["recap"].startswith("अब तक"):
                out.append(f"{key}: no 'अब तक' line for new viewers")
            missing = [a for q in [p["open_scene"], *p["scenes"]] for a in q.split("|")
                       if a.startswith("art:") and not (ROOT / "assets" / "serial" / a[4:]).exists()]
            if missing:
                out.append(f"{key}: drawing missing {missing}")
            if len(p["scenes"]) != bool(p["recap"]) + len(p["story"]) + 1:
                out.append(f"{key}: needs one scene per line")
            if not backgrounds.is_safe(" ".join([p["open_scene"], *p["scenes"]]).replace("|", " ")):
                out.append(f"{key}: unsafe footage search")
    return out


def lengths():
    """Spoken seconds of every part with the real voice."""
    import asyncio
    import tempfile
    import make_video as mv
    voice = os.environ.get("TTS_VOICE", "hi-IN-MadhurNeural")
    for s in serials():
        for i in range(1, len(s["parts"]) + 1):
            t = mv.hinglish(topic_for(s, i, "youtube"))
            f = Path(tempfile.mkdtemp()) / "a.mp3"
            text = " ".join(sp.rstrip("।.!?") + "।" for _, sp, _ in t["_slides"])
            asyncio.run(mv._edge_narration(text, str(f), voice, mv.voice_rate(), mv.voice_pitch()))
            print(f"{t['id']}: {mv.duration(str(f)):.1f}s", flush=True)


def main():
    import make_video as mv
    mv.load_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("--serial", default="")
    ap.add_argument("--part", type=int, default=1)
    ap.add_argument("--out", default=str(ROOT / "output" / "serial"))
    ap.add_argument("--lengths", action="store_true")
    a = ap.parse_args()
    if a.lengths:
        return lengths()
    s = next(x for x in serials() if a.serial in ("", x["id"]))
    print(make(topic_for(s, a.part), Path(a.out) / "facebook_instagram"))
    import yt_short
    yt = topic_for(s, a.part, "youtube")
    print(make(yt, Path(a.out) / "youtube", yt_short.LIMIT))
    (Path(a.out) / "youtube" / f"{yt['id']}.txt").write_text("\n\n".join(youtube_text(yt)), encoding="utf-8")


if __name__ == "__main__":
    main()
