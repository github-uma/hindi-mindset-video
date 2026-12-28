"""When each line of our songs is sung, to choose clips for content/songs.json.

    python tools/time_songs.py assets/songs/*.m4a     # needs faster-whisper
"""
import json
import subprocess
import sys


def main():
    import numpy as np
    from faster_whisper import WhisperModel
    model = WhisperModel("large-v3", compute_type="int8")
    for path in sys.argv[1:]:
        raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                             check=True, capture_output=True).stdout
        for s in model.transcribe(np.frombuffer(raw, np.float32), language="hi", word_timestamps=True,
                                  condition_on_previous_text=False)[0]:
            print(json.dumps({"song": path, "from": round(s.words[0].start, 1) if s.words else round(s.start, 1),
                              "to": round(s.words[-1].end, 1) if s.words else round(s.end, 1), "text": s.text.strip()},
                             ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
