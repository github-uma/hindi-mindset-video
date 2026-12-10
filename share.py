"""Daily share helper (nothing is sent automatically).

- share/latest.txt: a fresh Hindi share message, picked at random from many
  templates, never one of the last 12 used.
- share/today_contacts.txt: a few names from share/contacts.txt to ask today,
  chosen at random among the people asked least recently, each with their own
  message. Picked once per day.

Fill share/contacts.txt with one friend or group name per line (lines starting
with # are ignored). Keep the repo private.
"""
import json
import os
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIR = ROOT / "share"
STATE = DIR / "share_state.json"
IST = timezone(timedelta(hours=5, minutes=30))
RECENT = 12

TEMPLATES = [
    "आज की वीडियो में एक कमाल की बात है: \"{title}\" — देखकर बताइए कैसी लगी 🙏\n{link}",
    "{name}, 1 मिनट की यह वीडियो ज़रूर देखिए: \"{title}\" 👇\n{link}\nअच्छी लगे तो आगे भी भेजिए 🙂",
    "यह बात मुझे बहुत काम की लगी: \"{title}\"\n{link}\nआपकी राय ज़रूर बताइए!",
    "क्या आप यह जानते थे? \"{title}\" 🤔\n{link}\nपेज को फ़ॉलो करके सपोर्ट कीजिए 🙏",
    "{name}, आपके लिए एक छोटी-सी सीख: \"{title}\"\n{link}",
    "आज की सीख: \"{title}\" ✨\n{link}\nदोस्तों के साथ शेयर करेंगे तो बहुत अच्छा लगेगा।",
    "बिज़नेस और ज़िंदगी, दोनों के लिए काम की बात 👇\n\"{title}\"\n{link}",
    "मैंने रिसर्च पर आधारित हिंदी वीडियो बनाना शुरू किया है। आज का विषय: \"{title}\"\n{link}\nफ़ॉलो करके हौसला बढ़ाइए 🙏",
    "{name}, एक मिनट निकालकर यह देखिए, पसंद आएगी: \"{title}\"\n{link}",
    "दिमाग कैसे काम करता है? आज की वीडियो: \"{title}\" 🧠\n{link}",
    "यह वीडियो उन सबके लिए है जो आगे बढ़ना चाहते हैं: \"{title}\"\n{link}\nशेयर ज़रूर करें 🙏",
    "छोटी वीडियो, बड़ी बात 👉 \"{title}\"\n{link}",
    "{name}, आपकी राय मेरे लिए मायने रखती है। यह वीडियो देखकर बताइए: \"{title}\"\n{link}",
    "आज का Psychology Fact: \"{title}\"\n{link}\nकमेंट में बताइए आप सहमत हैं या नहीं 👇",
    "अपने परिवार और दोस्तों के साथ ज़रूर शेयर कीजिए: \"{title}\" 💡\n{link}",
    "रोज़ एक नई सीख, आज की: \"{title}\"\n{link}\nपेज फ़ॉलो कर लीजिए, रोज़ मिलेगी 🙂",
    "सोचिए और सीखिए 👉 \"{title}\"\n{link}",
    "{name}, यह वाली वीडियो आपको ज़रूर पसंद आएगी: \"{title}\"\n{link}",
    "पढ़ाई, काम या बिज़नेस, हर जगह काम आने वाली बात: \"{title}\"\n{link}",
    "आज मैंने यह सीखा, आप भी देखिए: \"{title}\" 📚\n{link}",
    "सिर्फ़ 1 मिनट: \"{title}\"\n{link}\nलाइक और शेयर से बहुत मदद मिलेगी 🙏",
    "{name}, आपके ग्रुप में भी शेयर कर दीजिए अगर अच्छी लगे: \"{title}\"\n{link}",
    "रिसर्च क्या कहती है? आज की वीडियो: \"{title}\" 🔍\n{link}",
    "यह बात हर किसी को पता होनी चाहिए: \"{title}\"\n{link}",
    "मन की बात, विज्ञान के साथ 👉 \"{title}\"\n{link}\nफ़ॉलो करके साथ जुड़िए 🙏",
    "{name}, नमस्ते! आज की नई वीडियो: \"{title}\"\n{link}\nदेखकर एक कमेंट ज़रूर कीजिए 🙂",
    "सफल लोग यह बात जानते हैं: \"{title}\" 💪\n{link}",
    "आज की वीडियो आपके काम आ सकती है: \"{title}\"\n{link}",
    "हिंदी में सीखिए, आसान भाषा में: \"{title}\"\n{link}",
    "{name}, इसे देखिए और किसी एक दोस्त को भेजिए जिसे इसकी ज़रूरत है: \"{title}\"\n{link}",
]


def _load():
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {"recent_templates": [], "last_asked": {}, "contacts_day": ""}


def _pick_template(state, rng):
    choices = [i for i in range(len(TEMPLATES)) if i not in state["recent_templates"]]
    i = rng.choice(choices)
    state["recent_templates"] = (state["recent_templates"] + [i])[-RECENT:]
    return TEMPLATES[i]


def _fill(tpl, title, link, name=""):
    text = tpl.format(title=title, link=link or "", name=name or "नमस्ते")
    return "\n".join(ln for ln in text.splitlines() if ln.strip()) + "\n"


def contacts():
    f = DIR / "contacts.txt"
    if not f.exists():
        return []
    return [ln.strip() for ln in f.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.strip().startswith("#")]


def write_share_files(title, link, per_day=None):
    rng = random.Random()
    DIR.mkdir(exist_ok=True)
    state = _load()
    (DIR / "latest.txt").write_text(_fill(_pick_template(state, rng), title, link), encoding="utf-8")

    today = datetime.now(IST).date().isoformat()
    people = contacts()
    if people and state.get("contacts_day") != today:
        n = per_day or int(os.environ.get("SHARE_PER_DAY", "3"))
        # Least recently asked first; random order among equals.
        rng.shuffle(people)
        people.sort(key=lambda p: state["last_asked"].get(p, ""))
        chosen = people[:n]
        out = [f"आज इनसे शेयर करने को कहिए ({today}):", ""]
        for p in chosen:
            out += [f"👉 {p}", _fill(_pick_template(state, rng), title, link, p)]
            state["last_asked"][p] = today
        (DIR / "today_contacts.txt").write_text("\n".join(out), encoding="utf-8")
        state["contacts_day"] = today
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
