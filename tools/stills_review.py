#!/usr/bin/env python3
"""Look at your own frames before rendering (Quality unlock, docs/ART_DIRECTION.md › 4).

    python3 tools/stills_review.py frames --frames 0-899 [--recipe recipe.json] [--count 8]
    python3 tools/stills_review.py shoot --project <dir> --composition <Comp> --plan plan.json --out $W/storyboard
                                                     # the storyboard: one still of EVERY shot (the shot planner)
    python3 tools/stills_review.py shoot --project <dir> --composition Sample --frames 0-899 [--recipe recipe.json] \\
        [--count 8] [--entry src/index.ts] --out $W/review/pass1 [--pass 1] [--props '{…}']
    python3 tools/stills_review.py check $W/review/pass1 [--json $W/review/pass1/check.json]
    python3 tools/stills_review.py scan --project <dir> --composition <Comp> --out build/scan [--every 0.5] \
        [--recipe recipe.json | --plan plan.json]      # the WHOLE timeline, before the render: empty stretches
    python3 tools/stills_review.py sheet <dir> --out sheet.png [--cols 4] [--width 480]
    python3 tools/stills_review.py compare <before dir> <after dir> --out side-by-side.png [--labels Before After]

frames  — which frames to look at: the middle of every recipe shot (the moments that matter), else evenly
          spaced, at most --count, always inside the window.
shoot   — bundles the project ONCE, then renders each frame as a FULL-SIZE PNG (scale 1, never a JPEG at
          half size), writes still-<frame>.png, sheet.png (a contact sheet) and passN.md: one checklist per
          still for Claude to fill in (depth, light, focal point, texture, life, composition, characters in
          the set: what is weak and what changes). A Best sample makes two passes before it renders.
check   — flags what any eye would: a nearly flat frame, a frame too dark or too bright to read, very low
          detail. Exit 1 when a still is flagged. It never replaces looking.
scan    — 6 Dec 2026 (the Bezos video failed QC on six empty stretches its one-still-per-shot storyboard never saw):
          a small frame every --every seconds over the whole video, in ONE browser (one tab, @remotion/renderer),
          each measured by tools/frame_check.py. Writes <out>/scan.json ({ok, empty: [{start_s, end_s, shots}]}) and
          copies it to build/scan.json when --build is given. Exit 1 = empty stretches: fix those shots (the subject
          on screen from the shot's first frame to its last), scan again. When the scan cannot run here it writes
          {ok: true, skipped: "<why>"} and exits 0: QC still checks the render.
          13 Dec 2026: every character also reports where it stands in its world ("[ytch-rig]", LibraryRig's trace);
          a person who moves more than a tenth of their height in one step with no walk, run, pose or puppet move
          carrying them SLIDES (scan.json `slides`; exit 1): move them with their own body, never the box around them.
compare — two folders of stills of the same frames side by side, labelled (before/after proofs).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import png_io  # noqa: E402

CHECKS = ("depth", "light", "focal point", "texture", "life", "composition", "characters in the set")
DARK, BRIGHT, FLAT, DETAIL = 0.07, 0.93, 0.035, 0.005


def pick_frames(window, recipe=None, count=8, fps=30):
    """window = [first, last] -> the frames to look at."""
    lo, hi = window
    out = []
    for sh in (recipe or {}).get("shots") or []:
        try:
            mid = round(((float(sh["start_s"]) + float(sh["end_s"])) / 2) * fps)
        except (KeyError, TypeError, ValueError):
            continue
        if lo <= mid <= hi:
            out.append(mid)
    out = sorted(set(out))
    if len(out) > count:          # keep an even spread of the shots
        idx = np.linspace(0, len(out) - 1, count).round().astype(int)
        out = [out[i] for i in sorted(set(idx.tolist()))]
    if not out:
        out = sorted({int(round(x)) for x in np.linspace(lo + (hi - lo) / (2 * count), hi - (hi - lo) / (2 * count), count)})
    return out


def parse_window(s):
    a, _, b = str(s).partition("-")
    return [int(a), int(b or a)]


def _gl(project=None):
    if sys.platform == "darwin":
        return ["--gl=angle"]
    # Look: 3D: three.js gets no WebGL context from Remotion's default in the cloud; ANGLE on SwiftShader works
    import toolchain
    return ["--gl=swangle"] if project and toolchain.uses_3d(project) else []


def shoot(project, composition, frames, out, entry=None, props=None, run=subprocess.run, log=print):
    os.makedirs(out, exist_ok=True)
    entry = entry or next((e for e in ("src/index.ts", "src/index.tsx", "src/index.js") if os.path.exists(os.path.join(project, e))), None)
    if not entry:
        raise SystemExit(f"No Remotion entry point in {project} (src/index.ts); pass --entry.")
    tmp = tempfile.mkdtemp(prefix="ytch-stills-")
    try:
        site = os.path.join(tmp, "site")
        r = run(["npx", "remotion", "bundle", entry, "--out-dir", site], cwd=project, capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit(f"remotion bundle failed: {(r.stderr or r.stdout or '')[-500:]}")
        extra = []
        if props:
            pf = os.path.join(tmp, "props.json")
            with open(pf, "w") as fh:
                json.dump(props, fh)
            extra = [f"--props={pf}"]
        paths = []
        text_problems = {}
        for f in frames:
            p = os.path.abspath(os.path.join(out, f"still-{f:05d}.png"))
            r = run(["npx", "remotion", "still", site, composition, p, f"--frame={f}", "--image-format=png", "--scale=1",
                     "--log=verbose", *_gl(project), *extra], cwd=project, capture_output=True, text=True)
            if r.returncode != 0 or not os.path.exists(p):
                raise SystemExit(f"still {f} failed: {(r.stderr or r.stdout or '')[-500:]}")
            probs = text_scan((r.stdout or "") + "\n" + (r.stderr or ""))
            if probs:
                text_problems[os.path.basename(p)] = probs
            paths.append(p)
            log(f"still {f} -> {p}")
        # 6 Dec 2026: what '@motion''s text guard saw in the browser (text out of its card or the frame)
        with open(os.path.join(out, "text-problems.json"), "w") as fh:
            json.dump(text_problems, fh, indent=1)
        if text_problems:
            log(f"text out of its box in {len(text_problems)} still(s): see {os.path.join(out, 'text-problems.json')}")
        return paths
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


SCAN_JS = r"""
import {openBrowser, selectComposition, renderStill} from '@remotion/renderer';
import fs from 'node:fs';
const job = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const browser = await openBrowser('chrome', {chromiumOptions: job.gl ? {gl: job.gl} : {}});
try {
  const composition = await selectComposition({serveUrl: job.site, id: job.composition, inputProps: job.props, puppeteerInstance: browser});
  const last = composition.durationInFrames - 1;
  for (const f of job.frames) {
    if (f > last) continue;
    const output = `${job.out}/scan-${String(f).padStart(6, '0')}.jpeg`;
    await renderStill({composition, serveUrl: job.site, output, frame: f, inputProps: job.props, scale: job.scale,
                       imageFormat: 'jpeg', jpegQuality: 70, puppeteerInstance: browser,
                       onBrowserLog: (l) => { const t = String((l && l.text) || ''); if (t.includes('[ytch-rig] ')) console.log(t.slice(t.indexOf('[ytch-rig] '))); }});
    console.log(`[ytch-scan] ${f}`);
  }
} finally {
  await browser.close({silent: true});
}
"""


def scan_frames(total_frames, fps=30, every=0.5):
    step = max(1, int(round(every * fps)))
    return list(range(0, max(1, total_frames), step))


def shots_at(t, recipe=None, plan=None):
    """The ids of the shots that cover second t (a recipe's shots, or a plan's scenes)."""
    out = []
    for sh in (recipe or {}).get("shots") or []:
        try:
            if float(sh["start_s"]) - 0.05 <= t <= float(sh["end_s"]) + 0.05:
                out.append(str(sh.get("id") or sh.get("shot_id") or f"{float(sh['start_s']):.1f}s"))
        except (KeyError, TypeError, ValueError):
            continue
    for sc in ((plan or {}).get("plan", plan) or {}).get("scenes") or []:
        try:
            if float(sc["start_s"]) - 0.05 <= t <= float(sc["end_s"]) + 0.05:
                out.append(str(sc.get("id") or sc.get("scene_id")))
        except (KeyError, TypeError, ValueError):
            continue
    return out


RIG_MARK = "[ytch-rig] "
SLIDE_BODY = 0.1          # a person whose feet move this much of their height in one scan step with no walk slides
SLIDE_GAP_S = 0.6         # only steps this close in time are compared (the same shot)


def rig_trace(output):
    """The characters' trace lines in a scan's output -> [{who, uid, frame, x, y, h, shown, moving}] (13 Dec 2026)."""
    out = []
    for line in (output or "").splitlines():
        i = line.find(RIG_MARK)
        if i < 0:
            continue
        try:
            d = json.loads(line[i + len(RIG_MARK):].strip())
        except ValueError:
            continue
        if isinstance(d, dict) and "uid" in d and "frame" in d:
            out.append(d)
    return out


def slides(trace, fps=30):
    """A person who travels across their world with no walk, run, pose or puppet move carrying them: the video's code
    moved the figure (a SpaceItem's x, a div's left) and its feet stood still. -> [{who, start_s, end_s, by}] where
    `by` is how far it slid, in body heights (13 Dec 2026, Horror sample 4)."""
    by_uid = {}
    for d in trace:
        if d.get("shown") and (d.get("h") or 0) > 0:
            by_uid.setdefault((d.get("uid"), d.get("who")), {})[int(d["frame"])] = d
    found = []
    for (uid, who), frames in by_uid.items():
        fs = sorted(frames)
        cur = None
        for a, b in zip(fs, fs[1:]):
            A, B = frames[a], frames[b]
            h = max(A["h"], B["h"])
            slid = (b - a) <= SLIDE_GAP_S * fps and not A.get("moving") and not B.get("moving") \
                and abs(B["x"] - A["x"]) > SLIDE_BODY * h
            if slid:
                d = abs(B["x"] - A["x"]) / h
                if cur and cur["_end"] == a:
                    cur["_end"], cur["by"] = b, cur["by"] + d
                else:
                    cur = {"who": who, "_start": a, "_end": b, "by": d}
                    found.append(cur)
            else:
                cur = None
    return [{"who": c["who"], "start_s": round(c["_start"] / fps, 2), "end_s": round(c["_end"] / fps, 2),
             "by": round(c["by"], 2)} for c in found]


def scan_result(shares, fps, every, recipe=None, plan=None, trace=None):
    """shares: {frame: content share} -> the scan report (empty stretches with their shots; 13 Dec 2026: people who
    slide across the floor with no walk)."""
    import frame_check
    frames = sorted(shares)
    empty = [shares[f] < frame_check.EMPTY_SHARE for f in frames]
    found = frame_check.stretches(empty, 1.0 / every)
    for st in found:
        st["shots"] = sorted(set(shots_at(st["start_s"], recipe, plan) + shots_at(st["end_s"] - 0.01, recipe, plan)))
    slid = slides(trace or [], fps)
    for st in slid:
        st["shots"] = sorted(set(shots_at(st["start_s"], recipe, plan) + shots_at(st["end_s"] - 0.01, recipe, plan)))
    rep = {"ok": not found and not slid, "every_s": every, "frames": len(frames), "empty": found, "slides": slid}
    if slid:
        rep["do_slides"] = ("a person moves across the floor with their feet still: move them only with their own body "
                            "(motion walk_to / run_to, or a pose or puppet move with x), never by animating the "
                            "SpaceItem's x or a div's left around them; a camera you wrote yourself goes on a div "
                            "with data-camera; then scan again")
    if found:
        rep["do"] = ("put each shot's subject (its people, chart, document, map or object) on screen from the shot's first "
                     "frame to its last: no entrance that starts late, no exit that leaves early, no gap between beats; "
                     "then scan again")
    return rep


def scan(project, composition, out, every=0.5, entry=None, props=None, recipe=None, plan=None, fps=30,
         duration_s=None, scale=0.25, run=subprocess.run, log=print, frames=None):
    """-> the scan report. Never raises for a scan that cannot run: {ok: True, skipped: why} (QC still checks)."""
    import frame_check
    os.makedirs(out, exist_ok=True)
    entry = entry or next((e for e in ("src/index.ts", "src/index.tsx", "src/index.js") if os.path.exists(os.path.join(project, e))), None)
    if not entry:
        return {"ok": True, "skipped": f"no Remotion entry point in {project}"}
    if frames is not None:
        duration_s = duration_s or (max(frames) + 1) / fps
    if not duration_s:
        ends = [float(x.get("end_s") or 0) for x in ((recipe or {}).get("shots") or [])]
        ends += [float(x.get("end_s") or 0) for x in (((plan or {}).get("plan", plan) or {}).get("scenes") or [])]
        duration_s = max(ends) if ends else 0
    if duration_s <= 0:
        return {"ok": True, "skipped": "the video's length is unknown (pass --recipe, --plan or --duration)"}
    frames = list(frames) if frames is not None else scan_frames(int(round(duration_s * fps)), fps, every)
    tmp = tempfile.mkdtemp(prefix="ytch-scan-")
    script = os.path.join(project, ".ytch-scan.mjs")
    try:
        site = os.path.join(tmp, "site")
        r = run(["npx", "remotion", "bundle", entry, "--out-dir", site], cwd=project, capture_output=True, text=True)
        if r.returncode != 0:
            return {"ok": True, "skipped": "remotion bundle failed: " + (r.stderr or r.stdout or "")[-300:]}
        job = os.path.join(tmp, "job.json")
        with open(job, "w") as fh:
            json.dump({"site": site, "composition": composition, "props": props or {}, "frames": frames,
                       "out": os.path.abspath(out), "scale": scale, "gl": "angle" if sys.platform == "darwin" else None}, fh)
        with open(script, "w") as fh:
            fh.write(SCAN_JS)
        r = run(["node", script, job], cwd=project, capture_output=True, text=True, timeout=3600)
        shares = {}
        for fn in os.listdir(out):
            m = re.match(r"scan-(\d+)\.jpeg$", fn)
            if m:
                try:
                    shares[int(m.group(1))] = frame_check.content_share(_read_jpeg(os.path.join(out, fn)))
                except Exception:  # noqa: BLE001 - an unreadable frame is left out
                    continue
        if r.returncode != 0 and len(shares) < len(frames) * 0.9:
            return {"ok": True, "skipped": "the scan could not render: " + (r.stderr or r.stdout or "")[-300:]}
        trace = rig_trace(r.stdout or "")
        rep = scan_result(shares, fps, every, recipe, plan, trace=trace)
        log(f"scan: {len(shares)} frames, {len(rep['empty'])} empty stretch(es), {len(rep['slides'])} slide(s)")
        return rep
    finally:
        for p in (script,):
            try:
                os.remove(p)
            except OSError:
                pass
        shutil.rmtree(tmp, ignore_errors=True)


def _read_jpeg(path):
    import cv2
    a = cv2.imread(path, cv2.IMREAD_COLOR)
    if a is None:
        raise ValueError(f"cannot read {path}")
    return a[..., ::-1]


TEXT_MARK = "[ytch-text] "


def text_scan(output):
    """The text guard's LAST report in a still's render log (the frame as it was shot) -> its problems."""
    last = None
    for line in (output or "").splitlines():
        i = line.find(TEXT_MARK)
        if i < 0:
            continue
        try:
            d = json.loads(line[i + len(TEXT_MARK):].strip())
        except ValueError:
            continue
        if d.get("kind") == "scan":
            last = d.get("problems") or []
        elif d.get("kind") == "too_long":
            last = (last or []) + [{"kind": "too_long", "text": d.get("text"), "by": 0, "side": "", "box": d.get("box")}]
    return last or []


def _stills(folder):
    return sorted(os.path.join(folder, f) for f in os.listdir(folder) if re.match(r"still-\d+\.png$", f))


def _resize(img, w):
    """Area resize to width w (numpy only)."""
    h0, w0 = img.shape[:2]
    if w0 == w:
        return img
    h = max(1, round(h0 * w / w0))
    ys = (np.arange(h + 1) * h0 / h).astype(int)
    xs = (np.arange(w + 1) * w0 / w).astype(int)
    f = img.astype(np.float64)
    c = f.cumsum(0).cumsum(1)
    c = np.pad(c, ((1, 0), (1, 0), (0, 0)))
    s = c[ys[1:]][:, xs[1:]] - c[ys[:-1]][:, xs[1:]] - c[ys[1:]][:, xs[:-1]] + c[ys[:-1]][:, xs[:-1]]
    area = np.outer(ys[1:] - ys[:-1], xs[1:] - xs[:-1])[..., None]
    return np.clip(s / np.maximum(area, 1), 0, 255).astype(np.uint8)


# a tiny 5x7 font for labels (digits, capitals, a few marks) so the sheets need no Pillow
_F = {
    "0": "01110100011001110101110011000101110", "1": "00100011000010000100001000010001110", "2": "01110100010000100010001000100011111",
    "3": "11110000010000101110000010000111110", "4": "00010001100101010010111110001000010", "5": "11111100001111000001000011000101110",
    "6": "00110010001000011110100011000101110", "7": "11111000010001000100010000100001000", "8": "01110100011000101110100011000101110",
    "9": "01110100011000101111000010001001100", "Q": "01110100011000110001101011001001101", ",": "00000000000000000000001100010001000",
    "J": "00111000100001000010100101001001100", "X": "10001100010101000100010101000110001", "Z": "11111000010001000100010001000011111", "A": "01110100011000111111100011000110001", "B": "11110100011000111110100011000111110",
    "C": "01110100011000010000100001000101110", "D": "11110100011000110001100011000111110", "E": "11111100001000011110100001000011111",
    "F": "11111100001000011110100001000010000", "G": "01110100011000010111100011000101111", "H": "10001100011000111111100011000110001",
    "I": "01110001000010000100001000010001110", "K": "10001100101010011000101001001010001", "L": "10000100001000010000100001000011111",
    "M": "10001110111010110101100011000110001", "N": "10001110011010110011100011000110001", "O": "01110100011000110001100011000101110",
    "P": "11110100011000111110100001000010000", "R": "11110100011000111110101001001010001", "S": "01111100001000001110000010000111110",
    "T": "11111001000010000100001000010000100", "U": "10001100011000110001100011000101110", "V": "10001100011000110001100010101000100",
    "W": "10001100011000110101101011101110001", "Y": "10001100010101000100001000010000100", " ": "0" * 35, "-": "00000000000000011111000000000000000",
    ".": "00000000000000000000000000110001100", ":": "00000011000110000000011000110000000", "/": "00001000010001000100010001000010000",
}


def label(img, text, x=10, y=10, scale=3, fg=(255, 255, 255), bg=(0, 0, 0)):
    text = text.upper()
    w = len(text) * 6 * scale + 2 * scale
    img[y:y + 9 * scale, x:x + w, :3] = bg
    if img.shape[2] == 4:
        img[y:y + 9 * scale, x:x + w, 3] = 255
    for i, ch in enumerate(text):
        bits = _F.get(ch, _F[" "])
        for k, b in enumerate(bits):
            if b == "1":
                r, c = divmod(k, 5)
                yy, xx = y + scale + r * scale, x + scale + (i * 6 + c) * scale
                img[yy:yy + scale, xx:xx + scale, :3] = fg
    return img


def sheet(paths, out, cols=4, width=480, gap=8, labels=None):
    tiles = []
    for i, p in enumerate(paths):
        t = _resize(png_io.read_rgba(p), width)
        lab = (labels[i] if labels else re.sub(r"\D", "", os.path.basename(p)).lstrip("0") or "0")
        tiles.append(label(t.copy(), f"F {lab}" if not labels else lab, scale=2))
    if not tiles:
        raise SystemExit("No stills to put on a sheet.")
    th = max(t.shape[0] for t in tiles)
    rows = (len(tiles) + cols - 1) // cols
    c = min(cols, len(tiles))
    canvas = np.full((rows * (th + gap) + gap, c * (width + gap) + gap, 4), 30, np.uint8)
    canvas[..., 3] = 255
    for i, t in enumerate(tiles):
        r, k = divmod(i, cols)
        y, x = gap + r * (th + gap), gap + k * (width + gap)
        canvas[y:y + t.shape[0], x:x + t.shape[1]] = t
    png_io.write_png(out, canvas)
    return out


def measure(path):
    a = png_io.read_rgba(path)[..., :3].astype(np.float64) / 255.0
    lum = a @ np.array([0.2126, 0.7152, 0.0722])
    gy, gx = np.abs(np.diff(lum, axis=0)), np.abs(np.diff(lum, axis=1))
    detail = float((gy > 0.04).mean() + (gx > 0.04).mean()) / 2
    return {"mean": round(float(lum.mean()), 4), "std": round(float(lum.std()), 4), "detail": round(detail, 4)}


def check(folder):
    out, bad = [], 0
    for p in _stills(folder):
        m = measure(p)
        flags = []
        if m["mean"] < DARK:
            flags.append("too dark to read")
        if m["mean"] > BRIGHT:
            flags.append("washed out")
        if m["std"] < FLAT:
            flags.append("nearly flat (no light, no depth)")
        if m["detail"] < DETAIL:
            flags.append("very little detail or texture")
        bad += bool(flags)
        out.append({"still": os.path.basename(p), **m, "flags": flags})
    return {"ok": bad == 0, "stills": out, "flagged": bad}


def review_template(folder, pass_no, frames):
    lines = [f"# Still review, pass {pass_no}", "",
             "Open sheet.png and every still at full size. For each still, write what is weak and what you change",
             f"(docs/ART_DIRECTION.md › 2: {', '.join(CHECKS)}).", ""]
    for f in frames:
        lines += [f"## Frame {f} (still-{f:05d}.png)", "", "- Weak:", "- Change:", ""]
    p = os.path.join(folder, f"pass{pass_no}.md")
    with open(p, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    return p


def compare(before, after, out, labels=("BEFORE", "AFTER"), width=960):
    a, b = _stills(before), _stills(after)
    names = sorted(set(map(os.path.basename, a)) & set(map(os.path.basename, b)))
    if not names:
        raise SystemExit("The two folders share no still of the same frame.")
    rows = []
    for n in names:
        l = label(_resize(png_io.read_rgba(os.path.join(before, n)), width).copy(), labels[0], scale=3)
        r = label(_resize(png_io.read_rgba(os.path.join(after, n)), width).copy(), labels[1], scale=3)
        h = max(l.shape[0], r.shape[0])
        row = np.full((h, 2 * width + 12, 4), 20, np.uint8)
        row[..., 3] = 255
        row[:l.shape[0], :width] = l
        row[:r.shape[0], width + 12:] = r
        rows.append(row)
        png_io.write_png(os.path.join(os.path.dirname(out) or ".", f"side-by-side-{n[6:11]}.png"), row)
    gap = np.full((12, rows[0].shape[1], 4), 20, np.uint8)
    gap[..., 3] = 255
    png_io.write_png(out, np.concatenate([x for r in rows for x in (r, gap)][:-1], 0))
    return {"out": out, "frames": [n[6:11] for n in names]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    fr = sub.add_parser("frames")
    s = sub.add_parser("shoot")
    for p in (fr, s):
        p.add_argument("--frames", help="the window, first-last (not with --plan)")
        p.add_argument("--recipe")
        p.add_argument("--plan", help="the storyboard: the middle frame of EVERY shot of this plan (tools/shot_plan.py), no cap")
        p.add_argument("--count", type=int, default=8)
        p.add_argument("--fps", type=int, default=30)
    s.add_argument("--project", required=True)
    s.add_argument("--composition", required=True)
    s.add_argument("--entry")
    s.add_argument("--out", required=True)
    s.add_argument("--pass", dest="pass_no", type=int, default=1)
    s.add_argument("--also", help="more frames to shoot, comma separated (the moments of a person's notes)")
    s.add_argument("--props")
    c = sub.add_parser("check")
    c.add_argument("folder")
    c.add_argument("--json")
    sc = sub.add_parser("scan")
    sc.add_argument("--project", required=True)
    sc.add_argument("--composition", required=True)
    sc.add_argument("--out", required=True)
    sc.add_argument("--every", type=float, default=0.5)
    sc.add_argument("--entry")
    sc.add_argument("--props")
    sc.add_argument("--recipe")
    sc.add_argument("--plan")
    sc.add_argument("--duration", type=float)
    sc.add_argument("--fps", type=int, default=30)
    sc.add_argument("--build", help="the build folder: the report is copied to <build>/scan.json (the hand-off checks it)")
    sh = sub.add_parser("sheet")
    sh.add_argument("folder")
    sh.add_argument("--out", required=True)
    sh.add_argument("--cols", type=int, default=4)
    sh.add_argument("--width", type=int, default=480)
    cp = sub.add_parser("compare")
    cp.add_argument("before")
    cp.add_argument("after")
    cp.add_argument("--out", required=True)
    cp.add_argument("--labels", nargs=2, default=["BEFORE", "AFTER"])
    a = ap.parse_args(argv)
    if a.cmd == "scan":
        def _j(p):
            if not p:
                return None
            with open(p, encoding="utf-8") as fh:
                return json.load(fh)
        rep = scan(os.path.abspath(a.project), a.composition, os.path.abspath(a.out), a.every, a.entry,
                   json.loads(a.props) if a.props else None, _j(a.recipe), _j(a.plan), a.fps, a.duration)
        for dest in [os.path.join(a.out, "scan.json")] + ([os.path.join(a.build, "scan.json")] if a.build else []):
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "w") as fh:
                json.dump(rep, fh, indent=1)
        print(json.dumps(rep, indent=1))
        return 0 if rep["ok"] else 1
    if a.cmd in ("frames", "shoot"):
        recipe = None
        if a.recipe:
            with open(a.recipe, encoding="utf-8") as fh:
                recipe = json.load(fh)
        if a.plan:
            import shot_plan
            with open(a.plan, encoding="utf-8") as fh:
                pl = json.load(fh)
            frames = sorted({f["frame"] for f in shot_plan.frames(pl.get("plan", pl), a.fps)})
            if a.frames:
                lo, hi = parse_window(a.frames)
                frames = [f for f in frames if lo <= f <= hi]
        elif not a.frames:
            ap.error("--frames or --plan is needed")
        else:
            frames = pick_frames(parse_window(a.frames), recipe, a.count, a.fps)
        if a.cmd == "frames":
            print(json.dumps({"frames": frames}))
            return 0
        if a.also:
            frames = sorted({*frames, *(int(x) for x in a.also.split(",") if x.strip())})
        out = os.path.abspath(a.out)
        shoot(os.path.abspath(a.project), a.composition, frames, out, a.entry, json.loads(a.props) if a.props else None)
        sheet(_stills(out), os.path.join(out, "sheet.png"))
        res = check(out)
        tpl = review_template(out, a.pass_no, frames)
        with open(os.path.join(out, "check.json"), "w") as fh:
            json.dump(res, fh, indent=1)
        print(json.dumps({"frames": frames, "sheet": os.path.join(out, "sheet.png"), "review": tpl, "check": res}, indent=1))
        return 0
    if a.cmd == "check":
        res = check(a.folder)
        if a.json:
            with open(a.json, "w") as fh:
                json.dump(res, fh, indent=1)
        print(json.dumps(res, indent=1))
        return 0 if res["ok"] else 1
    if a.cmd == "sheet":
        print(json.dumps({"sheet": sheet(_stills(a.folder), a.out, a.cols, a.width)}))
        return 0
    print(json.dumps(compare(a.before, a.after, a.out, tuple(a.labels)), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
