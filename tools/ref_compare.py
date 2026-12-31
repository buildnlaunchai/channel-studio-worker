#!/usr/bin/env python3
"""A review comment's own files (1 Jan 2027): what they are for, ready to look at, and the proof that the change shows.

A person sent a reference picture or clip and saw no real change. Three reasons: only a comment's first file came down,
a clip was one file nobody can look at, and nothing ever put the reference beside the new shot. So:

    python3 tools/ref_compare.py look <picture or clip> --out <png>                 # a clip = 8 moments on one sheet
    python3 tools/ref_compare.py compare --ref <file> [--before <png>] --after <png> --out <png>

`compare` is one picture: the reference | the shot before | the shot now. tools/sample_run.py does both by itself for a
sample's notes; a full video's round uses `compare` after its stills (tasks/production-worker.md > Revision rounds).
"""
import argparse
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

VIDEO = (".mp4", ".mov", ".webm", ".m4v")
RULES = ("`files` = every file of the note. 'like' = A REFERENCE: open its `look` (a clip = 8 moments of it on one sheet; for how it "
         "moves also watch the clip itself), write down the 3-5 things that make it look or move that way (shape and "
         "proportions, colours, light, texture, pose, timing) and REBUILD that part of the shot until those things are plain to "
         "see; a small tweak of the old drawing is not enough. Redraw it yourself: the file itself is never shown, nor a logo, "
         "a real face or somebody's artwork copied from it. 'use' = the file itself (`made`) MUST be in the shot, whole and "
         "recognisable (a clip: the part in `clip`, when there is one). Its background stays, unless the words ask to remove it (then `made` already has none). If the words "
         "plainly say the other thing than 'like' or 'use', follow the words, but a file marked 'like' is never pasted in: say so in the summary.")

# the same words as the app's review/readWords.ts
_BG = re.compile(r"\bback ?ground\s+(music|sounds?|noise|songs?|score)\b", re.I)
_VOICE = re.compile(r"\b(voices?|voice ?overs?|vo|narration|pronounc\w*|pronunciation|uccharon|dialogues?)\b|ভয়েস|ভয়েস|উচ্চারণ", re.I)
_SOUND = re.compile(r"\b(music|bgm|soundtrack|songs?|gaan|sfx|sounds?|awa+[jz]|shobdo)\b|মিউজিক|গান|সাউন্ড|আওয়াজ|আওয়াজ|শব্দ", re.I)
_ALSO = re.compile(r"\b(Use|Look like) (https://\S+)(?: \(([^()]*)\))?")
# what the app adds about a file, in brackets: never the person's own words
_APP = re.compile(r"\([^()]*\b(?:clip \d+:\d\d-|its sound |cut out|show it as|only the part|placed at)[^()]*\)", re.I)
_CLIP = re.compile(r"\bclip (\d+):(\d\d)-(\d+):(\d\d)")


def heard(text):
    """Does a note ask for the voice, or a sound or the music?"""
    t = _BG.sub(r"\1", re.sub(r"https?://\S+", " ", _APP.sub(" ", str(text or ""))))
    return {"voice": bool(_VOICE.search(t)), "sound": bool(_SOUND.search(t))}


def files_of(note):
    """Every file of a sample's note: its `file`, and the others the app wrote in its words ("Also: Look like https://…")."""
    f = note.get("file")
    text = str(note.get("text") or "")
    at = text.rfind(" Also: ")
    base, rest = (text[:at], text[at:]) if at >= 0 else (text, "")
    out = []
    if isinstance(f, dict) and str(f.get("url", "")).startswith("https://"):
        last = re.search(r"\(([^()]*)\)\s*$", base)
        out.append({**f, **_about(last.group(1) if last else "")})
    for how, url, about in _ALSO.findall(rest):
        if url not in [x["url"] for x in out]:
            out.append({"url": url, "use": "use" if how == "Use" else "like", "name": url.split("?")[0].rsplit("/", 1)[-1], **_about(about)})
    return out[:4]


def _about(words):
    """The app's words about one file -> its cut-out and the part of a clip the person picked."""
    out = {"cutout": True} if re.search(r"\bcut out\b", words) else {}
    m = _CLIP.search(words)
    if m:
        a, b, c, d = map(int, m.groups())
        if c * 60 + d > a * 60 + b:
            out["clip"] = {"in_s": a * 60 + b, "out_s": c * 60 + d}
    return out


def is_video(path):
    return os.path.splitext(path)[1].lower() in VIDEO


