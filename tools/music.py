#!/usr/bin/env python3
"""Background music for a video: choose it, fit it, compose it, build the bed.

    python3 tools/music.py map --length S --composed work/music/composed.wav [--requests work/music/requests.json] --out work/music/map.json
    python3 tools/music.py tempo <file> [--out tempo.json]
    python3 tools/music.py fit <in> <out.wav> --length S [--bpm B --offset O | --no-bars] [--fade-in 0.5] [--fade-out 1.5] [--xfade 0.08]
    python3 tools/music.py compose --plan plan.json [--cues cue_sheet.csv] --length S --out bed.wav [--seed 1] [--report r.json]
    python3 tools/music.py build <music_map.json> --out work/music.wav [--used work/music/used.json --episode-id <id>]

The order (contract 17), for long videos and Shorts:
  1. a music request of this round (get_episode.music_requests): the
     person's file, in its range, as its mode says;
  2. everywhere else, a bed composed here (`compose`) from the plan's mood
     map and beats. A composed bed always exists, so a video always has
     music.
  Claude never picks library music by itself (search_sounds kind=music is
  not used to choose a bed): licensed library music is used only when a
  request names it. Never Freesound for music.

map     → the build map: the composed bed as the base under the whole video,
          each request as a part over its range. It refuses library music no
          request names and Freesound music.
tempo   → {"bpm", "offset_s" (the first downbeat), "confidence"}: bar lines
          for trims and loops. confidence < 0.25 = no clear beat (fit then
          uses no bar lines and longer crossfades).
fit     → a file trimmed or looped to --length s: loops on bar lines with an
          equal-power crossfade at each seam (--xfade), a fade in, and a fade
          out that starts on a bar line and ends exactly at --length.
compose → a bed from the plan: one section per music_cue (a cue of null
          continues the one before; "none" or "silence" = no music), its
          mood from the cue's words and the scenes' energy; real chord
          progressions with smooth voice leading, a few clean instruments
          (piano, pad, pluck, bass, bell, soft kick and shaker at high
          energy), a swell into reveal and payoff beats and a drop-out at
          pattern breaks; low-passed (no harsh highs), peak -3 dBFS.
          Scene times from the VO cue sheet when given.
build   → the video's music stem from a map:
          {"length_s": 300, "base": {"file", "sound_id"?, "bpm"?, "offset_s"?},
           "parts": [{"start_s", "end_s" (null = to the end), "file", "mode": "replace" | "add",
                      "under_db": 12, "fade_in_s", "fade_out_s", "bpm", "offset_s", "sound_id", "request_id"}]}
          Each part is fitted to its range (bpm "auto" or missing = measured);
          replace = the music under it fades out for that range (1 s
          crossfades); add = the music under it stays, --under_db lower.
          --used writes the log_music_use list: one item per library sound
          (sound_id) with its audible ranges and request_id.

Pure Python except where audio is read, made or written (numpy, scipy,
soundfile, ffmpeg).
"""
import argparse
import functools
import json
import math
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SR = 44100


# ---------------------------------------------------------------- the order: a request, else the composed bed

def bed_map(length, composed, requests=()):
    """The music map for a video (contract 17): a bed composed with code under the whole video, and each music
    request of this round over its range. Never library music by itself, never Freesound.

    requests: [{"file", "start_s", "end_s" (null = to the end), "mode": "replace" | "add", "sound_id",
                "request_id", "under_db"?, "fade_in_s"?, "fade_out_s"?, "bpm"?, "offset_s"?}]"""
    parts = []
    for r in sorted(requests or [], key=lambda r: float(r.get("start_s") or 0)):
        part = {k: r[k] for k in ("file", "start_s", "end_s", "mode", "sound_id", "request_id", "under_db",
                                  "fade_in_s", "fade_out_s", "bpm", "offset_s") if k in r}
        part.setdefault("mode", "replace")
        part.setdefault("end_s", None)
        parts.append(part)
    spec = {"length_s": float(length), "base": {"file": composed, "composed": True}, "parts": parts}
    problems = map_problems(spec)
    if problems:
        raise ValueError("; ".join(problems))
    return spec


def map_problems(spec):
    """What a music map may not hold since contract 17: library music no request names, Freesound music."""
    out = []
    base = spec.get("base") or {}
    if base.get("sound_id") and not base.get("request_id"):
        out.append("base: library music only when a person's music request names it (else the composed bed)")
    for i, p in enumerate(spec.get("parts") or []):
        if p.get("sound_id") and not p.get("request_id"):
            out.append(f"parts[{i}]: library music only when a person's music request names it")
        if (p.get("source") or "").lower() == "freesound" or "freesound" in str(p.get("file") or "").lower():
            out.append(f"parts[{i}]: never Freesound for music")
    if (base.get("source") or "").lower() == "freesound":
        out.append("base: never Freesound for music")
    return out


