"""Growth rules from the 1,000-follower plan.

- Weekday themes: each day has an afternoon and an evening theme (IST).
- Hook rotation: 8 opening patterns, one per post in turn.
- Series numbering: "Psychology Facts | भाग 7" in the caption title.
- Hashtags: 2 broad + 3 niche, 5 in total.
- Story style: evening and weekend-afternoon posts use the cartoon style when
  the repo variable STORY_STYLE=animation is set (about 60% of posts).
- Share text: a ready-to-send WhatsApp message saved to share/latest.txt.
"""
import os
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))

CATEGORIES = {
    "psychology": "loss-aversion sunk-cost pygmalion-effect zeigarnik-effect dunning-kruger "
                  "confirmation-bias choice-overload endowment-effect planning-fallacy peak-end-rule "
                  "halo-effect framing-effect default-effect overjustification marshmallow-test "
                  "bystander-effect asch-conformity mere-exposure status-quo-bias ikea-effect because-effect",
    "money": "anchoring-negotiation rule-of-72 diversification save-more-tomorrow "
             "experiences-vs-things spending-on-others",
    "habits": "habit-66-days if-then-planning deliberate-practice kaizen grit pomodoro eisenhower-matrix "
              "pareto-principle multitasking-myth flow-state goal-setting-theory spacing-effect "
              "testing-effect deep-work power-of-small-goals growth-mindset self-efficacy",
    "people": "psychological-safety reciprocity social-proof foot-in-the-door feedback-done-right "
              "pratfall-effect ben-franklin-effect first-impressions active-listening weak-ties "
              "social-loafing groupthink",
    "business": "customer-retention five-whys two-pizza-team lean-startup progress-principle "
                "self-determination scarcity-effect decoy-effect",
    "wellbeing": "gratitude-journal sleep-performance learned-optimism stress-mindset exercise-mind "
                 "hedonic-adaptation",
}
_BY_ID = {tid: cat for cat, ids in CATEGORIES.items() for tid in ids.split()}

SERIES = {
    "psychology": "Psychology Facts",
    "money": "पैसे की समझ",
    "strategy": "बिज़नेस की रणनीति",
    "habits": "आदतों का विज्ञान",
    "people": "लोगों को समझें",
    "business": "बिज़नेस माइंडसेट",
    "wellbeing": "मज़बूत मन",
    "visual": "आँखों देखा सच",
    "maths": "गणित का जादू",
    "science": "विज्ञान की कहानी",
    "moral": "सीख वाली कहानी",
    "kahani": "सुनहरी कहानियाँ",
    "living": "जीने का बेहतर तरीका",
    "samaj": "बदलता समाज",
    "law": "कानून की कहानी",
    "serial": "महाकथा",
}

# (morning, afternoon, evening) theme per weekday, Monday first. None = any topic.
# A different kind of post in each slot keeps people curious about what comes next.
WEEK = [
    ("living", "psychology", "visual"),
    ("moral", "money", "science"),
    ("habits", "psychology", "maths"),
    ("living", "people", "visual"),
    ("moral", "business", "science"),
    ("wellbeing", "visual", "maths"),
    ("moral", "habits", "psychology"),
]

# 8 hook patterns: shown at the top of the first slide and spoken before the title.
HOOKS = [
    "99% लोग यह बात नहीं जानते",            # curiosity
    "रिसर्च ने यह साबित किया है",             # research
    "क्या आप भी ऐसा करते हैं?",               # direct question
    "एक सच्ची रिसर्च की कहानी",              # story start
    "रुकिए! यह आपके काम की बात है",          # warning
    "सिर्फ़ 1 मिनट में एक बड़ी सीख",            # number
    "सफल लोग यह बात जानते हैं",              # contrast
    "यह वीडियो आपके लिए है",                 # you-focused
]

BROAD_TAGS = ["#motivation", "#psychology"]
NICHE_TAGS = ["#hindimotivation", "#मोटिवेशन", "#successmindset", "#businessmindset"]


def category(topic):
    return topic.get("category") or _BY_ID.get(topic["id"], "psychology")


def now_ist():
    return datetime.now(IST)


