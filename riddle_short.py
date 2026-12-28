"""The daily quiz (riddle.py) as a YouTube Short: the question, a 5-second
countdown, then the answer to yesterday's question.

YouTube's API can't make quiz posts, so the Short goes out by itself instead.
Each step appears as the voice says it, next to a watch that runs the countdown.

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


def script(r, prev=None):
    """[(stage, spoken line)]; "count" is the silent countdown."""
    lines = [("hook", r["hook"])] + [(f"step{i}", x[2]) for i, x in enumerate(r["steps"], 1)]
    lines += [("ask", f"{r['ask']} सोचिए, पाँच सेकंड हैं।"), ("count", ""),
              ("tell", "कमेंट में अपना जवाब और हिसाब बताइए। सही जवाब कल के वीडियो में।")]
    if prev:
        lines.append(("prev", f"और कल के सवाल का सही जवाब था, {prev['answer_say']}।"))
    return lines + [("cta", CTA)]


def frame(r, stage, prev=None):
    im = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(im)
    a, b = (24, 60, 110), (12, 120, 120)
    for y in range(H):
        d.line([(0, y), (W, y)], fill=tuple(int(a[i] + (b[i] - a[i]) * y / H) for i in range(3)))
    if stage == "cta":  # at the top, clear of YouTube's own buttons
        riddle.ask_pill(d, 140, riddle.MORE + " सब्सक्राइब करें", 46)
    elif stage == "prev":
        text = f"कल का सही जवाब: {riddle.answer_text(prev)}"
        riddle.ask_pill(d, 140, text, riddle.fit(d, text, 56, 860))
    else:
        riddle._center(d, 140, r["hook"], riddle.fit(d, r["hook"], 64, W - 120), riddle.CREAM)
    mv.type_pill(d, 240, apps.video_type("riddle"), 38)
    order = [s for s, _ in script(r, prev)]
    now = order.index(stage)
    n = len(r["steps"])
    pitch = min(496 / n, 150)
    y = 610 + (496 - pitch * n) / 2
    for i in range(sum(s.startswith("step") for s in order[:now + 1])):
        riddle.row(d, r, i, y + i * pitch, pitch - 14, lit=stage == f"step{i + 1}")
    if "ask" in order[:now + 1]:
        riddle._center(d, 1160, r["ask"], riddle.fit(d, r["ask"], 58, W - 120), riddle.CREAM)
        riddle.choices(d, r, 1222, 108, 92)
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


def timeline(r, prev, voice, tmp):
    lines = script(r, prev)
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


def render(r, out_dir, prev=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="riddle_"))
    sound, marks = timeline(r, prev, os.environ.get("TTS_VOICE", "hi-IN-MadhurNeural"), tmp)
    total = len(sound) / SR
    if total > LIMIT and prev:  # too long for a Short: yesterday's answer stays in the description
        return render(r, out_dir)
    if total > LIMIT:
        raise RuntimeError(f"riddle {r['id']} is {total:.0f} s, over {LIMIT:.0f} s")
    sound.tofile(tmp / "voice.f32")
    cards = {s: frame(r, s, prev) for s, _, _ in marks}
    out = out_dir / f"{r['id']}_yt.mp4"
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
    print(f"riddle {r['id']}: {total:.1f}s -> {out}", flush=True)
    return out


def title(r):
    return f"{r['hook']} {r['ask']} #Shorts"[:100]


def description(r, prev=None):
    return riddle.caption(r, "youtube", prev, video=True, note=mv.AI_NOTE) + " #Shorts"


def schedule(r, prev, publish_at):
    """Upload now, public at publish_at. Returns the YouTube id."""
    import youtube
    mp4 = render(r, mv.ROOT / "output" / "riddle", prev)
    meta = youtube.metadata("riddle:" + r["id"], "")
    meta["snippet"].update(title=title(r), description=description(r, prev),
                           tags=["पहेली", "दिमागी सवाल", "paheli", "riddle in hindi", "maths riddle", "quiz", "business", "Shorts"])
    meta["status"].update(privacyStatus="private",
                          publishAt=publish_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"))
    return youtube.upload(youtube.access_token(), mp4, meta)[0]


def main():
    mv.load_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", required=True)
    ap.add_argument("--out", default="output/riddle")
    a = ap.parse_args()
    every = riddle.load()
    i = next(i for i, x in enumerate(every) if x["id"] == a.id)
    mp4 = render(every[i], a.out, every[i - 1])
    mp4.with_suffix(".txt").write_text(title(every[i]) + "\n\n" + description(every[i], every[i - 1]), encoding="utf-8")


if __name__ == "__main__":
    main()
