"""Every post fits the app it is on, and says what kind of post it is
(user's rules, Dec 25 2026).

Type line   Second line of every caption, e.g. "🏷️ Facebook Reel | बिज़नेस केस स्टडी".
            fit() swaps the app part when a caption is reused on another app.
            The same type name is drawn on the first screen and on every poster.
App words   Each app only gets asks for things that exist there:
              Facebook   Page follow, share, "all posts" notifications
              Instagram  follow, Story share / send, profile bell
              YouTube    subscribe, bell, save to a playlist, #Shorts
            fit() rewrites the known lines and drops any other line that asks
            for another app's feature. The links to all three accounts are kept
            apart, so viewers can still move between the apps.

Facebook and Instagram share one video file, so its voice and screens only ask
for what both have: like, comment, follow, share, bell notifications.
Stdlib only: the copy workflow uses it without the video tools.
"""
import re
import unicodedata

VIDEO = {"facebook": "Facebook Reel", "instagram": "Instagram Reel", "youtube": "YouTube Short"}
POSTER = {"facebook": "Facebook पोस्टर", "instagram": "Instagram पोस्टर", "youtube": "YouTube पोस्टर"}

VIDEO_TYPES = {
    "strategy": "बिज़नेस केस स्टडी",
    "money": "पैसे की सीख",
    "psychology": "मनोविज्ञान की सीख",
    "habits": "आदतों का विज्ञान",
    "people": "रिश्तों का मनोविज्ञान",
    "business": "बिज़नेस माइंडसेट",
    "wellbeing": "मन की सेहत",
    "visual": "आँखों का कमाल",
    "maths": "गणित का जादू",
    "science": "विज्ञान की कहानी",
    "moral": "सीख वाली कहानी",
    "kahani": "प्रेरक कहानी",
    "living": "जीने का तरीका",
    "samaj": "इतिहास की कहानी",
    "law": "कानूनी केस स्टडी",
    "serial": "महाकथा, रोज़ एक भाग",
    "bhakti": "भक्ति वाणी",
    "ghazal": "साहित्य और सुविचार",
    "riddle": "दिमागी सवाल",
}
POSTER_TYPES = {"truth": "सुविचार पोस्टर", "rule": "काम का नियम पोस्टर",
                "explainer": "मन का विज्ञान पोस्टर", "riddle": "दिमागी सवाल पोस्टर"}
DEFAULT_VIDEO, DEFAULT_POSTER = "सीख का वीडियो", "सीख का पोस्टर"

MARK = "🏷️"
_LINE = re.compile(rf"^{MARK} (?:{'|'.join(map(re.escape, [*VIDEO.values(), *POSTER.values()]))}) \| ", re.M)

# Asks that belong to another app. Checked in the caption without its links block.
FOREIGN = {
    "facebook": re.compile(r"सब्सक्राइब|चैनल को|प्लेलिस्ट|#Shorts\b|Instagram पर|youtu\.?be|instagram\.com|घंटी दबा|बेल आइकन दबा"),
    "instagram": re.compile(r"सब्सक्राइब|चैनल को|प्लेलिस्ट|#Shorts\b|पेज को|पेज पर|Facebook पर|youtu\.?be|facebook\.com|fb\.com"),
    "youtube": re.compile(r"फ़ॉलो|पेज को|पेज पर|Story में|Instagram पर|Facebook पर|instagram\.com|facebook\.com|fb\.com"),
}

FOLLOW = re.compile(r"(हमारे )?पेज को फ़ॉलो (करें|कीजिए)")
YT_CTA = "👍 लाइक करें, 💬 कमेंट में राय लिखें और 🔔 चैनल को सब्सक्राइब करें"


def nfc(text):
    return unicodedata.normalize("NFC", text or "")  # one spelling for dotted letters


def video_type(category):
    return VIDEO_TYPES.get(category, DEFAULT_VIDEO)


def poster_type(kind):
    return POSTER_TYPES.get(kind, DEFAULT_POSTER)


def type_line(name, app="facebook", poster=False):
    if poster:  # "Facebook पोस्टर | सुविचार", not "पोस्टर" twice
        name = name.removesuffix(" पोस्टर")
    return f"{MARK} {(POSTER if poster else VIDEO)[app]} | {name}"


def has_type(text, app):
    m = _LINE.search(text)
    return bool(m) and any(m.group(0) == f"{MARK} {f[app]} | " for f in (VIDEO, POSTER))


def with_type(text, app, name=None, poster=False):
    """Caption whose type line names this app; added under the first line if missing."""
    m = _LINE.search(text)
    if m:
        fmt = POSTER if "पोस्टर |" in m.group(0) else VIDEO
        return _LINE.sub(f"{MARK} {fmt[app]} | ", text, count=1)
    line = type_line(name or (DEFAULT_POSTER if poster else DEFAULT_VIDEO), app, poster)
    first, _, rest = text.partition("\n")
    return f"{first}\n{line}\n{rest}".rstrip() if first else line


def fit(body, app):
    """Asks in this app's own words; a line about another app's feature is dropped."""
    if app == "instagram":
        body = FOLLOW.sub(r"हमें Instagram पर फ़ॉलो \2", body)
    elif app == "youtube":
        body = re.sub(r"[^\n]*पेज को फ़ॉलो (करें|कीजिए)[^\n]*", YT_CTA, body)
        body = re.sub(r"(?<!प्लेलिस्ट में )Save कर लो", "प्लेलिस्ट में Save कर लो", body)
    keep = []
    for line in body.split("\n"):
        if FOREIGN[app].search(line):
            print(f"  {app}: left out a line that belongs to another app: {line[:70]}")
            continue
        keep.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(keep)).strip()


def problems(body, app):
    out = [] if has_type(body, app) else ["does not say what type of post it is"]
    m = FOREIGN[app].search(body)
    if m:
        out.append(f"asks for another app's feature: '{m.group(0)}'")
    return out
