"""Code-drawn 'see it yourself' visuals for story Reels (illusions, maths,
science). A story line whose scene is "demo:<name>" shows one of these
instead of stock footage. Diagrams sit in the lower part of the 1080x1920
frame; the spoken line is shown above them."""
import math
import random

from PIL import Image, ImageDraw

W, H = 1080, 1920
TOP = 820  # diagrams start below the caption area


def _base():
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        k = y / H
        d.line([(0, y), (W, y)], fill=(int(14 + 16 * k), int(18 + 22 * k), int(34 + 30 * k)))
    return img, d


def _font(size):
    from make_video import font
    return font(size)


def _latin(size):
    from PIL import ImageFont
    for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            pass
    return _font(size)


def muller_lyer(d, proof=False):
    y1, y2, x1, x2, fin = TOP + 200, TOP + 600, 290, 790, 90
    col = (255, 214, 102)
    for y, out in ((y1, True), (y2, False)):
        d.line([(x1, y), (x2, y)], fill="white", width=12)
        s = 1 if out else -1
        for x, dirx in ((x1, -1), (x2, 1)):
            for dy in (-1, 1):
                d.line([(x, y), (x + dirx * s * fin * 0.75, y + dy * fin * 0.75)], fill=col, width=10)
    if proof:
        for x in (x1, x2):
            for yy in range(TOP + 80, TOP + 760, 40):
                d.line([(x, yy), (x, yy + 20)], fill=(120, 220, 140), width=6)
        d.text((W // 2, TOP + 860), "दोनों बराबर!", font=_font(80), fill=(120, 220, 140), anchor="mm")


def stroop(d):
    words = [("लाल", (66, 135, 245)), ("हरा", (235, 64, 52)), ("नीला", (245, 200, 40)),
             ("पीला", (60, 190, 90)), ("काला", (235, 64, 52)), ("हरा", (66, 135, 245))]
    f = _font(110)
    for i, (w, c) in enumerate(words):
        x = W // 2 + (-230 if i % 2 == 0 else 230)
        y = TOP + 120 + (i // 2) * 260
        d.text((x, y), w, font=f, fill=c, anchor="mm")


def doubling(d):
    n, base = 10, TOP + 900
    bw, gap = 70, 22
    x0 = (W - (n * bw + (n - 1) * gap)) // 2
    for i in range(n):
        h = 8 * (2 ** i) * 760 / (8 * 2 ** (n - 1))
        h = max(h, 6)
        x = x0 + i * (bw + gap)
        d.rectangle((x, base - h, x + bw, base), fill=(255, 196, 70) if i < n - 1 else (120, 220, 140))
        d.text((x + bw // 2, base + 40), str(i + 1), font=_latin(34), fill="white", anchor="mm")
    d.text((W // 2, base + 110), "हर मोड़ = दोगुना", font=_font(60), fill="white", anchor="mm")


def one_percent(d):
    x0, y0, w, h = 140, TOP + 820, 800, 700
    d.line([(x0, y0), (x0 + w, y0)], fill="white", width=4)
    d.line([(x0, y0), (x0, y0 - h)], fill="white", width=4)
    up = [(x0 + w * n / 365, y0 - h * (1.01 ** n) / 38) for n in range(0, 366, 5)]
    down = [(x0 + w * n / 365, y0 - h * (0.99 ** n) / 38 - 2) for n in range(0, 366, 5)]
    d.line(up, fill=(120, 220, 140), width=10)
    d.line(down, fill=(235, 90, 80), width=10)
    d.text((x0 + w - 10, y0 - h - 10), "37.8", font=_latin(64), fill=(120, 220, 140), anchor="rb")
    d.text((x0 + w - 10, y0 - 30), "0.03", font=_latin(56), fill=(235, 90, 80), anchor="rb")
    d.text((W // 2, y0 + 70), "365 दिन", font=_font(54), fill="white", anchor="mm")


def birthday(d):
    cx, cy, r = W // 2, TOP + 420, 340
    pts = [(cx + r * math.cos(2 * math.pi * i / 23 - math.pi / 2),
            cy + r * math.sin(2 * math.pi * i / 23 - math.pi / 2)) for i in range(23)]
    for i in range(23):
        for j in range(i + 1, 23):
            d.line([pts[i], pts[j]], fill=(90, 130, 200), width=1)
    for p in pts:
        d.ellipse((p[0] - 20, p[1] - 20, p[0] + 20, p[1] + 20), fill=(255, 214, 102))
    d.text((W // 2, cy + r + 110), "23 लोग = 253 जोड़ियाँ", font=_font(64), fill="white", anchor="mm")


def doors(d):
    for i in range(3):
        x = 150 + i * 280
        d.rounded_rectangle((x, TOP + 150, x + 220, TOP + 650), 16, fill=(150, 90, 50),
                            outline=(255, 214, 102), width=6)
        d.ellipse((x + 170, TOP + 390, x + 190, TOP + 410), fill=(255, 214, 102))
        d.text((x + 110, TOP + 260), str(i + 1), font=_latin(110), fill="white", anchor="mm")
    d.text((W // 2, TOP + 760), "बदलेंगे तो जीत = 2/3", font=_font(66), fill=(120, 220, 140), anchor="mm")


def sky_blue(d):
    d.ellipse((120, TOP + 60, 300, TOP + 240), fill=(255, 220, 100))
    random.seed(4)
    for i in range(7):
        y = TOP + 150 + i * 4
        d.line([(300, y), (980, TOP + 150 + i * 70)], fill=(255, 255, 230), width=4)
    for _ in range(140):
        x, y = random.randint(380, 1000), random.randint(TOP + 120, TOP + 700)
        d.ellipse((x - 8, y - 8, x + 8, y + 8), fill=(80, 150, 255))
    d.text((W // 2, TOP + 820), "नीला रंग सबसे ज़्यादा बिखरता है", font=_font(58), fill="white", anchor="mm")


DEMOS = {"muller_lyer": muller_lyer, "muller_lyer_proof": lambda d: muller_lyer(d, True),
         "stroop": stroop, "doubling": doubling, "one_percent": one_percent,
         "birthday": birthday, "doors": doors, "sky_blue": sky_blue}


def draw(name, path):
    img, d = _base()
    DEMOS[name](d)
    img.save(path)
    return path
