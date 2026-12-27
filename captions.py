"""Post captions in the "mini case study" format the user picked (Dec 17):

  hook question  ->  2-line story  ->  research line  ->  1️⃣2️⃣3️⃣ steps  ->
  result / lesson  ->  one-line note  ->  comment question 👇  ->  save + send
  to a friend 📌📤  ->  like + follow  ->  account links  ->  5 hashtags

Built automatically from each topic's fields, so every post (old and new
scripts) gets it with no extra writing. A topic can override any part with
"cap_hook", "cap_steps" (list of 3), "cap_result", "cap_examples" or "tags".

Hashtags follow one fixed 5-slot rule (Meta and YouTube both say a few
relevant tags beat many broad ones):
  1 brand tag  +  1 series/category tag  +  1 audience tag  +  2 topic tags.
"""
import os
import re

BRAND_TAG = os.environ.get("BRAND_TAG") or "#MahanLogonKiSeekh"

EMOJI = {"strategy": "🏪", "money": "💰", "psychology": "🧠", "habits": "⏳", "people": "🤝",
         "business": "📈", "wellbeing": "🌿", "visual": "👀", "maths": "🔢", "science": "🔬",
         "moral": "📖", "kahani": "📖", "living": "🌱", "samaj": "🌍", "law": "⚖️"}

CATEGORY_TAG = {"strategy": "#MarketingTips", "money": "#MoneyTips", "psychology": "#PsychologyFacts",
                "habits": "#HabitScience", "people": "#PeopleSkills", "business": "#BusinessMindset",
                "wellbeing": "#MentalStrength", "visual": "#BrainFacts", "maths": "#MathsMagic",
                "science": "#ScienceFacts", "moral": "#MoralStory", "kahani": "#HindiKahani",
                "living": "#LifeLessons", "law": "#IndianLaw", "samaj": "#BadaltaSamaj", "serial": "#HindiKahani"}

AUDIENCE_TAG = {"strategy": "#SmallBusinessIndia", "money": "#FinanceHindi",
                "business": "#SmallBusinessIndia", "samaj": "#HistoryInHindi", "law": "#LawStudent",
                "serial": "#KahaniSeries"}
DEFAULT_AUDIENCE = "#HindiMotivation"

# Topic tags used when a script only has broad ones.
FALLBACK_TOPIC_TAGS = {"strategy": ["#BusinessIdeas", "#ShopOwner"], "money": ["#Savings", "#PaisaBachao"],
                       "psychology": ["#Mindset", "#SelfImprovement"], "habits": ["#Habits", "#Discipline"],
                       "people": ["#Communication", "#Relationships"], "business": ["#Entrepreneur", "#Success"],
                       "kahani": ["#MotivationalStory", "#Kahani"], "moral": ["#Kahani", "#Seekh"],
                       "samaj": ["#IndianHistory", "#GKInHindi"]}

# Too broad to help anyone find the post; also anything the other slots already cover.
BROAD = {"#बिज़नेस", "#business", "#motivation", "#psychology", "#marketing", "#smallbusiness",
         "#मोटिवेशन", "#प्रेरणा", "#सफलता", "#hindimotivation", "#successmindset"}

SHARE_LINE = {"strategy": "📌 Save कर लो, और बिज़नेस वाले दोस्त को भेजो 📤",
              "business": "📌 Save कर लो, और बिज़नेस वाले दोस्त को भेजो 📤",
              "money": "📌 Save कर लो, और जिसे पैसे की चिंता है उस दोस्त को भेजो 📤",
              "samaj": "📌 Save कर लो, और इतिहास पसंद करने वाले दोस्त को भेजो 📤"}
DEFAULT_SHARE = "📌 Save कर लो, और जिसे इसकी ज़रूरत है उस दोस्त को भेजो 📤"

# One line on how to use the idea in other kinds of shops (sample: salon / repair / clinic).
EXAMPLES = {"strategy": "💇 सैलून · 📱 मोबाइल रिपेयर · 🦷 क्लिनिक · 🛒 किराना: यही तरीका हर दुकान पर चलता है"}

