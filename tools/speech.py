#!/usr/bin/env python3
"""Is the narration really there? (worker contract 24, §3.15)

    python3 tools/speech.py check <final.mp4|mix.wav> --vo <stems/vo.wav> --timeline <vo/timeline.json> [--json out.json]
    python3 tools/speech.py clip <line.mp3>            # one TTS clip: its length and how much of it is speech

check — for every spoken line of the timeline (tools/reference.py
assemble's lines, inside the final file's length):
  1. the VO stem is voiced in at least VOICED_MIN (50 %) of the line's
     window (50 ms frames above the stem's own speech floor), and
  2. the final mix CONTAINS that VO: the best normalized correlation of the
     mix with the stem in the window, within ±MAX_LAG_S (120 ms: AAC priming
     and resampling), is at least MATCH_MIN (0.35). Music and SFX sit 8 dB
     and more under the voice, so a mix with its voice scores ~0.8–1; the
     same mix without the voice scores ~0.
A line that fails names itself in `problems`. The answer is also the
`qc` that sample_save needs: {"narration": "planned", "speech_present",
"lines", "lines_voiced"}. Exit 1 = some line has no voice in the final mix.

clip — {"duration_s", "voiced_share", "peak_db", "ok"}: a TTS clip is ok
when it decodes, lasts at least 0.3 s and is voiced in at least 30 % of it.

Needs numpy, scipy and ffmpeg.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

import numpy as np
from scipy.signal import correlate

SR = 16000                 # speech band is enough for both checks
HOP_S = 0.05
VOICED_MIN = 0.5
MATCH_MIN = 0.35
MAX_LAG_S = 0.12
CLIP_MIN_S = 0.3
CLIP_VOICED_MIN = 0.3
ABS_FLOOR_DB = -50.0       # nothing quieter than this is speech
REL_FLOOR_DB = 35.0        # ... nor anything 35 dB under the stem's loud frames


def ffmpeg():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def load(path, sr=SR):
    """Any audio or video file -> mono float64 at sr (its audio stream)."""
    p = subprocess.run([ffmpeg(), "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                       capture_output=True)
    if p.returncode != 0:
        raise ValueError(f"{os.path.basename(path)}: no audio could be decoded ({p.stderr.decode('utf-8', 'replace').strip()[-200:]})")
    return np.frombuffer(p.stdout, np.float32).astype(np.float64)


def frame_db(x, sr=SR, hop_s=HOP_S):
    n = max(1, int(hop_s * sr))
    if len(x) < n:
        return np.array([-180.0]) if len(x) == 0 else np.array([20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-9)])
    frames = x[: len(x) // n * n].reshape(-1, n)
    return 20 * np.log10(np.sqrt((frames ** 2).mean(axis=1)) + 1e-9)


def floor_db(levels):
    """The level a frame must pass to count as voiced: the stem's own loud frames minus 35 dB, never under -50 dBFS."""
    if not len(levels):
        return ABS_FLOOR_DB
    return max(ABS_FLOOR_DB, float(np.percentile(levels, 95)) - REL_FLOOR_DB)


def voiced_share(vo, start_s, end_s, sr=SR, floor=None, hop_s=HOP_S):
    """Share of 50 ms frames of vo[start_s:end_s] above the floor (the whole stem's floor when given)."""
    a, b = max(0, int(start_s * sr)), min(len(vo), int(end_s * sr))
    if b <= a:
        return 0.0
    lv = frame_db(vo[a:b], sr, hop_s)
    f = floor_db(frame_db(vo, sr, hop_s)) if floor is None else floor
    return float((lv > f).mean())


def best_match(mix, vo, start_s, end_s, sr=SR, max_lag_s=MAX_LAG_S):
    """The best normalized correlation of the mix with the VO in the window, the mix shifted by up to ±max_lag_s."""
    a, b = max(0, int(start_s * sr)), min(len(vo), int(end_s * sr))
    if b - a < int(0.05 * sr):
        return 0.0
    v = vo[a:b]
    ev = float(np.sum(v * v))
    if ev <= 1e-12:
        return 0.0
    lag = int(max_lag_s * sr)
    lo, hi = a - lag, b + lag
    pad_l, pad_r = max(0, -lo), max(0, hi - len(mix))
    m = np.concatenate([np.zeros(pad_l), mix[max(0, lo):min(len(mix), hi)], np.zeros(pad_r)])
    num = correlate(m, v, mode="valid", method="fft")                      # 2*lag + 1 lags
    cs = np.concatenate([[0.0], np.cumsum(m * m)])
    n = len(v)
    em = cs[n:] - cs[:-n]
    k = min(len(num), len(em))
    r = num[:k] / np.sqrt(np.maximum(em[:k] * ev, 1e-18))
    return float(np.max(r)) if k else 0.0


