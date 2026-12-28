"""The standing rules, enforced in one place (see RULES.md).

Every caption goes through finalize() right before it is sent to Facebook,
Instagram or YouTube, so no post can go out without:
  * passing the family-safe check (the post is stopped if it fails),
  * links to all three accounts (added if missing),
  * the call to action that fits the app (added if missing):
      Facebook / Instagram: like + comment + follow
      YouTube:              like + comment + subscribe
  * a line saying what type of video or poster it is (apps.py),
  * only asks for features of the app it is on (apps.py).

`python rules.py` checks every script in content/ against the content rules
(family-safe, third-person business/money stories, script length). It runs
automatically on every pull request, so a broken rule is caught before merge.
"""
import json
import re
import sys
from pathlib import Path

import apps
import safety
from links import HEAD, current, follow_links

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
    "facebook": "🔁 अपनों को शेयर करें और 🔔 पेज को फ़ॉलो करके बेल आइकन वाला नोटिफ़िकेशन ऑन करें ('सभी पोस्ट' चुनें), ताकि कोई वीडियो न छूटे",
    "instagram": "🔁 Story में शेयर करें या दोस्तों को भेजें, और 🔔 प्रोफ़ाइल पर बेल आइकन दबाकर पोस्ट और रील के नोटिफ़िकेशन ऑन करें",
    "youtube": "🔁 दोस्तों को शेयर करें और 🔔 बेल आइकन दबाकर 'सभी' नोटिफ़िकेशन ऑन करें, ताकि हर नया वीडियो आपको मिले",
}
LINKS_HEADS = (HEAD, "📲 हमारे सभी अकाउंट:", "📲 हमें हर जगह फ़ॉलो करें:")  # older ones: posts already queued

# Business and money stories are told about a named owner or shop, never "I".
FIRST_PERSON = re.compile(r"(?<![\u0900-\u097F])(मैं|मैंने|मेरा|मेरी|मेरे|मुझे|मुझसे)(?![\u0900-\u097F])")
THIRD_PERSON_CATEGORIES = {"strategy", "money"}
STRATEGY_MAX_CHARS = 600  # longer strategy stories run past the 89 s Reel limit


class RuleBroken(RuntimeError):
    pass


def _has_links(text):
    return all(x in text for x in ("facebook.com/", "instagram.com/", "youtube.com/"))


def _split(text):
    """(body, account-links block, hashtag line); the last two may be empty."""
    tags = ""
    m = re.search(r"\n\s*((?:#\S+[ \t]*)+)\s*$", "\n" + text)
    if m:
        tags, text = m.group(1).strip(), ("\n" + text)[:m.start()].strip()
    links = ""
    cut = max(text.rfind(h) for h in LINKS_HEADS)
    if cut >= 0:
        text, links = text[:cut].strip(), text[cut:].strip()
    return text, links, tags


def finalize(text, app, kind=None, poster=False):
    """Return the caption with every rule applied, or raise RuleBroken.
    kind / poster: the type to name if the caption doesn't say it yet."""
    text = current(apps.nfc(text).strip())  # queued posts may carry an old Page link
    bad = safety.problems(text)
    if bad:
        raise RuleBroken(f"{app} caption failed the family-safe check: {bad}")
    body, links, tags = _split(text)
    body = apps.fit(apps.with_type(body, app, kind, poster), app)
    if app != "youtube":
        tags = " ".join(t for t in tags.split() if t.lower() != "#shorts")
    if not all(w in body for w in NEEDS[app]):
        body = (body + "\n\n" + CTA[app]).strip()
    if "शेयर" not in body or "बेल आइकन" not in body:
        body = (body + "\n" + SHARE[app]).strip()
    wrong = apps.problems(body, app)
    if wrong:
        raise RuleBroken(f"{app} caption: {wrong}")
    if not _has_links(links) or HEAD not in links:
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


def _captions():
    """(name, app, caption) for every script, exactly as it would be posted."""
    import bhajan
    import growth
    import hooks
    import make_video as mv
    import poster
    import serial
    import yt_short
    for t in _load("topics.json"):
        t = dict(growth.with_hook(t, 0), _series=growth.series_title(t, 1))
        yield f"topics/{t['id']}", "video", mv.build_description(t), yt_short.description(t)
    for t in _load("stories.json"):
        text = mv.build_description(hooks.apply(t, "kahani"))
        yield f"stories/{t['id']}", "video", text, text
    for b in _load("bhajans.json"):
        yield f"bhajans/{b['id']}", "video", bhajan.caption(b), bhajan.yt_description(b)
    import ghazal
    for g in ghazal.posters():
        yield f"ghazals/{g['id']}", "video", ghazal.caption(g), ghazal.yt_description(g)
    for s in serial.serials():
        for n in range(1, len(s["parts"]) + 1):
            link = "https://www.facebook.com/reel/1" if n > 1 else ""
            yield (f"serials/{s['id']}/{n}", "video", mv.build_description(serial.topic_for(s, n, prev_link=link)),
                   serial.youtube_text(serial.topic_for(s, n, "youtube"))[1])
    for i, q in enumerate(_load("quotes.json")):
        yield f"quotes/{i}", "poster", poster.caption(dict(q, kind="truth", label=hooks.card_label(i))), None
    import riddle
    from datetime import date, timedelta
    every = riddle.load()
    for i, r in enumerate(every):
        day = date(2026, 12, 28) + timedelta(days=i)
        yield (f"riddles/{r['id']}", "video", riddle.caption(r, day, prev=every[i - 1]),
               riddle.description(r, day, every[i - 1]))


