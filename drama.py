"""Radio-drama sound for a story serial (user ask, Dec 26 2026: "sunane ka audio
bahut interesting hona chahiye").

A narrator tells the story and the people in it speak for themselves, each with a
voice of their own, over sound effects and suspense music. The words come from the
free edge-tts voices; every effect and all the music is made here with numpy
(nothing downloaded, so there are no costs and no copyright claims).

Marks inside a script line (content/serials.json):
    {hero:...}    these words are spoken by that character (CAST)
    [thunder]     this sound starts here (SOUNDS)
serial.plain() gives the line as viewers read it, without the marks.

    python drama.py --sounds out.wav     # every sound effect, one after the other
"""
import argparse
import asyncio
import hashlib
import re
import shutil
import subprocess
import tempfile
import time
import wave
from pathlib import Path

import numpy as np

import music
from serial import MARK, plain

SR = music.SR
MADHUR, SWARA = "hi-IN-MadhurNeural", "hi-IN-SwaraNeural"

# voice, speed change (%), pitch (Hz), size (below 1 = bigger, deeper person), room
CAST = {
    "hero": (MADHUR, 0, 0, 1.05, None),       # वीरेंद्र सिंह
    "tej": (MADHUR, 8, 4, 1.10, None),        # तेजसिंह, देवीसिंह
    "ck": (SWARA, -4, 2, 1.0, None),          # चंद्रकांता
    "chapla": (SWARA, 8, 4, 1.07, None),      # चपला
    "van": (SWARA, -10, -4, 0.96, "hall"),    # वनकन्या
    "maid": (SWARA, 0, 8, 1.10, None),
    "hag": (SWARA, -10, -10, 0.86, "shake"),  # बुढ़िया
    "kroor": (MADHUR, -2, -4, 0.94, None),    # क्रूर सिंह
    "shiv": (MADHUR, -8, -8, 0.90, "hall"),   # शिवदत्त
    "king": (MADHUR, 0, -2, 0.95, "hall"),    # जयसिंह
    "spy": (MADHUR, 6, 6, 1.06, None),
    "shadow": (MADHUR, -4, -10, 0.88, "echo"),
    "yogi": (MADHUR, -8, -8, 0.89, "echo"),
}
# How the narrator speaks: (speed change, pitch) per kind of line and per mood.
LINE = {"open": (0, -4), "recap": (12, 0), "story": (6, -1), "cliff": (-4, -5), "end": (12, 0)}
MOOD_SPEED = {"battle": 6, "tense": 4, "night": 0, "forest": 0, "cave": -2, "wonder": -2,
              "sad": -4, "tender": -4}
# Silence after a line of each kind; the cliffhanger also gets one before it.
GAP = {"open": 0.45, "recap": 0.35, "story": 0.30, "cliff": 0.75, "end": 0.5}
BEFORE_CLIFF = 0.45
BETWEEN_SPEAKERS = 0.10
MAX_BOOST = 14  # % faster at most when a part would run over its limit


def events(text):
    """[("say", who, words) or ("sound", name, None), ...] in the order they are heard."""
    out, pos = [], 0
    for m in MARK.finditer(text):
        out.append(("say", "narrator", text[pos:m.start()]))
        out.append(("sound", m.group(3), None) if m.group(3) else ("say", m.group(1), m.group(2)))
        pos = m.end()
    out.append(("say", "narrator", text[pos:]))
    return [(k, a, b.strip() if b else b) for k, a, b in out
            if k == "sound" or re.search(r"[\u0900-\u097F\w]", b)]


def problems(text, mood="night"):
    bad = [f"unknown voice {a}" for k, a, _ in events(text) if k == "say" and a not in CAST and a != "narrator"]
    bad += [f"unknown sound {a}" for k, a, _ in events(text) if k == "sound" and a not in SOUNDS]
    if re.search(r"[{}\[\]]", plain(text)):
        bad.append("broken voice or sound mark")
    return bad + ([] if mood in MOODS else [f"unknown mood {mood}"])


# ---------- sound effects (mono, SR) ----------

