"""A YouTube-only cut of each story: under 60 seconds, ends with the
psychology behind it, and asks viewers to SUBSCRIBE (not follow).

Layout:  title card -> story (short) -> "पीछे का मनोविज्ञान" card ->
         1-2 psychology lines -> "सीख" -> subscribe call to action.

Real footage (Pixabay) is used for every Short, also on cartoon slots, so the
channel looks consistent. If a render runs past 59 s, a story line is dropped
and it is made again (up to 3 times), then sped up a little as a last resort.

    python yt_short.py --topic sunk-cost --out samples/yt_short   # sample only
"""
import argparse
import os
import re
from pathlib import Path

import make_video as mv

LIMIT = 58.5  # YouTube Shorts: the user wants 60 s or less
SUBSCRIBE = "अच्छा लगा तो लाइक कीजिए, कमेंट में अपनी राय लिखिए, रोज़ ऐसी सीख के लिए चैनल को सब्सक्राइब कीजिए, और बेल आइकन दबाकर नोटिफ़िकेशन ऑन कीजिए"
SUB_SPOKEN = SUBSCRIBE + "।"
PSY_TITLE = "पीछे का मनोविज्ञान"
PSY_SPOKEN = "अब समझिए, इसके पीछे का मनोविज्ञान।"
# "बदलता समाज" history episodes explain why the change came, not psychology.
WHY_TITLE = "यह बदलाव क्यों आया?"
WHY_SPOKEN = "अब समझिए, यह बदलाव क्यों आया।"


def _is_history(topic):
    return bool(topic.get("why")) or mv.growth.category(topic) == "samaj"


def _is_law(topic):
    return mv.growth.category(topic) == "law"


def _label(topic):
    if _is_law(topic):
        return "कानून क्या कहता है?"
    return WHY_TITLE if _is_history(topic) else PSY_TITLE

# Nothing that could hurt a community, religion, caste, region or person (safety.py).
SENSITIVE = __import__("safety").SENSITIVE


def check_clean(topic):
    """Family-safe and respectful: the normal adult-word check plus a list of
    words about communities, politics, violence and body-shaming."""
    mv.check_script_safe(topic)
    text = " ".join([topic["title"], *topic["lines"], *(topic.get("story") or [])])
    # Whole words only: "सिख" must not match "सिखाती" or "सीख"-like words.
    words = set(re.findall(r"[\u0900-\u097F]+", text))
    hits = [w for w in SENSITIVE if words & {w, w + "ों", w + "ो"}]
    if hits:
        raise ValueError(f"Topic {topic['id']} skipped for YouTube (sensitive words: {hits})")


def _is_research(line):
    return bool(re.search(r"\d{4}|रिसर्च|प्रयोग|अध्ययन|वैज्ञानिक|यूनिवर्सिटी", line))


def parts(topic):
    """(story lines, psychology lines, lesson)."""
    lines = topic["lines"]
    lesson = topic.get("recap") or lines[-1]
    if _is_law(topic):  # the law is already told first, inside the story
        return topic.get("short_story") or topic["story"], lines[:2], lesson
    if topic.get("why"):  # history: years are the story itself, keep every line
        return topic["story"], topic["why"][:2], lesson
    if topic.get("story"):
        story = [s for s in topic["story"] if not _is_research(s)] or topic["story"]
        psy = [lines[1]] + [l for l in lines if _is_research(l)][:1]
        psy = list(dict.fromkeys(psy))
    else:
        story = lines[:-3] or lines[:1]
        psy = [l for l in lines[-3:-1] if l != lesson] or lines[-2:-1]
    return story, psy[:2], lesson


def slides(topic, drop=0):
    story, psy, lesson = parts(topic)
    if drop:
        keep = max(2, len(story) - drop)
        story = story[:keep - 1] + story[-1:]  # keep the opening and the ending
    hook = topic.get("_hook")
    s = [(hook or topic["title"], __import__("hooks").spoken_open(topic), True)]
    s += [(ln, ln, False) for ln in story]
    if not _is_law(topic):
        s += [(WHY_TITLE, WHY_SPOKEN, True) if _is_history(topic) else (PSY_TITLE, PSY_SPOKEN, True)]
        s += [(ln, ln, False) for ln in psy]
    s += [("सीख: " + lesson, "सीख: " + lesson, True), (SUBSCRIBE, SUB_SPOKEN, False)]
    return s


