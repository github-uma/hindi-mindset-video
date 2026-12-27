"""A poster you can hear: a classic sher recited over our own ghazal music,
with a matching line from Hindi literature, a true and little-known fact about
the writer, and a short thought.

Photo posts carry no sound on Facebook or Instagram, so the poster is a
9:16 video: one card that stays on screen while its lines light up with the
voice. Everything is free to use:
  * words   only poets and writers whose work is in the public domain
            (content/ghazals.json). Recordings and modern lyrics by ghazal
            singers are copyrighted, so they are never used or imitated.
  * music   our own tune, assets/ghazal/ (made by tools/make_ghazal_music.py)
  * voice   edge-tts; the sher by an Urdu voice for the right pronunciation

Goes out at the poster time (09:05 IST) from growth.GHAZAL_FROM on, instead
of the picture card. GHAZAL=off brings the card back.

    python ghazal.py --id ghalib-hazaron-khwahishen --out samples/ghazal   # nothing is posted
"""
import argparse
import asyncio
import hashlib
import json
import math
import os
import subprocess
import tempfile
import time
from datetime import timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import apps
import make_video as mv
import poster
from bhajan import SR, _font, _read_wav, _trim_silence

ROOT = Path(__file__).resolve().parent
W, H, FPS = 1080, 1920, 30
GOLD, CREAM, DIM = (255, 214, 120), (255, 246, 225), (206, 200, 218)
TYPE_NAME = apps.video_type("ghazal")
YT_CTA = ("दिल को छुआ हो तो लाइक कीजिए, शेयर कीजिए, चैनल को सब्सक्राइब कीजिए, "
          "और बेल आइकन दबाकर नोटिफ़िकेशन ऑन कीजिए।")
NARRATOR = "hi-IN-MadhurNeural"
RECITER = "ur-IN-SalmanNeural"
LIMIT = 89.0
CTA = ("दिल को छुआ हो तो लाइक कीजिए, शेयर कीजिए, हमें फ़ॉलो कीजिए, "
       "और बेल आइकन वाला नोटिफ़िकेशन ऑन कीजिए।")
SKIES = [((10, 12, 38), (46, 34, 88)), ((6, 26, 40), (20, 70, 92)), ((26, 10, 34), (92, 34, 76)), ((14, 18, 30), (78, 52, 60))]
MOON, MOON_R = (540, 560), 118
FLAME = (540, 1735)


def load():
    return json.loads((ROOT / "content" / "ghazals.json").read_text(encoding="utf-8"))


def _credit(g):
    lit = g["literature"]
    verse = lit["work"] in ("दोहा", "कुंडलिया", "उक्ति")
    return f"{lit['by']} ({lit['work']})" if verse else f"{lit['by']}, ‘{lit['work']}’"


def _body(g):
    lit = g["literature"]
    return (f"{g['title']}\n{apps.type_line(TYPE_NAME)}\n\n" + "\n".join(g["sher"]) + f"\n— {g['poet']}\n\n"
            f"“{lit['text']}”\n— {_credit(g)}\n\n💡 क्या आप जानते हैं? {g['fact']}\n\n{g['thought']}\n\n"
            f"{g['question']} कमेंट में लिखिए 👇\n"
            f"👍 लाइक कीजिए, दोस्तों के साथ शेयर कीजिए और रोज़ ऐसी बातों के लिए पेज को फ़ॉलो करें ✅\n\n"
            f"स्रोत: {g['source']}\n{mv.AI_NOTE}")


def _tail(g):
    return (f"\n\n{mv.follow_links()}\n\n"
            f"#शायरी {g['tag']} #हिंदीसाहित्य #बिज़नेस #सुविचार")


def caption(g):
    return _body(g) + _tail(g)


def yt_title(g):
    return f"{g['title']} | {g['poet']} का शेर #Shorts"[:100]


def yt_description(g):
    """The same words with YouTube's own type line and asks."""
    return apps.fit(apps.with_type(_body(g), "youtube"), "youtube") + _tail(g) + " #Shorts"


# ---------------------------------------------------------------- choice

def record_id(g):
    return "ghazal:" + g["id"]


def pick(posted, when):
    """Never-posted ones first (file order), then the one posted longest ago.
    "from" (a date) holds back the wider themes until the business test is over."""
    from growth import IST
    day = when.astimezone(IST).date().isoformat()
    last = {p.get("id"): i for i, p in enumerate(posted)}
    return min((g for g in load() if g.get("from", "") <= day), key=lambda g: last.get(record_id(g), -1))


