#!/usr/bin/env python3
"""Animation's hand-off to Render: every output of this round on the Hub, checked, then finish_stage.

    python3 tools/handoff.py finish --episode work/episode.json --run $RUN \\
        --source work/<episode> --shots 'work/<episode>/shots-*.json' \\
        [--sfx-cues work/sfx_cues.json] [--sfx-dir work/sfx] [--stems work/stems] \\
        [--sfx-only] [--legacy] --note "<the stage note>"

Animation NEVER calls finish_stage itself: this tool does, and only after
every output is on the Hub. (Before, the upload and the `Animation source:`
note were a step of the chapter loop only, so a review round that redid a
few shots could finish without them, and Render found only the older source.)

0. Bring back the processed SFX an earlier chapter run made on another
   machine (sfx.py restore): the copy `sfx.py keep` stored on the Hub (size
   and sha256 checked), else rebuilt from its source sound — the library
   sound, or the saved ElevenLabs original — with the same cut and curved
   fades. Never a new ElevenLabs sound. A cue that cannot be rebuilt is
   named (fix_first, exit 3: nothing is sent, the stage is not failed).
0b. (4 Dec 2026) The craft gate: build/brief.json (tools/art_brief.py), build/sets.json (tools/set_design.py) and
   build/shots.json with a still of every shot in build/stills (tools/shot_check.py --stills: no empty frame, no
   overlapping, tiny or cut text) must be there and pass. Else fix_first (exit 3). Passed: the steps go to the video
   page's flow rail (log_step), and the build folder's JSON is packed with the source for the next round.
1. Collect every output of this round and check it exists here: the
   composition source (no node_modules, build or out), every shots-*.json,
   the mixer's cue list (work/sfx_cues.json), every processed SFX it points
   at (work/sfx/processed/), work/sfx/fill.json, and the stems when there
   are any. A missing one -> fix_first (exit 3): nothing uploaded, the stage
   NOT failed. The run makes what it names (e.g. `tools/sfx.py fill` for
   fill.json) and runs finish again; only a run that cannot make it fails the
   stage with that message. (4 Dec 2026: a build failed here for a missing
   fill.json, the run made it and handed off a minute later, but the card
   stayed "Build failed": a failed stage takes no finish_stage ok=true.)
2. Pack and upload each part (upload_url with episode_id, so the Hub files
   it under this card in Library › Files):
     <episode>-animation-r<round>.tar.gz  kind=animation_source  (source + shots + cues + processed SFX + fill.json:
                                                                  the one file Render unpacks)
     <episode>-shots-r<round>.tar.gz      kind=other
     <episode>-sfx-r<round>.tar.gz        kind=other   (cue list, processed SFX, fill.json)
     <episode>-stems-r<round>.tar.gz      kind=other   (only when there are stems)
     <episode>-handoff-r<round>.json      kind=other   (the manifest: every file, its size and sha256)
   then ONE note: `Animation source: <url> (round N[; SFX only: the picture
   is unchanged]) · shots: <url> · SFX: <url> · stems: <url> · manifest: <url>`.
   (log_asset takes only script, vo, music, render and thumbnail; these
   kinds are registered on the card by upload_url itself.)
3. Check they are on the Hub: each public URL answers with the same size,
   and the note is on the card (get_episode). Anything missing is uploaded
   (or the note added) once more and checked again.
4. Still missing -> finish_stage ok=false with a plain message
   ("Animation outputs did not reach the Hub: … Retry.") and (contract 19)
   a suggestion: {"action": "retry", "note": "Retry Animation: upload … again"},
   so the Hub's Retry or send back dialog opens ready to send. All there ->
   finish_stage ok=true with the stage note and the list of outputs.

Exit 0 = finished ok; 3 = fix first: nothing was sent, the stage is still the
run's (fix what "do" names, then run finish again); 4 = the stage was failed
(the message is printed).

    python3 tools/handoff.py resume --episode work/episode.json --run $RUN --note "<what was made>"

"Already built?": an earlier run of this stage (since the card came to it,
`stage_entered_at`, so also before a Retry) already uploaded this round's
Animation source -> every file is checked on the Hub, a reference build's
recipe is saved again for this run, then ONE finish_stage ok=true (exit 0).
Exit 5 = build as usual.
"""
import argparse
import datetime
import glob
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SKIP_DIRS = {"node_modules", "build", "out", ".cache", ".git", "dist"}