def slot(now=None):
    """'morning' before noon IST, 'afternoon' before 5 PM, else 'evening'."""
    h = (now or now_ist()).hour
    return "morning" if h < 12 else "afternoon" if h < 17 else "evening"


def theme_for(now=None):
    now = now or now_ist()
    mor, aft, eve = WEEK[now.weekday()]
    return {"morning": mor, "afternoon": aft}.get(slot(now), eve)


# Daily finance story ("पैसे की समझ") in its own early-morning slot, IST.
def finance_slots():
    return [t.strip() for t in os.environ.get("FINANCE_SLOTS", "06:35").split(",") if t.strip()]


def bhajan_slots():
    """Bhakti verse times (bhajan.py). Kept here, stdlib only, so the quick
    'what needs preparing?' step runs before numpy/Pillow are installed."""
    if os.environ.get("BHAJAN", "on") == "off":
        return []
    return [t.strip() for t in os.environ.get("BHAJAN_SLOTS", "06:05").split(",") if t.strip()]


# One-thought poster video with the user's own songs (ghazal.py): every morning
# and every evening (user's choice, Dec 28 2026). The morning one replaces the
# picture card from GHAZAL_FROM on. GHAZAL=off brings the card back, mornings only.
GHAZAL_FROM = "2026-12-29"
GHAZAL_EVENING = "19:05"


def poster_times():
    times = [t.strip() for t in os.environ.get("POSTER_SLOTS", "09:05").split(",") if t.strip()]
    return times + ([GHAZAL_EVENING] if os.environ.get("GHAZAL", "on") != "off" else [])


def is_ghazal_slot(when):
    when = when.astimezone(IST)
    hm = when.strftime("%H:%M")
    return (os.environ.get("GHAZAL", "on") != "off" and hm in poster_times()
            and (hm == GHAZAL_EVENING or when.date().isoformat() >= GHAZAL_FROM))


# Daily business strategy case ("बिज़नेस की रणनीति"): one shop/business scenario
# a day, worked out with a finance + a marketing idea. Its own slot, IST.
def strategy_slots():
    if os.environ.get("STRATEGY", "on") == "off":
        return []
    return [t.strip() for t in os.environ.get("STRATEGY_SLOTS", "07:35").split(",") if t.strip()]


def is_strategy_slot(when):
    return when.astimezone(IST).strftime("%H:%M") in strategy_slots()


def is_strategy_story(topic):
    return category(topic) == "strategy"


def pick_strategy(topics, posted):
    """Next business case: never-posted first (file order), then oldest."""
    pool = [t for t in topics if is_strategy_story(t)]
    last = {p.get("id"): i for i, p in enumerate(posted)}
    fresh = [t for t in pool if t["id"] not in last]
    return _best_trend_match(fresh) if fresh else min(pool, key=lambda t: last[t["id"]])


# Daily society-change history ("बदलता समाज", user ask Dec 19): how society
# changed from the first fire to UPI, why and how, with real numbers + sources.
# Its own evening slot, IST. Scripts play in file order (oldest era first).
def samaj_slots():
    if os.environ.get("SAMAJ", "on") == "off":
        return []
    return [t.strip() for t in os.environ.get("SAMAJ_SLOTS", "18:35").split(",") if t.strip()]


def is_samaj_slot(when):
    return when.astimezone(IST).strftime("%H:%M") in samaj_slots()


def is_samaj_story(topic):
    return category(topic) == "samaj"


def pick_samaj(topics, posted):
    """Next history episode: never-posted first (file order), then oldest."""
    pool = [t for t in topics if is_samaj_story(t)]
    last = {p.get("id"): i for i, p in enumerate(posted)}
    fresh = [t for t in pool if t["id"] not in last]
    return fresh[0] if fresh else min(pool, key=lambda t: last[t["id"]])


def is_finance_slot(when):
    return when.astimezone(IST).strftime("%H:%M") in finance_slots()


def is_finance_story(topic):
    return category(topic) == "money" and bool(topic.get("story"))


