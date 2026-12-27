"""Compose the ghazal background music used by ghazal.py and save it in
assets/ghazal/. Run by hand only when the tune should change; the daily jobs
just read the saved files.

The tune is our own (no film or album melody), so there is nothing to license.
Guitar, santoor, bansuri (flute), harmonium, strings and bass are real recorded instruments from
the MIT-licensed FluidR3 sound bank; the tabla is synthesised here.

    apt-get install fluidsynth fluid-soundfont-gm && pip install mido
    python tools/make_ghazal_music.py [tune]

Two files, so they can be balanced in the video:
  <tune>_bed.m4a   guitar, bass, strings and a soft tabla
  <tune>_lead.m4a  bansuri and santoor (sukoon: harmonium too): the melody
"""
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import mido
import numpy as np

SR = 48000
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "ghazal"
SF2 = "/usr/share/sounds/sf2/FluidR3_GM.sf2"
T8 = 240                 # ticks per matra (eighth note), 480 per quarter
SECTIONS = "AABAABA"     # 8 bars each, about two minutes

# chord: (bass, arpeggio notes low to high)
CHORDS = {"Dm": (38, [50, 57, 62, 65]), "Bb": (34, [46, 58, 62, 65]), "Gm": (43, [55, 58, 62, 67]),
          "A": (33, [45, 57, 61, 64]), "C": (36, [48, 55, 60, 64]), "F": (41, [53, 57, 60, 65]),
          "D": (38, [50, 57, 62, 66]), "G": (43, [55, 59, 62, 67]), "Bm": (35, [47, 59, 62, 66]), "Em": (40, [52, 59, 64, 67])}
# yearning: minor, slow. hopeful: major, a little quicker, for shers about effort.
# matra: seconds per beat; dadra taal has 6 to a bar.
HARMONY = {"yearning": {"A": ["Dm", "Bb", "Gm", "A", "Dm", "C", "A", "Dm"],
           "B": ["Dm", "Gm", "C", "F", "Gm", "Dm", "A", "Dm"]},
           "sukoon": {"A": ["Dm", "Dm", "Gm", "Dm", "Bb", "Gm", "A", "Dm"],
                      "B": ["F", "C", "Gm", "Dm", "Bb", "Gm", "A", "Dm"]},
           "hopeful": {"A": ["D", "G", "D", "A", "Bm", "G", "A", "D"],
                       "B": ["G", "D", "Em", "A", "Bm", "G", "A", "D"]}}
MATRA = {"yearning": .36, "hopeful": .33, "sukoon": .43}
# sukoon: the slowest one, close to a mehfil: bansuri and harmonium share the
# line, with small turns (murki).
# melody: (note, matras) per bar; 0 = rest
MELODY = {"yearning": {
    "A": [[(69, 3), (74, 2), (76, 1)], [(77, 4), (76, 1), (74, 1)], [(79, 3), (77, 2), (76, 1)], [(76, 5), (0, 1)],
          [(77, 2), (79, 1), (81, 3)], [(79, 2), (77, 1), (76, 3)], [(77, 1), (76, 2), (73, 2), (76, 1)], [(74, 5), (0, 1)]],
    "B": [[(81, 4), (82, 1), (81, 1)], [(82, 3), (81, 2), (79, 1)], [(79, 3), (77, 1), (76, 1), (79, 1)], [(77, 2), (81, 4)],
          [(86, 3), (84, 2), (82, 1)], [(81, 4), (79, 1), (77, 1)], [(76, 2), (77, 1), (76, 1), (74, 1), (73, 1)], [(74, 5), (0, 1)]],
}, "sukoon": {
    "A": [[(62, 2), (64, 1), (65, 3)], [(69, 4), (67, 1), (65, 1)], [(70, 3), (69, 1), (67, 2)], [(69, 5), (0, 1)],
          [(74, 3), (73, 1), (74, 2)], [(70, 2), (69, 1), (67, 3)], [(65, 1), (64, 2), (61, 1), (64, 2)], [(62, 5), (0, 1)]],
    "B": [[(69, 2), (72, 1), (77, 3)], [(76, 3), (74, 1), (72, 2)], [(74, 3), (70, 1), (74, 2)], [(69, 5), (0, 1)],
          [(77, 2), (76, 1), (74, 3)], [(74, 1), (70, 2), (69, 1), (67, 2)], [(69, 2), (67, 1), (65, 1), (64, 1), (61, 1)], [(62, 5), (0, 1)]],
}, "hopeful": {
    "A": [[(78, 3), (76, 1), (78, 2)], [(79, 3), (78, 2), (76, 1)], [(78, 2), (81, 4)], [(76, 5), (0, 1)],
          [(78, 2), (79, 1), (83, 3)], [(83, 2), (81, 1), (79, 3)], [(76, 2), (78, 1), (76, 2), (73, 1)], [(74, 5), (0, 1)]],
    "B": [[(83, 4), (81, 1), (79, 1)], [(81, 3), (78, 3)], [(79, 3), (78, 1), (76, 2)], [(81, 5), (0, 1)],
          [(86, 3), (85, 1), (83, 2)], [(83, 3), (81, 2), (79, 1)], [(76, 2), (78, 1), (76, 1), (74, 1), (73, 1)], [(74, 5), (0, 1)]],
}}
# santoor answers where the bansuri holds its last note
FILL = {"yearning": {3: [81, 79, 77, 76, 77, 76, 74, 73], 7: [86, 84, 82, 81, 79, 77, 76, 74]},
        "sukoon": {3: [81, 82, 81, 79, 77, 76, 77, 74], 7: [74, 76, 77, 81, 79, 77, 76, 74]},
        "hopeful": {3: [81, 79, 78, 76, 78, 76, 74, 73], 7: [86, 85, 83, 81, 79, 78, 76, 74]}}


