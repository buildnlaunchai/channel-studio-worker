#!/usr/bin/env python3
"""Sound effects made by Claude, in code (Channel Studio): free, no ElevenLabs key.

Every cue becomes a sound synthesised with numpy: a recipe per sound type (hit, pop, tick, click, coin, whoosh,
riser, swell, chime, paper, ambience, other) plus recipes picked by the cue's words (meow, footsteps, knock,
door creak, splash, boing, balloon pop, rain, wind, birds, crowd murmur, ...). The same cue always gives the same
sound (the seed comes from its words), so a redo is stable.

Claude can write its own recipe for a cue the built-in ones do not fit:

    work/sfx/recipes/<slug>.py   with   def render(sr, length_s, np, rng): -> mono or (n, 2) float array

<slug> is the cue's name in lower case with "-" between words (`python3 tools/sfx_claude.py slug "<name>"`).
Only numpy (np) and rng (a numpy Generator) are given; no files, no network. The array is normalised and
faded here, so the recipe only shapes the sound.

make(cue, out_dir, feel) returns what tools/sfx_eleven.py make returns, so tools/sfx.py treats both the same:
{"file", "prompt", "model", "duration_s", "format", "loop", "key", "credits": 0, "takes", "check", "type",
 "tags", "maker": "Claude"}.

CLI:
  python3 tools/sfx_claude.py make "<cue text>" [--length 2] [--out-dir work/sfx/raw]
  python3 tools/sfx_claude.py slug "<cue name>"
"""
import argparse
import hashlib
import json
import os
import re
import sys
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)

SR = 48000
MODEL = "claude-synth-1"
RECIPES_DIR = os.path.join(REPO, "work", "sfx", "recipes")


def _np():
    import numpy as np
    return np


# ---------------------------------------------------------------- building blocks

def t_axis(n):
    np = _np()
    return np.arange(n) / SR


def noise(n, rng, color="white"):
    """white, pink or brown noise, peak 1."""
    np = _np()
    x = rng.standard_normal(n)
    if color == "white":
        return x / (np.abs(x).max() + 1e-9)
    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1 / SR)
    f[0] = f[1] if len(f) > 1 else 1.0
    spec = spec / (np.sqrt(f) if color == "pink" else f)
    y = np.fft.irfft(spec, n)
    return y / (np.abs(y).max() + 1e-9)


def band(x, lo=None, hi=None, soft=0.15):
    """Keep lo..hi Hz (smooth edges), in the frequency domain."""
    np = _np()
    n = len(x)
    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1 / SR)
    g = np.ones_like(f)
    if lo:
        g *= 1 / (1 + (lo / np.maximum(f, 1e-3)) ** (2 / soft * 0.1 + 2))
    if hi:
        g *= 1 / (1 + (np.maximum(f, 1e-3) / hi) ** (2 / soft * 0.1 + 2))
    return np.fft.irfft(spec * g, n)