def problems():
    """Checked by rules.py on every pull request."""
    import safety
    from hooks import BANNED_OPENERS
    out, seen = [], set()
    for g in load():
        bad = []
        if g["id"] in seen:
            bad.append("id used twice")
        seen.add(g["id"])
        if len(g["sher"]) != 2 or len(g["sher_urdu"]) != 2:
            bad.append("a sher has exactly two lines, in Hindi and in Urdu")
        elif len(g["breath"]) != 2 or any(not 0 < n < len(ln.split()) for n, ln in zip(g["breath"], g["sher"])):
            bad.append("breath must name a word inside each line")
        if len(g["hook"]) > 75 or len(g["title"]) > 70 or any(b in g["hook"] for b in BANNED_OPENERS):
            bad.append("opening line or title is too long or starts slow")
        if "?" not in g["question"]:
            bad.append("no question for the viewers")
        if not g.get("fact") or len(g["fact"]) > 130:
            bad.append("needs one short fact about the writer")
        if not g.get("source"):
            bad.append("no source")
        if safety.problems(json.dumps(g, ensure_ascii=False)):
            bad.append(f"not family-safe {safety.problems(json.dumps(g, ensure_ascii=False))}")
        if g["moon"] not in ("wane", "wax", "full"):
            bad.append("unknown moon")
        if any(not (ROOT / "assets" / "ghazal" / f"{g['music']}_{s}.m4a").exists() for s in ("bed", "lead")):
            bad.append("music file is missing")
        out += [f"ghazals/{g['id']}: {b}" for b in bad]
    return out


# ---------------------------------------------------------------- sound

TAKES = Path(tempfile.gettempdir()) / "ghazal_takes"   # the YouTube cut reuses the Facebook cut's recordings


def speak(text, voice, rate):
    """Real neural voice or nothing: no robotic fallback."""
    import edge_tts
    text = mv.spoken(text) if voice.startswith("hi-") else text
    TAKES.mkdir(exist_ok=True)
    take = TAKES / (hashlib.md5(f"{text}|{voice}|{rate}".encode()).hexdigest() + ".mp3")
    tries = 12   # the free voice service drops many requests; a later try mostly works
    for attempt in range(tries):
        if take.exists():
            break
        part = take.with_suffix(".part")
        try:
            asyncio.run(edge_tts.Communicate(text, voice, rate=rate).save(str(part)))
            part.rename(take)
        except Exception as exc:
            print(f"{voice} attempt {attempt + 1} failed: {str(exc)[:90]}", flush=True)
            if attempt == tries - 1:
                raise RuntimeError(f"{voice} is not available") from exc
            time.sleep(min(30, 3 * (attempt + 1)))
    a = _trim_silence(_read_wav(str(take)))
    return a / (np.abs(a).max() + 1e-9) * 0.85


def script(g, reciter, cut="fb"):
    """[(stage, spoken text, voice, rate, silence after)]. Stages light up the card."""
    urdu = reciter.startswith("ur-")
    a, b = g["sher_urdu"] if urdu else g["sher"]
    say, lit = "-18%", g["literature"]
    return [("hook", g["hook"], NARRATOR, "-4%", 2.6),
            ("sher1", a, reciter, say, 1.5),
            ("sher2", b, reciter, say, 3.4),
            ("lit", lit["intro"], NARRATOR, "-6%", 0.35),
            ("lit", lit["text"].replace("\n", " ").replace("॥", "।"), NARRATOR, "-10%", 1.5),
            ("fact", f"क्या आप जानते हैं? {g['fact']}", NARRATOR, "-4%", 1.2),
            ("thought", g["thought"], NARRATOR, "-10%", 1.8),
            ("ask", f"{g['question']} कमेंट में लिखिए। {YT_CTA if cut == 'yt' else CTA}", NARRATOR, "-2%", 2.2)]


def timeline(g, reciter, cut="fb"):
    """(voice track, [(stage, start, end)])"""
    t, parts, marks = 0.5, [np.zeros(int(0.5 * SR), np.float32)], []
    for stage, text, voice, rate, gap in script(g, reciter, cut):
        a = speak(text, voice, rate)
        marks.append((stage, t, t + len(a) / SR))
        parts += [a, np.zeros(int(gap * SR), np.float32)]
        t += (len(a) + int(gap * SR)) / SR
    return np.concatenate(parts).astype(np.float32), marks


