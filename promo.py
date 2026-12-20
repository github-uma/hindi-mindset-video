"""One promo video for the Page: says what the Page gives every day, then asks
people to follow, turn on notifications with the bell, and share.

    python promo.py --out samples/promo

Uses the same one-take edge-tts voice, music and loudness as the daily videos.
"""
import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

import explainer as ex
from explainer import W, H, FPS, NAVY, YELLOW, GREEN, INK, font, latin, put, paste_emoji, pop, karaoke, text_w

BRAND = os.environ.get("BRAND_NAME") or "महान लोगों की सीख"  # the Page's name on Facebook
FB = os.environ.get("FB_LINK") or "facebook.com/parivartanshala"

SCENES = [  # (kind, spoken line)
    ("intro", "नमस्ते! महान लोगों की सीख में आपका स्वागत है।"),
    ("topics", "यहाँ हर दिन आपको मिलेगी मन का विज्ञान, पैसे की समझ, बिज़नेस की कहानियाँ और भक्ति वाणी, वो भी सरल हिंदी में।"),
    ("proof", "हर बात रिसर्च और असली अनुभव पर आधारित होती है, ताकि आपकी सोच और ज़िंदगी, दोनों बेहतर बनें।"),
    ("follow", "तो अभी हमारे फ़ेसबुक पेज को फ़ॉलो कीजिए।"),
    ("bell", "फिर Following बटन या घंटी वाले आइकन को दबाइए, और नोटिफ़िकेशन में सभी पोस्ट चुनिए, ताकि कोई भी नया वीडियो छूटे नहीं।"),
    ("share", "और इस वीडियो को अपने दोस्तों और परिवार के साथ शेयर कीजिए। मिलते हैं अगले वीडियो में, धन्यवाद!"),
]


def bg():
    img = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        k = y / H
        d.line([(0, y), (W, y)], fill=(int(14 + 20 * k), int(28 + 30 * k), int(80 + 60 * k), 255))
    for gx in range(0, W, 120):
        d.line([(gx, 0), (gx, H)], fill=(40, 60, 130, 255), width=2)
    for gy in range(0, H, 120):
        d.line([(0, gy), (W, gy)], fill=(40, 60, 130, 255), width=2)
    return img


