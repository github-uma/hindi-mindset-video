"""What is trending on YouTube Shorts in India, for each kind of video we make,
and how our own Shorts copy it.

Every few days (TREND_DAYS, default 3) this looks up the most-watched Hindi
Shorts of the last 14 days for each content group (psychology, money, business
strategy, kahani, bhakti, ...) with the free YouTube Data API (search.list and
videos.list cost 1 unit each, far inside the free daily quota). For every group
it works out:

  * score      - median views per day of the top Shorts (how hot the group is)
  * seconds    - typical length of those Shorts (ours are cut to about that)
  * keywords   - words the hit titles share (used to pick our next topic)
  * hashtags / tags - the ones used by at least 3 different channels
                  (copied into our YouTube title, description and tags)

It writes content/yt_trends.json (read by yt_short.py, youtube.py and
growth.py) and reports/yt_trends.md (for people to read).

Only words and tags pass that are family-safe and don't touch religion
communities, politics or a person/channel name, and a tag is only copied
when the topic of our video is the same group, so the text stays true.

    python yt_trends.py            # refresh if older than TREND_DAYS
    python yt_trends.py --force    # refresh now
"""
import argparse
import json
import os
import re
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "content" / "yt_trends.json"
REPORT = ROOT / "reports" / "yt_trends.md"
API = "https://www.googleapis.com/youtube/v3/"

# Our content group -> (name shown in the report, YouTube search used to find its trend)
GROUPS = {
    "psychology": ("मनोविज्ञान (Psychology facts)", "psychology facts hindi"),
    "habits": ("आदतें", "achhi aadatein motivation hindi"),
    "people": ("लोगों को समझें", "communication skills hindi"),
    "business": ("बिज़नेस माइंडसेट", "business mindset hindi"),
    "wellbeing": ("मज़बूत मन", "stress kaise kam kare hindi"),
    "visual": ("आँखों देखा सच", "optical illusion hindi"),
    "maths": ("गणित का जादू", "maths tricks hindi"),
    "science": ("विज्ञान", "science facts hindi"),
    "moral": ("सीख वाली कहानी", "moral story hindi"),
    "living": ("जीने का तरीका", "life lessons hindi"),
    "money": ("पैसे की समझ", "paise bachane ke tarike"),
    "strategy": ("बिज़नेस की रणनीति", "business case study hindi"),
    "kahani": ("कहानियाँ", "hindi kahani motivational"),
    "bhakti": ("भक्ति", "bhajan shorts"),
    "law": ("कानून की कहानी", "indian law case hindi"),
    "samaj": ("बदलता समाज", "bharat itihas facts hindi"),
}

STOP = set("""
the and for you your with this that from are was how why what who all new best top video videos
short shorts ytshorts youtubeshorts viral trending reels reel shortsfeed fyp foryou explore subscribe
hindi india indian facts fact tips part day
है हैं का की के को में से पर और भी यह वह ये वो एक तो ही था थी थे कि जो कर करें करे कैसे क्या क्यों
कभी नहीं ना आप अपने अपनी अपना हम हमें मैं तुम सब लिए बात बातें वाला वाली वाले होता होती होते
""".split())


def _safe(word):
    import safety
    w = word.lower()
    return (safety.is_clean(word) and not any(s in word for s in safety.SENSITIVE)
            and not any(s in w for s in ("modi", "rahul", "bjp", "congress", "hindu", "muslim",
                                         "islam", "pakistan", "caste", "politic", "gaali")))


def _tokens(text):
    return [w for w in re.findall(r"[\u0900-\u097Fa-zA-Z][\u0900-\u097Fa-zA-Z0-9']+", text.lower())
            if len(w) >= 3 and w not in STOP and not w.isdigit()]