def _stem(name, n):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(ROOT / "assets" / "ghazal" / name),
                          "-f", "f32le", "-ar", str(SR), "-ac", "2", "-"], check=True, capture_output=True).stdout
    a = np.frombuffer(raw, np.float32).reshape(-1, 2)
    return a[:n] if len(a) >= n else np.pad(a, ((0, n - len(a)), (0, 0)))


def mix(voice, marks, music):
    """Violin sings only between the lines; guitar and tabla drop under the voice."""
    n = len(voice)
    t = np.arange(0, n, 480) / SR
    talk = np.zeros(len(t))
    for _, s, e in marks:   # 0.35 s to step back, 0.7 s to return
        talk = np.maximum(talk, np.clip(np.minimum((t - s) / .35 + 1, 1 - (t - e) / .7), 0, 1))
    talk = np.interp(np.arange(n), t * SR, talk)[:, None].astype(np.float32)
    bed, lead = _stem(f"{music}_bed.m4a", n), _stem(f"{music}_lead.m4a", n)
    out = voice[:, None] + bed * .42 * (1 - .62 * talk) + lead * .34 * (1 - .9 * talk)
    fade = int(2.0 * SR)
    out[-fade:] *= np.linspace(1, 0, fade)[:, None]
    return out


# ---------------------------------------------------------------- picture

def scene(tone=0):
    """Night seen through a carved arch: stars, rooftops, still water."""
    y = np.linspace(0, 1, H)[:, None, None]
    (top, mid), low = map(np.array, SKIES[tone % len(SKIES)]), np.array([18, 12, 34])
    sky = np.where(y < .62, top + (mid - top) * (y / .62), mid + (low - mid) * ((y - .62) / .38))
    im = Image.fromarray(np.broadcast_to(sky, (H, W, 3)).astype(np.uint8))
    d = ImageDraw.Draw(im)
    rng = np.random.default_rng(5)
    for _ in range(260):
        x, yy, b = rng.integers(80, W - 80), rng.integers(60, 1150), int(rng.integers(90, 230))
        r = 1 if b < 190 else 2
        if 200 < yy < 430 or yy > 700:   # a star beside a letter reads as a matra
            continue
        d.ellipse((x - r, yy - r, x + r, yy + r), fill=(b, b, min(b + 20, 255)))
    x = 0
    while x < W:   # old-town rooftops with a few lit windows
        w, h = int(rng.integers(70, 150)), int(rng.integers(40, 130))
        d.rectangle((x, 1700 - h, x + w, 1920), fill=(17, 13, 34))
        for wx in range(x + 16, x + w - 20, 34):
            if rng.random() < .3:
                d.rectangle((wx, 1722 - h, wx + 11, 1740 - h), fill=(214, 150, 70))
        x += w
    # arch: dark frame with a pointed opening and a gold edge
    m = Image.new("L", (W, H), 255)
    md = ImageDraw.Draw(m)
    pts = []
    for i in range(61):
        k = i / 60
        px = 46 + k * (W / 2 - 46)
        pts.append((px, 330 - 270 * math.sin(k * math.pi / 2) ** .9 - 26 * abs(math.sin(k * math.pi * 4))))
    pts += [(W - p, q) for p, q in reversed(pts)]
    pts = pts + [(W - 46, H), (46, H)]
    md.polygon(pts, fill=0)
    im.paste((24, 14, 30), (0, 0), m)
    d = ImageDraw.Draw(im)
    d.line(pts[:-2], fill=(196, 150, 80), width=6, joint="curve")
    for xx in (46, W - 46):
        d.line([(xx, 330), (xx, H)], fill=(196, 150, 80), width=6)
    # candle under the card
    fx, fy = FLAME
    d.rounded_rectangle((fx - 26, fy + 34, fx + 26, fy + 140), 8, fill=(238, 226, 200))
    d.ellipse((fx - 90, fy + 128, fx + 90, fy + 160), fill=(150, 104, 50))
    d.line([(fx, fy + 36), (fx, fy + 22)], fill=(40, 30, 30), width=4)
    return im


