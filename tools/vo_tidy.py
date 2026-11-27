#!/usr/bin/env python3
"""Tidy one voice line's ends (hub batch 3, phase 2): no cut-off breath, no sudden cut.

    python3 tools/vo_tidy.py <clip.(mp3|wav)> <out.wav> [--words words.json] [--tail 0.35]

From the QC of DIT "The Case of the Lost Hour" V1: several lines ended with a
cut-off breath or a sudden cut "as if she would say more" (1:23, 7:04, 7:33,
8:03). ElevenLabs often leaves an in-breath or the start of the next sound
after a line's last word, and the clip then stops dead. Every clip now:

  1. ends after its LAST WORD (the word times from /with-timestamps, else
     the last frame that is clearly speech): the first point at least 40 ms
     after the word where the level has stayed 30 dB under the line's speech
     level for 40 ms (+ 30 ms of air), else the quietest point in the next
     0.5 s — whatever comes after (a breath, a partial sound) is removed. The
     cut is never inside the last word: never before its end + 40 ms;
  2. fades out over up to 120 ms into that point (raised cosine) and fades
     in over 8 ms (no click);
  3. gets a ROOM-TONE TAIL: the clip's own quiet floor (between words), else
     very soft pink noise at -72 dBFS, rising under the fade and fading out
     over --tail seconds, so the line never drops to dead silence at once.

Writes a 44.1 kHz stereo float WAV and prints {file, duration_s, cut_s,
trimmed_s, tail_s, last_word_end_s, reason}. tools/eleven_tts.py run does this
to every clip (made or cached); the Voice stage of a standard video runs it
on its split lines too.
"""
import argparse
import json
import os
import sys

import numpy as np
import soundfile as sf

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import mixdown  # noqa: E402

SR = mixdown.SR
HOP = 0.01                    # 10 ms level frames
QUIET_DB = 30.0               # under the line's speech level = "the line has finished"
HOLD_S = 0.04
AIR_S = 0.03
MIN_AFTER_WORD_S = 0.04       # the cut is never closer to the last word's end
SEARCH_S = 0.5
FADE_OUT_S = 0.12
FADE_IN_S = 0.008
TAIL_S = 0.35
PINK_DBFS = -72.0


def _levels(mono):
    h = int(HOP * SR)
    n = len(mono) // h
    if n == 0:
        return np.array([-120.0])
    fr = mono[: n * h].reshape(n, h)
    return 20 * np.log10(np.sqrt(np.mean(fr ** 2, axis=1)) + 1e-12)


def pink(n, seed=11):
    """Soft pink noise (Voss-like: white noise shaped -3 dB/octave in the FFT), unit RMS."""
    rng = np.random.default_rng(seed)
    w = rng.standard_normal(n + 1)
    spec = np.fft.rfft(w)
    f = np.fft.rfftfreq(len(w), 1 / SR)
    spec[1:] /= np.sqrt(f[1:])
    spec[0] = 0
    x = np.fft.irfft(spec, len(w))[:n]
    return x / (np.sqrt(np.mean(x ** 2)) + 1e-12)


def room_tone(x, lv, speech_db, n):
    """n samples of the clip's own quiet floor (frames 35+ dB under speech but not digital silence), looped
    with short crossfades; None when the clip has no usable floor."""
    h = int(HOP * SR)
    quiet = np.where((lv <= speech_db - 35) & (lv > -90))[0]
    if len(quiet) < 10:                                   # under 100 ms of floor
        return None
    seg = np.concatenate([x[i * h:(i + 1) * h] for i in quiet[:200]])
    out, _ = mixdown.loop_fill(seg, n, xfade_s=0.01)
    return out


def tidy(src, out, words=None, tail_s=TAIL_S):
    x = mixdown.load(src)
    mono = x.mean(axis=1)
    lv = _levels(mono)
    if not len(x) or lv.max() < -80:
        raise ValueError(f"{src}: silent")
    speech_db = float(np.percentile(lv[lv > lv.max() - 40], 75))
    smooth = np.convolve(lv, np.ones(3) / 3, mode="same")
    if words:
        last_end = max(float(w.get("end", w.get("start", 0))) for w in words)
    else:
        loud = np.where(lv > speech_db - 20)[0]
        last_end = (loud[-1] + 1) * HOP if len(loud) else len(x) / SR
    dur = len(x) / SR
    start = last_end + MIN_AFTER_WORD_S
    reason = "the line ended on its last word"
    if start >= dur:
        cut = dur                                         # the file stops at the word: keep it all, fade, add the tail
        reason = "the clip stopped at its last word: faded and given a tail"
    else:
        a, b = int(start / HOP), min(len(smooth), int((last_end + SEARCH_S) / HOP) + 1)
        need, run, cut = max(1, int(HOLD_S / HOP)), 0, None
        for i in range(a, b):
            run = run + 1 if smooth[i] <= speech_db - QUIET_DB else 0
            if run >= need:
                cut = min(dur, (i - need + 1) * HOP + AIR_S)
                break
        if cut is None:
            if b > a:
                i = a + int(np.argmin(smooth[a:b]))
                cut = min(dur, max(start, i * HOP))
                reason = "no clean silence after the last word: cut at the quietest point"
            else:
                cut = dur
        trimmed = dur - cut
        if trimmed > 0.05 and reason.startswith("the line"):
            rest = lv[int(cut / HOP):]
            if len(rest) and rest.max() > speech_db - QUIET_DB:
                reason = "removed a breath or partial sound after the last word"
    n_cut = mixdown.snap(mono, int(round(cut * SR))) if cut < dur else len(x)
    n_cut = max(n_cut, min(len(x), int(round((last_end + MIN_AFTER_WORD_S) * SR))))
    y = x[:n_cut].copy()
    fo = int(min(FADE_OUT_S, max(0.02, cut - last_end)) * SR)
    fo = max(2, min(fo, len(y) - 1))
    fi = max(2, min(int(FADE_IN_S * SR), len(y) // 4))
    mixdown.apply_fades(y, fi, fo)
    # the room-tone tail: rises under the fade-out, then fades out by itself
    nt = int(round(tail_s * SR))
    rt = room_tone(x, lv, speech_db, fo + nt)
    if rt is None:
        rt = (pink(fo + nt) * 10 ** (PINK_DBFS / 20))[:, None] * np.ones((1, 2))
    rise = mixdown.curve(fo, True)[:, None]
    y[len(y) - fo:] += rt[:fo] * rise
    tail = rt[fo:fo + nt] * mixdown.curve(nt, False)[:, None]
    y = np.concatenate([y, tail])
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    sf.write(out, y.astype(np.float32), SR, subtype="FLOAT")
    return {"file": out, "duration_s": round(len(y) / SR, 3), "cut_s": round(n_cut / SR, 3),
            "trimmed_s": round(max(0.0, dur - n_cut / SR), 3), "tail_s": round(nt / SR, 3),
            "last_word_end_s": round(last_end, 3), "reason": reason}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--words", help="the line's word times: [{word, start, end}] (or a clip with \"words\")")
    ap.add_argument("--tail", type=float, default=TAIL_S)
    a = ap.parse_args(argv)
    words = None
    if a.words:
        with open(a.words) as f:
            d = json.load(f)
        words = d.get("words") if isinstance(d, dict) else d
    print(json.dumps(tidy(a.src, a.out, words, a.tail), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