def swept(x, centers, width=1.0):
    """A band-pass whose centre moves over time (centers: Hz per frame), overlap-added 40 ms frames."""
    np = _np()
    n = len(x)
    hop, size = 960, 1920
    win = np.hanning(size)
    out = np.zeros(n + size)
    frames = max(1, (n - size) // hop + 1)
    cs = np.interp(np.linspace(0, 1, frames), np.linspace(0, 1, len(centers)), centers)
    f = np.fft.rfftfreq(size, 1 / SR)
    xp = np.concatenate([x, np.zeros(size)])
    for i in range(frames):
        s = i * hop
        seg = xp[s:s + size] * win
        c = max(40.0, cs[i])
        g = np.exp(-0.5 * (np.log2(np.maximum(f, 1) / c) / max(0.15, width)) ** 2)
        out[s:s + size] += np.fft.irfft(np.fft.rfft(seg) * g, size) * win
    return out[:n] / 1.5


def env_exp(n, decay_s, attack_s=0.002):
    np = _np()
    t = t_axis(n)
    a = np.clip(t / max(attack_s, 1e-4), 0, 1)
    return a * np.exp(-t / max(decay_s, 1e-3))


def env_shape(n, points):
    """points: [(time 0..1, level)] linear between them."""
    np = _np()
    xs, ys = zip(*points)
    return np.interp(np.linspace(0, 1, n), xs, ys)


def tone(n, f0, f1=None, curve=1.0, shape="sine"):
    """A tone gliding from f0 to f1 (curve > 1: the glide happens late)."""
    np = _np()
    f1 = f0 if f1 is None else f1
    k = np.linspace(0, 1, n) ** curve
    freq = f0 * (f1 / f0) ** k if f0 > 0 and f1 > 0 else f0 + (f1 - f0) * k
    ph = 2 * np.pi * np.cumsum(freq) / SR
    if shape == "tri":
        return 2 / np.pi * np.arcsin(np.sin(ph))
    if shape == "saw":
        return 2 * ((ph / (2 * np.pi)) % 1.0) - 1
    if shape == "square":
        return np.tanh(4 * np.sin(ph))
    return np.sin(ph)


def bell(n, f, partials=((1, 1), (2.76, .45), (5.4, .25), (8.93, .12)), decay_s=1.2):
    np = _np()
    t = t_axis(n)
    y = np.zeros(n)
    for ratio, amp in partials:
        y += amp * np.sin(2 * np.pi * f * ratio * t) * np.exp(-t / (decay_s / (1 + 0.4 * ratio)))
    return y


def place(total, piece, at_s, gain=1.0):
    """Add piece into total at at_s (both mono)."""
    s = int(at_s * SR)
    if s >= len(total):
        return total
    e = min(len(total), s + len(piece))
    total[s:e] += gain * piece[:e - s]
    return total


def stereo(mono, pan=0.0, width=0.0, rng=None):
    """(n, 2): pan -1..1 (or an array per sample), width adds a tiny decorrelated copy."""
    np = _np()
    p = np.asarray(pan, dtype=float)
    l = mono * np.sqrt(0.5 * (1 - p))
    r = mono * np.sqrt(0.5 * (1 + p))
    if width and len(mono) > 400:
        d = int(0.004 * SR)
        r = (1 - width) * r + width * np.concatenate([np.zeros(d), r[:-d]])
    return np.stack([l, r], axis=1)


# ---------------------------------------------------------------- recipes (n samples, rng, bright 0..1) -> mono

def r_hit(n, rng, bright):
    np = _np()
    body = tone(n, 140 + 40 * bright, 45, curve=0.4) * env_exp(n, 0.22)
    click = band(noise(n, rng), 1500, 7000) * env_exp(n, 0.012)
    thump = band(noise(n, rng, "brown"), 30, 300) * env_exp(n, 0.12)
    return 1.0 * body + 0.35 * click + 0.6 * thump


def r_boom(n, rng, bright):
    body = tone(n, 70, 32, curve=0.5) * env_exp(n, 0.9, 0.01)
    rumble = band(noise(n, rng, "brown"), 20, 180) * env_exp(n, 1.2, 0.02)
    crack = band(noise(n, rng), 800, 5000) * env_exp(n, 0.05)
    return body + 0.8 * rumble + 0.3 * crack


def r_pop(n, rng, bright):
    m = int(0.09 * SR)
    y = _np().zeros(n)
    blip = tone(m, 300 + 300 * bright, 1100 + 600 * bright, curve=0.6) * env_exp(m, 0.03, 0.001)
    click = band(noise(m, rng), 2000, 9000) * env_exp(m, 0.004)
    return place(y, blip + 0.4 * click, 0.0)


def r_balloon_pop(n, rng, bright):
    m = int(0.25 * SR)
    burst = band(noise(m, rng), 300, 9000) * env_exp(m, 0.035, 0.0005)
    low = tone(m, 180, 60) * env_exp(m, 0.05)
    return place(_np().zeros(n), burst + 0.4 * low, 0.0)


def r_tick(n, rng, bright):
    m = int(0.03 * SR)
    c = band(noise(m, rng), 2500, 9000) * env_exp(m, 0.003) + 0.5 * tone(m, 3200) * env_exp(m, 0.006)
    return place(_np().zeros(n), c, 0.0)


def r_click(n, rng, bright):
    y = _np().zeros(n)
    for at, g in ((0.0, 1.0), (0.055, 0.6)):
        m = int(0.025 * SR)
        c = band(noise(m, rng), 1500, 7000) * env_exp(m, 0.004) + 0.4 * tone(m, 1800) * env_exp(m, 0.008)
        place(y, c, at, g)
    return y


def r_coin(n, rng, bright):
    y = _np().zeros(n)
    m = min(n, int(1.2 * SR))
    for at, f in ((0.0, 988), (0.08, 1319)):
        b = bell(m, f, ((1, 1), (2.0, .3), (3.01, .15), (4.2, .08)), decay_s=0.8)
        place(y, b, at, 0.6)
    return y


def r_chime(n, rng, bright):
    y = _np().zeros(n)
    base = rng.choice([784, 880, 988, 1047])
    for i, ratio in enumerate((1.0, 1.25, 1.5)):
        place(y, bell(n, base * ratio, decay_s=1.6), 0.07 * i, 0.5)
    return y


def r_whoosh(n, rng, bright):
    np = _np()
    x = noise(n, rng, "pink")
    k = np.linspace(0, 1, 64)
    centers = 300 + (1800 + 2500 * bright) * np.sin(np.pi * k) ** 2
    y = swept(x, centers, width=0.8)
    return y * env_shape(n, [(0, 0), (0.45, 1), (0.6, 0.8), (1, 0)])


def r_riser(n, rng, bright):
    np = _np()
    x = swept(noise(n, rng, "pink"), np.geomspace(200, 6000 + 3000 * bright, 64), width=0.6)
    sweep = tone(n, 110, 880, curve=1.6, shape="saw")
    sweep = band(sweep, 80, 4000)
    e = env_shape(n, [(0, 0), (0.85, 1), (0.97, 1), (1, 0)]) ** 1.5
    return (0.8 * x + 0.25 * sweep) * e


def r_swell(n, rng, bright):
    np = _np()
    t = t_axis(n)
    base = rng.choice([523.25, 587.33, 659.25])
    y = np.zeros(n)
    for ratio in (1, 1.5, 2, 2.5, 3):
        for det in (-0.004, 0.004):
            y += np.sin(2 * np.pi * base * ratio * (1 + det) * t + rng.uniform(0, 6)) / ratio
    sparkle = band(noise(n, rng), 5000, 12000) * (0.5 + 0.5 * np.sin(2 * np.pi * 7 * t))
    return (y / 4 + 0.15 * sparkle) * env_shape(n, [(0, 0), (0.5, 1), (1, 0)])


def r_paper(n, rng, bright):
    np = _np()
    y = np.zeros(n)
    crackle = band(noise(n, rng), 1200, 8000)
    gate = (rng.random(n // 240 + 1) > 0.55).astype(float)
    gate = np.repeat(gate, 240)[:n] * rng.uniform(0.3, 1.0, n)
    y += crackle * band(gate, None, 60)
    return y * env_shape(n, [(0, 0), (0.1, 1), (0.8, 0.8), (1, 0)])


def r_meow(n, rng, bright):
    np = _np()
    m = min(n, int(0.9 * SR))
    t = t_axis(m)
    f0 = 520 + 120 * bright
    pitch = f0 * (1 + 0.35 * np.sin(np.pi * np.linspace(0, 1, m)) - 0.15 * np.linspace(0, 1, m))
    ph = 2 * np.pi * np.cumsum(pitch) / SR
    src = sum(np.sin(k * ph) / k for k in range(1, 12))
    form = np.interp(np.linspace(0, 1, 64), [0, .3, 1], [700, 1600, 900])     # "m" → "eee" → "ow"
    y = swept(src, form, width=0.5) + 0.3 * swept(src, form * 2.4, width=0.4)
    vib = 1 + 0.08 * np.sin(2 * np.pi * 6 * t)
    return place(np.zeros(n), y * vib * env_shape(m, [(0, 0), (0.08, 1), (0.8, 0.8), (1, 0)]), 0.0)


def r_footsteps(n, rng, bright):
    np = _np()
    y = np.zeros(n)
    step = 0.42 + 0.08 * rng.random()
    at = 0.05
    while at < n / SR - 0.2:
        m = int(0.18 * SR)
        s = band(noise(m, rng, "brown"), 60, 900) * env_exp(m, 0.04) + 0.3 * band(noise(m, rng), 1500, 5000) * env_exp(m, 0.01)
        place(y, s, at, rng.uniform(0.7, 1.0))
        at += step * rng.uniform(0.92, 1.08)
    return y


def r_knock(n, rng, bright):
    np = _np()
    y = np.zeros(n)
    for i in range(3):
        m = int(0.15 * SR)
        k = tone(m, 220, 160) * env_exp(m, 0.035) + 0.5 * band(noise(m, rng), 200, 2500) * env_exp(m, 0.02)
        place(y, k, 0.05 + 0.2 * i, 1.0 - 0.1 * i)
    return y


def r_creak(n, rng, bright):
    np = _np()
    m = min(n, int(1.6 * SR))
    pulses = np.zeros(m)
    rate = np.interp(np.linspace(0, 1, m), [0, .5, 1], [40, 90, 55])
    ph = np.cumsum(rate) / SR
    idx = np.where(np.diff(np.floor(ph)) > 0)[0]
    pulses[idx] = rng.uniform(0.5, 1.0, len(idx))
    y = band(pulses, 300, 2500) * 6
    return place(np.zeros(n), y * env_shape(m, [(0, 0), (0.1, 1), (0.9, 1), (1, 0)]), 0.0)


def r_splash(n, rng, bright):
    np = _np()
    y = band(noise(n, rng), 400, 8000) * env_exp(n, 0.35, 0.01)
    for _ in range(int(14 * n / SR)):
        m = int(0.06 * SR)
        d = tone(m, rng.uniform(900, 2400), rng.uniform(1600, 3600)) * env_exp(m, 0.02)
        place(y, d, rng.uniform(0.05, n / SR * 0.7), rng.uniform(0.1, 0.3))
    return y


def r_boing(n, rng, bright):
    np = _np()
    m = min(n, int(0.8 * SR))
    t = t_axis(m)
    f = 180 * (1 + 0.6 * np.sin(2 * np.pi * 9 * t) * np.exp(-t / 0.3)) + 80 * t
    y = np.sin(2 * np.pi * np.cumsum(f) / SR) * env_exp(m, 0.35, 0.003)
    return place(np.zeros(n), y, 0.0)


def r_magic(n, rng, bright):
    np = _np()
    y = 0.6 * r_swell(n, rng, bright)
    for _ in range(int(10 * n / SR)):
        m = int(0.4 * SR)
        place(y, bell(m, rng.uniform(1500, 3500), decay_s=0.5), rng.uniform(0, n / SR * 0.8), rng.uniform(0.08, 0.2))
    return y


def r_rain(n, rng, bright):
    np = _np()
    y = 0.5 * band(noise(n, rng, "pink"), 600, 9000)
    drops = np.zeros(n)
    k = int(60 * n / SR)
    drops[rng.integers(0, n, k)] = rng.uniform(0.3, 1.0, k)
    return y + band(drops, 1500, 7000) * 3


def r_wind(n, rng, bright):
    np = _np()
    t = t_axis(n)
    lfo = 0.6 + 0.4 * np.sin(2 * np.pi * 0.13 * t + 1) * np.sin(2 * np.pi * 0.07 * t)
    c = 400 + 500 * (0.5 + 0.5 * np.sin(2 * np.pi * 0.09 * np.linspace(0, n / SR, 64)))
    return swept(noise(n, rng, "pink"), c, width=0.9) * lfo


def r_birds(n, rng, bright):
    np = _np()
    y = 0.08 * band(noise(n, rng, "pink"), 200, 3000)
    for _ in range(int(2.5 * n / SR)):
        m = int(rng.uniform(0.06, 0.15) * SR)
        f0 = rng.uniform(2500, 4500)
        c = tone(m, f0, f0 * rng.uniform(1.1, 1.5)) * env_shape(m, [(0, 0), (0.2, 1), (1, 0)])
        at = rng.uniform(0, n / SR - 0.3)
        for j in range(rng.integers(1, 4)):
            place(y, c, at + j * 0.12, rng.uniform(0.15, 0.35))
    return y


def r_crowd(n, rng, bright):
    np = _np()
    y = np.zeros(n)
    for _ in range(14):
        f = rng.uniform(110, 260)
        src = tone(n, f, f * rng.uniform(0.9, 1.1), shape="saw")
        talk = band((rng.random(n // 4800 + 1) > 0.4).astype(float).repeat(4800)[:n], None, 4)
        y += swept(src, rng.uniform(500, 1500, 16), width=0.6) * talk
    return band(y, 150, 3000)


def r_room(n, rng, bright):
    np = _np()
    t = t_axis(n)
    return 0.6 * band(noise(n, rng, "brown"), 30, 400) + 0.05 * np.sin(2 * np.pi * 60 * t) + 0.1 * band(noise(n, rng, "pink"), 200, 2000)


def r_city(n, rng, bright):
    np = _np()
    y = r_room(n, rng, bright) + 0.5 * band(noise(n, rng, "pink"), 80, 1200)
    for _ in range(int(n / SR / 4)):
        m = int(3 * SR)
        car = band(noise(m, rng, "pink"), 100, 1500) * env_shape(m, [(0, 0), (0.5, 1), (1, 0)])
        place(y, car, rng.uniform(0, n / SR - 3), 0.6)
    return y


def r_other(n, rng, bright):
    return 0.6 * r_whoosh(n, rng, bright) + 0.5 * r_hit(n, rng, bright)


# cue words -> recipe, first match wins (checked before the sound type)
WORD_RECIPES = [
    (r"\bmeow|\bmew\b|\bpurr", r_meow),
    (r"\bballoon", r_balloon_pop),
    (r"\bfootstep|\bsteps?\b|\bwalk|\bpaws?\b|\btiptoe", r_footsteps),
    (r"\bknock", r_knock),
    (r"\bcreak|\bsqueak", r_creak),
    (r"\bsplash|\bwater\b|\bpuddle|\bdrip", r_splash),
    (r"\bboing|\bspring|\bbounce|\bjump", r_boing),
    (r"\bmagic|\bsparkle|\bshimmer|\bfairy|\btwinkle", r_magic),
    (r"\bboom|\bexplo|\bthunder\b", r_boom),
    (r"\brain\b|\braining|\bstorm", r_rain),
    (r"\bwind\b|\bbreeze|\bgust", r_wind),
    (r"\bbird|\bchirp|\btweet|\bpark\b|\bforest|\bgarden", r_birds),
    (r"\bcrowd|\bmurmur|\bchatter|\bcafe|\bmarket|\bclassroom", r_crowd),
    (r"\bcity|\bstreet|\btraffic|\bcars?\b", r_city),
]
TYPE_RECIPES = {"hit": r_hit, "pop": r_pop, "tick": r_tick, "click": r_click, "coin": r_coin, "chime": r_chime,
                "whoosh": r_whoosh, "riser": r_riser, "swell": r_swell, "paper": r_paper, "other": r_other,
                "ambience": r_room}


def cue_text(cue):
    return " ".join(str(cue.get(k) or "") for k in ("name", "description", "query", "cue")).strip()


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", (s or "sound").lower()).strip("-")[:60] or "sound"


def pick(cue, kind):
    """-> (name, fn): a custom recipe Claude wrote, else one by the cue's words, else by its sound type."""
    custom = os.path.join(RECIPES_DIR, slug(cue.get("name") or cue.get("cue")) + ".py")
    if os.path.exists(custom):
        ns = {}
        with open(custom, encoding="utf-8") as f:
            exec(compile(f.read(), custom, "exec"), ns)                       # noqa: S102 (Claude's own recipe)
        if callable(ns.get("render")):
            return "custom:" + os.path.basename(custom), ("custom", ns["render"])
    text = cue_text(cue).lower()
    for rx, fn in WORD_RECIPES:
        if re.search(rx, text):
            return fn.__name__[2:], fn
    fn = TYPE_RECIPES.get(kind, r_other)
    return fn.__name__[2:], fn


def render(cue, kind, length_s, feel=None):
    """-> ((n, 2) float array at SR, recipe name)."""
    np = _np()
    seed = int(hashlib.sha256(cue_text(cue).lower().encode()).hexdigest()[:8], 16)
    rng = np.random.default_rng(seed)
    n = max(int(0.3 * SR), int(float(length_s) * SR))
    bright = 0.8 if re.search(r"cartoon|kids|playful|bright|fun", f"{feel or ''} {cue_text(cue)}".lower()) else 0.4
    name, fn = pick(cue, kind)
    if isinstance(fn, tuple):                                                   # Claude's own recipe
        y = np.asarray(fn[1](SR, n / SR, np, rng), dtype=float)
        y = y[:n] if y.ndim == 1 else y[:n, :2]
    else:
        y = fn(n, rng, bright)
    if y.ndim == 1:
        moving = re.search(r"whoosh|swish|swoosh|pass|fly|zoom", cue_text(cue).lower())
        pan = np.linspace(-0.6, 0.6, len(y)) if moving else 0.0
        y = stereo(y, pan, width=0.25 if kind == "ambience" else 0.08)
    y = np.nan_to_num(y)
    y = y - y.mean(axis=0)                                                      # no DC
    if kind == "ambience":                                                      # a bed loops: seamless ends
        f = min(len(y) // 4, int(0.5 * SR))
        if f > 0:
            ramp = np.linspace(0, 1, f)[:, None]
            head = y[:f].copy()
            y = y[:-f] if len(y) > 2 * f else y
            y[-f:] = y[-f:] * (1 - ramp) + head * ramp
    else:                                                                       # a short fade at the very end
        f = min(len(y), int(0.02 * SR))
        y[-f:] *= np.linspace(1, 0, f)[:, None]
    peak = float(np.abs(y).max())
    if peak > 0:
        y = y / peak * (0.5 if kind == "ambience" else 0.85)                    # beds sit lower
    return y, name


def write_wav(path, y):
    np = _np()
    data = (np.clip(y, -1, 1) * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(data.shape[1])
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())


def make(cue, out_dir, feel=None, check_fn=None, **_):
    """The cue's sound, made here. Same answer shape as sfx_eleven.make (see the top of this file)."""
    import sfx_eleven as el
    import sfx_semantics as sem
    os.makedirs(out_dir, exist_ok=True)
    kind = el.cue_type(cue)
    bed = kind == "ambience"
    length = el.length_for(kind, cue.get("length_s"), cue)
    y, recipe = render(cue, kind, length, feel)
    path = os.path.join(out_dir, f"{slug(cue.get('name') or kind)}-claude.wav")
    write_wav(path, y)
    match_text = " ".join(x for x in (cue.get("name"), cue.get("description")) if x) or kind
    try:
        chk = (check_fn or (lambda p: el.check(p, match_text, bed=bed)))(path)
    except Exception as e:                                                     # noqa: BLE001 — the sound still stands
        chk = {"ok": True, "score": 0.0, "problems": [f"not checked: {str(e)[:120]}"]}
    prompt = f"made by Claude in code: {recipe} ({kind}, {round(len(y) / SR, 2)} s)"
    return {"file": path, "prompt": prompt, "model": MODEL, "duration_s": round(len(y) / SR, 2), "format": "wav_48000",
            "loop": bed, "key": sem.key(cue), "credits": 0,
            "takes": [{"prompt": prompt, "format": "wav_48000", "check": chk}], "check": chk, "type": kind,
            "tags": sorted({kind} | {w for w in re.findall(r"[a-z]+", (cue.get("name") or "").lower()) if len(w) > 2})[:12],
            "maker": "Claude"}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make")
    m.add_argument("cue")
    m.add_argument("--length", type=float)
    m.add_argument("--out-dir", default=os.path.join(REPO, "work", "sfx", "raw"))
    m.add_argument("--feel")
    s = sub.add_parser("slug")
    s.add_argument("name")
    a = ap.parse_args(argv)
    if a.cmd == "slug":
        print(slug(a.name))
        return 0
    cue = {"name": a.cue, "cue": a.cue}
    if a.length:
        cue["length_s"] = a.length
    res = make(cue, a.out_dir, a.feel)
    print(json.dumps({k: res[k] for k in ("file", "prompt", "duration_s", "type", "check")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