def check_captions():
    """Every script's caption on every app: type line, own app's words, links, CTA."""
    try:
        import make_video  # noqa: F401  (needs Pillow; the quick check runs without it)
    except ImportError as exc:
        print(f"Caption check skipped ({exc})")
        return []
    errors = []
    for key, fmt, meta_text, yt_text in _captions():
        for app in CTA:
            raw = yt_text if app == "youtube" else meta_text
            if raw is None:
                continue
            if app == "instagram":
                import instagram
                raw = instagram.ig_caption(raw)
            errors += [f"{key} ({app}): {p}" for p in caption_problems(raw, app, fmt)]
    return errors


def caption_problems(raw, app, fmt="video"):
    raw = apps.nfc(raw)
    if not apps._LINE.search(raw):
        return ["the caption maker does not name the type"]
    try:
        out = finalize(raw, app)
    except RuleBroken as exc:
        return [str(exc)]
    body, links, tags = _split(out)
    bad = []
    if apps.type_line("", app, fmt == "poster") not in out:
        bad.append("wrong type line")
    if not _has_links(links):
        bad.append("a link to one of our accounts is missing")
    if not all(w in body for w in NEEDS[app]):
        bad.append(f"must ask for {', '.join(NEEDS[app])}")
    if "बेल आइकन" not in body or "नोटिफ़िकेशन" not in body:
        bad.append("does not ask for bell notifications")
    if "?" not in body:
        bad.append("asks viewers no question")
    if not tags:
        bad.append("no hashtags")
    if len(out) > LIMIT[app] or "…\n\n" in out:
        bad.append(f"too long for {app}")
    return bad


def check_videos():
    """What the videos say and show at the end, per app."""
    try:
        import bhajan
        import ghazal
        import make_video as mv
        import riddle
        import yt_short
    except ImportError:
        return []
    import serial
    import story_daily
    # Facebook and Instagram get the same file, so its words must fit both.
    said = [("facebook", mv.outro_text({})), ("facebook", bhajan.FB_CTA), ("facebook", ghazal.CTA), ("youtube", ghazal.YT_CTA), *[(app, f"{riddle.ASKS} {riddle.JOIN[cut]}") for app, cut in (("facebook", "fb"), ("youtube", "yt"))], ("facebook", story_daily.OUTRO),
            ("youtube", yt_short.SUBSCRIBE), ("youtube", bhajan.YT_CTA), ("youtube", story_daily.YT_OUTRO),
            *[(app, serial.topic_for(s, 1, app)["_slides"][-1][1])
              for s in serial.serials() for app in ("facebook", "youtube")]]
    errors = []
    for app, text in said:
        text = apps.nfc(text)
        for a in (("facebook", "instagram") if app == "facebook" else ("youtube",)):
            if apps.FOREIGN[a].search(text) or NEEDS[a][-1] not in text or NEEDS[a][0] not in text:
                errors.append(f"video ending does not fit {a}: {text}")
        if "बेल आइकन" not in text or "नोटिफ़िकेशन ऑन" not in text:
            errors.append(f"video ending does not ask for bell notifications ({app}): {text}")
    return errors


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
        if cat in ("strategy", "samaj", "law") and spoken_len > STRATEGY_MAX_CHARS:
            errors.append(f"topics/{tid}: {cat} story is over {STRATEGY_MAX_CHARS} characters")
        if cat in ("samaj", "law"):  # history and court cases stay neutral: nothing that could hurt any community
            hits = safety.sensitive(" ".join([t["title"], *t["lines"], *(t.get("story") or [])]))
            if hits:
                errors.append(f"topics/{tid}: {cat} script uses sensitive words {hits}")
        if cat == "law" and not (t.get("source_url") or "").startswith("https://"):
            errors.append(f"topics/{tid}: law case has no link to the judgment")
        if not t.get("source"):
            errors.append(f"topics/{tid}: no research source")
        if "?" not in (t.get("question") or ""):
            errors.append(f"topics/{tid}: no question of its own for the viewers")
        if cat not in apps.VIDEO_TYPES:
            errors.append(f"topics/{tid}: category '{cat}' has no type name in apps.py")
    for name in ("stories.json", "bhajans.json", "quotes.json"):
        for i, item in enumerate(_load(name)):
            if safety.problems(_text(item)):
                key = item.get("id", i) if isinstance(item, dict) else i
                errors.append(f"{name}/{key}: not family-safe {safety.problems(_text(item))}")
    import serial
    errors += serial.problems()
    import hooks  # rule 11: every item opens with a short, strong hook
    errors += [f"hooks: {p}" for p in hooks.problems()]
    try:
        import ghazal
        errors += ghazal.problems()
    except ImportError as exc:  # needs Pillow; the quick check runs without it
        print(f"Sher check skipped ({exc})")
    try:
        import riddle
        errors += [f"riddles/{r['id']}: {p}" for r in riddle.load() for p in riddle.problems(r)]
    except ImportError as exc:  # needs Pillow
        print(f"Riddle check skipped ({exc})")
    errors += check_captions() + check_videos()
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