def _noise(sec, seed=1):
    return np.random.default_rng(seed).normal(0, 1, int(sec * SR))


def _band(x, lo, hi):
    f = np.fft.rfft(x)
    fr = np.fft.rfftfreq(len(x), 1 / SR)
    keep = 1 / (1 + (fr / hi) ** 6) * (1 - 1 / (1 + (fr / max(lo, 1)) ** 6))
    return np.fft.irfft(f * keep, len(x))


def _env(sec, attack, decay):
    t = np.arange(int(sec * SR)) / SR
    return np.minimum(t / attack, 1) * np.exp(-np.maximum(t - attack, 0) / decay)


def _tone(sec, f0, f1, decay):
    t = np.arange(int(sec * SR)) / SR
    f = f1 + (f0 - f1) * np.exp(-t / 0.08)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / decay) * np.minimum(t / 0.003, 1)


def _at(sec, *pieces):
    out = np.zeros(int(sec * SR))
    for start, sig, gain in pieces:
        s = int(start * SR)
        e = min(s + len(sig), len(out))
        out[s:e] += gain * sig[: e - s]
    return out


def _thunder():
    roll = _band(_noise(3.2, 2), 25, 220) * _env(3.2, 0.05, 0.9)
    t = np.arange(len(roll)) / SR
    crack = _band(_noise(0.4, 3), 400, 5000) * _env(0.4, 0.004, 0.07)
    return _at(3.2, (0, roll / np.abs(roll).max() * (0.75 + 0.25 * np.sin(2 * np.pi * 3.1 * t)), 1),
               (0, crack / np.abs(crack).max(), .35))


def _boom():
    return _at(2.4, (0, _tone(2.4, 110, 38, 0.8), 1), (0, _band(_noise(0.3, 4), 60, 900) * _env(0.3, 0.002, 0.05), .3))


def _steps():
    one = _band(_noise(0.16, 5), 80, 900) * _env(0.16, 0.004, 0.03) + 0.6 * _tone(0.16, 120, 70, 0.04)
    return _at(2.0, *[(0.05 + i * 0.48, one, 1 - 0.12 * i) for i in range(4)])


def _hooves():
    one = _band(_noise(0.09, 6), 300, 2600) * _env(0.09, 0.002, 0.018) + 0.7 * _tone(0.09, 260, 140, 0.03)
    beats = [b + k * 0.46 for k in range(5) for b in (0, 0.11, 0.24)]
    return _at(2.5, *[(b, one, 0.5 + 0.5 * np.sin(np.pi * (b + 0.2) / 2.7)) for b in beats])


def _knock():
    one = _tone(0.2, 210, 130, 0.05) + 0.4 * _band(_noise(0.2, 7), 200, 1800) * _env(0.2, 0.002, 0.02)
    return _at(1.0, (0.02, one, 1), (0.26, one, .9), (0.5, one, 1))


def _stone():
    t = np.arange(int(1.9 * SR)) / SR
    grind = _band(_noise(1.9, 8), 60, 750) * (0.55 + 0.45 * np.sign(np.sin(2 * np.pi * 13 * t)) * np.sin(2 * np.pi * 2.3 * t))
    grind *= np.minimum(t / 0.15, 1) * np.minimum((1.9 - t) / 0.1, 1)
    return _at(2.6, (0, grind / np.abs(grind).max(), .8), (1.85, _tone(0.7, 90, 45, 0.22), 1))


def _heartbeat():
    lub, dub = _tone(0.25, 95, 48, 0.07), _tone(0.22, 80, 42, 0.06)
    return _at(2.7, *[(k * 0.85, lub, 1) for k in range(3)], *[(k * 0.85 + 0.24, dub, .7) for k in range(3)])


def _sword():
    t = np.arange(int(1.3 * SR)) / SR
    ring = sum(np.sin(2 * np.pi * f * t + i) * np.exp(-t / d) for i, (f, d) in
               enumerate([(2210, .35), (3370, .28), (4130, .2), (5620, .14), (7050, .09)]))
    slide = _band(_noise(0.28, 9), 2500, 9000) * np.linspace(0.1, 1, int(0.28 * SR)) ** 2
    return _at(1.6, (0, slide / np.abs(slide).max(), .45), (0.26, ring / np.abs(ring).max(), .8))


