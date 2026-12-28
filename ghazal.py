"""One thought on a page of an old diary, with calm Indian music: a classic sher,
a line from Hindi literature, a short thought, or a true little-known fact.
Never two of them on one poster (user's choice, Dec 27 2026), so it is read at a
glance. Nobody speaks.

Photo posts carry no sound on Facebook or Instagram, so the poster is a 9:16
video. A yellow marker goes over the key line, above a pencil sketch. Everything is free to use:
  * words   only poets and writers whose work is in the public domain
            (content/ghazals.json). Recordings and modern lyrics by ghazal
            singers are copyrighted, so they are never used or imitated.
  * music   the Page owner's own songs, assets/songs/, made on Suno's free plan:
            allowed only while the Page and channels earn no money. Which part
            suits which mood is in content/songs.json (timed by tools/time_songs.py)
  * sketch  J. L. Kipling's "Beast and Man in India" (1891), public domain

Goes out twice a day, at growth.poster_times() (09:05 and 19:05 IST), on
Facebook, Instagram and YouTube. GHAZAL=off brings the 09:05 picture card back.

    python ghazal.py --id ghalib-hazaron-khwahishen-sher --out samples/ghazal   # nothing is posted
"""
import argparse
import json
import os
import subprocess
import tempfile
from datetime import timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

import apps
import make_video as mv
import poster
from bhajan import SR, _font

ROOT = Path(__file__).resolve().parent
W, H, FPS = 1080, 1920, 30
INK, RED, SEPIA = (43, 32, 27), (134, 32, 28), (112, 88, 62)
TYPE_NAME = apps.video_type("ghazal")
# the asks, small under the sketch
CTA = "लाइक, शेयर और फ़ॉलो कीजिए\nबेल आइकन से नोटिफ़िकेशन ऑन कीजिए"
YT_CTA = "लाइक, शेयर और सब्सक्राइब कीजिए\nबेल आइकन से नोटिफ़िकेशन ऑन कीजिए"
AI_NOTE = "ℹ️ AI की मदद से बनाया गया वीडियो (made with AI help)"
READ = 16   # letters a second: an easy pace on a phone
KINDS = ("sher", "thought", "lit", "fact")   # one poster each


def load():
    return json.loads((ROOT / "content" / "ghazals.json").read_text(encoding="utf-8"))


def load_songs():
    """The user's own songs (assets/songs/) and the parts of them that posters use."""
    return json.loads((ROOT / "content" / "songs.json").read_text(encoding="utf-8"))


def posters():
    """Thoughts first: our own, in everyday words, about what the sketch shows.
    That is what people watch most on Pages like this (साहित्य प्रकाश's 32
    most-viewed Reels, checked Dec 27 2026). There are two for every sketch, one
    in ghazals.json and one in thoughts.json. After them come a sher, a classic
    line and a fact for each, in turns. Never two of these on one poster."""
    items = load()
    by_id = {g["id"]: g for g in items}
    one = lambda g, kind: {**g, "id": f"{g['id']}-{kind}", "base": g["id"], "kind": kind}
    own = [one(g, "thought") for g in items]
    more = [{**{k: v for k, v in by_id[t["base"]].items() if k not in ("from", "thought_title", "thought_question")},
             **t, "kind": "thought"}
            for t in json.loads((ROOT / "content" / "thoughts.json").read_text(encoding="utf-8"))]
    rest = [one(g, ("sher", "lit", "fact")[(i + turn) % 3]) for turn in range(3) for i, g in enumerate(items)]
    return _with_songs([p for pair in zip(more, own[5:] + own[:5]) for p in pair] + rest)


def _with_songs(items):
    """Each poster gets a part of a song that suits its mood: the one unused for
    longest. Another song than the one before counts like four posters' rest."""
    songs = load_songs()
    last, before = {}, None
    for i, p in enumerate(items):
        fit = [c for c in songs["clips"] if p["mood"] in c["moods"]]
        clip = min(fit, key=lambda c: last.get(c["id"], -9) + 4 * (c["song"] == before))
        last[clip["id"]], before = i, clip["song"]
        p["clip"], p["credit"] = clip, f"🎵 गीत: {clip['title']} ({songs['credit']})"
    return items