def logo(d, cx, cy, r):
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=YELLOW, outline=(240, 150, 30), width=max(4, r // 12))
    d.text((cx, cy), "म", font=font(int(r * 1.1)), fill=INK, anchor="mm")


def title(d, text, y=260, size=70, col=YELLOW):
    put(d, (W / 2, y), text, size, fill=col, anchor="mm", stroke_width=6, stroke_fill=(10, 10, 20))


def intro(t):
    img = bg()
    d = ImageDraw.Draw(img)
    k = pop(t, 0.1, 0.5)
    if k:
        logo(d, W // 2, 640, int(170 * k))
    if t > 0.6:
        put(d, (W / 2, 900), BRAND, 96, fill=YELLOW, anchor="mm")
        put(d, (W / 2, 1010), "Facebook पेज", 56, fill="white", anchor="mm")
    if t > 1.2:
        put(d, (W / 2, 1120), "रोज़ एक नई सीख, सरल हिंदी में", 50, fill=(220, 225, 240), anchor="mm")
    return img


def topics(t):
    img = bg()
    d = ImageDraw.Draw(img)
    title(d, "हर दिन आपके लिए")
    items = [("🧠", "मन का विज्ञान"), ("💰", "पैसे की समझ"), ("🏪", "बिज़नेस की कहानियाँ"), ("🙏", "भक्ति वाणी")]
    for i, (e, txt) in enumerate(items):
        k = pop(t, 0.3 + i * 0.9, 0.4)
        if not k:
            continue
        y = 470 + i * 230
        x0 = W / 2 - 400 * k
        d.rounded_rectangle((x0, y, W - x0, y + 180), 40, fill=(255, 255, 255, 255))
        if k > 0.9:
            paste_emoji(img, e, int(W / 2 - 300), y + 90, 100)
            put(d, (W / 2 - 220, y + 90), txt, 60, fill=INK, anchor="lm")
    return img


def proof(t):
    img = bg()
    d = ImageDraw.Draw(img)
    title(d, "भरोसे वाली बातें")
    for i, (e, txt) in enumerate([("📚", "रिसर्च पर आधारित"), ("✅", "असली अनुभव से सीख"), ("👨‍👩‍👧", "पूरे परिवार के लिए")]):
        k = pop(t, 0.3 + i * 1.2, 0.4)
        if not k:
            continue
        y = 520 + i * 260
        d.rounded_rectangle((140, y, 140 + 800 * k, y + 190), 40, fill=(255, 255, 255, 255))
        if k > 0.9:
            paste_emoji(img, e, 250, y + 95, 100)
            put(d, (330, y + 95), txt, 60, fill=INK, anchor="lm")
    return img


def follow(t):
    """Page card: a finger taps Follow, it turns to Following."""
    img = bg()
    d = ImageDraw.Draw(img)
    title(d, "अभी फ़ॉलो कीजिए", 300, 80)
    k = pop(t, 0.1, 0.45)
    cx, cy = W // 2, 760
    d.rounded_rectangle((cx - 430 * k, cy - 210 * k, cx + 430 * k, cy + 210 * k), 46, fill=(255, 255, 255, 255))
    if k > 0.9:
        logo(d, cx - 320, cy - 95, 72)
        put(d, (cx - 220, cy - 120), BRAND, 56, fill=INK, anchor="lm")
        put(d, (cx - 220, cy - 55), "रोज़ एक नई सीख", 38, fill=(90, 90, 110), anchor="lm")
        tapped = t > 1.6
        by0, by1 = cy + 30, cy + 150
        d.rounded_rectangle((cx - 380, by0, cx + 380, by1), 26, fill=(225, 230, 240) if tapped else (24, 119, 242))
        if tapped:
            put(d, (cx - 30, (by0 + by1) / 2), "Following", 58, fill=INK, anchor="mm")
            d.line([(cx + 175, 840), (cx + 197, 862), (cx + 235, 815)], fill=GREEN, width=10)
        else:
            put(d, (cx, (by0 + by1) / 2), "Follow करें", 58, fill="white", anchor="mm")
            paste_emoji(img, "👆", cx + 120, by1 + 40 + int(60 * max(0.0, 1 - t / 1.6)), 120)
    put(d, (W / 2, 1420), FB, 46, fill="white", anchor="mm")
    return img


def bell(t):
    """Phone-style Page header: Following button + bell, tap, menu, 'सभी पोस्ट' ticked."""
    img = bg()
    d = ImageDraw.Draw(img)
    title(d, "नोटिफ़िकेशन ऑन कीजिए", 260, 78)
    cx, cy = W // 2, 640
    d.rounded_rectangle((cx - 430, cy - 220, cx + 430, cy + 220), 46, fill=(255, 255, 255, 255))
    logo(d, cx - 320, cy - 110, 70)
    put(d, (cx - 220, cy - 110), BRAND, 56, fill=INK, anchor="lm")
    d.rounded_rectangle((cx - 380, cy + 20, cx + 160, cy + 150), 26, fill=(225, 230, 240))
    put(d, (cx - 140, cy + 85), "Following", 52, fill=INK, anchor="mm")
    d.line([(cx + 40, cy + 85), (cx + 62, cy + 107), (cx + 100, cy + 60)], fill=GREEN, width=10)
    # bell button, wiggles until tapped
    import math
    tapped = t > 1.6
    bx, by = cx + 290, cy + 85
    d.rounded_rectangle((bx - 110, by - 65, bx + 110, by + 65), 26,
                        fill=(24, 119, 242) if tapped else (225, 230, 240))
    wig = 0 if tapped else int(10 * math.sin(t * 18))
    paste_emoji(img, "🔔", bx + wig, by, 90)
    if not tapped:
        paste_emoji(img, "👆", bx + 40, by + 120 - int(40 * max(0.0, 1 - t / 1.6)), 120)
    if t > 1.9:  # notification menu
        k = pop(t, 1.9, 0.4)
        my = cy + 290
        d.rounded_rectangle((cx - 430, my, cx + 430, my + 560 * k), 40, fill=(255, 255, 255, 255))
        if k > 0.9:
            put(d, (cx - 380, my + 70), "नोटिफ़िकेशन", 50, fill=(90, 90, 110), anchor="lm")
            opts = ["सभी पोस्ट (All posts)", "खास पोस्ट (Highlights)", "बंद (Off)"]
            pick = t > 3.2
            for i, o in enumerate(opts):
                y = my + 180 + i * 125
                on = pick and i == 0
                if on:
                    d.rounded_rectangle((cx - 410, y - 55, cx + 410, y + 55), 26, fill=(255, 244, 200))
                d.ellipse((cx - 380, y - 28, cx - 324, y + 28), outline=(24, 119, 242), width=6,
                          fill=(24, 119, 242) if on else None)
                put(d, (cx - 290, y), o, 50, fill=INK, anchor="lm")
            if not pick:
                paste_emoji(img, "👆", cx - 300, my + 260, 110)
            else:
                d.line([(cx + 300, my + 180), (cx + 330, my + 210), (cx + 380, my + 150)], fill=GREEN, width=12)
    return img


def share(t):
    img = bg()
    d = ImageDraw.Draw(img)
    title(d, "दोस्तों और परिवार से शेयर कीजिए", 300, 64)
    for i, (e, txt) in enumerate([("👍", "लाइक"), ("💬", "कमेंट"), ("📤", "शेयर"), ("🔔", "नोटिफ़िकेशन ऑन")]):
        k = pop(t, 0.3 + i * 0.6, 0.35)
        if not k:
            continue
        y = 480 + i * 200
        d.rounded_rectangle((W / 2 - 380 * k, y, W / 2 + 380 * k, y + 160), 40,
                            fill=YELLOW + (255,) if i == 3 else (255, 255, 255, 255))
        if k > 0.9:
            paste_emoji(img, e, int(W / 2 - 270), y + 80, 90)
            put(d, (W / 2 - 190, y + 80), txt, 58, fill=NAVY if i == 3 else INK, anchor="lm")
    if t > 2.8:
        put(d, (W / 2, 1360), FB, 46, fill="white", anchor="mm")
    return img


DRAW = {"intro": intro, "topics": topics, "proof": proof, "follow": follow, "bell": bell, "share": share}


def render(kind, text, audio, dur, spoken, out, enc):
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-i", audio, "-map", "0:v", "-map", "1:a",
         "-af", "apad", "-t", f"{dur:.3f}", *enc, out], stdin=subprocess.PIPE)
    words = text.split()
    for f in range(int(dur * FPS + 0.999)):
        t = f / FPS
        frame = DRAW[kind](t)
        karaoke(frame, words, t, spoken)
        proc.stdin.write(frame.convert("RGB").tobytes())
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError("ffmpeg failed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="samples/promo")
    ap.add_argument("--voice", default=os.environ.get("TTS_VOICE", "hi-IN-MadhurNeural"))
    ap.add_argument("--preview", action="store_true", help="only save one frame per scene (no voice)")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    if a.preview:
        for kind, _ in SCENES:
            DRAW[kind](4.5).convert("RGB").resize((540, 960)).save(out / f"{kind}.png")
        return
    m = ex.mv()
    tmp = Path(tempfile.mkdtemp(prefix="promo_"))
    parts = m.narrate([s for _, s in SCENES], tmp, a.voice)
    segs = []
    for i, (kind, line) in enumerate(SCENES):
        audio = parts[i] if parts else m.tts(line, str(tmp / f"a{i:02d}"), "edge", a.voice)
        spoken = m.duration(audio)
        dur = spoken + (0.0 if parts else 0.4) + (0.8 if kind in ("bell", "share") else 0.0)
        seg = str(tmp / f"seg{i:02d}.mp4")
        render(kind, line, audio, max(dur, 4.6 if kind == "bell" else dur), spoken, seg, m.HQ_ENC)
        segs.append(seg)
        print(f"  scene {i + 1}/{len(SCENES)} {kind} ({dur:.1f}s)", flush=True)
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{s}'\n" for s in segs), encoding="utf-8")
    mp4 = out / "follow_and_bell_promo.mp4"
    m.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c:v", "copy",
           "-af", "highpass=f=70,loudnorm=I=-14:TP=-1.5:LRA=7", "-c:a", "aac", "-b:a", "192k",
           "-ar", "48000", "-movflags", "+faststart",
           "-metadata", "comment=AI-generated content (AI voice and visuals)", str(mp4)])
    m.add_music(mp4)
    import rules
    cap = ("🔔 महान लोगों की सीख में आपका स्वागत है!\n\n"
           "हर दिन: मन का विज्ञान, पैसे की समझ, बिज़नेस की कहानियाँ और भक्ति वाणी, सरल हिंदी में।\n\n"
           f"{m.AI_NOTE}\n\n#हिंदी #मोटिवेशन #सीख #महानलोगोंकीसीख")
    (out / "caption_facebook.txt").write_text(rules.finalize(cap, "facebook"), encoding="utf-8")
    shutil.rmtree(tmp, ignore_errors=True)
    print(mp4, m.duration(str(mp4)))


if __name__ == "__main__":
    main()