def _payal():
    t = np.arange(int(0.3 * SR)) / SR
    one = sum(np.sin(2 * np.pi * f * t + f) for f in (4120, 5230, 6410, 7890, 9120)) * np.exp(-t / 0.05)
    one /= np.abs(one).max()
    times = [0, .09, .3, .39, .62, .71, .8, 1.05, 1.14]
    return _at(1.6, *[(x, one, .9 if i % 2 == 0 else .55) for i, x in enumerate(times)])


def _whoosh():
    x = _noise(0.7, 10)
    t = np.arange(len(x)) / SR
    sweep = _band(x, 200, 900) * np.exp(-((t - .2) / .12) ** 2) + _band(x, 900, 4500) * np.exp(-((t - .36) / .1) ** 2)
    return sweep


def _wind(sec=3.4, seed=11):
    t = np.arange(int(sec * SR)) / SR
    x = _band(_noise(sec, seed), 180, 900) * (0.5 + 0.35 * np.sin(2 * np.pi * .23 * t) + 0.15 * np.sin(2 * np.pi * .71 * t))
    return x * np.minimum(t / .5, 1) * np.minimum((sec - t) / .8, 1)


def _water():
    rng = np.random.default_rng(12)
    drops = [(s, np.sin(2 * np.pi * np.cumsum(np.linspace(f, f * 1.9, int(.07 * SR))) / SR) * _env(.07, .004, .02), g)
             for s, f, g in zip(np.sort(rng.uniform(0, 1.4, 26)), rng.uniform(380, 1300, 26), rng.uniform(.3, .9, 26))]
    splash = _band(_noise(1.6, 13), 500, 5000) * _env(1.6, .05, .35)
    return _at(1.7, (0, splash / np.abs(splash).max(), .4), *drops)


def _wolf():
    t = np.arange(int(2.6 * SR)) / SR
    f = np.interp(t, [0, .5, 1.5, 2.6], [310, 560, 540, 330])
    ph = 2 * np.pi * np.cumsum(f * (1 + .006 * np.sin(2 * np.pi * 5.5 * t))) / SR
    howl = (np.sin(ph) + .35 * np.sin(2 * ph) + .12 * np.sin(3 * ph)) * np.minimum(t / .35, 1) * np.minimum((2.6 - t) / .9, 1)
    return room(howl, "echo") * .8


def _shimmer():
    t = np.arange(int(1.4 * SR)) / SR
    notes = [1108, 1244, 1480, 1661, 1865, 2217, 2489, 2960]
    return _at(2.4, *[(i * .07, np.sin(2 * np.pi * f * t) * np.exp(-t / .4) * np.minimum(t / .004, 1), .5)
                      for i, f in enumerate(notes)])


def _nagada():
    big = _tone(.6, 150, 72, .2) + .35 * _band(_noise(.6, 14), 100, 1500) * _env(.6, .002, .03)
    small = _tone(.25, 330, 210, .07) + .3 * _band(_noise(.25, 15), 300, 3000) * _env(.25, .002, .02)
    hits = [(0, big, 1), (.3, small, .6), (.45, small, .7), (.6, big, 1), (.9, small, .6), (1.05, small, .7), (1.2, big, 1),
            (1.35, small, .7), (1.5, small, .8), (1.65, small, .9), (1.8, big, 1.1)]
    return _at(2.5, *hits)


# name: (maker, loudness against the voice, silence the voice leaves for it at the start)
SOUNDS = {
    "thunder": (_thunder, .55, .55), "boom": (_boom, .80, .30), "steps": (_steps, .55, .60),
    "hooves": (_hooves, .42, .45), "knock": (_knock, .60, .75), "stone": (_stone, .55, .60),
    "heartbeat": (_heartbeat, .80, .35), "sword": (_sword, .30, .45), "payal": (_payal, .20, .45),
    "whoosh": (_whoosh, .40, .35), "wind": (_wind, .30, .30), "water": (_water, .35, .45),
    "wolf": (_wolf, .28, .70), "shimmer": (_shimmer, .28, .40), "nagada": (_nagada, .50, .60),
}


