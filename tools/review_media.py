#!/usr/bin/env python3
"""A review round's comments and files, ready to build (4 Dec 2026, the new Review page).

    python3 tools/review_media.py prep work/episode.json --out <kit>/public/review --json $W/review.json
    python3 tools/review_media.py parse <note.txt>                 # what the feedback note asks, as JSON

The person's comments come in the round's feedback note ("Review round N feedback — back to …"), one per comment:

    3. [0:07-0:12] visual: Put my launch photo here, the rocket only.
       Marked on the frame: area 58–74% across, 22–40% down
       Kind: Use my file · only here · remembered for this channel (Guide rule added)
       Use this in the video (the person owns it or has permission): https://…/launch.jpg (launch.jpg, image); crop 33–65% across, 8–84% down; cut it out, remove the background; show as: Cut-out on the scene
       Make it look like this (reference only, never in the video): https://…/collage.png (collage.png, image)
       Reference only (no rights tick, do not put it in the video): https://…/clip.mp4 (clip.mp4, video); use 0:42–0:50 of the clip; show as: TV frame; clip sound off

`prep` downloads every file and makes what the build uses:
  * "Use this" picture: cropped to the box; with "cut it out" its background removed (tools/cutout.py: BiRefNet, else
    OpenCV GrabCut; `cutout_by` says which) -> c<N>-<i>.png with alpha, in the kit's public folder
    (staticFile('review/c3-1.png'));
  * "the person placed it on the frame" (059): `place` {x, y, w, rot, flip} = centre and width in % of the frame,
    degrees, flipped. It is the person's ROUGH LAYOUT: start the shot from it (where, how big, which way it leans)
    and make it better in the Guide's look (light, shadow, depth, a little motion); never ignore it, never copy it
    to the pixel when the frame is better a little off it;
  * "Use this" clip: the In-Out part, H.264, its sound kept, off, or marked for the voice to sit on top ->
    c<N>-<i>.mp4;
  * "Make it look like this" and files with no rights tick: downloaded to <out>/refs/ to LOOK at only. They never go
    into the video (the rights rule).
  * a link's screenshot still on its way: listed in `pending` (ask the person's computer: bin/hub agent_job_create
    kind=screenshot input='{"url": "…"}', poll agent_job_get; or leave it out and say so in the stage note).
The JSON lists every comment with its kind, time, box, scope, words and the files made, so the build follows them.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

TS = r"(\d+:\d{2}(?::\d{2})?)"
HEAD = re.compile(r"^\s*(\d+)\.\s+\[" + TS + r"(?:-" + TS + r")?\]\s+([a-z]+)(?:\s+\(Claude\))?:\s?(.*)$")
FILE = re.compile(r"^\s*(Use this in the video|Make it look like this|Reference only)[^:]*:\s+(\S+)(.*)$")
KINDS = {
    "Change this shot": "change_shot", "Use my file": "use_file", "Match this look": "match_look", "Sound effect": "sfx",
    "Music": "music", "Voice line": "voice_line", "On-screen text": "text", "Timing": "timing", "Character": "character",
    "Cut this part": "cut", "Add a moment": "add_moment", "Fact or source": "fact", "Chart data": "chart_data",
}


def secs(ts):
    if not ts:
        return None
    parts = [int(x) for x in ts.split(":")]
    out = 0
    for p in parts:
        out = out * 60 + p
    return float(out)


def _file(line):
    m = FILE.match(line)
    if not m:
        return None
    label, url, rest = m.group(1), m.group(2), m.group(3)
    role = "use" if label.startswith("Use this") else "look" if label.startswith("Make it") else "reference"
    f = {"role": role, "url": url if url.startswith("http") else None}
    nm = re.match(r"\s*\(([^,()]+),\s*(image|video|link|other)\)", rest)
    if nm:
        f["name"], f["type"] = nm.group(1).strip(), nm.group(2)
    if url.startswith("(screenshot") or "pending)" in rest[:40]:
        f["pending"] = True
    lk = re.search(r"screenshot of (\S+)", line)
    if lk:
        f["link"] = lk.group(1).rstrip(";)")
    cr = re.search(r"crop (\d+)–(\d+)% across, (\d+)–(\d+)% down", rest)
    if cr:
        x1, x2, y1, y2 = (int(v) for v in cr.groups())
        f["crop"] = {"x1": x1, "x2": x2, "y1": y1, "y2": y2}
    if "cut it out" in rest:
        f["cutout"] = True
    cl = re.search(r"use " + TS + "–" + TS + " of the clip", rest)
    if cl:
        f["clip"] = {"in_s": secs(cl.group(1)), "out_s": secs(cl.group(2))}
    pl = re.search(r"placed it on the frame \([^)]*\): centre (-?\d+)% across, (-?\d+)% down, (\d+)% of the frame wide"
                   r"(?:, turned (-?\d+)°)?(, flipped left to right)?", rest)
    if pl:                                       # 059: the person's rough layout (keep the idea, make it better)
        f["place"] = {"x": int(pl.group(1)), "y": int(pl.group(2)), "w": int(pl.group(3)),
                      "rot": int(pl.group(4) or 0), "flip": bool(pl.group(5))}
    sa = re.search(r"show as: ([^;]+)", rest)
    if sa:
        f["show_as"] = sa.group(1).strip()
    if "clip sound off" in rest:
        f["sound"] = "off"
    elif "keep the clip's sound" in rest:
        f["sound"] = "keep"
    elif "under the voice" in rest:
        f["sound"] = "under_voice"
    return f


def parse(note):
    """The feedback note -> {"round", "to_stage", "general", "stills_first", "comments": [...]}."""
    out = {"round": None, "to_stage": None, "general": None, "stills_first": "changed shots first" in note, "comments": []}
    m = re.search(r"Review round (\d+) feedback — back to (\w+)", note)
    if m:
        out["round"], out["to_stage"] = int(m.group(1)), m.group(2).lower()
    g = re.search(r"\n\nGeneral: (.+?)(?:\n\d+\.|\n\n|$)", note, re.S)
    if g:
        out["general"] = g.group(1).strip()
    cur = None
    for line in note.splitlines():
        h = HEAD.match(line)
        if h:
            cur = {"n": int(h.group(1)), "at_s": secs(h.group(2)), "end_s": secs(h.group(3)), "category": h.group(4),
                   "claude": "(Claude):" in line, "text": h.group(5).strip(), "kind": None, "scope": "here",
                   "remember": False, "box": None, "files": [], "replies": []}
            out["comments"].append(cur)
            continue
        if cur is None:
            continue
        s = line.strip()
        if s.startswith("Kind: "):
            bits = [b.strip() for b in s[6:].split("·")]
            cur["kind"] = KINDS.get(bits[0], bits[0])
            cur["scope"] = "whole" if "whole video" in bits else "here"
            cur["remember"] = any(b.startswith("remembered") for b in bits)
        elif s.startswith("Marked on the frame: area"):
            b = re.search(r"(\d+)–(\d+)% across, (\d+)–(\d+)% down", s)
            if b:
                x1, x2, y1, y2 = (int(v) for v in b.groups())
                cur["box"] = {"x1": x1, "x2": x2, "y1": y1, "y2": y2}
        elif s.startswith("↳ reply:"):
            cur["replies"].append(s[len("↳ reply:"):].strip())
        elif s.startswith("Attachment: "):
            cur["files"].append({"role": "reference", "url": s.split(" ", 1)[1].strip(), "type": "other"})
        else:
            f = _file(line)
            if f:
                cur["files"].append(f)
    return out


def latest_note(episode):
    """The newest feedback note of the card (get_episode's notes)."""
    notes = [n for n in (episode.get("notes") or []) if str(n.get("body", "")).startswith("Review round")]
    notes.sort(key=lambda n: n.get("created_at") or "")
    return notes[-1]["body"] if notes else ""


def download(url, path, get=None):
    if get:
        return get(url, path)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Snowy Studio worker)"})
    with urllib.request.urlopen(req, timeout=120) as r, open(path, "wb") as fh:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            fh.write(b)
    return path


