"""One-off: which spelling of फ़र्क does the voice say clearly, and at what speed.
Whisper transcribes each take. Temporary; not part of the pipeline."""
import asyncio, os, subprocess
from pathlib import Path
import numpy as np
import make_video as mv
from faster_whisper import WhisperModel

out = Path("voice_check"); out.mkdir(exist_ok=True)
voice = "hi-IN-MadhurNeural"
frames = ["इन दोनों में बहुत बड़ा {w} है।", "एक साल में यही छोटे कदम बड़ा {w} बना देते हैं।", "{w} सिर्फ़ सोच का है।"]
words = ["फ़र्क", "फर्क", "फ़रक", "फरक", "फ़र्क़"]
m = WhisperModel("medium", device="cpu", compute_type="int8")

def hear(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
                         check=True, capture_output=True).stdout
    segs, _ = m.transcribe(np.frombuffer(raw, np.int16).astype(np.float32) / 32768, language="hi", beam_size=5)
    return " ".join(s.text.strip() for s in segs)

async def save(text, path, rate):
    import edge_tts
    await edge_tts.Communicate(text, voice, rate=rate, pitch="-2Hz").save(str(path))

rep = []
for rate in ("+0%", "+10%"):
    for i, w in enumerate(words):
        text = " ".join(f.format(w=w) for f in frames)
        p = out / f"r{rate[1:-1]}_{i}.mp3"
        asyncio.run(save(text, p, rate))
        rep.append(f"rate {rate} | {w} | heard: {hear(p)}")
        print(rep[-1], flush=True)
(out / "report.txt").write_text("\n".join(rep), encoding="utf-8")
