"""Daily Story: one strong moral / true-life story as a Facebook Page Story
and an Instagram Story (vertical, under 60 s).

Stories come from content/stories.json (30 hand-written stories: hook, twist,
lesson). story_state.json remembers which ones went out; when all are used it
starts again. Stories can't be scheduled on Facebook or Instagram, so this
runs at the time the Story should go live (stories.yml).

    python story_daily.py              # make + post to FB and IG Stories
    python story_daily.py --dry-run    # make only, save to output/
    STORY_ID=kahani-elephant-rope python story_daily.py --dry-run

STORY_POST=off stops posting. STORY_APPS=fb,ig picks the apps.

Stories only reach people who already follow, so the same video is also
posted as a Facebook Reel and an Instagram Reel, and a cut with a Subscribe
ending as a YouTube Short, which strangers can find. STORY_REELS=off turns
that off; STORY_REEL_APPS picks the apps (default fb,ig,yt).
"""
import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

from make_video import ROOT, load_env, make_video, story_version

STATE = ROOT / "story_state.json"
STORIES = ROOT / "content" / "stories.json"
# Facebook and Instagram share one video; YouTube gets its own ending.
OUTRO = "कहानी अच्छी लगी तो लाइक और फ़ॉलो कीजिए, बेल आइकन वाला नोटिफ़िकेशन ऑन कीजिए, रोज़ एक नई कहानी आएगी।"
YT_OUTRO = "कहानी अच्छी लगी तो लाइक और सब्सक्राइब कीजिए, बेल आइकन दबाकर नोटिफ़िकेशन ऑन कीजिए, रोज़ एक नई कहानी आएगी।"


