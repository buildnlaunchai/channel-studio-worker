import json, subprocess, csv
import numpy as np, soundfile as sf
from lines import SEQ, FILES

SR = 44100
GAIN_DB = {"D": -20 - (-22.7), "R": -20 - (-27.7), "F": -20 - (-26.1), "K": -20 - (-15.4)}
segs = json.load(open("work/segs.json"))

# decode sources at 44.1k, gain-matched; phone filter variants for 051 and Frank
def load(name, extra=""):
    out = f"work/{name}{extra and '_phone'}_44.wav"
    af = extra or "anull"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"src/{name}.mp3", "-af", af, "-ac", "1", "-ar", str(SR),
                    "-c:a", "pcm_f32le", out], check=True)
    return sf.read(out)[0]

PHONE = "highpass=f=350,lowpass=f=3200,acompressor=threshold=-20dB:ratio=4,volume=-2dB"
src = {c: load(FILES[c]) for c in "DRFK"}
phone = {"R": load("Rosa", PHONE), "F": load("Frank", PHONE)}

def piece(c, i):
    s, e = segs[c][str(i)]
    a = (phone[c] if (i == 51 or c == "F") else src[c])[int(s * SR):int(e * SR)].copy()
    a *= 10 ** (GAIN_DB[c] / 20)
    f = int(0.012 * SR)
    a[:f] *= np.linspace(0, 1, f); a[-f:] *= np.linspace(1, 0, f)
    return a

# silence BEFORE each line (seconds)
DEFAULT, SPEAKER_CHANGE, BEAT, SECTION = 0.45, 0.6, 1.0, 0.85
pre = {}
beats = {5: 1.1, 6: 1.0, 27: 0.9, 39: 1.3, 42: 1.0, 46: 1.0, 57: 0.9, 74: 1.2, 83: 1.1, 81: 0.9}
sections = {7: 1.6, 9: 0.9, 13: 0.85, 20: 0.9, 24: 0.9, 29: 0.85, 33: 1.0, 40: 1.3, 48: 2.2, 51: 0.7,
            52: 1.0, 58: 0.85, 61: 0.85, 67: 0.9, 71: 0.9, 78: 1.0, 84: 1.8, 87: 1.0, 97: 2.0, 104: 1.2}
snappy = {63, 64, 65, 66, 88, 89, 90, 91, 92, 93, 94, 96, 100, 102, 103, 105, 106, 107}
prev_c = None
for i, c, t in SEQ:
    if prev_c is None: g = 0.3
    elif i in sections: g = sections[i]
    elif i in beats: g = beats[i]
    elif i == 95: g = 2.6  # long beat before "...No."
    elif i in snappy: g = 0.38
    elif c != prev_c: g = SPEAKER_CHANGE
    else: g = DEFAULT
    pre[i] = g; prev_c = c

parts, cues, t = [], [], 0.0
for i, c, txt in SEQ:
    sil = np.zeros(int(pre[i] * SR)); parts.append(sil); t += len(sil) / SR
    p = piece(c, i); cues.append((f"{i:03d}", FILES[c], round(t, 2), round(t + len(p) / SR, 2), txt))
    parts.append(p); t += len(p) / SR
parts.append(np.zeros(int(1.0 * SR)))
mix = np.concatenate(parts)
sf.write("work/final_raw.wav", mix, SR, subtype="FLOAT")
with open("work/VO_cue_sheet.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["ID", "Character", "Start (s)", "End (s)", "Line"]); w.writerows(cues)
print("duration", round(len(mix) / SR, 1))
