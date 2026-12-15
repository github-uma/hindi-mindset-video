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




def post_bhajan():
    """Post the reviewed bhakti sample (samples/bhajan) right now on Facebook,
    Instagram and YouTube, and record it so the daily cycle doesn't repeat it."""
    import time
    import bhajan
    import instagram
    import youtube
    load_env()
    state_f = ROOT / "state.json"
    state = json.loads(state_f.read_text(encoding="utf-8"))
    fb = sorted((ROOT / "samples" / "bhajan").glob("*_fb.mp4"))[0]
    bid = fb.stem[:-3]
    b = next(x for x in bhajan.load() if x["id"] == bid)
    r = post_reel(str(fb), bhajan.caption(b))
    vid = r.get("video_id")
    print(f"Facebook reel: https://www.facebook.com/reel/{vid}", flush=True)
    if vid:
        mark_ai(vid)
    now = datetime.now(timezone.utc)
    rec = {"id": bhajan.record_id(b), "at": now.isoformat(), "published": True, "reel_id": vid,
           "style": "bhajan", "category": "bhakti", "hook": "bhajan",
           "slot": growth.slot(now.astimezone(growth.IST)), "manual": True}
    try:
        ig = instagram.ig_user_id()
        for _ in range(20):  # Facebook needs a moment before the video source is ready
            if instagram.media_for("reel", vid):
                break
            time.sleep(30)
        rec["ig_id"] = instagram.post_one(ig, "reel", vid)
        st = instagram.load_state()
        st.setdefault("done", {})[vid] = rec["ig_id"]
        instagram.STATE.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Instagram media {rec['ig_id']}", flush=True)
    except Exception as exc:
        print(f"Instagram failed: {exc}", flush=True)
    try:
        yt = fb.with_name(bid + "_yt.mp4")
        meta = youtube.metadata(rec["id"], "")
        meta["snippet"].update(title=bhajan.yt_title(b), description=bhajan.yt_description(b)[:4900],
                               tags=[t.lstrip("#") for t in bhajan.TAGS] + ["bhakti", "bhajan", "Shorts"],
                               categoryId="10")
        meta["status"]["privacyStatus"] = "public"
        rec["yt_id"], priv = youtube.upload(youtube.access_token(), yt, meta)
        print(f"YouTube Short: https://youtube.com/shorts/{rec['yt_id']} ({priv})", flush=True)
    except Exception as exc:
        print(f"YouTube failed: {exc}", flush=True)
    state["posted"].append(rec)
    state_f.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    import sys
    post_bhajan() if "bhajan" in sys.argv[1:] else main()
