"""Daily "भक्ति वाणी" Reel: a public-domain bhakti verse (Kabir, Tulsidas,
Meera, Surdas, Rahim, Raidas; all centuries old, so free to use) read slowly
over our own raga music matched to the verse's mood (music.py: flute,
tanpura, harmonium, tabla, manjira) and a temple bell, with its meaning.

Everything is made here, for free: verses from content/bhajans.json, voice
from edge-tts, music synthesised with numpy (no copyright claims), visuals
drawn with Pillow. Two cuts are made from the same verse:
  * Facebook/Instagram: ends with "like + comment + follow"
  * YouTube Short:      ends with "like + comment + subscribe" (<= 58.5 s)

Scheduled by schedule_ahead.py at BHAJAN_SLOTS (default 06:05 IST).
BHAJAN=off turns the slot off.

    python bhajan.py --id kabir-dheere-dheere --out samples/bhajan   # sample, nothing posted
"""
import argparse
import asyncio
import json
import math
import os
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import make_video as mv

ROOT = Path(__file__).resolve().parent
W, H = 1080, 1920
SR = 48000
FPS = 30
YT_LIMIT = 58.5
REEL_LIMIT = 89.0
GOLD = (255, 214, 120)
CREAM = (255, 246, 225)

FB_CTA = "अच्छा लगा तो लाइक कीजिए, रोज़ सुबह भक्ति वाणी सुनने के लिए हमें फ़ॉलो कीजिए, बेल आइकन वाला नोटिफ़िकेशन ऑन कीजिए, और अपने परिवार के साथ शेयर कीजिए।"
YT_CTA = "अच्छा लगा तो लाइक कीजिए, रोज़ सुबह भक्ति वाणी के लिए चैनल को सब्सक्राइब कीजिए, और बेल आइकन दबाकर नोटिफ़िकेशन ऑन कीजिए।"
BLESSING = "प्रभु सबका भला करें।"
TAGS = ["#भक्ति", "#भजन", "#दोहे", "#भक्तिवाणी", "#आध्यात्मिक"]
POET_TAG = {"संत कबीर दास": "#कबीर", "गोस्वामी तुलसीदास": "#तुलसीदास", "मीराबाई": "#मीराबाई",
            "संत सूरदास": "#सूरदास", "रहीम": "#रहीम", "संत रैदास": "#रैदास"}


# ---------------------------------------------------------------- content

def load():
    return json.loads((ROOT / "content" / "bhajans.json").read_text(encoding="utf-8"))


def enabled():
    return os.environ.get("BHAJAN", "on") != "off"


def slots():
    import growth
    return growth.bhajan_slots()


def is_slot(when):
    from growth import IST
    return when.astimezone(IST).strftime("%H:%M") in slots()


def record_id(b):
    return "bhajan:" + b["id"]


def pick(posted):
    """Never-posted verses first (file order), then the one posted longest ago."""
    items = load()
    last = {p.get("id"): i for i, p in enumerate(posted)}
    fresh = [b for b in items if record_id(b) not in last]
    return fresh[0] if fresh else min(items, key=lambda b: last[record_id(b)])


def check_safe(b):
    import safety
    text = " ".join([b["title"], b["poet"], b["question"]] + b["verse"] + b["meaning"])
    if not safety.is_clean(text):
        raise RuntimeError(f"bhajan {b['id']} failed the family-safe check: {safety.problems(text)}")