def room(x, kind):
    """The place a voice is heard in: palace hall, cave echo, or an old shaky voice."""
    if kind == "shake":
        t = np.arange(len(x)) / SR
        return x * (1 + .28 * np.sin(2 * np.pi * 6.3 * t))
    if kind not in ("hall", "echo"):
        return x
    sec, wet = (0.7, .16) if kind == "hall" else (1.3, .24)
    t = np.arange(int(sec * SR)) / SR
    tail = _band(np.random.default_rng(21).normal(0, 1, len(t)), 150, 4200) * np.exp(-t / (sec / 5))
    tail /= np.sqrt((tail ** 2).sum())
    n = len(x) + len(tail)
    size = 1 << (n - 1).bit_length()
    y = np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(tail, size), size)[:n]
    out = np.zeros(n)
    out[: len(x)] += x
    return out + wet * y * (np.abs(x).max() / (np.abs(y).max() + 1e-9)) * 2


# ---------- background: place sounds and suspense music ----------

# mood: (raga for the flute or None, flute level, pulse per minute or 0, place sounds)
MOODS = {
    "night": ("reflective", .30, 0, ("crickets",)), "forest": ("reflective", .30, 0, ("crickets", "wind")),
    "tense": (None, 0, 76, ("wind",)), "battle": (None, 0, 104, ("wind",)),
    "cave": (None, 0, 58, ("drips",)), "wonder": ("peaceful", .34, 0, ("drips",)),
    "sad": ("reflective", .45, 0, ("wind",)), "tender": ("peaceful", .50, 0, ("crickets",)),
}


def _crickets(n):
    t = np.arange(n) / SR
    out = np.zeros(n)
    for f, rate, slow, ph in ((4300, 17, .43, 0), (4720, 21, .31, 2)):
        out += np.sin(2 * np.pi * f * t) * (np.sin(2 * np.pi * rate * t) > .1) * (np.sin(2 * np.pi * slow * t + ph) > -.1)
    return .06 * music._smooth(out, .00012)[:n]


def _drips(n, rng):
    one = room(_at(.5, (0, np.sin(2 * np.pi * np.cumsum(np.linspace(900, 1700, int(.06 * SR))) / SR) * _env(.06, .003, .015), 1)), "echo")
    sec = n / SR
    return _at(sec, *[(s, one, g) for s, g in zip(rng.uniform(0, sec, int(sec / 2.2)), rng.uniform(.08, .22, int(sec / 2.2)))])


def bed(total, mood, cliff_at, cliff_end, seed):
    """Music and place sounds for the whole part: quiet under the story, rising
    into the cliffhanger, stopping dead before it, and warm under the ending."""
    n = int(total * SR)
    rng = music._rng(f"{seed}-{mood}")
    raga, flute, pulse, place = MOODS[mood]
    t = np.arange(n) / SR
    out = .16 * music.tanpura(n, rng) + .05 * music.pad(n, raga or "reflective")
    low = sum(np.sin(2 * np.pi * f * t + i) for i, f in enumerate((69.3, 69.9, 103.8))) / 3  # uneasy low hum
    out += low * (.10 if pulse else .05) * (.8 + .2 * np.sin(2 * np.pi * t / 7))
    if raga:
        st = music.STYLE[raga]
        out += flute * .30 * music.flute(n, raga, rng, st["bpm"], st["lens"])
    if pulse:
        hit = _tone(.5, 105, 50, .13)
        beat = 60 / pulse
        out += .30 * _at(total, *[(s, hit, 1 if i % 4 == 0 else .55) for i, s in enumerate(np.arange(0, total - .6, beat))])
    if "crickets" in place:
        out += _crickets(n)
    if "wind" in place:
        w = _wind(total, int(rng.integers(100)))
        out[: len(w)] += .05 * w[:n] / np.abs(w).max()
    if "drips" in place:
        out += _drips(n, rng)
    # riser into the cliffhanger, near silence at its first word, then the music returns
    a, b = max(cliff_at - 3.0, 0), cliff_at
    rise = np.clip((t - a) / (b - a), 0, 1) * (t < b)
    out += rise ** 2 * .16 * (np.sin(2 * np.pi * np.cumsum(np.where(t < b, 90 + 150 * rise, 0)) / SR)
                              + .5 * np.sin(2 * np.pi * np.cumsum(np.where(t < b, 135 + 226 * rise, 0)) / SR))
    level = np.interp(t, [0, 1.0, b - .05, b + .05, cliff_end, cliff_end + .8, total - 1.2, total],
                      [.9, 1, 1.15, .30, .45, 1.1, 1.0, 0])
    out *= level
    end = _boom() * .55
    s = int(cliff_end * SR)
    out[s:s + len(end)] += end[: max(n - s, 0)]
    return out