class Missing(Exception):
    pass


# ---------------------------------------------------------------- the Hub and R2 (injectable)

def hub(tool, args):
    p = subprocess.run([sys.executable, os.path.join(REPO, "bin", "hub"), tool, "-"], input=json.dumps(args),
                       capture_output=True, text=True, cwd=REPO, timeout=900)
    try:
        data = json.loads(p.stdout) if p.stdout.strip() else None
    except ValueError:
        data = None
    if p.returncode != 0:
        raise RuntimeError((data or {}).get("error") if isinstance(data, dict) else (p.stderr.strip()[-300:] or "bin/hub failed"))
    return data


def put(url, data, content_type):
    req = urllib.request.Request(url, data=data, method="PUT", headers={"Content-Type": content_type})
    with urllib.request.urlopen(req, timeout=600) as r:
        return r.status


def head(url):
    """-> the size the public URL answers with, or None when it is not there."""
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "caparison-hub-worker/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            n = r.headers.get("Content-Length")
            return int(n) if n is not None else -1
    except (urllib.error.URLError, OSError, ValueError):
        return None


# ---------------------------------------------------------------- collect and pack

def _base(files):
    """The paths inside a tar: relative to the repo (work/…), as Render unpacks them."""
    absf = [os.path.abspath(f) for f in files]
    if all(f.startswith(REPO + os.sep) for f in absf):
        return REPO
    return os.path.commonpath([os.path.dirname(f) for f in absf]) if absf else REPO


def _rel(p, base=REPO):
    return os.path.relpath(os.path.abspath(p), base)


def walk(root):
    out = []
    for d, dirs, files in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
        out += [os.path.join(d, f) for f in sorted(files) if not f.endswith(".tar.gz")]
    return out


def collect(source=None, shots=(), sfx_cues=None, sfx_dir=None, stems=None, legacy=False):
    """-> {part: [files]}. Raises Missing with every output that is not here."""
    problems, parts = [], {}
    if not source or not os.path.isdir(source) or not walk(source):
        problems.append(f"the composition source ({source or 'not given'})")
    else:
        parts["source"] = walk(source)
    shot_files = sorted({f for pat in shots for f in glob.glob(pat)})
    if not shot_files and not legacy:
        problems.append("the shots files (shots-*.json)")
    for f in shot_files:
        try:
            with open(f) as fh:
                json.load(fh)
        except (OSError, ValueError):
            problems.append(f"{os.path.basename(f)} (not readable JSON)")
    parts["shots"] = shot_files
    sfx = []
    if sfx_cues:
        if not os.path.exists(sfx_cues):
            problems.append(f"the SFX cue list ({os.path.basename(sfx_cues)})")
        else:
            sfx.append(sfx_cues)
            with open(sfx_cues) as fh:
                cues = json.load(fh)
            for c in cues:
                f = c.get("file")
                if not f or not os.path.exists(os.path.join(REPO, f) if not os.path.isabs(f) else f):
                    problems.append(f"the processed SFX for \"{c.get('cue') or c.get('name')}\" ({f})")
                else:
                    sfx.append(f if os.path.isabs(f) else os.path.join(REPO, f))
            fill = os.path.join(sfx_dir or os.path.dirname(sfx_cues), "fill.json")
            if cues and not os.path.exists(fill):
                problems.append(f"the SFX report ({os.path.basename(fill)})")
            elif os.path.exists(fill):
                sfx.append(fill)
    parts["sfx"] = sorted(set(sfx))
    if stems and os.path.isdir(stems) and walk(stems):
        parts["stems"] = walk(stems)
    if problems:
        raise Missing("; ".join(problems))
    return parts


def tar_bytes(files, base=None):
    base = base or _base(files)
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        for f in files:
            t.add(f, arcname=_rel(f, base), recursive=False)
    return buf.getvalue()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def build(parts, slug, rnd):
    """-> [{name, part, kind, data, files}] in upload order (the source first)."""
    out = []
    src_files = parts["source"] + parts["shots"] + parts["sfx"]
    base = _base(src_files + parts.get("stems", []))
    out.append({"part": "source", "name": f"{slug}-animation-r{rnd}.tar.gz", "kind": "animation_source",
                "data": tar_bytes(src_files, base), "files": src_files})
    for part in ("shots", "sfx", "stems"):
        if parts.get(part):
            out.append({"part": part, "name": f"{slug}-{part}-r{rnd}.tar.gz", "kind": "other",
                        "data": tar_bytes(parts[part], base), "files": parts[part]})
    manifest = {"schema": "ytch.handoff/1", "round": rnd, "artifacts": [
        {"part": a["part"], "name": a["name"], "bytes": len(a["data"]), "sha256": sha(a["data"]),
         "files": [{"path": _rel(f, base), "bytes": os.path.getsize(f)} for f in a["files"]]} for a in out]}
    out.append({"part": "manifest", "name": f"{slug}-handoff-r{rnd}.json", "kind": "other",
                "data": json.dumps(manifest, indent=1).encode(), "files": []})
    return out