def _credit(g):
    lit = g["literature"]
    verse = lit["work"] in ("दोहा", "कुंडलिया", "उक्ति")
    return f"{lit['by']} ({lit['work']})" if verse else f"{lit['by']}, ‘{lit['work']}’"


def said(p):
    """(the one thought on this poster, who said it)"""
    if p["kind"] == "sher":
        return "\n".join(p["sher"]), p["poet"]
    if p["kind"] == "lit":
        return p["literature"]["text"], _credit(p)
    return p[p["kind"]], ""


def key_line(text):
    """(start, the part to mark): the last line of a verse, the last sentence, or
    what follows the last comma."""
    for sep in ("\n", "। ", "? ", ", "):
        if sep in text:
            i = text.rindex(sep) + len(sep)
            return text[:i].strip(), text[i:]
    return "", text


def heading(p):
    return "साहित्य की एक कम सुनी बात" if p["kind"] == "fact" else p.get(f"{p['kind']}_title", p["title"])


def question(p):
    return "क्या यह बात आपको पहले से पता थी?" if p["kind"] == "fact" else p.get(f"{p['kind']}_question", p["question"])


def _source(p):
    """The item's sources are listed as: sher; literature; fact."""
    parts = [s.strip() for s in p["source"].split(";")]
    return {"sher": parts[0], "lit": parts[1], "fact": parts[2].split(":")[-1].strip()}.get(p["kind"], "")


def _body(p):
    text, who = said(p)
    words = "\n\n" + "\n".join(p["words"]) if p["kind"] == "sher" and p["words"] else ""
    source = f"स्रोत: {_source(p)}\n" if _source(p) else ""
    return (f"{heading(p)}\n{apps.type_line(TYPE_NAME)}\n\n{text}" + (f"\n— {who}" if who else "") + words
            + f"\n\n{question(p)} कमेंट में लिखिए 👇\n"
            f"👍 लाइक कीजिए, दोस्तों के साथ शेयर कीजिए और रोज़ ऐसी बातों के लिए पेज को फ़ॉलो करें ✅\n\n"
            f"{source}" + (p["credit"] + "\n" if p.get("credit") else "") + AI_NOTE)


def _tail(g):
    return (f"\n\n{mv.follow_links()}\n\n"
            + (f"#शायरी {g['tag']} #हिंदीसाहित्य #बिज़नेस #सुविचार" if g["kind"] == "sher" else
               "#सुविचार #ज़िंदगी #हिंदीसाहित्य #जीवनकीसीख #सीख"))


def caption(g):
    return _body(g) + _tail(g)


