"""Daily job: pick the next unposted topic, render the MP4, post it to the Page.

    python run_daily.py              # make + post
    python run_daily.py --dry-run    # make only, do not post
    python run_daily.py --unpublished  # post hidden (test)

Progress is kept in state.json so each topic is posted once. When every topic
has been posted, it starts over from the first.
"""
import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from make_video import ROOT, load_env, load_topics, make_video, build_description
from post_facebook import publish

STATE = ROOT / "state.json"


def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {"posted": []}


def next_topic(topics, state):
    done = {p["id"] for p in state["posted"] if p.get("published", True)}
    for t in topics:
        if t["id"] not in done:
            return t
    state["posted"] = []  # all used: start a new cycle
    return topics[0]


def main():
    load_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--unpublished", action="store_true")
    a = ap.parse_args()

    topics, state = load_topics(), load_state()
    # Don't flood the Page: the scheduled run skips if a public post went out
    # in the last 6 hours (e.g. after a manual post the same evening).
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule" and not a.dry_run:
        public = [p for p in state["posted"] if p.get("published", True)]
        if public:
            last = datetime.fromisoformat(public[-1]["at"])
            if (datetime.now(timezone.utc) - last).total_seconds() < 6 * 3600:
                print(f"Skipping: last public post was at {last.isoformat()}")
                return
    forced = os.environ.get("TOPIC")
    topic = next((t for t in topics if t["id"] == forced), None) if forced else None
    topic = topic or next_topic(topics, state)
    print(f"Topic: {topic['id']} | {topic['title']}")
    mp4 = make_video(topic, ROOT / "output",
                     os.environ.get("TTS_ENGINE", "edge"),
                     os.environ.get("TTS_VOICE", "hi-IN-MadhurNeural"))
    print(f"Video: {mp4}")
    if a.dry_run:
        return
    result = publish(str(mp4), topic["title"], build_description(topic), published=not a.unpublished)
    print(f"Posted: {result}")
    state["posted"].append({"id": topic["id"], "video_id": result.get("id"),
                            "at": datetime.now(timezone.utc).isoformat(),
                            "published": not a.unpublished})
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