# ---------- the voices ----------

TAKES = Path(tempfile.gettempdir()) / "drama_takes"  # the YouTube cut reuses the Facebook cut's recordings


async def _say(words, voice, rate, pitch, out):
    import edge_tts
    from make_video import spoken
    TAKES.mkdir(exist_ok=True)
    take = TAKES / (hashlib.md5(f"{spoken(words)}|{voice}|{rate}|{pitch}".encode()).hexdigest() + ".mp3")
    if take.exists():
        shutil.copy(take, out)
        return
    tries = 9  # the free voice service drops many requests; the next try mostly works
    for attempt in range(tries):
        try:
            await edge_tts.Communicate(spoken(words), voice, rate=f"{rate:+d}%", pitch=f"{pitch:+d}Hz").save(out)
            shutil.copy(out, take)
            return
        except Exception as exc:
            if attempt == tries - 1:
                raise
            print(f"Voice attempt {attempt + 1} failed: {exc}", flush=True)
            await asyncio.sleep(2 * (attempt + 1))


def _load(path, size=1.0):
    """Decode, make the speaker bigger or smaller, cut the silence at both ends."""
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-af",
                          f"aresample=48000,asetrate={int(48000 * size)},aresample=48000", "-ac", "1", "-f", "f32le", "-"],
                         check=True, capture_output=True).stdout
    x = np.frombuffer(raw, dtype=np.float32).astype(np.float64)
    loud = np.flatnonzero(np.abs(x) > .012)
    if not len(loud):
        raise RuntimeError(f"No voice in {path}")
    x = x[max(loud[0] - int(.03 * SR), 0): loud[-1] + int(.09 * SR)]
    k = int(.02 * SR)
    x[-k:] *= np.linspace(1, 0, k)
    speech = np.abs(x) > .02
    return x * (.12 / np.sqrt((x[speech] ** 2).mean()))  # every speaker equally loud


def _voices(lines, mood, tmp, boost):
    """{(line, event): sound} for every spoken piece, a few at a time."""
    jobs = []
    for i, (kind, text) in enumerate(lines):
        for j, (what, who, words) in enumerate(events(text)):
            if what != "say":
                continue
            rate, pitch = LINE[kind]
            rate += boost + (MOOD_SPEED[mood] if kind in ("story", "cliff") else 0)
            voice, size, place = MADHUR, 1.0, None
            if who != "narrator":
                voice, dr, dp, size, place = CAST[who]
                rate, pitch = boost + 4 + dr, dp
            # a bigger voice also speaks slower when resized, so ask for it faster
            rate = round((100 + rate) / size - 100)
            jobs.append(((i, j), words, voice, rate, pitch, size, place))

    async def all_of_them():
        gate = asyncio.Semaphore(3)

        async def one(job):
            async with gate:
                await _say(job[1], job[2], job[3], job[4], str(tmp / f"v{job[0][0]:02d}_{job[0][1]:02d}_{boost}.mp3"))
        await asyncio.gather(*[one(j) for j in jobs])
    asyncio.run(all_of_them())
    return {key: room(_load(str(tmp / f"v{key[0]:02d}_{key[1]:02d}_{boost}.mp3"), size), place)
            for key, _, _, _, _, size, place in jobs}


