"""The daily quiz (20:05 IST): one tricky shop question with four choices, and
the answer to yesterday's. schedule_ahead.py picks the day's question.

A 9:16 poster with one of the Page owner's songs under it, on all three apps.
Nobody speaks: everything is written, so people read, listen and work it out
(user's choice, Dec 28 2026). It is a video because photo posts carry no sound.

    python riddle.py --id raise-then-cut --out samples/riddle    # nothing is posted

The poster shows the choices but never tells people what to comment: Meta ranks
posts lower when they openly ask for comments or votes. On Instagram poll()
gives the same choices as tappable poll buttons (a vote, not a comment).
"""
import argparse
import json
import os
import re
from datetime import date, timezone
from pathlib import Path

from PIL import Image, ImageDraw

import apps
import ghazal
import poster
import rules
from make_video import ROOT, font, load_env, type_pill, wrap

W, H, FPS = ghazal.W, ghazal.H, ghazal.FPS
CREAM, INK = (255, 230, 150), (30, 30, 40)
QUESTION = "आपका जवाब क्या है, और हिसाब कैसे लगाया?"
TAGS = "#MahanLogonKiSeekh #MathsMagic #SmallBusinessIndia #Paheli #DimagiSawal"
MORE = "ऐसे ही दिमागी सवालों के लिए"  # the follow / subscribe ask is tied to the riddles
ASKS = "लाइक और कमेंट कीजिए, बेल आइकन से नोटिफ़िकेशन ऑन कीजिए"
JOIN = {"fb": "फ़ॉलो करें", "yt": "सब्सक्राइब करें"}  # Facebook and Instagram share one video
MOODS = {"karm", "samay", "baantna"}  # songs about work, time and money suit a shop question
STYLE = "quiz-song"  # style name in state.json
LOOK = 4  # raise it to have already queued quiz posts made again (schedule_ahead.py)


def load():
    return json.loads((ROOT / "content" / "riddles.json").read_text(encoding="utf-8"))


def _number(text):
    m = re.search(r"\d[\d,]*(?:\.\d+)?", text)
    return float(m.group(0).replace(",", "")) if m else 0.0


def problems(r):
    out = []
    # calc is plain arithmetic from our own file: digits and + - * / ( ) only
    if not re.fullmatch(r"[\d+\-*/(). ]+", r["calc"]):
        out.append("calc may only hold numbers and + - * / ( )")
    elif abs(eval(r["calc"]) - _number(r["options"][r["answer"]])) > 1e-6:
        out.append(f"the marked answer is {r['options'][r['answer']]}, but calc gives {eval(r['calc'])}")
    if not 2 <= len(r["options"]) <= 4 or any(not 1 <= len(o) <= 25 for o in r["options"]):
        out.append("Instagram polls take 2 to 4 options of 1 to 25 characters")
    if len(set(r["options"])) != len(r["options"]):
        out.append("two choices are the same")
    if len(poll(r)) > 200:
        out.append("poll is over Instagram's 200 characters")
    if not 2 <= len(r["steps"]) <= 4 or len(r["why"]) != 3:
        out.append("needs 2 to 4 steps and 3 lines of working")
    return out


def poll(r):
    """Value for Instagram's poll_attachment. Its question is the caption."""
    return json.dumps({f"option_{k}": o for k, o in zip("abcd", r["options"])},
                      ensure_ascii=False, separators=(",", ":"))


def answer_text(r):
    return r["options"][r["answer"]]


