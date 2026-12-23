#!/usr/bin/env python3
"""Clean SFX, mix voice + music + SFX with the voice on top, and master.

    python3 tools/mixdown.py process <in.(wav|mp3|…)> <out.wav> [--length <cue s>] [--kind hit|whoosh|riser|ambience]
                                     [--reverb 0.1] [--lowpass auto|off|<Hz>] [--level -20]
    python3 tools/mixdown.py mix --vo vo.wav [--music music.wav] [--cues sfx_cues.json] --out mix.wav --stems <dir>
                                 [--narration planned|none]
    python3 tools/mixdown.py master <mix.wav> <master.wav> [--lufs -14] [--tp -1]

process — every SFX goes through this before the mix (hub batch 3):
  trim silence (keeps 10 ms before the onset). A ONE-SHOT is never cut
  mid-sound: it plays its natural tail and ends only where that tail has
  died away (40 dB under its peak, at the earliest after --length). A riser
  keeps its end so the peak lands on the cue (cut from the start). A BED
  (--kind ambience: rain, room tone, a ticking clock) is looped with 1.5 s
  equal-power crossfades to --length (the scene's span), or the steadiest
  stretch of it when it is longer; --muffled (heard behind a window)
  low-passes it at 3.2 kHz. Then high-pass (100 Hz, a bed 60 Hz), a gentle
  high shelf above 6.5 kHz on every sound (-3 dB, -6 dB when bright), a
  de-esser on the band above 5 kHz, a low-pass at 10 kHz when it is still
  harsh, a touch of small-room reverb (--reverb, beds none), curved
  (raised-cosine) fades at both ends, always: 6–15 ms in for hits, 30–150 ms
  for whooshes and risers, 150–800 ms out for one-shots, 0.5–1.5 s in and
  out for beds; normalize the active part to --level dBFS RMS (beds at most
  -28) and a soft limiter at -3 dBFS. Writes <out.wav> and prints what it
  did, with the part of the file used (start_s, end_s), loops and fades.

mix — cues JSON: [{"file": "work/sfx/whoosh.wav", "at_s": 12.3, "gain_db": 0, "pan": 0}]
  (files already processed; "kind": "ambience" = a bed). The voice is never
  changed. Each one-shot is set so its loudest 400 ms sits --sfx-under dB
  (default 10) under the voice there while someone speaks, and --gap-under
  (8) under the speech level between lines; a bed sits --bed-gap (14) under
  the speech level. Then a SIDECHAIN per bus (one-shots, beds, and their
  sum): in every 400 ms window the bus stays --sfx-under / --bed-under (18)
  dB under the voice while someone speaks and --gap-under / --bed-gap under
  the speech level between lines (smooth: a lookahead minimum and a moving
  average; the band under 250 Hz counts +6 dB, so a thump or a rumble never
  sits over the voice). Never louder than the voice. gain_db can lower a
  cue, never raise it past those limits. --end-fade (2 s): the last 2 s of
  the mix (voice, music, SFX) fade to silence together; mix.json says if the
  voice still speaks inside it (the end card must hold longer). Music sits --music-gap dB under the speech level
  between lines and ducks by --duck dB more while someone speaks (smooth
  attack and release). Writes the pre-master mix and the stems (vo.wav,
  music.wav, sfx.wav) at their mixed gains, plus mix.json with every gain:
  QC checks the stems with `tools/measure.py audio`.
  --narration planned (the default): a voice-over with no speech in it is
  refused (exit 5, a plain message) — a silent voice-over never reaches a
  mix (contract 24). --narration none (a No voice sample): --vo is optional
  and the mix is music and SFX only (SFX at -26 dBFS, music at -28 dBFS).

master — two-pass ffmpeg loudnorm to --lufs integrated, --tp true peak.

Needs numpy, scipy, soundfile and ffmpeg.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

import numpy as np
import soundfile as sf
from scipy.signal import butter, fftconvolve, sosfilt, sosfiltfilt

SR = 44100


def ffmpeg():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def load(path, channels=2):
    """Any audio file -> float64 array (n, channels) at 44.1 kHz."""
    raw = subprocess.run([ffmpeg(), "-v", "error", "-i", path, "-ac", str(channels), "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).astype(np.float64).reshape(-1, channels)


def db(x):
    return 20 * np.log10(np.maximum(x, 1e-9))


def rms_frames(mono, win=0.4, hop=0.1):
    n, h = int(win * SR), int(hop * SR)
    if len(mono) < n:
        mono = np.pad(mono, (0, n - len(mono)))
    idx = np.arange(0, len(mono) - n + 1, h)
    cs = np.concatenate([[0.0], np.cumsum(mono * mono)])
    return np.sqrt((cs[idx + n] - cs[idx]) / n), idx


def hf_share(x, cut=9000.0):
    mono = x.mean(axis=1)
    spec = np.abs(np.fft.rfft(mono)) ** 2
    f = np.fft.rfftfreq(len(mono), 1 / SR)
    return float(spec[f >= cut].sum() / (spec[f >= 40].sum() + 1e-18))


def low_share(x, cut=250.0):
    """The share of a sound's energy under `cut` Hz (a thump, a rumble)."""
    mono = x.mean(axis=1)
    spec = np.abs(np.fft.rfft(mono)) ** 2
    f = np.fft.rfftfreq(len(mono), 1 / SR)
    return float(spec[(f >= 20) & (f < cut)].sum() / (spec[f >= 20].sum() + 1e-18))


