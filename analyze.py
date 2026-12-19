"""Daily analyser: pull Reel insights, score posts, learn what works.

Runs free on GitHub Actions (inside schedule-ahead.yml, twice a day), no Claude needed.

Score weights favour growth from NON-followers:
    follows gained x5, non-follower reach x3 (per 100), shares x4,
    comments x2, reactions x1, total reach x1 (per 100), avg watch secs / 5

Learning (learning.json) keeps per-option averages for category and hook.
growth.py then picks them with a UCB bandit (mostly the winners, sometimes an
untried or rarely used option, so it keeps exploring). Style and posting slot
are reported with a recommendation. Report: reports/latest.md.

Needs the Page token to include the read_insights permission for full
metrics; without it only comments and reactions are counted.
"""
import json
import math
import os
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
STATE = ROOT / "state.json"
LEARN = ROOT / "learning.json"
REPORT = ROOT / "reports" / "latest.md"
V = os.environ.get("FB_API_VERSION", "v26.0")
METRICS = ["post_impressions_unique", "blue_reels_play_count", "post_video_followers", "post_video_social_actions",
           "post_video_avg_time_watched", "fb_reels_total_plays", "post_video_view_time"]
DIMS = ["category", "hook", "style", "slot"]


def gget(path, **params):
    params["access_token"] = os.environ["FB_PAGE_TOKEN"]
    r = requests.get(f"https://graph.facebook.com/{V}/{path}", params=params, timeout=60)
    data = r.json()
    if "error" in data:
        raise RuntimeError(data["error"].get("message", "API error"))
    return data


def _val(v):
    if isinstance(v, dict):
        return v
    return v or 0


def fetch(video_id):
    m, notes = {}, []
    for metric in METRICS:  # one by one, so one unsupported metric doesn't hide the rest
        try:
            data = gget(f"{video_id}/video_insights", metric=metric)
            for item in data.get("data", []):
                vals = item.get("values") or [{}]
                m[item["name"]] = _val(vals[-1].get("value"))
        except Exception as exc:
            notes.append(f"{metric}: {exc}")
    try:  # people who already like the Page (to estimate non-follower reach)
        data = gget(f"{video_id}/video_insights", metric="total_video_impressions_fan_unique")
        for item in data.get("data", []):
            m["fan_reach"] = _val((item.get("values") or [{}])[-1].get("value"))
    except Exception:
        pass
    try:  # always works with pages_read_engagement
        data = gget(video_id, fields="comments.summary(true).limit(0),likes.summary(true).limit(0)")
        m["comments_total"] = data.get("comments", {}).get("summary", {}).get("total_count", 0)
        m["reactions_total"] = data.get("likes", {}).get("summary", {}).get("total_count", 0)
    except Exception as exc:
        notes.append(f"basic: {exc}")
    return m, notes


def score(m):
    social = m.get("post_video_social_actions") or {}
    if not isinstance(social, dict):
        social = {}
    # Reach if Meta returns it, else unique-ish plays as the closest stand-in.
    reach = float(m.get("post_impressions_unique") or m.get("blue_reels_play_count")
                  or m.get("fb_reels_total_plays") or 0)
    fans = float(m.get("fan_reach") or 0)
    nonfollow = max(reach - fans, 0)
    shares = float(social.get("SHARE", social.get("share", 0)) or 0)
    comments = float(social.get("COMMENT", social.get("comment", m.get("comments_total", 0))) or 0)
    reactions = float(m.get("reactions_total") or 0)
    follows = float(m.get("post_video_followers") or 0)
    watch = float(m.get("post_video_avg_time_watched") or 0) / 1000  # ms -> s
    return round(5 * follows + 3 * nonfollow / 100 + 4 * shares + 2 * comments + reactions
                 + reach / 100 + watch / 5, 2), {"reach": reach, "nonfollower_reach": nonfollow,
                                                  "follows": follows, "shares": shares,
                                                  "comments": comments, "reactions": reactions,
                                                  "avg_watch_s": round(watch, 1)}


def summarise(posts):
    stats = {d: defaultdict(lambda: [0, 0.0]) for d in DIMS}
    for p in posts.values():
        for d in DIMS:
            if p.get(d):
                s = stats[d][p[d]]
                s[0] += 1
                s[1] += p["score"]
    return {d: {k: {"n": n, "avg": round(t / n, 2)} for k, (n, t) in v.items()} for d, v in stats.items()}


