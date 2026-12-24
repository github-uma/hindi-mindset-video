"""The standing rules, enforced in one place (see RULES.md).

Every caption goes through finalize() right before it is sent to Facebook,
Instagram or YouTube, so no post can go out without:
  * passing the family-safe check (the post is stopped if it fails),
  * links to all three accounts (added if missing),
  * the call to action that fits the app (added if missing):
      Facebook / Instagram: like + comment + follow
      YouTube:              like + comment + subscribe

`python rules.py` checks every script in content/ against the content rules
(family-safe, third-person business/money stories, script length). It runs
automatically on every pull request, so a broken rule is caught before merge.
"""
import json
import re
import sys
from pathlib import Path

import safety
from links import follow_links

ROOT = Path(__file__).resolve().parent

LIMIT = {"facebook": 60000, "instagram": 2200, "youtube": 4900}

CTA = {
    "facebook": "👍 लाइक करें, 💬 कमेंट में राय लिखें और ✅ पेज को फ़ॉलो करें",
    "instagram": "👍 लाइक करें, 💬 कमेंट में राय लिखें और ✅ हमें Instagram पर फ़ॉलो करें",
    "youtube": "👍 लाइक करें, 💬 कमेंट में राय लिखें और 🔔 चैनल को सब्सक्राइब करें",
}
NEEDS = {
    "facebook": ("लाइक", "कमेंट", "फ़ॉलो"),
    "instagram": ("लाइक", "कमेंट", "फ़ॉलो"),
    "youtube": ("लाइक", "कमेंट", "सब्सक्राइब"),
}
# Followers only get a ping for every post if they switch it on themselves
# (no app lets a Page force it), and shares by viewers are the biggest free
# reach lever, so every caption asks for both in the way that app works.
SHARE = {
    "facebook": "🔁 अपनों को शेयर करें और 🔔 पेज पर फ़ॉलो के बाद 'सभी पोस्ट' नोटिफ़िकेशन ऑन करें, ताकि कोई वीडियो न छूटे",
    "instagram": "🔁 Story में शेयर करें या दोस्तों को भेजें, और 🔔 प्रोफ़ाइल पर घंटी दबाकर पोस्ट/रील नोटिफ़िकेशन ऑन करें",
    "youtube": "🔁 दोस्तों को शेयर करें और 🔔 घंटी दबाकर 'सभी' चुनें, ताकि हर नया वीडियो आपको मिले",
}
LINKS_HEAD = "📲 हमें हर जगह फ़ॉलो करें:"

# Business and money stories are told about a named owner or shop, never "I".
FIRST_PERSON = re.compile(r"(?<![\u0900-\u097F])(मैं|मैंने|मेरा|मेरी|मेरे|मुझे|मुझसे)(?![\u0900-\u097F])")
THIRD_PERSON_CATEGORIES = {"strategy", "money"}
STRATEGY_MAX_CHARS = 600  # longer strategy stories run past the 89 s Reel limit


class RuleBroken(RuntimeError):
    pass


def _has_links(text):
    return "facebook.com/" in text and "instagram.com/" in text


def _split(text):
    """(body, account-links block, hashtag line); the last two may be empty."""
    tags = ""
    m = re.search(r"\n\s*((?:#\S+[ \t]*)+)\s*$", "\n" + text)
    if m:
        tags, text = m.group(1).strip(), ("\n" + text)[:m.start()].strip()
    links = ""
    cut = text.rfind(LINKS_HEAD)
    if cut >= 0:
        text, links = text[:cut].strip(), text[cut:].strip()
    return text, links, tags


