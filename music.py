"""Free, self-made Indian devotional background music, matched to a mood.

Everything is synthesised here with numpy (no samples, no downloads, so no
copyright claims and no cost):
  * tanpura drone (Sa, Pa)
  * bansuri-like flute melody in a raga that fits the mood, with vibrato,
    meend (glides) and breath, phrased so it sings in the gaps between words
  * harmonium-like reed pad
  * tabla (keherwa, 8 beats) and manjira for the lively moods
  * the music ducks under the voice, so words stay clear

Moods (content/bhajans.json "mood"):
  peaceful   - Yaman-like, gentle slow keherwa, flute
  reflective - Bhairav (the classic morning raga), flute and drone, no drums
  prayer     - Bhupali, harmonium pad, soft manjira, flute
  joyful     - Bhupali/Durga, livelier keherwa with manjira (Krishna leela, Meera)

    python music.py --mood joyful --seconds 30 --out joyful.wav   # preview
"""
import argparse
import hashlib
import wave

import numpy as np

SR = 48000

# scale degrees in semitones above Sa
RAGAS = {
    "peaceful": [0, 2, 4, 6, 7, 9, 11],      # Yaman (tivra Ma)
    "reflective": [0, 1, 4, 5, 7, 8, 11],    # Bhairav (komal Re, komal Dha)
    "prayer": [0, 2, 4, 7, 9],               # Bhupali
    "joyful": [0, 2, 5, 7, 9],               # Durga
}
STYLE = {  # bpm, tabla level, manjira level, pad level, flute level, note lengths (beats)
    "peaceful": dict(bpm=66, tabla=0.55, manjira=0.25, pad=0.35, flute=1.0, lens=[2, 2, 3, 4]),
    "reflective": dict(bpm=56, tabla=0.0, manjira=0.0, pad=0.25, flute=1.0, lens=[2, 3, 4, 4]),
    "prayer": dict(bpm=60, tabla=0.0, manjira=0.45, pad=0.7, flute=0.85, lens=[2, 2, 3, 4]),
    "joyful": dict(bpm=92, tabla=0.9, manjira=0.6, pad=0.3, flute=0.95, lens=[1, 1, 2, 2]),
}
SA = 138.59  # C#3, a common bhajan pitch


def _rng(seed):
    return np.random.default_rng(int(hashlib.md5(str(seed).encode()).hexdigest()[:8], 16))


def _t(n):
    return np.arange(n) / SR


def tanpura(n, rng):
    out = np.zeros(n + SR * 5, dtype=np.float32)
    notes = [SA * 1.5, SA * 2, SA * 2, SA]  # Pa, Sa', Sa', Sa
    t = _t(int(4.5 * SR))
    pos, k = 0.0, 0
    while int(pos * SR) < n:
        f = notes[k % 4] * (1 + rng.normal(0, 0.0006))
        tone = np.zeros(len(t), dtype=np.float32)
        for h in range(1, 12):
            shimmer = 1 + 0.4 * np.sin(2 * np.pi * (0.5 + 0.13 * h) * t + h)
            tone += (shimmer / h ** 1.2 * np.sin(2 * np.pi * f * h * t)).astype(np.float32)
        s = int(pos * SR)
        out[s:s + len(t)] += tone * np.minimum(t / 0.02, 1) * np.exp(-t / 2.4)
        pos += 1.0 if k % 4 != 3 else 1.7
        k += 1
    out = out[:n]
    return out / (np.abs(out).max() + 1e-9)


def _smooth(x, sec):
    k = max(int(sec * SR), 1)
    c = np.cumsum(np.insert(x, 0, 0))
    y = (c[k:] - c[:-k]) / k
    return np.concatenate([y, np.full(k - 1, y[-1] if len(y) else 0)])


def flute(n, mood, rng, bpm, lens):
    """Bansuri-like line: phrases of 3-6 notes walking the raga, resting
    between phrases, each phrase resolving to Sa or Pa."""
    scale = RAGAS[mood]
    beat = 60 / bpm
    degs = scale + [s + 12 for s in scale] + [24]
    home = [degs.index(12), degs.index(7) if 7 in degs else degs.index(12)]
    freq = np.zeros(n, dtype=np.float64)
    amp = np.zeros(n, dtype=np.float32)
    pos = 1.5 * beat * 2
    idx = home[0]
    while pos < n / SR - 2:
        phrase = rng.integers(3, 7)
        for j in range(phrase):
            if j == phrase - 1:
                idx = home[rng.integers(0, 2)]
            else:
                idx = int(np.clip(idx + rng.choice([-2, -1, -1, 1, 1, 2]), 2, len(degs) - 2))
            dur = rng.choice(lens) * beat * (1.6 if j == phrase - 1 else 1)
            s, e = int(pos * SR), min(int((pos + dur) * SR), n)
            if s >= n:
                break
            f = SA * 2 * 2 ** (degs[idx] / 12)  # flute plays an octave or two above Sa
            freq[s:e] = f
            L = e - s
            t = _t(L)
            env = np.minimum(t / 0.09, 1) * np.minimum((L / SR - t) / 0.25, 1)
            env *= 0.85 + 0.15 * np.sin(np.pi * t / max(L / SR, 1e-3))
            amp[s:e] = np.clip(env, 0, 1)
            pos += dur
        pos += rng.choice([2, 3, 4]) * beat
    # meend: glide between notes, fill silent spans with the last pitch
    last = SA * 4
    for i in np.flatnonzero(freq == 0):
        freq[i] = last if i == 0 else freq[i - 1]
    freq = _smooth(freq, 0.07)
    t = _t(n)
    vib = 1 + 0.006 * np.sin(2 * np.pi * 5.2 * t) * _smooth((amp > 0.6).astype(np.float32), 0.4)
    phase = 2 * np.pi * np.cumsum(freq * vib) / SR
    tone = np.sin(phase) + 0.28 * np.sin(2 * phase) + 0.08 * np.sin(3 * phase)
    breath = _smooth(rng.normal(0, 1, n).astype(np.float32), 0.0004) * 0.35
    sig = (tone + breath * (0.6 + 0.4 * np.sin(phase))) * amp
    return (sig / (np.abs(sig).max() + 1e-9)).astype(np.float32)


