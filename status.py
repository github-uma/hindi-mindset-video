"""WhatsApp Status posters: a fresh 1080x1920 life-lesson poster for every
4 hours (06, 10, 14, 18, 22, 02 IST), made ahead of time and saved in
share/status/ named by the time to use them, e.g. 2026-12-12_1400.jpg.

WhatsApp can't be posted to automatically (their rules), so open the repo in
the GitHub app on your phone > share/status > pick the time > download > set
as Status. Old posters are removed automatically.
"""
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIR = ROOT / "share" / "status"
STATE = ROOT / "status_state.json"
HOURS = (2, 6, 10, 14, 18, 22)
IST = timezone(timedelta(hours=5, minutes=30))


def due(now, ahead_h):
    """Status times from the current 4-hour block up to ahead_h hours ahead."""
    start = now.astimezone(IST) - timedelta(hours=4)
    end = now.astimezone(IST) + timedelta(hours=ahead_h)
    day, out = start.date(), []
    while datetime(day.year, day.month, day.day, tzinfo=IST) <= end:
        for h in HOURS:
            t = datetime(day.year, day.month, day.day, h, tzinfo=IST)
            if start <= t <= end:
                out.append(t)
        day += timedelta(days=1)
    return out


def _state():
    return json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {"next": 0}


def to_post(now, ahead_h):
    """Times still to schedule on the Facebook Page (20+ min away)."""
    if os.environ.get("STATUS_POST", "on") == "off":
        return []
    done = set(_state().get("posted", []))
    return [t for t in due(now, ahead_h) if t >= now + timedelta(minutes=20)
            and t.isoformat() not in done]


def no_file(now, ahead_h):
    return [t for t in due(now, ahead_h) if not (DIR / f"{t:%Y-%m-%d_%H%M}.jpg").exists()]


def missing(now, ahead_h):
    """Anything to do (poster files to make or Page posts to schedule)?"""
    return no_file(now, ahead_h) + to_post(now, ahead_h)


def pool():
    """Life-learning quotes plus the one-line lessons from every video topic."""
    quotes = json.loads((ROOT / "content" / "quotes.json").read_text(encoding="utf-8"))
    topics = json.loads((ROOT / "content" / "topics.json").read_text(encoding="utf-8"))
    items = [dict(q, kind="truth") for q in quotes]
    from poster import clean_tip
    lessons = [{"kind": "rule", "heading": t["title"], "text": clean_tip(t["lines"][-1]),
                "source": t.get("source", "")} for t in topics]
    mixed = []
    for i in range(max(len(items), len(lessons))):  # alternate quote / lesson
        for src in (items, lessons):
            if i < len(src):
                mixed.append(src[i])
    return mixed


def fill(now, ahead_h):
    from PIL import Image
    import poster
    from make_video import HINDI_BLOCKED
    DIR.mkdir(parents=True, exist_ok=True)
    cutoff = now.astimezone(IST) - timedelta(hours=8)
    for f in DIR.glob("*.jpg"):  # tidy: drop posters whose time has passed
        try:
            if datetime.strptime(f.stem, "%Y-%m-%d_%H%M").replace(tzinfo=IST) < cutoff:
                f.unlink()
        except ValueError:
            pass
    st = _state()
    items = pool()
    made = 0
    for t in no_file(now, ahead_h):
        for _ in range(len(items)):
            card = items[st["next"] % len(items)]
            st["next"] += 1
            if not any(w in " ".join(str(v) for v in card.values()) for w in HINDI_BLOCKED):
                break
        tmp = DIR / f"{t:%Y-%m-%d_%H%M}.png"
        poster.make_poster(card, st["next"], tmp, ph=1920)
        txt = card["text"] + (f"\n— {card['author']}" if card.get("author") else "")
        if card.get("heading"):
            txt = f"{card['heading']}\n\n{txt}"
        texts = st.setdefault("texts", {})
        texts[f"{t:%Y-%m-%d_%H%M}"] = txt
        for k in sorted(texts)[:-40]:
            texts.pop(k)
        Image.open(tmp).convert("RGB").save(tmp.with_suffix(".jpg"), quality=82)
        tmp.unlink()
        made += 1
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"WhatsApp status posters: made {made}, ready up to {ahead_h:.0f} h ahead in share/status/")
    if os.environ.get("FB_PAGE_TOKEN"):
        schedule_on_page(now, ahead_h, st)


CAPTION = ("{text}\n\n📲 यह फ़ोटो सेव करके अपने WhatsApp Status पर लगाइए और दोस्तों तक पहुँचाइए।\n"
           "रोज़ ऐसी बातों के लिए पेज को फ़ॉलो करें ✅\n\n#सुविचार #जीवन #मोटिवेशन #हिंदी #Motivation")


def schedule_on_page(now, ahead_h, st):
    """Schedule each Status poster as a Page photo at its time, so it can be
    saved from Facebook for WhatsApp Status."""
    import requests
    from post_facebook import api_version, check
    url = f"https://graph.facebook.com/{api_version()}/{os.environ['FB_PAGE_ID']}/photos"
    texts = st.setdefault("texts", {})
    for t in to_post(now, ahead_h):
        img = DIR / f"{t:%Y-%m-%d_%H%M}.jpg"
        if not img.exists():
            continue
        try:
            with open(img, "rb") as f:
                res = check(requests.post(url, data={
                    "access_token": os.environ["FB_PAGE_TOKEN"],
                    "message": CAPTION.format(text=texts.get(img.stem, "आज की सीख")),
                    "published": "false", "scheduled_publish_time": str(int(t.timestamp()))},
                    files={"source": ("status.jpg", f, "image/jpeg")}, timeout=120))
        except Exception as exc:
            print(f"Status {t:%d %b %H:%M} not scheduled: {exc}")
            continue
        st.setdefault("posted", []).append(t.isoformat())
        st["posted"] = st["posted"][-100:]
        print(f"Status poster {t:%a %d %b %H:%M} IST scheduled on Page: {res.get('id')}")
        STATE.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    fill(datetime.now(timezone.utc), 48)
