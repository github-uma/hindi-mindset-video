"""Measure songs of Instagram's free library, to pick calm ones with Hindi (or
Urdu, Punjabi, Pahari) singing for the sher posters. Prints numbers only; the
audio is thrown away. Run through samples.yml (input songs = "rate:ID,ID,...").

calm     lower is calmer: how strong the beats are in the first 20 seconds
bright   lower is softer (spectral centroid, Hz)
sung     share of the first 20 seconds with a voice in it
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main():
    import librosa
    import numpy as np
    import requests
    from faster_whisper import WhisperModel
    from instagram import _get, ig_user_id
    ig = ig_user_id()
    model = WhisperModel("small", compute_type="int8")
    for sid in sys.argv[1].split(","):
        try:
            a = _get(sid, user_id=ig)
            a = a.get("audio") or a
            a = a[0] if isinstance(a, list) else a
            with tempfile.TemporaryDirectory() as tmp:
                raw, wav = os.path.join(tmp, "a"), os.path.join(tmp, "a.wav")
                Path(raw).write_bytes(requests.get(a["download_url"], timeout=60).content)
                subprocess.run(["ffmpeg", "-loglevel", "error", "-i", raw, "-t", "20", "-ac", "1", "-ar", "22050", wav], check=True)
                y, sr = librosa.load(wav, sr=None)
                segs, info = model.transcribe(librosa.resample(y, orig_sr=sr, target_sr=16000), vad_filter=True)
                sung = sum(s.end - s.start for s in segs) / 20
            y = y / (np.abs(y).max() + 1e-9)
            harm, perc = librosa.effects.hpss(y)
            print(json.dumps({"id": sid, "title": a.get("title"), "artist": a.get("display_artist"),
                              "calm": round(float((perc ** 2).sum() / ((harm ** 2).sum() + 1e-9)), 3),
                              "bright": int(librosa.feature.spectral_centroid(y=y, sr=sr).mean()),
                              "bpm": int(np.atleast_1d(librosa.beat.beat_track(y=y, sr=sr)[0])[0]),
                              "lang": info.language, "sure": round(info.language_probability, 2),
                              "sung": round(min(sung, 1), 2)}, ensure_ascii=False), flush=True)
        except Exception as exc:
            print(json.dumps({"id": sid, "error": f"{type(exc).__name__}: {str(exc).split('http')[0][:120]}"}), flush=True)


if __name__ == "__main__":
    main()
