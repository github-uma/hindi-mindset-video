"""Creator assistant: writes reports/ideas.md with progress, a motivating line,
what's working, 3 family-friendly topic ideas to make next and one creator tip.

Free and offline (no AI service): ideas come from content/idea_bank.json
(research-backed psychology, motivation, education, business, people and
wellbeing ideas), ranked by what the analyser says is working.
"""
import json
import random
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "reports" / "ideas.md"
GOAL, GOAL_DATE = 1000, date(2027, 2, 10)
TIPS = [
    "पोस्ट के पहले एक घंटे में हर कमेंट का जवाब दीजिए, इससे पोस्ट ज़्यादा लोगों तक पहुँचती है।",
    "हर Reel पर अपना एक सवाल वाला कमेंट पिन कीजिए, ताकि लोग बातचीत शुरू करें।",
    "आज 3 दोस्तों को पोस्टर WhatsApp स्टेटस पर लगाने को कहिए (share/today_contacts.txt)।",
    "जो Reel सबसे अच्छी चली, उसका विषय अपनी प्रोफ़ाइल की 'Featured' में लगाइए।",
    "किसी अच्छे सवाल वाले कमेंट को अगली पोस्ट का विषय बनाइए और उस व्यक्ति का धन्यवाद कीजिए।",
    "पेज के कवर फ़ोटो पर लिखिए कि पेज किस बारे में है: 'रोज़ मनोविज्ञान की एक काम की बात'।",
    "हफ़्ते में एक बार अपनी आवाज़ में 20 सेकंड बोलकर Story डालिए, असली आवाज़ भरोसा बढ़ाती है।",
    "मिलते-जुलते हिंदी पेजों की पोस्ट पर सोच-समझकर अच्छा कमेंट कीजिए, स्पैम नहीं।",
    "हर पोस्ट में एक ही साफ़ सवाल पूछिए, दो-तीन नहीं।",
    "लगातार रहना सबसे बड़ी ताकत है: रोज़ पोस्ट होती रहे, यही 1,000 का रास्ता है।",
]


def _load(name, default):
    f = ROOT / name
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else default


def _best(stats):
    ranked = sorted(stats.items(), key=lambda kv: -kv[1].get("avg", 0)) if stats else []
    return ranked[0][0] if ranked and ranked[0][1].get("n", 0) >= 2 else None


def main(today=None):
    today = today or datetime.now(timezone.utc).date()
    rnd = random.Random(today.toordinal())
    learn = _load("learning.json", {})
    bank = _load("content/idea_bank.json", [])
    topics = {t["id"] for t in _load("content/topics.json", [])}
    quotes = _load("content/quotes.json", [{"text": "छोटे कदम रोज़, बड़ी मंज़िल पक्की।"}])
    out = [f"# Creator assistant — {today.isoformat()}", ""]
    n = learn.get("followers")
    days = (GOAL_DATE - today).days
    if n is not None:
        left = max(GOAL - n, 0)
        per_week = left / max(days / 7, 1)
        out += [f"**फ़ॉलोअर्स: {n} / {GOAL}** · लक्ष्य तक {left} बाकी, {days} दिन में "
                f"(लगभग {per_week:.0f} हर हफ़्ते)", ""]
    ig, yt = learn.get("instagram") or {}, learn.get("youtube") or {}
    other = []
    if ig.get("followers") is not None:
        other.append(f"Instagram: {ig['followers']} फ़ॉलोअर्स")
    if yt.get("subscribers") is not None:
        other.append(f"YouTube: {yt['subscribers']} सब्सक्राइबर, {yt.get('views', 0)} व्यूज़")
    if other:
        out += ["दूसरे अकाउंट: " + " · ".join(other), ""]
    q = quotes[today.toordinal() % len(quotes)]
    out += [f"> 💪 {q['text']}", ""]
    st = learn.get("stats", {})
    best_cat = _best(st.get("category", {}))
    working = []
    if best_cat:
        working.append(f"सबसे अच्छा विषय-वर्ग: **{best_cat}**")
    if _best(st.get("style", {})):
        working.append(f"सबसे अच्छा वीडियो रूप: **{_best(st['style'])}**")
    if _best(learn.get("card_stats", {})):
        working.append(f"सबसे अच्छा फ़ोटो कार्ड: **{_best(learn['card_stats'])}**")
    out += ["## क्या काम कर रहा है", ""] + ([f"- {w}" for w in working] or
                                         ["- अभी डेटा बन रहा है; कुछ दिनों में यहाँ साफ़ दिखेगा।"]) + [""]
    fresh = [i for i in bank if i["id"] not in topics]
    rnd.shuffle(fresh)
    fresh.sort(key=lambda i: 0 if i["category"] == best_cat else 1)
    out += ["## अगली पोस्ट के 3 आइडिया", ""]
    for i in fresh[:3]:
        out.append(f"- **{i['title']}** ({i['category']}) — {i['research']}")
    out += ["", "## आज की एक टिप", "", TIPS[today.toordinal() % len(TIPS)], ""]
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("\n".join(out), encoding="utf-8")
    print(OUT.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
