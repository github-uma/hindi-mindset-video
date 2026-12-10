"""Code-drawn cartoon animation (free, no assets needed).

Each story line gets a "scene" name. A scene is drawn frame by frame with
Pillow: flat cartoon characters that blink, talk and wave, simple props that
pop in, and a moving sky. Hindi subtitles sit at the bottom.

Scenes: talk, idea, kid_treat, two_treats, clock, grow, coins, climb,
teacher, crowd, elephant, target, bell_dog, think
"""
import math
import subprocess

from PIL import Image, ImageDraw

W, H, FPS = 1080, 1920, 24
GROUND_Y = 1300

SKIN = [(241, 194, 150), (224, 172, 128), (198, 140, 100), (160, 110, 75)]
SHIRTS = [(66, 133, 244), (234, 67, 53), (52, 168, 83), (251, 188, 5), (156, 39, 176), (0, 150, 136)]
INK = (40, 40, 50)


def ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def pop(t, start=0.0, length=0.4):
    """0 -> 1 with a little overshoot, for props popping in."""
    x = (t - start) / length
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    return ease(x) * (1 + 0.15 * math.sin(x * math.pi))


# ---------- background ----------

_bg_cache = {}


def background(theme):
    if theme in _bg_cache:
        return _bg_cache[theme]
    sky_top, sky_bot, ground = {
        "day": ((120, 190, 255), (200, 235, 255), (120, 190, 110)),
        "room": ((250, 235, 210), (245, 220, 190), (190, 150, 110)),
        "evening": ((60, 70, 140), (250, 170, 120), (90, 130, 90)),
        "office": ((225, 235, 245), (210, 222, 235), (150, 160, 175)),
    }[theme]
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(GROUND_Y):
        k = y / GROUND_Y
        d.line([(0, y), (W, y)], fill=tuple(int(sky_top[i] + (sky_bot[i] - sky_top[i]) * k) for i in range(3)))
    d.rectangle((0, GROUND_Y, W, H), fill=ground)
    if theme == "day":
        for x in range(-40, W + 80, 90):  # grass tufts
            d.polygon([(x, GROUND_Y), (x + 20, GROUND_Y - 25), (x + 40, GROUND_Y)], fill=(100, 170, 95))
    if theme in ("room", "office"):
        d.rectangle((0, GROUND_Y - 12, W, GROUND_Y), fill=tuple(c - 30 for c in ground))
        d.rounded_rectangle((680, 330, 960, 600), 16, fill=(170, 210, 240), outline=(255, 255, 255), width=14)
        d.line([(820, 330), (820, 600)], fill=(255, 255, 255), width=10)
    _bg_cache[theme] = img
    return img


def sky_motion(d, t, theme):
    if theme in ("day", "evening"):
        sx, sy = 880, 260
        r = 90 + 6 * math.sin(t * 2)
        d.ellipse((sx - r, sy - r, sx + r, sy + r), fill=(255, 220, 90) if theme == "day" else (255, 150, 90))
        for i, (y, speed, size) in enumerate([(420, 30, 1.0), (560, 18, 0.7), (330, 12, 0.8)]):
            x = (i * 420 + t * speed) % (W + 400) - 200
            cloud(d, x, y, size)


def cloud(d, x, y, s):
    for dx, dy, r in [(0, 0, 60), (60, -25, 70), (130, 0, 60), (65, 20, 55)]:
        d.ellipse((x + dx * s - r * s, y + dy * s - r * s, x + dx * s + r * s, y + dy * s + r * s), fill=(255, 255, 255))


# ---------- characters ----------