# One specific, searchable tag per business case / money story (slot 5).
TOPIC_TAG = {
    "anchoring-negotiation": "#Negotiation", "rule-of-72": "#RuleOf72", "diversification": "#Diversification",
    "save-more-tomorrow": "#SavingTips", "experiences-vs-things": "#HappyLife", "spending-on-others": "#Happiness",
    "compound-interest-two-friends": "#CompoundInterest", "pay-yourself-first": "#PayYourselfFirst",
    "emergency-fund": "#EmergencyFund", "lifestyle-inflation": "#LifestyleInflation",
    "credit-card-minimum": "#CreditCardTips", "debt-snowball": "#DebtFree", "inflation-silent-thief": "#Inflation",
    "mental-accounting": "#MoneyPsychology", "small-leaks": "#PaisaBachao", "too-good-to-be-true": "#ScamAlert",
    "budget-50-30-20": "#BudgetPlanning", "card-vs-cash": "#SmartSpending", "future-self": "#FuturePlanning",
    "savings-envelopes": "#SavingTips", "opportunity-cost": "#OpportunityCost",
    "checking-too-often": "#MoneyPsychology", "commitment-savings": "#SavingTips",
    "big-three-questions": "#FinancialLiteracy", "contribution-margin-mix": "#ProfitMargin",
    "break-even-before-opening": "#BreakEven", "discount-trap": "#DiscountStrategy",
    "value-based-pricing": "#PricingStrategy", "customer-lifetime-value": "#CustomerValue",
    "udhaar-cash-cycle": "#CashFlow", "dead-stock-turnover": "#InventoryManagement",
    "pareto-customers": "#ParetoPrinciple", "porter-stuck-in-middle": "#CompetitiveStrategy",
    "blue-ocean-salon": "#BlueOceanStrategy", "stp-niche-cakes": "#NicheMarketing",
    "positioning-one-word": "#BrandPositioning", "decoy-menu-pricing": "#PricingStrategy",
    "bundling-school-kit": "#ComboOffer", "operating-leverage-branch": "#BusinessGrowth",
    "marketing-roi-tracking": "#MarketingROI", "net-promoter-question": "#CustomerFeedback",
    "loss-leader-milk": "#RetailStrategy", "charm-pricing-99": "#PricingPsychology",
    "free-sample-reciprocity": "#SalesTips", "growing-too-fast": "#BusinessGrowth",
    "markup-vs-margin": "#ProfitMargin", "off-peak-pricing": "#PricingStrategy",
    "referral-program": "#ReferralMarketing", "three-profit-levers": "#ProfitTips",
    "price-war-response": "#CompetitiveStrategy", "fast-follower": "#BusinessStrategy",
    "customer-concentration": "#BusinessRisk", "service-recovery": "#CustomerService",
    "online-reviews-revenue": "#GoogleReviews",
}

FICTION_NOTE = "📝 कहानी काल्पनिक है, concept रिसर्च पर based है।"
# "बदलता समाज" episodes are real history, not made-up stories.
# Law episodes retell a decided case from its judgment.
LAW_NOTE = ("📝 असली केस, कोर्ट के फ़ैसले पर आधारित। यह जानकारी सिर्फ़ सीखने के लिए है, कानूनी सलाह नहीं। "
            "साइबर ठगी की शिकायत: 1930 या cybercrime.gov.in")
HISTORY_NOTE = "📝 असली इतिहास, आसान भाषा में। साल और आँकड़े ऊपर दिए स्रोत से हैं।"


def _category(topic):
    import growth
    return growth.category(topic)


def _clean(line):
    return line.strip().rstrip("।.").strip()


def standalone(line):
    """A story line on its own: no leading "but / so / and"."""
    return re.sub(r"^(पर|लेकिन|तो|और|इसलिए) ", "", line)


def _sentence(line):
    line = _clean(line)
    return line if line[-1:] in "?!" else line + "।"


def _roman(tag):
    return bool(re.fullmatch(r"#[A-Za-z0-9_]+", tag))


def hashtags(topic):
    cat = _category(topic)
    used = {BRAND_TAG.lower()}
    tags = [BRAND_TAG]
    for t in (CATEGORY_TAG.get(cat, "#Mindset"), AUDIENCE_TAG.get(cat, DEFAULT_AUDIENCE)):
        if t.lower() not in used:
            tags.append(t)
            used.add(t.lower())
    own = topic.get("tags") or ([TOPIC_TAG[topic["id"]]] if topic["id"] in TOPIC_TAG else []) \
        + topic.get("hashtags", [])
    # The specific tag first, then English tags (more people search them), then Hindi ones.
    own = own[:1] + sorted(own[1:], key=lambda t: not _roman(t))
    for t in own + FALLBACK_TOPIC_TAGS.get(cat, ["#Mindset", "#SelfImprovement"]):
        if len(tags) == 5:
            break
        if t.lower() not in used and t.lower() not in BROAD:
            tags.append(t)
            used.add(t.lower())
    return tags[:5]


