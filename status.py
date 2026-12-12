"""WhatsApp Status posters: a fresh 1080x1920 life-lesson poster for every
4 hours (06, 10, 14, 18, 22, 02 IST), made ahead of time and saved in
share/status/ named by the time to use them, e.g. 2026-12-12_1400.jpg.

WhatsApp can't be posted to automatically (their rules), so open the repo in
the GitHub app on your phone > share/status > pick the time > download > set
as Status. Old posters are removed automatically.
"""
import json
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


def missing(now, ahead_h):
    return [t for t in due(now, ahead_h) if not (DIR / f"{t:%Y-%m-%d_%H%M}.jpg").exists()]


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
    st = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {"next": 0}
    items = pool()
    made = 0
    for t in missing(now, ahead_h):
        for _ in range(len(items)):
            card = items[st["next"] % len(items)]
            st["next"] += 1
            if not any(w in " ".join(str(v) for v in card.values()) for w in HINDI_BLOCKED):
                break
        tmp = DIR / f"{t:%Y-%m-%d_%H%M}.png"
        poster.make_poster(card, st["next"], tmp, ph=1920)
        Image.open(tmp).convert("RGB").save(tmp.with_suffix(".jpg"), quality=82)
        tmp.unlink()
        made += 1
    STATE.write_text(json.dumps(st, indent=2), encoding="utf-8")
    print(f"WhatsApp status posters: made {made}, ready up to {ahead_h:.0f} h ahead in share/status/")


if __name__ == "__main__":
    fill(datetime.now(timezone.utc), 48)
