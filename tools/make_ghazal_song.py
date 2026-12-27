"""Sing a public-domain ghazal to a new melody with ACE-Step 1.5 (open source,
MIT, runs free on GitHub's own machine: no account, key or limit).

Only for words out of copyright (Ghalib died in 1869). The melody is the
model's own. Never name a singer in STYLE and never pass a recording in.

    python tools/make_ghazal_song.py hazaron,dil-e-nadaan --seeds 11,12

Writes <song>_<seed>.mp3 and a .txt beside it that says how much of the
verse a speech recogniser understood (heard, 0 to 1). That is only a check of
the words. Whether the singing is good enough is for a person to decide.
"""
import argparse
import difflib
import json
import os
import re
import subprocess
from pathlib import Path

STYLE = ("classic Urdu Hindi ghazal, slow and intimate, warm deep mature male voice, soft and "
         "sincere, close microphone, clear pronunciation, gentle harmonium, soft tabla, santoor "
         "and acoustic guitar, sparse arrangement, soulful, live studio recording")
SONGS = {  # all by Ghalib: only his own words
    "hazaron": ("हज़ारों ख़्वाहिशें ऐसी कि हर ख़्वाहिश पे दम निकले",
                "बहुत निकले मिरे अरमान लेकिन फिर भी कम निकले"),
    "dil-e-nadaan": ("दिल-ए-नादाँ तुझे हुआ क्या है",
                     "आख़िर इस दर्द की दवा क्या है"),
    "aah": ("आह को चाहिए इक उम्र असर होते तक",
            "कौन जीता है तिरी ज़ुल्फ़ के सर होते तक"),
    "har-ek-baat": ("हर एक बात पे कहते हो तुम कि तू क्या है",
                    "तुम्हीं कहो कि ये अंदाज़-ए-गुफ़्तुगू क्या है"),
}


def plain(text):
    """Letters only, without nuqta, so spelling does not count as a mistake."""
    text = text.replace("\u093c", "").replace("ँ", "ं")
    return re.sub(r"[^\u0900-\u0963]", "", text)


def heard(model, path, lines):
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                         check=True, capture_output=True).stdout
    segs = list(model.transcribe(np.frombuffer(raw, np.float32), language="hi")[0])
    said = " ".join(s.text.strip() for s in segs)
    goal, got = plain("".join(lines)), plain(said)
    same = sum(b.size for b in difflib.SequenceMatcher(None, goal, got, autojunk=False).get_matching_blocks())
    return round(same / len(goal), 2), round(segs[0].start, 1) if segs else None, said


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("songs")
    ap.add_argument("--seeds", default="11,12")
    ap.add_argument("--secs", type=float, default=45)
    ap.add_argument("--out", default="samples/songs")
    ap.add_argument("--models", default="checkpoints")
    a = ap.parse_args()
    from acestep.handler import AceStepHandler
    from acestep.inference import GenerationConfig, GenerationParams, generate_music
    from acestep.llm_inference import LLMHandler
    from acestep.model_downloader import ensure_main_model
    models, out = Path(a.models).resolve(), Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    print(ensure_main_model(models), flush=True)
    os.environ["ACESTEP_CHECKPOINTS_DIR"] = str(models)
    dit, llm = AceStepHandler(), LLMHandler()
    print(dit.initialize_service(project_root=str(models.parent), config_path="acestep-v15-turbo", device="cpu"), flush=True)
    print(llm.initialize(str(models), "acestep-5Hz-lm-1.7B", backend="pt", device="cpu"), flush=True)
    made = []
    for name in a.songs.split(","):
        one, two = SONGS[name]
        lyrics = f"[Intro - harmonium]\n\n[Verse]\n{one}\n{one}\n{two}\n\n[Outro]"
        for seed in map(int, a.seeds.split(",")):
            res = generate_music(dit, llm, GenerationParams(
                caption=STYLE, lyrics=lyrics, vocal_language="hi", bpm=66, duration=a.secs,
                inference_steps=8, shift=3.0, seed=seed, thinking=True,
                use_cot_caption=False, use_cot_language=False),
                GenerationConfig(batch_size=1, use_random_seed=False, seeds=[seed], audio_format="wav"),
                save_dir=str(out / "raw"))
            if not res.success:
                print(name, seed, res.error, flush=True)
                continue
            path = out / f"{name}_{seed}.mp3"
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", res.audios[0]["path"],
                            "-af", "loudnorm=I=-15:TP=-1.5", "-ar", "48000", "-b:a", "256k", str(path)], check=True)
            made.append((path, name, seed))
            print("made", path, flush=True)
    del dit, llm
    if not made:
        raise SystemExit("no song was made")
    from faster_whisper import WhisperModel
    model = WhisperModel("large-v3", compute_type="int8")
    for path, name, seed in made:
        score, start, said = heard(model, path, SONGS[name])
        line = json.dumps({"song": name, "seed": seed, "heard": score, "starts": start, "said": said}, ensure_ascii=False)
        print(line, flush=True)
        path.with_suffix(".txt").write_text(line + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