def ucb_pick(options, stats, explore=1.0):
    """Highest average + exploration bonus. Untried options first."""
    import random
    untried = [o for o in options if not stats.get(o, {}).get("n")]
    if untried:
        return random.choice(untried)
    total = sum(stats.get(o, {}).get("n", 0) for o in options) or 1
    best_avg = max([s["avg"] for s in stats.values()] or [1]) or 1

    def val(o):
        s = stats.get(o)
        if not s or s["n"] == 0:
            return float("inf")
        return s["avg"] / best_avg + explore * math.sqrt(2 * math.log(total + 1) / s["n"])
    return max(options, key=val)


def score_cards(learn, now, notes_all):
    """Photo cards (truth / rule / explainer): score each one 12h+ after it went
    live, so poster.py can post more of the type that works best."""
    f = ROOT / "poster_state.json"
    if not f.exists():
        return
    cards = learn.setdefault("cards", {})
    for h in json.loads(f.read_text(encoding="utf-8")).get("history", []):
        if not h.get("id"):
            continue
        age = now - datetime.fromisoformat(h["at"])
        if age < timedelta(hours=12) or age > timedelta(days=30):
            continue
        m = {}
        try:
            d = gget(h["id"], fields="comments.summary(true).limit(0),likes.summary(true).limit(0)")
            m["comments"] = d.get("comments", {}).get("summary", {}).get("total_count", 0)
            m["reactions"] = d.get("likes", {}).get("summary", {}).get("total_count", 0)
        except Exception as exc:
            notes_all.add(f"card {h['id']}: {str(exc)[:80]}")
            continue
        try:  # shares + reach live on the feed post, if we know it
            d = gget(h["id"], fields="page_story_id")
            sid = d.get("page_story_id")
            if sid:
                m["shares"] = gget(sid, fields="shares").get("shares", {}).get("count", 0)
                ins = gget(f"{sid}/insights", metric="post_impressions_unique")
                for item in ins.get("data", []):
                    m["reach"] = _val((item.get("values") or [{}])[-1].get("value"))
        except Exception:
            pass
        sc = round(4 * float(m.get("shares", 0)) + 2 * float(m.get("comments", 0))
                   + float(m.get("reactions", 0)) + float(m.get("reach", 0)) / 100, 2)
        cards[h["id"]] = {"kind": h["kind"], "at": h["at"], "score": sc, **m}
    stats = defaultdict(lambda: [0, 0.0])
    for c in cards.values():
        stats[c["kind"]][0] += 1
        stats[c["kind"]][1] += c["score"]
    learn["card_stats"] = {k: {"n": n, "avg": round(t / n, 2)} for k, (n, t) in stats.items()}


def main():
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {"posted": []}
    learn = json.loads(LEARN.read_text(encoding="utf-8")) if LEARN.exists() else {"posts": {}}
    now = datetime.now(timezone.utc)
    notes_all = set()
    for rec in state["posted"]:
        vid = rec.get("reel_id")
        if not vid or not rec.get("published", True):
            continue
        age = now - datetime.fromisoformat(rec["at"])
        min_age = timedelta(hours=float(os.environ.get("MIN_AGE_HOURS", "12")))
        if age < min_age or age > timedelta(days=30):
            continue
        m, notes = fetch(vid)
        notes_all.update(n.split(":")[0] + ": " + n.split(":", 1)[1][:90] for n in notes)
        sc, parts = score(m)
        import growth  # fill in older records that lack these fields
        when = datetime.fromisoformat(rec["at"]).astimezone(growth.IST)
        dims = {"category": rec.get("category") or growth.category({"id": rec["id"]}),
                "hook": rec.get("hook"), "style": rec.get("style"),
                "slot": rec.get("slot") or growth.slot(when)}
        learn["posts"][vid] = {"id": rec["id"], "at": rec["at"], "score": sc, **parts, **dims}
    learn["stats"] = summarise(learn["posts"])
    score_cards(learn, now, notes_all)
    try:  # total Page followers, tracked over time (the goal is measured in this)
        page = gget(os.environ.get("FB_PAGE_ID") or "me", fields="followers_count,fan_count")
        n = page.get("followers_count") or page.get("fan_count")
        if n is not None:
            learn["followers"] = int(n)
            hist = learn.setdefault("followers_history", {})
            hist[now.date().isoformat()] = int(n)
    except Exception as exc:
        notes_all.add(f"followers: {str(exc)[:90]}")
    try:  # how many different people saw anything from the Page, per day
        since = int((now - timedelta(days=8)).timestamp())
        for metric, key in (("page_total_media_view_unique", "daily_unique_viewers"),
                            ("page_daily_follows_unique", "daily_new_follows")):
            data = gget(f"{os.environ.get('FB_PAGE_ID') or 'me'}/insights", metric=metric, period="day", since=since)
            vals = (data.get("data") or [{}])[0].get("values", [])
            hist = learn.setdefault(key, {})
            for v in vals:
                hist[v["end_time"][:10]] = v.get("value", 0)
            learn[key] = dict(sorted(hist.items())[-30:])
    except Exception as exc:
        notes_all.add(f"page reach: {str(exc)[:90]}")
    try:  # Instagram + YouTube followers / views (platform_stats.py)
        import platform_stats
        notes_all.update(platform_stats.collect(learn, now))
    except Exception as exc:
        notes_all.add(f"platform stats: {str(exc)[:90]}")
    learn["updated"] = now.isoformat()
    learn["warnings"] = sorted(notes_all)
    LEARN.write_text(json.dumps(learn, ensure_ascii=False, indent=2), encoding="utf-8")
    write_report(learn)
    print(REPORT.read_text(encoding="utf-8"))


