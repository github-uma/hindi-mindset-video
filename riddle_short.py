"""The tricky question (riddle.py) as two YouTube Shorts: the question with a
5-second countdown, and the answer the next day.

YouTube's API can't make quiz posts, so these Shorts go out by themselves
instead. The picture is the poster's own table: each deal appears as the voice
says it, next to a watch whose hand runs the countdown.

    python riddle_short.py --id watch-bought-twice --out samples/riddle   # nothing is posted
"""
import argparse
import math
import os
import subprocess
import tempfile
from datetime import timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import apps
import make_video as mv
import poster
import riddle
from bhajan import SR, _read_wav

W, H, FPS = 1080, 1920, 30
COUNTDOWN, GAP, FADE = 5, 0.3, 0.25
LIMIT = 58.5
CTA = "ऐसे ही दिमागी सवालों के लिए चैनल को सब्सक्राइब कीजिए। अच्छा लगा तो लाइक और कमेंट कीजिए, और बेल आइकन दबाकर नोटिफ़िकेशन ऑन कीजिए।"
WATCH, R = (W // 2, 440), 125


def script(r, answer):
    """[(stage, spoken line)]; "count" is the silent countdown."""
    lines = [tuple(x) for x in r["say_answer" if answer else "say"]]
    return lines + [("cta", CTA)]


def frame(r, stage, answer):
    im = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(im)
    a, b = (24, 60, 110), (12, 120, 120)
    for y in range(H):
        d.line([(0, y), (W, y)], fill=tuple(int(a[i] + (b[i] - a[i]) * y / H) for i in range(3)))
    if stage == "cta":  # at the top, clear of YouTube's own buttons
        riddle.ask_pill(d, 140, riddle.MORE + " सब्सक्राइब करें", 46)
    else:
        riddle._center(d, 140, "सही जवाब" if answer else r["hook"], 64, riddle.CREAM)
    mv.type_pill(d, 240, apps.video_type("riddle"), 38)
    order = [s for s, _ in script(r, answer)]
    now = order.index(stage)
    # steps are shown once said; the answer video starts with all of them
    shown = 4 if answer else sum(s.startswith("step") for s in order[:now + 1])
    lit = {"deal1": (0, 1), "deal2": (2, 3)}.get(stage, (int(stage[4:]) - 1,) if stage.startswith("step") else ())
    y = 610
    for i, (label, amount) in enumerate(r["steps"][:shown]):
        d.rounded_rectangle((90, y, W - 90, y + 108), 28, fill=riddle.CREAM if i in lit else (255, 255, 255))
        d.ellipse((114, y + 24, 174, y + 84), fill=riddle.INK)
        d.text((144, y + 54), str(i + 1), font=mv.font(36), fill="white", anchor="mm")
        d.text((200, y + 54), label, font=mv.font(48), fill=riddle.INK, anchor="lm")
        d.text((W - 125, y + 54), f"₹{amount}", font=mv.font(60),
               fill=(20, 130, 70) if i % 2 else (190, 50, 40), anchor="rm")
        y += 124
    if not answer and "ask" in order[:now + 1]:
        riddle._center(d, 1160, r["ask"], 58, riddle.CREAM)
        for i, o in enumerate(r["options"]):
            x, yy = 90 + (i % 2) * 460, 1222 + (i // 2) * 108
            d.rounded_rectangle((x, yy, x + 440, yy + 92), 46, outline="white", width=4)
            d.text((x + 220, yy + 46), o, font=mv.font(46), fill="white", anchor="mm")
    if answer:
        for i, need in enumerate(("deal1", "deal2")):
            if need in order[:now + 1]:
                riddle._center(d, 1160 + i * 66, r["why"][i], 46)
        if "total" in order[:now + 1]:
            riddle._center(d, 1318, f"कुल फ़ायदा {r['options'][r['answer']]}", 80, riddle.GREEN)
        if "lesson" in order[:now + 1]:
            riddle._center(d, 1424, r["lesson"], 40, riddle.CREAM)
    d.rounded_rectangle((170, 1484, W - 170, 1586), 50, fill=(255, 255, 255))
    d.text((W // 2, 1535), poster.page_name(), font=mv.font(62), fill=(30, 30, 40), anchor="mm")
    if stage == "cta":
        riddle._center(d, 1640, "लाइक, कमेंट, सब्सक्राइब और बेल आइकन", 44, riddle.CREAM)
    return im


def watch(im, t, left=None):
    """Watch with moving hands; during the countdown an arc and the seconds left."""
    s, c = 2, 180  # drawn at double size for smooth edges
    p = Image.new("RGBA", (c * 2 * s, c * 2 * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(p)

    def ring(r, **kw):
        d.ellipse([(c - r) * s, (c - r) * s, (c + r) * s, (c + r) * s], **kw)
    d.rounded_rectangle([(c - 45) * s, 4 * s, (c + 45) * s, (2 * c - 4) * s], 20 * s, fill=(120, 72, 40))
    ring(R + 12, fill=(214, 170, 80))
    ring(R, fill=(250, 248, 240))
    for h in range(12):
        a = math.radians(h * 30)
        d.line([((c + math.sin(a) * q) * s, (c - math.cos(a) * q) * s) for q in (R - 22, R - 8)], fill=riddle.INK, width=5 * s)
    if left is None:
        for turn, size, w, col in ((t / 60 + .84, 62, 9, riddle.INK), (t / 5, 92, 6, (190, 50, 40))):
            a = 2 * math.pi * turn
            d.line([(c * s, c * s), ((c + math.sin(a) * size) * s, (c - math.cos(a) * size) * s)], fill=col, width=w * s)
        ring(9, fill=riddle.INK)
    else:
        d.arc([(c - R + 6) * s, (c - R + 6) * s, (c + R - 6) * s, (c + R - 6) * s], -90, -90 + 360 * left / COUNTDOWN,
              fill=(190, 50, 40), width=16 * s)
        d.text((c * s, c * s), str(max(1, math.ceil(left))), font=mv.font(110 * s), fill=riddle.INK, anchor="mm")
    p = p.resize((c * 2, c * 2), Image.LANCZOS)
    im.paste(p, (WATCH[0] - c, WATCH[1] - c), p)


def tick(n):
    t = np.arange(n) / SR
    return (.22 * np.sin(2 * math.pi * 1400 * t) * np.exp(-t * 70)).astype(np.float32)


def timeline(r, answer, voice, tmp):
    lines = script(r, answer)
    files = mv.narrate([x for s, x in lines if s != "count"], tmp, voice)
    if not files:
        raise RuntimeError("the voice service gave no narration")
    files, parts, marks, t = iter(files), [], [], 0.0
    for stage, _ in lines:
        if stage == "count":
            a = np.zeros(COUNTDOWN * SR, np.float32)
            for i in range(COUNTDOWN):
                a[i * SR:i * SR + SR // 4] = tick(SR // 4)
        else:
            a = np.concatenate([_read_wav(next(files)), np.zeros(int(GAP * SR), np.float32)])
        marks.append((stage, t, t + len(a) / SR))
        parts.append(a)
        t += len(a) / SR
    return np.concatenate(parts).astype(np.float32), marks


def render(r, out_dir, answer=False):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="riddle_"))
    sound, marks = timeline(r, answer, os.environ.get("TTS_VOICE", "hi-IN-MadhurNeural"), tmp)
    total = len(sound) / SR
    if total > LIMIT:
        raise RuntimeError(f"riddle {r['id']} is {total:.0f} s, over {LIMIT:.0f} s")
    sound.tofile(tmp / "voice.f32")
    cards = {s: frame(r, s, answer) for s, _, _ in marks}
    out = out_dir / f"{r['id']}_{'answer' if answer else 'question'}_yt.mp4"
    ff = subprocess.Popen(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
         "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", str(tmp / "voice.f32"),
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
         "-ar", "48000", "-shortest", "-metadata", "comment=AI-generated content (AI voice and visuals)", str(out)],
        stdin=subprocess.PIPE)
    k = 0
    for i in range(int(total * FPS)):
        t = i / FPS
        while k + 1 < len(marks) and t >= marks[k + 1][1]:
            k += 1
        stage, start, end = marks[k]
        x = (t - start) / FADE
        im = Image.blend(cards[marks[k - 1][0]], cards[stage], x) if k and x < 1 else cards[stage].copy()
        watch(im, t, end - t if stage == "count" else None)
        ff.stdin.write(im.tobytes())
    ff.stdin.close()
    if ff.wait():
        raise RuntimeError("ffmpeg failed")
    mv.add_music(out)
    print(f"riddle {r['id']} {'answer' if answer else 'question'}: {total:.1f}s -> {out}", flush=True)
    return out


def title(r, answer=False):
    return f"{r['yt_title_answer' if answer else 'yt_title']} #Shorts"[:100]


def description(r, answer=False):
    text = riddle.caption(r, "youtube", answer, kind="video", note=mv.AI_NOTE)
    return text + " #Shorts"


def schedule(r, answer, publish_at):
    """Upload now, public at publish_at. Returns the YouTube id."""
    import youtube
    mp4 = render(r, mv.ROOT / "output" / "riddle", answer)
    meta = youtube.metadata("riddle:" + r["id"], "")
    meta["snippet"].update(title=title(r, answer), description=description(r, answer),
                           tags=["पहेली", "दिमागी सवाल", "paheli", "riddle in hindi", "maths riddle", "business", "Shorts"])
    meta["status"].update(privacyStatus="private",
                          publishAt=publish_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"))
    return youtube.upload(youtube.access_token(), mp4, meta)[0]


def main():
    mv.load_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", required=True)
    ap.add_argument("--out", default="output/riddle")
    a = ap.parse_args()
    r = next(x for x in riddle.load() if x["id"] == a.id)
    for answer in (False, True):
        mp4 = render(r, a.out, answer)
        mp4.with_suffix(".txt").write_text(title(r, answer) + "\n\n" + description(r, answer), encoding="utf-8")


if __name__ == "__main__":
    main()
