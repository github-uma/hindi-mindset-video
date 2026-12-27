"""महाकथा: a classic novel told part by part, one part every night (user ask, Dec 24 2026).

Each part (content/serials.json) opens on a hook, gives a one-line "अब तक", tells
5 short lines and stops on a cliffhanger. Every serial has its own time ("slot",
IST), so two stories run side by side, each with a new part a day:
  * The Count of Monte Cristo, 20:35. It takes over the evening Reel; after its
    last part that slot goes back to the normal topics.
  * चंद्रकांता, 21:35 (user ask, Dec 26 2026). Told as a radio drama (drama.py):
    marks in its lines give characters their own voice and add sound effects.
    After its last part nothing is posted at 21:35.

Parts must never come out of order, on any app:
  * Facebook   next_part() looks at the parts queued before AND after a slot, so
               a slot that is filled late never gets a part that belongs later.
  * Instagram  instagram.py copies only the oldest part of a story that isn't there
               yet, and keeps trying it; later parts of that story wait.
  * YouTube    fill_youtube() uploads the parts in order with its own Subscribe
               ending. If one fails, the later parts of that story wait for the
               next scheduling run, which carries on from the same part.

    python serial.py --serial chandrakanta --part 1 --out samples/serial   # both cuts, nothing posted
    python serial.py --serial chandrakanta --lengths   # spoken length of every part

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
# {hero:words} = that character speaks, [thunder] = a sound starts here (drama.py)
MARK = re.compile(r"\{(\w+):([^{}]*)\}|\[(\w+)\]")
DEFAULT_SLOT = "20:35"
PREV_MARK = "⏮️ पिछला भाग यहाँ देखें:"
YT_GAP = timedelta(hours=1)  # late parts go public at least this far apart


def serials():
    f = ROOT / "content" / "serials.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else []


def plain(text):
    """A script line as viewers read it: sound marks out, spoken words in quotes."""
    text = MARK.sub(lambda m: "" if m.group(3) else f"“{m.group(2).strip()}”", text)
    return re.sub(r"\s+", " ", text).strip()


def _nfc(text):
    return unicodedata.normalize("NFC", text)  # one spelling for dotted letters


# ---------- which part goes in which slot (stdlib only) ----------

def _time(when):
    from growth import IST
    return when.astimezone(IST).strftime("%H:%M")


def slot_times():
    """Every serial's posting time, e.g. ["20:35", "21:35"]."""
    if os.environ.get("SERIAL", "on") == "off":
        return []
    return sorted({s.get("slot", DEFAULT_SLOT) for s in serials()})


def is_slot(when):
    return _time(when) in slot_times()


def has_part(posted, slot_time):
    """Is there a part to tell in this slot?"""
    return is_slot(slot_time) and next_part(posted, slot_time) is not None


def records(posted, sid=None):
    """Serial parts in state.json, in story order."""
    order = {s["id"]: i for i, s in enumerate(serials())}
    recs = [p for p in posted if p.get("serial") and p.get("slot_time") and sid in (None, p["serial"])]
    return sorted(recs, key=lambda p: (order.get(p["serial"], 99), p["part"]))


