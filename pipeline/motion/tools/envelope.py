#!/usr/bin/env python3
"""Per-frame loudness envelope of a voice-over, for lip sync (pipeline/motion
`useTalk` / `mouthAt`).

    python3 pipeline/motion/tools/envelope.py work/vo/L012.wav work/<episode>/env-L012.json [--fps 30]

Writes {"fps": 30, "frames": N, "env": [0.0 … 1.0, …]}: RMS per frame of the
speech band (100–4000 Hz), normalized to the 95th percentile, with a fast
attack and slower release so the jaw does not chatter. Import the JSON in
the composition and pass `env` to `useTalk(env, startFrame)`.
"""
import argparse
import json

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt


def envelope(path, fps=30):
    a, sr = sf.read(path, always_2d=True)
    x = a.mean(axis=1)
    sos = butter(4, [100, min(4000, sr / 2 - 100)], btype="band", fs=sr, output="sos")
    x = sosfilt(sos, x)
    hop = sr / fps
    n = int(np.ceil(len(x) / hop))
    rms = np.array([np.sqrt(np.mean(x[int(i * hop):int((i + 1) * hop)] ** 2) + 1e-12) for i in range(n)])
    ref = np.percentile(rms, 95) or 1.0
    v = np.clip(rms / ref, 0, 1)
    out, prev = [], 0.0
    for s in v:  # attack fast, release slower
        prev = s if s > prev else prev * 0.6 + s * 0.4
        out.append(round(float(prev), 3))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("wav")
    ap.add_argument("out")
    ap.add_argument("--fps", type=int, default=30)
    a = ap.parse_args()
    env = envelope(a.wav, a.fps)
    with open(a.out, "w") as f:
        json.dump({"fps": a.fps, "frames": len(env), "env": env}, f)
    print(f"{a.out}: {len(env)} frames")


if __name__ == "__main__":
    main()