def low_band(mono, cut=250.0):
    """The part of a signal under `cut` Hz (zero phase)."""
    return sosfiltfilt(butter(2, cut, "low", fs=SR, output="sos"), mono)


def room_ir(seconds=0.35, seed=7):
    """A small, dark room: decaying filtered noise used only as a reverb impulse."""
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    t = np.arange(n) / SR
    ir = rng.standard_normal(n) * np.exp(-t * 6.9 / seconds)
    ir = sosfilt(butter(2, [250, 5000], "band", fs=SR, output="sos"), ir)
    return ir / np.sqrt(np.sum(ir ** 2))


# ---------------------------------------------------------------- cut and fades

KINDS = ("hit", "whoosh", "riser", "ambience")        # None = unknown: keep the onset, a short fade-in
RULE = {"hit": "onset", "whoosh": "onset", "riser": "peak_end", "ambience": "steady", None: "onset"}
HOP = 0.005                                           # the cut's envelope: 5 ms RMS frames


def curve(n, rising=True):
    """A raised-cosine fade of n samples: 0 -> 1 (or 1 -> 0), zero slope at both ends, never linear, never a step."""
    if n <= 1:
        return np.ones(max(n, 0)) if rising else np.zeros(max(n, 0))
    c = 0.5 - 0.5 * np.cos(np.pi * np.linspace(0.0, 1.0, n))
    return c if rising else c[::-1]


def apply_fades(x, fi, fo):
    """Curved fades of fi and fo samples at the two ends (in place): the first and last samples are 0."""
    fi, fo = max(2, min(fi, len(x))), max(2, min(fo, len(x)))
    x[:fi] *= curve(fi, True)[:, None]
    x[len(x) - fo:] *= curve(fo, False)[:, None]
    return x


def env_db(mono, hop=HOP):
    h = max(1, int(hop * SR))
    n = len(mono) // h
    if n == 0:
        return np.array([db(np.sqrt(np.mean(mono ** 2)) + 1e-12)])
    fr = mono[: n * h].reshape(n, h)
    return 20 * np.log10(np.sqrt(np.mean(fr ** 2, axis=1)) + 1e-12)


def transient_zone(e, rise_db=6.0, before=4, after=10):
    """Frames where a cut would go through a transient: just before and during a sharp rise (> rise_db per 5 ms)
    to a level that counts (within 30 dB of the loudest frame)."""
    bad = np.zeros(len(e), bool)
    for j in np.where((np.diff(e) > rise_db) & (e[1:] > e.max() - 30))[0] + 1:
        bad[max(0, j - before): j + after] = True
    return bad


def snap(mono, i, radius_s=0.002):
    """The zero crossing nearest sample i (within radius), else i."""
    r = int(radius_s * SR)
    a, b = max(1, i - r), min(len(mono) - 1, i + r)
    if b <= a:
        return int(np.clip(i, 0, len(mono)))
    seg = mono[a - 1: b + 1]
    zc = np.where(np.signbit(seg[:-1]) != np.signbit(seg[1:]))[0] + a
    return int(zc[np.argmin(np.abs(zc - i))]) if len(zc) else int(i)


def quiet_point(e, lo, hi, target, ref_db, bad):
    """The best frame in [lo, hi) to cut at: fallen 20 dB below ref_db (nearest the target), else the quietest;
    never inside a transient."""
    lo, hi = max(0, lo), min(len(e), hi)
    idx = np.arange(lo, hi)
    idx = idx[~bad[lo:hi]] if hi > lo else idx
    if not len(idx):
        return int(np.clip(target, 0, len(e)))
    quiet = idx[e[idx] <= ref_db - 20]
    if len(quiet):
        return int(quiet[np.argmin(np.abs(quiet - target))])
    m = e[idx].min()
    near = idx[e[idx] <= m + 1.0]
    return int(near[np.argmin(np.abs(near - target))])