def moon_patch(light, cache={}):
    """light 1 = full moon, 0 = gone. Shown waning while the line about it is read."""
    key = round(light * 60)
    if key not in cache:
        light, r, s = key / 60, MOON_R, 460
        yy, xx = np.mgrid[0:s, 0:s].astype(np.float32) - s / 2
        dist = np.hypot(xx, yy)
        edge = np.sqrt(np.clip(r * r - yy * yy, 0, None))
        lit = np.clip((edge * (2 * light - 1) - xx) / 5 + .5, 0, 1) * np.clip(r - dist + .5, 0, 1)
        rng = np.random.default_rng(2)
        face = np.ones((s, s), np.float32)
        for _ in range(12):
            a, q, cr = rng.uniform(0, 6.3), rng.uniform(0, r * .8), rng.uniform(10, 34)
            face -= .09 * np.exp(-((xx - q * np.cos(a)) ** 2 + (yy - q * np.sin(a)) ** 2) / cr ** 2)
        halo = np.exp(-(dist / 125) ** 2) * .42 * light * np.clip((s / 2 - dist) / 50, 0, 1)
        dark = np.clip(r - dist + .5, 0, 1) * .10
        alpha = np.clip(np.maximum(lit, np.maximum(halo, dark)), 0, 1)
        rgb = np.array([255, 243, 208], np.float32) * face[..., None]
        cache[key] = Image.fromarray(np.dstack([rgb, alpha * 255]).clip(0, 255).astype(np.uint8), "RGBA")
    return cache[key]


def flame_patch(i, cache={}):
    k = i % 48
    if k not in cache:
        a = 2 * math.pi * k / 48
        sway, tall = 5 * math.sin(a) + 2 * math.sin(3 * a), 1 + .07 * math.sin(2 * a + 1)
        im = Image.new("RGBA", (320, 320), (255, 170, 60, 0))
        g = Image.new("L", (80, 80), 0)
        ImageDraw.Draw(g).ellipse((16, 14, 64, 66), fill=int(86 + 14 * math.sin(3 * a)))
        im.putalpha(g.filter(ImageFilter.GaussianBlur(9)).resize((320, 320)))
        d = ImageDraw.Draw(im)
        for w, h, c in ((19, 74, (255, 168, 50, 255)), (11, 46, (255, 240, 190, 255))):
            h *= tall
            p = [(160 + sway, 182 - h)] + [(160 + sway * (1 - q) + s * w * math.sin(math.pi * q ** .8), 182 - h * (1 - q))
                                           for s, qs in ((1, np.linspace(.05, 1, 16)), (-1, np.linspace(1, .05, 16))) for q in qs]
            d.polygon(p, fill=c)
        cache[k] = im
    return cache[k]


def _wrap(d, text, f, width):
    """Lines of even length, so no single word is left alone on the last one."""
    lines = mv.wrap(d, text, f, width)
    while len(lines) > 1 and width > 300 and len(tighter := mv.wrap(d, text, f, width - 20)) == len(lines):
        lines, width = tighter, width - 20
    return lines