def render(tracks, tmp, name, matra):
    """tracks: [(program, volume, pan, reverb, [(tick, message)])] -> stereo float array"""
    mid = mido.MidiFile(ticks_per_beat=480)
    for ch, (prog, vol, pan, rev, events) in enumerate(tracks):
        ch = ch if ch < 9 else ch + 1
        tr = mido.MidiTrack()
        mid.tracks.append(tr)
        if ch == 0:
            tr.append(mido.MetaMessage("set_tempo", tempo=int(matra * 2 * 1e6)))
        tr.append(mido.Message("program_change", channel=ch, program=prog))
        for cc, v in ((7, vol), (10, pan), (91, rev)):
            tr.append(mido.Message("control_change", channel=ch, control=cc, value=v))
        now = 0
        for tick, m in sorted(events, key=lambda e: e[0]):
            tr.append(m.copy(channel=ch, time=max(int(tick) - now, 0)))
            now = max(int(tick), now)
    midi, wav = Path(tmp) / f"{name}.mid", Path(tmp) / f"{name}.wav"
    mid.save(midi)
    subprocess.run(["fluidsynth", "-ni", "-q", "-r", str(SR), "-g", "0.6", "-o", "synth.reverb.room-size=0.75",
                    "-o", "synth.reverb.level=0.7", "-F", str(wav), SF2, str(midi)], check=True)
    with wave.open(str(wav)) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    return a.reshape(-1, 2)


def note(events, tick, n, length, vel):
    events.append((tick, mido.Message("note_on", note=n, velocity=int(np.clip(vel, 1, 127)))))
    events.append((tick + length, mido.Message("note_off", note=n, velocity=0)))