def write_report(learn):
    REPORT.parent.mkdir(exist_ok=True)
    posts = sorted(learn["posts"].values(), key=lambda p: -p["score"])
    out = [f"# Growth report — {learn['updated'][:10]}", ""]
    fb_warn = [w for w in learn.get("warnings", []) if not w.startswith(("instagram", "youtube"))]
    if any("read_insights" in w or "permission" in w.lower() for w in fb_warn):
        out += ["> ⚠️ Full insights need the **read_insights** permission on the Page token. "
                "Only comments and reactions were counted.", ""]
    tot = lambda k: int(sum(p.get(k, 0) for p in posts))
    if "followers" in learn:
        hist = sorted(learn.get("followers_history", {}).items())
        week_ago = [v for d, v in hist if d <= (datetime.fromisoformat(learn["updated"]) - timedelta(days=7)).date().isoformat()]
        change = f" ({learn['followers'] - week_ago[-1]:+d} in 7 days)" if week_ago else ""
        out += [f"**Facebook Page followers: {learn['followers']}**{change}", ""]
    if learn.get("daily_unique_viewers"):
        last7 = sorted(learn["daily_unique_viewers"].items())[-7:]
        fol = learn.get("daily_new_follows", {})
        out += ["**Different people who saw the Page each day** (the number that must grow first):", "",
                " · ".join(f"{d[5:]}: {v} seen, +{fol.get(d, 0)} follows" for d, v in last7), ""]
    try:
        import platform_stats
        out += platform_stats.report_lines(learn)
    except Exception:
        pass
    ig_yt = [w for w in learn.get("warnings", []) if w.startswith(("instagram", "youtube"))]
    if ig_yt:
        out += ["> Instagram / YouTube notes: " + " · ".join(ig_yt[:4]), ""]
    out += ["## Facebook posts", "", f"Posts scored: {len(posts)} · reach {tot('reach')} · non-follower reach "
            f"{tot('nonfollower_reach')} · follows gained {tot('follows')} · shares {tot('shares')}", ""]
    out += ["## Top posts", "", "| Score | Topic | Reach | Non-followers | Follows | Shares |", "|---|---|---|---|---|---|"]
    for p in posts[:5]:
        out.append(f"| {p['score']} | {p['id']} | {int(p['reach'])} | {int(p['nonfollower_reach'])} | "
                   f"{int(p['follows'])} | {int(p['shares'])} |")
    out.append("")
    for d in DIMS:
        st = learn["stats"].get(d, {})
        if not st:
            continue
        ranked = sorted(st.items(), key=lambda kv: -kv[1]["avg"])
        out += [f"## By {d}", ""] + [f"- {k}: avg {v['avg']} over {v['n']} posts" for k, v in ranked] + [""]
    if learn.get("card_stats"):
        out += ["## Photo cards by type", ""] + [f"- {k}: avg {v['avg']} over {v['n']} posts"
                                                 for k, v in sorted(learn["card_stats"].items(),
                                                                    key=lambda kv: -kv[1]["avg"])] + [""]
    out += ["## What the pipeline does with this", "",
            "- Picks the next topic **category** and **hook** mostly from the best-scoring ones,",
            "  while still trying less-used ones now and then (bandit with exploration).",
            "- Picks the video look (real-footage story vs cartoon) and the photo card type",
            "  (life truth / if-then rule / science explainer) the same way.",
            "- Style and time slot results are shown above; change the repo variables",
            "  `STYLE` / `STORY_STYLE` if one clearly wins."]
    REPORT.write_text("\n".join(out) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