def pad(n, mood):
    """Harmonium-like reed chord (Sa, Pa, Sa') with a slow swell."""
    t = _t(n)
    sig = np.zeros(n, dtype=np.float32)
    for f, a in ((SA, 1.0), (SA * 1.5, 0.7), (SA * 2, 0.6)):
        for det in (-0.6, 0.6):
            ph = 2 * np.pi * (f + det) * t
            sig += (a * sum(np.sin(h * ph) / h ** 1.6 for h in range(1, 8))).astype(np.float32)
    swell = 0.75 + 0.25 * np.sin(2 * np.pi * t / 9.0)
    sig *= swell * np.minimum(t / 2.5, 1)
    return sig / (np.abs(sig).max() + 1e-9)


def _hit(dur, f0, f1, decay, partials=(1,), noise=0.0, rng=None):
    t = _t(int(dur * SR))
    f = f1 + (f0 - f1) * np.exp(-t / 0.04)
    ph = 2 * np.pi * np.cumsum(f) / SR
    s = sum(np.sin(p * ph) / (i + 1) for i, p in enumerate(partials))
    if noise and rng is not None:
        s = s + noise * rng.normal(0, 1, len(t)) * np.exp(-t / 0.01)
    return (s * np.exp(-t / decay) * np.minimum(t / 0.002, 1)).astype(np.float32)


def rhythm(n, bpm, tabla_lvl, manjira_lvl, rng):
    """Keherwa: dha ge na ti | na ka dhi na, with manjira on 1 and 5."""
    out = np.zeros(n + SR, dtype=np.float32)
    beat = 60 / bpm
    ge = _hit(0.5, 150, 75, 0.22)                                   # bayan
    na = _hit(0.25, 520, 500, 0.10, (1, 2.01, 3.03), 0.25, rng)    # dayan open
    ti = _hit(0.12, 900, 880, 0.04, (1, 1.5), 0.4, rng)            # dayan closed
    t = _t(int(0.6 * SR))
    man = sum(np.sin(2 * np.pi * f * t) for f in (2480, 3710, 5230, 6890)) * np.exp(-t / 0.22)
    man = (man / np.abs(man).max()).astype(np.float32)
    bols = [(ge, na), (ge,), (na,), (ti,), (na,), (ti,), (ge, na), (na,)]
    gain = [1.0, 0.6, 0.8, 0.5, 0.8, 0.5, 0.9, 0.7]
    pos, k = 4 * beat * 2, 0  # drums enter after the intro
    while pos < n / SR - 1:
        s = int((pos + rng.normal(0, 0.004)) * SR)
        if tabla_lvl:
            for h in bols[k % 8]:
                e = min(s + len(h), len(out))
                out[s:e] += tabla_lvl * gain[k % 8] * h[: e - s]
        if manjira_lvl and k % 4 == 0:
            e = min(s + len(man), len(out))
            out[s:e] += manjira_lvl * 0.5 * man[: e - s]
        pos += beat / 2 if bpm > 80 else beat
        k += 1
    return out[:n]


def score(seconds, mood="peaceful", seed=0, voice=None):
    """Background music, float32 mono in [-1, 1]. If voice (float32 mono at
    SR) is given, the music ducks while words are spoken."""
    mood = mood if mood in RAGAS else "peaceful"
    st = STYLE[mood]
    n = int(seconds * SR)
    rng = _rng(f"{seed}-{mood}")
    mix = (0.55 * tanpura(n, rng)
           + 0.55 * st["flute"] * flute(n, mood, rng, st["bpm"], st["lens"])
           + 0.22 * st["pad"] * pad(n, mood))
    if st["tabla"] or st["manjira"]:
        mix = mix + 0.6 * rhythm(n, st["bpm"], st["tabla"], st["manjira"], rng)
    mix = mix / (np.abs(mix).max() + 1e-9)
    if voice is not None:
        v = np.zeros(n, dtype=np.float32)
        v[: min(n, len(voice))] = np.abs(voice[:n])
        env = _smooth(v, 0.25)
        env = env / (env.max() + 1e-9)
        mix = mix * (1 - 0.55 * np.clip(env * 3, 0, 1))
    fade = int(min(2.5, seconds / 4) * SR)
    mix[-fade:] *= np.linspace(1, 0, fade)
    mix[: int(0.8 * SR)] *= np.linspace(0, 1, int(0.8 * SR))
    return mix.astype(np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mood", default="peaceful", choices=list(RAGAS))
    ap.add_argument("--seconds", type=float, default=30)
    ap.add_argument("--seed", default="preview")
    ap.add_argument("--out", default="music_preview.wav")
    a = ap.parse_args()
    m = score(a.seconds, a.mood, a.seed)
    st = np.stack([m, m], 1)
    with wave.open(a.out, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((st * 0.8 * 32767).astype(np.int16).tobytes())
    print(a.out)


if __name__ == "__main__":
    main()
