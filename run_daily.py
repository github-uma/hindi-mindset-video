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
from post_facebook import publish, post_reel, post_story
from make_video import story_version
import growth

STATE = ROOT / "state.json"


def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {"posted": []}


def next_topic(topics, state):
    """First unposted topic in today's weekday theme (see growth.py)."""
    done = {p["id"] for p in state["posted"] if p.get("published", True)}
    left = [t for t in topics if t["id"] not in done]
    if not left:
        state["posted"] = []  # all used: start a new cycle
        left = topics
    return growth.pick_topic(left)


def main():
    load_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--unpublished", action="store_true")
    a = ap.parse_args()

    topics, state = load_topics(), load_state()
    # Don't flood the Page: the scheduled run skips if a public post went out
    # in the last 4 hours (e.g. after a manual post the same evening).
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule" and not a.dry_run:
        public = [p for p in state["posted"] if p.get("published", True)]
        if public:
            last = datetime.fromisoformat(public[-1]["at"])
            if (datetime.now(timezone.utc) - last).total_seconds() < 4 * 3600:
                print(f"Skipping: last public post was at {last.isoformat()}")
                return
    forced = os.environ.get("TOPIC")
    topic = next((t for t in topics if t["id"] == forced), None) if forced else None
    topic = topic or next_topic(topics, state)
    # Growth plan: rotate hooks, number each series, story style on story slots.
    counts = state.setdefault("counts", {})
    cat = growth.category(topic)
    topic = dict(growth.with_hook(topic, counts.get("hook", 0)),
                 _series=growth.series_title(topic, counts.get(cat, 0) + 1))
    if os.environ.get("GITHUB_EVENT_NAME") == "schedule" and os.environ.get("MIX", "on") != "off":
        # Real footage in the afternoon, cartoon in the evening (set MIX=off to stop).
        os.environ["STYLE"], os.environ["BACKGROUND"] = growth.mix_for()
    else:
        os.environ["STYLE"] = growth.style_for()
    print(f"Topic: {topic['id']} | {topic['title']} | {topic['_series']} | "
          f"hook: {topic['_hook']} | style: {os.environ['STYLE']}")
    mp4 = make_video(topic, ROOT / "output",
                     os.environ.get("TTS_ENGINE", "edge"),
                     os.environ.get("TTS_VOICE", "hi-IN-MadhurNeural"))
    print(f"Video: {mp4}")
    if a.dry_run:
        return
    desc = build_description(topic)
    record = {"id": topic["id"], "at": datetime.now(timezone.utc).isoformat(),
              "category": cat, "hook": topic.get("_hook_kind") or topic["_hook"], "style": os.environ.get("STYLE", "slides"),
              "slot": growth.slot(),
              "published": not a.unpublished}
    if a.unpublished:
        # Reels have no hidden mode, so tests use a hidden normal video post.
        record["video_id"] = publish(str(mp4), topic["title"], desc, published=False).get("id")
    else:
        formats = os.environ.get("FB_FORMATS", "reel,story").split(",")
        if "reel" in formats:
            r = post_reel(str(mp4), desc)
            record["reel_id"] = r.get("video_id")
            if record["reel_id"]:
                from post_facebook import mark_ai
                record["ai_label"] = mark_ai(record["reel_id"])
            print(f"Reel posted: {r}")
        if "video" in formats:
            record["video_id"] = publish(str(mp4), topic["title"], desc).get("id")
        if "story" in formats:
            try:
                story_mp4 = story_version(mp4)
                if story_mp4:
                    st = post_story(str(story_mp4))
                    record["story_id"] = st.get("post_id")
                    print(f"Story posted: {st}")
            except Exception as exc:  # a failed story shouldn't undo the reel
                print(f"Story failed: {exc}")
    print(f"Posted: {record}")
    if record["published"]:
        counts["hook"] = counts.get("hook", 0) + 1
        counts[cat] = counts.get(cat, 0) + 1
        link = f"https://www.facebook.com/reel/{record['reel_id']}" if record.get("reel_id") else ""
        import share
        share.write_share_files(topic["title"], link)
        print((ROOT / "share" / "latest.txt").read_text(encoding="utf-8"))
    state["posted"].append(record)
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
