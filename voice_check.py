"""One-off: for every dotted (nukta) word in the scripts, say its real script line
as written and with the dot removed, and let Whisper report which one comes
through. Temporary; not part of the pipeline."""
import asyncio, glob, json, re, subprocess
from pathlib import Path
import numpy as np
from faster_whisper import WhisperModel

out = Path("voice_check"); out.mkdir(exist_ok=True)
NUK = "\u093c"
def plain(s): return s.replace(NUK, "")
def strings(x):
    if isinstance(x, str): yield x
    elif isinstance(x, list):
        for y in x: yield from strings(y)
    elif isinstance(x, dict):
        for y in x.values(): yield from strings(y)
lines = []
for f in sorted(glob.glob("content/*.json")):
    for s in strings(json.load(open(f, encoding="utf-8"))):
        for part in re.split(r"(?<=[।?!])\s+", s):
            if 3 <= len(part.split()) <= 14 and not part.startswith("#"):
                lines.append(part)
words = {}
for ln in lines:
    for w in re.findall(r"[\u0900-\u097F]+", ln):
        if re.search(r"[कखगजफ]" + NUK, w) and w not in words:
            words[w] = ln
print(len(words), "words")
m = WhisperModel("medium", device="cpu", compute_type="int8")
voice = "hi-IN-MadhurNeural"

async def save(text, path):
    import edge_tts
    await edge_tts.Communicate(text, voice, rate="+10%", pitch="-2Hz").save(str(path))

def hear(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
                         check=True, capture_output=True).stdout
    segs, _ = m.transcribe(np.frombuffer(raw, np.int16).astype(np.float32) / 32768, language="hi", beam_size=5)
    return plain(" ".join(s.text.strip() for s in segs))

def ok(word, heard):
    t = plain(word).replace("ं", "").replace("ँ", "")
    return t in heard.replace("ं", "").replace("ँ", "").replace("ह्", "ह")

res, fixes = [], {}
for w, ln in words.items():
    a, b = out / "a.mp3", out / "b.mp3"
    for attempt in range(3):
        try:
            asyncio.run(save(ln, a)); asyncio.run(save(ln.replace(w, plain(w)), b)); break
        except Exception as e:
            print("tts retry", e)
    ha, hb = hear(a), hear(b)
    oa, ob = ok(w, ha), ok(w, hb)
    res.append({"word": w, "line": ln, "dotted_ok": oa, "plain_ok": ob, "heard_dotted": ha, "heard_plain": hb})
    if not oa and ob:
        fixes[w] = plain(w)
    print(f"{w}: dotted={'ok' if oa else 'BAD'} plain={'ok' if ob else 'BAD'}", flush=True)
(out / "results.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
(out / "fixes.json").write_text(json.dumps(fixes, ensure_ascii=False, indent=1), encoding="utf-8")
for p in out.glob("*.mp3"): p.unlink()
print("FIXES", json.dumps(fixes, ensure_ascii=False))
