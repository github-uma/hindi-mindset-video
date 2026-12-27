"""Daily Hindi quote poster (1080x1350) posted as a Page photo.

    python poster.py --dry-run     # only make output/poster.png
    python poster.py               # make and post

Quotes live in content/quotes.json (original lines, or with "author" for
correctly attributed classics). Progress is kept in poster_state.json; when all
quotes are used it starts again.
"""
import argparse
import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path

import requests
from PIL import Image, ImageDraw

from make_video import HINDI_BLOCKED, ROOT, font, load_env, wrap
from post_facebook import api_version, check
from links import FB_USERNAME, follow_links

PW, PH = 1080, 1350
STATE = ROOT / "poster_state.json"
PALETTES = [
    ((255, 153, 102), (255, 94, 98)), ((67, 206, 162), (24, 90, 157)), ((247, 151, 30), (255, 210, 0)),
    ((142, 45, 226), (74, 0, 224)), ((17, 153, 142), (56, 239, 125)), ((252, 74, 26), (247, 183, 51)),
    ((44, 62, 80), (76, 161, 175)), ((238, 9, 121), (255, 106, 0)),
]
CTA = "रोज़ ऐसी बातों के लिए हमें फ़ॉलो करें"
PAGE_NAME = "महान लोगों की सीख"  # repo variable PAGE_NAME overrides it


CARD_TYPES = ["truth", "rule", "explainer"]
QUESTION = {"rule": "आप इसे आज कैसे अपनाएँगे? कमेंट में लिखिए 👇",
            "explainer": "क्या आपने भी ऐसा महसूस किया है? कमेंट में बताइए 👇"}

# Open questions only: Facebook treats "comment yes or no" as engagement bait.
OLD_YES_NO = "क्या आप इस बात से सहमत हैं? कमेंट में 'हाँ' या 'ना' लिखिए 👇"
OPEN_QUESTIONS = [
    "इस बात से आपको अपना कौन सा अनुभव याद आया? कमेंट में बताइए 👇",
    "आप इस बात को अपनी ज़िंदगी में कैसे देखते हैं? कमेंट में लिखिए 👇",
    "इस सीख पर आपकी क्या राय है? कमेंट में बताइए 👇",
]


def open_question(text):
    return OPEN_QUESTIONS[len(text) % len(OPEN_QUESTIONS)]


