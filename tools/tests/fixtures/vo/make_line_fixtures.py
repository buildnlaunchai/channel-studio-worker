#!/usr/bin/env python3
"""Makes the saved ElevenLabs /with-timestamps answers for tools/tests/test_vo_batch3.py (hub batch 3, phase 2).

    python3 tools/tests/fixtures/vo/make_line_fixtures.py     # writes line_breath.json and line_sudden.json here

line_breath.json — "It was here all along." spoken as five word bursts (0.20–1.90 s), then an in-breath
  (2.15–2.55 s) and the start of another sound that stops dead at the end of the file (2.70–2.80 s): the
  QC's "a cut-off breath, as if she would say more".
line_sudden.json — "Then it was gone." whose last word runs into the end of the file (a sudden cut).
The audio is a 16 kHz mono 16-bit WAV in audio_base64; the alignment is per character, as the docs show.
"""
import base64
import io
import json
import os

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt

SR = 16000
HERE = os.path.dirname(os.path.abspath(__file__))


def burst(rng, n, lo=250, hi=3200):
    x = sosfilt(butter(2, [lo, hi], "band", fs=SR, output="sos"), rng.standard_normal(n))
    t = np.arange(n) / SR
    return x * np.sin(np.pi * t / t[-1]) ** 0.6 * (0.6 + 0.4 * np.abs(np.sin(2 * np.pi * 5 * t)))


def answer(text, word_times, total_s, extra=None, seed=3):
    rng = np.random.default_rng(seed)
    x = np.zeros(int(total_s * SR))
    x += 0.0008 * rng.standard_normal(len(x))                # a quiet room floor
    for a, b in word_times:
        i, j = int(a * SR), int(b * SR)
        x[i:j] += 0.25 * burst(rng, j - i)
    for a, b, level, lo, hi, cut in extra or []:
        i, j = int(a * SR), min(len(x), int(b * SR))
        y = burst(rng, j - i, lo, hi) * level
        if cut:                                              # stops dead (no decay)
            y = sosfilt(butter(2, [lo, hi], "band", fs=SR, output="sos"), rng.standard_normal(len(y))) * level
        x[i:j] += y[: j - i]
    buf = io.BytesIO()
    sf.write(buf, x.astype(np.float32), SR, format="WAV", subtype="PCM_16")
    chars, st, en = [], [], []
    words = text.split(" ")
    for k, (w, (a, b)) in enumerate(zip(words, word_times)):
        step = (b - a) / len(w)
        for c_i, ch in enumerate(w):
            chars.append(ch)
            st.append(round(a + c_i * step, 3))
            en.append(round(a + (c_i + 1) * step, 3))
        if k < len(words) - 1:
            chars.append(" ")
            st.append(round(b, 3))
            en.append(round(word_times[k + 1][0], 3))
    al = {"characters": chars, "character_start_times_seconds": st, "character_end_times_seconds": en}
    return {"audio_base64": base64.b64encode(buf.getvalue()).decode(), "alignment": al, "normalized_alignment": al}


def main():
    breath = answer("It was here all along.", [(0.20, 0.35), (0.42, 0.62), (0.70, 0.98), (1.08, 1.38), (1.48, 1.90)], 2.80,
                    extra=[(2.15, 2.55, 0.06, 300, 6000, False), (2.70, 2.80, 0.15, 400, 3000, True)])
    sudden = answer("Then it was gone.", [(0.15, 0.45), (0.55, 0.75), (0.85, 1.15), (1.25, 1.62)], 1.62, seed=5)
    for name, doc in (("line_breath.json", breath), ("line_sudden.json", sudden)):
        with open(os.path.join(HERE, name), "w") as f:
            json.dump(doc, f)
    print("written")


if __name__ == "__main__":
    main()