def cut(x, length_s, kind=None, tail_s=None):
    """The part of a long sound the cue needs. -> (x[a:b], a, b, rule).

    onset    (hits, pops, ticks, clicks, impacts, whooshes, chimes, coins, unknown): from just before the first
             strong onset, with its natural tail, to a quiet point near the cue length;
    peak_end (risers, swells, reverse sounds): the peak lands at the end (a short tail after it), cut from the start;
    steady   (ambiences, beds): the steadiest, cleanest stretch of the cue length.
    Every cut sits at a quiet point (the tail 20 dB down) or a zero crossing, never inside a transient."""
    rule = RULE.get(kind, "onset")
    mono = x.mean(axis=1)
    n, L, h = len(x), int(round(length_s * SR)), int(HOP * SR)
    e = env_db(mono)
    top = e.max()
    bad = transient_zone(e)
    F = max(1, L // h)
    if rule == "onset":
        k = int(np.argmax(e >= top - 12))                         # the first strong onset
        es = np.convolve(e, np.ones(5) / 5, mode="same")           # 25 ms smoothing: noise is not a dip
        while k > 0 and es[k - 1] < es[k] + 0.5 and es[k - 1] > top - 20:   # back to where it starts rising
            k -= 1
        a = max(0, k * h - int(0.005 * SR))
        ref = e[k: k + max(1, int(0.3 / HOP))].max()
        f = quiet_point(e, k + int(0.8 * F), k + int(1.25 * F) + 1, k + F, ref, bad)
        b = min(n, f * h)
    elif rule == "peak_end":
        p = int(np.where(e >= top - 1.0)[0][-1])                  # the climax (the last frame near the top)
        t = int((tail_s or min(0.4, max(0.08, 0.2 * length_s))) / HOP)
        f = quiet_point(e, p + max(1, t // 2), p + 2 * t + 1, p + t, top, np.zeros(len(e), bool))
        b = min(n, max(f, p + 1) * h)
        s0 = (b - L) // h
        g = quiet_point(e, s0 - F // 10, s0 + F // 10 + 1, s0, e.max(), bad)
        a = max(0, g * h)
    else:                                                         # steady
        if F >= len(e):
            a, b = 0, n
        else:
            c1, c2 = np.concatenate([[0], np.cumsum(e)]), np.concatenate([[0], np.cumsum(e ** 2)])
            jumps = np.concatenate([[0], np.cumsum(np.concatenate([[0], np.abs(np.diff(e)) > 6]))])
            m = len(e) - F + 1
            mean = (c1[F:F + m] - c1[:m]) / F
            var = np.maximum((c2[F:F + m] - c2[:m]) / F - mean ** 2, 0)
            score = np.sqrt(var) + 3.0 * (jumps[F:F + m] - jumps[:m]) + 0.2 * np.maximum(0, top - 30 - mean)
            s0 = int(np.argmin(score))
            a, b = s0 * h, min(n, (s0 + F) * h)
    a, b = snap(mono, a), snap(mono, b)
    if b - a < int(0.02 * SR):
        a, b = 0, min(n, max(L, int(0.02 * SR)))
    return x[a:b].copy(), int(a), int(b), rule


def fade_lengths(kind, dur_s, tail_s=0.0, cut_start=False):
    """Fade-in and fade-out in seconds (hub batch 3: every sound eases in and out, never a step).
    Hits keep their punch (6–15 ms in), soft sounds blend (30–150 ms in); one-shots fade out over their last
    150–800 ms (the tail itself has already died away: process never cuts before it); a bed (ambience)
    eases in and out over 0.5–1.5 s."""
    if kind == "ambience":
        f = min(1.5, max(0.5, 0.15 * dur_s))
        f = min(f, 0.3 * dur_s)
        return f, f
    if kind in ("whoosh", "riser"):
        fi = min(0.15, max(0.03, 0.08 * dur_s))
    else:                                         # hits and unknown: keep the punch, but never a click
        fi = 0.015 if (cut_start or kind is None) else 0.006
    if kind == "riser":
        fo = min(0.4, max(0.08, tail_s or 0.2 * dur_s))
    else:
        fo = min(0.8, max(0.15, 0.3 * dur_s, 0.6 * tail_s))
    fi = max(0.003, min(fi, 0.3 * dur_s))
    fo = max(0.003, min(fo, 0.6 * dur_s))
    return fi, fo


def tail_after_peak(x):
    """Seconds from the last loud frame (within 12 dB of the top) to the end."""
    e = env_db(x.mean(axis=1))
    return (len(e) - 1 - int(np.where(e >= e.max() - 12)[0][-1])) * HOP


def natural_end(x, min_len, floor_db=-40.0, hold_s=0.06):
    """Where a one-shot has really finished: the first point at or after min_len samples where its level has
    stayed floor_db under the peak for hold_s. -> samples (len(x) when it rings to the end)."""
    mono = x.mean(axis=1)
    e = env_db(mono)
    es = np.convolve(e, np.ones(5) / 5, mode="same")
    top = e.max()
    need = max(1, int(hold_s / HOP))
    start = int(min_len // max(1, int(HOP * SR)))
    quiet = es <= top + floor_db
    run = 0
    for i in range(start, len(es)):
        run = run + 1 if quiet[i] else 0
        if run >= need:
            return min(len(x), snap(mono, (i + 1) * int(HOP * SR)))
    return len(x)


def loop_fill(x, n, xfade_s=1.5):
    """A bed repeated to n samples with equal-power crossfades (no gap, no click, no level dip)."""
    if len(x) >= n:
        return x[:n].copy(), 0
    xf = int(min(xfade_s, 0.25 * len(x) / SR) * SR)
    xf = max(xf, int(0.05 * SR))
    t = np.linspace(0.0, 1.0, xf)[:, None]
    fo, fi = np.cos(t * np.pi / 2), np.sin(t * np.pi / 2)
    out, loops = x.copy(), 0
    while len(out) < n:
        out = np.concatenate([out[:-xf], out[-xf:] * fo + x[:xf] * fi, x[xf:]])
        loops += 1
    return out[:n].copy(), loops


def _biquad_shelf(f0, gain_db, q=0.707, high=True):
    """RBJ cookbook shelf as a second-order section."""
    A = 10 ** (gain_db / 40)
    w0 = 2 * np.pi * f0 / SR
    alpha = np.sin(w0) / (2 * q)
    cw = np.cos(w0)
    sA = 2 * np.sqrt(A) * alpha
    if high:
        b = [A * ((A + 1) + (A - 1) * cw + sA), -2 * A * ((A - 1) + (A + 1) * cw), A * ((A + 1) + (A - 1) * cw - sA)]
        a = [(A + 1) - (A - 1) * cw + sA, 2 * ((A - 1) - (A + 1) * cw), (A + 1) - (A - 1) * cw - sA]
    else:
        b = [A * ((A + 1) - (A - 1) * cw + sA), 2 * A * ((A - 1) - (A + 1) * cw), A * ((A + 1) - (A - 1) * cw - sA)]
        a = [(A + 1) + (A - 1) * cw + sA, -2 * ((A - 1) + (A + 1) * cw), (A + 1) + (A - 1) * cw - sA]
    return np.array([[b[0] / a[0], b[1] / a[0], b[2] / a[0], 1.0, a[1] / a[0], a[2] / a[0]]])


def high_shelf(x, f0, gain_db):
    return sosfilt(_biquad_shelf(f0, gain_db, high=True), x, axis=0)


def _envelope(v, attack_s, release_s):
    """A one-pole peak follower (attack, release) of a non-negative signal, sample by sample (block-wise)."""
    hop = 64
    n = len(v) // hop + 1
    blocks = np.array([v[i * hop:(i + 1) * hop].max() if len(v[i * hop:(i + 1) * hop]) else 0.0 for i in range(n)])
    a, r = 1 - np.exp(-hop / (attack_s * SR)), 1 - np.exp(-hop / (release_s * SR))
    out, e = np.zeros(n), 0.0
    for i, b in enumerate(blocks):
        e += (b - e) * (a if b > e else r)
        out[i] = e
    return np.interp(np.arange(len(v)), np.arange(n) * hop, out)


def de_ess(x, split_hz=5000.0, ratio_db=-8.0):
    """Soft harshness control: the part above split_hz (x minus its zero-phase low-pass, so the two add back to
    x exactly) is turned down where it rises above ratio_db under the whole sound's envelope (10 ms attack,
    80 ms release). -> (x, the most it turned down in dB)."""
    lo = sosfiltfilt(butter(2, split_hz, "low", fs=SR, output="sos"), x, axis=0)
    hi = x - lo
    eh = _envelope(np.abs(hi).max(axis=1), 0.01, 0.08)
    ef = _envelope(np.abs(x).max(axis=1), 0.01, 0.08)
    allowed = ef * 10 ** (ratio_db / 20)
    g = np.minimum(1.0, allowed / np.maximum(eh, 1e-9))
    return lo + hi * g[:, None], float(-db(g.min()))


def limiter(x, ceiling_db=-3.0, lookahead_s=0.005, release_s=0.08):
    """A soft peak limiter: gain follows the peaks (lookahead, smooth release) so no sample passes the ceiling."""
    ceil = 10 ** (ceiling_db / 20)
    pk = np.abs(x).max(axis=1)
    need = np.minimum(1.0, ceil / np.maximum(pk, 1e-12))
    la = max(1, int(lookahead_s * SR))
    from scipy.ndimage import minimum_filter1d, uniform_filter1d
    g = minimum_filter1d(need, size=2 * la + 1, mode="nearest")
    g = uniform_filter1d(g, size=la, mode="nearest")
    g = np.minimum(g, need)                                # never above what this sample needs
    r = 1 - np.exp(-1 / (release_s * SR))
    out = np.empty_like(g)
    v = 1.0
    for i in range(0, len(g), 32):                         # release smoothing in blocks (attack is the lookahead)
        blk = g[i:i + 32]
        m = blk.min()
        v = m if m < v else v + (m - v) * (1 - (1 - r) ** 32)
        out[i:i + 32] = np.minimum(blk, v)
    return x * out[:, None], float(-db(out.min()))


def _stable(g, digits=6):
    """A scalar gain rounded to 6 significant digits: numpy's sums can differ in the last bit with memory
    alignment, and a rebuilt SFX (tools/sfx.py restore) must be byte-identical to the one the chapter made."""
    g = float(g)
    return float(f"{g:.{digits - 1}e}") if g else 0.0


def write_float_wav(path, x):
    """A 32-bit float WAV with no time in it. soundfile (libsndfile) adds a PEAK chunk that holds the time of
    writing, so the same sound written a second later was a different file; a rebuilt SFX (tools/sfx.py
    restore) must be byte-identical to the one the chapter made. scipy writes only fmt, fact and data."""
    from scipy.io import wavfile
    wavfile.write(path, SR, np.ascontiguousarray(x, dtype=np.float32))


def process(src, out, reverb=0.1, lowpass="auto", level=-20.0, length_s=None, kind=None, muffled=False):
    """Clean one sound. Hub batch 3: a one-shot plays its natural tail (never cut mid-sound); a bed (kind
    ambience) loops with crossfades to cover length_s; every sound eases in and out; harshness is softened
    (a gentle high shelf always, a de-esser on the top band, a low-pass when it is still harsh) and a limiter
    keeps the peaks under -3 dBFS. muffled = a bed heard behind a window (rain, wind, the street): low-pass."""
    x = load(src)
    done = []
    env = np.abs(x).max(axis=1)
    peak = env.max()
    if peak <= 1e-6:
        raise SystemExit(f"{src}: silent")
    on = np.where(env > peak * 10 ** (-45 / 20))[0]
    a, b = max(0, on[0] - int(0.01 * SR)), min(len(x), on[-1] + int(0.02 * SR))
    if kind == "ambience":
        a, b = 0, len(x)                                  # a loop is kept whole: its ends meet
    if a > 0 or b < len(x):
        done.append(f"trimmed {a / SR:.2f} s before, {(len(x) - b) / SR:.2f} s after")
    x = x[a:b].copy()
    used = [a, b]
    rule, riser_tail, loops, ended = None, None, 0, "its own end"
    if kind == "ambience":
        if length_s and len(x) < SR * float(length_s):
            x, loops = loop_fill(x, int(round(float(length_s) * SR)))
            done.append(f"looped {loops}× with 1.5 s equal-power crossfades to {float(length_s):.1f} s")
            rule = "loop"
        elif length_s and len(x) > SR * float(length_s) * 1.1 + int(0.02 * SR):
            x, ca, cb, rule = cut(x, float(length_s), kind, None)
            used = [a + ca, a + cb]
            done.append(f"the steadiest {float(length_s):g} s ({used[0] / SR:.2f}–{used[1] / SR:.2f} s)")
    elif kind == "riser" and length_s and len(x) > SR * length_s * 1.1 + int(0.02 * SR):
        riser_tail = min(0.4, max(0.08, 0.2 * length_s))
        x, ca, cb, rule = cut(x, float(length_s), kind, riser_tail)    # the peak still lands at the end
        used = [a + ca, a + cb]
        done.append(f"cut {used[0] / SR:.2f}–{used[1] / SR:.2f} s ({rule}) for a {float(length_s):g} s cue")
    else:
        # a one-shot is never cut mid-sound: it ends where its own tail has died away (40 dB down), at the
        # earliest after the cue's length
        e_at = natural_end(x, int(float(length_s or 0) * SR))
        if e_at < len(x) - int(0.02 * SR):
            x = x[:e_at].copy()
            used = [a, a + e_at]
            ended = "its tail died away (40 dB down)"
            done.append(f"ends at {e_at / SR:.2f} s where its own tail has died away")
    hp = 60 if kind == "ambience" else 100
    x = sosfiltfilt(butter(2, hp, "high", fs=SR, output="sos"), x, axis=0)
    done.append(f"high-pass {hp} Hz")
    low = low_share(x)
    if kind != "ambience" and low > 0.5:                   # a thump or a rumble: its lows never sit over the voice
        x = sosfilt(_biquad_shelf(180.0, -6.0, high=False), x, axis=0)
        done.append(f"low shelf -6 dB under 180 Hz ({low * 100:.0f} % of its energy was under 250 Hz)")
    share = hf_share(x)
    # soften: a gentle high shelf on every SFX (more when it is bright), the de-esser, then a low-pass if needed
    shelf = -6.0 if share > 0.08 else -3.0
    x = high_shelf(x, 6500.0, shelf)
    done.append(f"high shelf {shelf:g} dB above 6.5 kHz")
    x, ds = de_ess(x)
    if ds > 0.5:
        done.append(f"de-essed the top band (up to {ds:.1f} dB)")
    cut_hz = None
    if muffled:
        cut_hz = 3200.0
    elif lowpass == "auto":
        cut_hz = 10000.0 if hf_share(x) > 0.12 else None
    elif lowpass != "off":
        cut_hz = float(lowpass)
    if cut_hz:
        x = sosfiltfilt(butter(2, cut_hz, "low", fs=SR, output="sos"), x, axis=0)
        done.append(f"low-pass {cut_hz / 1000:g} kHz" + (" (muffled: behind a window)" if muffled else
                                                          f" (energy above 9 kHz was {share * 100:.0f} %)"))
    if reverb > 0:
        ir = room_ir()
        keep = len(x) if rule else len(x) + len(ir)          # a cut or looped sound keeps its length
        wet = np.stack([fftconvolve(x[:, c], ir)[:keep] for c in range(2)], axis=1)
        dry = np.pad(x, ((0, len(wet) - len(x)), (0, 0)))
        x = dry * (1 - reverb) + wet * reverb * _stable(np.sqrt(np.sum(dry ** 2) / (np.sum(wet ** 2) + 1e-18)))
        done.append(f"room reverb {int(reverb * 100)} % wet")
    fi_s, fo_s = fade_lengths(kind, len(x) / SR, riser_tail if kind == "riser" else tail_after_peak(x),
                              cut_start=bool(rule) and used[0] > a)
    fi, fo = int(round(fi_s * SR)), int(round(fo_s * SR))
    apply_fades(x, fi, fo)
    done.append("curved fades %.0f ms in, %.0f ms out" % (fi * 1000 / SR, fo * 1000 / SR))
    r, _ = rms_frames(x.mean(axis=1), 0.05, 0.025)
    active = r[r > r.max() * 10 ** (-30 / 20)]
    loud = float(np.sqrt(np.mean(active ** 2))) if len(active) else float(r.max())
    if kind == "ambience":
        level = min(level, -28.0)                           # a bed sits low from the start
    x *= _stable(10 ** (level / 20) / max(loud, 1e-9))
    x, lim = limiter(x, -3.0)
    if lim > 6.0:                                           # more than 6 dB of limiting squashes it: lower it all
        x *= 10 ** (-(lim - 6.0) / 20)
    apply_fades(x, fi, fo)                                  # the limiter never undoes the fades
    done.append(f"normalized to {level:g} dBFS RMS, limited to -3 dBFS (peak {db(np.abs(x).max()):.1f} dBFS)")
    write_float_wav(out, x)
    return {"file": out, "duration_s": round(len(x) / SR, 3), "steps": done, "hf_share_before": round(share, 3),
            "start_s": round(float(used[0]) / SR, 3), "end_s": round(float(used[1]) / SR, 3), "cut": rule, "kind": kind,
            "fade_in_ms": round(fi * 1000 / SR, 1), "fade_out_ms": round(fo * 1000 / SR, 1), "loops": loops,
            "ended": ended, "muffled": bool(muffled)}


def smooth_gain(active, attack=0.08, release=0.35, hop=0.1):
    """0/1 activity per frame -> a smooth 0..1 curve with attack and release."""
    out = np.zeros(len(active))
    a, r = 1 - np.exp(-hop / attack), 1 - np.exp(-hop / release)
    v = 0.0
    for i, x in enumerate(active):
        v += (x - v) * (a if x > v else r)
        out[i] = v
    return out


class SilentVoice(Exception):
    """A planned voice-over has no speech in it (contract 24): never mixed."""


LOW_WEIGHT = 2.0                                         # +6 dB on the band under 250 Hz when ducking SFX


def end_fade(n, seconds=2.0):
    """The gain curve that fades the whole mix to silence over its last `seconds` (raised cosine)."""
    g = np.ones(n)
    k = min(n, int(round(seconds * SR)))
    if k > 1:
        g[n - k:] = curve(k, False)
    return g


def sidechain(bus, vdb, speaking, speech, under, gap, hop=0.1, passes=4):
    """Duck a bus under the voice, window by window: its 400 ms level never above (voice - under) while someone
    speaks, nor above (speech level - gap) between lines. The gain needed per window is spread with a lookahead
    minimum (±0.4 s) and a moving average, so it is smooth (no pumping clicks) and never above what any window
    needs; a few passes settle the overlapping windows. -> (bus, the most it ducked in dB)."""
    if not np.abs(bus).max() > 0:
        return bus, 0.0
    from scipy.ndimage import minimum_filter1d, uniform_filter1d
    allowed = np.where(speaking, vdb - under, speech - gap)
    total = np.zeros(len(vdb))
    n = len(bus)
    for _ in range(passes):
        mono = bus.mean(axis=1)
        br, idx = rms_frames(mono, 0.4, hop)
        lr, _ = rms_frames(low_band(mono), 0.4, hop)
        br = np.maximum(br, lr * LOW_WEIGHT)               # lows count double: a thump never sits over the voice
        m = min(len(br), len(allowed))
        over = db(br[:m]) - allowed[:m]
        over = np.where(db(br[:m]) < -70, 0.0, over)
        if over.max() <= 0.0:
            break
        need = -np.maximum(0.0, over + 0.5)                # dB of reduction each window needs (+0.5 dB margin)
        need = minimum_filter1d(need, size=9, mode="nearest")
        need = uniform_filter1d(need, size=5, mode="nearest")
        g = np.interp(np.arange(n) / SR, idx[:m] / SR + 0.2, 10 ** (need / 20))
        bus = bus * g[:, None]
        total[:m] += need
    return bus, round(float(-total.min()), 1)


def mix(vo_path, music_path, cues_path, out, stems, sfx_under=10.0, music_gap=8.0, duck=10.0, narration="planned",
        gap_under=8.0, bed_under=18.0, bed_gap=14.0, fade_end=2.0, hit_duck=6.0, hit_over=6.0):
    if narration == "planned":
        if not vo_path:
            raise SilentVoice("Narration is planned but no voice-over file was given (--vo).")
        vo = load(vo_path)
        import speech as speech_check
        ok, why = speech_check.vo_has_speech(vo, SR)
        if not ok:
            raise SilentVoice(f"{why.capitalize()} ({os.path.basename(vo_path)}): the voice lines did not come back from "
                              "ElevenLabs. Make the voice again; never mix a sample without its voice.")
    else:
        vo = load(vo_path) if vo_path else None
    music_raw = load(music_path) if music_path else None
    if vo is None:
        vo = np.zeros((len(music_raw) if music_raw is not None else 0, 2))
    n = len(vo)
    music = music_raw if music_raw is not None else np.zeros((n, 2))
    if len(music) < n:
        music = np.pad(music, ((0, n - len(music)), (0, 0)))
    cues = []
    if cues_path:
        with open(cues_path) as f:
            cues = json.load(f)
    sfx_files = []
    for c in cues:
        s = load(c["file"])
        sfx_files.append(s)
        n = max(n, int(float(c["at_s"]) * SR) + len(s))
    pad = lambda a: np.pad(a, ((0, n - len(a)), (0, 0)))
    vo, music = pad(vo), pad(music[:n])

    hop = 0.1
    vr, idx = rms_frames(vo.mean(axis=1), 0.4, hop)
    vdb = db(vr)
    voiced = vdb > -40
    speech = float(np.median(vdb[voiced])) if voiced.any() else -20.0   # no voice (narration none): a fixed level
    speaking = vdb > speech - 15          # clearly speaking (not a breath or a fade)
    frame_of = lambda t: int(np.clip(round(t / hop), 0, len(vdb) - 1))

    # Music: level from its own loudness, then ducked under speech.
    report = {"speech_level_dbfs": round(speech, 1), "sfx": []}
    if music_path:
        mr, _ = rms_frames(music.mean(axis=1), 0.4, hop)
        mus_level = float(np.percentile(db(mr[mr > 1e-6]), 75)) if (mr > 1e-6).any() else -20.0
        base = 10 ** ((speech - music_gap - mus_level) / 20)
        g = smooth_gain(speaking.astype(float), hop=hop)
        curve = base * 10 ** (-duck * g / 20)
        curve = np.interp(np.arange(n) / SR, idx / SR + 0.2, curve)
        music = music * curve[:, None]
        report["music"] = {"gap_db": music_gap, "duck_db": duck, "base_gain_db": round(float(db(base)), 1)}

    # Hub batch 3: two SFX buses — one-shots and beds (ambience) — each set from its own loudness, then a
    # sidechain under the voice so that, window by window (the 400 ms windows QC measures), one-shots sit at
    # least sfx_under dB under the voice while someone speaks (bed_under for beds) and under the speech level
    # by gap_under (bed_gap) between lines. Never louder than the voice, never a jump: the ducking is smooth.
    shot, bed = np.zeros((n, 2)), np.zeros((n, 2))
    for c, s in zip(cues, sfx_files):
        at = float(c["at_s"])
        is_bed = c.get("kind") == "ambience"
        sr_, _ = rms_frames(s.mean(axis=1), 0.4, hop)
        s_level = db(sr_.max()) if not is_bed else db(float(np.median(sr_[sr_ > sr_.max() * 0.1])) if (sr_ > sr_.max() * 0.1).any() else sr_.max())
        frames = range(frame_of(at), frame_of(at + len(s) / SR) + 1)
        local = max((vdb[i] for i in frames if speaking[i]), default=None)
        if is_bed:
            target = speech - bed_gap
        else:
            # while someone speaks: sfx_under dB under the voice there; between lines: gap_under under speech
            target = (min(local, speech) - sfx_under) if local is not None else (speech - gap_under)
        target += min(0.0, float(c.get("gain_db", 0)))
        gain = 10 ** ((target - s_level) / 20)
        pan = float(c.get("pan", 0))
        lr = np.array([np.sqrt(0.5 * (1 - pan)), np.sqrt(0.5 * (1 + pan))]) * np.sqrt(2)
        i = int(at * SR)
        (bed if is_bed else shot)[i:i + len(s)] += s * gain * lr
        report["sfx"].append({"file": c["file"], "at_s": at, "level_dbfs": round(float(target), 1), "bed": is_bed,
                              "under_voice_db": round(float((local if local is not None else speech) - target), 1)})
    shot, d1 = sidechain(shot, vdb, speaking, speech, sfx_under, gap_under, hop)
    bed, d2 = sidechain(bed, vdb, speaking, speech, bed_under, bed_gap, hop)
    sfx = shot + bed
    sfx, d3 = sidechain(sfx, vdb, speaking, speech, sfx_under, gap_under, hop)      # the sum, too
    # hub batch 3: the music steps under the SFX hits too (a smooth dip while a one-shot sounds), so a key hit is heard
    if music_path and np.abs(shot).max() > 0:
        hr, hidx = rms_frames(shot.mean(axis=1), 0.4, hop)
        mr2, _ = rms_frames(music.mean(axis=1), 0.4, hop)
        m = min(len(hr), len(mr2))
        hit = (db(hr[:m]) > -60) & (db(hr[:m]) < db(mr2[:m]) + hit_over)
        g = smooth_gain(hit.astype(float), attack=0.05, release=0.3, hop=hop)
        dip = np.interp(np.arange(n) / SR, hidx[:m] / SR + 0.2, 10 ** (-hit_duck * g / 20))
        music = music * dip[:, None]
        report.setdefault("music", {})["under_hits_db"] = hit_duck
    report["sidechain"] = {"one_shots_max_duck_db": d1, "beds_max_duck_db": d2, "sum_max_duck_db": d3,
                           "sfx_under_db": sfx_under, "gap_under_db": gap_under, "bed_under_db": bed_under,
                           "bed_gap_db": bed_gap}

    if fade_end and fade_end > 0:                          # the last 2 s: every sound fades to silence together
        g = end_fade(n, fade_end)[:, None]
        last_voice = (np.where(vdb > speech - 25)[0][-1] * hop + 0.4) if (vdb > speech - 25).any() and narration == "planned" else 0.0
        report["end_fade"] = {"seconds": fade_end, "voice_ends_s": round(float(last_voice), 2),
                              "voice_in_fade": bool(last_voice > n / SR - fade_end)}
        vo, music, sfx = vo * g, music * g, sfx * g
    total = vo + music + sfx
    peak = np.abs(total).max()
    trim = 10 ** (-1 / 20) / peak if peak > 10 ** (-1 / 20) else 1.0
    os.makedirs(stems, exist_ok=True)
    for name, a in (("vo", vo), ("music", music), ("sfx", sfx)):
        sf.write(os.path.join(stems, f"{name}.wav"), (a * trim).astype(np.float32), SR, subtype="FLOAT")
    sf.write(out, (total * trim).astype(np.float32), SR, subtype="FLOAT")
    report.update({"out": out, "stems": stems, "trim_db": round(float(db(trim)), 1), "duration_s": round(n / SR, 2)})
    with open(os.path.join(stems, "mix.json"), "w") as f:
        json.dump(report, f, indent=2)
    return report


def master(src, out, lufs=-14.0, tp=-1.0, lra=11.0):
    base = f"loudnorm=I={lufs}:TP={tp}:LRA={lra}"
    r = subprocess.run([ffmpeg(), "-hide_banner", "-nostats", "-i", src, "-af", base + ":print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    m = json.loads(re.findall(r"\{[^{}]*\}", r, re.S)[-1])
    f2 = (f"{base}:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
          f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    subprocess.run([ffmpeg(), "-v", "error", "-y", "-i", src, "-af", f2 + ",aresample=44100", "-c:a", "pcm_s24le", out], check=True)
    return {"out": out, "input_lufs": float(m["input_i"]), "target_lufs": lufs, "true_peak": tp}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("process")
    p.add_argument("src")
    p.add_argument("out")
    p.add_argument("--reverb", type=float, default=0.1)
    p.add_argument("--lowpass", default="auto")
    p.add_argument("--level", type=float, default=-20.0)
    p.add_argument("--length", type=float, help="the cue length in seconds: a longer sound is cut to it")
    p.add_argument("--kind", choices=KINDS, help="hit | whoosh | riser | ambience (picks the cut and the fades)")
    p.add_argument("--muffled", action="store_true", help="a bed heard behind a window: low-pass 3.2 kHz")
    p = sub.add_parser("mix")
    p.add_argument("--vo")
    p.add_argument("--narration", choices=("planned", "none"), default="planned",
                   help="planned (default): refuse a silent voice-over; none: a No voice mix, --vo optional")
    p.add_argument("--music")
    p.add_argument("--cues")
    p.add_argument("--out", required=True)
    p.add_argument("--stems", required=True)
    p.add_argument("--sfx-under", dest="sfx_under", type=float, default=10.0)
    p.add_argument("--music-gap", dest="music_gap", type=float, default=8.0)
    p.add_argument("--duck", type=float, default=10.0)
    p.add_argument("--gap-under", dest="gap_under", type=float, default=8.0)
    p.add_argument("--bed-under", dest="bed_under", type=float, default=18.0)
    p.add_argument("--bed-gap", dest="bed_gap", type=float, default=14.0)
    p.add_argument("--end-fade", dest="end_fade", type=float, default=2.0,
                   help="fade every sound to silence over the last N seconds (0 = off)")
    p = sub.add_parser("master")
    p.add_argument("src")
    p.add_argument("out")
    p.add_argument("--lufs", type=float, default=-14.0)
    p.add_argument("--tp", type=float, default=-1.0)
    a = ap.parse_args(argv)
    if a.cmd == "process":
        r = process(a.src, a.out, a.reverb, a.lowpass, a.level, a.length, a.kind, a.muffled)
    elif a.cmd == "mix":
        if not 8 <= a.sfx_under <= 12:
            print("note: --sfx-under outside 8–12 dB", file=sys.stderr)
        if a.narration == "planned" and not a.vo:
            ap.error("--vo is required unless --narration none")
        try:
            r = mix(a.vo, a.music, a.cues, a.out, a.stems, a.sfx_under, a.music_gap, a.duck, a.narration,
                    a.gap_under, a.bed_under, a.bed_gap, a.end_fade)
        except SilentVoice as e:
            print(json.dumps({"error": str(e), "suggestion": "Make the voice again (tools/eleven_tts.py run), or make the sample with No voice."}))
            return 5
    else:
        r = master(a.src, a.out, a.lufs, a.tp)
    print(json.dumps(r, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