def caption(b):
    """Facebook caption (instagram.py swaps the follow line for Instagram)."""
    verse = "\n".join(b["verse"])
    tags = TAGS[:4] + [POET_TAG.get(b["poet"], "#संतवाणी")]
    import apps
    import hooks  # first line = scroll-stopping hook title
    return (f"🙏 {hooks.title(b)}\n{apps.type_line(apps.video_type('bhakti'))}\n"
            f"{b['title']} | {b['poet']}\n\n{verse}\n\n"
            f"अर्थ: {' '.join(b['meaning'])}\n\n"
            f"{b['question']} 👇\n"
            f"👍 अच्छा लगा तो लाइक कीजिए\n"
            f"💬 कमेंट में ज़रूर लिखिए\n"
            f"🙏 अपने परिवार और दोस्तों के साथ शेयर कीजिए\n"
            f"रोज़ सुबह भक्ति वाणी के लिए पेज को फ़ॉलो करें ✅\n\n"
            f"रचना: {b['poet']} (पारंपरिक रचना)\n{mv.AI_NOTE}\n\n{mv.follow_links()}\n\n" + " ".join(tags))


def yt_title(b):
    import hooks
    head = hooks.title(b)
    if head == b["title"]:
        return f"{b['title']} | {b['poet']} | भक्ति वाणी #Shorts"[:100]
    return f"{head[:100 - len(' #Shorts')].rstrip()} #Shorts"


def yt_description(b):
    verse = "\n".join(b["verse"])
    tags = TAGS + [POET_TAG.get(b["poet"], "#संतवाणी"), "#Shorts"]
    import apps
    import hooks  # first line = scroll-stopping hook title
    return (f"🙏 {hooks.title(b)}\n{apps.type_line(apps.video_type('bhakti'), 'youtube')}\n"
            f"{b['title']} | {b['poet']}\n\n{verse}\n\n"
            f"अर्थ: {' '.join(b['meaning'])}\n\n"
            f"{b['question']} 👇\n"
            f"👍 अच्छा लगा तो लाइक कीजिए\n"
            f"💬 कमेंट में अपनी राय लिखिए\n"
            f"🔔 रोज़ सुबह भक्ति वाणी के लिए चैनल को सब्सक्राइब कीजिए\n\n"
            f"रचना: {b['poet']} (पारंपरिक रचना)\n{mv.AI_NOTE}\n\n{mv.follow_links()}\n\n" + " ".join(tags)).replace("<", "").replace(">", "")


# ---------------------------------------------------------------- audio

def _read_wav(path):
    """Any audio file -> mono float32 at SR."""
    tmp = str(path) + ".48k.wav"
    mv.run(["ffmpeg", "-y", "-i", str(path), "-ac", "1", "-ar", str(SR), "-sample_fmt", "s16", tmp])
    with wave.open(tmp) as w:
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    return data


async def _edge(text, out, voice, rate, pitch):
    import edge_tts
    await edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(out)


_cache = {}


def speak(text, tmp, slow=True):
    """Calm devotional voice: slower and a little lower than the other Reels,
    and NOT sped up to 1.3x. Falls back to the shared tts() chain."""
    key = (text, slow)
    if key in _cache:
        return _cache[key]
    voice = os.environ.get("BHAJAN_VOICE") or os.environ.get("TTS_VOICE", "hi-IN-MadhurNeural")
    base = str(Path(tmp) / f"v{len(_cache):02d}")
    out = None
    if os.environ.get("TTS_ENGINE", "edge") == "edge":
        rate = os.environ.get("BHAJAN_RATE", "-18%") if slow else os.environ.get("BHAJAN_TALK_RATE", "-6%")
        for attempt in range(3):
            try:
                asyncio.run(_edge(text, base + ".mp3", voice, rate, os.environ.get("BHAJAN_PITCH", "-3Hz")))
                if os.path.getsize(base + ".mp3"):
                    out = base + ".mp3"
                    break
            except Exception as exc:
                print(f"edge voice attempt {attempt + 1} failed: {exc}", file=sys.stderr)
    if out is None:
        saved = os.environ.get("VOICE_SPEED")
        os.environ["VOICE_SPEED"] = "1"
        try:
            out = mv.tts(text, base, os.environ.get("TTS_ENGINE", "edge"), voice)
        finally:
            if saved is None:
                os.environ.pop("VOICE_SPEED", None)
            else:
                os.environ["VOICE_SPEED"] = saved
    a = _read_wav(out)
    a = _trim_silence(a)
    _cache[key] = a
    return a