# ---------------------------------------------------------------- bar lines, trims, loops, fades (pure)

def bar_seconds(bpm, beats_per_bar=4):
    return 60.0 / float(bpm) * beats_per_bar


def snap_down(t, bar, offset=0.0):
    """The last bar line at or before t on the grid offset + k * bar."""
    return offset + math.floor((t - offset) / bar + 1e-9) * bar


def fit_segments(src_len, target, bpm=None, offset=0.0, beats_per_bar=4):
    """How to fill `target` seconds from a source of `src_len` seconds.

    -> [(src_start, src_end, dst_start)], contiguous from 0 to target.
    A source long enough plays straight from its start (a trim). A shorter
    one loops: first the source up to its last whole bar, then the whole
    bars from the first downbeat again and again, so every seam is a bar
    line. Without a tempo the whole file loops."""
    if target <= 0 or src_len <= 0:
        raise ValueError("length and source length must be positive")
    if target <= src_len:
        return [(0.0, float(target), 0.0)]
    head = body = (0.0, float(src_len))
    if bpm:
        bar = bar_seconds(bpm, beats_per_bar)
        offset = offset % bar
        n_bars = math.floor((src_len - offset) / bar + 1e-9)
        if n_bars >= 1:
            end = offset + n_bars * bar
            head, body = (0.0, end), (offset, end)
    segs, t, (a, b) = [], 0.0, head
    while t < target - 1e-9:
        take = min(b - a, target - t)
        segs.append((a, a + take, t))
        t += take
        a, b = body
    return segs


def fade_out_start(target, bpm=None, offset=0.0, min_fade=1.5, beats_per_bar=4):
    """Where the closing fade starts: on the last bar line at least
    `min_fade` s before the end (so the fade lasts min_fade … min_fade + one
    bar), or simply min_fade before the end without a tempo."""
    if not bpm:
        return max(0.0, target - min_fade)
    bar = bar_seconds(bpm, beats_per_bar)
    return max(0.0, snap_down(target - min_fade, bar, offset % bar))


def equal_power(u, rising=True):
    """Gain at u in 0…1 of an equal-power fade (in² + out² = 1)."""
    u = min(1.0, max(0.0, u))
    return math.sin(u * math.pi / 2) if rising else math.cos(u * math.pi / 2)


def subtract_range(ranges, a, b):
    """[(s, e), …] minus [a, b)."""
    out = []
    for s, e in ranges:
        if e <= a or s >= b:
            out.append((s, e))
            continue
        if s < a:
            out.append((s, a))
        if e > b:
            out.append((b, e))
    return out


def music_used(length, base, parts):
    """The log_music_use list for a bed: one item per library sound with
    the ranges where it is heard (a later replace part takes its range from
    everything before it; an add part leaves the music under it audible)."""
    layers = []
    if base and base.get("sound_id"):
        layers.append({"sound_id": base["sound_id"], "request_id": base.get("request_id"),
                       "ranges": [(0.0, float(length))]})
    for p in parts:
        a = float(p["start_s"])
        b = float(length if p.get("end_s") is None else min(float(p["end_s"]), length))
        if b <= a:
            continue
        if p.get("mode", "replace") == "replace":
            for layer in layers:
                layer["ranges"] = subtract_range(layer["ranges"], a, b)
        if p.get("sound_id"):
            layers.append({"sound_id": p["sound_id"], "request_id": p.get("request_id"), "ranges": [(a, b)]})
    merged = {}
    for layer in layers:
        m = merged.setdefault(layer["sound_id"], {"sound_id": layer["sound_id"], "ranges": []})
        m["ranges"] += layer["ranges"]
        if layer.get("request_id") and not m.get("request_id"):
            m["request_id"] = layer["request_id"]
    out = []
    for m in merged.values():
        rs = sorted((round(s, 2), round(e, 2)) for s, e in m["ranges"] if e - s > 0.05)
        joined = []
        for s, e in rs:
            if joined and s <= joined[-1][1] + 0.05:
                joined[-1] = (joined[-1][0], max(joined[-1][1], e))
            else:
                joined.append((s, e))
        if joined:
            item = {"sound_id": m["sound_id"], "ranges": [{"start_s": s, "end_s": e} for s, e in joined]}
            if m.get("request_id"):
                item["request_id"] = m["request_id"]
            out.append(item)
    return out


# ---------------------------------------------------------------- audio helpers

def _read(path):
    with open(path) as f:
        return json.load(f)


def _write(path, obj):
    with open(path, "w") as f:
        json.dump(obj, f, indent=1, ensure_ascii=False)