def _block(d, text, y, size, color, width, lh=1.5):
    f = _font(size)
    for ln in [x for part in text.split("\n") for x in _wrap(d, part, f, width)]:
        d.text((W // 2, y + size * lh / 2), ln, font=f, fill=color, anchor="mm", stroke_width=3, stroke_fill=(20, 12, 34))
        y += int(size * lh)
    return y


def split_line(d, line, size):
    """Break a line where the two halves are most even."""
    f, words = _font(size), line.split()
    cut = min(range(1, len(words)), key=lambda i: abs(d.textlength(" ".join(words[:i]), font=f)
                                                      - d.textlength(" ".join(words[i:]), font=f)))
    return " ".join(words[:cut]) + "\n" + " ".join(words[cut:])


def card(g, stage, cut="fb"):
    """The poster's words. The sher stays; the lower part follows the voice."""
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle((84, 715, W - 84, 1448), 44, fill=(16, 10, 32, 178),
                                         outline=(196, 150, 80, 255), width=3)
    d = ImageDraw.Draw(im)
    mv.type_pill(d, 178, TYPE_NAME, 36)
    _block(d, split_line(d, g["title"], 60), 238, 60, CREAM, 860, 1.4)
    y, size = 738, 60
    for i, line in enumerate(g["sher"], 1):
        on = stage == f"sher{i}" or stage in ("still", "hook")
        words, pause = line.split(), g["breath"][i - 1]   # where a reciter pauses
        y = _block(d, " ".join(words[:pause]) + "\n" + " ".join(words[pause:]), y, size, GOLD if on else DIM, 880, 1.42) + 6
    f = _font(42)
    d.text((W // 2, y + 26), f"— {g['poet']} —", font=f, fill=CREAM, anchor="mm")
    y += 72
    d.line([(W // 2 - 150, y), (W // 2 + 150, y)], fill=(196, 150, 80), width=3)
    lit = g["literature"]
    text, by, color, size = f"“{lit['text']}”", _credit(g), CREAM, 40
    if stage in ("still", "hook", "sher1", "sher2", "thought"):
        text, by, color, size = g["thought"], "", CREAM if stage != "thought" else GOLD, 48
    elif stage == "ask":
        text, by, color, size = g["question"], f"लाइक, कमेंट, शेयर, {'सब्सक्राइब' if cut == 'yt' else 'फ़ॉलो'} और बेल आइकन", GOLD, 52
    elif stage == "fact":
        text, size = g["fact"], 44
    if stage in ("sher1", "sher2"):   # only the hard words, so the sher is understood
        text, color, size = "\n".join(g["words"]), DIM, 42
    lines = sum(len(mv.wrap(d, part, _font(size), 850)) for part in text.split("\n"))
    room, need = 1440 - y, lines * int(size * 1.5) + (50 if by else 0)
    if stage == "fact":
        by, need = "", need + 16
        y = _block(d, "क्या आप जानते हैं?", y + max((room - need) // 2, 6), 44, GOLD, 850)
        _block(d, text, y, size, color, 850)
    else:
        yy = _block(d, text, y + max((room - need) // 2, 6), size, color, 850)
    if by:
        d.text((W // 2, yy + 24), by, font=_font(36), fill=DIM, anchor="mm")
    name = poster.page_name()   # page name on every poster (rule 12)
    d.rounded_rectangle((170, 1474, W - 170, 1576), 50, fill=(255, 255, 255))
    d.text((W // 2, 1525), name, font=mv.font(62), fill=(30, 30, 40), anchor="mm")
    return im


def moon_light(t, marks, moon):
    """wane: shrinks while the literature line is read and is full again for the
    thought. wax: grows from a crescent through the sher, like slow hard work."""
    if moon == "full":
        return 1.0
    if moon == "wax":
        return .18 + .82 * min(1.0, t / next(a for st, a, _ in marks if st == "thought"))
    s, e = [(a, b) for st, a, b in marks if st == "lit"][-1]
    if t < s:
        return 1.0
    if t < e:
        return 1 - .93 * (t - s) / (e - s)
    return min(1.0, .07 + .93 * (t - e) / 4)


def render(g, out_dir, reciter=None, tag="", cut="fb"):
    import safety
    reciter = reciter or os.environ.get("GHAZAL_VOICE") or RECITER
    text = json.dumps(g, ensure_ascii=False)
    if not safety.is_clean(text):
        raise RuntimeError(f"ghazal {g['id']} failed the family-safe check: {safety.problems(text)}")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="ghazal_"))
    voice, marks = timeline(g, reciter, cut)
    total = len(voice) / SR
    if total > LIMIT:
        raise RuntimeError(f"ghazal {g['id']} is {total:.0f} s, over {LIMIT:.0f} s")
    sound = mix(voice, marks, g["music"])
    wav = tmp / "mix.f32"
    sound.astype(np.float32).tofile(wav)
    base = scene(next((i for i, x in enumerate(load()) if x["id"] == g["id"]), 0))
    cards = {s: card(g, s, cut) for s, _, _ in marks}
    starts = [(s, max(a - .25, 0) if i else 0) for i, (s, a, _) in enumerate(marks) if i == 0 or marks[i - 1][0] != s]
    out = out_dir / f"{g['id']}{tag}.mp4"
    ff = subprocess.Popen(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
         "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", str(wav),
         "-af", "loudnorm=I=-15:TP=-1.5:LRA=11", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-shortest", "-movflags", "+faststart",
         "-metadata", "comment=AI-generated content (AI voice and visuals)", str(out)], stdin=subprocess.PIPE)
    fade = 0.5
    for i in range(int(total * FPS)):
        t = i / FPS
        frame = base.copy()
        p = moon_patch(moon_light(t, marks, g["moon"]))
        frame.paste(p, (MOON[0] - 230, MOON[1] - 230), p)
        p = flame_patch(i)
        frame.paste(p, (FLAME[0] - 160, FLAME[1] - 160), p)
        k = max(j for j, (_, a) in enumerate(starts) if t >= a)
        layer = cards[starts[k][0]]
        x = (t - starts[k][1]) / fade
        if k and x < 1:
            layer = Image.blend(cards[starts[k - 1][0]], layer, x)
        frame.paste(layer, (0, 0), layer)
        ff.stdin.write(frame.tobytes())
    ff.stdin.close()
    if ff.wait():
        raise RuntimeError("ffmpeg failed")
    print(f"ghazal {g['id']} ({reciter}, {cut}): {total:.1f}s -> {out}", flush=True)
    return out


def still(g, path):
    """The poster as a picture, for sharing on WhatsApp by hand."""
    im = scene()
    for p, (x, y) in ((moon_patch(1), (MOON[0] - 230, MOON[1] - 230)), (flame_patch(0), (FLAME[0] - 160, FLAME[1] - 160)),
                      (card(g, "still"), (0, 0))):
        im.paste(p, (x, y), p)
    im.save(path, quality=85)


# ---------------------------------------------------------------- schedule

def schedule_short(g, publish_at):
    """YouTube's own cut (Subscribe ending), public at publish_at."""
    import youtube
    yt = render(g, ROOT / "output" / "ghazal", tag="_yt", cut="yt")
    meta = youtube.metadata(record_id(g), "")
    meta["snippet"].update(title=yt_title(g), description=yt_description(g)[:4900],
                           tags=["शायरी", g["tag"].lstrip("#"), "हिंदी साहित्य", "shayari", "sher", "Shorts"])
    meta["status"].update(privacyStatus="private",
                          publishAt=publish_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"))
    return youtube.upload(youtube.access_token(), yt, meta)[0]


def schedule(slot_time):
    """Queue the next one as a Facebook Reel and record it in state.json.
    Instagram copies it from Facebook like every other Reel."""
    import growth
    import rules
    from post_facebook import _rupload, mark_ai
    from run_daily import STATE, load_state
    state = load_state()
    g = pick(state["posted"], slot_time)
    print(f"[{slot_time:%a %d %b %H:%M} IST] ghazal {g['id']}", flush=True)
    mp4 = render(g, ROOT / "output" / "ghazal")
    r = _rupload(os.environ["FB_PAGE_ID"], os.environ["FB_PAGE_TOKEN"], "video_reels", str(mp4),
                 {"video_state": "SCHEDULED", "description": rules.finalize(caption(g), "facebook"),
                  "scheduled_publish_time": str(int(slot_time.timestamp()))})
    print(f"  scheduled reel {r['video_id']}: {r.get('message', r)}", flush=True)
    rec = {"id": record_id(g), "at": slot_time.astimezone(timezone.utc).isoformat(),
           "slot_time": slot_time.isoformat(), "scheduled": True, "category": "ghazal", "hook": "ghazal",
           "style": "ghazal", "slot": growth.slot(slot_time), "published": True, "reel_id": r["video_id"]}
    state["posted"].append(rec)
    save = lambda: STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    save()   # first of all: a later hiccup must not queue this slot twice
    try:
        mark_ai(r["video_id"])
        still(g, ROOT / "share" / "latest_poster.jpg")
    except Exception as exc:
        print(f"  AI label or share picture skipped: {exc}")
    try:
        import youtube
        if youtube.enabled():
            rec["yt_id"] = schedule_short(g, slot_time)
            save()
            print(f"  scheduled YouTube Short {rec['yt_id']}", flush=True)
    except Exception as exc:  # schedule_ahead.fill_shorts() tries again on the next run
        print(f"  YouTube Short skipped: {exc}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", help="id from content/ghazals.json (default: the first)")
    ap.add_argument("--out", default="output/ghazal")
    ap.add_argument("--reciter", help="voice for the sher (default: GHAZAL_VOICE or the Urdu voice)")
    ap.add_argument("--tag", default="", help="added to the file name")
    ap.add_argument("--cut", choices=["fb", "yt"], default="fb")
    a = ap.parse_args()
    mv.load_env()
    items = load()
    g = next((x for x in items if x["id"] == a.id), None) if a.id else items[0]
    if g is None:
        raise SystemExit(f"no ghazal with id {a.id}")
    render(g, a.out, a.reciter, a.tag, a.cut)
    import rules
    Path(a.out, f"{g['id']}_caption_fb.txt").write_text(rules.finalize(caption(g), "facebook"), encoding="utf-8")


if __name__ == "__main__":
    main()
