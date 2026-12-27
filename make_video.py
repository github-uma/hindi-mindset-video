"""Turn one Hindi topic from content/topics.json into a vertical MP4 (1080x1920).

Each line of the script becomes one slide with a Hindi caption and a Hindi
voiceover. Usage:
    python make_video.py --topic habit-66-days
    python make_video.py --index 0 --tts espeak
"""
import argparse
import asyncio
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import animate
import backgrounds
import growth
import hooks

ROOT = Path(__file__).resolve().parent
W, H = 1080, 1920
PAUSE_SEC = 0.5  # silence after each line

FONT_CANDIDATES = [
    ROOT / "fonts" / "NotoSansDevanagari-Bold.ttf",
    Path("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf"),
    Path("/usr/share/fonts/truetype/lohit-devanagari/Lohit-Devanagari.ttf"),
    Path("C:/Windows/Fonts/Nirmala.ttf"),
    Path("/System/Library/Fonts/Supplemental/Devanagari Sangam MN.ttc"),
]

THEMES = [
    ((20, 30, 70), (90, 40, 120)),
    ((10, 60, 70), (20, 120, 110)),
    ((70, 25, 25), (150, 80, 30)),
    ((25, 25, 35), (60, 70, 110)),
]


def load_env():
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def find_font():
    for p in FONT_CANDIDATES:
        if p.exists():
            return str(p)
    sys.exit("No Devanagari font found. Put NotoSansDevanagari-Bold.ttf in ./fonts/")


def font(size):
    # RAQM layout shapes Devanagari conjuncts and matras correctly.
    layout = ImageFont.Layout.RAQM if ImageFont.core.HAVE_RAQM else ImageFont.Layout.BASIC
    return ImageFont.truetype(find_font(), size, layout_engine=layout)


