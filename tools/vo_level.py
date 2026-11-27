#!/usr/bin/env python3
"""Every voice line as loud as the narrator, before the mix (hub batch 5, phase 4).

    python3 tools/vo_level.py measure <clip> [<clip> …]                       # LUFS and true peak per file (JSON)
    python3 tools/vo_level.py lines <timeline.json> [--base DIR] [--narrator SPEAKER] [--json levels.json]
                                                                              # what join_wav would do to each line
    python3 tools/vo_level.py check <timeline.json> [--base DIR] [--tolerance 1.5]   # exit 1 when a speaker is off

From DIT "The Lost Hour" V2: Director Grave's lines came out about 15 dB quieter than everyone else's. Each voice
model (and each voice) delivers at its own level, and the lines were joined as they came. Now every line is
measured (ITU-R BS.1770-4 integrated loudness: K-weighting, 400 ms blocks, the -70 LUFS absolute and -10 LU relative
gates; a line too short for a block is measured as a whole) and gained to the NARRATOR's loudness (the median of the
narrator's lines; the speaker called narrator, else the one who speaks longest), so no character is quiet whatever
the voice model. Every line stays true-peak safe: at most TP_CEIL dBTP (4x oversampled); a line that would go over is
brought down by a soft limiter, never clipped. Gains are kept within MAX_BOOST / MAX_CUT (a near-silent clip is a
bad clip, not something to blow up; tools/speech.py fails those).

tools/reference.py join_wav levels every line this way (the VO stem of a Studio sample, a reference video and a
standard video's line-by-line voice); `lines` and `check` show and check it for any timeline.
"""
import argparse
import json
import math
import os
import statistics
import sys

import numpy as np
from scipy import signal

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

TP_CEIL = -1.0          # dBTP, every line after its gain
MAX_BOOST = 24.0        # dB
MAX_CUT = -24.0
SILENT = -70.0          # LUFS: the absolute gate
NARRATOR_NAMES = ("narrator", "narration", "voiceover", "voice_over", "vo", "host")


def _biquads(sr):
    """BS.1770's K-weighting at any sample rate: a high shelf (+4 dB above ~1.5 kHz) then the RLB high-pass (~38 Hz)."""
    G, Q, fc = 4.0, 1 / math.sqrt(2), 1500.0
    A = 10 ** (G / 40)
    w0 = 2 * math.pi * fc / sr
    al = math.sin(w0) / (2 * Q)
    c = math.cos(w0)
    shelf_b = [A * ((A + 1) + (A - 1) * c + 2 * math.sqrt(A) * al), -2 * A * ((A - 1) + (A + 1) * c),
               A * ((A + 1) + (A - 1) * c - 2 * math.sqrt(A) * al)]
    shelf_a = [(A + 1) - (A - 1) * c + 2 * math.sqrt(A) * al, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - 2 * math.sqrt(A) * al]
    Q2, fc2 = 0.5, 38.0
    w0 = 2 * math.pi * fc2 / sr
    al = math.sin(w0) / (2 * Q2)
    c = math.cos(w0)
    hp_b = [(1 + c) / 2, -(1 + c), (1 + c) / 2]
    hp_a = [1 + al, -2 * c, 1 - al]
    return (np.array(shelf_b) / shelf_a[0], np.array(shelf_a) / shelf_a[0]), (np.array(hp_b) / hp_a[0], np.array(hp_a) / hp_a[0])


def _channels(x):
    x = np.asarray(x, dtype=np.float64)
    return x[:, None] if x.ndim == 1 else x


def lufs(x, sr):
    """Integrated loudness (LUFS) of a mono or multi-channel float signal; -inf for silence."""
    x = _channels(x)
    if not len(x):
        return float("-inf")
    (b1, a1), (b2, a2) = _biquads(sr)
    y = signal.lfilter(b2, a2, signal.lfilter(b1, a1, x, axis=0), axis=0)
    n = len(y)
    block, hop = int(round(0.4 * sr)), int(round(0.1 * sr))
    if n < block:
        z = float(np.sum(np.mean(y * y, axis=0)))
        return -0.691 + 10 * math.log10(z) if z > 0 else float("-inf")
    starts = range(0, n - block + 1, hop)
    z = np.array([np.sum(np.mean(y[s:s + block] ** 2, axis=0)) for s in starts])
    l_blk = np.where(z > 0, -0.691 + 10 * np.log10(np.maximum(z, 1e-30)), -np.inf)
    keep = l_blk > SILENT
    if not keep.any():
        return float("-inf")
    rel = -0.691 + 10 * math.log10(float(np.mean(z[keep]))) - 10.0
    keep2 = keep & (l_blk > rel)
    zz = z[keep2] if keep2.any() else z[keep]
    return -0.691 + 10 * math.log10(float(np.mean(zz)))


def true_peak_db(x, sr, over=4):
    """The 4x-oversampled peak (dBTP)."""
    x = _channels(x)
    if not len(x):
        return float("-inf")
    up = signal.resample_poly(x, over, 1, axis=0)
    p = float(np.max(np.abs(up)))
    return 20 * math.log10(p) if p > 0 else float("-inf")


def _limit(x, sr, ceiling_db):
    """mixdown's soft limiter (it takes and gives (n, channels)), in the shape x came in."""
    import mixdown
    out, _ = mixdown.limiter(_channels(x), ceiling_db=ceiling_db)
    return out[:, 0] if np.ndim(x) == 1 else out