def _trim_silence(a, thr=0.01):
    idx = np.where(np.abs(a) > thr)[0]
    if not len(idx):
        return a
    return a[max(idx[0] - int(0.05 * SR), 0): idx[-1] + int(0.15 * SR)]


def bell(dur=4.0, f=620.0):
    """Small temple bell: inharmonic partials with long decays."""
    t = np.arange(int(dur * SR)) / SR
    parts = [(1.0, 1.0, 2.8), (2.0, 0.5, 2.0), (2.76, 0.45, 1.6), (5.4, 0.25, 0.9), (8.93, 0.15, 0.5)]
    s = sum(a * np.exp(-t / d) * np.sin(2 * np.pi * f * r * t * (1 + 0.0015 * np.sin(2 * np.pi * 4 * t)))
            for r, a, d in parts)
    s *= np.minimum(t / 0.003, 1)
    return (s / np.max(np.abs(s))).astype(np.float32)


# ---------------------------------------------------------------- visuals

def _font(size, serif=True):
    for p in ([Path("/usr/share/fonts/truetype/noto/NotoSerifDevanagari-Bold.ttf")] if serif else []):
        if p.exists():
            layout = ImageFont.Layout.RAQM if ImageFont.core.HAVE_RAQM else ImageFont.Layout.BASIC
            return ImageFont.truetype(str(p), size, layout_engine=layout)
    return mv.font(size)