def person(d, x, y, t, s=1.0, shirt=0, skin=0, talking=False, wave=False, happy=True,
           kid=False, walk=0.0, hair=True, cheer=False):
    """Flat cartoon person standing on (x, y) = feet position."""
    s = s * (0.7 if kid else 1.0)
    bob = 6 * s * math.sin(t * 4 + x) if (talking or cheer) else 2 * s * math.sin(t * 2 + x)
    col, sk = SHIRTS[shirt % len(SHIRTS)], SKIN[skin % len(SKIN)]
    leg = 30 * s * math.sin(t * 8) * walk
    # legs
    d.line([(x - 18 * s, y - 120 * s + bob), (x - 22 * s + leg, y)], fill=INK, width=int(16 * s))
    d.line([(x + 18 * s, y - 120 * s + bob), (x + 22 * s - leg, y)], fill=INK, width=int(16 * s))
    # body
    d.rounded_rectangle((x - 55 * s, y - 280 * s + bob, x + 55 * s, y - 110 * s + bob), int(35 * s), fill=col)
    # arms
    sh_y = y - 255 * s + bob
    if cheer:
        a = math.sin(t * 10) * 10 * s
        d.line([(x - 50 * s, sh_y), (x - 100 * s, sh_y - 110 * s + a)], fill=sk, width=int(18 * s))
        d.line([(x + 50 * s, sh_y), (x + 100 * s, sh_y - 110 * s - a)], fill=sk, width=int(18 * s))
    else:
        d.line([(x - 50 * s, sh_y), (x - 80 * s, sh_y + 110 * s)], fill=sk, width=int(18 * s))
        if wave:
            ang = -1.2 + 0.5 * math.sin(t * 7)
            hx, hy = x + 50 * s + 120 * s * math.cos(ang), sh_y + 120 * s * math.sin(ang)
            d.line([(x + 50 * s, sh_y), (hx, hy)], fill=sk, width=int(18 * s))
        else:
            d.line([(x + 50 * s, sh_y), (x + 80 * s, sh_y + 110 * s)], fill=sk, width=int(18 * s))
    # head
    hr = 70 * s
    hx, hy = x, y - 280 * s - hr + 10 * s + bob
    d.ellipse((hx - hr, hy - hr, hx + hr, hy + hr), fill=sk)
    if hair:
        d.chord((hx - hr, hy - hr - 6 * s, hx + hr, hy + hr * 0.4), 180, 360, fill=(60, 40, 30))
    # eyes (blink every ~3 s)
    blink = (t + x / 300) % 3.2 < 0.12
    for ex in (-25, 25):
        if blink:
            d.line([(hx + ex * s - 9 * s, hy), (hx + ex * s + 9 * s, hy)], fill=INK, width=int(5 * s))
        else:
            d.ellipse((hx + ex * s - 9 * s, hy - 11 * s, hx + ex * s + 9 * s, hy + 11 * s), fill=INK)
    # mouth
    my = hy + 30 * s
    if talking and math.sin(t * 14) > -0.2:
        o = 10 + 8 * abs(math.sin(t * 14))
        d.ellipse((hx - 16 * s, my - o * s / 2, hx + 16 * s, my + o * s / 2), fill=(150, 40, 40))
    elif happy:
        d.arc((hx - 25 * s, my - 22 * s, hx + 25 * s, my + 12 * s), 20, 160, fill=INK, width=int(6 * s))
    else:
        d.line([(hx - 18 * s, my), (hx + 18 * s, my)], fill=INK, width=int(6 * s))
    return hx, hy - hr


def bubble(d, x, y, text_fn, t, start=0.3):
    k = pop(t, start)
    if k <= 0:
        return
    r = 130 * k
    d.ellipse((x - r * 1.5, y - r, x + r * 1.5, y + r), fill=(255, 255, 255), outline=INK, width=5)
    for i, rr in enumerate((22, 14)):
        cx, cy = x - 90 - i * 45, y + r + 30 + i * 35
        d.ellipse((cx - rr * k, cy - rr * k, cx + rr * k, cy + rr * k), fill=(255, 255, 255), outline=INK, width=4)
    if k > 0.8:
        text_fn(d, x, y)


# ---------- props ----------

