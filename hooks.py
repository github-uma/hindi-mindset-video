"""Scroll-stopping titles and opening lines for every post (user ask, Dec 18 2026).

People decide in the first 1-2 seconds whether to stop. So every video, Reel,
Short, card and bhakti post now opens with a hand-written hook from
content/hooks.json instead of a generic line like "यह वीडियो आपके लिए है":

  t  scroll title: post title, first caption line, YouTube title, card heading
  o  opening line: the very first words spoken AND shown big on screen
  k  hook type (myth / shock / question / secret / warning / story), which the
     analyser learns from, so the best-working type gets picked more often

Writing rules (also in RULES.md, checked by rules.py):
  - the opening line is short (about 10 words, under 2-3 seconds of voice);
  - no greeting, no "आज की वीडियो में", no "नमस्ते" before it;
  - open a gap the viewer wants closed: a myth to bust, a surprising number,
    a direct question, a warning, or a story cut at the exciting moment;
  - it must be true to what the video says (no fake promises, no clickbait
    the content doesn't pay off; Meta and YouTube also push down such posts).

apply(item) works on topics, kahani stories and bhakti verses alike. The
original title is kept in item["subject"] for places that need the plain name.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
_BANK = None

# Fallback openers by category, for any new item without its own hook yet.
FALLBACK = {
    "money": "यह गलती ज़्यादातर लोग अपने पैसे के साथ करते हैं।",
    "strategy": "ज़्यादातर दुकानदार यह हिसाब कभी नहीं करते।",
    "kahani": "इस कहानी का अंत आप सोच भी नहीं सकते।",
    "bhakti": "ये दो लाइनें, मन का पूरा बोझ उतार देती हैं।",
    "maths": "यह हिसाब सुनकर आप चौंक जाएँगे।",
    "visual": "रुकिए, आपकी आँखें आपको धोखा देने वाली हैं।",
    "samaj": "यह एक बदलाव न होता, तो आज आपकी ज़िंदगी बिल्कुल अलग होती।",
}
DEFAULT_OPENER = "ज़्यादातर लोग यह बात बहुत देर से समझते हैं।"

# Big label on top of the 9:05 AM quote card (instead of "आज की प्रेरणा").
CARD_LABELS = [
    "यह बात दिल पर लिख लीजिए",
    "पढ़कर आगे मत बढ़िए",
    "ज़िंदगी का कड़वा सच",
    "जिसने यह समझा, वह जीता",
    "एक बार ज़रूर पढ़िए",
    "काश यह पहले पता होता",
]

BANNED_OPENERS = ("आज की वीडियो", "इस वीडियो में", "नमस्ते", "नमस्कार", "दोस्तों,", "हेलो")


def bank():
    global _BANK
    if _BANK is None:
        p = ROOT / "content" / "hooks.json"
        _BANK = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    return _BANK


def get(item):
    return bank().get(item.get("id", ""), {})


def title(item):
    return get(item).get("t") or item.get("title", "")


def opener(item, category=""):
    h = get(item)
    if h.get("o"):
        return h["o"]
    return FALLBACK.get(category or item.get("category", ""), DEFAULT_OPENER)


def kind(item):
    return get(item).get("k") or "fallback"


def apply(item, category=""):
    """Copy of item with the scroll title in "title", the opening line in
    "_hook" and the hook type in "_hook_kind". Safe to call twice."""
    if item.get("_hooked"):
        return item
    new = dict(item, subject=item.get("title", ""), _hooked=True)
    new["title"] = title(item)
    new["_hook"] = opener(item, category)
    new["_hook_kind"] = kind(item)
    return new


def card_label(n):
    return CARD_LABELS[n % len(CARD_LABELS)]


def problems():
    """Rule check: every hook is short, has no greeting, and every item has one."""
    out = []
    for key, h in bank().items():
        if key.startswith("_"):
            continue
        o = h.get("o", "")
        if not o:
            out.append(f"{key}: no opening line")
        if len(o) > 75:
            out.append(f"{key}: opening line too long ({len(o)} chars)")
        if len(h.get("t", "")) > 70:
            out.append(f"{key}: title too long")
        if any(b in o for b in BANNED_OPENERS):
            out.append(f"{key}: opening line starts slow (greeting / 'आज की वीडियो')")
    for name in ("topics", "stories", "bhajans"):
        p = ROOT / "content" / f"{name}.json"
        if p.exists():
            for it in json.loads(p.read_text(encoding="utf-8")):
                if it.get("id") not in bank():
                    out.append(f"{name}/{it.get('id')}: no hook in content/hooks.json")
    return out


def spoken_open(item):
    """First words said aloud: the hook, then the plain question the video
    answers (the original title), e.g. "21 दिन में आदत बनती है? रिसर्च ने इसे
    गलत साबित किया। नई आदत बनने में कितने दिन लगते हैं?"."""
    hook = (item.get("_hook") or "").strip()
    rest = (item.get("subject") or item.get("title") or "").strip()
    if not hook:
        return rest
    if not rest or rest == hook:
        return hook
    end = "" if hook[-1] in "।?!.…" else "।"
    return f"{hook}{end} {rest}"
