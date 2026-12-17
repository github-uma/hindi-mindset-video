"""One-off: compare the old voice (rate -8% then stretched 1.3x) with the new one
(spoken at +10% by the voice itself), and transcribe both with Whisper to see
which words come through. Temporary; not part of the pipeline."""
import asyncio, json, os, subprocess, sys
from pathlib import Path
import make_video as mv

out = Path("voice_check"); out.mkdir(exist_ok=True)
topics = json.load(open("content/topics.json", encoding="utf-8"))
lines = []
for t in topics:
    st = t.get("story") or []
    if any("र्क" in x for x in st):
        lines = st[:6]; break
lines += ["इन दोनों में बहुत बड़ा फ़र्क है।", "फर्क सिर्फ़ सोच का है।"]
voice = "hi-IN-MadhurNeural"

async def save(text, path, rate, pitch):
    import edge_tts
    await edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(path)

full = " ".join(l.rstrip("।.!?") + "।" for l in lines)
asyncio.run(save(full, str(out / "old_raw.mp3"), "-8%", "-2Hz"))
mv.run(["ffmpeg", "-y", "-i", str(out / "old_raw.mp3"), "-af", "atempo=1.3", "-ar", "48000", str(out / "old.wav")])
parts = mv.narrate(lines, out, voice)
assert parts, "narrate failed"
lst = out / "list.txt"
lst.write_text("".join(f"file '{Path(p).resolve()}'\n" for p in parts))
mv.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out / "new_joined.wav")])
mv.run(["ffmpeg", "-y", "-i", str(out / "narration.mp3"), "-ar", "48000", str(out / "new.wav")])

from faster_whisper import WhisperModel
m = WhisperModel(os.environ.get("WMODEL", "medium"), device="cpu", compute_type="int8")
rep = ["SCRIPT:\n" + "\n".join(lines) + "\n"]
for name in ("old.wav", "new.wav", "new_joined.wav"):
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(out / name), "-f", "s16le", "-ac", "1",
                          "-ar", "16000", "-"], check=True, capture_output=True).stdout
    audio = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
    segs, _ = m.transcribe(audio, language="hi", beam_size=5)
    txt = " ".join(s.text.strip() for s in segs)
    rep.append(f"{name} ({mv.duration(str(out / name)):.1f}s):\n{txt}\n")
(out / "report.txt").write_text("\n".join(rep), encoding="utf-8")
print("\n".join(rep))
for p in out.iterdir():
    if p.name not in ("old.wav", "new.wav", "new_joined.wav", "report.txt"):
        p.unlink()
for n in ("old", "new", "new_joined"):
    mv.run(["ffmpeg", "-y", "-i", str(out / f"{n}.wav"), "-b:a", "128k", str(out / f"{n}.mp3")])
    (out / f"{n}.wav").unlink()