# ---------------------------------------------------------------- the craft gate (4 Dec 2026)

def build_dir_of(source, build=None):
    """The build folder next to the source (work/<ep>/kit -> work/<ep>/build), or the one given."""
    if build:
        return build
    return os.path.join(os.path.dirname(os.path.abspath(source).rstrip(os.sep)), "build") if source else None


def craft_gate(build):
    """Set design, the art brief, the shot check (with the stills: empty frames, text) must have run before a hand-off.
    -> {"ok", "problems", "summary"}. A Bezos video went out with no brief, no sets and no stills review: dark, empty
    frames. Every one of these is the run's own work, so a problem is fix_first (exit 3), never a failed stage."""
    import art_brief, set_design, shot_check
    probs, summary = [], {}

    def load(name):
        path = os.path.join(build, name) if build else None
        if not path or not os.path.isfile(path):
            probs.append(f"{name} is missing in {build or 'the build folder'}")
            return None
        try:
            with open(path) as fh:
                return json.load(fh)
        except ValueError:
            probs.append(f"{name} is not readable JSON")
            return None
    brief, sets, shots = load("brief.json"), load("sets.json"), load("shots.json")
    if brief is not None:
        r = art_brief.check(brief)
        probs += [f"brief: {x}" for x in r.get("problems") or []]
    if sets is not None:
        r = set_design.check(sets)
        probs += [f"set design: {x}" for x in r.get("problems") or []]
        summary["sets"] = len(sets.get("sets") or [])
    if shots is not None:
        stills = os.path.join(build, str(shots.get("stills_dir") or "stills"))
        if not os.path.isdir(stills) or not any(f.lower().endswith((".png", ".jpg", ".jpeg")) for f in os.listdir(stills)):
            probs.append(f"no stills in {stills}: shoot one still of every shot (tools/stills_review.py shoot) and look at them")
            r = shot_check.check(shots)
        else:
            r = shot_check.check(shots, stills)
            summary["stills"] = len([f for f in os.listdir(stills) if f.lower().endswith((".png", ".jpg", ".jpeg"))])
        probs += [f"shots: {x}" for x in r.get("problems") or []]
        summary["shots"] = len(shots.get("shots") or [])
        summary["empty"] = sum(1 for x in r.get("problems") or [] if "the frame is empty" in x)
        summary["text"] = sum(1 for x in r.get("problems") or [] if "overlap" in x or "px tall" in x or "cut by the edge" in x)
    # 6 Dec 2026: the whole timeline, not one still per shot (the Bezos video's six empty stretches sat between them)
    scan = load("scan.json")
    if scan is not None:
        for st in scan.get("empty") or []:
            probs.append(f"scan: the frame is empty {st.get('start_s')}-{st.get('end_s')} s"
                         + (f" (shots {', '.join(st.get('shots') or [])})" if st.get("shots") else "")
                         + ": put the shot's subject on screen from its first frame to its last")
        # 13 Dec 2026: a person slid across the floor with their feet still (Horror sample 4)
        for st in scan.get("slides") or []:
            probs.append(f"scan: {st.get('who')} slides {st.get('by')} body heights with no walk {st.get('start_s')}-{st.get('end_s')} s"
                         + (f" (shots {', '.join(st.get('shots') or [])})" if st.get("shots") else "")
                         + ": move them with walk_to / run_to (or a pose or puppet move with x), never by moving the SpaceItem or div around them")
        summary["scan"] = "skipped" if scan.get("skipped") else len(scan.get("empty") or [])
        summary["slides"] = len(scan.get("slides") or [])
    return {"ok": not probs, "problems": probs, "summary": summary}


def build_files(build):
    """The build folder's JSON (brief, sets, shots, layouts): packed with the source, so a later round has them."""
    if not build or not os.path.isdir(build):
        return []
    return [os.path.join(build, f) for f in sorted(os.listdir(build)) if f.endswith(".json")]