def next_part(posted, slot_time):
    """(serial, part number) for this slot, or None when no part fits here
    without breaking the order."""
    for s in serials():
        if s.get("slot", DEFAULT_SLOT) != _time(slot_time):
            continue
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
    ask = ("लाइक और सब्सक्राइब कीजिए, और बेल आइकन दबाकर नोटिफ़िकेशन ऑन कीजिए।" if app == "youtube"
           else "लाइक और फ़ॉलो कीजिए, और बेल आइकन वाला नोटिफ़िकेशन ऑन कीजिए।")
    if n < total:
        end = f"{p['question']} कमेंट में बताइए। भाग {n + 1} कल रात। {ask}"
    else:
        end = f"{p['question']} कमेंट में बताइए। कहानी दोस्तों को शेयर कीजिए। {ask}"
    slides = [(f"{p['open']}\n{label}", p["open"], True)]
    if p["recap"]:
        slides.append((p["recap"], p["recap"], False))
    slides += [(x, x, False) for x in p["story"]]
    slides += [(p["cliff"], p["cliff"], False), (end, end, False)]
    extra = {}
    if serial.get("drama"):  # the marks are for the ear only
        kinds = ["open"] + ["recap"] * bool(p["recap"]) + ["story"] * len(p["story"]) + ["cliff", "end"]
        extra["_drama"] = {"id": f"{serial['id']}-{n:02d}", "mood": p["mood"],
                           "lines": [(k, said) for k, (_, said, _) in zip(kinds, slides)]}
        extra["_hinglish"] = True  # old-time story: keep its own simple words
        slides = [("\n".join(plain(x) for x in shown.split("\n")), plain(said), big) for shown, said, big in slides]
    story = [plain(x) for x in p["story"]]
    return {
        "id": f"{serial['id']}-{n:02d}", "category": CATEGORY, "title": p["title"],
        "lines": story, "story": story, "recap": p["lesson"], "question": p["question"],
        "source": serial["source"], "hashtags": serial["tags"],
        "story_queries": [q.strip() for q in p["open_scene"].split("|")],
        # the last screen (comment + follow) teases the next part's opening picture
        "story_scenes": p["scenes"] + [(serial["parts"][n] if n < total else p)["open_scene"]],
        "_text_y": 0.21,  # words above, the drawing below
        "_slides": slides, "_series": f"{serial['name']} | {label}",
        "_hook": plain(p["open"]), "_hook_kind": p["kind"], "_hooked": True,
        "_serial": serial["id"], "_part": n, "_total": total, "_so_far": p["recap"],
        "_pictures": serial["pictures"], "_emoji": serial["emoji"], "_prev_link": prev_link,
        "_type": serial.get("type"), **extra,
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
    parts = [f"{topic['title']} {topic['_emoji']}", apps.type_line(topic["_type"] or apps.video_type(CATEGORY), app), f"📖 {topic['_series']}", ""]
    if topic.get("_drama"):
        parts += ["🎧 हेडफ़ोन लगाकर सुनिए: हर किरदार की अपनी आवाज़ है।", ""]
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
    """Of every story, the oldest part that is due but not copied to an app yet."""
    out = []
    for s in serials():
        p = next((p for p in records(posted, s["id"])
                  if p.get("reel_id") and p["reel_id"] not in done), None)
        if p and datetime.fromisoformat(p["slot_time"]) <= now:
            out.append(p)
    return out


def youtube_due(posted):
    if os.environ.get("YT_POST", "on") == "off":
        return []
    due = [p for p in records(posted) if p.get("reel_id") and not p.get("yt_id")]
    # soonest first, whichever story it is; within a story always in part order
    return sorted(due, key=lambda p: (datetime.fromisoformat(p["slot_time"]), p["part"]))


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
    by_id, stuck = {s["id"]: s for s in serials()}, set()
    for p in todo:
        if p["serial"] in stuck:
            continue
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
            if "uploadLimitExceeded" in str(exc) or "quotaExceeded" in str(exc):
                return
            stuck.add(p["serial"])
            continue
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
            raw = " ".join([p["open"], p["recap"], *p["story"], p["cliff"]])
            opening = plain(p["open"])
            text = " ".join([p["title"], plain(raw), p["question"], p["lesson"]])
            spoken = len("".join(plain(x) for x in [p["open"], p["recap"], *p["story"], p["cliff"]]))
            if s.get("drama"):
                try:
                    import drama
                    out += [f"{key}: {x}" for x in drama.problems(raw, p.get("mood"))]
                except ImportError:  # the quick check runs without numpy
                    pass
            if p["part"] != i:
                out.append(f"{key}: part number is {p['part']}")
            if safety.problems(text) or safety.sensitive(text):
                out.append(f"{key}: not family-safe {safety.problems(text) + safety.sensitive(text)}")
            if spoken > MAX_CHARS:
                out.append(f"{key}: {spoken} characters, over {MAX_CHARS} (must stay under 60 s)")
            if len(opening) > 75 or len(p["title"]) > 70 or any(b in opening for b in hooks.BANNED_OPENERS):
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


def lengths(sid=""):
    """Spoken seconds of every part with the real voice."""
    import asyncio
    import tempfile
    import make_video as mv
    voice = os.environ.get("TTS_VOICE", "hi-IN-MadhurNeural")
    for s in [x for x in serials() if sid in ("", x["id"])]:
        for i in range(1, len(s["parts"]) + 1):
            t = mv.hinglish(topic_for(s, i, "youtube"))
            if t.get("_drama"):
                import drama
                print(f"{t['id']}: {drama.produce(t['_drama'], tempfile.mkdtemp(), measure=True)[2]:.1f}s", flush=True)
                continue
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
        return lengths(a.serial)
    s = next(x for x in serials() if a.serial in ("", x["id"]))
    print(make(topic_for(s, a.part), Path(a.out) / "facebook_instagram"))
    import yt_short
    yt = topic_for(s, a.part, "youtube")
    print(make(yt, Path(a.out) / "youtube", yt_short.LIMIT))
    (Path(a.out) / "youtube" / f"{yt['id']}.txt").write_text("\n\n".join(youtube_text(yt)), encoding="utf-8")


if __name__ == "__main__":
    main()