def background(path, seed=0):
    """Warm saffron-maroon gradient, golden halo, mandala rings and a lit diya.
    Drawn 10% larger than the frame so the video can drift slowly over it."""
    bw, bh = int(W * 1.1), int(H * 1.1)
    y = np.linspace(0, 1, bh)[:, None]
    top, mid, bot = np.array([60, 10, 20]), np.array([150, 50, 20]), np.array([40, 8, 12])
    col = np.where(y < 0.55, top + (mid - top) * (y / 0.55), mid + (bot - mid) * ((y - 0.55) / 0.45))
    img = np.repeat(col[:, None, :], bw, axis=1).reshape(bh, bw, 3)
    yy, xx = np.mgrid[0:bh, 0:bw]
    cx, cy = bw / 2, bh * 0.36
    r = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    halo = np.exp(-(r / (bw * 0.42)) ** 2)[..., None]
    img = img + halo * np.array([120, 90, 30])
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).convert("RGBA")
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    for i, rr in enumerate(range(180, 620, 55)):
        d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=(255, 210, 120, 38 - i * 3), width=3)
        petals = 12 + 4 * i
        for p in range(petals):
            a = 2 * math.pi * p / petals + i * 0.2
            px, py = cx + rr * math.cos(a), cy + rr * math.sin(a)
            d.ellipse((px - 7, py - 7, px + 7, py + 7), fill=(255, 220, 140, 40 - i * 3))
    # diya near the bottom
    dx, dy = bw / 2, bh * 0.83
    d.pieslice((dx - 150, dy - 90, dx + 150, dy + 90), 0, 180, fill=(170, 80, 25, 255))
    d.ellipse((dx - 150, dy - 22, dx + 150, dy + 22), fill=(210, 120, 40, 255))
    glow = Image.new("RGBA", im.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((dx - 170, dy - 330, dx + 170, dy + 10), fill=(255, 190, 80, 120))
    glow = glow.filter(ImageFilter.GaussianBlur(60))
    d.polygon([(dx, dy - 190), (dx - 32, dy - 70), (dx, dy - 22), (dx + 32, dy - 70)], fill=(255, 200, 70, 255))
    d.polygon([(dx, dy - 140), (dx - 15, dy - 70), (dx, dy - 40), (dx + 15, dy - 70)], fill=(255, 250, 210, 255))
    im = Image.alpha_composite(Image.alpha_composite(im, glow), ov)
    im.convert("RGB").save(path)


def _wrap(d, text, fnt, max_w):
    return mv.wrap(d, text, fnt, max_w)


def text_layer(path, header, body, footer="", big=True, body_color=GOLD):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    hf = _font(56)
    for i, ln in enumerate(_wrap(d, header, hf, W - 160)):
        d.text((W // 2, 200 + i * 76), ln, font=hf, fill=CREAM, anchor="mm", stroke_width=3, stroke_fill=(60, 15, 10))
    size = 80 if big else 62
    bf = _font(size)
    lines = []
    for part in body.split("\n"):
        lines += _wrap(d, part, bf, W - 160)
    while len(lines) > 8 and size > 44:
        size -= 6
        bf = _font(size)
        lines = [x for part in body.split("\n") for x in _wrap(d, part, bf, W - 160)]
    lh = int(size * 1.6)
    y0 = int(H * 0.47) - (len(lines) * lh) // 2
    box = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(box).rounded_rectangle((60, y0 - 50, W - 60, y0 + len(lines) * lh + 50), radius=46,
                                          fill=(40, 8, 10, 150), outline=(255, 214, 120, 210), width=4)
    img = Image.alpha_composite(img, box)
    d = ImageDraw.Draw(img)
    for i, ln in enumerate(lines):
        d.text((W // 2, y0 + i * lh + lh // 2), ln, font=bf, fill=body_color, anchor="mm",
               stroke_width=3, stroke_fill=(50, 10, 8))
    if footer:
        ff = _font(36, serif=False)
        for i, ln in enumerate(_wrap(d, footer, ff, W - 180)):
            d.text((W // 2, int(H * 0.72) + i * 54), ln, font=ff, fill=CREAM, anchor="mm",
                   stroke_width=2, stroke_fill=(40, 8, 8))
    page = os.environ.get("PAGE_NAME", "").strip()
    if page:
        pf = _font(34, serif=False)
        if page.isascii() and Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf").exists():
            pf = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 34)
        d.text((W // 2, 110), page, font=pf, fill=(255, 235, 200), anchor="mm",
               stroke_width=2, stroke_fill=(40, 8, 8))
    img.save(path)


# ---------------------------------------------------------------- build

def plan(b, cut, refrain=True):
    """[(header, on-screen text, spoken text, slow?, pause_after, bell?)]"""
    poet = b["poet"]
    import hooks  # open on the hook line, not a slow "आज की भक्ति वाणी"
    hook = hooks.opener(b, "bhakti")
    s = [(f"भक्ति वाणी: {b['title']}", f"{hook}\n— {poet} —", f"{hook} सुनिए, {poet} जी की वाणी।", False, 0.8, True)]
    for ln in b["verse"]:
        s.append((poet, ln, ln, True, 1.1, False))
    if refrain and len(b["verse"]) > 1:
        s.append((poet, "\n".join(b["verse"]), " ".join(b["verse"]), True, 1.2, False))
    elif refrain:
        s.append((poet, b["verse"][0], b["verse"][0], True, 1.2, False))
    for i, m in enumerate(b["meaning"]):
        s.append(("अर्थ", m, m, False, 0.6, i == 0))
    cta = YT_CTA if cut == "yt" else FB_CTA
    end_screen = ("लाइक, कमेंट, सब्सक्राइब\nऔर बेल आइकन से नोटिफ़िकेशन ऑन कीजिए" if cut == "yt"
                  else "लाइक, कमेंट, फ़ॉलो\nऔर बेल आइकन वाला नोटिफ़िकेशन ऑन कीजिए")
    s.append(("आपकी बारी", f"{b['question']}\n\n{end_screen}", f"{b['question']} कमेंट में ज़रूर लिखिए। {cta} {BLESSING}",
              False, 1.0, False))
    return s


def _segments(slides, tmp):
    """Voice timeline + slide times. Returns (voice array, [(start, end)], [bell times])."""
    lead = 1.2  # tanpura and bell before the first word
    parts, times, bells, t = [np.zeros(int(lead * SR), dtype=np.float32)], [], [0.0], lead
    for i, (_, _, spoken, slow, pause, has_bell) in enumerate(slides):
        a = speak(spoken, tmp, slow)
        start = 0.0 if i == 0 else t - 0.25
        if has_bell and i:
            bells.append(t - 0.3)
        parts.append(a)
        t += len(a) / SR
        gap = np.zeros(int(pause * SR), dtype=np.float32)
        parts.append(gap)
        t += pause
        times.append((start, t - 0.25))
    tail = 1.0
    parts.append(np.zeros(int(tail * SR), dtype=np.float32))
    times[-1] = (times[-1][0], t + tail)
    return np.concatenate(parts), times, bells


def _mix(voice, bells, b=None):
    total = len(voice) / SR
    peak = np.max(np.abs(voice)) + 1e-9
    voice = voice / peak * 0.85
    import music  # mood-matched raga music (flute, tanpura, harmonium, tabla, manjira)
    mood = (b or {}).get("mood", "peaceful")
    drone = music.score(total, mood, seed=(b or {}).get("id", "x"), voice=voice)
    drone = drone[: len(voice)] * float(os.environ.get("MUSIC_VOLUME") or 0.24)
    b = bell() * float(os.environ.get("BELL_VOLUME") or 0.22)
    mix = voice + drone
    for bt in bells:
        s = int(max(bt, 0) * SR)
        e = min(s + len(b), len(mix))
        mix[s:e] += b[: e - s]
    fade = int(2.0 * SR)
    mix[-fade:] *= np.linspace(1, 0, fade)
    mix[: int(0.3 * SR)] *= np.linspace(0, 1, int(0.3 * SR))
    mix = np.tanh(mix * 1.1) / np.tanh(1.1)
    st = np.stack([mix, mix], axis=1)
    return (np.clip(st, -1, 1) * 32767).astype(np.int16)


def render(b, out_dir, cut="fb"):
    check_safe(b)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="bhajan_"))
    limit = YT_LIMIT if cut == "yt" else REEL_LIMIT
    for refrain in (True, False):
        slides = plan(b, cut, refrain)
        voice, times, bells = _segments(slides, tmp)
        if len(voice) / SR <= limit:
            break
    audio = _mix(voice, bells, b)
    wav = tmp / "audio.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(audio.tobytes())
    total = len(audio) / SR
    bg = tmp / "bg.png"
    background(bg)
    segs = []
    for i, ((header, body, _, _, _, _), (a, e)) in enumerate(zip(slides, times)):
        layer = tmp / f"t{i:02d}.png"
        big = i in range(1, 1 + len(b["verse"]) + 1) or i == 0
        text_layer(layer, header, body, big=big,
                   body_color=GOLD if header not in ("अर्थ", "आपकी बारी") else CREAM)
        dur = e - a
        seg = tmp / f"s{i:02d}.mp4"
        # slow drift over the larger background, continuous across slides
        x = f"(iw-{W})/2+(iw-{W})/2*sin(2*PI*(t+{a:.3f})/{total * 1.3:.2f})"
        yv = f"(ih-{H})/2+(ih-{H})/2*cos(2*PI*(t+{a:.3f})/{total * 1.7:.2f})"
        mv.run(["ffmpeg", "-y", "-loop", "1", "-framerate", str(FPS), "-i", str(bg),
                "-loop", "1", "-framerate", str(FPS), "-i", str(layer),
                "-filter_complex",
                f"[0:v]crop={W}:{H}:'{x}':'{yv}'[b];"
                f"[1:v]format=rgba,fade=t=in:st=0:d=0.45:alpha=1[t];[b][t]overlay=0:0,format=yuv420p[v]",
                "-map", "[v]", "-t", f"{dur:.3f}", "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast",
                "-crf", "21", "-pix_fmt", "yuv420p", str(seg)])
        segs.append(seg)
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{s}'\n" for s in segs))
    silent = tmp / "video.mp4"
    mv.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(silent)])
    out = out_dir / f"{b['id']}_{cut}.mp4"
    mv.run(["ffmpeg", "-y", "-i", str(silent), "-i", str(wav), "-map", "0:v", "-map", "1:a",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-shortest",
            "-movflags", "+faststart", "-metadata", "comment=AI-generated content (AI voice and visuals)",
            str(out)])
    print(f"bhajan {b['id']} ({cut}): {mv.duration(str(out)):.1f}s -> {out}", flush=True)
    return out


# ---------------------------------------------------------------- schedule

def schedule_short(b, publish_at):
    """Make the YouTube cut (Subscribe ending) and upload it to go public at publish_at."""
    from datetime import timezone
    import youtube
    yt = render(b, ROOT / "output" / "bhajan", "yt")
    meta = youtube.metadata(record_id(b), "")
    meta["snippet"].update(title=yt_title(b), description=yt_description(b)[:4900],
                           tags=[t.lstrip("#") for t in TAGS] + ["bhakti", "bhajan", "Shorts"],
                           categoryId="10")
    youtube.trendify(meta, {"id": record_id(b), "group": "bhakti"})
    meta["status"]["privacyStatus"] = "private"
    meta["status"]["publishAt"] = publish_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    return youtube.upload(youtube.access_token(), yt, meta)[0]


def schedule(slot_time):
    """Render both cuts, schedule the Reel on Facebook and the Short on
    YouTube for slot_time, and record it in state.json (Instagram copies it
    from Facebook like every other Reel)."""
    from datetime import timezone
    from post_facebook import _rupload
    from run_daily import load_state, STATE
    import growth
    state = load_state()
    b = pick(state["posted"])
    out = ROOT / "output" / "bhajan"
    print(f"[{slot_time:%a %d %b %H:%M} IST] bhajan {b['id']}", flush=True)
    fb = render(b, out, "fb")
    r = _rupload(os.environ["FB_PAGE_ID"], os.environ["FB_PAGE_TOKEN"], "video_reels", str(fb),
                 {"video_state": "SCHEDULED", "description": caption(b),
                  "scheduled_publish_time": str(int(slot_time.timestamp()))})
    print(f"  scheduled reel {r.get('video_id')}: {r.get('message', r)}", flush=True)
    try:
        from post_facebook import mark_ai
        if r.get("video_id"):
            mark_ai(r["video_id"])
    except Exception as exc:
        print(f"  AI label skipped: {exc}")
    rec = {"id": record_id(b), "at": slot_time.astimezone(timezone.utc).isoformat(),
           "slot_time": slot_time.isoformat(), "scheduled": True, "category": "bhakti",
           "hook": "bhajan", "style": "bhajan", "slot": growth.slot(slot_time),
           "published": True, "reel_id": r.get("video_id")}
    try:
        import youtube
        if youtube.enabled():
            rec["yt_id"] = schedule_short(b, slot_time)
            print(f"  scheduled YouTube Short {rec['yt_id']}", flush=True)
    except Exception as exc:  # schedule_ahead.fill_shorts() tries again on the next run
        print(f"  YouTube Short skipped: {exc}", flush=True)
    state["posted"].append(rec)
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", help="verse id from content/bhajans.json (default: next in line)")
    ap.add_argument("--out", default="output/bhajan")
    ap.add_argument("--cut", choices=["fb", "yt", "both"], default="both")
    a = ap.parse_args()
    mv.load_env()
    items = load()
    b = next((x for x in items if x["id"] == a.id), None) if a.id else pick([])
    if b is None:
        sys.exit(f"no verse with id {a.id}")
    for cut in (["fb", "yt"] if a.cut == "both" else [a.cut]):
        render(b, a.out, cut)
    Path(a.out, f"{b['id']}_caption_fb.txt").write_text(caption(b), encoding="utf-8")
    Path(a.out, f"{b['id']}_caption_yt.txt").write_text(yt_title(b) + "\n\n" + yt_description(b), encoding="utf-8")


if __name__ == "__main__":
    main()