def title(topic):
    t = topic["title"].replace("<", "").replace(">", "")
    return f"{t} | {_label(topic).rstrip('?')} #Shorts"[:100]


def description(topic):
    story, psy, lesson = parts(topic)
    q = topic.get("question") or "आपको इससे क्या सीख मिली? कमेंट में ज़रूर बताइए 👇"
    tags = " ".join(mv.growth.hashtags(topic))
    from captions import standalone
    label = _label(topic) if _is_history(topic) or _is_law(topic) else _label(topic) + ":"
    psy = [standalone(psy[0]), *psy[1:]]
    import apps
    kind = apps.type_line(apps.video_type(mv.growth.category(topic)), "youtube")
    return (f"{topic['title']}\n{kind}\n\n{story[0]}\n\n{'🔍' if _is_history(topic) else '⚖️' if _is_law(topic) else '🧠'} {label} {' '.join(psy)}\n"
            f"✅ सीख: {lesson}\n\n{q}\n"
            f"👍 अच्छा लगा तो लाइक कीजिए, 💬 कमेंट में अपनी राय लिखिए।\n"
            f"🔔 रोज़ एक नई सीख के लिए चैनल को सब्सक्राइब करें।\n"
            f"🙏 दोस्तों और परिवार के साथ शेयर कीजिए।\n\n"
            f"स्रोत (Source): {topic['source']}\n"
            + (f"🔗 कोर्ट का पूरा फ़ैसला पढ़ें: {topic['source_url']}\n" if topic.get("source_url") else "")
            + f"Video footage: Pixabay\n"
            + ("Photos: Wikimedia Commons: " + "; ".join(dict.fromkeys(mv.backgrounds.CREDITS)) + "\n"
               if mv.backgrounds.CREDITS else "") +
            f"{mv.AI_NOTE}\n\n{mv.follow_links()}\n\n{tags} #Shorts").replace("<", "").replace(">", "")


def _trim(mp4):
    """Last resort: speed up at most 1.06x, then cut at the limit with a fade."""
    dur = mv.duration(str(mp4))
    r = min(dur / LIMIT, 1.06)
    out = Path(mp4).with_name(Path(mp4).stem + "_60.mp4")
    fade = LIMIT - 1.0
    mv.run(["ffmpeg", "-y", "-i", str(mp4), "-filter_complex",
            f"[0:v]setpts=PTS/{r:.4f},fade=t=out:st={fade}:d=1[v];"
            f"[0:a]atempo={r:.4f},afade=t=out:st={fade}:d=1[a]", "-map", "[v]", "-map", "[a]",
            "-t", str(LIMIT), *mv.ENC, "-movflags", "+faststart", str(out)])
    out.replace(mp4)


def make_short(topic, out_dir, engine=None, voice=None):
    engine = engine or os.environ.get("TTS_ENGINE", "edge")
    voice = voice or os.environ.get("TTS_VOICE", "hi-IN-MadhurNeural")
    check_clean(topic)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    saved = {k: os.environ.get(k) for k in ("STYLE", "BACKGROUND")}
    os.environ["STYLE"], os.environ["BACKGROUND"] = "story", "video"
    try:
        mp4 = None
        import yt_trends  # aim for the length of this group's trending Shorts
        aim = yt_trends.target_seconds(topic, LIMIT)
        for drop in range(4):
            mp4 = mv.make_story_video(dict(topic, _slides=slides(topic, drop),
                                              story_scenes=topic.get("short_scenes") or topic.get("story_scenes")), out_dir, engine, voice)
            dur = mv.duration(str(mp4))
            print(f"YouTube Short ({drop} lines dropped): {dur:.1f}s (aim {aim:.0f}s)")
            if dur <= aim:
                break
        if mv.duration(str(mp4)) > LIMIT:
            _trim(mp4)
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    (out_dir / f"{topic['id']}.txt").write_text(title(topic) + "\n\n" + description(topic),
                                              encoding="utf-8")
    return mp4


def main():
    mv.load_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", required=True)
    ap.add_argument("--out", default=str(mv.ROOT / "output" / "yt"))
    a = ap.parse_args()
    topic = next(t for t in mv.load_topics() if t["id"] == a.topic)
    print(make_short(mv.growth.with_hook(topic, 0), a.out))


if __name__ == "__main__":
    main()