def finalize(text, app):
    """Return the caption with every rule applied, or raise RuleBroken."""
    text = (text or "").strip()
    bad = safety.problems(text)
    if bad:
        raise RuleBroken(f"{app} caption failed the family-safe check: {bad}")
    # Don't ask Instagram/YouTube viewers to follow the Facebook Page.
    if app == "instagram":
        text = re.sub(r"(हमारे )?पेज को फ़ॉलो (करें|कीजिए)", r"हमें Instagram पर फ़ॉलो \2", text)
    elif app == "youtube":
        text = re.sub(r"(रोज़ ऐसी काम की बातों के लिए )?(हमारे )?पेज को फ़ॉलो (करें|कीजिए)[^\n]*",
                      CTA[app], text)
    body, links, tags = _split(text)
    if not all(w in body for w in NEEDS[app]):
        body = (body + "\n\n" + CTA[app]).strip()
    if "शेयर" not in body or "नोटिफ़िकेशन" not in body and "घंटी" not in body:
        body = (body + "\n" + SHARE[app]).strip()
    if not _has_links(links or body):
        links = follow_links()
    tail = "\n\n".join(x for x in (links, tags) if x)
    out = "\n\n".join(x for x in (body, tail) if x)
    limit = LIMIT[app]
    if len(out) > limit:  # shorten the story part, never the CTA, links or hashtags
        cta = ""
        for ask in (SHARE[app], CTA[app]):  # keep whichever asks end the body
            if body.endswith(ask):
                body, cta = body[:-len(ask)].rstrip(), (ask + "\n" + cta).strip()
        keep = "\n\n".join(x for x in (cta, tail) if x)
        room = limit - len(keep) - 3
        out = (body[:room].rstrip() + "…\n\n" + keep) if room > 0 else keep[:limit]
    return out


# ---------- content check (runs on every pull request) ----------

def _load(name):
    p = ROOT / "content" / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def _text(item):
    return json.dumps(item, ensure_ascii=False)


def check_content():
    import growth
    errors = []
    for t in _load("topics.json"):
        tid = t.get("id", "?")
        if safety.problems(_text(t)):
            errors.append(f"topics/{tid}: not family-safe {safety.problems(_text(t))}")
        cat = growth.category(t)
        spoken = " ".join(t.get("story") or []) + " " + " ".join(t.get("lines") or [])
        if cat in THIRD_PERSON_CATEGORIES and FIRST_PERSON.search(spoken):
            errors.append(f"topics/{tid}: {cat} story must be third person "
                          f"(found '{FIRST_PERSON.search(spoken).group(0)}')")
        spoken_len = len("".join((t.get("story") or []) + (t.get("why") or [])))
        if cat in ("strategy", "samaj") and spoken_len > STRATEGY_MAX_CHARS:
            errors.append(f"topics/{tid}: {cat} story is over {STRATEGY_MAX_CHARS} characters")
        if cat == "samaj":  # history stays neutral: nothing that could hurt any community
            hits = safety.sensitive(" ".join([t["title"], *t["lines"], *(t.get("story") or [])]))
            if hits:
                errors.append(f"topics/{tid}: history script uses sensitive words {hits}")
        if not t.get("source"):
            errors.append(f"topics/{tid}: no research source")
    for name in ("stories.json", "bhajans.json", "quotes.json"):
        for i, item in enumerate(_load(name)):
            if safety.problems(_text(item)):
                key = item.get("id", i) if isinstance(item, dict) else i
                errors.append(f"{name}/{key}: not family-safe {safety.problems(_text(item))}")
    import serial
    errors += serial.problems()
    import hooks  # rule 11: every item opens with a short, strong hook
    errors += [f"hooks: {p}" for p in hooks.problems()]
    for app in CTA:  # the caption gate itself
        out = finalize("टेस्ट #Test", app)
        if not (_has_links(out) and all(w in out for w in NEEDS[app])):
            errors.append(f"finalize() misses links or CTA for {app}")
    return errors


if __name__ == "__main__":
    errs = check_content()
    for e in errs:
        print("RULE BROKEN:", e)
    print(f"{len(errs)} problem(s)" if errs else "All content follows the rules.")
    sys.exit(1 if errs else 0)