def _latin_font(size):
    from PIL import ImageFont
    for f in ("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if os.path.exists(f):
            return ImageFont.truetype(f, size)
    return font(size)


def _fit(d, parts, width, start, floor, room):
    size = start
    while True:
        f = font(size)
        lines = [ln for part in parts for ln in wrap(d, part, f, width)]
        if len(lines) * size * 1.5 < room or size <= floor:
            return f, size, lines
        size -= 4


def page_name():
    return (os.environ.get("PAGE_NAME") or "").strip() or PAGE_NAME


def ig_link():
    import links
    url = next(x for x in links.follow_links().splitlines() if x.startswith("Instagram: "))
    return "@" + url.rstrip("/").rsplit("/", 1)[-1]


def draw_brand(d, PH, app="facebook"):
    """Page name, big and dark on a white band, on every poster (user's rule,
    Dec 24 2026). Under it a small follow line with the short link, so a poster
    saved to WhatsApp Status still leads here."""
    name = page_name()
    size = 74
    while size > 40 and d.textlength(name, font=font(size)) > PW - 260:
        size -= 2
    d.rounded_rectangle((90, PH - 205, PW - 90, PH - 80), 60, fill=(255, 255, 255))
    d.text((PW // 2, PH - 142), name, font=font(size), fill=(30, 30, 40), anchor="mm")
    link = ig_link() if app == "instagram" else os.environ.get("PAGE_LINK") or f"fb.com/{FB_USERNAME}"
    nf, lf = font(34), _latin_font(32)
    sep = "  |  "
    parts = [(CTA, nf), (sep, lf), (link, lf)]
    widths = [d.textlength(t, font=f) for t, f in parts]
    x = (PW - sum(widths)) / 2
    for (t, f), w in zip(parts, widths):
        d.text((x, PH - 38), t, font=f, fill=(255, 255, 255), anchor="lm",
               stroke_width=2, stroke_fill=(0, 0, 0))
        x += w


def make_poster(q, idx, out, ph=None, app="facebook"):
    PH = ph or globals()["PH"]
    if q.get("riddle"):
        import riddle
        return riddle.draw(q["riddle"], out, app, q["answer"])
    """q: {"text", optional "author"/"heading"/"sub"/"source"/"question"/"kind"}."""
    a, b = PALETTES[idx % len(PALETTES)]
    img = Image.new("RGB", (PW, PH))
    d = ImageDraw.Draw(img)
    for y in range(PH):  # diagonal-ish gradient
        k = y / PH
        d.line([(0, y), (PW, y)], fill=tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3)))
    deco = Image.new("RGBA", (PW, PH), (0, 0, 0, 0))
    dd = ImageDraw.Draw(deco)
    for i in range(6):  # soft circles
        r = 120 + 60 * i
        cx, cy = int(PW * (0.1 + 0.8 * ((idx * 37 + i * 53) % 100) / 100)), int(PH * ((i * 0.19) % 1))
        dd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 255, 255, 22))
    dd.rounded_rectangle((60, 170, PW - 60, PH - 230), 50, fill=(0, 0, 0, 90))
    img = Image.alpha_composite(img.convert("RGBA"), deco)
    d = ImageDraw.Draw(img)
    kind = q.get("kind", "truth")
    import hooks  # a line that makes people stop and read, not "आज की प्रेरणा"
    label = q.get("label") or {"rule": "आज का नियम", "explainer": "मन का विज्ञान"}.get(
        kind, hooks.card_label(idx))
    d.text((PW // 2, 105), label, font=font(54), fill=(255, 255, 255), anchor="mm",
           stroke_width=3, stroke_fill=(0, 0, 0))
    import apps
    from make_video import type_pill
    type_pill(d, 172, apps.poster_type(kind), 34)  # what kind of poster this is
    y = 230
    if q.get("heading"):  # card title (rule / explainer)
        hf, hs, hl = _fit(d, [q["heading"]], PW - 200, 62, 44, 220)
        for ln in hl:
            d.text((PW // 2, y + hs // 2), ln, font=hf, fill=(255, 230, 150), anchor="mm",
                   stroke_width=2, stroke_fill=(0, 0, 0))
            y += int(hs * 1.4)
        d.line([(PW // 2 - 120, y + 10), (PW // 2 + 120, y + 10)], fill=(255, 230, 150), width=4)
        y += 50
    else:
        d.text((150, 270), "“", font=font(200), fill=(255, 230, 150), anchor="mm")
        y = 300
    has_by = bool(q.get("source") or q.get("author"))
    bottom = PH - 250 - (80 if q.get("question") else 0) - (70 if has_by else 0)
    parts = q["text"].replace("। ", "।\n").split("\n") if q.get("author") else [q["text"]]
    if q.get("sub"):
        parts.append(q["sub"])
    big = 1.35 if PH > 1500 else 1.0  # tall WhatsApp Status poster: bigger text
    f, size, lines = _fit(d, parts, PW - 220, int((60 if q.get("heading") else 78) * big), 38, bottom - y)
    lh = int(size * 1.5)
    top = y + max(0, (bottom - y - len(lines) * lh) // 2)
    for i, ln in enumerate(lines):
        d.text((PW // 2, top + i * lh + lh // 2), ln, font=f, fill="white", anchor="mm",
               stroke_width=2, stroke_fill=(0, 0, 0))
    yy = top + len(lines) * lh + 40
    if q.get("author"):
        d.text((PW // 2, yy), "— " + q["author"], font=font(44), fill=(255, 230, 150),
               anchor="mm", stroke_width=2, stroke_fill=(0, 0, 0))
    elif q.get("source"):  # small research line (Latin text needs a Latin font)
        lf = _latin_font(28)
        src = wrap(d, "Source: " + q["source"], lf, PW - 240)
        if len(src) > 2:  # too long: names only here, the caption has the full source
            import re
            src = wrap(d, "Source: " + re.sub(r"\s*\([^)]*\)", "", q["source"]), lf, PW - 240)
        for i, ln in enumerate(src[:2]):
            d.text((PW // 2, yy + i * 38), ln, font=lf, fill=(255, 230, 150), anchor="mm")
    if q.get("question"):
        qtext = "".join(c for c in q["question"] if ord(c) < 0x2000).strip()  # no emoji in image
        d.text((PW // 2, PH - 290), qtext, font=font(40), fill=(255, 255, 255),
               anchor="mm", stroke_width=2, stroke_fill=(0, 0, 0))
    draw_brand(d, PH, app)
    img.convert("RGB").save(out, quality=92)


def _topics_for_cards():
    """Topics already made into Reels first (repurpose what's working), then the rest."""
    topics = json.loads((ROOT / "content" / "topics.json").read_text(encoding="utf-8"))
    topics = topics if isinstance(topics, list) else topics["topics"]
    st = ROOT / "state.json"
    used = []
    if st.exists():
        for p in json.loads(st.read_text(encoding="utf-8")).get("posted", []):
            if p.get("published", True) and p["id"] not in used:
                used.append(p["id"])
    by_id = {t["id"]: t for t in topics}
    return [by_id[i] for i in used if i in by_id] + [t for t in topics if t["id"] not in used]


def clean_tip(tip):
    """A topic's last line, standing on its own (drop a leading 'so/that is')."""
    for w in ("इसलिए ", "तो ", "यानी "):
        if tip.startswith(w):
            tip = tip[len(w):].lstrip(", ")
    return tip


def _study_line(t):
    import re
    for ln in t["lines"][1:-1]:
        if re.search(r"(1[89]|20)\d\d", ln):
            return ln
    return t["lines"][1] if len(t["lines"]) > 2 else t["lines"][0]


def pick_kind(state):
    """Which card to post. Once the analyser has scored 6+ photo cards, a bandit
    picks the best-performing type (still trying the others sometimes); before
    that, the three types take turns. CARD_TYPE forces one; it defaults to
    "truth" (a life lesson every day, the user's choice Dec 17 2026).
    CARD_TYPE=rotate brings back the rotation."""
    forced = os.environ.get("CARD_TYPE") or "truth"
    if forced in CARD_TYPES:
        return forced
    learn = ROOT / "learning.json"
    stats = json.loads(learn.read_text(encoding="utf-8")).get("card_stats", {}) if learn.exists() else {}
    if sum(v.get("n", 0) for v in stats.values()) >= 6:
        from analyze import ucb_pick
        return ucb_pick(CARD_TYPES, stats)
    return CARD_TYPES[state.get("cards_made", 0) % len(CARD_TYPES)]


def _focus_topic(state):
    """Business case for a card during the business-and-money test: one that has
    had no card yet, else the one whose card is oldest."""
    import growth
    pool = [t for t in _topics_for_cards() if growth.is_strategy_story(t)]
    last = {h.get("topic"): i for i, h in enumerate(state.get("history", []))}
    return min(pool, key=lambda t: last.get(t["id"], -1))


def next_card(state, when=None):
    """Return (card, colour index). Updates the counters in state."""
    import growth
    import hooks
    focus = growth.in_focus(when or datetime.now(timezone.utc))
    kind = "rule" if focus else pick_kind(state)
    if kind == "truth":
        quotes = json.loads((ROOT / "content" / "quotes.json").read_text(encoding="utf-8"))
        idx = state.get("next", 0) % len(quotes)
        state["next"] = idx + 1
        card = dict(quotes[idx], kind="truth", label=hooks.card_label(idx))
    else:
        if focus:
            t, idx = _focus_topic(state), state.get("cards_made", 0)
        else:
            topics = _topics_for_cards()
            idx = state.get("topic_card_next", 0) % len(topics)
            state["topic_card_next"] = idx + 1
            t = topics[idx]
        if kind == "rule":
            tip = clean_tip(t["lines"][-1])
            card = {"heading": hooks.title(t), "text": tip}
        else:
            card = {"heading": hooks.title(t), "text": _study_line(t), "sub": t["lines"][-2]}
        card.update(kind=kind, source=t.get("source", ""), question=QUESTION[kind], topic=t["id"])
        idx += 3
    state["cards_made"] = state.get("cards_made", 0) + 1
    if any(w in " ".join(str(v) for v in card.values()) for w in HINDI_BLOCKED):
        raise RuntimeError("Card failed the family-friendly check")
    return card, idx


def caption(q):
    if q.get("riddle"):
        import riddle
        return riddle.caption(q["riddle"], "facebook", q["answer"])
    import apps
    kind = apps.type_line(apps.poster_type(q.get("kind", "truth")), poster=True)
    by = f"\n— {q['author']}" if q.get("author") else ""
    if q.get("heading"):
        body = f"{q['heading']}\n{kind}\n\n{q['text']}" + (f"\n{q['sub']}" if q.get("sub") else "")
        src = f"\n\nस्रोत: {q['source']}" if q.get("source") else ""
        return (f"{body}{src}\n\n{q['question']}\n💬 अपनी राय कमेंट में ज़रूर लिखिए\n"
                f"👍 लाइक कीजिए, दोस्तों के साथ शेयर कीजिए और रोज़ ऐसी बातों के लिए पेज को फ़ॉलो करें ✅\n\n"
                f"{follow_links()}\n\n"
                "#मनोविज्ञान #सुविचार #बिज़नेस #हिंदी #Psychology")
    head = f"{q.get('label') or 'आज की सीख'} 👇\n{kind}\n\n"
    return (f"{head}{q['text']}{by}\n\n{open_question(q['text'])}\n"
            f"👍 लाइक कीजिए, दोस्तों के साथ शेयर कीजिए और रोज़ ऐसी बातों के लिए पेज को फ़ॉलो करें ✅\n\n"
            f"{follow_links()}\n\n"
            "#सुविचार #मोटिवेशन #जीवन #हिंदी #Motivation")


def post_photo(path, message):
    import rules
    message = rules.finalize(message, "facebook", poster=True)
    url = f"https://graph.facebook.com/{api_version()}/{os.environ['FB_PAGE_ID']}/photos"
    with open(path, "rb") as f:
        return check(requests.post(url, data={"access_token": os.environ["FB_PAGE_TOKEN"],
                                              "message": message, "published": "true"},
                                   files={"source": ("poster.jpg", f, "image/jpeg")}, timeout=120))


def save_instagram(q, idx, at):
    """The same card with our Instagram name instead of the Facebook link. It is
    saved in this public repo, where instagram.py lets Instagram fetch it."""
    folder = ROOT / "share" / "instagram"
    folder.mkdir(parents=True, exist_ok=True)
    for old in sorted(folder.glob("card_*.jpg"))[:-15]:
        old.unlink()
    out = folder / f"card_{at:%Y%m%d_%H%M}.jpg"
    make_poster(q, idx, out, app="instagram")
    return out.relative_to(ROOT).as_posix()


def record_card(state, q, post_id, at, ig_image=None):
    state["last"] = {"kind": q["kind"], "id": post_id, "at": at}
    state.setdefault("history", []).append({"id": post_id, "kind": q["kind"], "at": at,
                                            "topic": q.get("topic"), "ig_image": ig_image,
                                            **{k: q[k] for k in ("poll", "look") if q.get(k)}})
    state["history"] = state["history"][-120:]


def main():
    load_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {"next": 0}
    q, idx = next_card(state)
    out = ROOT / "output" / "poster.jpg"
    out.parent.mkdir(exist_ok=True)
    make_poster(q, idx, out)
    print(f"Poster ({q['kind']}): {q.get('heading', '')} {q['text']}")
    # Copy for WhatsApp status: open the repo on your phone > share > download.
    share = ROOT / "share"
    share.mkdir(exist_ok=True)
    Image.open(out).save(share / "latest_poster.jpg", quality=80)
    if a.dry_run:
        return
    res = post_photo(out, caption(q))
    print(f"Posted: {res}")
    record_card(state, q, res.get("post_id") or res.get("id"), datetime.now(timezone.utc).isoformat())
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