def crop_cutout(src, dst, crop=None, cutout=False, sess=None):
    """A picture cropped to the box (percent), its background removed when asked -> an RGBA PNG."""
    import cv2
    img = cv2.imread(src, cv2.IMREAD_UNCHANGED)
    if img is None:
        raise ValueError(f"{os.path.basename(src)} is not a picture")
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGRA)
    elif img.shape[2] == 3:
        img = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)
    h, w = img.shape[:2]
    if crop and crop.get("x2", 0) - crop.get("x1", 0) > 1 and crop.get("y2", 0) - crop.get("y1", 0) > 1:
        x1, x2 = int(w * crop["x1"] / 100), int(w * crop["x2"] / 100)
        y1, y2 = int(h * crop["y1"] / 100), int(h * crop["y2"] / 100)
        img = img[y1:max(y2, y1 + 2), x1:max(x2, x1 + 2)]
        h, w = img.shape[:2]
    out = {"width": int(w), "height": int(h)}
    if cutout and w > 8 and h > 8:
        import cutout as co                                           # 5 Dec 2026: BiRefNet, else GrabCut
        img, out["cutout_by"] = co.cut(img, sess)
    cv2.imwrite(dst, img)
    return out


def trim_clip(src, dst, clip=None, sound="off"):
    """The In-Out part of a clip, H.264 (its sound kept unless off)."""
    cmd = ["ffmpeg", "-v", "error", "-y"]
    if clip:
        cmd += ["-ss", str(clip["in_s"]), "-to", str(clip["out_s"])]
    cmd += ["-i", src, "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p"]
    cmd += ["-an"] if sound == "off" else ["-c:a", "aac", "-b:a", "192k"]
    subprocess.run(cmd + [dst], check=True, timeout=900)
    return {"sound": sound or "off"}