def yt_title(g):
    end = {"sher": f"{g['poet']} का शेर", "lit": g["literature"]["by"]}.get(g["kind"], "हिंदी सुविचार")
    return f"{heading(g)} | {end} #Shorts"[:100]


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
    return min((g for g in posters() if g.get("from", "") <= day), key=lambda g: last.get(record_id(g), -1))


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
        if len(g["sher"]) != 2:
            bad.append("a sher has exactly two lines")
        elif len(g["breath"]) != 2 or any(not 0 < n < len(ln.split()) for n, ln in zip(g["breath"], g["sher"])):
            bad.append("breath must name a word inside each line")
        if len(g["hook"]) > 75 or len(g["title"]) > 70 or any(b in g["hook"] for b in BANNED_OPENERS):
            bad.append("opening line or title is too long or starts slow")
        if "?" not in g["question"]:
            bad.append("no question for the viewers")
        if not g.get("fact") or len(g["fact"]) > 130:
            bad.append("needs one short fact about a writer")
        if not g.get("source"):
            bad.append("no source")
        if safety.problems(json.dumps(g, ensure_ascii=False)):
            bad.append(f"not family-safe {safety.problems(json.dumps(g, ensure_ascii=False))}")
        if len(g["thought"]) > 100:
            bad.append("the thought is too long to read at a glance")
        if len(g.get("source", "").split(";")) != 3:
            bad.append("source must be: sher; literature; fact")
        if not sketch_file(g).exists():
            bad.append("no sketch (tools/make_ghazal_sketches.py)")
        if any(not (ROOT / "assets" / "ghazal" / f"{g['music']}_{s}.m4a").exists() for s in ("bed", "lead")):
            bad.append("music file is missing")
        out += [f"ghazals/{g['id']}: {b}" for b in bad]
    songs = load_songs()
    for c in songs["clips"]:
        if not (ROOT / "assets" / "songs" / f"{c['song']}.m4a").exists() or not 12 <= c["to"] - c["from"] <= 30:
            out.append(f"songs/{c['id']}: file missing, or the part is not 12 to 30 seconds long")
    moods, ids = {m for c in songs["clips"] for m in c["moods"]}, set()
    for t in load() + json.loads((ROOT / "content" / "thoughts.json").read_text(encoding="utf-8")):
        if t.get("mood") not in moods:
            out.append(f"{t['id']}: no song for the mood {t.get('mood')}")
        if t["id"] in ids or t.get("base", t["id"]) not in seen:
            out.append(f"{t['id']}: id used twice, or no such base")
        ids.add(t["id"])
        if "?" not in t["question"] or len(t["title"]) > 70 or len(t["thought"]) > 100:
            out.append(f"thoughts/{t['id']}: needs a question, a short title and a short thought")
        if safety.problems(" ".join((t["title"], t["thought"], t["question"]))):
            out.append(f"thoughts/{t['id']}: not family-safe")
    return out


# ---------------------------------------------------------------- sound

def length(p):
    """Seconds: enough to read it twice without hurry."""
    return min(max(15.0, 7 + 2 * len(said(p)[0]) / READ), 22.0)


def _stem(name, n):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(ROOT / "assets" / "ghazal" / name),
                          "-f", "f32le", "-ar", str(SR), "-ac", "2", "-"], check=True, capture_output=True).stdout
    a = np.frombuffer(raw, np.float32).reshape(-1, 2)
    return a[:n] if len(a) >= n else np.pad(a, ((0, n - len(a)), (0, 0)))


