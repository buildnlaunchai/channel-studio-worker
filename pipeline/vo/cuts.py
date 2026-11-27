import json, re, subprocess, sys
from lines import lines_for, FILES

def silences(path, n=-40, d=0.2):
    r = subprocess.run(["ffmpeg", "-i", path, "-af", f"silencedetect=n={n}dB:d={d}", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    st = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", r)]
    en = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r)]
    return list(zip(st, en))

def dur(path):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path]))

out = {}
for c in "DRFK":
    n = FILES[c]
    a = json.load(open(f"work/{n}_align.json"))["lines"]
    ls = lines_for(c)
    wav = f"work/{n}.wav"
    sil = silences(wav)
    D = dur(wav)
    bounds = []  # cut points between lines
    report = []
    for (i, _), (j, _) in zip(ls, ls[1:]):
        e, s = a[str(i)][1], a[str(j)][0]
        mid = (e + s) / 2
        # silences overlapping window [e-0.6, s+0.6]
        cand = [(ss, se) for ss, se in sil if se > e - 0.6 and ss < s + 0.6]
        if not cand:
            cand = [(ss, se) for ss, se in silences(wav, -35, 0.1) if se > e - 0.6 and ss < s + 0.6]
        if cand:
            best = min(cand, key=lambda x: abs((x[0] + x[1]) / 2 - mid) - 0.5 * (x[1] - x[0]))
            cut = (best[0], best[1])
            note = f"sil {best[0]:.2f}-{best[1]:.2f}"
        else:
            cut = (mid, mid)
            note = "NO SILENCE"
        bounds.append(cut)
        report.append((i, j, round(e, 2), round(s, 2), note))
    # segments: start after previous silence start+pad, end at next silence start+pad
    segs = {}
    starts = [max(0, a[str(ls[0][0])][0] - 0.15)] + [b[1] - 0.08 for b in bounds]
    ends = [b[0] + 0.12 for b in bounds] + [min(D, a[str(ls[-1][0])][1] + 0.3)]
    for (i, _), s, e in zip(ls, starts, ends):
        segs[i] = [round(max(0, s), 3), round(e, 3)]
    out[c] = segs
    for r in report:
        if "NO" in r[4]:
            print(n, r)
    print(n, "boundaries", len(bounds), "no-silence", sum("NO" in r[4] for r in report))
json.dump(out, open("work/segs.json", "w"), indent=0)
