import sys, re, json
from pocketsphinx import Decoder
from lines import lines_for, FILES

def words(t):
    return re.findall(r"[a-z']+", t.lower().replace('-', ' '))

c = sys.argv[1]
name = FILES[c]
ls = lines_for(c)
allw, owner = [], []
for i, t in ls:
    for w in words(t):
        allw.append(w); owner.append(i)

d = Decoder(samprate=16000, loglevel="FATAL")
d.add_word("buildmart", "B IH L D M AA R T", True)
d.add_word("hutch's", "HH AH CH IH Z", True)
d.set_align_text(" ".join(allw))
raw = open(f"work/{name}.wav", "rb").read()[44:]
d.start_utt(); d.process_raw(raw, full_utt=True); d.end_utt()
segs = [(s.word, s.start_frame / 100, s.end_frame / 100) for s in d.seg()]
real = [s for s in segs if s[0] not in ("<s>", "</s>", "<sil>", "[NOISE]")]
print(name, "aligned words", len(real), "expected", len(allw), file=sys.stderr)
# map to lines
out = {}
k = 0
for w, s, e in real:
    wn = re.sub(r"\(\d+\)$", "", w)
    if k < len(allw) and wn == allw[k]:
        i = owner[k]
        o = out.setdefault(i, [s, e]); o[0] = min(o[0], s); o[1] = max(o[1], e)
        k += 1
json.dump({"lines": {str(i): v for i, v in out.items()}, "matched": k, "expected": len(allw)}, open(f"work/{name}_align.json", "w"))
print("matched", k, "of", len(allw), file=sys.stderr)