def _np():
    import numpy as np
    return np


def ffmpeg():
    import shutil
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def load(path, channels=2):
    np = _np()
    raw = subprocess.run([ffmpeg(), "-v", "error", "-i", path, "-ac", str(channels), "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).astype(np.float64).reshape(-1, channels)


def save(path, x):
    import soundfile as sf
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    sf.write(path, x.astype("float32"), SR, subtype="FLOAT")


def onset_envelope(mono, sr=SR, hop=512, n_fft=2048):
    np = _np()
    if len(mono) < n_fft:
        mono = np.pad(mono, (0, n_fft - len(mono)))
    frames = np.lib.stride_tricks.sliding_window_view(mono, n_fft)[::hop] * np.hanning(n_fft)
    mag = np.log1p(10 * np.abs(np.fft.rfft(frames, axis=1)))
    pos = np.maximum(0, np.diff(mag, axis=0))
    low = np.fft.rfftfreq(n_fft, 1 / sr) < 500                  # kick and bass: where downbeats live
    return np.concatenate([[0.0], pos.sum(axis=1)]), sr / hop, np.concatenate([[0.0], pos[:, low].sum(axis=1)])


def estimate_tempo(mono, sr=SR, lo=60.0, hi=180.0):
    """-> (bpm, offset_s of the first downbeat, confidence 0…1)."""
    np = _np()
    env, fr, env_low = onset_envelope(mono, sr)
    e = env - env.mean()
    n = len(e)
    if n < 16:
        return None, 0.0, 0.0
    spec = np.fft.rfft(e, 2 * n)
    ac = np.fft.irfft(spec * np.conj(spec))[:n]
    if ac[0] <= 0:
        return None, 0.0, 0.0
    ac = ac / ac[0]
    lags = np.arange(max(1, int(fr * 60 / hi)), min(n - 1, int(fr * 60 / lo) + 1))
    if len(lags) == 0:
        return None, 0.0, 0.0
    bpms = 60 * fr / lags
    prior = np.exp(-0.5 * (np.log2(bpms / 110.0) / 0.9) ** 2)
    score = ac[lags] * prior
    k = int(np.argmax(score))
    lag = float(lags[k])
    if 0 < k < len(lags) - 1:                                    # parabolic refinement
        y0, y1, y2 = ac[lags[k - 1]], ac[lags[k]], ac[lags[k + 1]]
        d = y0 - 2 * y1 + y2
        if d != 0:
            lag += 0.5 * (y0 - y2) / d
    bpm = 60 * fr / lag
    conf = float(max(0.0, min(1.0, ac[lags[k]])))
    period = lag
    best, phase = -1.0, 0
    for ph in range(int(round(period))):                          # beat phase
        idx = np.round(ph + period * np.arange(int((n - ph) / period))).astype(int)
        idx = idx[idx < n]
        s = env[idx].sum()
        if s > best:
            best, phase = s, ph
    beats = phase + period * np.arange(int((n - phase) / period))
    downs = []
    for j in range(4):                                            # the strongest of the 4 beats = the downbeat
        idx = np.round(beats[j::4]).astype(int)
        idx = idx[idx < n]
        downs.append(env_low[idx].sum() if len(idx) else 0.0)
    j = int(np.argmax(downs))
    offset = float(beats[j] / fr) if j < len(beats) else 0.0
    return float(bpm), offset % bar_seconds(bpm), conf


def envelope(n, fade_in_n, fade_out_from, fade_out_n):
    """Gain per sample: equal-power fade in, then fade out from fade_out_from."""
    np = _np()
    g = np.ones(n)
    if fade_in_n > 0:
        u = np.arange(min(fade_in_n, n)) / fade_in_n
        g[:len(u)] *= np.sin(u * np.pi / 2)
    if fade_out_n > 0 and fade_out_from < n:
        u = np.arange(n - fade_out_from) / fade_out_n
        g[fade_out_from:] *= np.cos(np.clip(u, 0, 1) * np.pi / 2)
    return g


def render_fit(x, length, bpm=None, offset=0.0, fade_in=0.5, fade_out=1.5, xfade=0.08):
    """x (n, 2) at SR -> exactly `length` s, following fit_segments."""
    np = _np()
    src_len = len(x) / SR
    segs = fit_segments(src_len, length, bpm, offset)
    n = int(round(length * SR))
    out = np.zeros((n, x.shape[1]))
    half = int(xfade * SR / 2)
    for i, (a, b, d) in enumerate(segs):
        pre = half if i > 0 else 0
        post = half if i < len(segs) - 1 else 0
        s0, s1 = int(round(a * SR)) - pre, int(round(b * SR)) + post
        chunk = np.zeros((s1 - s0, x.shape[1]))
        lo, hi = max(0, s0), min(len(x), s1)
        if hi > lo:
            chunk[lo - s0:hi - s0] = x[lo:hi]
        g = np.ones(len(chunk))
        if pre:
            g[:2 * pre] *= np.sin(np.linspace(0, 1, 2 * pre) * np.pi / 2)
        if post:
            g[-2 * post:] *= np.cos(np.linspace(0, 1, 2 * post) * np.pi / 2)
        at = int(round(d * SR)) - pre
        lo_o, hi_o = max(0, at), min(n, at + len(chunk))
        if hi_o > lo_o:
            out[lo_o:hi_o] += (chunk * g[:, None])[lo_o - at:hi_o - at]
    fo = int(round(fade_out_start(length, bpm, offset, fade_out) * SR)) if fade_out else n
    return out * envelope(n, int(fade_in * SR), fo, n - fo)[:, None]


# ---------------------------------------------------------------- composing

NOTE = {"C": 0, "C#": 1, "Db": 1, "D": 2, "Eb": 3, "E": 4, "F": 5, "F#": 6, "Gb": 6, "G": 7, "Ab": 8, "A": 9, "Bb": 10, "B": 11}
QUALITY = {"maj": (0, 4, 7), "min": (0, 3, 7), "maj7": (0, 4, 7, 11), "min7": (0, 3, 7, 10), "sus2": (0, 2, 7),
           "sus4": (0, 5, 7), "add9": (0, 4, 7, 14)}
# Each mood: tempo, progression (root in semitones from the major tonic, quality), the sound.
MOODS = {
    "calm":     {"bpm": 72, "prog": [(0, "maj7"), (5, "maj7"), (9, "min7"), (7, "sus2")], "lead": "piano", "arp": "quarter"},
    "curious":  {"bpm": 96, "prog": [(0, "maj"), (7, "maj"), (9, "min"), (5, "maj")], "lead": "pluck", "arp": "eighth"},
    "tense":    {"bpm": 84, "prog": [(9, "min"), (5, "maj"), (2, "min"), (4, "maj")], "lead": "pulse", "arp": "pulse"},
    "sad":      {"bpm": 64, "prog": [(9, "min7"), (5, "maj7"), (0, "maj"), (7, "sus4")], "lead": "piano", "arp": "half"},
    "hopeful":  {"bpm": 100, "prog": [(0, "add9"), (7, "maj"), (9, "min7"), (5, "maj7")], "lead": "pluck", "arp": "eighth"},
    "dramatic": {"bpm": 90, "prog": [(9, "min"), (5, "maj"), (0, "maj"), (7, "maj")], "lead": "piano", "arp": "octaves"},
}
MOOD_WORDS = [
    ("tense", r"tens|danger|suspens|dark|omin|uneas|threat|creep|nervous|pulse|rising|low strings|cello|drone"),
    ("dramatic", r"dramat|epic|big|intense|urgent|climax|reveal|shock|power"),
    ("sad", r"sad|melanch|loss|somber|sombre|grief|bitter|tender|emotion|lonely|regret"),
    ("hopeful", r"hope|uplift|triumph|bright|upbeat|happy|joy|payoff|resolv|relie|victor|optimis|lift|swell|full|theme returns"),
    ("curious", r"curio|playful|light|quirk|wonder|intrig|mystery|explain|bouncy|pluck"),
    ("calm", r"calm|gentle|soft|peace|quiet|reflect|ambient|still|warm|cozy|slow"),
]
SPARSE = re.compile(r"held note|single note|sparse|minimal|barely", re.I)   # thins the arrangement to energy 1
SILENT = re.compile(r"^\s*(none|no music|silence|silent|drop ?out|out)\s*$", re.I)


def mood_for(cue, energy=3):
    text = (cue or "").lower()
    for mood, pat in MOOD_WORDS:
        if re.search(pat, text):
            return mood
    return "curious" if energy >= 3 else "calm"


def voice_lead(prev, tones, lo=55, hi=74):
    """Chord tones -> 4 MIDI notes in about lo…hi. With a previous chord,
    each voice moves to the nearest chord tone, then any missing tone takes
    the voice that moves least (smooth voice leading); without one, close
    position from the root around the middle of the range."""
    pcs = list(dict.fromkeys(t % 12 for t in tones))

    def near(p, pc):
        up = p + (pc - p) % 12
        n = up if up - p <= p - (up - 12) else up - 12
        while n < lo:
            n += 12
        while n > hi + 4:
            n -= 12
        return n

    if not prev:
        root = lo + (pcs[0] - lo) % 12
        if root < 57:
            root += 12
        notes = [root] + [root + (pc - pcs[0]) % 12 for pc in pcs[1:]]
        i = 0
        while len(notes) < 4:                                   # double from the root up, an octave higher
            notes.append(notes[i] + 12)
            i += 1
        return sorted(notes[:4])
    voices = [min((near(p, pc) for pc in pcs), key=lambda n: abs(n - p)) for p in prev]
    for pc in pcs:
        if pc in {v % 12 for v in voices}:
            continue
        counts = {}
        for v in voices:
            counts[v % 12] = counts.get(v % 12, 0) + 1
        free = [i for i, v in enumerate(voices) if counts[v % 12] > 1] or list(range(len(voices)))
        i = min(free, key=lambda i: abs(near(prev[i], pc) - prev[i]))
        voices[i] = near(prev[i], pc)
    return sorted(voices)


def midi_hz(n):
    return 440.0 * 2 ** ((n - 69) / 12)


@functools.lru_cache(maxsize=512)
def _note(kind, n, dur):
    """One note at velocity 1 (mono, cached by instrument, pitch and length)."""
    np = _np()
    t = np.arange(int(dur * SR)) / SR
    f = midi_hz(n)
    s = np.zeros_like(t)
    if kind == "piano":
        for h in range(1, 9):
            fh = f * h * math.sqrt(1 + 0.0004 * h * h)
            if fh > 7000:
                break
            s += (1 / h ** 1.7) * np.exp(-t * (0.8 + 0.55 * h)) * np.sin(2 * np.pi * fh * t + 0.3 * h)
        s *= np.minimum(1, t / 0.004) * 0.38
    elif kind == "pluck":
        for h in range(1, 7):
            if f * h > 7000:
                break
            s += (1 / h ** 1.4) * np.exp(-t * (2.2 + 0.9 * h * h)) * np.sin(2 * np.pi * f * h * t + 0.7 * h)
        s *= np.minimum(1, t / 0.003) * 0.32
    elif kind == "pad":
        att, rel = min(1.2, dur / 3), min(1.5, dur / 3)
        for det in (-0.06, 0.0, 0.06):
            ff = f * 2 ** (det / 12)
            for h in (1, 2, 3):
                s += (1 / h ** 2) * np.sin(2 * np.pi * ff * h * t + det * 40 + h)
        s *= (1 + 0.08 * np.sin(2 * np.pi * 0.21 * t)) * np.minimum(1, t / att) * np.clip((dur - t) / rel, 0, 1) * 0.06
    elif kind == "bass":
        s = np.sin(2 * np.pi * f * t) + 0.25 * np.sin(4 * np.pi * f * t) + 0.08 * np.sin(6 * np.pi * f * t)
        s *= np.minimum(1, t / 0.012) * np.exp(-t * 1.6) * np.clip((dur - t) / 0.05, 0, 1) * 0.42
    elif kind == "bell":
        s = (np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * f * 2.76 * t) + 0.12 * np.sin(2 * np.pi * f * 5.4 * t))
        s *= np.minimum(1, t / 0.002) * np.exp(-t * 3.2) * 0.14
    elif kind == "kick":
        ph = 2 * np.pi * np.cumsum(48 + 70 * np.exp(-t * 28)) / SR
        s = np.sin(ph) * np.exp(-t * 9) * 0.5
    elif kind == "shaker":
        from scipy.signal import butter, sosfilt
        rng = np.random.default_rng(n)
        s = sosfilt(butter(2, [2500, 6000], "band", fs=SR, output="sos"), rng.standard_normal(len(t)))
        s *= np.exp(-t * 55) * np.minimum(1, t / 0.004) * 0.05
    rel = min(len(s), int(0.02 * SR))                               # every note ends with a release: no click
    if rel:
        s[-rel:] *= np.cos(np.linspace(0, 1, rel) * np.pi / 2)
    return s.astype(np.float32)


class Bed:
    """A stereo buffer from `origin` s for `length` s; times given in video seconds."""

    def __init__(self, length, origin=0.0):
        np = _np()
        self.origin = origin
        self.n = int(round(length * SR))
        self.buf = np.zeros((self.n, 2))

    def add(self, kind, n, at, dur, vel=1.0, pan=0.0):
        s = _note(kind, int(n), round(float(dur), 2))
        i = int(round((at - self.origin) * SR))
        if i >= self.n or i + len(s) <= 0:
            return
        lo = max(0, -i)
        j = min(self.n, i + len(s))
        seg = s[lo:j - i] * vel
        self.buf[i + lo:j, 0] += seg * math.sqrt(0.5 * (1 - pan))
        self.buf[i + lo:j, 1] += seg * math.sqrt(0.5 * (1 + pan))


def play_section(bed, sec, tonic, rng, beats=(), prev=None):
    """Writes one section into the bed. sec: {start, end, mood, energy(t)}."""
    m = MOODS[sec["mood"]]
    beat = 60.0 / m["bpm"]
    bar = 4 * beat
    t, k = sec["start"], 0
    while t < sec["end"] - 0.25:
        e = sec["energy"](t)
        root, q = m["prog"][k % len(m["prog"])]
        tones = [tonic + root + iv for iv in QUALITY[q]]
        prev = voice_lead(prev, tones)
        rest = min(bar, sec["end"] - t)
        drop = any(b["type"] == "pattern_break" and t - 0.05 <= b["t"] < t + bar for b in beats)
        bass_root = 36 + (tonic + root) % 12
        for nn in prev[:3]:                                          # pad: always, the glue
            bed.add("pad", nn, t, rest + 0.6, 0.9 if e <= 3 else 1.1, pan=(nn % 3 - 1) * 0.3)
        if not drop:
            if e >= 2:
                bed.add("bass", bass_root, t, min(2 * beat, rest), 0.9)
                if rest > 2 * beat:
                    bed.add("bass", bass_root + (7 if e >= 4 else 0), t + 2 * beat, min(2 * beat, rest - 2 * beat), 0.7)
            steps = {"half": 2, "quarter": 4, "eighth": 8, "pulse": 8, "octaves": 4}[m["arp"]]
            if e <= 1:
                steps = min(steps, 2)
            elif e == 2:
                steps = min(steps, 4)
            dt = bar / steps
            for i in range(steps):
                at = t + i * dt
                if at >= sec["end"] - 0.05:
                    break
                if m["arp"] == "pulse":
                    bed.add("pluck", bass_root + 12 + (7 if i % 4 == 3 else 0), at, dt * 1.6, 0.55 + 0.15 * (i % 2 == 0))
                elif m["arp"] == "octaves":
                    bed.add("piano", bass_root + 12, at, beat * 1.5, 0.6)
                    if e >= 3:
                        bed.add("piano", bass_root + 24, at + dt / 2, beat, 0.35)
                else:
                    nn = prev[[0, 1, 2, 3, 2, 1, 3, 2][i % 8]] + (12 if m["lead"] == "pluck" else 0)
                    bed.add(m["lead"], nn, at, dt * 2.2, (0.55 if i % 2 else 0.7), pan=0.35 if i % 2 else -0.35)
            if e >= 3 and m["lead"] == "piano" and k % 2 == 1:     # a quiet top line, every other bar
                for i, deg in enumerate(rng.choice([[3, 2], [2, 3], [3, 1]])):
                    at = t + (1 + 2 * i) * beat
                    if at < sec["end"] - 0.3:
                        bed.add("piano", prev[min(deg, 3)] + 12, at, beat * 1.8, 0.28, pan=0.2)
            if e >= 4:                                               # soft rhythm only at high energy
                for i in range(4):
                    if t + i * beat < sec["end"] - 0.05:
                        if i in (0, 2):
                            bed.add("kick", 36, t + i * beat, 0.3, 0.55)
                        bed.add("shaker", 60 + i, t + i * beat + beat / 2, 0.08, 0.8 if e >= 5 else 0.55, pan=0.25)
        t += bar
        k += 1
    for b in beats:                                                  # a swell into reveals and payoffs
        if b["type"] in ("reveal", "payoff") and sec["start"] + bar <= b["t"] < sec["end"]:
            top = prev[-1] + 12 if prev else tonic + 72
            bed.add("pad", top, b["t"] - bar, bar + 0.4, 1.4)
            bed.add("bell", top + 12, b["t"], 1.6, 0.9)
    return prev


def plan_sections(plan, length, cues=None):
    """Plan scenes -> (sections [{start, end, mood, cue, energy(t)}], beats [{t, type}])."""
    sc = sorted(plan["scenes"], key=lambda s: s["start_s"])
    plan_end = max(s["end_s"] for s in sc)
    starts = []
    for s in sc:
        ids = [l for l in s.get("script_line_ids", []) if cues and l in cues]
        starts.append(min(cues[l][0] for l in ids) if ids else s["start_s"] * length / plan_end)
    starts[0] = 0.0
    bounds = list(zip(starts, starts[1:] + [length]))

    def real(t):
        for s, (a, b) in zip(sc, bounds):
            if s["start_s"] - 1e-6 <= t < s["end_s"]:
                span = s["end_s"] - s["start_s"]
                return a + (t - s["start_s"]) * ((b - a) / span if span > 0 else 1)
        return t * length / plan_end

    groups, cur = [], None
    for s, (a, b) in zip(sc, bounds):
        cue = s.get("music_cue")
        key = cue.strip().lower() if isinstance(cue, str) and cue.strip() else None
        if cur is None or (key is not None and key != cur["key"]):
            cur = {"key": key if key is not None else (cur["key"] if cur else None), "cue": cue, "start": a, "end": b,
                   "scenes": [(a, b, int(s.get("energy", 3)))]}
            groups.append(cur)
        else:
            cur["end"] = b
            cur["scenes"].append((a, b, int(s.get("energy", 3))))
    sections = []
    for g in groups:
        if g["key"] is None or SILENT.match(g["key"]):
            continue
        scenes = g["scenes"]
        avg = sum((b - a) * e for a, b, e in scenes) / max(1e-6, sum(b - a for a, b, _ in scenes))

        cap = 1 if SPARSE.search(g["key"]) else 5

        def energy(t, scenes=scenes, cap=cap):
            for a, b, e in scenes:
                if a <= t < b:
                    return min(e, cap)
            return min(scenes[-1][2], cap)
        sections.append({"start": g["start"], "end": g["end"], "cue": g["cue"], "mood": mood_for(g["key"], round(avg)),
                         "energy": energy})
    beats = [{"t": real(float(b["at_s"])), "type": b.get("type", "")} for b in plan.get("beats", [])]
    return sections, beats


def master_bed(x, peak_db=-3.0):
    np = _np()
    from scipy.signal import butter, sosfiltfilt
    y = sosfiltfilt(butter(2, 35, "high", fs=SR, output="sos"), x, axis=0)
    y = sosfiltfilt(butter(2, 8000, "low", fs=SR, output="sos"), y, axis=0)     # no harsh highs
    pk = np.abs(y).max()
    if pk > 0:
        y = np.tanh(1.2 * y / pk) / math.tanh(1.2)                                  # gentle soft-clip
        y *= 10 ** (peak_db / 20) / np.abs(y).max()
    return y


def compose(plan, length, cues=None, seed=1, root=None):
    np = _np()
    rng = np.random.default_rng(seed)
    tonic = NOTE[root] if root else [0, 2, 5, 7, 10][seed % 5]
    sections, beats = plan_sections(plan, length, cues)
    n = int(round(length * SR))
    x, prev = np.zeros((n, 2)), None
    ring = 1.5                                                     # a section rings on this long into the next
    for sec in sections:                                           # each section in its own buffer, then placed
        bed = Bed(sec["end"] - sec["start"] + ring, sec["start"])
        prev = play_section(bed, sec, tonic, rng, [b for b in beats if sec["start"] <= b["t"] < sec["end"]], prev)
        y = bed.buf
        body = int(round((sec["end"] - sec["start"]) * SR))
        fi = min(int(0.05 * SR), body)
        y[:fi] *= np.sin(np.linspace(0, 1, fi) * np.pi / 2)[:, None]               # no click at the start
        if len(y) > body:
            y[body:] *= np.cos(np.linspace(0, 1, len(y) - body) * np.pi / 2)[:, None]   # the ring-out dies away
        a = int(round(sec["start"] * SR))
        m = min(len(y), n - a)
        if m > 0:
            x[a:a + m] += y[:m]
    end = int(max(0, length - 2.0) * SR)
    x[end:] *= np.cos(np.linspace(0, 1, len(x) - end) * np.pi / 2)[:, None]
    y = master_bed(x) if np.abs(x).max() > 0 else x
    report = {"length_s": round(length, 2), "tonic": [k for k, v in NOTE.items() if v == tonic][0],
              "sections": [{"start_s": round(s["start"], 2), "end_s": round(s["end"], 2), "cue": s["cue"], "mood": s["mood"],
                            "bpm": MOODS[s["mood"]]["bpm"], "progression": MOODS[s["mood"]]["prog"]} for s in sections],
              "beats_used": [b for b in beats if b["type"] in ("reveal", "payoff", "pattern_break")]}
    return y, report


# ---------------------------------------------------------------- build

def build(spec, out, used_out=None, episode_id=None):
    problems = map_problems(spec)
    if problems:
        raise SystemExit("music map refused: " + "; ".join(problems))
    np = _np()
    length = float(spec["length_s"])
    n = int(round(length * SR))
    bed = np.zeros((n, 2))
    base = spec.get("base")

    def fitted(p, plen):
        x = load(p["file"])
        bpm, off = p.get("bpm"), float(p.get("offset_s") or 0)
        if bpm in (None, "auto"):
            bpm, off, conf = estimate_tempo(x.mean(axis=1))
            if conf < 0.25:
                bpm = None
        return render_fit(x, plen, bpm, off, float(p.get("fade_in_s", 0.5)), float(p.get("fade_out_s", 1.5)),
                          float(p.get("xfade_s", 0.08 if bpm else 0.4)))

    if base:
        bed += fitted(base, length)
    for p in spec.get("parts", []):
        a = float(p["start_s"])
        b = length if p.get("end_s") is None else min(float(p["end_s"]), length)
        if b - a <= 0.2:
            continue
        ia, ib = int(round(a * SR)), int(round(b * SR))
        x = fitted({"fade_in_s": 1.0, **p}, (ib - ia) / SR)
        under = 0.0 if p.get("mode", "replace") == "replace" else 10 ** (-float(p.get("under_db", 12)) / 20)
        xf = int(float(p.get("crossfade_s", 1.0)) * SR)
        g = np.ones(n)
        g[ia:ib] = under
        for edge, down in ((ia, True), (ib, False)):               # ramps around each inner edge
            if edge <= 0 or edge >= n:
                continue
            lo, hi = max(0, edge - xf // 2), min(n, edge + xf // 2)
            u = np.linspace(0, 1, hi - lo)
            g[lo:hi] = (1 - u) * (1 if down else under) + u * (under if down else 1)
        bed = bed * g[:, None]
        bed[ia:ib] += x[:ib - ia]
    pk = np.abs(bed).max()
    if pk > 10 ** (-1 / 20):
        bed *= 10 ** (-1 / 20) / pk
    save(out, bed)
    used = music_used(length, base, spec.get("parts", []))
    if used_out:
        _write(used_out, ({"episode_id": episode_id} if episode_id else {}) | {"music": used})
    return {"file": out, "length_s": length, "music_used": used}


# ---------------------------------------------------------------- main

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("map")
    p.add_argument("--length", type=float, required=True)
    p.add_argument("--composed", required=True)
    p.add_argument("--requests", help="this round's music requests, mapped to the new cut (JSON list)")
    p.add_argument("--out")
    p = sub.add_parser("tempo")
    p.add_argument("file")
    p.add_argument("--out")
    p = sub.add_parser("fit")
    p.add_argument("src")
    p.add_argument("out")
    p.add_argument("--length", type=float, required=True)
    p.add_argument("--bpm", type=float)
    p.add_argument("--offset", type=float, default=0.0)
    p.add_argument("--no-bars", action="store_true", help="loop the whole file, no bar lines")
    p.add_argument("--fade-in", type=float, default=0.5)
    p.add_argument("--fade-out", type=float, default=1.5)
    p.add_argument("--xfade", type=float)
    p = sub.add_parser("compose")
    p.add_argument("--plan", required=True)
    p.add_argument("--cues")
    p.add_argument("--length", type=float, required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--root", choices=sorted(NOTE))
    p.add_argument("--report")
    p = sub.add_parser("build")
    p.add_argument("map")
    p.add_argument("--out", required=True)
    p.add_argument("--used", help="write the log_music_use list here")
    p.add_argument("--episode-id", help="put episode_id in --used, so it is bin/hub log_music_use @<file> as is")
    a = ap.parse_args(argv)

    if a.cmd == "map":
        reqs = _read(a.requests) if a.requests else []
        res = bed_map(a.length, a.composed, reqs)
    elif a.cmd == "tempo":
        bpm, off, conf = estimate_tempo(load(a.file).mean(axis=1))
        res = {"bpm": round(bpm, 2) if bpm else None, "offset_s": round(off, 3), "confidence": round(conf, 3)}
    elif a.cmd == "fit":
        x = load(a.src)
        bpm, off = (None, 0.0) if a.no_bars else (a.bpm, a.offset)
        if not a.no_bars and bpm is None:
            bpm, off, conf = estimate_tempo(x.mean(axis=1))
            bpm = bpm if conf >= 0.25 else None
        y = render_fit(x, a.length, bpm, off, a.fade_in, a.fade_out, a.xfade if a.xfade is not None else (0.08 if bpm else 0.4))
        save(a.out, y)
        res = {"file": a.out, "length_s": a.length, "bpm": bpm, "offset_s": off,
               "segments": [[round(s, 3), round(e, 3), round(d, 3)] for s, e, d in fit_segments(len(x) / SR, a.length, bpm, off)],
               "fade_out_from_s": round(fade_out_start(a.length, bpm, off, a.fade_out), 3)}
    elif a.cmd == "compose":
        sys.path.insert(0, HERE)
        import measure
        plan = measure.load_plan(a.plan)
        y, res = compose(plan, a.length, measure.read_cues(a.cues) if a.cues else None, a.seed, a.root)
        save(a.out, y)
        res["file"] = a.out
        if a.report:
            _write(a.report, res)
    else:
        res = build(_read(a.map), a.out, a.used, a.episode_id)
    text = json.dumps(res, indent=1, ensure_ascii=False)
    if getattr(a, "out", None) and a.cmd in ("map", "tempo"):
        _write(a.out, res)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