def table(d, x, y, w=420):
    d.rounded_rectangle((x - w / 2, y - 30, x + w / 2, y), 10, fill=(150, 100, 60))
    d.rectangle((x - w / 2 + 30, y, x - w / 2 + 55, y + 160), fill=(120, 80, 45))
    d.rectangle((x + w / 2 - 55, y, x + w / 2 - 30, y + 160), fill=(120, 80, 45))


def treat(d, x, y, k=1.0):
    if k <= 0:
        return
    r = 42 * k
    d.rounded_rectangle((x - r, y - r * 1.3, x + r, y), int(r * 0.5), fill=(255, 250, 240), outline=(220, 200, 190), width=4)
    d.ellipse((x - r * 0.6, y - r * 1.15, x - r * 0.1, y - r * 0.8), fill=(255, 255, 255))


def clock(d, x, y, t, r=110, speed=2.0):
    d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255), outline=INK, width=10)
    for i in range(12):
        a = i * math.pi / 6
        d.line([(x + 0.8 * r * math.cos(a), y + 0.8 * r * math.sin(a)),
                (x + 0.92 * r * math.cos(a), y + 0.92 * r * math.sin(a))], fill=INK, width=5)
    a1, a2 = t * speed - math.pi / 2, t * speed / 12 - math.pi / 2
    d.line([(x, y), (x + 0.75 * r * math.cos(a1), y + 0.75 * r * math.sin(a1))], fill=(220, 60, 60), width=8)
    d.line([(x, y), (x + 0.5 * r * math.cos(a2), y + 0.5 * r * math.sin(a2))], fill=INK, width=12)
    d.ellipse((x - 10, y - 10, x + 10, y + 10), fill=INK)


def bulb(d, x, y, t, k=1.0):
    if k <= 0:
        return
    glow = 0.5 + 0.5 * math.sin(t * 5)
    for i in range(4, 0, -1):
        r = (70 + i * 22 * glow) * k
        c = 255 - i * 8
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, c, 120 + i * 20))
    r = 70 * k
    d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 230, 80), outline=INK, width=5)
    d.rectangle((x - 30 * k, y + 60 * k, x + 30 * k, y + 105 * k), fill=(150, 150, 160), outline=INK, width=4)


def bars(d, x, y, t, n=4, start=0.2):
    for i in range(n):
        k = ease((t - start - i * 0.25) / 0.6)
        h = (120 + i * 110) * k
        bx = x + i * 110
        d.rounded_rectangle((bx, y - h, bx + 80, y), 10, fill=SHIRTS[(i + 2) % len(SHIRTS)])
    d.line([(x - 20, y), (x + n * 110, y)], fill=INK, width=8)
    k = ease((t - start - n * 0.25) / 0.6)
    if k > 0:
        ax, ay = x + n * 110 * k, y - 160 - n * 110 * k
        d.line([(x, y - 80), (ax, ay)], fill=(220, 60, 60), width=12)


def coins(d, x, y, t, n=7):
    for i in range(n):
        k = pop(t, 0.2 + i * 0.25, 0.3)
        if k <= 0:
            break
        cy = y - i * 34 - (1 - k) * 200
        d.ellipse((x - 70, cy - 22, x + 70, cy + 22), fill=(245, 190, 40), outline=(190, 140, 20), width=5)


def stairs(d, x, y, n=5, step=110, rise=90):
    for i in range(n):
        d.rectangle((x + i * step, y - (i + 1) * rise, x + (i + 1) * step + 300, y - i * rise), fill=(200, 170, 140),
                    outline=(150, 120, 95), width=4)


