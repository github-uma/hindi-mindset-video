"""One family-safe word check used for scripts and captions on every app
(Facebook, Instagram, YouTube). Stock footage has its own tag filter in
backgrounds.py plus the site's safe-search."""
import re

SEXUAL_HI = ["सेक्स", "सेक्सी", "यौन", "नग्न", "नंगा", "नंगी", "अश्लील", "चुंबन", "रोमांस", "कामुक",
             "बिकिनी", "संभोग", "हवस", "वासना", "अफ़ेयर", "अफेयर", "पोर्न", "हॉट", "बोल्ड"]
SEXUAL_EN = ["sex", "sexy", "sexual", "porn", "nude", "naked", "erotic", "adult", "18+", "hot",
             "bikini", "lingerie", "seductive", "sensual", "kiss", "affair", "hookup", "onlyfans",
             "xxx", "nsfw"]
OTHER_HI = ["शराब", "नशा", "हथियार"]

# Nothing that could hurt a community, religion, caste, region or person.
SENSITIVE = ["जाति", "धर्म", "मज़हब", "मजहब", "हिंदू", "हिन्दू", "मुस्लिम", "मुसलमान", "ईसाई",
             "सिख", "दलित", "आरक्षण", "राजनीति", "पार्टी", "नेता", "मोदी", "गांधी", "पाकिस्तान",
             "आतंक", "दंगा", "हत्या", "आत्महत्या", "गाली"]


def sensitive(text):
    """Whole Hindi words only: "सिख" must not match "सिखाती"."""
    words = set(re.findall(r"[\u0900-\u097F]+", text))
    return [w for w in SENSITIVE if words & {w, w + "ों", w + "ो"}]


def problems(text):
    low = text.lower()
    words = set(re.findall(r"[a-z0-9+]+", low))
    return [w for w in SEXUAL_HI + OTHER_HI if w in text] + [w for w in SEXUAL_EN if w in words]


def is_clean(text):
    return not problems(text)
