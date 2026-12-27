"""A poster you can hear: a classic sher recited over our own ghazal music,
with a matching line from Hindi literature, a true and little-known fact about
the writer, and a short thought.

Photo posts carry no sound on Facebook or Instagram, so the poster is a
9:16 video: a page of an old diary whose lines are marked with a yellow pen as
the voice reads them, over a pencil sketch. Everything is free to use:
  * words   only poets and writers whose work is in the public domain
            (content/ghazals.json). Recordings and modern lyrics by ghazal
            singers are copyrighted, so they are never used or imitated.
  * music   our own tune, assets/ghazal/ (made by tools/make_ghazal_music.py)
  * voice   edge-tts, a natural Hindi voice
  * sketch  J. L. Kipling's "Beast and Man in India" (1891), public domain

Goes out at the poster time (09:05 IST) from growth.GHAZAL_FROM on, instead
of the picture card. GHAZAL=off brings the card back.

    python ghazal.py --id ghalib-hazaron-khwahishen --out samples/ghazal   # nothing is posted
"""
import argparse
import asyncio
import hashlib
import json
import os
import subprocess
import tempfile
import time
from datetime import timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

import apps
import make_video as mv
import poster
from bhajan import SR, _font, _read_wav, _trim_silence

ROOT = Path(__file__).resolve().parent
W, H, FPS = 1080, 1920, 30
INK, RED, SEPIA = (43, 32, 27), (134, 32, 28), (112, 88, 62)
TYPE_NAME = apps.video_type("ghazal")
YT_CTA = ("दिल को छुआ हो तो लाइक कीजिए, शेयर कीजिए, चैनल को सब्सक्राइब कीजिए, "
          "और बेल आइकन दबाकर नोटिफ़िकेशन ऑन कीजिए।")
NARRATOR = "hi-IN-MadhurNeural"
RECITER = NARRATOR   # Hindi voice, as the user asked; GHAZAL_VOICE=ur-IN-SalmanNeural reads the Urdu text
LIMIT = 89.0
CTA = ("दिल को छुआ हो तो लाइक कीजिए, शेयर कीजिए, हमें फ़ॉलो कीजिए, "
       "और बेल आइकन वाला नोटिफ़िकेशन ऑन कीजिए।")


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
        if not sketch_file(g).exists():
            bad.append("no sketch (tools/make_ghazal_sketches.py)")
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

PAPER_BOX = (64, 120, 1002, 1846)
TOP, BOTTOM = 428, 908      # the words live between these; the sketch is below
SKETCH = (533, 1178)        # middle of the sketch
CX = 533                    # middle of the page