# ---------------------------------------------------------------- the hand-off

def note_for(arts, rnd, sfx_only=False):
    by = {a["part"]: a["url"] for a in arts}
    tail = f"round {rnd}" + ("; SFX only: the picture is unchanged" if sfx_only else "")
    extra = " · ".join(f"{label}: {by[p]}" for p, label in (("shots", "shots"), ("sfx", "SFX"), ("stems", "stems"),
                                                              ("manifest", "manifest")) if p in by)
    return f"Animation source: {by['source']} ({tail})" + (f" · {extra}" if extra else "")


def episode_round(ep):
    r = (ep.get("review") or {}).get("newest_round")
    if r is None:
        r = (ep.get("card") or {}).get("review_round")
    return int(r or 0)


def upload(a, episode_id, hub_fn, put_fn):
    u = hub_fn("upload_url", {"file_name": a["name"], "episode_id": episode_id, "kind": a["kind"]})
    put_fn(u["signedUrl"], a["data"], u["contentType"])
    a.update(url=u["publicUrl"], key=u["key"])
    return a


def on_hub(arts, note, episode_id, hub_fn, head_fn):
    """-> (artifacts not there, note there?)"""
    gone = [a for a in arts if head_fn(a["url"]) not in (len(a["data"]), -1)]
    ep = hub_fn("get_episode", {"episode_id": episode_id}) or {}
    ep = ep.get("result", ep)
    noted = any((n.get("body") or "").strip() == note for n in ep.get("notes") or [])
    return gone, noted


def restore_sfx(sfx_cues, episode, sfx_dir=None, restore_fn=None):
    """Before anything is checked: every processed SFX an earlier run made on another machine is brought back —
    the copy `sfx.py keep` stored on the Hub, else rebuilt from its source sound (never a new ElevenLabs sound).
    -> (summary dict, [plain failures naming each cue])."""
    if not sfx_cues or not os.path.exists(sfx_cues):
        return {}, []
    sys.path.insert(0, HERE)
    import sfx
    with open(sfx_cues) as fh:
        cues = json.load(fh)
    res = (restore_fn or (lambda cs, ep, d: sfx.restore(cs, ep, d, lookup_fn=sfx.find_source)))(cues, episode, sfx_dir)
    return res, res.get("failed", [])


