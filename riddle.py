"""Tricky shop question as a poster, with its answer poster for the next day.

    python riddle.py --out output/riddle    # posters and captions, nothing is posted

The question poster shows the choices but never tells people what to comment:
Meta ranks posts lower when they openly ask for comments or votes. On Instagram
poll() gives the same choices as tappable poll buttons (a vote, not a comment).
"""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw

import apps
import poster
import rules
from make_video import ROOT, font, type_pill, wrap

W, H = poster.PW, poster.PH
CREAM, INK = (255, 230, 150), (30, 30, 40)
GREEN = (120, 235, 160)
MORE = "ऐसे ही दिमागी सवालों के लिए"  # the follow / subscribe ask is tied to the riddles
LOOK = 2  # raise it to have already queued riddle posters made again (schedule_ahead.py)


def load():
    return json.loads((ROOT / "content" / "riddles.json").read_text(encoding="utf-8"))


def profit(r):
    """Buy and sell steps alternate, starting with a buy."""
    return sum(amount if i % 2 else -amount for i, (_, amount) in enumerate(r["steps"]))


def problems(r):
    out = []
    if r["options"][r["answer"]] != f"₹{profit(r)}":
        out.append(f"answer should be ₹{profit(r)}")
    if not 2 <= len(r["options"]) <= 4 or any(not 1 <= len(o) <= 25 for o in r["options"]):
        out.append("Instagram polls take 2 to 4 options of 1 to 25 characters")
    if len(poll(r)) > 200:
        out.append("poll is over Instagram's 200 characters")
    return out


def poll(r):
    """Value for Instagram's poll_attachment. Its question is the caption."""
    return json.dumps({f"option_{k}": o for k, o in zip("abcd", r["options"])},
                      ensure_ascii=False, separators=(",", ":"))


def card(riddle_id, answer=False):
    """Card for poster.py. Only the question gets the poll."""
    r = next(x for x in load() if x["id"] == riddle_id)
    if problems(r):
        raise RuntimeError(f"Riddle {riddle_id}: {problems(r)}")
    c = {"kind": "riddle", "topic": r["id"], "riddle": r, "answer": answer, "look": LOOK}
    return c if answer else dict(c, poll=poll(r))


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


def draw(r, out, app="facebook", answer=False):
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    a, b = (24, 60, 110), (12, 120, 120)
    for y in range(H):
        d.line([(0, y), (W, y)], fill=tuple(int(a[i] + (b[i] - a[i]) * y / H) for i in range(3)))
    _center(d, 85, "सही जवाब" if answer else r["hook"], 62, CREAM)
    type_pill(d, 178, apps.poster_type("riddle"), 34)
    if not answer:
        y = _center(d, 262, r["intro"], 40)
    else:
        y = _center(d, 250, r["ask"], 46)
    y += 5
    for i, (label, amount) in enumerate(r["steps"]):
        d.rounded_rectangle((90, y, W - 90, y + 84), 26, fill=(255, 255, 255))
        d.ellipse((112, y + 14, 168, y + 70), fill=INK)
        d.text((140, y + 42), str(i + 1), font=font(34), fill="white", anchor="mm")
        d.text((195, y + 42), label, font=font(42), fill=INK, anchor="lm")
        d.text((W - 125, y + 42), f"₹{amount}", font=font(52),
               fill=(20, 130, 70) if i % 2 else (190, 50, 40), anchor="rm")
        y += 95
    if not answer:
        y = _center(d, y + 45, r["ask"], 54, CREAM)
        for i, o in enumerate(r["options"]):
            x, yy = 90 + (i % 2) * 460, y - 15 + (i // 2) * 100
            d.rounded_rectangle((x, yy, x + 440, yy + 84), 42, outline="white", width=4)
            d.text((x + 220, yy + 42), o, font=font(42), fill="white", anchor="mm")
        _center(d, H - 312, "सही जवाब कल के पोस्टर में", 36, CREAM)
    else:
        y += 34
        for line in r["why"]:
            y = _center(d, y, line, 42)
        y = _center(d, y + 30, f"कुल फ़ायदा {r['options'][r['answer']]}", 72, GREEN)
        _center(d, y - 12, r["lesson"], 38, CREAM)
    ask_pill(d, H - 248, MORE + " फ़ॉलो करें", 42)
    poster.draw_brand(d, H, app)
    img.save(out, quality=92)


def caption(r, app="facebook", answer=False, kind="poster", note=""):
    """kind "video": the YouTube Shorts (riddle_short.py)."""
    is_poster = kind == "poster"
    name = apps.poster_type("riddle") if is_poster else apps.video_type("riddle")
    kind = apps.type_line(name, app, poster=is_poster)
    steps = "\n".join(f"{i}. {label}: ₹{amount}" for i, (label, amount) in enumerate(r["steps"], 1))
    if answer:
        body = (f"{r['ask']} सही जवाब: {r['options'][r['answer']]}\n{kind}\n\n{steps}\n\n"
                + "\n".join(r["why"]) + f"\n\n🎯 सीख: {r['lesson']}\n\n"
                "क्या आपकी दुकान या घर के हिसाब में भी कभी ऐसी उलझन हुई है?")
    else:
        body = (f"{r['hook']} {r['ask']} 🤔\n{kind}\n\n{r['intro']}\n{steps}\n\n{r['question']}\n"
                f"सही जवाब कल के {'पोस्टर' if is_poster else 'वीडियो'} में।\n\n📚 {r['source']}")
    body += f"\n\n🧠 {MORE} {'चैनल को सब्सक्राइब' if app == 'youtube' else 'पेज को फ़ॉलो'} करें"
    if note:
        body += f"\n\n{note}"
    return rules.finalize(f"{body}\n\n{r['tags']}", app, poster=is_poster)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--id")
    ap.add_argument("--out", default="output/riddle")
    a = ap.parse_args()
    r = next(x for x in load() if a.id in (None, x["id"]))
    if problems(r):
        raise SystemExit(problems(r))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for app in ("facebook", "instagram"):
        for name, answer in (("question", False), ("answer", True)):
            draw(r, out / f"{name}_{app}.jpg", app, answer)
            (out / f"{name}_{app}.txt").write_text(caption(r, app, answer), encoding="utf-8")
    print(poll(r))


if __name__ == "__main__":
    main()