def compose(rng, tune):
    guitar, bass, strings, melody, santoor = [], [], [], [], []
    hum = lambda s=6: int(rng.normal(0, s))
    bar = 0
    for si, sec in enumerate(SECTIONS):
        for b in range(8):
            t0 = bar * 6 * T8
            low, arp = CHORDS[HARMONY[tune][sec][b]]
            for i, k in enumerate((0, 1, 2, 3, 2, 1)):   # rolling dadra arpeggio
                note(guitar, max(t0 + i * T8 + hum(), 0), arp[k], T8 * (5 - i if i < 3 else 2),
                     (74 if i == 0 else 62 if i == 3 else 52) + hum(4))
            note(bass, t0, low, T8 * 3 - 20, 62)
            note(bass, t0 + 3 * T8, low + 7 if low < 40 else low, T8 * 3 - 20, 48)
            for n in arp[1:]:
                note(strings, t0, n, 6 * T8 + 40, 46)
            t = t0
            for n, d in MELODY[tune][sec][b]:
                if n:
                    if d >= 3 and tune != "sukoon":   # meend: slide up into the long notes
                        for s in range(9):
                            melody.append((t + s * 12, mido.Message("pitchwheel", pitch=int(-4096 * (1 - s / 8)))))
                        for s in range(12):   # vibrato grows in slowly
                            melody.append((t + T8 + s * 20, mido.Message("control_change", control=1, value=s * 5)))
                    else:
                        melody.append((t, mido.Message("pitchwheel", pitch=0)))
                        melody.append((t, mido.Message("control_change", control=1, value=0)))
                    note(melody, t + 1, n, d * T8 + 25, 70 + (6 if d >= 3 else 0) + hum(3))
                    if tune == "sukoon" and d >= 3:   # murki: a quick turn from the scale note above
                        up = next(x for x in range(n + 1, n + 4) if x % 12 in (2, 4, 5, 7, 9, 10, 1))
                        note(melody, t + 1 + d * T8 // 2, up, T8 // 5, 64)
                        note(melody, t + 1 + d * T8 // 2 + T8 // 5, n, d * T8 // 2 - T8 // 5, 68)
                t += d * T8
            if b in FILL[tune]:
                for i, n in enumerate(FILL[tune][b]):
                    note(santoor, t0 + 2 * T8 + i * T8 // 2 + hum(4), n, T8, 66 - i * 2 + hum(4))
            elif b % 2 == 0:
                note(santoor, t0 + hum(4), arp[3] + 12, T8 * 2, 48)
            bar += 1
    return guitar, bass, strings, melody, santoor, bar


def hit(dur, f0, f1, glide, partials, decay, click, rng):
    t = np.arange(int(dur * SR)) / SR
    f = f1 + (f0 - f1) * np.exp(-t / glide)
    ph = 2 * np.pi * np.cumsum(f) / SR
    s = sum(a * np.sin(r * ph) * np.exp(-t / (decay * d)) for r, a, d in partials)
    s += click * rng.normal(0, 1, len(t)) * np.exp(-t / 0.004)
    s *= np.minimum(t / 0.0015, 1)
    return (s / np.abs(s).max()).astype(np.float32)


def tabla(n, rng, matra):
    """Dadra theka: dha dhin na | dha tin na. The loaded tabla skin rings in
    near-harmonic partials, which is what makes it sound tuned (to Sa, D)."""
    sa = 293.66
    na = hit(0.45, sa * 1.01, sa, .02, [(1, .25, 1), (2, 1, 1), (3, .7, .8), (4, .35, .6), (5, .2, .4)], .13, .25, rng)
    tin = hit(0.7, sa * 1.01, sa, .02, [(1, 1, 1.4), (2, .5, 1), (3, .15, .6)], .2, .1, rng)
    ge = hit(0.8, 82, 108, .09, [(1, 1, 1), (2, .3, .5), (3, .08, .3)], .26, .06, rng)
    out = np.zeros((n + SR, 2), dtype=np.float32)

    def put(sound, at, gain, pan):
        s = int((at + rng.normal(0, .004)) * SR)
        if 0 <= s < n:
            e = min(s + len(sound), len(out))
            out[s:e] += sound[:e - s, None] * gain * np.array([1 - pan, pan])
    bar = 1   # one bar of guitar alone, then the tabla enters
    while bar * 6 * matra < n / SR:
        t = bar * 6 * matra
        for i, (l, r, g) in enumerate([(ge, na, 1), (ge, tin, .75), (None, na, .6), (ge, na, .8), (None, tin, .7), (None, na, .6)]):
            if l is not None:
                put(l, t + i * matra, .8 * g, .42)
            put(r, t + i * matra, .5 * g, .58)
        if bar % 4 == 3:    # small turn at the end of a phrase
            for j in range(3):
                put(na, t + (4.5 + j * .5) * matra, .3, .58)
        bar += 1
    return out[:n]


def room(a, rng, secs=1.3, wet=.18):
    n = int(secs * SR)
    ir = rng.normal(0, 1, (n, 2)) * np.exp(-np.arange(n) / SR / .32)[:, None]
    size = 1 << int(np.ceil(np.log2(len(a) + n)))
    w = np.fft.irfft(np.fft.rfft(a, size, axis=0) * np.fft.rfft(ir, size, axis=0), size, axis=0)[:len(a)]
    return a + wet * w / (np.abs(w).max() + 1e-9) * np.abs(a).max()


def save(a, name):
    raw = (np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes()
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "s16le", "-ar", str(SR), "-ac", "2", "-i", "-",
                    "-c:a", "aac", "-b:a", "192k", str(OUT / name)], input=raw, check=True)


def make(tune):
    matra = MATRA[tune]
    rng = np.random.default_rng(7)
    guitar, bass, strings, melody, santoor, bars = compose(rng, tune)
    n = int((bars * 6 * matra + 3) * SR)
    fit = lambda a: np.pad(a, ((0, max(0, n - len(a))), (0, 0)))[:n]
    with tempfile.TemporaryDirectory() as tmp:
        bed = fit(render([(24, 110, 50, 45, guitar), (32, 88, 64, 15, bass), (49, 52, 74, 70, strings)], tmp, "bed", matra))
        voices = [(73, 104, 60, 85, melody), (15, 66, 84, 80, santoor)]
        if tune == "sukoon":   # the harmonium hums the tune an octave below
            up = [(t, m.copy(note=m.note + 12) if m.type.startswith("note") else m) for t, m in melody]
            voices = [(73, 104, 60, 85, up), (15, 66, 84, 80, santoor), (20, 52, 50, 70, melody)]
        lead = fit(render(voices, tmp, "lead", matra))
    bed = bed / np.abs(bed).max() + room(tabla(n, rng, matra), rng) * .30
    save(bed / np.abs(bed).max() * .9, f"{tune}_bed.m4a")
    save(lead / np.abs(lead).max() * .9, f"{tune}_lead.m4a")
    print(f"{n / SR:.0f}s of {tune} saved in {OUT}")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for tune in sys.argv[1:] or MATRA:
        make(tune)


if __name__ == "__main__":
    main()