def load(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def pick(stories, state):
    forced = os.environ.get("STORY_ID")
    if forced:
        return next(s for s in stories if s["id"] == forced)
    done = {p["id"] for p in state["posted"]}
    left = [s for s in stories if s["id"] not in done]
    if not left:  # all told: start a new round, oldest first
        state["round"] = state.get("round", 1) + 1
        state["posted"] = []
        left = stories
    return left[0]


def post_fb(mp4):
    from post_facebook import post_story
    return post_story(str(mp4)).get("post_id")


def post_ig(mp4):
    """Instagram Story from a local file (resumable upload)."""
    import instagram
    ig = instagram.ig_user_id()
    c = instagram._post(f"{ig}/media", media_type="STORIES", upload_type="resumable")
    size = Path(mp4).stat().st_size
    with open(mp4, "rb") as f:
        up = requests.post(c.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{instagram.V}/{c['id']}",
                           headers={"Authorization": f"OAuth {os.environ['FB_PAGE_TOKEN']}",
                                    "offset": "0", "file_size": str(size)}, data=f, timeout=600)
    if not up.ok:
        raise RuntimeError(f"Instagram upload failed: {up.status_code} {up.text[:200]}")
    instagram._wait_ready(c["id"], "reel")
    return instagram._post(f"{ig}/media_publish", creation_id=c["id"])["id"]


def post_reels(story, mp4, record):
    """Same video as public Reels, so non-followers can see it too."""
    from make_video import build_description
    import safety
    desc = build_description(story)
    if not safety.is_clean(desc):
        print(f"Reel caption failed the family-safe check: {safety.problems(desc)}")
        return
    apps = os.environ.get("STORY_REEL_APPS", "fb,ig,yt").split(",")
    if "fb" in apps:
        try:
            from post_facebook import post_reel, mark_ai
            r = post_reel(str(mp4), desc)
            record["fb_reel_id"] = r.get("video_id")
            print(f"fb Reel posted: {record['fb_reel_id']}")
            if record["fb_reel_id"]:
                mark_ai(record["fb_reel_id"])
        except Exception as exc:
            print(f"fb Reel failed: {exc}")
    if "ig" in apps:
        for attempt in range(2):  # Instagram sometimes refuses an upload, then takes it
            try:
                record["ig_reel_id"] = _ig_reel(mp4, desc)
                print(f"ig Reel posted: {record['ig_reel_id']}")
                break
            except Exception as exc:
                print(f"ig Reel failed (try {attempt + 1}): {exc}")
                time.sleep(20)


def _ig_reel(mp4, desc):
    import instagram
    import rules
    ig = instagram.ig_user_id()
    caption = rules.finalize(instagram.ig_caption(desc), "instagram")
    done = instagram.already_on_ig(ig, caption)  # a first try that went through after all
    if done:
        return done
    c = instagram._post(f"{ig}/media", media_type="REELS", upload_type="resumable",
                        caption=caption, share_to_feed="true")
    with open(mp4, "rb") as f:
        up = requests.post(c.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{instagram.V}/{c['id']}",
                           headers={"Authorization": f"OAuth {os.environ['FB_PAGE_TOKEN']}",
                                    "offset": "0", "file_size": str(Path(mp4).stat().st_size)},
                           data=f, timeout=600)
    if not up.ok:
        raise RuntimeError(f"upload {up.status_code} {up.text[:200]}")
    instagram._wait_ready(c["id"], "reel")
    return instagram._post(f"{ig}/media_publish", creation_id=c["id"])["id"]


def post_short(story, record):
    """The story again with the YouTube ending (subscribe + bell), as a Short."""
    import re
    from make_video import build_description
    if "yt" in os.environ.get("STORY_REEL_APPS", "fb,ig,yt").split(","):
        try:
            import youtube
            if youtube.enabled():
                mp4 = story_version(make_video(dict(story, outro=YT_OUTRO), ROOT / "output" / "yt",
                                               os.environ.get("TTS_ENGINE", "edge"),
                                               os.environ.get("TTS_VOICE", "hi-IN-MadhurNeural")))
                desc = build_description(story)
                meta = youtube.metadata(story["id"], desc)
                meta["snippet"]["title"] = re.sub(r"[<>]", "", story["title"])[:90].rstrip() + " #Shorts"
                youtube.trendify(meta, {"id": story["id"], "group": "kahani"})
                record["yt_id"], _ = youtube.upload(youtube.access_token(), Path(mp4), meta)
                print(f"YouTube Short posted: {record['yt_id']}")
        except Exception as exc:
            print(f"YouTube Short failed: {exc}")


def main():
    load_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    import growth
    now = datetime.now(timezone.utc)
    if (growth.in_focus(now) or growth.is_lean(now)) and not a.dry_run and not os.environ.get("STORY_ID"):
        return print("Paused: business-and-money test or the lean plan (growth.py)")
    stories, state = load(STORIES, []), load(STATE, {"posted": [], "round": 1})
    story = pick(stories, state)
    n = len(state["posted"]) + 1 + (state.get("round", 1) - 1) * len(stories)
    import hooks  # punchy first line before the story starts
    story = dict(hooks.apply(story, "kahani"), _series=f"सुनहरी कहानियाँ | भाग {n}",
                 outro=os.environ.get("STORY_OUTRO") or OUTRO)
    os.environ["STYLE"] = "story"
    os.environ.setdefault("BACKGROUND", "video")
    # Folk tales show animals and places, not one actor: match each line's
    # subject (elephant, monkey, well...) instead of preferring people clips.
    os.environ.setdefault("PEOPLE_FIRST", "off")
    os.environ.setdefault("SAME_CREATOR", "off")
    print(f"Story: {story['id']} | {story['title']} | भाग {n}")
    mp4 = make_video(story, ROOT / "output",
                     os.environ.get("TTS_ENGINE", "edge"),
                     os.environ.get("TTS_VOICE", "hi-IN-MadhurNeural"))
    mp4 = story_version(mp4)  # Stories: 60 s max
    print(f"Video: {mp4}")
    if a.dry_run or os.environ.get("STORY_POST", "on") == "off":
        return
    record = {"id": story["id"], "at": datetime.now(timezone.utc).isoformat()}
    apps = os.environ.get("STORY_APPS", "fb,ig").split(",")
    ok = False
    for app, fn in (("fb", post_fb), ("ig", post_ig)):
        if app not in apps:
            continue
        for attempt in range(2):
            try:
                record[f"{app}_id"] = fn(mp4)
                print(f"{app} Story posted: {record[f'{app}_id']}")
                ok = True
                break
            except Exception as exc:  # one app failing shouldn't stop the other
                print(f"{app} Story failed (try {attempt + 1}): {exc}")
                time.sleep(20)
    if os.environ.get("STORY_REELS", "on") != "off":
        post_reels(story, mp4, record)
        ok = ok or any(record.get(k) for k in ("fb_reel_id", "ig_reel_id"))
    if ok:
        state["posted"].append(record)
        STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    if os.environ.get("STORY_REELS", "on") != "off":  # last: it renders a second video
        post_short(story, record)
        if record.get("yt_id") and not ok:
            state["posted"].append(record)
            ok = True
    if ok:
        STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        raise SystemExit("No Story was posted")


if __name__ == "__main__":
    main()