def _seconds(iso):
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    h, mi, s = (int(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + s


def _get(token, path, **params):
    import requests
    r = requests.get(API + path, params=params, headers={"Authorization": f"Bearer {token}"}, timeout=60)
    data = r.json()
    if "error" in data:
        e = data["error"]
        raise RuntimeError(f"{e.get('code')} {e.get('message', 'API error')}"[:200])
    return data


def scan_group(token, query, now):
    after = (now - timedelta(days=14)).strftime("%Y-%m-%dT%H:%M:%SZ")
    found = _get(token, "search", part="id", type="video", q=query, videoDuration="short",
                 regionCode="IN", relevanceLanguage="hi", publishedAfter=after,
                 order="viewCount", safeSearch="strict", maxResults=30).get("items", [])
    ids = [i["id"]["videoId"] for i in found if i.get("id", {}).get("videoId")]
    if not ids:
        return []
    vids = []
    for v in _get(token, "videos", part="snippet,statistics,contentDetails", id=",".join(ids)).get("items", []):
        sec = _seconds(v["contentDetails"].get("duration"))
        if not 5 <= sec <= 180:  # Shorts only
            continue
        sn, st = v["snippet"], v.get("statistics", {})
        at = datetime.fromisoformat(sn["publishedAt"].replace("Z", "+00:00"))
        days = max((now - at).total_seconds() / 86400, 0.5)
        views = int(st.get("viewCount", 0))
        vids.append({"id": v["id"], "title": sn["title"], "channel": sn.get("channelTitle", ""),
                     "desc": sn.get("description", "")[:1500], "tags": sn.get("tags", [])[:30],
                     "seconds": sec, "views": views, "per_day": round(views / days),
                     "likes": int(st.get("likeCount", 0)), "comments": int(st.get("commentCount", 0))})
    return sorted(vids, key=lambda x: -x["per_day"])


def summarize(vids):
    """Score, typical length and the words/tags that several channels share."""
    top = vids[:20]
    if not top:
        return None
    chan_words = set(_tokens(" ".join(v["channel"] for v in top)))
    by = {"keywords": defaultdict(set), "hashtags": defaultdict(set), "tags": defaultdict(set)}
    weight = Counter()
    for v in top:
        for w in set(_tokens(v["title"])):
            by["keywords"][w].add(v["channel"])
            weight[w] += v["per_day"]
        for h in set(re.findall(r"#([\w\u0900-\u097F]+)", v["title"] + " " + v["desc"])):
            by["hashtags"][h.lower()].add(v["channel"])
        for t in set(x.strip().lower() for x in v["tags"]):
            if 2 < len(t) <= 30:
                by["tags"][t].add(v["channel"])

    def shared(kind, n, need=3):
        items = [(k, len(ch)) for k, ch in by[kind].items()
                 if len(ch) >= need and _safe(k) and k not in STOP
                 and not (set(_tokens(k)) & chan_words)]
        items.sort(key=lambda kv: (-kv[1], -weight.get(kv[0], 0)))
        return [k for k, _ in items[:n]]

    titles = [v["title"] for v in top]
    return {
        "score": int(statistics.median(v["per_day"] for v in top)),
        "seconds": int(statistics.median(v["seconds"] for v in top)),
        "keywords": shared("keywords", 15, need=2),
        "hashtags": shared("hashtags", 6),
        "tags": shared("tags", 10),
        "style": {"question": round(sum("?" in t for t in titles) / len(titles), 2),
                  "number": round(sum(bool(re.search(r"\d", t)) for t in titles) / len(titles), 2),
                  "hindi_script": round(sum(bool(re.search(r"[\u0900-\u097F]", t)) for t in titles) / len(titles), 2)},
        "top": [{k: v[k] for k in ("id", "title", "channel", "seconds", "views", "per_day")}
                for v in top[:5]],
    }


def load():
    if OUT.exists():
        try:
            return json.loads(OUT.read_text(encoding="utf-8"))
        except ValueError:
            pass
    return {}


def group_of(topic):
    """Our content group for a topic, story or bhajan dict."""
    if topic.get("group"):
        return topic["group"]
    import growth
    return growth.category(topic)


def for_topic(topic):
    """Trend data for this topic's group, or {}."""
    return (load().get("groups") or {}).get(group_of(topic)) or {}


def ranking():
    g = load().get("groups") or {}
    return sorted(g, key=lambda k: -g[k].get("score", 0))


def target_seconds(topic, limit):
    """Our Short's length: about as long as the hit Shorts of its group,
    never under 40 s (the story needs room) and never over the limit."""
    sec = for_topic(topic).get("seconds")
    if not sec or os.environ.get("YT_TREND_LENGTH", "on") == "off":
        return limit
    return max(40.0, min(limit, sec + 5.0))


def overlap(topic, keywords):
    if not keywords:
        return 0
    text = " ".join([topic.get("title", ""), *topic.get("lines", []), *topic.get("story", []),
                     *topic.get("hashtags", [])])
    return len(set(_tokens(text)) & set(keywords))


# A copied hashtag/tag must name the kind of video (genre), not a person,
# a god, a song or a different subject, so it stays true to our Short.
GENRE = ("kahani", "kahaniya", "story", "stories", "fact", "psycholog", "motivat", "mindset",
         "lesson", "habit", "money", "saving", "finance", "business", "startup", "bhakti",
         "bhajan", "math", "science", "history", "itihas", "illusion", "confidence", "stress",
         "selfimprovement", "success", "seekh", "gyan", "knowledge", "brain", "dimag")
NOT_OURS = ("dark", "horror", "song", "viral", "english", "mytholog", "prank", "funny", "comedy",
            "love", "status")
# Names of gods and saints: only copied when our own script names them too.
NAMES = ("krishna", "radha", "radhe", "ram", "shiv", "shiva", "mahadev", "hanuman", "ganesh",
         "durga", "mata", "sai", "kabir", "tulsi", "meera", "surdas", "ravan", "bajrang")


def _fits(tag, topic):
    t = tag.lower().replace(" ", "")
    if any(b in t for b in NOT_OURS):
        return False
    text = " ".join([topic.get("id", ""), topic.get("title", ""), *topic.get("lines", []),
                     *topic.get("story", [])]).lower()
    if any(n in t for n in NAMES) and not any(n in t and n in text for n in NAMES):
        return False
    return any(g in t for g in GENRE) or bool(set(_tokens(tag)) & set(_tokens(text)))


def title_tags(topic, n=2):
    """Up to n trending hashtags of the topic's group for the YouTube title."""
    return ["#" + h for h in for_topic(topic).get("hashtags", []) if _fits(h, topic)][:n]


def extra_tags(topic, n=8):
    """Hidden YouTube tags: the group's shared tags that fit, plus trending
    title words that our own script also uses."""
    t = for_topic(topic)
    tags = [x for x in t.get("tags", []) if _fits(x, topic)]
    words = [k for k in t.get("keywords", []) if overlap(topic, [k])]
    return list(dict.fromkeys(tags + words))[:n]


def write_report(data, our):
    g = data.get("groups", {})
    lines = [f"# YouTube Shorts trends (India, Hindi) — {data['updated'][:10]}", "",
             "Median views per day of the 20 most-watched Shorts from the last 14 days, per group.",
             "Our Shorts of each group are cut to about the hit length and get the shared hashtags/tags.", "",
             "| Rank | Group | Views/day | Hit length | Our avg views | Trending hashtags |",
             "|---|---|---|---|---|---|"]
    for i, k in enumerate(ranking(), 1):
        x = g[k]
        o = our.get(k)
        lines.append(f"| {i} | {GROUPS.get(k, (k,))[0]} | {x['score']:,} | {x['seconds']}s | "
                     f"{'%d (%d Shorts)' % (o[0], o[1]) if o else '-'} | "
                     f"{' '.join('#' + h for h in x['hashtags'][:4]) or '-'} |")
    lines += ["", "## Top Short in each group", ""]
    for k in ranking():
        for v in g[k]["top"][:1]:
            lines.append(f"- **{GROUPS.get(k, (k,))[0]}**: [{v['title'][:70]}](https://youtube.com/shorts/{v['id']}) "
                         f"— {v['views']:,} views, {v['seconds']}s")
    if data.get("errors"):
        lines += ["", "Not scanned: " + "; ".join(data["errors"])]
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")


def our_views():
    """Average views of our own recent Shorts per group (from learning.json)."""
    try:
        learn = json.loads((ROOT / "learning.json").read_text(encoding="utf-8"))
        state = json.loads((ROOT / "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    vids = {v["id"]: v["views"] for v in (learn.get("youtube") or {}).get("videos_recent", [])}
    import growth
    cat = {}
    for p in state.get("posted", []):
        if p.get("yt_id"):
            cat[p["yt_id"]] = p.get("category") or growth.category({"id": p.get("id", "")})
    for f, grp in (("story_state.json", "kahani"), ("bhajan_state.json", "bhakti")):
        try:
            for r in json.loads((ROOT / f).read_text(encoding="utf-8")).get("posted", []):
                if isinstance(r, dict) and r.get("yt_id"):
                    cat[r["yt_id"]] = grp
        except (OSError, ValueError):
            pass
    out = defaultdict(list)
    for vid, views in vids.items():
        if vid in cat:
            out[cat[vid]].append(views)
    return {k: (round(sum(v) / len(v)), len(v)) for k, v in out.items()}


def refresh(force=False):
    data = load()
    days = float(os.environ.get("TREND_DAYS") or 3)
    now = datetime.now(timezone.utc)
    if not force and data.get("updated") and \
            now - datetime.fromisoformat(data["updated"]) < timedelta(days=days):
        print(f"YouTube trends are fresh ({data['updated'][:16]}), nothing to do")
        return data
    import youtube
    if not youtube.enabled():
        print("YouTube trends skipped: YT secrets not set or YT_POST=off")
        return data
    token = youtube.access_token()
    groups, errors = {}, []
    for k, (_, query) in GROUPS.items():
        try:
            s = summarize(scan_group(token, query, now))
            if s:
                groups[k] = s
                print(f"  {k}: {s['score']:,} views/day, {s['seconds']}s, #{' #'.join(s['hashtags'][:3])}")
        except Exception as exc:
            errors.append(f"{k}: {exc}")
            print(f"  {k} failed: {exc}")
            if "403" in str(exc) or "401" in str(exc):
                break  # token can't search (needs youtube.readonly): stop, keep old data
    if not groups:
        print("YouTube trends: nothing found, old data kept")
        return data
    data = {"updated": now.isoformat(), "groups": groups, "errors": errors}
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    write_report(data, our_views())
    print("Best trending groups:", ", ".join(ranking()[:5]))
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    try:
        from make_video import load_env
        load_env()
    except Exception:
        pass
    refresh(a.force)


if __name__ == "__main__":
    main()
