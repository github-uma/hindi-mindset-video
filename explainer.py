"""STYLE=explainer: the flat-cartoon "shop case study" Reel look the user picked
(Dec 17 sample): one market street with the owner's shop, a crowd that grows as
the story goes on, a big headline with one word in yellow, word-by-word
subtitles, pop-up number cards, an episode badge, our page badge, and a
"Follow" card at the end.

Everything is drawn in code with Pillow (free, no assets, no paid tools). The
scene is drawn at 2x and scaled down per frame, which smooths the edges and
lets the camera slowly zoom and pan.
"""
import math
import os
import re
import shutil
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 24
S = 2  # scene is drawn at 2x
SW, SH = W * S, H * S
INK = (34, 38, 56)
NAVY = (18, 30, 74)
YELLOW = (255, 204, 41)
GREEN = (34, 160, 90)
SKIN = [(236, 188, 140), (214, 160, 112), (190, 135, 95), (160, 108, 72)]
SHIRTS = [(66, 112, 220), (226, 82, 62), (46, 160, 110), (245, 170, 40), (140, 80, 190), (0, 150, 160)]
HAIR = [(40, 30, 28), (70, 45, 30), (25, 25, 30)]
ROAD_Y = 1380  # in 1x units


def mv():
    import make_video
    return make_video


def ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def pop(t, start=0.0, length=0.35):
    x = (t - start) / length
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    return ease(x) * (1 + 0.18 * math.sin(x * math.pi))


@lru_cache(maxsize=32)
def font(size):
    return mv().font(size)


LATIN_FONTS = ["/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
               "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"]


@lru_cache(maxsize=32)
def latin(size):
    for p in LATIN_FONTS:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return font(size)


def font_for(text, size):
    """The Devanagari font has no A-Z: English words (QR, Follow) use a Latin font."""
    return latin(size) if re.search(r"[A-Za-z✔]", text) and not re.search(r"[\u0900-\u097F]", text) \
        else font(size)


def text_w(d, text, size):
    return sum(d.textlength(w, font=font_for(w, size)) for w in text.split()) + \
        d.textlength(" ", font=font(size)) * max(0, len(text.split()) - 1)


def put(d, xy, text, size, **kw):
    """Draw mixed Hindi/English text word by word, each with the right font."""
    x, y = xy
    anchor = kw.pop("anchor", "lm")
    total = text_w(d, text, size)
    if anchor[0] == "m":
        x -= total / 2
    for w in text.split():
        d.text((x, y), w, font=font_for(w, size), anchor="l" + anchor[1], **kw)
        x += d.textlength(w, font=font_for(w, size)) + d.textlength(" ", font=font(size))