def _noise(rng, w, h, cell):
    small = rng.normal(0, 1, (h // cell + 2, w // cell + 2)).astype(np.float32)
    return np.asarray(Image.fromarray(small).resize((w, h), Image.BICUBIC))


def scene(sketch=None):
    """An open diary on a wooden desk by lamplight, with the sketch on its page."""
    rng = np.random.default_rng(5)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    grain = _noise(rng, W, H * 12, 60)[::12] * .5 + _noise(rng, W, H, 7) * .10
    ring = np.sin(xx / 21 + grain * 2.2 + _noise(rng, W, H, 420) * 3)
    wood = np.array([92, 54, 32], np.float32) + (ring * 8 + grain * 7)[..., None] * np.array([1, .75, .55], np.float32)
    wood[:, np.abs((xx[0] - 40) % 520) < 2] *= .55            # joints between the planks
    im = Image.fromarray(wood.clip(0, 255).astype(np.uint8))
    x0, y0, x1, y1 = PAPER_BOX
    shadow = Image.new("L", (W, H), 0)
    ImageDraw.Draw(shadow).rounded_rectangle((-60, y0 + 24, x1 + 44, y1 + 34), 20, fill=190)
    im.paste((14, 7, 4), (0, 0), shadow.filter(ImageFilter.GaussianBlur(26)))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((-60, y0 - 14, x1 + 26, y1 + 18), 16, fill=(74, 26, 24))   # leather cover
    for i in range(14, -1, -1):                                 # edges of the pages below
        c = 205 + (i % 3) * 12
        d.rounded_rectangle((-60, y0 - i // 3, x1 + i, y1 + i // 2), 10, fill=(c, c - 14, c - 48))
    page = np.empty((y1 - y0, x1 + 60, 3), np.float32)
    page[:] = (243, 230, 202)
    h, w = page.shape[:2]
    page += (_noise(rng, w, h, 3) * 1.6 + _noise(rng, w, h, 160) * 3.2)[..., None]
    gx = np.arange(w, dtype=np.float32) - 60
    page *= (1 - .50 * np.exp(-np.clip(gx - 14, 0, None) / 34) - .05 * np.exp(-(w - 60 - gx) / 30))[None, :, None]   # the fold
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((-20, 0, w - 1, h - 1), 10, fill=255)
    im.paste(Image.fromarray(page.clip(0, 255).astype(np.uint8)), (-60, y0), m)
    if sketch and Path(sketch).exists():
        s = Image.open(sketch).convert("L")
        x, y = SKETCH[0] - s.width // 2, SKETCH[1] - s.height // 2
        im.paste(ImageChops.multiply(im.crop((x, y, x + s.width, y + s.height)), Image.merge("RGB", (s, s, s))), (x, y))
    light = .62 + .46 * np.exp(-(((xx - 620) / 760) ** 2 + ((yy - 640) / 1050) ** 2))
    return Image.fromarray((np.asarray(im, np.float32) * light[..., None] * np.array([1.03, 1, .93])).clip(0, 255).astype(np.uint8))


def _wrap(d, text, f, width):
    """Lines of even length, so no single word is left alone on the last one."""
    lines = mv.wrap(d, text, f, width)
    while len(lines) > 1 and width > 300 and len(tighter := mv.wrap(d, text, f, width - 20)) == len(lines):
        lines, width = tighter, width - 20
    return lines


def split_line(d, line, size):
    """Break a line where the two halves are most even."""
    f, words = _font(size), line.split()
    cut = min(range(1, len(words)), key=lambda i: abs(d.textlength(" ".join(words[:i]), font=f)
                                                      - d.textlength(" ".join(words[i:]), font=f)))
    return " ".join(words[:cut]) + "\n" + " ".join(words[cut:])


def _rule(d, y, half=250):
    d.line([(CX - half, y), (CX - 24, y)], fill=SEPIA, width=3)
    d.line([(CX + 24, y), (CX + half, y)], fill=SEPIA, width=3)
    d.polygon([(CX, y - 11), (CX + 11, y), (CX, y + 11), (CX - 11, y)], fill=SEPIA)


def words_on(g, stage, cut="fb"):
    """[(text, size, ink, marked)] for the middle of the page; one idea at a time."""
    if stage in ("still", "hook", "sher1", "sher2"):
        out = []
        for i, line in enumerate(g["sher"], 1):
            w, pause = line.split(), g["breath"][i - 1]   # where a reciter pauses
            marked = stage in ("still", "hook") and i == 2 or stage == f"sher{i}"
            out.append((" ".join(w[:pause]) + "\n" + " ".join(w[pause:]), 62, INK, marked))
        out.append((f"— {g['poet']} —", 42, RED, False))
        if stage in ("sher1", "sher2") and g["words"]:
            out.append(("\n".join(g["words"]), 36, SEPIA, False))
        return out
    if stage == "lit":
        return [(f"“{g['literature']['text']}”", 52, INK, True), (f"— {_credit(g)}", 38, RED, False)]
    if stage == "fact":
        return [("क्या आप जानते हैं?", 50, RED, False), (g["fact"], 52, INK, True)]
    if stage == "thought":
        return [(g["thought"], 58, INK, True)]
    follow = "सब्सक्राइब" if cut == "yt" else "फ़ॉलो"
    return [(g["question"], 62, INK, True), ("कमेंट में लिखिए", 46, RED, False),
            (f"लाइक, शेयर, {follow} और बेल आइकन", 38, SEPIA, False)]


def page(g, base, stage, cut="fb"):
    """(the page with its words, the same page fully marked, boxes of the marked lines)"""
    im = base.copy()
    d = ImageDraw.Draw(im)
    mv.type_pill(d, 230, TYPE_NAME, 32)
    f = _font(50)
    title = _wrap(d, g["title"], f, 800)
    for i, ln in enumerate(title):
        d.text((CX, (334 if len(title) == 1 else 304) + i * 60), ln, font=f, fill=RED, anchor="mm")
    _rule(d, TOP - 24)
    blocks, shrink = words_on(g, stage, cut), 1.0
    while True:   # a long quote gets smaller letters, never a crowded page
        rows = []
        for text, size, ink, marked in blocks:
            f = _font(int(size * shrink))
            step = int(size * shrink * 1.5)
            rows += [(ln, f, ink, marked, step) for part in text.split("\n") for ln in _wrap(d, part, f, 850)]
            rows.append((None, None, None, False, 14))
        need = sum(r[4] for r in rows) - 14
        if need <= BOTTOM - TOP or shrink < .6:
            break
        shrink -= .04
    y, boxes, todo = TOP + max((BOTTOM - TOP - need) // 2, 0), [], []
    for ln, f, ink, marked, step in rows:
        if ln:
            todo.append((ln, f, ink, y + step / 2))
            if marked:
                half = d.textlength(ln, font=f) / 2 + 16
                boxes.append((int(CX - half), int(y + step * .04), int(CX + half), int(y + step * .90)))
        y += step
    marker = Image.new("RGB", (W, H), (255, 255, 255))
    md = ImageDraw.Draw(marker)
    for b in boxes:
        md.rounded_rectangle(b, 14, fill=(255, 214, 74))
    lit = ImageChops.multiply(im, marker)
    for target in (im, lit):
        td = ImageDraw.Draw(target)
        for ln, f, ink, yy in todo:
            td.text((CX, yy), ln, font=f, fill=ink, anchor="mm")
        f = mv.font(58)   # page name on every poster (rule 12), printed like the book's own name
        name = poster.page_name()
        half = td.textlength(name, font=f) / 2 + 30
        for a, b in ((CX - 440, CX - half), (CX + half, CX + 440)):
            td.line([(a, 1490), (b, 1490)], fill=SEPIA, width=3)
        td.text((CX, 1490), name, font=f, fill=INK, anchor="mm")
    return im, lit, boxes


def mark(plain, lit, boxes, k):
    """The marker pen has covered the part k (0 to 1) of the lines, in reading order."""
    im, left = plain.copy(), k * sum(b[2] - b[0] for b in boxes)
    for x0, y0, x1, y1 in boxes:
        w = int(min(left, x1 - x0))
        if w <= 0:
            break
        im.paste(lit.crop((x0, y0, x0 + w, y1 + 1)), (x0, y0))
        left -= x1 - x0
    return im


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
    base = scene(sketch_file(g))
    pages = {s: page(g, base, s, cut) for s, _, _ in marks}
    spoken = {s: (a, b) for s, a, b in marks}   # the last take of a stage is the marked one
    starts = [(s, max(a - .25, 0) if i else 0) for i, (s, a, _) in enumerate(marks) if i == 0 or marks[i - 1][0] != s]

    def at(stage, t):
        a, b = spoken[stage]
        plain, lit, boxes = pages[stage]
        k = 1.0 if stage == "hook" else min(max((t - a) / (.92 * (b - a)), 0), 1)
        return mark(plain, lit, boxes, k)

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
        k = max(j for j, (_, a) in enumerate(starts) if t >= a)
        frame = at(starts[k][0], t)
        x = (t - starts[k][1]) / fade
        if k and x < 1:
            frame = Image.blend(at(starts[k - 1][0], t), frame, x)
        ff.stdin.write(frame.tobytes())
    ff.stdin.close()
    if ff.wait():
        raise RuntimeError("ffmpeg failed")
    print(f"ghazal {g['id']} ({reciter}, {cut}): {total:.1f}s -> {out}", flush=True)
    return out


def sketch_file(g):
    return ROOT / "assets" / "ghazal" / "sketch" / f"{g['id']}.jpg"


def still(g, path, feed=False):
    """The poster as a picture, to post or share by hand. feed: 4:5 for a photo post."""
    plain, lit, boxes = page(g, scene(sketch_file(g)), "still")
    im = mark(plain, lit, boxes, 1)
    if feed:
        im = im.crop((0, 192, W, 1542))
    im.save(path, quality=90)


def by_hand(g, out_dir):
    """The poster for posting from the phone with a famous ghazal. Meta offers such
    songs only in its phone apps (checked Dec 27 2026: not in the publishing API,
    Business Suite, facebook.com or instagram.com), so a person has to add it."""
    import rules
    out_dir = Path(out_dir)
    still(g, out_dir / "song_poster.jpg", feed=True)
    words = caption(g).replace(apps.type_line(TYPE_NAME) + "\n", "").replace(mv.AI_NOTE + "\n", "").replace(mv.AI_NOTE, "")
    (out_dir / "song_poster.txt").write_text(
        f"गाना (ऐप में Music में खोजिए): {g['song']}\n\n{rules.finalize(words, 'facebook', TYPE_NAME, poster=True)}\n", encoding="utf-8")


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
        by_hand(g, ROOT / "share")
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
    by_hand(g, a.out)
    import rules
    Path(a.out, f"{g['id']}_caption_fb.txt").write_text(rules.finalize(caption(g), "facebook"), encoding="utf-8")


if __name__ == "__main__":
    main()