def pick_finance(topics, posted):
    """Next finance story: ones never posted first (in file order), then the
    one posted longest ago, so the list repeats in a steady cycle."""
    pool = [t for t in topics if is_finance_story(t)]
    last = {}
    for i, p in enumerate(posted):
        last[p.get("id")] = i
    # The newer finance stories first, then the older money topics.
    older = set(CATEGORIES["money"].split())
    fresh = sorted((t for t in pool if t["id"] not in last), key=lambda t: t["id"] in older)
    new = [t for t in fresh if t["id"] not in older]
    return _best_trend_match(new or fresh) if fresh else min(pool, key=lambda t: last[t["id"]])


MIN_LEARN = 6  # scored posts needed before learning takes over


def learned_stats(dim):
    """Per-option averages written by analyze.py (empty until enough data)."""
    import json
    from pathlib import Path
    f = Path(__file__).resolve().parent / "learning.json"
    if not f.exists():
        return {}
    data = json.loads(f.read_text(encoding="utf-8"))
    if len(data.get("posts", {})) < MIN_LEARN:
        return {}
    return data.get("stats", {}).get(dim, {})


def pick_topic(candidates, now=None):
    """Half the time the group that trends best on YouTube Shorts (yt_trends.py);
    else the learned best category (bandit) 75% of the time once there is data;
    otherwise today's weekday theme; else the first unposted topic. Inside a
    group, the topic closest to the trending titles goes first."""
    import random
    trend = _trend_pick(candidates)
    if trend:
        return trend
    stats = learned_stats("category")
    if stats and random.random() < 0.75:
        from analyze import ucb_pick
        cats = sorted({category(t) for t in candidates})
        best = ucb_pick(cats, stats)
        pool = [t for t in candidates if category(t) == best]
        if pool:
            return _best_trend_match(pool)
    want = theme_for(now)
    if want:
        for t in candidates:
            if category(t) == want:
                return _best_trend_match([t for t in candidates if category(t) == want])
    return candidates[0]


def _best_trend_match(pool):
    """Of topics in one group, the one sharing most words with that group's
    trending YouTube Shorts (yt_trends.py); the first one on a tie."""
    try:
        import yt_trends
        kw = yt_trends.for_topic(pool[0]).get("keywords", [])
        return max(pool, key=lambda t: (yt_trends.overlap(t, kw), -pool.index(t)))
    except Exception:
        return pool[0]


def _trend_pick(candidates):
    """Half the time (TREND_SHARE) when there's no learned winner: the
    group that is hottest on YouTube Shorts right now, out of the top 3
    that we have a topic for, so viewers get more of what they watch."""
    import random
    try:
        import yt_trends
        rank = yt_trends.ranking()
    except Exception:
        return None
    if not rank or random.random() >= float(os.environ.get("TREND_SHARE") or 0.5):
        return None
    cats = {category(t) for t in candidates}
    hot = [c for c in rank if c in cats][:3]
    if not hot:
        return None
    pick = random.choices(hot, weights=[3, 2, 1][:len(hot)])[0]
    return _best_trend_match([t for t in candidates if category(t) == pick])


# Two-week test (user's choice, Dec 27 2026): only business and money content
# plus the two nightly serials. Bhakti, बदलता समाज, the 7:30 PM kahani and the
# other topics pause. It is decided by each post's own date, so the normal
# schedule comes back by itself. Both dates are included. FOCUS=off ends it early.
FOCUS_FROM, FOCUS_UNTIL = "2026-12-31", "2027-01-13"
FOCUS_CATEGORIES = ("business", "strategy", "money")


def in_focus(when):
    """Does a post at this time belong to the business-and-money test?"""
    if os.environ.get("FOCUS", "on") == "off":
        return False
    return FOCUS_FROM <= when.astimezone(IST).date().isoformat() <= FOCUS_UNTIL


# Fewer, stronger posts (user's ask, Jan 1 2027): from this day on 6 posts a day
# instead of 8. The money story, bhakti, बदलता समाज, the evening thought poster and
# the 7:30 PM kahani stop until the user wants them back. LEAN=off brings them back.
LEAN_FROM = "2027-01-05"