def check(final_path, vo_path, timeline, load_fn=load):
    """-> {ok, narration, speech_present, lines, lines_voiced, results, problems}."""
    if isinstance(timeline, dict):
        tl = timeline
    else:
        with open(timeline, encoding="utf-8") as f:
            tl = json.load(f)
    mix, vo = load_fn(final_path), load_fn(vo_path)
    dur = len(mix) / SR
    floor = floor_db(frame_db(vo))
    results, problems = [], []
    for ln in tl.get("lines") or []:
        s, e = float(ln["start_s"]), float(ln["end_s"])
        if s >= dur - 0.5:                         # after the sample's window: not in this file
            continue
        e = min(e, dur)
        voiced = voiced_share(vo, s, e, floor=floor)
        match = best_match(mix, vo, s, e)
        ok = voiced >= VOICED_MIN and match >= MATCH_MIN
        lid = ln.get("line_id") or ln.get("id")
        results.append({"line_id": lid, "start_s": round(s, 2), "end_s": round(e, 2), "voiced": round(voiced, 3),
                        "match": round(match, 3), "ok": ok})
        if not ok:
            why = (f"the voice-over has no speech there (voiced {voiced:.0%})" if voiced < VOICED_MIN
                   else f"the final mix does not carry the voice (match {match:.2f})")
            problems.append(f"{lid} ({s:.1f}–{e:.1f} s): {why}")
    if not results:
        problems.append("no spoken line falls inside the final file (check the timeline and the render window)")
    good = sum(1 for r in results if r["ok"])
    ok = bool(results) and not problems
    return {"ok": ok, "narration": "planned", "speech_present": ok, "lines": len(results), "lines_voiced": good,
            "results": results, "problems": problems}


def clip(path, load_fn=load):
    """One TTS clip -> {duration_s, voiced_share, peak_db, ok, problem}."""
    try:
        x = load_fn(path)
    except ValueError as e:
        return {"duration_s": 0.0, "voiced_share": 0.0, "peak_db": None, "ok": False, "problem": str(e)}
    dur = len(x) / SR
    lv = frame_db(x)
    peak = float(lv.max()) if len(lv) else -180.0
    share = float((lv > floor_db(lv)).mean()) if peak > ABS_FLOOR_DB else 0.0
    problem = None
    if dur < CLIP_MIN_S:
        problem = f"the clip is only {dur:.2f} s long"
    elif peak <= ABS_FLOOR_DB:
        problem = "the clip is silent"
    elif share < CLIP_VOICED_MIN:
        problem = f"the clip is mostly silence (speech in {share:.0%} of it)"
    return {"duration_s": round(dur, 3), "voiced_share": round(share, 3), "peak_db": round(peak, 1), "ok": problem is None,
            "problem": problem}


def vo_has_speech(x, sr, min_share=0.1):
    """A whole VO stem (float array at sr, any channels): (ok, why). Used by tools/mixdown.py mix --narration planned."""
    mono = x.mean(axis=1) if getattr(x, "ndim", 1) > 1 else x
    lv = frame_db(mono, sr)
    peak = float(lv.max()) if len(lv) else -180.0
    if peak <= ABS_FLOOR_DB:
        return False, "the voice-over file is silent"
    share = float((lv > floor_db(lv)).mean())
    if share < min_share:
        return False, f"the voice-over is almost all silence (speech in {share:.0%} of it)"
    return True, None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("final")
    c.add_argument("--vo", required=True)
    c.add_argument("--timeline", required=True)
    c.add_argument("--json")
    k = sub.add_parser("clip")
    k.add_argument("file")
    a = ap.parse_args(argv)
    if a.cmd == "clip":
        res = clip(a.file)
        print(json.dumps(res))
        return 0 if res["ok"] else 1
    try:
        res = check(a.final, a.vo, a.timeline)
    except (ValueError, OSError, KeyError) as e:
        res = {"ok": False, "narration": "planned", "speech_present": False, "lines": 0, "lines_voiced": 0,
               "results": [], "problems": [str(e)]}
    if a.json:
        os.makedirs(os.path.dirname(os.path.abspath(a.json)), exist_ok=True)
        with open(a.json, "w") as f:
            json.dump(res, f, indent=2)
    print(json.dumps(res, indent=2))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
