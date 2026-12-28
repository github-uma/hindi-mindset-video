"""Tonight's part of each story serial, also as a Facebook and an Instagram Story
(user ask, Dec 27 2026).

Runs in the copy job (instagram.yml), because Stories can't be scheduled: a few
minutes after a part goes live as a Reel, the same video is downloaded and posted
to Stories. Only serials with "stories": true in content/serials.json.

Instagram refuses Story videos over about 30 s, so it gets two halves that play
one after the other, cut in the quietest moment near the middle.

    python serial_stories.py --due       # list what is due, post nothing (exit 1 = nothing)
    python serial_stories.py             # post
    python serial_stories.py --next      # when to look again (unix time), or nothing

The copy job passes --next to story-timer.yml, which starts the copy job again right
after the next part goes live. GitHub's own timers often run hours late.

SERIAL_STORY=off turns it off. serial_story_state.json remembers what went out.
"""
import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
from array import array
from datetime import datetime, timedelta, timezone
from pathlib import Path

import serial

ROOT = Path(__file__).resolve().parent
STATE = ROOT / "serial_story_state.json"
FRESH = timedelta(hours=20)  # an older part is not put in Stories any more
PART_MAX = 29.5
APPS = ("fb", "ig")
TRIES = 4
LOOK_AHEAD = timedelta(minutes=80)  # how long story-timer.yml may wait


def _read(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def _save(st):
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def due(posted, st, now):
    """[(record, [apps that still need it])], oldest first."""
    if "off" in (os.environ.get("SERIAL_STORY"), os.environ.get("SERIAL")):
        return []
    on = {s["id"] for s in serial.serials() if s.get("stories")}
    out = []
    for p in posted:
        if p.get("serial") not in on or not p.get("reel_id") or not p.get("slot_time"):
            continue
        if not now - FRESH <= datetime.fromisoformat(p["slot_time"]) <= now:
            continue
        rec = st.get(p["id"], {})
        apps = [a for a in APPS if not rec.get(a, {}).get("done") and rec.get(a, {}).get("tries", 0) < TRIES]
        if apps:
            out.append((p, apps))
    return sorted(out, key=lambda x: x[0]["slot_time"])


def next_look(posted, st, now):
    """When the copy job should run again for a story part: soon if tonight's part is
    not out yet, else just after the next part goes live. None = nothing near."""
    late = [p for p, _ in due(posted, st, now)
            if datetime.fromisoformat(p["slot_time"]) > now - timedelta(minutes=40)]
    if late:
        return now + timedelta(minutes=5)
    live = [datetime.fromisoformat(p["slot_time"]) + timedelta(minutes=3) for p in posted
            if p.get("serial") and p.get("reel_id") and p.get("slot_time")]
    return min((t for t in live if now < t <= now + LOOK_AHEAD), default=None)


def _seconds(mp4):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                 str(mp4)], check=True, capture_output=True, text=True).stdout)


def cuts(mp4):
    """Where to cut: pieces of at most PART_MAX, each cut in the quietest moment allowed."""
    total = _seconds(mp4)
    n = math.ceil(total / PART_MAX)
    if n < 2:
        return [0.0, total]
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(mp4), "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                         check=True, capture_output=True).stdout
    x = array("h", raw[: len(raw) // 2 * 2])
    step = 800  # 0.1 s
    loud = [sum(abs(v) for v in x[i:i + step]) for i in range(0, len(x) - step, step)]
    out = [0.0]
    for k in range(1, n):
        lo = max(total - (n - k) * PART_MAX, out[-1] + 1)  # what is left must still fit
        hi = min(out[-1] + PART_MAX, total - 1)
        spots = [i for i in range(len(loud)) if lo <= i / 10 + .05 <= hi] or [int((lo + hi) * 5)]
        out.append(min(spots, key=lambda i: loud[i]) / 10 + .05)
    return out + [total]


def pieces(mp4):
    marks = cuts(mp4)
    out = []
    for i, (a, b) in enumerate(zip(marks, marks[1:]), 1):
        f = Path(mp4).with_name(f"{Path(mp4).stem}_p{i}.mp4")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{a:.3f}", "-i", str(mp4), "-t", f"{b - a:.3f}",
                        "-vf", "scale=1080:1920,fps=30,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
                        "-b:v", "4500k", "-maxrate", "4500k", "-bufsize", "9000k", "-c:a", "aac", "-b:a", "128k",
                        "-ar", "48000", "-ac", "2", "-movflags", "+faststart", str(f)], check=True)
        out.append(f)
    return out


def download(fid, folder):
    """The published Reel's own video, or None while Facebook hasn't published it."""
    import instagram
    import requests
    hit = instagram.media_for("reel", fid)
    if not hit:
        return None
    f = Path(folder) / "part.mp4"
    with requests.get(hit[0], stream=True, timeout=300) as r:
        r.raise_for_status()
        with open(f, "wb") as out:
            for chunk in r.iter_content(1 << 20):
                out.write(chunk)
    return f


def post_fb(mp4, rec, save):
    from post_facebook import post_story
    rec["id"] = post_story(str(mp4)).get("post_id")


def post_ig(mp4, rec, save):
    """Both halves are uploaded first and published last, so a failed upload never
    leaves half a part in Stories; a half that is out is not posted again."""
    import instagram
    import requests
    ig, ready = instagram.ig_user_id(), []
    out = rec.setdefault("ids", [])
    for f in pieces(mp4)[len(out):]:
        c = instagram._post(f"{ig}/media", media_type="STORIES", upload_type="resumable")
        with open(f, "rb") as data:
            up = requests.post(c.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{instagram.V}/{c['id']}",
                               headers={"Authorization": f"OAuth {os.environ['FB_PAGE_TOKEN']}", "offset": "0",
                                        "file_size": str(f.stat().st_size)}, data=data, timeout=600)
        if not up.ok:
            raise RuntimeError(f"upload {up.status_code} {up.text[:200]}")
        instagram._wait_ready(c["id"], "reel")
        ready.append(c["id"])
    for cid in ready:
        out.append(instagram._post(f"{ig}/media_publish", creation_id=cid)["id"])
        save()


POST = {"fb": post_fb, "ig": post_ig}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--due", action="store_true")
    ap.add_argument("--next", action="store_true")
    a = ap.parse_args()
    st, now = _read(STATE, {}), datetime.now(timezone.utc)
    posted = _read(ROOT / "state.json", {}).get("posted", [])
    if a.next:
        t = next_look(posted, st, now)
        return print(int(t.timestamp())) if t else None
    todo = due(posted, st, now)
    print(f"Serial Stories: {[(p['id'], apps) for p, apps in todo]}")
    if a.due:
        sys.exit(0 if todo else 1)
    for p, apps in todo:
        with tempfile.TemporaryDirectory() as folder:
            try:
                mp4 = download(p["reel_id"], folder)
            except Exception as exc:
                print(f"::warning::{p['id']}: video not read, the next run tries again: {exc}")
                continue
            if not mp4:
                print(f"  {p['id']}: not live on Facebook yet, later")
                continue
            for app in apps:
                rec = st.setdefault(p["id"], {}).setdefault(app, {})
                try:
                    POST[app](mp4, rec, lambda: _save(st))
                    rec["done"] = True
                    print(f"  {p['id']}: {app} Story posted")
                except Exception as exc:  # one app failing must not stop the other
                    rec["tries"] = rec.get("tries", 0) + 1
                    print(f"::warning::{p['id']}: {app} Story failed (try {rec['tries']}): {exc}")
                _save(st)


if __name__ == "__main__":
    main()