def elephant(d, x, y, t, s=1.0):
    body = (150, 155, 170)
    bob = 4 * math.sin(t * 2)
    d.ellipse((x - 220 * s, y - 330 * s + bob, x + 180 * s, y - 80 * s + bob), fill=body)
    for lx in (-160, -60, 40, 120):
        d.rounded_rectangle((x + lx * s, y - 140 * s, x + (lx + 55) * s, y), 20, fill=body)
    hx, hy = x + 200 * s, y - 280 * s + bob
    d.ellipse((hx - 110 * s, hy - 100 * s, hx + 110 * s, hy + 110 * s), fill=body)
    d.ellipse((hx - 170 * s, hy - 70 * s, hx - 40 * s, hy + 90 * s), fill=(135, 140, 158))  # ear
    sw = 20 * math.sin(t * 2)
    d.line([(hx + 80 * s, hy + 40 * s), (hx + 120 * s, hy + 170 * s), (hx + 150 * s + sw, hy + 240 * s)],
           fill=body, width=int(45 * s), joint="curve")
    d.ellipse((hx + 30 * s, hy - 30 * s, hx + 52 * s, hy - 8 * s), fill=INK)


def peg_rope(d, ex, ey, px, py):
    d.rectangle((px - 10, py - 70, px + 10, py), fill=(120, 80, 45))
    d.line([(ex, ey), ((ex + px) / 2, ey + 25), (px, py - 50)], fill=(190, 150, 90), width=8)


def board(d, x, y, w=420, h=260):
    d.rectangle((x, y, x + w, y + h), fill=(40, 90, 60), outline=(150, 100, 60), width=16)
    d.line([(x + 40, y + 80), (x + 220, y + 80)], fill=(240, 240, 240), width=6)
    d.line([(x + 40, y + 140), (x + 300, y + 140)], fill=(240, 240, 240), width=6)
    d.line([(x + 40, y + 200), (x + 160, y + 200)], fill=(240, 240, 240), width=6)


def target(d, x, y, t):
    for i, c in enumerate([(220, 60, 60), (255, 255, 255), (220, 60, 60), (255, 255, 255), (220, 60, 60)]):
        r = 150 - i * 30
        d.ellipse((x - r, y - r, x + r, y + r), fill=c)
    k = ease((t - 0.3) / 0.8)
    ax = 60 + (x - 60) * k
    d.line([(ax - 220, y), (ax, y)], fill=(120, 80, 45), width=12)
    d.polygon([(ax, y), (ax - 40, y - 22), (ax - 40, y + 22)], fill=INK)


def bell(d, x, y, t):
    swing = 0.3 * math.sin(t * 9)
    d.polygon([(x - 60 + swing * 40, y + 80), (x + 60 + swing * 40, y + 80), (x + 35, y - 40), (x - 35, y - 40)],
              fill=(240, 190, 40), outline=INK)
    d.ellipse((x - 14 + swing * 60, y + 75, x + 14 + swing * 60, y + 103), fill=INK)
    if math.sin(t * 9) > 0.5:
        for r in (110, 150):
            d.arc((x - r, y - r + 20, x + r, y + r + 20), -40, 40, fill=INK, width=5)
            d.arc((x - r, y - r + 20, x + r, y + r + 20), 140, 220, fill=INK, width=5)


def dog(d, x, y, t):
    c = (200, 150, 90)
    wag = 20 * math.sin(t * 12)
    d.ellipse((x - 130, y - 190, x + 110, y - 60), fill=c)
    for lx in (-100, -50, 30, 70):
        d.rectangle((x + lx, y - 90, x + lx + 30, y), fill=c)
    d.line([(x - 125, y - 150), (x - 190, y - 220 + wag)], fill=c, width=20)
    d.ellipse((x + 60, y - 270, x + 210, y - 130), fill=c)
    d.ellipse((x + 60, y - 260, x + 110, y - 170), fill=(150, 100, 60))
    d.ellipse((x + 150, y - 225, x + 168, y - 207), fill=INK)
    d.ellipse((x + 195, y - 190, x + 220, y - 170), fill=INK)


# ---------- scenes ----------

