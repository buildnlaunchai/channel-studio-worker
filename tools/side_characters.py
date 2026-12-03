#!/usr/bin/env python3
"""4 Dec 2026 (Snowy Studio): a video's SIDE characters as character packs, with the workspace's own OpenAI key.

When the channel's Guide › People › "New side characters with OpenAI" is on (bin/hub openai_status channel_id
episode_id → side_characters: "openai", side_characters_left), a person the story needs that the cast and the
Repertory cannot play is made as a character pack, rigged, and used in THIS video like a cast member:

  1. the model sheet (a turnaround and five faces) from their name and look, in the channel's style;
  2. parts sheet A, with the model sheet attached;
  3. parts sheet B (the back view, the profile, more hands, a seated thigh), with both attached;
  4. tools/character_build.py builds the rig from A and B (the same builder as Studio › Characters);
  5. its files go up to the Hub (upload_url kind=character), and the person joins work/<ep>/characters.json as a cast
     member for this video (key side_<name>; `"side": true` in the plan's people list), so the planner, the renderer
     and lip sync treat them like any rig.

Every picture goes through bin/hub side_character_image (the Hub checks the switch, the per-video cap and the monthly
cap, logs the cost, and never shows the key). Anything refused or failed: that person is drawn in code (rule d), the
reason is printed, and the video never stops for it.

  python3 tools/side_characters.py make work/<ep>/side.json --channel <id> --episode <id> \\
      --cast work/<ep>/characters.json [--style "the Guide's look in one line"] [--public kits/<kit>/public]

side.json: [{"name": "Dr. Lee", "role": "the doctor", "look": "a woman in her 50s, short grey hair, white coat"}]
Prints {made: [{name, key, library}], drawn_in_code: [{name, reason}]}.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import character_build as cb  # noqa: E402
import characters as chars  # noqa: E402
import parts_sheet as ps  # noqa: E402

KEY_PREFIX = "side-"
SHEET_A_NOTE = "\n\nThe attached picture is this character's model sheet: draw every part exactly as on it."


class SideError(Exception):
    pass


def hub(cmd, args):
    return cb.hub(cmd, args)


def side_key(name):
    """A side character's cast key: side-<name> (a–z, 0–9, dashes, at most 40)."""
    k = re.sub(r"[^a-z0-9]+", "-", str(name or "").lower()).strip("-")[:34].strip("-")
    return KEY_PREFIX + (k or "person")


def prompts(name, look, style=None):
    """The pack's three prompts for one person (the same words Studio › Characters uses)."""
    look = (look or "").strip() or None                      # none: the prompts' own default look
    return {"model": ps.model_prompt(name, look, style), "sheet": ps.prompt(name, look, style) + SHEET_A_NOTE,
            "extras": ps.extras_prompt(name)}


def _download(url, path):
    r = subprocess.run(["curl", "-sfL", "--max-time", "180", "-o", path, url], capture_output=True, text=True)
    if r.returncode != 0:
        raise SideError(f"could not download {os.path.basename(path)}")
    return path


def picture(channel_id, episode_id, role, step, prompt, references=(), hub_fn=None):
    """One pack picture through the Hub -> its https URL, or SideError with the Hub's reason (draw in code)."""
    hub_fn = hub_fn or hub
    try:
        ans = hub_fn("side_character_image", {"channel_id": channel_id, "episode_id": episode_id, "role": role, "step": step,
                                              "prompt": prompt, "references": list(references)})
    except Exception as e:                                    # bin/hub raises with the Hub's words (reason_code inside)
        raise SideError(str(e)[:300])
    if not isinstance(ans, dict) or not str(ans.get("url", "")).startswith("https://"):
        raise SideError("the Hub answered without a picture")
    return ans["url"]


def make_one(person, channel_id, episode_id, out_root, style=None, hub_fn=None, log=print, download=_download, build=None):
    """One person -> the built library folder and its Hub rig {source, files_base, manifest_url}."""
    hub_fn = hub_fn or hub
    name = str(person.get("name") or "").strip()[:60]
    role = str(person.get("role") or name).strip()[:60]
    if not name:
        raise SideError("a side character needs a name")
    p = prompts(name, person.get("look"), style)
    model = picture(channel_id, episode_id, role, "model", p["model"], (), hub_fn)
    log(f"{name}: model sheet made")
    sheet = picture(channel_id, episode_id, role, "sheet", p["sheet"], (model,), hub_fn)
    log(f"{name}: parts sheet A made")
    extras = picture(channel_id, episode_id, role, "extras", p["extras"], (model, sheet), hub_fn)
    log(f"{name}: parts sheet B made")
    work = tempfile.mkdtemp(prefix="side-")
    a, b = download(sheet, os.path.join(work, "sheet-a.png")), download(extras, os.path.join(work, "sheet-b.png"))
    key = side_key(name)
    build_id = f"{KEY_PREFIX}{str(episode_id)[:8]}-{key[len(KEY_PREFIX):]}"[:60]
    builder = build or cb.from_sheet
    try:
        folder = builder(a, out_root, key, name, "openai", build_id, log=log, extras_path=b)
    except cb.BuildError as e:
        if "sheet B does not match" not in str(e.error):
            raise SideError(f"the rig could not be built: {e.error}")
        log(f"{name}: sheet B did not match sheet A; built from sheet A alone")
        folder = builder(a, out_root, key, name, "openai", build_id, log=log)
    up = cb.upload_folder(folder, build_id, channel_id, hub_fn)
    return folder, {"source": "openai", "files_base": up["files_base"], "manifest_url": up["manifest_url"]}, key