def gain_line(x, sr, gain_db, ceiling=TP_CEIL):
    """x times the gain, then a soft limiter only if its true peak would pass `ceiling` -> (y, info)."""
    y = np.asarray(x, dtype=np.float64) * (10 ** (gain_db / 20))
    tp = true_peak_db(y, sr)
    limited = False
    c = ceiling - 0.5
    for _ in range(8):
        if tp <= ceiling + 1e-6:
            break
        y = _limit(y, sr, c)
        tp = true_peak_db(y, sr)
        limited = True
        c -= 0.5
    return y, {"gain_db": round(float(gain_db), 2), "true_peak_db": round(float(tp), 2), "limited": limited}


def narrator_of(lines):
    """The narrator: a speaker named so, else the one who speaks the longest (seconds of line)."""
    speakers = [str(ln.get("speaker") or "") for ln in lines]
    for s in speakers:
        if s.lower().replace(" ", "_") in NARRATOR_NAMES:
            return s
    total = {}
    for ln in lines:
        s = str(ln.get("speaker") or "")
        total[s] = total.get(s, 0.0) + max(0.0, float(ln.get("end_s", 0) or 0) - float(ln.get("start_s", 0) or 0)) + float(ln.get("duration_s", 0) or 0)
    return max(total, key=lambda k: total[k]) if total else ""


def plan(levels, narrator=None, lines=None):
    """levels: [{line_id, speaker, lufs}] -> (target LUFS, {line_id: gain dB}). The target is the narrator's median."""
    finite = [x for x in levels if x["lufs"] is not None and math.isfinite(x["lufs"])]
    if not finite:
        return None, {x["line_id"]: 0.0 for x in levels}
    nar = narrator if narrator is not None else narrator_of(lines or levels)
    ref = [x["lufs"] for x in finite if str(x.get("speaker") or "") == nar] or [x["lufs"] for x in finite]
    target = statistics.median(ref)
    gains = {}
    for x in levels:
        if x["lufs"] is None or not math.isfinite(x["lufs"]):
            gains[x["line_id"]] = 0.0
        else:
            gains[x["line_id"]] = max(MAX_CUT, min(MAX_BOOST, target - x["lufs"]))
    return target, gains


def level_parts(parts, sr, narrator=None):
    """parts: [{line_id, speaker, audio}] (float arrays at sr) -> (the parts with their audio levelled, report)."""
    levels = [{"line_id": p["line_id"], "speaker": p.get("speaker"), "lufs": lufs(p["audio"], sr)} for p in parts]
    target, gains = plan(levels, narrator, [{"speaker": p.get("speaker"), "duration_s": len(p["audio"]) / sr} for p in parts])
    out, report = [], []
    for p, lv in zip(parts, levels):
        y, info = gain_line(p["audio"], sr, gains[p["line_id"]])
        out.append({**p, "audio": y})
        report.append({"line_id": p["line_id"], "speaker": p.get("speaker"), "lufs_in": _r(lv["lufs"]), "lufs_out": _r(lufs(y, sr)), **info})
    nar = narrator if narrator is not None else narrator_of([{"speaker": p.get("speaker"), "duration_s": len(p["audio"]) / sr} for p in parts])
    return out, {"target_lufs": _r(target), "narrator": nar, "lines": report}


def _r(v):
    return None if v is None or not math.isfinite(v) else round(float(v), 2)


def speaker_spread(report):
    """{speaker: median LUFS after levelling} and the largest gap to the narrator (LU)."""
    by = {}
    for x in report["lines"]:
        if x["lufs_out"] is not None:
            by.setdefault(str(x.get("speaker") or ""), []).append(x["lufs_out"])
    med = {k: round(statistics.median(v), 2) for k, v in by.items()}
    ref = med.get(report.get("narrator") or "", report.get("target_lufs"))
    gap = max((abs(v - ref) for v in med.values()), default=0.0) if ref is not None else 0.0
    return med, round(gap, 2)


def _load_timeline_parts(timeline, base):
    import mixdown
    parts = []
    for ln in timeline["lines"]:
        f = ln.get("file")
        path = f if os.path.isabs(f) else os.path.join(base, f)
        parts.append({"line_id": ln["line_id"], "speaker": ln.get("speaker"), "audio": mixdown.load(path)})
    return parts


def main(argv=None):
    import mixdown
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("measure")
    m.add_argument("files", nargs="+")
    for name in ("lines", "check"):
        p = sub.add_parser(name)
        p.add_argument("timeline")
        p.add_argument("--base", default=".")
        p.add_argument("--narrator")
        p.add_argument("--json")
        if name == "check":
            p.add_argument("--tolerance", type=float, default=1.5)
    a = ap.parse_args(argv)
    sr = mixdown.SR
    if a.cmd == "measure":
        out = [{"file": f, "lufs": _r(lufs(mixdown.load(f), sr)), "true_peak_db": _r(true_peak_db(mixdown.load(f), sr))} for f in a.files]
        print(json.dumps(out, indent=1))
        return 0
    with open(a.timeline, encoding="utf-8") as fh:
        tl = json.load(fh)
    _, rep = level_parts(_load_timeline_parts(tl, a.base), sr, a.narrator)
    med, gap = speaker_spread(rep)
    rep["speakers"], rep["largest_gap_lu"] = med, gap
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(rep, fh, indent=1)
    print(json.dumps(rep if a.cmd == "lines" else {"speakers": med, "largest_gap_lu": gap, "ok": gap <= a.tolerance}, indent=1))
    return 0 if a.cmd == "lines" or gap <= a.tolerance else 1


if __name__ == "__main__":
    sys.exit(main())