def mix(secs, music, song=None, start=0.0):
    """Our own tune, or (from start seconds on) a sung track."""
    n = int(secs * SR)
    if song:
        out = _stem(Path(song).resolve(), n + int(start * SR))[int(start * SR):].copy()
        out[:SR // 2] *= np.linspace(0, 1, SR // 2)[:, None]
    else:
        out = _stem(f"{music}_bed.m4a", n) * .5 + _stem(f"{music}_lead.m4a", n) * .42
    fade = int(2.5 * SR)
    out[-fade:] *= np.linspace(1, 0, fade)[:, None] ** 1.5
    return out


# ---------------------------------------------------------------- picture

PAPER_BOX = (64, 120, 1002, 1846)
TOP, BOTTOM = 330, 900      # the words live between these; the sketch is below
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


def words_on(p):
    """[(text, size, ink, marked)] for the middle of the page."""
    text, who = said(p)
    if p["kind"] == "sher":
        out = []
        for i, line in enumerate(p["sher"]):
            w, pause = line.split(), p["breath"][i]   # where a reader pauses
            out.append((" ".join(w[:pause]) + "\n" + " ".join(w[pause:]), 74, INK, i == 1))
        return out + [(f"— {who}", 44, RED, False)]
    start, key = key_line(text)
    out = [("क्या आप जानते हैं?", 48, RED, False)] if p["kind"] == "fact" else []
    out += [(start, 76, INK, False)] if start else []
    out += [(key, 76, INK, True)]
    return out + ([(f"— {who}", 44, RED, False)] if who else [])


def page(p, base, cut="fb"):
    """(the page with its words, the same page fully marked, boxes of the marked lines)"""
    im = base.copy()
    d = ImageDraw.Draw(im)
    mv.type_pill(d, 230, TYPE_NAME, 32)
    blocks, shrink = words_on(p), 1.0
    while True:   # a long quote gets smaller letters, never a crowded page
        rows = []
        for text, size, ink, marked in blocks:
            f = _font(int(size * shrink))
            step = int(size * shrink * 1.5)
            rows += [(ln, f, ink, marked, step) for part in text.split("\n") for ln in _wrap(d, part, f, 850)]
            rows.append((None, None, None, False, 18))
        need = sum(r[4] for r in rows) - 18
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
            td.line([(a, 1492), (b, 1492)], fill=SEPIA, width=3)
        td.text((CX, 1492), name, font=f, fill=INK, anchor="mm")
        for i, ln in enumerate((YT_CTA if cut == "yt" else CTA).split("\n")):
            td.text((CX, 1570 + i * 46), ln, font=_font(32), fill=SEPIA, anchor="mm")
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


def render(g, out_dir, tag="", cut="fb", song=None, start=0.0, secs=None):
    import safety
    text = json.dumps(g, ensure_ascii=False)
    if not safety.is_clean(text):
        raise RuntimeError(f"ghazal {g['id']} failed the family-safe check: {safety.problems(text)}")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    clip = g.get("clip")
    if clip and not song:   # the user's own song, on every app
        song, start, secs = ROOT / "assets" / "songs" / f"{clip['song']}.m4a", clip["from"], clip["to"] - clip["from"]
    total = secs or length(g)
    sound = mix(total, g["music"], song, start)
    plain, lit, boxes = page(g, scene(sketch_file(g)), cut)
    out = out_dir / f"{g['id']}{tag}.mp4"
    done = lit.tobytes()

    def frames():
        for i in range(int(total * FPS)):
            k = (i / FPS - .8) / 2.2   # the marker takes about two seconds
            yield done if k >= 1 else mark(plain, lit, boxes, max(k, 0)).tobytes()
    film(frames(), sound, out)
    print(f"ghazal {g['id']} ({cut}): {total:.1f}s -> {out}", flush=True)
    return out


def film(frames, sound, out):
    """Raw W x H pictures and a stereo sound -> an mp4. Also used by riddle.py."""
    wav = Path(tempfile.mkdtemp(prefix="film_")) / "mix.f32"
    sound.astype(np.float32).tofile(wav)
    ff = subprocess.Popen(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
         "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", str(wav),
         "-af", "loudnorm=I=-15:TP=-1.5:LRA=11", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-shortest", "-movflags", "+faststart",
         "-metadata", "comment=Made with AI help", str(out)], stdin=subprocess.PIPE)
    for frame in frames:
        ff.stdin.write(frame)
    ff.stdin.close()
    if ff.wait():
        raise RuntimeError("ffmpeg failed")


def sketch_file(g):
    return ROOT / "assets" / "ghazal" / "sketch" / f"{g.get('base', g['id'])}.jpg"


def still(g, path, feed=False):
    """The poster as a picture, to post or share by hand. feed: 4:5 for a photo post."""
    plain, lit, boxes = page(g, scene(sketch_file(g)))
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
    words = caption(g).replace(apps.type_line(TYPE_NAME) + "\n", "").replace(AI_NOTE + "\n", "").replace(AI_NOTE, "")
    (out_dir / "song_poster.txt").write_text(
        f"गाना (ऐप में Music में खोजिए): {g['song']}\n\n{rules.finalize(words, 'facebook', TYPE_NAME, poster=True)}\n", encoding="utf-8")


# ---------------------------------------------------------------- schedule

def schedule_short(g, publish_at=None, video=None):
    """YouTube's own cut (Subscribe ending), public at publish_at (None: at once)."""
    import youtube
    yt = Path(video) if video else render(g, ROOT / "output" / "ghazal", tag="_yt", cut="yt")
    meta = youtube.metadata(record_id(g), "")
    meta["snippet"].update(title=yt_title(g), description=yt_description(g)[:4900],
                           tags=[*(["शायरी", g["tag"].lstrip("#")] if g["kind"] == "sher" else ["सुविचार"]), "हिंदी साहित्य", "shayari", "sher", "Shorts"])
    if publish_at:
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