def finish(episode, run_id, note, source=None, shots=(), sfx_cues=None, sfx_dir=None, stems=None,
           sfx_only=False, legacy=False, hub_fn=None, put_fn=None, head_fn=None, restore_fn=None, build_dir=None, craft=True):
    """The whole hand-off. -> {"ok", "message", "note", "artifacts"}; always ends with ONE finish_stage."""
    hub_fn, put_fn, head_fn = hub_fn or hub, put_fn or put, head_fn or head
    card = episode.get("card") or {}
    eid = card.get("id") or episode.get("episode_id")
    rnd = episode_round(episode)
    slug = re.sub(r"[^a-z0-9]+", "-", (card.get("title") or eid or "episode").lower()).strip("-")[:50] or "episode"

    def fail(msg, fix):
        # Contract 19: every failure carries a suggestion (a retry of Animation
        # here) whose note says exactly what the next run must redo.
        suggestion = {"action": "retry", "note": fix[:4000]}
        hub_fn("finish_stage", {"episode_id": eid, "run_id": run_id, "ok": False, "note": msg,
                                "suggestion": suggestion})
        return {"ok": False, "message": msg, "suggestion": suggestion}

    def fix_first(msg, do, fail_note):
        return {"ok": False, "fix_first": True, "message": msg,
                "do": do + " If this run cannot make it, fail the stage with this message (bin/hub finish_stage "
                      "ok=false note=\"" + fail_note + "\" with a retry suggestion that names it)."}

    # Look: 2.5D Depth (contract 29): a channel with the switch ON hands off only a source built on the depth stage
    # (OFF, or an SFX-only round: nothing is checked, nothing changes)
    if source and not sfx_only and os.path.isdir(source):
        import depth_look
        g = depth_look.gate(source, episode, fix_flag=True)
        if not g["ok"]:
            # 3 Dec 2026: a check the run can fix right now never fails the stage (a card showed "Build failed" after the
            # run had fixed it and handed off). Nothing is sent to the Hub: fix it, then run finish again (exit 3).
            return {"ok": False, "fix_first": True,
                    "message": "Not handed off yet: the source is not built in the channel's Look: 2.5D Depth: " + " ".join(g["problems"]),
                    "do": "Build every scene on <DepthSpace> (or <DepthStage>), light the people with <LitFigure>, finish "
                          "with <DepthFinish> and write src/depth-look.ts (tools/depth_look.py look work/episode.json "
                          "--project <dir>), then run handoff.py finish again. If this run cannot fix it, fail the stage "
                          "with this message (bin/hub finish_stage ok=false, with a retry suggestion)."}

    # Look: 3D: a channel (or this video's own look) with Space = 3D hands off only a video whose every scene is 3D and
    # whose world is not an earlier video's (space_3d.py; a feedback round is the same video, so it is not compared with itself)
    space_sig = None
    if source and not sfx_only and os.path.isdir(source):
        import space_3d
        channel = (episode.get("channel") or {}).get("id") or card.get("channel_id")
        if space_3d.is_on(channel, episode, hub_fn):
            b = build_dir_of(source, build_dir) or os.path.join(source, "build")
            world, stills = os.path.join(b, "world.json"), os.path.join(b, "stills")
            g = space_3d.full_check(source, world, stills, channel, episode_id=eid, hub_fn=hub_fn, lens=rnd == 0)
            if not g["ok"]:
                return {"ok": False, "fix_first": True, "message": "Not handed off yet (Look: 3D): " + " ".join(g["problems"]),
                        "do": "CLAUDE.md › Look: 3D: every shot in <Space3D>, this video's own place, people and light in "
                              "src/this-video/ and build/world.json; shoot the stills again, then run handoff.py finish again. If this "
                              "run cannot fix it, fail the stage with this message (bin/hub finish_stage ok=false, with a retry suggestion)."}
            space_sig = (channel, space_3d.sign(source, space_3d._json(world), space_3d.stills_in(stills)))

    # 4 Dec 2026: set design, the brief and the shot check (stills, empty frames, text) before every hand-off that
    # draws pictures (an SFX-only round and a legacy card without a plan are left out)
    bdir = build_dir_of(source, build_dir)
    if craft and source and not sfx_only and not legacy:
        g = craft_gate(bdir)
        if not g["ok"]:
            return {"ok": False, "fix_first": True,
                    "message": "Not handed off yet: " + "; ".join(g["problems"][:12]),
                    "do": "Do the set design (build/sets.json: tools/set_design.py check), the art brief (build/brief.json: "
                          "tools/art_brief.py check), shoot a still of every shot into build/stills and write build/shots.json "
                          "(tools/shot_check.py build/shots.json --stills build/stills: no empty frame, no overlapping or tiny "
                          "text), scan the whole timeline (tools/stills_review.py scan … --build build: no empty stretch), "
                          "fix what they name, then run handoff.py finish again. If this run cannot, fail the stage "
                          "with this message (bin/hub finish_stage ok=false, with a retry suggestion)."}
        sm = g["summary"]
        for step, details in (("set_design", {"sets": sm.get("sets")}), ("shot_check", {"shots": sm.get("shots"), "ok": True}),
                              ("stills_review", {"stills": sm.get("stills")}), ("empty_frames", {"ok": True}), ("text_check", {"ok": True})):
            try:
                hub_fn("log_step", {"episode_id": card.get("id") or episode.get("episode_id"), "step": step, "details": details})
            except Exception:  # noqa: BLE001 - the flow rail's lines never stop a hand-off
                pass

    # 4 Dec 2026: an output this run can make now never fails the stage (a card showed "Build failed" for a
    # missing fill.json after the run had made it and handed off: a failed stage takes no finish_stage ok=true).
    # Nothing is sent to the Hub: make it, then run finish again (exit 3).
    restored, failed = restore_sfx(sfx_cues, episode, sfx_dir, restore_fn)
    if failed:
        return fix_first("Not handed off yet: these sound effects could not be restored from the Hub or rebuilt "
                         "from their source sounds: " + "; ".join(failed) + ".",
                         "Make these sound effects again now (tools/sfx.py fill for those cues), then run "
                         "handoff.py finish again.",
                         "Animation outputs missing before the upload: " + "; ".join(failed)
                         + ". The stage did not finish; redo that cue's sound in Animation, then Retry.")
    try:
        parts = collect(source, shots, sfx_cues, sfx_dir, stems, legacy)
        parts["shots"] = sorted(set(parts["shots"]) | set(build_files(bdir) if not sfx_only else []))
    except Missing as e:
        return fix_first(f"Not handed off yet: missing before the upload: {e}.",
                         "Make what is missing now (the SFX report fill.json: tools/sfx.py fill; the cue list or a "
                         "processed SFX: tools/sfx.py fill for that cue; shots-*.json or the source: write them), "
                         "then run handoff.py finish again.",
                         f"Animation outputs missing before the upload: {e}. The stage did not finish; Retry redoes it.")
    arts = build(parts, slug, rnd)
    problems = []
    for a in arts:
        try:
            upload(a, eid, hub_fn, put_fn)
        except (RuntimeError, urllib.error.URLError, OSError) as e:
            a["url"] = a.get("url") or ""
            problems.append(f"{a['name']}: {e}")
    if any(not a.get("url") for a in arts):
        for a in [a for a in arts if not a.get("url")]:          # once more
            try:
                upload(a, eid, hub_fn, put_fn)
            except (RuntimeError, urllib.error.URLError, OSError) as e:
                problems.append(f"{a['name']} again: {e}")
        if any(not a.get("url") for a in arts):
            names = ", ".join(a["name"] for a in arts if not a.get("url"))
            return fail("Animation outputs did not reach the Hub: could not upload " + names
                        + ". The stage did not finish; Retry uploads them again.",
                        f"Retry Animation: upload {names} again (the upload failed twice); "
                        "the shots are already made, so only the hand-off runs again.")
    body = note_for(arts, rnd, sfx_only)
    hub_fn("add_note", {"episode_id": eid, "body": body})
    gone, noted = on_hub(arts, body, eid, hub_fn, head_fn)
    if gone or not noted:                                        # upload again what is not there, once
        for a in gone:
            try:
                upload(a, eid, hub_fn, put_fn)
            except (RuntimeError, urllib.error.URLError, OSError):
                pass
        if gone:
            body = note_for(arts, rnd, sfx_only)                 # new keys: a new note that points at them
        hub_fn("add_note", {"episode_id": eid, "body": body})
        gone, noted = on_hub(arts, body, eid, hub_fn, head_fn)
    if gone or not noted:
        what = [a["name"] for a in gone] + ([] if noted else ["the Animation source note"])
        return fail("Animation outputs did not reach the Hub: " + ", ".join(what)
                    + " missing after two tries. The stage did not finish; Retry uploads them again.",
                    "Retry Animation: upload " + ", ".join(what) + " again (missing on the Hub after "
                    "two tries); the shots are already made, so only the hand-off runs again.")
    listed = ", ".join(f"{p} ({len(next(a for a in arts if a['part'] == p)['files'])} files)"
                       for p in ("source", "shots", "sfx", "stems") if any(a["part"] == p for a in arts))
    final = f"{note} Outputs on the Hub (round {rnd}): {listed}."
    back = len(restored.get("restored", [])) + len(restored.get("rebuilt", []))
    if back:
        final += (f" SFX from earlier runs: {len(restored.get('restored', []))} restored from the Hub, "
                  f"{len(restored.get('rebuilt', []))} rebuilt from their source sounds.")
    hub_fn("finish_stage", {"episode_id": eid, "run_id": run_id, "ok": True, "note": final[:2000]})
    if space_sig:                       # the next videos make another world than this one
        space_3d.keep(space_sig[0], card.get("title"), space_sig[1], episode_id=eid, hub_fn=hub_fn)
    return {"ok": True, "message": final, "note": body,
            "artifacts": [{k: a[k] for k in ("part", "name", "url")} | {"bytes": len(a["data"])} for a in arts]}


