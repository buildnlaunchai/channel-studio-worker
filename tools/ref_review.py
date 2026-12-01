#!/usr/bin/env python3
"""Reference stills review (Snowy Studio): your stills next to the look they should match.

The stills review (tools/stills_review.py) asks "is this frame good?". This asks "does it look like THIS channel?":
the Guide's style pictures and frames of the reference videos sit above your stills on one sheet, with a few
measured differences (brightness, contrast, saturation, detail, the main colors), and a notes file to fill in.

    python3 tools/ref_review.py run --stills $W/review/pass1 --guide $W/claim.json [--ref <file or https URL> ...] \\
        --out $W/review/ref1 [--max-refs 6]

--guide   any Hub JSON (a sample claim, get_episode, a Guide snapshot): every https picture (png, jpg, jpeg, webp)
          and video (mp4, mov, webm) URL in it is a reference; a video gives 3 frames (25 %, 50 %, 75 %).
--ref     more pictures or videos (local files or https URLs), e.g. a reference you downloaded in the run.

Writes sheet.png (REF row(s) on top, OURS below), measure.json (each side's numbers and the gaps that are large)
and ref-notes.md (fill it in: line, palette, texture, light, how people are drawn, how full the frame is; what you
change). Nothing to compare (no reference found) is not a failure: the sheet holds only your stills and the notes
say so. Exit 0; it never blocks a render: looking and fixing is the point.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import png_io  # noqa: E402
import stills_review as sr  # noqa: E402

PIC = re.compile(r"https://[^\s\"'<>]+?\.(?:png|jpe?g|webp)(?:\?[^\s\"'<>]*)?", re.I)
VID = re.compile(r"https://[^\s\"'<>]+?\.(?:mp4|mov|webm)(?:\?[^\s\"'<>]*)?", re.I)
ASPECTS = ("line", "palette", "texture", "light", "how people are drawn", "how full the frame is")


def urls_in(obj):
    """Every https picture and video URL anywhere in a JSON value (deduplicated, in order)."""
    text = json.dumps(obj)
    seen, pics, vids = set(), [], []
    for rx, out in ((PIC, pics), (VID, vids)):
        for m in rx.finditer(text):
            u = m.group(0)
            if u not in seen:
                seen.add(u)
                out.append(u)
    return pics, vids


def _fetch(src, tmp, i, run=subprocess.run):
    if not src.startswith("https://"):
        return src if os.path.isfile(src) else None
    ext = os.path.splitext(src.split("?")[0])[1].lower() or ".bin"
    dst = os.path.join(tmp, f"src-{i}{ext}")
    r = run(["curl", "-sfL", "--max-time", "60", "-o", dst, src], capture_output=True)
    return dst if r.returncode == 0 and os.path.isfile(dst) and os.path.getsize(dst) > 0 else None


def _to_pngs(path, tmp, i, run=subprocess.run):
    """A picture -> one PNG; a video -> 3 PNGs (25/50/75 %). [] when ffmpeg cannot read it."""
    vid = os.path.splitext(path)[1].lower() in (".mp4", ".mov", ".webm")
    outs = []
    if vid:
        p = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", path], capture_output=True, text=True)
        try:
            dur = float((p.stdout or "0").strip() or 0)
        except ValueError:
            dur = 0
        for k, t in enumerate((0.25, 0.5, 0.75)):
            o = os.path.join(tmp, f"ref-{i}-{k}.png")
            run(["ffmpeg", "-v", "error", "-y", "-ss", f"{dur * t:.2f}", "-i", path, "-frames:v", "1", "-vf", "scale=960:-2", o], capture_output=True)
            if os.path.isfile(o):
                outs.append(o)
    else:
        o = os.path.join(tmp, f"ref-{i}.png")
        run(["ffmpeg", "-v", "error", "-y", "-i", path, "-frames:v", "1", "-vf", "scale=960:-2", o], capture_output=True)
        if os.path.isfile(o):
            outs.append(o)
    return outs


def numbers(paths):
    """Mean numbers over pictures: brightness, contrast, saturation, detail and 5 main colors."""
    if not paths:
        return None
    br, co, sa, de, px = [], [], [], [], []
    for p in paths:
        a = sr._resize(png_io.read_rgba(p), 320)[..., :3].astype(np.float64) / 255.0
        lum = a @ [0.2126, 0.7152, 0.0722]
        br.append(lum.mean())
        co.append(lum.std())
        mx, mn = a.max(2), a.min(2)
        sa.append(float(((mx - mn) / np.maximum(mx, 1e-6)).mean()))
        de.append(float(np.abs(np.diff(lum, axis=1)).mean() + np.abs(np.diff(lum, axis=0)).mean()))
        px.append(a.reshape(-1, 3)[::7])
    allpx = np.concatenate(px)
    q = (allpx * 5).astype(int).clip(0, 4)
    keys, counts = np.unique(q[:, 0] * 25 + q[:, 1] * 5 + q[:, 2], return_counts=True)
    top = keys[np.argsort(-counts)][:5]
    colors = []
    for k in top:
        m = (q[:, 0] * 25 + q[:, 1] * 5 + q[:, 2]) == k
        c = allpx[m].mean(0)
        colors.append("#%02x%02x%02x" % tuple(int(round(v * 255)) for v in c))
    return {"brightness": round(float(np.mean(br)), 3), "contrast": round(float(np.mean(co)), 3),
            "saturation": round(float(np.mean(sa)), 3), "detail": round(float(np.mean(de)), 4), "colors": colors}


def gaps(ref, ours):
    if not ref or not ours:
        return []
    out = []
    rules = (("brightness", 0.12, "brighter", "darker"), ("contrast", 0.06, "more contrast", "flatter"),
             ("saturation", 0.12, "more saturated", "less saturated"))
    for k, lim, up, down in rules:
        d = ours[k] - ref[k]
        if abs(d) > lim:
            out.append(f"{k}: ours {ours[k]} vs the reference {ref[k]}: ours is {up if d > 0 else down}")
    if ref["detail"] > 0 and ours["detail"] < 0.6 * ref["detail"]:
        out.append(f"detail: ours {ours['detail']} vs the reference {ref['detail']}: our frames are much emptier (textures, props, small things)")
    if ref["detail"] > 0 and ours["detail"] > 1.8 * ref["detail"]:
        out.append(f"detail: ours {ours['detail']} vs the reference {ref['detail']}: our frames are much busier")
    return out


def run_review(stills, guide=None, refs=(), out=".", max_refs=6, run=subprocess.run):
    os.makedirs(out, exist_ok=True)
    ours = sr._stills(stills) if os.path.isdir(stills) else []
    if not ours:
        raise SystemExit(f"No stills in {stills} (run tools/stills_review.py shoot first).")
    sources = list(refs)
    if guide:
        with open(guide, encoding="utf-8") as f:
            pics, vids = urls_in(json.load(f))
        sources += pics + vids
    tmp = tempfile.mkdtemp(prefix="refrev-")
    ref_pngs = []
    for i, s in enumerate(sources):
        if len(ref_pngs) >= max_refs:
            break
        p = _fetch(s, tmp, i, run=run)
        if p:
            ref_pngs += _to_pngs(p, tmp, i, run=run)
    ref_pngs = ref_pngs[:max_refs]
    cols = 4
    take = ours[: max(4, 12 - len(ref_pngs))]
    paths = ref_pngs + take
    labels = [f"REF {i + 1}" for i in range(len(ref_pngs))]
    labels += [f"OURS {re.sub(r'[^0-9]', '', os.path.basename(p)).lstrip('0') or '0'}" for p in take]
    sheet = sr.sheet(paths, os.path.join(out, "sheet.png"), cols=cols, labels=labels)
    rn, on = numbers(ref_pngs), numbers(ours)
    g = gaps(rn, on)
    res = {"sheet": sheet, "references": len(ref_pngs), "ours": len(ours), "reference_numbers": rn, "our_numbers": on, "gaps": g}
    with open(os.path.join(out, "measure.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1)
    lines = ["# Reference stills review", ""]
    if not ref_pngs:
        lines += ["No reference pictures were found (no style pictures or reference videos in the Guide). Compare with the",
                  "Guide's Look words instead.", ""]
    else:
        lines += [f"Sheet: {sheet} (REF = the Guide's pictures and reference frames, OURS = your stills).", ""]
    if g:
        lines += ["Measured gaps:", *[f"- {x}" for x in g], ""]
    lines += ["For each, say how close we are and what you change (scene ids):", ""]
    lines += [f"- **{a}**: " for a in ASPECTS]
    lines += ["", "Changes made:", "- "]
    with open(os.path.join(out, "ref-notes.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--stills", required=True)
    r.add_argument("--guide")
    r.add_argument("--ref", action="append", default=[])
    r.add_argument("--out", required=True)
    r.add_argument("--max-refs", type=int, default=6)
    a = ap.parse_args(argv)
    res = run_review(a.stills, a.guide, a.ref, a.out, a.max_refs)
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