def is_lean(when):
    return os.environ.get("LEAN", "on") != "off" and when.astimezone(IST).date().isoformat() >= LEAN_FROM


def paused(when):
    """A slot that stays empty: bhakti and बदलता समाज during the business test,
    those two, the money story and the evening thought poster in the lean plan."""
    off = bhajan_slots() + samaj_slots() if in_focus(when) or is_lean(when) else []
    if is_lean(when):
        off = off + finance_slots() + [GHAZAL_EVENING]
    return when.astimezone(IST).strftime("%H:%M") in off


def pick_focus(topics, posted, when=None):
    """The normal video slots during the test: topics never posted, then whichever
    was posted longest ago. In the lean plan business cases take every second day,
    to see if they do as well here as at 07:35, and money stories join the rest."""
    last = {p.get("id"): i for i, p in enumerate(posted)}
    pool = [t for t in topics if category(t) in FOCUS_CATEGORIES]
    order = ("business", "strategy")
    if when and is_lean(when):
        case_day = when.astimezone(IST).date().toordinal() % 2 == 0
        order = ("strategy", "business", "money") if case_day else ("business", "money", "strategy")
    for cat in order:
        fresh = [t for t in pool if category(t) == cat and t["id"] not in last]
        if fresh:
            return _best_trend_match(fresh)
    return min(pool, key=lambda t: last.get(t["id"], -1))


def is_story_slot(now=None):
    now = now or now_ist()
    return slot(now) == "evening" or now.weekday() >= 5


def style_for(now=None):
    """Cartoon style on story slots when STORY_STYLE=animation, else STYLE."""
    base = os.environ.get("STYLE", "slides")
    story = os.environ.get("STORY_STYLE", "")
    return story if story and is_story_slot(now) else base


def mix_for(now=None):
    """Scheduled posts alternate looks: afternoon = real stock footage,
    evening = cartoon animation (MIX_MODE=classic). Returns (STYLE, BACKGROUND)."""
    now = now or now_ist()
    looks = {"story": ("story", "video"), "animation": ("animation", "slides")}
    stats = learned_stats("style")
    if os.environ.get("MIX_MODE", "story") == "story" and stats:
        # Once the analyser has scores, let results decide the look (bandit:
        # mostly the winner, sometimes the other one so it keeps learning).
        import random
        from analyze import ucb_pick
        if random.random() < 0.8:
            return looks[ucb_pick(list(looks), stats)]
    if os.environ.get("MIX_MODE", "story") == "story":
        # Viewers liked the movie-style story most: use it for every slot, with a
        # cartoon on weekend afternoons for variety.
        if slot(now) == "afternoon" and now.weekday() >= 5:
            return ("animation", "slides")
        return ("story", "video")
    return ("animation", "slides") if slot(now) == "evening" else ("slides", "video")


def with_hook(topic, n):
    """Scroll-stopping title + opening line from content/hooks.json (hooks.py);
    falls back to the old rotating openers for a topic without its own hook."""
    import hooks
    if hooks.get(topic):
        return hooks.apply(topic, category(topic))
    return dict(topic, _hook=hook(topic, n), _hook_kind=None)


def hook(topic, n):
    if topic.get("hook"):
        return topic["hook"]
    stats = learned_stats("hook")
    if stats:
        from analyze import ucb_pick
        return ucb_pick(HOOKS, stats)
    return HOOKS[n % len(HOOKS)]


def series_title(topic, part):
    if topic.get("single"):  # a one-off video promises no next part
        return SERIES[category(topic)]
    return f"{SERIES[category(topic)]} | भाग {part}"


def hashtags(topic):
    """5 tags: brand + category + audience + 2 topic tags (captions.py)."""
    import captions
    return captions.hashtags(topic)


def share_text(topic, link):
    lines = [f"{topic['title']}"]
    if link:
        lines.append(link)
    lines.append("")
    lines.append("WhatsApp पर भेजने के लिए:")
    lines.append(f"आज की वीडियो में एक कमाल की psychology बात है: \"{topic['title']}\" "
                 f"देखकर बताइए कैसी लगी 🙏" + (f"\n{link}" if link else ""))
    return "\n".join(lines) + "\n"