def latin_font(size):
    for p in ("/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return font(size)


def _word_font(word, size):
    """The Hindi font has no A-Z (it shows empty boxes): UPI, QR and journal
    names get a Latin font."""
    return latin_font(int(size * 0.9)) if re.search("[A-Za-z]", word) else font(size)


def draw_centered(d, xy, text, size, **kw):
    """One centred line; English words inside it get a font that has them."""
    x, y = xy
    if not re.search("[A-Za-z]", text):
        d.text(xy, text, font=font(size), anchor="mm", **kw)
        return
    words = [(w, _word_font(w, size)) for w in text.split()]
    widths = [d.textlength(w, font=f) for w, f in words]
    space = d.textlength(" ", font=font(size))
    x -= (sum(widths) + space * (len(words) - 1)) / 2
    for (w, f), n in zip(words, widths):
        d.text((x, y), w, font=f, anchor="lm", **kw)
        x += n + space


def draw_footer(d, y, text, size):
    """Small centred lines at the bottom: the Page name or the research source."""
    lines, cur, width = [], "", 0
    space = d.textlength(" ", font=font(size))
    for w in text.split():
        n = d.textlength(w, font=_word_font(w, size))
        if cur and width + space + n > W - 160:
            lines.append(cur)
            cur, width = "", 0
        width += n + (space if cur else 0)
        cur = (cur + " " + w).strip()
    lines.append(cur)
    for i, ln in enumerate(lines[:3]):
        draw_centered(d, (W // 2, y + i * int(size * 1.45)), ln, size, fill=(240, 240, 240),
                      stroke_width=2, stroke_fill=(0, 0, 0))


def wrap(draw, text, fnt, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if draw.textlength(trial, font=fnt) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def gradient(top, bottom):
    img = Image.new("RGB", (W, H))
    px = img.load()
    for y in range(H):
        t = y / (H - 1)
        c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        for x in range(W):
            px[x, y] = c
    return img


def type_pill(d, cy, text, size=38):
    """Small yellow tag naming the type of video or poster (rule 14)."""
    f = font(size)
    w = d.textlength(text, font=f) + size * 1.6
    d.rounded_rectangle((W / 2 - w / 2, cy - size * 0.85, W / 2 + w / 2, cy + size * 0.85),
                        int(size * 0.85), fill=(255, 220, 120), outline=(30, 30, 40), width=3)
    d.text((W // 2, cy), text, font=f, fill=(30, 30, 40), anchor="mm")


def video_kind(topic):
    import apps
    return topic.get("_type") or apps.video_type(growth.category(topic))


def render_slide(path, theme, header, body, footer, step=None, total=None, big=False, kind=None):
    """Draw one slide. If theme is RGBA (video mode) the PNG stays transparent
    so the footage shows through; otherwise it is a solid colour slide."""
    overlay = theme.mode == "RGBA"
    img = theme.copy()
    d = ImageDraw.Draw(img)
    # header
    hf = font(46)
    head = wrap(d, header, hf, W - 160)
    for i, ln in enumerate(head):
        draw_centered(d, (W // 2, 160 + i * 70), ln, 46, fill=(255, 220, 120),
                      stroke_width=3, stroke_fill=(0, 0, 0))
    if kind:
        type_pill(d, 185 + len(head) * 70, kind)
    # body caption, centered vertically
    size = 84 if big else 72
    bf = font(size)
    lines = wrap(d, body, bf, W - 140)
    while len(lines) > 7 and size > 48:
        size -= 6
        bf = font(size)
        lines = wrap(d, body, bf, W - 140)
    lh = int(size * 1.55)
    y0 = H // 2 - (len(lines) * lh) // 2
    pad = 40
    box = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(box).rounded_rectangle((50, y0 - pad, W - 50, y0 + len(lines) * lh + pad),
                                          radius=40, fill=(0, 0, 0, 150 if overlay else 110),
                                          outline=(255, 220, 120, 200), width=4)
    img = Image.alpha_composite(img.convert("RGBA"), box)
    if not overlay:
        img = img.convert("RGB")
    d = ImageDraw.Draw(img)
    for i, ln in enumerate(lines):
        draw_centered(d, (W // 2, y0 + i * lh + lh // 2), ln, size, fill="white",
                      stroke_width=2, stroke_fill=(0, 0, 0))
    # progress bar
    if step and total:
        bw = int((W - 200) * step / total)
        d.rounded_rectangle((100, H - 300, W - 100, H - 285), radius=8, fill=(80, 80, 100))
        d.rounded_rectangle((100, H - 300, 100 + bw, H - 285), radius=8, fill=(255, 220, 120))
    # footer
    draw_footer(d, H - 220, footer, 34)
    img.save(path)


def voice_rate():
    """Speaking speed for edge-tts, done by the voice itself (e.g. "+10%").
    The voice then stays clear: short words like "फ़र्क" are not swallowed, as
    happened when the audio was stretched to 1.3x afterwards."""
    r = (os.environ.get("VOICE_RATE") or "+10%").strip()
    try:
        v = max(-30, min(25, int(r.rstrip("%"))))  # above +25% words start to blur
    except ValueError:
        v = 10
    return f"{v:+d}%"


def voice_pitch():
    return (os.environ.get("VOICE_PITCH") or "-2Hz").strip()


def _load_pronounce():
    try:
        with open(ROOT / "content" / "pronounce.json", encoding="utf-8") as f:
            return {k: v for k, v in json.load(f).items() if not k.startswith("_")}
    except (OSError, ValueError):
        return {}


def spoken(text):
    """Text as the voice should read it. Only the audio uses this; captions keep
    the original spelling. content/pronounce.json maps a word the voice gets wrong
    to a spelling it reads right."""
    text = unicodedata.normalize("NFC", text)  # one form for dotted letters (फ़ = फ + ़)
    for word, say in _load_pronounce().items():
        word, say = unicodedata.normalize("NFC", word), unicodedata.normalize("NFC", say)
        text = re.sub(rf"(?<![\u0900-\u097F]){re.escape(word)}(?![\u0900-\u097F])", say, text)
    return text


_DEV = "[\u0900-\u0963\u0966-\u097F]"  # Devanagari letters, not the । ॥ stops
_POSTPOS = ("में", "से", "को", "के", "की", "का", "पर", "तक", "ने")
_HINGLISH_SKIP = {"id", "source", "hashtags", "video_queries", "story_scenes", "story_queries",
                  "category", "scenes", "bubbles", "sources", "url"}


def _load_hinglish():
    try:
        with open(ROOT / "content" / "hinglish.json", encoding="utf-8") as f:
            m = {k: v for k, v in json.load(f).items() if not k.startswith("_")}
    except (OSError, ValueError):
        return []
    return sorted(((unicodedata.normalize("NFC", k), v) for k, v in m.items()),
                  key=lambda kv: -len(kv[0]))


def hinglish_text(text, table=None):
    """Swap formal Hindi words for the everyday Hinglish ones people say
    (प्रतिशत -> परसेंट, ग्राहक -> कस्टमर). Whole words only."""
    table = _load_hinglish() if table is None else table
    text = unicodedata.normalize("NFC", text)
    for word, say in table:
        plain, _, oblique = say.partition("|")

        def sub(m, plain=plain, oblique=oblique):
            nxt = m.group(1) or ""
            return (oblique if oblique and nxt.strip() in _POSTPOS else plain) + nxt
        text = re.sub(rf"(?<!{_DEV}){re.escape(word)}(?!{_DEV})(\s+{_DEV}+)?", sub, text)
    return text


def hinglish(topic):
    """Copy of a topic with its spoken/on-screen text in everyday Hinglish.
    HINGLISH=off keeps the script exactly as written."""
    if os.environ.get("HINGLISH", "on") == "off" or topic.get("_hinglish"):
        return topic
    table = _load_hinglish()

    def walk(x, key=None):
        if key in _HINGLISH_SKIP:
            return x
        if isinstance(x, str):
            return x if x.startswith("#") else hinglish_text(x, table)
        if isinstance(x, list):
            return [walk(y) for y in x]
        if isinstance(x, tuple):
            return tuple(walk(y) for y in x)
        if isinstance(x, dict):
            return {k: walk(v, k) for k, v in x.items()}
        return x
    return dict(walk(topic), _hinglish=True)


async def _edge_tts(text, out, voice):
    import edge_tts
    await edge_tts.Communicate(spoken(text), voice, rate=voice_rate(), pitch=voice_pitch()).save(out)


def _tts_one(text, out_base, engine, voice):
    if engine == "edge":
        out = out_base + ".mp3"
        asyncio.run(_edge_tts(text, out, voice))
    elif engine == "gtts":
        from gtts import gTTS
        out = out_base + ".mp3"
        gTTS(text, lang="hi").save(out)
    elif engine == "espeak":
        out = out_base + ".wav"
        subprocess.run(["espeak-ng", "-v", "hi", "-s", "140", "-w", out, text], check=True)
    else:
        raise ValueError(f"Unknown TTS engine {engine}")
    if not os.path.exists(out) or not os.path.getsize(out):
        raise RuntimeError(f"{engine} produced an empty file")
    return out


_dead_engines = set()


def voice_speed():
    """Narration speed multiplier (user asked for 1.3x). VOICE_SPEED=1 turns it off."""
    try:
        return min(2.0, max(0.5, float(os.environ.get("VOICE_SPEED") or 1.3)))
    except ValueError:
        return 1.3


def _speed_up(path, engine=None):
    if engine == "edge":
        return path  # edge already speaks at VOICE_RATE; stretching blurs words
    sp = voice_speed()
    if abs(sp - 1) < 0.01:
        return path
    out = os.path.splitext(path)[0] + "_fast.wav"
    run(["ffmpeg", "-y", "-i", path, "-af", f"atempo={sp:.3f}", "-ar", "48000", out])
    return out


def tts(text, out_base, engine, voice):
    """Write speech for text and return the audio path.

    Same voice in every video: the chosen engine is retried patiently and there is
    NO switch to a different-sounding voice (gTTS is a woman's voice) unless
    TTS_FALLBACK=gtts. If the voice service stays down, the run fails and the next
    scheduled run makes the post instead. espeak only with TTS_OFFLINE_FALLBACK=1.
    """
    fallbacks = [e for e in (os.environ.get("TTS_FALLBACK") or "").split(",") if e.strip()]
    if os.environ.get("TTS_OFFLINE_FALLBACK") == "1":
        fallbacks.append("espeak")  # robotic; off by default so it never posts publicly
    chain = [engine] + [e for e in fallbacks if e != engine]
    for eng in chain:
        if eng in _dead_engines:
            continue
        for attempt in range(6 if eng == engine else 3):
            try:
                return _speed_up(_tts_one(text, out_base, eng, voice), eng)
            except Exception as exc:  # network/voice service hiccups
                print(f"TTS {eng} attempt {attempt + 1} failed: {exc}", file=sys.stderr)
                time.sleep(min(30, 3 * (attempt + 1) ** 2))
        _dead_engines.add(eng)
    raise RuntimeError("All TTS engines failed")

_PUNCT = set(" \t\n।,.?!:;'\"-—()|")


def _norm_len(text):
    return sum(1 for c in text if c not in _PUNCT)


async def _edge_narration(text, out, voice, rate, pitch):
    import edge_tts
    comm = edge_tts.Communicate(spoken(text), voice, rate=rate, pitch=pitch,
                                boundary="SentenceBoundary")
    marks = []
    with open(out, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "SentenceBoundary":
                marks.append((chunk["offset"] / 1e7, chunk["text"],
                              (chunk["offset"] + chunk.get("duration", 0)) / 1e7))
    return marks


def narrate(lines, tmp, voice):
    """Read the whole story in ONE voice take (natural flow and intonation, not
    line-by-line), then cut it per line using the sentence timings. Returns a
    list of audio files, one per line, or None if it can't be done."""
    texts = [ln.strip().rstrip("।.!?") + "।" for ln in lines]
    full = str(tmp / "narration.mp3")
    rate, pitch = voice_rate(), voice_pitch()
    marks = None
    for attempt in range(4):  # keep the one-take voice; retry before giving up
        try:
            marks = asyncio.run(_edge_narration(" ".join(texts), full, voice, rate, pitch))
            break
        except Exception as exc:
            print(f"Narration attempt {attempt + 1} failed: {exc}", file=sys.stderr)
            time.sleep(5 * (attempt + 1))
    if not marks:
        print("Narration failed, using line-by-line voice (same voice settings)", file=sys.stderr)
        return None
    total = duration(full)
    starts, si, acc = [], 0, 0
    for t in texts:  # first sentence mark of each line = its start time
        if si >= len(marks):
            return None
        if not starts:
            starts.append(0.0)
        else:
            # Cut in the silence between sentences, never on the first sound of
            # a word (that used to clip words at the start of a line).
            a, prev_end = marks[si][0], marks[si - 1][2]
            starts.append((prev_end + a) / 2 if prev_end and prev_end < a else max(0.0, a - 0.12))
        need = _norm_len(t)
        while si < len(marks) and acc < need * 0.9:
            acc += _norm_len(marks[si][1])
            si += 1
        acc -= need
    ends = starts[1:] + [total]
    outs = []
    for i, (a, b) in enumerate(zip(starts, ends)):
        o = str(tmp / f"n{i:02d}.wav")
        # Seek on the INPUT side: atempo changes output timestamps.
        run(["ffmpeg", "-y", "-ss", f"{a:.3f}", "-to", f"{b:.3f}", "-i", full,
             "-ar", "48000", o])  # no stretching: edge already speaks at VOICE_RATE
        outs.append(o)
    print(f"Narration: one take, {total:.1f}s, line starts {[round(x, 1) for x in starts]}")
    return outs


def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", path], check=True, capture_output=True, text=True)
    return float(r.stdout.strip())


ENC = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "-r", "30",
       "-g", "60", "-keyint_min", "60", "-sc_threshold", "0",
       "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2"]


def caption_overlay(title, caption, footer, kind=None):
    """Transparent overlay for animation: title on top, subtitles at bottom."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    hf = font(50)
    tl = wrap(d, title, hf, W - 120)
    d.rounded_rectangle((40, 70, W - 40, 110 + len(tl) * 72), 30, fill=(0, 0, 0, 120))
    for i, ln in enumerate(tl):
        draw_centered(d, (W // 2, 125 + i * 72), ln, 50, fill=(255, 220, 120),
                      stroke_width=3, stroke_fill=(0, 0, 0))
    if kind:
        type_pill(d, 165 + len(tl) * 72, kind)
    size = 64
    bf = font(size)
    lines = wrap(d, caption, bf, W - 120)
    while len(lines) > 4 and size > 44:
        size -= 6
        bf = font(size)
        lines = wrap(d, caption, bf, W - 120)
    lh = int(size * 1.5)
    y1 = H - 190
    y0 = y1 - len(lines) * lh
    d.rounded_rectangle((30, y0 - 30, W - 30, y1 + 25), 34, fill=(0, 0, 0, 165))
    for i, ln in enumerate(lines):
        draw_centered(d, (W // 2, y0 + i * lh + lh // 2), ln, size, fill="white",
                      stroke_width=2, stroke_fill=(0, 0, 0))
    draw_footer(d, H - 120, footer, 32)
    return img


DEFAULT_SCENES = ["talk", "think", "idea", "grow", "climb", "crowd", "target", "coins"]


HQ_ENC = [x if x != "23" else "18" for x in ENC]


def make_segment(img, audio, out, bg_video=None, bg_offset=0.0, enc=None, pad=PAUSE_SEC):
    """One slide: caption image (+ optional moving footage) for the length of the audio."""
    enc = enc or ENC
    dur = duration(audio) + pad
    af = ["-af", f"apad=pad_dur={pad}", "-t", f"{dur:.3f}"]
    if bg_video:
        # Fill 9:16 frame, slow the clip slightly, darken it, put captions on top.
        vf = (f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},"
              f"setsar=1,fps=30,eq=brightness=-0.08:saturation=0.9,"
              # one warm film look on every clip, so different clips feel like one shoot
              f"colorbalance=rs=0.04:gs=0.01:bs=-0.04,vignette=PI/5[bg];"
              f"[bg][1:v]overlay=0:0,format=yuv420p[v]")
        run(["ffmpeg", "-y", "-stream_loop", "-1", "-ss", f"{bg_offset:.3f}", "-i", bg_video,
             "-loop", "1", "-i", img,
             "-i", audio, "-filter_complex", vf, "-map", "[v]", "-map", "2:a", *af, *enc, out])
    else:
        run(["ffmpeg", "-y", "-loop", "1", "-framerate", "30", "-i", img, "-i", audio,
             "-map", "0:v", "-map", "1:a", *af, *enc, out])


from links import follow_links  # noqa: E402
AI_NOTE = "ℹ️ AI द्वारा बनाया गया वीडियो (AI-generated content: AI आवाज़ और दृश्य)"
MONEY_NOTE = "📌 यह जानकारी सिर्फ़ सीखने के लिए है, किसी तरह की निवेश सलाह नहीं।"
STRATEGY_NOTE = ("📌 उदाहरण के आँकड़े समझाने के लिए हैं। अपने बिज़नेस के असली आँकड़े देखकर ही फ़ैसला लें, "
                 "यह निवेश या कानूनी सलाह नहीं है।")


def outro_text(topic):
    """Last slide on Facebook/Instagram: the comment question, then like + follow."""
    if topic.get("outro"):  # e.g. the short ending of a daily Story
        return topic["outro"]
    q = (topic.get("question") or "आप इस बारे में क्या सोचते हैं?").replace("👇", "").strip()
    return (f"{q} कमेंट में ज़रूर बताइए। अच्छा लगा तो लाइक कीजिए, अगला भाग देखने के लिए हमें फ़ॉलो कीजिए, "
            "बेल आइकन वाला नोटिफ़िकेशन ऑन कीजिए, और शेयर भी कीजिए।")


def build_description(topic):
    """Caption in the sample "mini case study" format (captions.py): hook, story,
    research, 3 steps, lesson, question, save + share, like + follow, links, 5 tags."""
    import captions
    credit = f"Video footage: {backgrounds.provider()}" if backgrounds.enabled() and \
        os.environ.get("STYLE", "slides") not in ("animation", "explainer") else ""
    if credit and backgrounds.CREDITS:  # archive photos in history episodes
        credit += "\n📷 Photos: Wikimedia Commons: " + "; ".join(dict.fromkeys(backgrounds.CREDITS))
    note = {"money": MONEY_NOTE, "strategy": STRATEGY_NOTE}.get(growth.category(topic), "")
    return captions.build(topic, follow_links(), (note, AI_NOTE, credit))


REEL_MAX = 89.0  # Facebook Reels via the API: 3 to 90 seconds


def _chord_voice(notes):
    """ffmpeg expression: one note per 4-second bar, cycling through 4 bars."""
    a, b, c, d = notes
    return (f"if(lt(mod(t,16),4),{a},if(lt(mod(t,16),8),{b},if(lt(mod(t,16),12),{c},{d})))")


def add_music(mp4):
    """Soft background music under the voice. The music is generated here by
    ffmpeg (gentle C-Am-F-G pad), so it is our own: free, no copyright claims.
    MUSIC=off disables it; MUSIC_VOLUME sets the level (default 0.14)."""
    if os.environ.get("MUSIC", "on") == "off":
        return
    vol = float(os.environ.get("MUSIC_VOLUME") or 0.14)
    dur = duration(str(mp4))
    # chord tones (Hz, an octave low for a warm, calm sound): C, Am, F, G
    voices = [(130.81, 110.00, 87.31, 98.00), (164.81, 130.81, 110.00, 123.47),
              (196.00, 164.81, 130.81, 146.83), (65.41, 55.00, 43.65, 49.00)]
    env = "(0.35+0.65*sin(PI*mod(t,4)/4))"
    expr = "+".join(f"{0.22 if i < 3 else 0.3}*sin(2*PI*({_chord_voice(v)})*t)"
                    for i, v in enumerate(voices))
    tmp_out = str(mp4) + ".music.mp4"
    fade = max(dur - 2.5, 0)
    run(["ffmpeg", "-y", "-i", str(mp4), "-f", "lavfi", "-t", f"{dur:.2f}",
         "-i", f"aevalsrc='{env}*({expr})':s=48000:c=stereo",
         "-filter_complex",
         f"[1:a]lowpass=f=900,aecho=0.8:0.7:60|120:0.3|0.2,volume={vol},"
         f"afade=t=in:d=2,afade=t=out:st={fade:.2f}:d=2.5[m];"
         f"[0:a][m]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]",
         "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
         "-ar", "48000", "-movflags", "+faststart",
         "-metadata", "comment=AI-generated content (AI voice and visuals)", tmp_out])
    os.replace(tmp_out, str(mp4))
    print(f"Background music added (volume {vol})")


def fit_reel(mp4):
    """Keep a Reel within 90 s by speeding it up slightly if a script runs long."""
    dur = duration(str(mp4))
    print(f"Video length: {dur:.1f}s")
    if dur <= REEL_MAX:
        return
    r = min(dur / REEL_MAX, 1.06)  # more speed-up blurs the voice
    tmp = Path(mp4).with_name(Path(mp4).stem + "_fit.mp4")
    fade = REEL_MAX - 1.0
    run(["ffmpeg", "-y", "-i", str(mp4), "-filter_complex",
         f"[0:v]setpts=PTS/{r:.4f},fade=t=out:st={fade}:d=1[v];"
         f"[0:a]atempo={r:.4f},afade=t=out:st={fade}:d=1[a]", "-map", "[v]", "-map", "[a]",
         "-t", str(REEL_MAX), *ENC, "-movflags", "+faststart", str(tmp)])
    tmp.replace(mp4)


def story_version(mp4, limit=59.5):
    """Stories must be <= 60 s. Speed up a little (max 1.15x), then keep the
    first 60 s with a short fade so a longer Reel still makes a Story."""
    dur = duration(str(mp4))
    if dur <= limit:
        return mp4
    r = min(dur / limit, 1.06)  # more speed-up blurs the voice; trim the end instead
    out = Path(mp4).with_name(Path(mp4).stem + "_story.mp4")
    fade = limit - 1.0
    run(["ffmpeg", "-y", "-i", str(mp4), "-filter_complex",
         f"[0:v]setpts=PTS/{r:.4f},fade=t=out:st={fade}:d=1[v];"
         f"[0:a]atempo={r:.4f},afade=t=out:st={fade}:d=1[a]", "-map", "[v]", "-map", "[a]",
         "-t", str(limit), *ENC, str(out)])
    return out


HINDI_BLOCKED = ["सेक्स", "यौन", "नग्न", "अश्लील", "चुंबन", "रोमांस", "कामुक", "बिकिनी",
                 "शराब", "नशा", "हथियार"]


def check_script_safe(topic):
    """Refuse to build a video whose script has adult or unsafe words."""
    queries = topic.get("video_queries", []) + [q for q in topic.get("story_scenes", [])
                                                 if not q.startswith("demo:")]
    text = " ".join([topic["title"], *topic["lines"], *topic.get("story", []),
                     " ".join(queries).replace("|", " ")])
    import safety
    hits = [w for w in HINDI_BLOCKED if w in text] + safety.problems(text + " " + topic.get("question", ""))
    if hits or not backgrounds.is_safe(" ".join(queries).replace("|", " ")):
        raise ValueError(f"Topic {topic['id']} failed the family-friendly check: {hits}")


STORY_QUERIES = ["window city evening", "balcony sunset", "rain window", "sunset clouds",
                 "evening street lights", "tea cup window"]


def story_text(path, text, big=False, y=0.30, kind=None, source=None):
    """Plain white words over the footage, no box: the 'phone story' look.
    kind: name of the video type, shown as a tag above the words.
    source: citation kept small near the bottom (court cases)."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # The Devanagari font has no emoji (👇 shows as an empty box): leave them out.
    text = "".join(ch for ch in text if ord(ch) < 0x2190).replace("  ", " ").strip()
    size = 88 if big else 66
    f = font(size)
    lines = []
    for part in text.split("\n"):
        lines += wrap(d, part, f, W - 160)
    lh = int(size * 1.4)
    y0 = int(H * y) - (len(lines) * lh) // 2
    if kind:
        y0 = max(y0, 230)  # room for the tag below the app's own top bar
        type_pill(d, y0 - 50, kind)
    for i, ln in enumerate(lines):
        ly = y0 + i * lh + lh // 2
        draw_centered(d, (W // 2 + 4, ly + 4), ln, size, fill=(0, 0, 0, 160))  # soft shadow
        draw_centered(d, (W // 2, ly), ln, size, fill="white", stroke_width=2,
                      stroke_fill=(0, 0, 0))
    if source:
        draw_footer(d, H - 480, source, 34)  # above the app's own caption area
    import poster  # the Page name on every screen of every video (user's rule, Dec 27 2026)
    draw_footer(d, H - 420, poster.page_name(), 36)
    img.save(path)


def join_smooth(segs, out, tmp, fade=0.4):
    """Join scenes with soft cross-dissolves (like one continuous film) instead
    of hard cuts. Each scene's last frame is held for the dissolve, so the
    narration timing doesn't move. Audio is joined separately, unchanged."""
    durs = [duration(s) for s in segs]
    inputs, parts, last = [], [], "[v0]"
    for i, sgm in enumerate(segs):
        inputs += ["-i", sgm]
        pad = f",tpad=stop_mode=clone:stop_duration={fade}" if i < len(segs) - 1 else ""
        parts.append(f"[{i}:v]settb=AVTB,fps=30{pad}[v{i}]")
    off = 0.0
    for i in range(1, len(segs)):
        off += durs[i - 1]
        parts.append(f"{last}[v{i}]xfade=transition=fade:duration={fade}:offset={off:.3f}[x{i}]")
        last = f"[x{i}]"
    video = str(tmp / "smooth_v.mp4")
    venc = HQ_ENC[:HQ_ENC.index("-c:a")]
    run(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(parts), "-map", last,
         *venc, "-an", video])
    lst = tmp / "alist.txt"
    lst.write_text("".join(f"file '{x}'\n" for x in segs), encoding="utf-8")
    run(["ffmpeg", "-y", "-i", video, "-f", "concat", "-safe", "0", "-i", str(lst),
         "-map", "0:v", "-map", "1:a", "-c:v", "copy",
         "-af", "highpass=f=70,loudnorm=I=-14:TP=-1.5:LRA=7", "-c:a", "aac", "-b:a", "192k",
         "-ar", "48000", "-shortest", "-movflags", "+faststart",
         "-metadata", "comment=AI-generated content (AI voice and visuals)", str(out)])


def make_story_video(topic, out_dir, engine, voice):
    """History episodes ("बदलता समाज") need places and objects on screen (ruins,
    bricks, trains), not a person: so no people-first search and no one-creator
    lock for them, which picked a man with a phone for "ढकी नालियाँ"."""
    cat = growth.category(topic)
    if cat not in ("samaj", "serial", "law"):
        return _make_story_video(topic, out_dir, engine, voice)
    backgrounds.CREDITS.clear()
    saved = {k: os.environ.get(k) for k in ("PEOPLE_FIRST", "SAME_CREATOR", "PLACES_CHECK", "ERA_CHECK")}
    os.environ["PEOPLE_FIRST"], os.environ["SAME_CREATOR"] = "off", "off"
    # no Colosseum in a Harappa story; no phones or cars in an 1815 one
    os.environ["ERA_CHECK" if cat == "serial" else "PLACES_CHECK"] = "on"
    try:
        return _make_story_video(topic, out_dir, engine, voice)
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _make_story_video(topic, out_dir, engine, voice):
    """STYLE=story: one calm real-life clip for the whole video, a 'title + भाग N'
    card, then the story told line by line in plain white text with voiceover.
    Uses topic["story"] (first-person lines) when present, else topic["lines"]."""
    topic = hinglish(topic)
    tmp = Path(tempfile.mkdtemp(prefix="hs_"))
    part = (topic.get("_series") or growth.series_title(topic, 1)).split("|")[-1].strip()
    lines = topic.get("story") or topic["lines"]
    outro = outro_text(topic)
    recap = "सीख: " + (topic.get("recap") or topic["lines"][-1])
    hook = topic.get("_hook")
    if hook:  # open on the hook line; kahani titles already are the question, so say it once
        said = hook if growth.category(topic) == "kahani" else hooks.spoken_open(topic)
        slides = [(f"{hook}\n{part}", said, True)]
    else:
        slides = [(f"{topic['title']}\n{part}", topic["title"], True)]
    slides += [(ln, ln, False) for ln in lines]
    if topic.get("why"):  # "बदलता समाज" history: say why the change came, then the lesson
        slides += [("यह बदलाव क्यों आया?", "अब समझिए, यह बदलाव क्यों आया।", True)]
        slides += [(ln, ln, False) for ln in topic["why"]]
    slides += [(recap, recap, False), (outro, outro, False)]
    if topic.get("_slides"):  # a custom cut (e.g. the YouTube Short)
        slides = topic["_slides"]
    bg = None
    if backgrounds.enabled():
        old = os.environ.get("PEOPLE_FIRST")
        os.environ["PEOPLE_FIRST"] = "off"  # calm scenery, like a phone shot from a window
        os.environ["HQ_FOOTAGE"] = "1"
        used = set()
        for q in topic.get("story_queries") or random.sample(STORY_QUERIES, len(STORY_QUERIES)):
            bg = backgrounds.fetch(q, used, min_seconds=10)
            if bg:
                break
        if old is None:
            os.environ.pop("PEOPLE_FIRST", None)
        else:
            os.environ["PEOPLE_FIRST"] = old
    plain = gradient((15, 15, 25), (40, 40, 60))
    background = None
    if topic.get("_drama") and engine == "edge":  # voices, sound effects and music of its own
        import drama
        parts, background, _ = drama.produce(topic["_drama"], tmp)
    else:
        parts = narrate([sp for _, sp, _ in slides], tmp, voice) if engine == "edge" else None
    pad = 0.0 if parts else PAUSE_SEC
    segs, t, used_scenes = [], 0.0, set()
    # Same actor all through: pick the Pixabay creator with the most clips that
    # match this story's scenes, and use their clips first.
    creator = backgrounds.best_creator([q.split("|")[0] for q in (topic.get("story_scenes") or
                                        topic.get("video_queries") or [])
                                        if not q.startswith("demo:")]) \
        if bg and os.environ.get("SAME_CREATOR", "on") != "off" else None
    print(f"Story creator: {creator}")
    for i, (caption, speech, big) in enumerate(slides):
        img = str(tmp / f"s{i:02d}.png")
        story_text(img, caption, big, y=topic.get("_text_y", 0.30),
                   kind=video_kind(topic) if i == 0 else None, source=topic.get("screen_source"))
        if not bg:
            base = plain.copy().convert("RGBA")
            base.alpha_composite(Image.open(img))
            base.convert("RGB").save(img)
        audio = parts[i] if parts else tts(speech.strip(), str(tmp / f"a{i:02d}"), engine, voice)
        seg = str(tmp / f"seg{i:02d}.mp4")
        # "Movie" mode: a scene clip per story line (people, shop, money...) when the
        # topic lists story_scenes; otherwise the one calm clip keeps playing.
        scene = None
        scenes = topic.get("story_scenes") or topic.get("video_queries") or []
        want = scenes[i - 1] if 0 < i <= len(scenes) else ""
        if want.startswith("demo:"):
            # 'See it yourself' visual (illusion, maths, science) drawn in code.
            import demos
            demo_bg = str(tmp / f"d{i:02d}.png")
            demos.draw(want[5:], demo_bg)
            story_text(img, caption, big)  # fresh transparent caption layer
            base = Image.open(demo_bg).convert("RGBA")
            base.alpha_composite(Image.open(img))
            base.convert("RGB").save(img)
            make_segment(img, audio, seg, None, enc=HQ_ENC, pad=pad)
            t += duration(audio) + pad
            segs.append(seg)
            continue
        if bg and want:
            os.environ["HQ_FOOTAGE"] = "1"
            # "coins stack|saving coins": try each search until one has a clip
            for alt in [a.strip() for a in want.split("|") if a.strip()]:
                scene = backgrounds.fetch(alt, used_scenes, min_seconds=4,
                                          creator=creator)
                if scene:
                    break
        if scene:
            make_segment(img, audio, seg, scene, 0.0, enc=HQ_ENC, pad=pad)
        else:
            make_segment(img, audio, seg, bg, bg_offset=t, enc=HQ_ENC, pad=pad)
        t += duration(audio) + pad
        segs.append(seg)
    listfile = tmp / "list.txt"
    listfile.write_text("".join(f"file '{s}'\n" for s in segs), encoding="utf-8")
    mp4 = Path(out_dir) / f"{topic['id']}.mp4"
    smooth_ok = False
    if os.environ.get("SMOOTH", "on") != "off" and len(segs) > 1:
        try:
            join_smooth(segs, mp4, tmp)
            smooth_ok = True
        except Exception as exc:
            print(f"Smooth join failed, using plain cuts: {exc}", file=sys.stderr)
    # Even, clear voice: loudness-normalise the whole track (-14 LUFS, like phone videos).
    if not smooth_ok:
        run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listfile), "-c:v", "copy",
             "-af", "highpass=f=70,loudnorm=I=-14:TP=-1.5:LRA=7", "-c:a", "aac", "-b:a", "192k",
             "-ar", "48000", "-movflags", "+faststart",
             "-metadata", "comment=AI-generated content (AI voice and visuals)", str(mp4)])
    if background:
        drama.mix(mp4, background)
    else:
        add_music(mp4)
    fit_reel(mp4)
    (Path(out_dir) / f"{topic['id']}.txt").write_text(build_description(topic), encoding="utf-8")
    run(["ffmpeg", "-y", "-ss", "4", "-i", str(mp4), "-frames:v", "1",
         str(Path(out_dir) / f"{topic['id']}_preview.png")])
    shutil.rmtree(tmp, ignore_errors=True)
    return mp4


def make_video(topic, out_dir, engine, voice):
    check_script_safe(topic)
    topic = hinglish(topic)
    if os.environ.get("STYLE") == "story":
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        return make_story_video(topic, out_dir, engine, voice)
    if os.environ.get("STYLE") == "explainer":  # flat-cartoon shop case study (explainer.py)
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        import explainer
        return explainer.make(topic, out_dir, engine, voice)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="hv_"))
    top, bottom = THEMES[sum(map(ord, topic["id"])) % len(THEMES)]
    theme = gradient(top, bottom)
    animated = os.environ.get("STYLE", "slides") == "animation"
    use_video = backgrounds.enabled() and not animated
    scenes = topic.get("scenes") or []
    words = topic.get("bubbles") or []
    # Light dark tint over the footage so white captions stay readable.
    tint = Image.new("RGBA", (W, H), (0, 0, 0, 70))
    queries = topic.get("video_queries") or ["business office", "city sunrise", "nature calm"]
    used_ids = set()
    preview_done = False
    page_name = __import__("poster").page_name()
    source_line = "स्रोत: " + topic["source"]

    hook_line = topic.get("_hook") or "क्या आप जानते हैं?"
    # First screen: the hook line big (it is also the first thing spoken), the
    # scroll title on top. People decide in 1-2 seconds whether to stop.
    slides = [(hook_line, hooks.spoken_open(topic), True)]
    slides += [(line, line, False) for line in topic["lines"]]
    # Recap slide: repeats the key lesson so each Reel lands at about 50-75 seconds.
    recap = "याद रखिए: " + (topic.get("recap") or topic["lines"][-1])
    slides.append((recap, recap, True))
    outro = outro_text(topic)
    slides.append((outro, outro + "\n", False))

    segs = []
    total = len(topic["lines"])
    for i, (caption, speech, big) in enumerate(slides):
        img = str(tmp / f"s{i:02d}.png")
        footer = source_line if i == len(slides) - 1 else page_name
        step = i if 0 < i <= total else None
        if animated:
            audio = tts(speech.strip(), str(tmp / f"a{i:02d}"), engine, voice)
            seg = str(tmp / f"seg{i:02d}.mp4")
            name = scenes[i] if i < len(scenes) else DEFAULT_SCENES[i % len(DEFAULT_SCENES)]
            word = words[i % len(words)] if words else "?"
            bfont = font(70)
            bubble = lambda dd, x, y, w=word: dd.text((x, y), w, font=bfont, fill=(40, 40, 50), anchor="mm")
            cap = caption_overlay(topic["title"], caption, footer, video_kind(topic) if i == 0 else None)
            animate.render_segment(name, duration(audio) + PAUSE_SEC, audio, seg, cap, bubble, i, ENC)
            segs.append(seg)
            if i == 1:
                run(["ffmpeg", "-y", "-ss", "1.5", "-i", seg, "-frames:v", "1",
                     str(out_dir / f"{topic['id']}_preview.png")])
                preview_done = True
            continue
        bg = backgrounds.fetch(queries[i % len(queries)], used_ids) if use_video else None
        render_slide(img, tint if bg else theme, topic["title"], caption,
                     footer, step, total, big=big, kind=video_kind(topic) if i == 0 else None)
        audio = tts(speech.strip(), str(tmp / f"a{i:02d}"), engine, voice)
        seg = str(tmp / f"seg{i:02d}.mp4")
        make_segment(img, audio, seg, bg)
        if bg and i == 1:
            run(["ffmpeg", "-y", "-ss", "1", "-i", seg, "-frames:v", "1",
                 str(out_dir / f"{topic['id']}_preview.png")])
            preview_done = True
        segs.append(seg)

    listfile = tmp / "list.txt"
    listfile.write_text("".join(f"file '{s}'\n" for s in segs), encoding="utf-8")
    mp4 = out_dir / f"{topic['id']}.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listfile),
         "-c", "copy", "-movflags", "+faststart",
         "-metadata", "comment=AI-generated content (AI voice and visuals)", str(mp4)])
    add_music(mp4)
    fit_reel(mp4)
    (out_dir / f"{topic['id']}.txt").write_text(build_description(topic), encoding="utf-8")
    if not preview_done:
        shutil.copy(tmp / "s01.png", out_dir / f"{topic['id']}_preview.png")
    shutil.rmtree(tmp, ignore_errors=True)
    return mp4


def load_topics():
    return json.loads((ROOT / "content" / "topics.json").read_text(encoding="utf-8"))


def main():
    load_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", help="topic id")
    ap.add_argument("--index", type=int, default=0)
    ap.add_argument("--tts", default=os.environ.get("TTS_ENGINE", "edge"))
    ap.add_argument("--voice", default=os.environ.get("TTS_VOICE", "hi-IN-MadhurNeural"))
    ap.add_argument("--out", default=str(ROOT / "output"))
    a = ap.parse_args()
    topics = load_topics()
    topic = next((t for t in topics if t["id"] == a.topic), None) if a.topic else topics[a.index]
    if not topic:
        sys.exit(f"Topic {a.topic} not found")
    topic = growth.with_hook(topic, 0)  # same hook title + opening line as real posts
    print(make_video(topic, a.out, a.tts, a.voice))


if __name__ == "__main__":
    main()