def look(src, dst, run=subprocess.run, clip=None):
    """A file as one PNG that can be opened: a picture as it is, a clip as 8 moments in order. None when it cannot be read."""
    vf = "scale='min(1600,iw)':-2"
    part = []
    if is_video(src) and clip and clip.get("out_s", 0) > clip.get("in_s", 0):
        dur = clip["out_s"] - clip["in_s"]
        part = ["-ss", str(clip["in_s"]), "-t", str(dur)]
    elif is_video(src):
        p = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", src], capture_output=True, text=True)
        try:
            dur = max(0.4, float((p.stdout or "0").strip() or 0))
        except ValueError:
            dur = 4.0
    if is_video(src):
        vf = f"fps={8 / dur:.4f},scale=480:-2,tile=4x2:padding=6"
    r = run(["ffmpeg", "-v", "error", "-y", *part, "-i", src, "-vf", vf, "-frames:v", "1", dst], capture_output=True, text=True)
    return dst if getattr(r, "returncode", 1) == 0 and os.path.exists(dst) else None


def ready(local, f, run=subprocess.run):
    """What the build needs of a downloaded file: `look` (open it), and `made` for one that goes into the video, without
    its background only when the app read that in the words ("cut out")."""
    stem = os.path.splitext(local)[0]
    out = {}
    pic = look(local, stem + "-look.png", run, f.get("clip"))
    if pic:
        out["look"] = pic
    if f.get("use") != "use":
        return out
    out["made"] = local
    if f.get("cutout") and not is_video(local):
        try:
            import review_media
            out.update(review_media.crop_cutout(pic or local, stem + "-cut.png", None, True), made=stem + "-cut.png")
        except Exception as e:  # noqa: BLE001 - the build can still cut it out itself
            out["cutout_problem"] = f"cut it out yourself (tools/cutout.py): {str(e)[:120]}"
    return out


def compare(ref, before, after, out, run=subprocess.run):
    """The reference | before | now, side by side at one height -> out, or None."""
    pics = [p for p in (ref, before, after) if p and os.path.exists(p)]
    if len(pics) < 2 or not after or not os.path.exists(after):
        return None
    chain = "".join(f"[{i}:v]scale=-2:540,setsar=1,format=rgb24,pad=iw+12:ih:0:0:white[p{i}];" for i in range(len(pics)))
    chain += "".join(f"[p{i}]" for i in range(len(pics))) + f"hstack=inputs={len(pics)}"
    r = run(["ffmpeg", "-v", "error", "-y", *[x for p in pics for x in ("-i", p)], "-filter_complex", chain, "-frames:v", "1", out],
            capture_output=True, text=True)
    return out if getattr(r, "returncode", 1) == 0 and os.path.exists(out) else None


def _frame(note, lo, hi):
    t = note.get("at_s")
    return min(hi, max(lo, lo + int(round(t * 30)) + 3)) if isinstance(t, (int, float)) else None


def _with_files(notes):
    return [(i, n) for i, n in enumerate(notes or [], 1) if isinstance(n, dict) and n.get("files")]


def frames_of(notes, lo, hi):
    """The frames to shoot besides the usual ones: the moment of every note that came with a file."""
    return sorted({f for _, n in _with_files(notes) for f in [_frame(n, lo, hi)] if f is not None})


def after_review(notes, folder, pass_no, lo, hi, run=subprocess.run):
    """Each file of each note beside the shot before and the shot now; a line to fill in under each (a render waits for
    it, like for every still)."""
    out, lines = [], []
    for i, n in _with_files(notes):
        f = _frame(n, lo, hi)
        now = os.path.join(folder, f"still-{f:05d}.png") if f is not None else os.path.join(folder, "sheet.png")
        for k, x in enumerate(n["files"], 1):
            if not x.get("local"):
                continue
            pic = compare(x.get("look"), n.get("frame"), now, os.path.join(folder, f"note{i}-{k}-compare.png"), run)
            out.append({"note": i, "use": x.get("use"), "picture": pic, "reference": x.get("look") or x["local"], "now": now})
            ask = "Is the person's own file there, whole and clear?" if x.get("use") == "use" else "Which things of the reference are now plain to see, and which are not?"
            lines += [f"## Note {i}, file {k}: {'the file to show' if x.get('use') == 'use' else 'the reference'} ({os.path.basename(pic) if pic else 'open both yourself'})",
                      "", ask, "", "- Weak:", "- Change:", ""]
    if lines:
        with open(os.path.join(folder, f"pass{pass_no}.md"), "a", encoding="utf-8") as fh:
            fh.write("\n" + "\n".join(lines))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = ap.add_subparsers(dest="cmd", required=True)
    a = s.add_parser("look"); a.add_argument("file"); a.add_argument("--out", required=True)
    b = s.add_parser("compare"); b.add_argument("--ref", required=True); b.add_argument("--before"); b.add_argument("--after", required=True); b.add_argument("--out", required=True)
    o = ap.parse_args(argv)
    if o.cmd == "look":
        res = look(o.file, o.out)
    else:
        ref = look(o.ref, os.path.splitext(o.out)[0] + "-ref.png") if is_video(o.ref) else o.ref
        res = compare(ref, o.before, o.after, o.out)
    print(json.dumps({"ok": bool(res), "picture": res}))
    return 0 if res else 1


if __name__ == "__main__":
    sys.exit(main())