def add_to_cast(cast_path, folder, rig, key, name, role, built_root=None, public=None):
    """The built person joins this video's cast (characters.json) like a cast member; also copied where the video
    reads built characters (public/built/<lib>/)."""
    with open(os.path.join(folder, "parts.json"), encoding="utf-8") as fh:
        m = json.load(fh)
    lib = m["library"]
    (cid, _), = m["parts"]["character"].items()
    root = os.path.join(built_root or chars.BUILT_ROOT, lib)
    if os.path.abspath(root) != os.path.abspath(folder):
        if os.path.isdir(root):
            shutil.rmtree(root)
        shutil.copytree(folder, root)
    if public:
        dest = os.path.join(public, "built", lib)
        if os.path.isdir(dest):
            shutil.rmtree(dest)
        shutil.copytree(root, dest, ignore=shutil.ignore_patterns("source"))
    with open(cast_path, encoding="utf-8") as fh:
        cast = json.load(fh)
    raw = {"key": key, "name": name, "role": role, "library": lib, "parts": {"character": cid, "view": "three-quarter"}, "rig": rig}
    one = chars.load_cast({"channel_id": cast.get("channel_id"), "characters": [raw],
                           "built": {lib: {"manifest": m, "base": f"built/{lib}"}}}, built_root=built_root)
    entry = one["characters"][0]
    cast["characters"] = [c for c in cast.get("characters", []) if c.get("key") != key] + [entry]
    for c in one.get("credits", []):
        if c not in cast.setdefault("credits", []):
            cast["credits"].append(c)
    cast.setdefault("built", {})[lib] = one.get("built", {}).get(lib, {"manifest": m, "base": f"built/{lib}"})
    cast.setdefault("side", [])
    if key not in cast["side"]:
        cast["side"].append(key)
    with open(cast_path, "w", encoding="utf-8") as fh:
        json.dump(cast, fh, indent=1)
    return entry


def make(people, channel_id, episode_id, cast_path, style=None, public=None, built_root=None, hub_fn=None, log=print, **kw):
    """Every person in `people`, in order, while the Hub says there is room -> {made, drawn_in_code}."""
    hub_fn = hub_fn or hub
    status = hub_fn("openai_status", {"channel_id": channel_id, "episode_id": episode_id}) or {}
    made, drawn = [], []
    left = int(status.get("side_characters_left") or 0) if status.get("side_characters") == "openai" else 0
    why_not = None if left else ("this channel's side characters are drawn by Claude" if status.get("side_characters") != "openai"
                                 else "this video made its side characters already")
    out_root = tempfile.mkdtemp(prefix="side-built-")
    for person in people:
        name = str(person.get("name") or "").strip()
        if not left:
            drawn.append({"name": name, "reason": why_not or "no room left"})
            continue
        try:
            folder, rig, key = make_one(person, channel_id, episode_id, out_root, style, hub_fn, log, **kw)
            entry = add_to_cast(cast_path, folder, rig, key, name, str(person.get("role") or name), built_root, public)
            made.append({"name": name, "key": key, "library": entry["library"]})
            left -= 1
        except SideError as e:
            drawn.append({"name": name, "reason": str(e)})
            log(f"{name}: drawn in code ({e})")
    return {"made": made, "drawn_in_code": drawn}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    mk = sub.add_parser("make")
    mk.add_argument("people")
    mk.add_argument("--channel", required=True)
    mk.add_argument("--episode", required=True)
    mk.add_argument("--cast", required=True)
    mk.add_argument("--style")
    mk.add_argument("--public")
    pr = sub.add_parser("prompts")
    pr.add_argument("name")
    pr.add_argument("--look")
    pr.add_argument("--style")
    a = ap.parse_args(argv)
    if a.cmd == "prompts":
        print(json.dumps(prompts(a.name, a.look, a.style), indent=1))
        return 0
    with open(a.people, encoding="utf-8") as fh:
        people = json.load(fh)
    if not isinstance(people, list):
        print(json.dumps({"error": "people must be a list of {name, role, look}"}))
        return 2
    res = make(people, a.channel, a.episode, a.cast, a.style, a.public, log=lambda m: print(m, file=sys.stderr))
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
