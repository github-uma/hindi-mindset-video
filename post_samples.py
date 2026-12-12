"""Post the reviewed sample Reels from the "samples" branch right now
(Reel + Page Story, AI label), and record them so the analyser tracks them."""
import json
from datetime import datetime, timezone
from pathlib import Path

import growth
from make_video import load_env, story_version
from post_facebook import mark_ai, post_reel, post_story

ROOT = Path(__file__).resolve().parent


def main():
    load_env()
    state_f = ROOT / "state.json"
    state = json.loads(state_f.read_text(encoding="utf-8"))
    for folder, style in (("reel_real_footage", "story"), ("reel_cartoon", "animation")):
        for mp4 in sorted((ROOT / "samples" / folder).glob("*.mp4")):
            desc = mp4.with_suffix(".txt").read_text(encoding="utf-8")
            r = post_reel(str(mp4), desc)
            vid = r.get("video_id")
            print(f"{mp4.stem}: reel {vid} https://www.facebook.com/reel/{vid}", flush=True)
            if vid:
                mark_ai(vid)
            story_id = None
            try:
                story_id = post_story(str(story_version(mp4))).get("post_id")
            except Exception as exc:
                print(f"  story skipped: {exc}")
            now = datetime.now(timezone.utc)
            state["posted"].append({"id": mp4.stem, "at": now.isoformat(), "published": True,
                                    "reel_id": vid, "story_id": story_id, "style": style,
                                    "category": growth.category({"id": mp4.stem}),
                                    "slot": growth.slot(now.astimezone(growth.IST)), "manual": True})
    state_f.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