def post_now(g, video=None):
    """Publish one poster at once, on Facebook and Instagram (post_ghazal in
    samples.yml). Does nothing where the same words are already up."""
    import instagram as ig
    import rules
    from post_facebook import mark_ai, post_reel
    mp4, out = video or render(g, ROOT / "output" / "ghazal"), {"id": record_id(g)}
    text = rules.finalize(caption(g), "facebook")
    recent = ig._get(f"{os.environ['FB_PAGE_ID']}/video_reels", fields="id,description,published", limit=25).get("data", [])
    out["reel_id"] = next((r["id"] for r in recent if r.get("published") is not False   # one that is only queued doesn't count
                           and said(g)[0] in (r.get("description") or "")), None)
    if not out["reel_id"]:
        out["reel_id"] = post_reel(str(mp4), text)["video_id"]
        mark_ai(out["reel_id"])
    print(json.dumps(out), flush=True)
    user = ig.ig_user_id()
    text = rules.finalize(ig.ig_caption(caption(g)), "instagram", TYPE_NAME)
    out["ig_id"] = ig.already_on_ig(user, text)
    if not out["ig_id"]:
        c = ig.send_reel(user, mp4, text)
        ig._wait_ready(c["id"], "reel")
        out["ig_id"] = ig._post(f"{user}/media_publish", creation_id=c["id"])["id"]
    print(json.dumps(out), flush=True)
    out["instagram"] = ig._get(out["ig_id"], fields="permalink").get("permalink")
    out["facebook"] = ig._get(out["reel_id"], fields="permalink_url,status")
    short = Path(video).with_name(Path(video).stem + "_yt.mp4") if video else None
    try:
        if short is None or short.exists():
            out["yt_id"] = schedule_short(g, video=short)
    except Exception as exc:   # e.g. YouTube's daily upload limit
        out["youtube"] = f"skipped: {exc}"[:300]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", help="id from content/ghazals.json plus -sher, -thought, -lit or -fact (default: the first)")
    ap.add_argument("--out", default="output/ghazal")
    ap.add_argument("--tag", default="", help="added to the file name")
    ap.add_argument("--cut", choices=["fb", "yt"], default="fb")
    ap.add_argument("--song", help="try this sung track instead of our own tune")
    ap.add_argument("--start", type=float, default=0.0, help="where in the song to begin")
    ap.add_argument("--secs", type=float, help="length of the video")
    ap.add_argument("--post-now", action="store_true", help="publish it on Facebook and Instagram right away")
    a = ap.parse_args()
    mv.load_env()
    items = posters()
    ready = ROOT / "outbox" / f"{a.id}.json"   # a finished video with its words, e.g. with the user's own song
    if a.post_now and ready.exists():
        own = json.loads(ready.read_text(encoding="utf-8"))
        base = next(x for x in load() if x["id"] == own["base"])
        items = [{**{k: v for k, v in base.items() if not k.startswith("thought_")}, **own, "video": str(ready.with_suffix(".mp4"))}]
    g = next((x for x in items if x["id"] == a.id), None) if a.id else items[0]
    if g is None:
        raise SystemExit(f"no poster with id {a.id}")
    if a.post_now:
        done = post_now(g, g.get("video"))
        print(json.dumps(done, ensure_ascii=False), flush=True)
        Path(a.out).mkdir(parents=True, exist_ok=True)
        Path(a.out, "posted.json").write_text(json.dumps(done, ensure_ascii=False), encoding="utf-8")
        return
    render(g, a.out, a.tag, a.cut, a.song, a.start, a.secs)
    by_hand(g, a.out)
    import rules
    Path(a.out, f"{g['id']}_caption_fb.txt").write_text(rules.finalize(caption(g), "facebook"), encoding="utf-8")


if __name__ == "__main__":
    main()