def prep(parsed, out, get=None):
    os.makedirs(out, exist_ok=True)
    refs = os.path.join(out, "refs")
    os.makedirs(refs, exist_ok=True)
    made, pending, problems = [], [], []
    for c in parsed["comments"]:
        for i, f in enumerate(c["files"], 1):
            if f.get("pending") or not f.get("url"):
                pending.append({"comment": c["n"], "link": f.get("link")})
                continue
            ext = os.path.splitext(f["url"].split("?")[0])[1].lower() or ".bin"
            raw = os.path.join(refs, f"c{c['n']}-{i}-src{ext}")
            try:
                download(f["url"], raw, get)
            except Exception as e:  # noqa: BLE001 - a file that cannot be fetched is named, the rest goes on
                problems.append(f"comment {c['n']}: {f.get('name') or f['url']} could not be downloaded ({e})")
                continue
            f["local"] = raw
            if f["role"] != "use":
                f["use_in_video"] = False
                continue
            f["use_in_video"] = True
            try:
                if f.get("type") == "video" or ext in (".mp4", ".mov", ".webm", ".m4v"):
                    dst = os.path.join(out, f"c{c['n']}-{i}.mp4")
                    f.update(trim_clip(raw, dst, f.get("clip"), f.get("sound") or "off"))
                else:
                    dst = os.path.join(out, f"c{c['n']}-{i}.png")
                    f.update(crop_cutout(raw, dst, f.get("crop"), bool(f.get("cutout"))))
                f["made"] = dst
                f["static"] = os.path.join(os.path.basename(out.rstrip(os.sep)), os.path.basename(dst))
                made.append(dst)
            except (ValueError, subprocess.CalledProcessError, OSError) as e:
                problems.append(f"comment {c['n']}: {f.get('name') or 'a file'} could not be prepared ({e})")
    return {"ok": not problems, "made": made, "pending": pending, "problems": problems, **parsed}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("parse"); p.add_argument("note")
    q = sub.add_parser("prep"); q.add_argument("episode"); q.add_argument("--out", required=True); q.add_argument("--json")
    a = ap.parse_args(argv)
    if a.cmd == "parse":
        with open(a.note) as fh:
            print(json.dumps(parse(fh.read()), indent=1, ensure_ascii=False))
        return 0
    with open(a.episode) as fh:
        ep = json.load(fh)
    ep = ep.get("result", ep)
    note = latest_note(ep)
    if not note:
        print(json.dumps({"ok": True, "comments": [], "note": "no feedback note on this card"}))
        return 0
    res = prep(parse(note), a.out)
    if a.json:
        with open(a.json, "w") as fh:
            json.dump(res, fh, indent=1, ensure_ascii=False)
    print(json.dumps({k: res[k] for k in ("ok", "made", "pending", "problems")} | {"comments": len(res["comments"])}, indent=1))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