def clip_for(day):
    """The part of the user's songs for this date: they take turns, so two days
    running never sound the same."""
    fit = [c for c in ghazal.load_songs()["clips"] if MOODS & set(c["moods"])]
    order = [c for pair in zip(fit[::2], fit[1::2]) for c in pair[::-1]] + fit[len(fit) // 2 * 2:]
    return order[day.toordinal() % len(order)]


def credit(clip):
    return f"🎵 गीत: {clip['title']} ({ghazal.load_songs()['credit']})"


def ask_pill(d, cy, text, size):
    f = font(size)
    w = d.textlength(text, font=f) / 2 + size
    d.rounded_rectangle((W / 2 - w, cy - size * .82, W / 2 + w, cy + size * .82), int(size * .82), fill=(255, 214, 70))
    d.text((W // 2, cy), text, font=f, fill=INK, anchor="mm")


def _center(d, y, text, size, fill="white", width=W - 160):
    f = font(size)
    for line in wrap(d, text, f, width):
        d.text((W // 2, y), line, font=f, fill=fill, anchor="mm", stroke_width=2, stroke_fill=(0, 0, 0))
        y += int(size * 1.4)
    return y


def fit(d, text, size, width):
    """Largest font up to size that keeps text on one line."""
    while size > 28 and d.textlength(text, font=font(size)) > width:
        size -= 2
    return size


def row(d, r, i, y, h, lit=False):
    label, value = r["steps"][i][:2]
    d.rounded_rectangle((90, y, W - 90, y + h), 26, fill=CREAM if lit else (255, 255, 255))
    m = y + h / 2
    d.ellipse((112, m - 28, 168, m + 28), fill=INK)
    d.text((140, m), str(i + 1), font=font(34), fill="white", anchor="mm")
    vf = font(52)
    color = ((20, 130, 70) if i % 2 else (190, 50, 40)) if r.get("trade") else (18, 90, 130)
    d.text((W - 125, m), value, font=vf, fill=color, anchor="rm")
    room = W - 125 - d.textlength(value, font=vf) - 25 - 195
    d.text((195, m), label, font=font(fit(d, label, 46, room)), fill=INK, anchor="lm")


def choices(d, r, y, gap, h):
    for i, o in enumerate(r["options"]):
        x, yy = 90 + (i % 2) * 460, y + (i // 2) * gap
        d.rounded_rectangle((x, yy, x + 440, yy + h), h // 2, outline="white", width=4)
        d.text((x + 220, yy + h // 2), o, font=font(fit(d, o, 44, 390)), fill="white", anchor="mm")


def draw(r, prev=None, cut="fb", lit=None):
    """The whole poster. lit: the step that is marked right now."""
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    a, b = (24, 60, 110), (12, 120, 120)
    for y in range(H):
        d.line([(0, y), (W, y)], fill=tuple(int(a[i] + (b[i] - a[i]) * y / H) for i in range(3)))
    _center(d, 200, r["hook"], fit(d, r["hook"], 66, W - 120), CREAM)
    type_pill(d, 300, apps.video_type("riddle"), 38)
    _center(d, 392, r["intro"], fit(d, r["intro"], 44, W - 120))
    n = len(r["steps"])
    pitch = min(530 / n, 150)
    y = 455 + (530 - pitch * n) / 2
    for i in range(n):
        row(d, r, i, y, pitch - 13, lit=i == lit)
        y += pitch
    _center(d, 1055, r["ask"], fit(d, r["ask"], 62, W - 120), CREAM)
    choices(d, r, 1115, 112, 96)
    if prev:
        note = f"कल का सही जवाब: {answer_text(prev)}"
        _center(d, 1385, note, fit(d, note, 44, W - 120), CREAM)
    _center(d, 1442 if prev else 1410, "आज का सही जवाब कल", 36)
    d.rounded_rectangle((170, 1494, W - 170, 1594), 50, fill=(255, 255, 255))   # page name on every poster (rule 12)
    d.text((W // 2, 1544), poster.page_name(), font=font(62), fill=INK, anchor="mm")
    ask_pill(d, 1648, f"{MORE} {JOIN[cut]}", 40)
    _center(d, 1716, ASKS, fit(d, ASKS, 32, W - 200))
    return img


def render(r, out_dir, day, prev=None, cut="fb"):
    """Poster video for this date, as long as its part of the song."""
    if problems(r):
        raise RuntimeError(f"Riddle {r['id']}: {problems(r)}")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    clip = clip_for(day)
    secs = clip["to"] - clip["from"]
    n = len(r["steps"])
    # all is readable from the first moment; the steps light up once, one by one
    marked = [draw(r, prev, cut, i).tobytes() for i in range(n)]
    still = draw(r, prev, cut).tobytes()

    def frames():
        for i in range(int(secs * FPS)):
            k = int((i / FPS - 1) // 1.5) if i >= FPS else n
            yield marked[k] if k < n else still
    out = out_dir / f"{r['id']}_{cut}.mp4"
    ghazal.film(frames(), ghazal.mix(secs, None, ROOT / "assets" / "songs" / f"{clip['song']}.m4a", clip["from"]), out)
    print(f"riddle {r['id']} ({cut}): {secs:.1f}s, song {clip['id']} -> {out}", flush=True)
    return out


def caption(r, day, app="facebook", prev=None):
    steps = "\n".join(f"{i}. {s[0]}: {s[1]}" for i, s in enumerate(r["steps"], 1))
    parts = [f"{r['hook']} {r['ask']} 🤔\n{apps.type_line(apps.video_type('riddle'), app)}", f"{r['intro']}\n{steps}",
             f"{QUESTION}\nसही जवाब कल।"]
    if prev:
        parts.append(f"✅ कल का सवाल ({prev['name']}): {prev['ask']}\nसही जवाब: {answer_text(prev)}\n"
                     + "\n".join(prev["why"]) + f"\n🎯 सीख: {prev['lesson']}")
    parts.append(f"🧠 {MORE} {'चैनल को सब्सक्राइब' if app == 'youtube' else 'पेज को फ़ॉलो'} करें")
    parts += [x for x in (f"📚 {r['source']}" if r.get("source") else "", credit(clip_for(day)) + "\n" + ghazal.AI_NOTE) if x]
    return rules.finalize("\n\n".join(parts) + f"\n\n{TAGS}", app)


def title(r):
    return f"{r['hook']} {r['ask']} #Shorts"[:100]


def description(r, day, prev=None):
    return caption(r, day, "youtube", prev) + " #Shorts"


# ---------------------------------------------------------------- schedule

def record(r, slot_time, reel_id):
    import growth
    return {"id": "riddle:" + r["id"], "at": slot_time.astimezone(timezone.utc).isoformat(),
            "slot_time": slot_time.isoformat(), "scheduled": True, "category": "riddle", "hook": "riddle",
            "style": STYLE, "slot": growth.slot(slot_time), "published": True, "reel_id": reel_id,
            "look": LOOK, "poll": poll(r)}


def schedule(r, prev, slot_time):
    """Queue it as a Facebook Reel and record it in state.json. Instagram copies
    it from Facebook (with the poll), schedule_ahead.fill_riddle_shorts() gives
    YouTube its own cut."""
    from post_facebook import _rupload, mark_ai
    from run_daily import STATE, load_state
    day = slot_time.date()
    print(f"[{slot_time:%a %d %b %H:%M} IST] riddle {r['id']}", flush=True)
    mp4 = render(r, ROOT / "output" / "riddle", day, prev)
    res = _rupload(os.environ["FB_PAGE_ID"], os.environ["FB_PAGE_TOKEN"], "video_reels", str(mp4),
                   {"video_state": "SCHEDULED", "description": caption(r, day, prev=prev),
                    "scheduled_publish_time": str(int(slot_time.timestamp()))})
    print(f"  scheduled reel {res['video_id']}: {res.get('message', res)}", flush=True)
    state = load_state()
    state["posted"].append(record(r, slot_time, res["video_id"]))
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    mark_ai(res["video_id"])


def schedule_short(r, prev, slot_time, publish_at):
    """YouTube's cut (Subscribe on it), public at publish_at. Returns the YouTube id."""
    import youtube
    day = slot_time.date()
    mp4 = render(r, ROOT / "output" / "riddle", day, prev, "yt")
    meta = youtube.metadata("riddle:" + r["id"], "")
    meta["snippet"].update(title=title(r), description=description(r, day, prev),
                           tags=["पहेली", "दिमागी सवाल", "paheli", "riddle in hindi", "maths riddle", "quiz", "business", "Shorts"])
    meta["status"].update(privacyStatus="private",
                          publishAt=publish_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"))
    return youtube.upload(youtube.access_token(), mp4, meta)[0]


def main():
    load_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", required=True)
    ap.add_argument("--day", type=date.fromisoformat, default=date.today(), help="picks the song, YYYY-MM-DD")
    ap.add_argument("--out", default="output/riddle")
    a = ap.parse_args()
    every = load()
    i = next(i for i, x in enumerate(every) if x["id"] == a.id)
    for cut, app in (("fb", "facebook"), ("yt", "youtube")):
        mp4 = render(every[i], a.out, a.day, every[i - 1], cut)
        mp4.with_suffix(".txt").write_text(caption(every[i], a.day, app, every[i - 1]), encoding="utf-8")


if __name__ == "__main__":
    main()