def _steps(topic):
    if topic.get("cap_steps"):
        return topic["cap_steps"][:3]
    story = topic.get("story") or []
    lines = [_clean(x) for x in (story if len(story) > len(topic["lines"]) else topic["lines"])]
    recap = _clean(topic.get("recap") or "")
    mid = [x for x in lines[2:] if x != recap] or lines[1:]
    return mid[:3]


def _result(topic, steps):
    """The line with the numbers that changed (e.g. 100 -> 180 a day), if any."""
    used = {_clean(x) for x in (topic.get("story") or topic["lines"])[:2]} | set(steps)
    for x in (topic.get("story") or []) + topic["lines"]:
        x = _clean(x)
        if x not in used and x != _clean(topic.get("recap") or "") and re.search(r"[0-9०-९]", x):
            return x
    return ""


def build(topic, links="", notes=()):
    if topic.get("_serial"):  # nightly story part
        import serial
        return serial.caption(topic, links, notes)
    cat = _category(topic)
    emoji = EMOJI.get(cat, "💡")
    story = topic.get("story") or topic["lines"]
    hook = (f"{topic['title']} {emoji}" if topic.get("_hooked") else None) or topic.get("cap_hook") or f"{topic['title']} {emoji}"
    intro = " ".join(_sentence(x) for x in story[:2])
    steps = _steps(topic)
    nums = ["1️⃣", "2️⃣", "3️⃣"]
    result = topic.get("cap_result") or _clean(topic.get("recap") or topic["lines"][-1])
    question = (topic.get("question") or "आप इस बारे में क्या सोचते हैं? 👇").strip()
    if "👇" not in question:
        question += " 👇"
    # First caption line = the scroll-stopping hook (it is all people see
    # before "...more"), then the series number.
    import apps
    parts = [hook, apps.type_line(apps.video_type(cat))]
    if topic.get("_series"):
        parts.append(topic["_series"])
    parts += ["", intro, ""]
    if topic.get("source"):
        parts.append(f"📚 {'स्रोत' if cat in ('samaj', 'law') else 'रिसर्च'}: {topic['source']}")
    if topic.get("source_url"):
        parts.append(f"🔗 कोर्ट का पूरा फ़ैसला पढ़ें: {topic['source_url']}")
    label = ("✅ 3 स्टेप में समझिए:" if cat in ("strategy", "money")
             else "✅ बदलाव कैसे आया:" if cat == "samaj" else "⚖️ कानून की 3 बातें:" if cat == "law" else "✅ याद रखने वाली 3 बातें:")
    parts.append(label)
    parts += [f"{nums[i]} {s}" for i, s in enumerate(steps)]
    outcome = _result(topic, steps) if cat in ("strategy", "money", "samaj") else ""
    if outcome:
        parts.append(f"📊 नतीजा: {standalone(outcome)} 🤯")
    parts += ["", f"🎯 सीख: {result} 😎"]
    ex = topic.get("cap_examples") or EXAMPLES.get(cat)
    if ex:
        parts.append(ex)
    parts += ["", f"💬 {question}", SHARE_LINE.get(cat, DEFAULT_SHARE),
              "रोज़ ऐसी काम की बातों के लिए पेज को फ़ॉलो करें ✅ 👍 लाइक और 💬 कमेंट ज़रूर करें", ""]
    if cat == "samaj":
        if topic.get("why"):
            parts.insert(parts.index(label), "🔍 बदलाव क्यों आया: " + " ".join(topic["why"]))
        parts.append(HISTORY_NOTE)
    elif cat == "law":
        parts.append(LAW_NOTE)
    elif cat in ("strategy", "money", "kahani", "moral") or topic.get("story"):
        parts.append(FICTION_NOTE)
    parts += [n for n in notes if n]
    if links:
        parts += ["", links]
    parts += ["", " ".join(hashtags(topic))]
    return "\n".join(parts).replace("\n\n\n", "\n\n")