def _lay_out(lines, voices):
    """(voice track per line, [(second, sound name)], start of each line)."""
    tracks, sounds, starts, now = [], [], [], 0.0
    for i, (kind, text) in enumerate(lines):
        pos, pieces = (BEFORE_CLIFF if kind == "cliff" else 0.0), []
        for j, (what, who, _) in enumerate(events(text)):
            if what == "sound":
                sounds.append((now + pos, who))
                pos += SOUNDS[who][2]
            else:
                v = voices[(i, j)]
                pieces.append((pos, v, 1))
                pos += len(v) / SR + BETWEEN_SPEAKERS
        length = pos - BETWEEN_SPEAKERS + GAP[kind]
        tracks.append(_at(length, *pieces))
        starts.append(now)
        now += len(tracks[-1]) / SR
    return tracks, sounds, starts


def _write(path, x):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return str(path)


def produce(drama, tmp, limit=58.0, measure=False):
    """Record one part. drama = {"lines": [(kind, text with marks)], "mood", "id"}.
    Returns (voice wav per line, background wav, seconds). measure: only the seconds,
    at normal speed."""
    tmp, lines, mood = Path(tmp), drama["lines"], drama["mood"]
    t0 = time.time()
    boost = 0
    while True:
        voices = _voices(lines, mood, tmp, boost)
        tracks, sounds, starts = _lay_out(lines, voices)
        total = sum(len(x) for x in tracks) / SR
        print(f"Drama: {total:.1f}s at +{boost}% speed", flush=True)
        if total <= limit or boost or measure:
            break
        said = sum(len(v) for v in voices.values()) / SR  # only the speech can go faster
        boost = min(int(np.ceil(100 * said / max(said - (total - limit), 1) - 100)) + 1, MAX_BOOST)
    if measure:
        return None, None, total
    if total > limit:
        print(f"::warning::{drama['id']} runs {total:.1f}s, over {limit}s", flush=True)
    c = next(i for i, (kind, _) in enumerate(lines) if kind == "cliff")
    end = starts[c] + len(tracks[c]) / SR - GAP["cliff"]
    back = bed(total, mood, starts[c] + BEFORE_CLIFF, end, drama["id"])
    for at, name in sounds:
        make, gain, _ = SOUNDS[name]
        x = make()
        s = int(at * SR)
        e = min(s + len(x), len(back))
        back[s:e] += gain * .5 * x[: e - s] / np.abs(x).max()
    wavs = [_write(tmp / f"d{i:02d}.wav", x) for i, x in enumerate(tracks)]
    print(f"Drama ready in {time.time() - t0:.0f}s: {len(sounds)} sound effects", flush=True)
    return wavs, _write(tmp / "back.wav", back), total


def mix(mp4, back):
    """Lay the background under the finished video. It steps back while someone
    speaks, so every word stays clear."""
    import os
    out = str(mp4) + ".mix.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp4), "-i", back, "-filter_complex",
                    "[0:a]asplit=2[v][key];"
                    "[1:a]aresample=48000,volume=1.5,aformat=channel_layouts=stereo[b];"
                    "[b][key]sidechaincompress=threshold=0.04:ratio=2.6:attack=25:release=350[low];"
                    "[v][low]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.89:level=false[a]",
                    "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                    "-movflags", "+faststart", "-metadata", "comment=AI-generated content (AI voice and visuals)", out],
                   check=True)
    os.replace(out, str(mp4))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sounds", required=True)
    a = ap.parse_args()
    pieces = [g * .8 * m() / np.abs(m()).max() for m, g, _ in SOUNDS.values()]
    _write(a.sounds, np.concatenate([np.concatenate([x, np.zeros(SR // 2)]) for x in pieces]))


if __name__ == "__main__":
    main()
