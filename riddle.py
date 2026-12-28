"""The daily quiz (20:05 IST): one tricky shop question with four choices, and
the answer to yesterday's. schedule_ahead.py picks the day's question.

    python riddle.py --out output/riddle    # every question's posters, nothing is posted

The poster shows the choices but never tells people what to comment: Meta ranks
posts lower when they openly ask for comments or votes. On Instagram poll()
gives the same choices as tappable poll buttons (a vote, not a comment).
"""
import argparse
import json
import re
from pathlib import Path

from PIL import Image, ImageDraw

import apps
import poster
import rules
from make_video import ROOT, font, type_pill, wrap

W, H = poster.PW, poster.PH
CREAM, INK = (255, 230, 150), (30, 30, 40)
GREEN = (120, 235, 160)
QUESTION = "आपका जवाब क्या है, और हिसाब कैसे लगाया?"
TAGS = "#MahanLogonKiSeekh #MathsMagic #SmallBusinessIndia #Paheli #DimagiSawal"
MORE = "ऐसे ही दिमागी सवालों के लिए"  # the follow / subscribe ask is tied to the riddles
LOOK = 3  # raise it to have already queued riddle posters made again (schedule_ahead.py)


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


def card(r, prev=None):
    """Card for poster.py. prev: yesterday's question, whose answer is shown."""
    if problems(r):
        raise RuntimeError(f"Riddle {r['id']}: {problems(r)}")
    return {"kind": "riddle", "topic": r["id"], "riddle": r, "prev": prev, "look": LOOK, "poll": poll(r)}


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


def draw(r, out, app="facebook", prev=None):
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    a, b = (24, 60, 110), (12, 120, 120)
    for y in range(H):
        d.line([(0, y), (W, y)], fill=tuple(int(a[i] + (b[i] - a[i]) * y / H) for i in range(3)))
    _center(d, 85, r["hook"], fit(d, r["hook"], 62, W - 120), CREAM)
    type_pill(d, 178, apps.poster_type("riddle"), 34)
    _center(d, 262, r["intro"], fit(d, r["intro"], 40, W - 120))
    n = len(r["steps"])
    pitch = min(380 / n, 135)
    y = 322 + (380 - pitch * n) / 2
    for i in range(n):
        row(d, r, i, y, pitch - 11)
        y += pitch
    _center(d, 745, r["ask"], fit(d, r["ask"], 54, W - 120), CREAM)
    choices(d, r, 800, 100, 84)
    note = "सही जवाब कल के पोस्टर में"
    if prev:
        note = f"कल का सही जवाब: {answer_text(prev)}  |  आज का जवाब कल"
    _center(d, H - 312, note, fit(d, note, 36, W - 120), CREAM)
    ask_pill(d, H - 248, MORE + " फ़ॉलो करें", 42)
    poster.draw_brand(d, H, app)
    img.save(out, quality=92)


def caption(r, app="facebook", prev=None, video=False, note=""):
    """video: the YouTube Short (riddle_short.py)."""
    name = apps.video_type("riddle") if video else apps.poster_type("riddle")
    steps = "\n".join(f"{i}. {s[0]}: {s[1]}" for i, s in enumerate(r["steps"], 1))
    parts = [f"{r['hook']} {r['ask']} 🤔\n{apps.type_line(name, app, poster=not video)}", f"{r['intro']}\n{steps}",
             f"{QUESTION}\nसही जवाब कल के {'वीडियो' if video else 'पोस्टर'} में।"]
    if prev:
        parts.append(f"✅ कल का सवाल ({prev['name']}): {prev['ask']}\nसही जवाब: {answer_text(prev)}\n"
                     + "\n".join(prev["why"]) + f"\n🎯 सीख: {prev['lesson']}")
    parts.append(f"🧠 {MORE} {'चैनल को सब्सक्राइब' if app == 'youtube' else 'पेज को फ़ॉलो'} करें")
    parts += [x for x in (f"📚 {r['source']}" if r.get("source") else "", note) if x]
    return rules.finalize("\n\n".join(parts) + f"\n\n{TAGS}", app, poster=not video)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", help="only this question")
    ap.add_argument("--out", default="output/riddle")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    every = load()
    for i, r in enumerate(every):
        if a.id not in (None, r["id"]):
            continue
        if problems(r):
            raise SystemExit(f"{r['id']}: {problems(r)}")
        for app in ("facebook", "instagram"):
            draw(r, out / f"{r['id']}_{app}.jpg", app, every[i - 1])
            (out / f"{r['id']}_{app}.txt").write_text(caption(r, app, every[i - 1]), encoding="utf-8")


if __name__ == "__main__":
    main()