SOURCE_NOTE = re.compile(r"^Animation source: (\S+) \(round (\d+)[^)]*\)(.*)$", re.S)


def _when(v):
    try:
        return datetime.datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def finished_source(episode):
    """The Animation source note this stage already made: of this card's round and written after the card came to
    this stage (stage_entered_at; before Hub 054, stage_changed_at), so a stage that failed only at the hand-off (or
    whose run stopped after the upload) is not built again, also after a Retry. -> {"note", "urls"} or None."""
    card = episode.get("card") or {}
    # stage_entered_at (Hub 054): when the card came to this stage; stage_changed_at also moves with the claim of
    # every run (and with a Retry), so with only that an upload of an earlier run is never found again
    began = _when(card.get("stage_entered_at") or episode.get("stage_entered_at")
                  or card.get("stage_changed_at") or episode.get("stage_changed_at"))
    rnd = episode_round(episode)
    best = None
    for n in episode.get("notes") or []:
        body = (n.get("body") or "").strip()
        m = SOURCE_NOTE.match(body)
        if not m or int(m.group(2)) != rnd or "SFX only" in body:
            continue
        at = _when(n.get("created_at"))
        if began is None or at is None or at <= began:
            continue
        if best is None or at > best[0]:
            urls = [m.group(1)] + re.findall(r"https?://\S+", m.group(3))
            best = (at, {"note": body, "urls": urls})
    return best[1] if best else None