def _ensure_emoji_font():
    p = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"
    if not os.path.exists(p) and os.environ.get("GITHUB_ACTIONS"):
        subprocess.run(["sudo", "apt-get", "install", "-y", "-q", "fonts-noto-color-emoji"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


@lru_cache(maxsize=64)
def emoji(ch, size):
    """Colour emoji (Noto Color Emoji draws only at 109 px, so scale it)."""
    _ensure_emoji_font()
    for p in ("/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf",
              str(Path(__file__).resolve().parent / "fonts" / "NotoColorEmoji.ttf")):
        if os.path.exists(p):
            try:
                f = ImageFont.truetype(p, 109)
                im = Image.new("RGBA", (140, 140), (0, 0, 0, 0))
                ImageDraw.Draw(im).text((70, 70), ch, font=f, embedded_color=True, anchor="mm")
                return im.crop(im.getbbox() or (0, 0, 140, 140)).resize((size, size), Image.LANCZOS)
            except Exception:
                return None
    return None


def paste_emoji(img, ch, x, y, size):
    e = emoji(ch, size)
    if e:
        img.alpha_composite(e, (int(x - size / 2), int(y - size / 2))) if img.mode == "RGBA" \
            else img.paste(e, (int(x - size / 2), int(y - size / 2)), e)


# ---------------- the street (drawn once, 2x) ----------------

def _r(v):
    return int(v * S)


@lru_cache(maxsize=4)
def street(sign, seed=0):
    img = Image.new("RGB", (SW, SH))
    d = ImageDraw.Draw(img)
    top, bot = (176, 214, 240), (236, 240, 236)
    for y in range(_r(ROAD_Y)):
        k = y / _r(ROAD_Y)
        d.line([(0, y), (SW, y)], fill=tuple(int(top[i] + (bot[i] - top[i]) * k) for i in range(3)))
    # far city skyline
    x = -40
    i = 0
    while x < W + 60:
        w = 90 + (i * 37) % 70
        h = 260 + (i * 53) % 260
        d.rectangle((_r(x), _r(ROAD_Y - 330 - h), _r(x + w), _r(ROAD_Y)), fill=(178, 192, 212))
        for wy in range(ROAD_Y - 300 - h, ROAD_Y - 360, 46):
            for wx in range(x + 14, x + w - 20, 30):
                d.rectangle((_r(wx), _r(wy), _r(wx + 14), _r(wy + 22)), fill=(205, 216, 230))
        x += w + 18
        i += 1
    # sidewalk + road
    d.rectangle((0, _r(ROAD_Y - 40), SW, _r(ROAD_Y + 20)), fill=(205, 200, 190))
    d.rectangle((0, _r(ROAD_Y + 20), SW, SH), fill=(120, 124, 132))
    for x in range(0, W, 160):
        d.rectangle((_r(x + 20), _r(ROAD_Y + 260), _r(x + 110), _r(ROAD_Y + 274)), fill=(236, 236, 236))
    # left neighbour shop (medical)
    _shop(d, 30, 330, "मेडिकल", (40, 150, 90), stripes=((40, 150, 90), (255, 255, 255)))
    # the owner's shop, centre
    _shop(d, 330, 760, sign, (200, 50, 40), stripes=((214, 58, 48), (255, 255, 255)), main=True)
    # right neighbour (grocery)
    _shop(d, 870, 300, "किराना", (240, 150, 30), stripes=((240, 150, 30), (255, 255, 255)))
    # lamp post
    d.rectangle((_r(300), _r(780), _r(312), _r(ROAD_Y - 30)), fill=(60, 66, 80))
    d.rounded_rectangle((_r(270), _r(760), _r(360), _r(790)), _r(12), fill=(60, 66, 80))
    # bunting across the top
    for row, (y0, sag) in enumerate(((520, 60), (600, 40))):
        pts = [(x, y0 + sag * math.sin(math.pi * x / W)) for x in range(-20, W + 40, 45)]
        d.line([(_r(px), _r(py)) for px, py in pts], fill=(90, 90, 100), width=_r(3))
        cols = [(230, 70, 60), (250, 190, 40), (60, 150, 230), (60, 180, 100)]
        for j, (px, py) in enumerate(pts[:-1]):
            c = cols[(j + row) % 4]
            d.polygon([(_r(px + 4), _r(py)), (_r(px + 40), _r(py)), (_r(px + 22), _r(py + 40))], fill=c)
    return img


def _shop(d, x, w, sign, sign_col, stripes, main=False):
    top = ROAD_Y - (640 if main else 560)
    d.rectangle((_r(x), _r(top), _r(x + w), _r(ROAD_Y - 40)), fill=(246, 232, 210) if main else (232, 228, 220),
                outline=INK, width=_r(3))
    # sign board
    sh = 110 if main else 80
    d.rounded_rectangle((_r(x + 20), _r(top + 20), _r(x + w - 20), _r(top + 20 + sh)), _r(14),
                        fill=sign_col, outline=INK, width=_r(3))
    f = font(_r(54 if main else 40))
    txt = sign
    while d.textlength(txt, font=f) > _r(w - 70) and len(txt) > 4:
        txt = txt[:-1]
    d.text((_r(x + w / 2), _r(top + 20 + sh / 2)), txt, font=f, fill="white", anchor="mm",
           stroke_width=_r(2), stroke_fill=(0, 0, 0))
    # striped awning
    ay = top + 40 + sh
    n = 10 if main else 5
    sw = w / n
    for i in range(n):
        c = stripes[i % 2]
        d.polygon([(_r(x + i * sw), _r(ay)), (_r(x + (i + 1) * sw), _r(ay)),
                   (_r(x + (i + 1) * sw + 6), _r(ay + 70)), (_r(x + i * sw - 6), _r(ay + 70))], fill=c)
        d.pieslice((_r(x + i * sw - 6), _r(ay + 45), _r(x + (i + 1) * sw + 6), _r(ay + 95)), 0, 180, fill=c)
    if main:
        # counter + menu board + food trays
        cy = ROAD_Y - 260
        d.rounded_rectangle((_r(x + 30), _r(cy), _r(x + w - 30), _r(ROAD_Y - 40)), _r(10),
                            fill=(170, 60, 50), outline=INK, width=_r(3))
        d.rectangle((_r(x + 30), _r(cy), _r(x + w - 30), _r(cy + 24)), fill=(120, 40, 34))
        for k in range(3):
            tx = x + 90 + k * 150
            d.ellipse((_r(tx), _r(cy - 34), _r(tx + 120), _r(cy + 6)), fill=(230, 160, 60), outline=INK,
                      width=_r(2))
        mx = x + w - 200
        d.rounded_rectangle((_r(mx), _r(ay + 120), _r(mx + 150), _r(ay + 330)), _r(10), fill=(30, 50, 40),
                            outline=INK, width=_r(3))
        for k in range(4):
            d.rectangle((_r(mx + 20), _r(ay + 150 + k * 42), _r(mx + 130 - (k % 2) * 30),
                         _r(ay + 162 + k * 42)), fill=(220, 230, 220))
    else:
        d.rectangle((_r(x + 30), _r(ay + 110), _r(x + w - 30), _r(ROAD_Y - 60)), fill=(150, 190, 210),
                    outline=INK, width=_r(3))


# ---------------- characters (drawn per frame, 2x) ----------------

def person(d, x, y, t, s=1.0, shirt=0, skin=0, hair=0, talking=False, cheer=False, mustache=False, phone=False):
    """Flat, outlined cartoon person; (x, y) = feet, 1x units."""
    s *= S
    x, y = x * S, y * S
    bob = (5 if (talking or cheer) else 2) * s * math.sin(t * 4 + x / 50)
    col, sk = SHIRTS[shirt % len(SHIRTS)], SKIN[skin % len(SKIN)]
    ow = max(2, int(3 * s))
    # legs
    for dx in (-22, 22):
        d.rounded_rectangle((x + dx * s - 15 * s, y - 130 * s + bob, x + dx * s + 15 * s, y), int(10 * s),
                            fill=(50, 56, 80), outline=INK, width=ow)
        d.ellipse((x + dx * s - 22 * s, y - 14 * s, x + dx * s + 22 * s, y + 8 * s), fill=INK)
    # body
    top = y - 290 * s + bob
    d.rounded_rectangle((x - 62 * s, top, x + 62 * s, y - 115 * s + bob), int(40 * s), fill=col,
                        outline=INK, width=ow)
    d.polygon([(x - 20 * s, top + 4 * s), (x, top + 34 * s), (x + 20 * s, top + 4 * s)], fill=(255, 255, 255))
    # arms
    sy = top + 40 * s
    lift = math.sin(t * 9) * 10 * s
    for side in (-1, 1):
        sx = x + side * 58 * s
        if cheer:
            ex, ey = sx + side * 60 * s, sy - 110 * s + side * lift
        elif phone and side == 1:
            ex, ey = sx + 10 * s, sy + 10 * s
        else:
            ex, ey = sx + side * 28 * s, sy + 120 * s
        d.line([(sx, sy), (ex, ey)], fill=INK, width=int(30 * s))
        d.line([(sx, sy), (ex, ey)], fill=col, width=int(22 * s))
        d.ellipse((ex - 16 * s, ey - 16 * s, ex + 16 * s, ey + 16 * s), fill=sk, outline=INK, width=ow)
        if phone and side == 1:
            d.rounded_rectangle((ex - 14 * s, ey - 60 * s, ex + 18 * s, ey - 6 * s), int(5 * s), fill=(30, 30, 40))
    # head
    hr = 64 * s
    hx, hy = x, top - hr + 14 * s
    for ex in (-1, 1):
        d.ellipse((hx + ex * hr - 14 * s, hy - 12 * s, hx + ex * hr + 14 * s, hy + 18 * s), fill=sk,
                  outline=INK, width=ow)
    d.ellipse((hx - hr, hy - hr, hx + hr, hy + hr), fill=sk, outline=INK, width=ow)
    hc = HAIR[hair % len(HAIR)]
    d.chord((hx - hr - 4 * s, hy - hr - 10 * s, hx + hr + 4 * s, hy + hr * 0.3), 180, 360, fill=hc)
    d.ellipse((hx - hr * 0.6, hy - hr - 18 * s, hx + hr * 0.5, hy - hr * 0.35), fill=hc)
    blink = (t + x / 700) % 3.4 < 0.12
    for ex in (-24, 24):
        d.line([(hx + ex * s - 12 * s, hy - 22 * s), (hx + ex * s + 12 * s, hy - 25 * s)], fill=INK,
               width=max(2, int(5 * s)))  # eyebrows
        if blink:
            d.line([(hx + ex * s - 9 * s, hy), (hx + ex * s + 9 * s, hy)], fill=INK, width=int(5 * s))
        else:
            d.ellipse((hx + ex * s - 8 * s, hy - 10 * s, hx + ex * s + 8 * s, hy + 10 * s), fill=INK)
            d.ellipse((hx + ex * s - 2 * s, hy - 7 * s, hx + ex * s + 3 * s, hy - 2 * s), fill=(255, 255, 255))
    my = hy + 30 * s
    if mustache:
        d.chord((hx - 26 * s, my - 22 * s, hx + 26 * s, my + 6 * s), 180, 360, fill=hc)
    if talking and math.sin(t * 13) > -0.3:
        o = 8 + 9 * abs(math.sin(t * 13))
        d.ellipse((hx - 15 * s, my - o * s / 2 + 4 * s, hx + 15 * s, my + o * s / 2 + 4 * s), fill=(140, 40, 40),
                  outline=INK, width=ow)
    else:
        d.arc((hx - 24 * s, my - 18 * s, hx + 24 * s, my + 14 * s), 20, 160, fill=INK, width=int(5 * s))


CROWD = [(150, 1.0), (920, 1.0), (300, 0.95), (780, 0.95), (60, 0.9), (1010, 0.9), (450, 1.05), (640, 1.05),
         (220, 0.9), (860, 0.92)]


def draw_scene(base, t, crowd, talking, cheer):
    img = base.copy()
    d = ImageDraw.Draw(img)
    # owner behind the counter (only the top shows above it)
    person(d, 700, ROAD_Y - 80, t, 1.0, shirt=3, skin=1, hair=0, talking=talking, cheer=cheer, mustache=True)
    # front counter re-drawn over the owner's legs
    cy = ROAD_Y - 260
    d.rounded_rectangle((_r(360), _r(cy), _r(1060), _r(ROAD_Y - 40)), _r(10), fill=(170, 60, 50),
                        outline=INK, width=_r(3))
    d.rectangle((_r(360), _r(cy), _r(1060), _r(cy + 24)), fill=(120, 40, 34))
    for k in range(3):
        tx = 420 + k * 150
        d.ellipse((_r(tx), _r(cy - 34), _r(tx + 120), _r(cy + 6)), fill=(230, 160, 60), outline=INK, width=_r(2))
    # customers in front, walking in one by one
    for i in range(crowd):
        cx, sc = CROWD[i % len(CROWD)]
        person(d, cx, ROAD_Y + 170 + (i % 3) * 30, t + i, sc, shirt=i, skin=i, hair=i,
               phone=(i % 3 == 1), cheer=cheer and i % 2 == 0)
    return img


# ---------------- overlays (1x, on top of the camera view) ----------------

def _pill(d, box, fill, outline=None, r=None):
    x0, y0, x1, y1 = box
    d.rounded_rectangle(box, r or (y1 - y0) // 2, fill=fill, outline=outline, width=4 if outline else 0)


def badges(img, ep, brand):
    d = ImageDraw.Draw(img)
    f = latin(36)
    _pill(d, (34, 40, 34 + 40 + d.textlength(f"#{ep}", font=f) + 30, 104), (20, 20, 30, 200))
    d.text((70, 72), f"#{ep}", font=f, fill="white", anchor="lm")
    tx = 34 + 40 + d.textlength(f"#{ep}", font=f) + 44
    import apps
    tag = apps.video_type("strategy")
    _pill(d, (tx, 48, tx + d.textlength(tag, font=font(30)) + 36, 98), YELLOW)
    d.text((tx + 18, 73), tag, font=font(30), fill=INK, anchor="lm")
    bf = font_for(brand, 36)
    bw = d.textlength(brand, font=bf) + 110
    _pill(d, (W - 34 - bw, 40, W - 34, 104), (20, 20, 30, 210))
    d.ellipse((W - 34 - bw + 10, 48, W - 34 - bw + 58, 96), fill=YELLOW)
    d.text((W - 34 - bw + 34, 72), brand[:1].upper(), font=font_for(brand, 32), fill=INK, anchor="mm")
    d.text((W - 34 - bw + 72, 72), brand, font=bf, fill="white", anchor="lm")


def highlight_word(words):
    """Which word to paint yellow: one with a number, else the longest."""
    for i, w in enumerate(words):
        if re.search(r"[0-9०-९%₹]", w):
            return i
    return max(range(len(words)), key=lambda i: len(words[i].strip("?,।!")))


def headline(img, text, t):
    k = pop(t, 0.0, 0.45)
    if k <= 0:
        return
    d = ImageDraw.Draw(img)
    f = font(70)
    words = text.split()
    hi = highlight_word(words)
    lines, cur = [], []
    for i, w in enumerate(words):
        trial = " ".join(words[j] for j in cur + [i])
        if cur and text_w(d, trial, 70) > W - 120:
            lines.append(cur)
            cur = []
        cur.append(i)
    lines.append(cur)
    lines = lines[:3]
    y = 170 + (1 - k) * -40
    for ln in lines:
        total = text_w(d, " ".join(words[i] for i in ln), 70)
        x = (W - total) / 2
        for i in ln:
            col = YELLOW if i == hi else (255, 255, 255)
            wf = font_for(words[i], 70)
            d.text((x, y), words[i], font=wf, fill=col, anchor="lm", stroke_width=7, stroke_fill=(15, 15, 25))
            x += d.textlength(words[i], font=wf) + d.textlength(" ", font=f)
        y += 92


def label(img, text, t, icon=None):
    k = pop(t, 0.25)
    if k <= 0 or not text:
        return
    d = ImageDraw.Draw(img)
    f = font(46)
    tw = d.textlength(text, font=f) + (70 if icon else 0)
    w = tw + 80
    cx, cy = W // 2, 1480
    sc = k
    box = (cx - w * sc / 2, cy - 48 * sc, cx + w * sc / 2, cy + 48 * sc)
    _pill(d, box, NAVY + (235,), outline=YELLOW, r=22)
    if k > 0.8:
        x = cx - tw / 2
        if icon:
            paste_emoji(img, icon, x + 26, cy, 54)
            x += 70
        d.text((x, cy), text, font=f, fill="white", anchor="lm")


def stat_card(img, text, t):
    """Pop-up number card, like the sample's Google-ratings card:
    'X से Y' becomes 'X -> Y (पहले / अब)', otherwise up to 3 number chips."""
    k = pop(t, 0.5, 0.4)
    m = re.search(r"([₹]?\d[\d,.]*)\s*से\s*([₹]?\d[\d,.]*\s?(?:%|प्रतिशत)?)", text)
    nums = [m.group(1), m.group(2).replace("प्रतिशत", "%").replace(" ", "")] if m else numbers(text)[:3]
    if k <= 0 or not nums:
        return
    d = ImageDraw.Draw(img)
    w, h = 780 * k, 300 * k
    cx, cy = W // 2, 860
    d.rounded_rectangle((cx - w / 2 + 10, cy - h / 2 + 14, cx + w / 2 + 10, cy + h / 2 + 14), 40, fill=(0, 0, 0, 90))
    d.rounded_rectangle((cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), 40, fill=(255, 255, 255, 250),
                        outline=INK, width=5)
    if k < 0.9:
        return
    if m:
        big = latin(120)
        d.text((cx - 200, cy - 10), nums[0], font=big, fill=(150, 150, 160), anchor="mm")
        d.text((cx + 200, cy - 10), nums[1], font=big, fill=GREEN, anchor="mm")
        ax = cx
        d.polygon([(ax - 70, cy - 22), (ax + 20, cy - 22), (ax + 20, cy - 50), (ax + 75, cy - 5),
                   (ax + 20, cy + 40), (ax + 20, cy + 12), (ax - 70, cy + 12)], fill=YELLOW, outline=INK)
        d.text((cx - 200, cy + 105), "पहले", font=font(36), fill=(120, 120, 130), anchor="mm")
        d.text((cx + 200, cy + 105), "अब", font=font(36), fill=GREEN, anchor="mm")
        return
    n = len(nums)
    size = 110 if n == 1 else 84 if n == 2 else 66
    for j, v in enumerate(nums):
        x = cx + (j - (n - 1) / 2) * (w / n)
        star = v.endswith("⭐")
        v = v.rstrip("⭐")
        d.text((x - (24 if star else 0), cy), v, font=latin(size), fill=GREEN, anchor="mm")
        if star:
            paste_emoji(img, "⭐", x + d.textlength(v, font=latin(size)) / 2 + 10, cy, size // 2)
        if j:
            d.line([(x - w / n / 2, cy - 80), (x - w / n / 2, cy + 80)], fill=(220, 220, 228), width=4)
    paste_emoji(img, "📊", cx + w / 2 - 60, cy - h / 2 + 50, 64)


def karaoke(img, words, t, spoken):
    """Bottom subtitles, 4 words at a time, the word being spoken in yellow."""
    if not words or spoken <= 0:
        return
    starts, acc = [], 0
    total = sum(len(w) for w in words) or 1
    for w in words:
        starts.append(acc / total * spoken)
        acc += len(w)
    cur = max([i for i, s in enumerate(starts) if s <= t] or [0])
    g = cur // 4 * 4
    chunk = words[g:g + 4]
    d = ImageDraw.Draw(img)
    size = 78
    tw = text_w(d, " ".join(chunk), size)
    while tw > W - 80 and size > 50:
        size -= 8
        tw = text_w(d, " ".join(chunk), size)
    x, y = (W - tw) / 2, 1700
    for j, w in enumerate(chunk):
        col = YELLOW if g + j == cur else (255, 255, 255)
        wf = font_for(w, size)
        d.text((x, y), w, font=wf, fill=col, anchor="lm", stroke_width=8, stroke_fill=(10, 10, 15))
        x += d.textlength(w, font=wf) + d.textlength(" ", font=font(size))


def follow_card(brand, t):
    """End card: our page, a finger taps Follow, it turns to Following."""
    img = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        k = y / H
        d.line([(0, y), (W, y)], fill=(int(14 + 20 * k), int(28 + 30 * k), int(80 + 60 * k), 255))
    for gx in range(0, W, 120):  # faint map grid, like the sample
        d.line([(gx, 0), (gx, H)], fill=(40, 60, 130, 255), width=2)
    for gy in range(0, H, 120):
        d.line([(0, gy), (W, gy)], fill=(40, 60, 130, 255), width=2)
    k = pop(t, 0.1, 0.45)
    cw, ch = 860 * k, 420 * k
    cx, cy = W // 2, 760
    d.rounded_rectangle((cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2), 46, fill=(255, 255, 255, 255))
    if k > 0.9:
        d.ellipse((cx - 380, cy - 170, cx - 230, cy - 20), fill=YELLOW, outline=(240, 150, 30), width=8)
        d.text((cx - 305, cy - 95), brand[:1].upper(), font=font_for(brand, 80), fill=INK, anchor="mm")
        d.text((cx - 200, cy - 125), brand, font=font_for(brand, 54), fill=INK, anchor="lm")
        d.text((cx - 200, cy - 55), "रोज़ एक बिज़नेस सीख", font=font(36), fill=(90, 90, 110), anchor="lm")
        tapped = t > 1.6
        bx0, by0, bx1, by1 = cx - 380, cy + 30, cx + 380, cy + 150
        d.rounded_rectangle((bx0, by0, bx1, by1), 26, fill=(225, 230, 240) if tapped else (24, 119, 242))
        label_txt = "Following" if tapped else "Follow करें"
        put(d, (cx - (25 if tapped else 0), (by0 + by1) / 2), label_txt, 58,
            fill=INK if tapped else (255, 255, 255), anchor="mm")
        if tapped:  # tick mark (the fonts have no ✔)
            tx = cx - 25 + text_w(d, label_txt, 58) / 2 + 22
            ty = (by0 + by1) / 2
            d.line([(tx, ty), (tx + 16, ty + 18), (tx + 46, ty - 20)], fill=GREEN, width=10, joint="curve")
        hy = by1 + 40 + (60 * max(0.0, 1 - t / 1.6) if not tapped else 10)
        paste_emoji(img, "👆", cx + 120, hy + 40, 120)
    if t > 2.0:
        d.rounded_rectangle((cx - 360, 1130, cx + 360, 1230), 30, fill=NAVY + (255,), outline=YELLOW, width=4)
        paste_emoji(img, "👍", cx - 300, 1180, 60)
        paste_emoji(img, "💬", cx - 60, 1180, 60)
        paste_emoji(img, "📤", cx + 180, 1180, 60)
        f = font(40)
        d.text((cx - 255, 1180), "लाइक", font=f, fill="white", anchor="lm")
        d.text((cx - 15, 1180), "कमेंट", font=f, fill="white", anchor="lm")
        d.text((cx + 225, 1180), "शेयर", font=f, fill="white", anchor="lm")
    if t > 2.6:  # followers only get every post if they turn the bell on
        d.rounded_rectangle((cx - 360, 1260, cx + 360, 1360), 30, fill=YELLOW + (255,))
        paste_emoji(img, "🔔", cx - 290, 1310, 60)
        d.text((cx - 230, 1310), "बेल आइकन: नोटिफ़िकेशन ऑन कीजिए", font=font(36), fill=NAVY, anchor="lm")
    return img


# ---------------- putting it together ----------------

def numbers(text):
    vals = re.findall(r"[₹]?\d[\d,.]*(?:\s?%|\s?प्रतिशत|\s?स्टार)?", text)
    vals = [v.replace(" प्रतिशत", "%").replace("प्रतिशत", "%").replace(" स्टार", "⭐").strip(" ,.") for v in vals]
    return [v for v in vals if v]


def owner_name(topic):
    first = (topic.get("story") or topic["lines"])[0].split()
    name = first[0] if first else "दुकान"
    return re.sub(r"(की|का|के)$", "", name)


def camera(i, t, dur):
    """Slow push-in / pan per line, alternating wide street and shop close-up."""
    k = ease(t / max(dur, 0.1))
    if i == 0:
        z0, z1, cx, cy = 1.0, 1.12, 540, 1150
    elif i % 2:
        z0, z1, cx, cy = 1.15, 1.25, 600, 1150
    else:
        z0, z1, cx, cy = 1.25, 1.12, 500, 1200
    z = z0 + (z1 - z0) * k
    vw, vh = W / z, H / z
    x0 = min(max(cx - vw / 2, 0), W - vw)
    y0 = min(max(cy - vh / 2, 0), H - vh)
    return (x0 * S, y0 * S, (x0 + vw) * S, (y0 + vh) * S)


def render_segment(i, kind, text, head, audio, dur, spoken, out, base, ctx, enc):
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-i", audio, "-map", "0:v", "-map", "1:a",
         "-af", "apad", "-t", f"{dur:.3f}", *enc, out], stdin=subprocess.PIPE)
    words = text.replace("\n", " ").split()
    nums = kind == "line" and bool(numbers(text))
    progress = ctx["progress"]
    for f in range(int(math.ceil(dur * FPS))):
        t = f / FPS
        if kind == "outro":
            frame = follow_card(ctx["brand"], t)
        else:
            crowd = int(round(progress * len(CROWD))) + (1 if t > dur * 0.6 and kind != "hook" else 0)
            scene = draw_scene(base, t, min(crowd, len(CROWD)), talking=kind != "recap",
                               cheer=kind == "recap")
            frame = scene.resize((W, H), Image.BILINEAR, box=camera(i, t, dur)).convert("RGBA")
        badges(frame, ctx["ep"], ctx["brand"])
        if kind != "outro":
            headline(frame, head, t if i == 0 else 1.0)
        if nums:
            stat_card(frame, text, t)
        if kind == "hook":
            label(frame, f"{ctx['owner']} की कहानी", t, "🔥")
        elif kind == "recap":
            label(frame, "आज की सीख", t, "🎯")
        karaoke(frame, words, t, spoken)
        proc.stdin.write(frame.convert("RGB").tobytes())
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError("ffmpeg failed while rendering the explainer scene")


def make(topic, out_dir, engine, voice):
    m = mv()
    tmp = Path(tempfile.mkdtemp(prefix="ex_"))
    lines = topic.get("story") or topic["lines"]
    recap = "सीख: " + (topic.get("recap") or topic["lines"][-1])
    hook = topic.get("_hook")
    slides = [("hook", hook or topic["title"], __import__("hooks").spoken_open(topic))]
    slides += [("line", ln, ln) for ln in lines]
    slides += [("recap", recap, recap), ("outro", m.outro_text(topic), m.outro_text(topic))]
    parts = m.narrate([sp for _, _, sp in slides], tmp, voice) if engine == "edge" else None
    pad = 0.0 if parts else m.PAUSE_SEC
    part = re.findall(r"\d+", topic.get("_series") or "") or ["1"]
    ctx = {"ep": part[-1], "brand": os.environ.get("BRAND_NAME") or __import__("poster").page_name(),
           "owner": owner_name(topic), "progress": 0.0}
    base = street(f"{ctx['owner']} की दुकान")
    segs = []
    for i, (kind, text, speech) in enumerate(slides):
        audio = parts[i] if parts else m.tts(speech.strip(), str(tmp / f"a{i:02d}"), engine, voice)
        spoken = m.duration(audio)
        dur = spoken + pad
        ctx["progress"] = min(1.0, i / max(len(slides) - 2, 1))
        seg = str(tmp / f"seg{i:02d}.mp4")
        render_segment(i, kind, text, topic["title"], audio, dur, spoken, seg, base, ctx, m.HQ_ENC)
        segs.append(seg)
        print(f"  explainer scene {i + 1}/{len(slides)} ({dur:.1f}s)", flush=True)
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{s}'\n" for s in segs), encoding="utf-8")
    mp4 = Path(out_dir) / f"{topic['id']}.mp4"
    m.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c:v", "copy",
           "-af", "highpass=f=70,loudnorm=I=-14:TP=-1.5:LRA=7", "-c:a", "aac", "-b:a", "192k",
           "-ar", "48000", "-movflags", "+faststart",
           "-metadata", "comment=AI-generated content (AI voice and visuals)", str(mp4)])
    m.add_music(mp4)
    m.fit_reel(mp4)
    (Path(out_dir) / f"{topic['id']}.txt").write_text(m.build_description(topic), encoding="utf-8")
    m.run(["ffmpeg", "-y", "-ss", "3", "-i", str(mp4), "-frames:v", "1",
           str(Path(out_dir) / f"{topic['id']}_preview.png")])
    shutil.rmtree(tmp, ignore_errors=True)
    return mp4