def scene(name, d, t, dur, idx, text_fn):
    gy = GROUND_Y + 120
    if name == "talk":
        person(d, 540, gy, t, 1.4, shirt=idx, talking=True, wave=t < 1.5)
    elif name == "think":
        person(d, 420, gy, t, 1.3, shirt=idx, happy=False)
        bubble(d, 700, 560, text_fn, t)
    elif name == "idea":
        person(d, 540, gy, t, 1.3, shirt=idx, cheer=t > 0.8)
        bulb(d, 540, 520, t, pop(t, 0.5))
    elif name in ("kid_treat", "two_treats"):
        happy = name == "two_treats"
        person(d, 540, GROUND_Y + 150, t, 1.5, kid=True, shirt=3, happy=happy,
               cheer=happy and t > 1.0)
        table(d, 540, GROUND_Y + 40, w=560)
        treat(d, 470, GROUND_Y + 10, pop(t, 0.2))
        if happy:
            treat(d, 610, GROUND_Y + 10, pop(t, 0.7))
        clock(d, 250, 470, t)
    elif name == "clock":
        clock(d, 540, 620, t, r=200, speed=4)
        person(d, 300, gy, t, 1.1, shirt=idx, happy=False)
    elif name == "grow":
        bars(d, 300, GROUND_Y - 50, t)
        person(d, 180, gy, t, 1.0, shirt=idx, cheer=t > 1.4)
    elif name == "coins":
        coins(d, 700, GROUND_Y + 60, t)
        person(d, 360, gy, t, 1.2, shirt=idx, cheer=t > 1.5)
    elif name == "climb":
        stairs(d, 120, GROUND_Y + 120)
        k = min(1.0, t / max(dur - 0.5, 0.5))
        step = min(4, int(k * 5))
        person(d, 180 + step * 110 + 40, GROUND_Y + 120 - step * 90, t, 0.9, shirt=idx, walk=1.0 if k < 1 else 0)
    elif name == "teacher":
        board(d, 120, 420)
        person(d, 720, gy - 40, t, 1.2, shirt=4, talking=True)
        for i, kx in enumerate((200, 380, 560)):
            person(d, kx, gy + 120, t, 1.0, kid=True, shirt=i, skin=i)
    elif name == "crowd":
        for i in range(5):
            person(d, 140 + i * 200, gy + (i % 2) * 60, t, 0.9, shirt=i, skin=i, talking=i == 2)
    elif name == "elephant":
        elephant(d, 480, gy, t, 1.1)
        peg_rope(d, 330, gy - 20, 120, gy + 20)
    elif name == "target":
        target(d, 760, 650, t)
        person(d, 300, gy, t, 1.2, shirt=idx, cheer=t > 1.2)
    elif name == "bell_dog":
        bell(d, 300, 520, t)
        dog(d, 600, gy, t)
    else:
        person(d, 540, gy, t, 1.4, shirt=idx, talking=True)


THEME_FOR = {"kid_treat": "room", "two_treats": "room", "teacher": "room", "think": "office",
             "grow": "office", "coins": "office", "clock": "office", "bell_dog": "room"}


def render_segment(scene_name, dur, audio, out, caption_img, bubble_fn, idx, enc_args):
    """Render one animated scene for dur seconds, mux with audio.

    caption_img: RGBA image (title + subtitles) pasted on every frame.
    bubble_fn(draw, x, y): draws a short word inside a thought bubble."""
    theme = THEME_FOR.get(scene_name, "day")
    bg = background(theme)
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-i", audio, "-map", "0:v", "-map", "1:a",
         "-af", "apad", "-t", f"{dur:.3f}", *enc_args, out], stdin=subprocess.PIPE)
    frames = int(math.ceil(dur * FPS))
    for f in range(frames):
        t = f / FPS
        img = bg.copy()
        d = ImageDraw.Draw(img)
        sky_motion(d, t, theme)
        scene(scene_name, d, t, dur, idx, bubble_fn)
        img.paste(caption_img, (0, 0), caption_img)
        proc.stdin.write(img.tobytes())
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError("ffmpeg failed while rendering animation")