def resume(episode, run_id, note, hub_fn=None, head_fn=None):
    """Finish a stage whose outputs are already on the Hub (finished_source): every file answers, then ONE
    finish_stage ok=true. -> {"ok", "message"}; {"ok": False, "resumable": False} = build it as usual."""
    hub_fn, head_fn = hub_fn or hub, head_fn or head
    card = episode.get("card") or {}
    eid = card.get("id") or episode.get("episode_id")
    done = finished_source(episode)
    if not done:
        return {"ok": False, "resumable": False, "message": "No Animation source of this round was uploaded after "
                "the stage began: build it as usual."}
    gone = [u for u in done["urls"] if head_fn(u) in (None, 0)]
    if gone:
        return {"ok": False, "resumable": False, "message": "The earlier Animation source is not all on the Hub ("
                + ", ".join(gone) + "): build it as usual."}
    # A reference build: finish_stage wants the recipe saved since this run's claim. It is the one the earlier run
    # saved and built the uploaded source from, so it is saved again as it is.
    if card.get("mode") == "reference" and card.get("stage") == "build" and card.get("sample_state") != "pending":
        recipe = card.get("recipe")
        if not isinstance(recipe, dict) or not recipe.get("shots"):
            return {"ok": False, "resumable": False, "message": "The card has no saved recipe: build it as usual."}
        try:
            hub_fn("save_recipe", {"episode_id": eid, "recipe": recipe})
        except RuntimeError as e:
            return {"ok": False, "resumable": False, "message": f"The recipe could not be saved again ({e}): build it as usual."}
    final = (f"{note} The outputs were already uploaded by the earlier run (round {episode_round(episode)}, "
             f"{len(done['urls'])} files checked on the Hub); only the hand-off finished now.")
    hub_fn("finish_stage", {"episode_id": eid, "run_id": run_id, "ok": True, "note": final[:2000]})
    return {"ok": True, "resumable": True, "message": final}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("finish")
    f.add_argument("--episode", required=True)
    f.add_argument("--run", required=True)
    f.add_argument("--note", required=True, help="the stage note (what was made)")
    f.add_argument("--source", required=True)
    f.add_argument("--shots", action="append", default=[], help="a path or glob; repeat for more")
    f.add_argument("--sfx-cues", default=os.path.join(REPO, "work", "sfx_cues.json"))
    f.add_argument("--sfx-dir", default=os.path.join(REPO, "work", "sfx"))
    f.add_argument("--stems")
    f.add_argument("--sfx-only", action="store_true")
    f.add_argument("--legacy", action="store_true", help="a card with no final plan (no shots files)")
    f.add_argument("--build", help="the build folder (brief.json, sets.json, shots.json, stills/); default: next to --source")
    r = sub.add_parser("resume", help="finish a stage whose outputs an earlier run of it already uploaded")
    r.add_argument("--episode", required=True)
    r.add_argument("--run", required=True)
    r.add_argument("--note", default="Animation done.")
    a = ap.parse_args(argv)
    if a.cmd == "resume":
        with open(a.episode) as fh:
            ep = json.load(fh)
        res = resume(ep.get("result", ep), a.run, a.note)
        print(json.dumps(res, indent=1, ensure_ascii=False))
        return 0 if res["ok"] else 5
    with open(a.episode) as fh:
        ep = json.load(fh)
    ep = ep.get("result", ep)
    res = finish(ep, a.run, a.note, a.source, a.shots, a.sfx_cues, a.sfx_dir, a.stems, a.sfx_only, a.legacy, build_dir=a.build)
    print(json.dumps(res, indent=1, ensure_ascii=False))
    return 0 if res["ok"] else 3 if res.get("fix_first") else 4


if __name__ == "__main__":
    sys.exit(main())
