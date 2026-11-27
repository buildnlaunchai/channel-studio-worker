import re, difflib
from pocketsphinx import Decoder
from lines import SEQ
def words(t): return re.findall(r"[a-z']+", t.lower().replace('-', ' '))
d = Decoder(samprate=16000, loglevel="FATAL")
low = []
for i, c, t in SEQ:
    raw = open(f"work/seg/{i:03d}.wav", "rb").read()[44:]
    d.start_utt(); d.process_raw(raw, full_utt=True); d.end_utt()
    hyp = d.hyp().hypstr if d.hyp() else ""
    exp = words(t); got = words(hyp)
    r = difflib.SequenceMatcher(None, exp, got).ratio()
    low.append((r, i, c, " ".join(exp), hyp))
low.sort()
for r, i, c, e, h in low[:15]:
    print(f"{r:.2f} {i:03d} {c} | EXP: {e}\n               GOT: {h}")
import statistics; print("median", statistics.median(x[0] for x in low))
