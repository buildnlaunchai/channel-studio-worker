#!/usr/bin/env python3
"""A channel's look pack (Snowy Studio, Hub 033): the Remotion code of its look, kept between runs.

Every run starts in a fresh copy of this repo, so without a pack each sample, reference video and video drew the
channel's whole look again (theme, characters, sets, components: most of a sample's time). A pack is that kit
folder as a .tar.gz in the Hub (upload_url kind=asset_cache, look_pack_put); the next run takes it with `pull`,
changes only what the Guide changed, and saves it back with `push`.

    python3 tools/look_pack.py hash <guide.json>
    python3 tools/look_pack.py pull <channel_id> --kit <dir> --guide <guide.json> [--json <status.json>]
    python3 tools/look_pack.py push <channel_id> --kit <dir> --guide <guide.json> --made-by sample|reference|video|warmup
                                    [--guide-version N]

<guide.json> is any file that holds the Guide: a sample's claim.json (snapshot), get_guide's answer, get_episode's
answer of a reference video, or a Guide body ({"sections": [...]}).

hash — the look's sha256 (`look_hash`) and one hash per part (`parts`: style, cast, mode): the Guide's Style section,
  each cast member's Look, and who draws the characters. Voices, rules, pacing and references are not the look.
pull — status (printed, and in --json): `same_look` (the pack of this exact look: use it as it is), `changed` (this
  channel's newest pack; `changed` lists the parts that differ: change only those), `starter` (a Quick Start channel's
  style pack; the style's current look when `changed` is empty, else change the parts listed) or `none` (no pack: build the look). The pack is unpacked into --kit (files
  already there are replaced) with LOOKPACK.json saying where it came from. Exit 0 always: a missing pack never
  stops the work.
push — packs --kit (code, small pictures and fonts; never node_modules, renders, audio, video or src/this-video/,
  where one video's own scenes live), uploads it and
  keeps it with look_pack_put. Exit 0 always; a failed upload is a warning (the next run builds the look again).

Python 3 standard library only.
"""
import argparse
import hashlib
import io
import json
import os
import re
import sys
import tarfile
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

SKIP_DIRS = {"this-video", "node_modules", "out", "build", "dist", ".remotion", "work", ".git", "__pycache__", ".cache", "review"}
KEEP_EXT = {".ts", ".tsx", ".js", ".mjs", ".cjs", ".jsx", ".json", ".md", ".svg", ".css", ".png", ".jpg", ".jpeg",
            ".webp", ".gif", ".woff", ".woff2", ".ttf", ".otf", ".txt", ".yml", ".yaml", ".lottie"}
MAX_FILE = 5 * 1024 * 1024
MAX_TOTAL = 40 * 1024 * 1024
MAX_FILES = 3000


def _canon(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _sha(x):
    return hashlib.sha256(_canon(x).encode("utf-8")).hexdigest()


def _find_sections(obj, depth=0):
    """The Guide's sections list, wherever it sits in the file."""
    if depth > 6:
        return None
    if isinstance(obj, dict):
        if isinstance(obj.get("sections"), list):
            return obj["sections"]
        for v in obj.values():
            r = _find_sections(v, depth + 1)
            if r is not None:
                return r
    return None


def _find_snapshot(obj, depth=0):
    """A Guide snapshot ({style: {...}, cast: [...]}) wherever it sits."""
    if depth > 6 or not isinstance(obj, dict):
        return None
    if isinstance(obj.get("style"), dict) and ("cast" in obj or "basics" in obj):
        return obj
    for v in obj.values():
        r = _find_snapshot(v, depth + 1)
        if r is not None:
            return r
    return None


def _depth_of(obj, depth=0):
    """The 2.5D Depth switch wherever the file holds it (channel.look_depth, a claim's look.depth); None = not said."""
    if depth > 6 or not isinstance(obj, dict):
        return None
    if isinstance(obj.get("look_depth"), bool):
        return obj["look_depth"]
    if isinstance(obj.get("look"), dict) and isinstance(obj["look"].get("depth"), (bool, dict)):
        d = obj["look"]["depth"]
        return bool(d.get("on", d.get("enabled", True))) if isinstance(d, dict) else d
    for v in obj.values():
        r = _depth_of(v, depth + 1)
        if r is not None:
            return r
    return None


def look_of(guide, mode=None):
    """{style, cast, mode}: the parts of the Guide that decide how the video looks (mode also carries 2.5D Depth)."""
    style, cast = {}, []
    snap = _find_snapshot(guide)
    if snap is not None:
        style = snap.get("style") or {}
        cast = snap.get("cast") or []
    else:
        for s in _find_sections(guide) or []:
            if not isinstance(s, dict):
                continue
            if s.get("kind") == "style" and isinstance(s.get("data"), dict):
                style = s["data"]
            if s.get("kind") == "cast":
                d = s.get("data")
                cast = (d.get("items") or d.get("cast") or []) if isinstance(d, dict) else (d or [])
    style = {k: v for k, v in style.items() if not re.search(r"subtitle|caption|voice", str(k), re.I)}
    looks = []
    for c in cast if isinstance(cast, list) else []:
        if isinstance(c, dict) and (c.get("key") or c.get("name")):
            looks.append({"key": c.get("key") or c.get("name"), "look": c.get("look") or c.get("appearance") or "",
                          "character": (c.get("character") or {}).get("id") if isinstance(c.get("character"), dict) else c.get("character_id")})
    looks.sort(key=lambda x: str(x["key"]))
    try:
        import depth_look  # the worker's own reader of the switch
        depth = depth_look.look_of(guide) or bool(_depth_of(guide))
    except Exception:  # noqa: BLE001
        depth = bool(_depth_of(guide))
    return {"style": style, "cast": looks, "mode": (mode or "") + ("+depth" if depth else "")}


def hash_look(guide, mode=None):
    look = look_of(guide, mode)
    parts = {k: _sha(v) for k, v in look.items()}
    return {"look_hash": _sha(parts), "parts": parts}


def _mode_for(channel_id, hub_fn):
    """Who draws the characters and the channel's Look options (Hub 034): both change how the video looks."""
    try:
        hw = hub_fn("has_work", {}) or {}
        ids = hw.get("claude_draws_characters") or []
        mode = "claude" if str(channel_id) in {str(i) for i in ids} else "mine"
        opts = (hw.get("look_options") or {}).get(str(channel_id))
        if isinstance(opts, dict):
            mode += "|" + ",".join(f"{k}={opts[k]}" for k in ("texture", "camera", "movement") if opts.get(k)) \
                + "|" + "+".join(sorted(opts.get("extras") or [])) + ("|space=3d" if opts.get("space") == "3d" else "")
        return mode
    except Exception:  # noqa: BLE001
        return ""


def hub(tool, args):
    import sfx
    return sfx.hub(tool, args, env={"HUB_RETRIES": "2", "HUB_TIMEOUT_S": "90"})


# ------------------------------------------------------------------------------------------------- pack / unpack
def pack(kit, out):
    files, total, skipped = [], 0, []
    for root, dirs, names in os.walk(kit):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
        for n in sorted(names):
            p = os.path.join(root, n)
            rel = os.path.relpath(p, kit)
            if os.path.islink(p) or not os.path.isfile(p) or n == "LOOKPACK.json":
                continue
            if os.path.splitext(n)[1].lower() not in KEEP_EXT:
                continue
            size = os.path.getsize(p)
            if size > MAX_FILE or total + size > MAX_TOTAL or len(files) >= MAX_FILES:
                skipped.append(rel)
                continue
            files.append(rel)
            total += size
    with tarfile.open(out, "w:gz") as tar:
        for rel in files:
            info = tar.gettarinfo(os.path.join(kit, rel), arcname=rel)
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            info.mtime = 0
            with open(os.path.join(kit, rel), "rb") as f:
                tar.addfile(info, f)
    return {"files": len(files), "bytes": total, "skipped": skipped[:50]}


def unpack(tgz, kit):
    """Regular files only, inside kit (no absolute paths, no .., no links)."""
    os.makedirs(kit, exist_ok=True)
    root = os.path.realpath(kit)
    n = 0
    with tarfile.open(tgz, "r:gz") as tar:
        for m in tar.getmembers():
            name = m.name.replace("\\", "/")
            if not m.isfile() or name.startswith("/") or ".." in name.split("/") or m.size > MAX_FILE:
                continue
            dest = os.path.realpath(os.path.join(root, name))
            if not dest.startswith(root + os.sep):
                continue
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            src = tar.extractfile(m)
            if src is None:
                continue
            with open(dest, "wb") as f:
                f.write(src.read())
            n += 1
            if n >= MAX_FILES:
                break
    return n


def download(url, path):
    # 5 Dec 2026: a browser-like User-Agent, retries, curl last (Cloudflare refuses urllib's own with 403)
    from fetch_url import download_to
    return download_to(url, path, timeout=300)


def put_file(url, path, content_type):
    with open(path, "rb") as f:
        req = urllib.request.Request(url, data=f.read(), method="PUT", headers={"Content-Type": content_type})
    with urllib.request.urlopen(req, timeout=600):
        pass


# ------------------------------------------------------------------------------------------------------ pull / push
def choose(answer, look):
    """(status, pack, changed parts) from look_pack_get's answer."""
    packs = [p for p in (answer or {}).get("packs") or [] if isinstance(p, dict) and p.get("url")]
    for p in packs:
        if p.get("look_hash") == look["look_hash"]:
            return "same_look", p, []
    st = (answer or {}).get("starter")
    if isinstance(st, dict) and st.get("url") and st.get("look_hash") == look["look_hash"]:
        return "starter", st, []
    def diff(p):
        theirs = ((p.get("meta") or {}).get("parts") or {})
        return [k for k, v in look["parts"].items() if theirs.get(k) != v] or list(look["parts"])
    if packs:
        return "changed", packs[0], diff(packs[0])
    if isinstance(st, dict) and st.get("url"):
        return "starter", st, diff(st)
    return "none", None, list(look["parts"])


NOTES = {
    "same_look": "A pack of this exact look: use its theme, characters, sets and components as they are; write only this video's scenes.",
    "changed": "This channel's last pack, made for an earlier look: keep what still fits and change only the parts listed in 'changed' (style = theme, palette, fonts, line, texture, sets; cast = the characters whose Look changed; mode = who draws the characters).",
    "starter": "The pack of this channel's Quick Start style: use it as the look, and change only the parts listed in 'changed'.",
    "none": "No pack yet: build the look (theme, characters, sets, components) in the kit, then push it.",
}


def pull(channel_id, kit, guide, hub_fn=None, download_fn=None):
    hub_fn, download_fn = hub_fn or hub, download_fn or download
    t0 = time.monotonic()
    look = hash_look(guide, _mode_for(channel_id, hub_fn))
    try:
        answer = hub_fn("look_pack_get", {"channel_id": channel_id}) or {}
    except Exception as e:  # noqa: BLE001
        print(f"look_pack: the Hub did not answer look_pack_get ({e}); building without a pack", file=sys.stderr)
        answer = {}
    status, p, changed = choose(answer, look)
    out = {"status": status, "changed": changed, "kit": kit, "look_hash": look["look_hash"], "note": NOTES[status]}
    if p:
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tgz = download_fn(p["url"], os.path.join(tmp, "pack.tgz"))
                out["files"] = unpack(tgz, kit)
            with open(os.path.join(kit, "LOOKPACK.json"), "w") as f:
                json.dump({"from": status, "look_hash": p.get("look_hash"), "guide_version": p.get("guide_version"),
                           "style": p.get("style"), "created_at": p.get("created_at"), "this_look": look}, f, indent=1)
        except Exception as e:  # noqa: BLE001 — a broken pack is no pack
            print(f"look_pack: the pack could not be used ({e}); building without it", file=sys.stderr)
            out.update(status="none", changed=list(look["parts"]), note=NOTES["none"], files=0)
    out["seconds"] = round(time.monotonic() - t0, 2)
    return out


def push(channel_id, kit, guide, made_by="sample", guide_version=None, hub_fn=None, put_fn=None):
    hub_fn, put_fn = hub_fn or hub, put_fn or put_file
    t0 = time.monotonic()
    if not os.path.isdir(kit):
        return {"stored": False, "error": f"{kit} is not a folder"}
    look = hash_look(guide, _mode_for(channel_id, hub_fn))
    with tempfile.TemporaryDirectory() as tmp:
        tgz = os.path.join(tmp, f"lookpack-{look['look_hash'][:16]}.tgz")
        info = pack(kit, tgz)
        if not info["files"]:
            return {"stored": False, "error": "the kit has no files to keep"}
        try:
            u = hub_fn("upload_url", {"file_name": os.path.basename(tgz), "kind": "asset_cache", "channel_id": channel_id})
            put_fn(u["signedUrl"], tgz, u["contentType"])
            args = {"channel_id": channel_id, "look_hash": look["look_hash"], "r2_key": u["key"], "bytes": os.path.getsize(tgz),
                    "meta": {"parts": look["parts"], "files": info["files"], "skipped": info["skipped"]}, "made_by": made_by}
            if guide_version is not None:
                args["guide_version"] = int(guide_version)
            ans = hub_fn("look_pack_put", args) or {}
            return {"stored": bool(ans.get("stored")), "look_hash": look["look_hash"], **info, "seconds": round(time.monotonic() - t0, 2)}
        except Exception as e:  # noqa: BLE001 — never stops the work
            print(f"look_pack: the pack was not kept ({e}); the next run builds the look again", file=sys.stderr)
            return {"stored": False, "error": str(e)[:300], **info}


def _load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    h = sub.add_parser("hash"); h.add_argument("guide"); h.add_argument("--mode")
    for name in ("pull", "push"):
        p = sub.add_parser(name)
        p.add_argument("channel_id"); p.add_argument("--kit", required=True); p.add_argument("--guide", required=True)
        p.add_argument("--json")
        if name == "push":
            p.add_argument("--made-by", default="sample", choices=["sample", "reference", "video", "warmup"])
            p.add_argument("--guide-version", type=int)
    a = ap.parse_args(argv)
    if a.cmd == "hash":
        out = hash_look(_load(a.guide), a.mode)
    elif a.cmd == "pull":
        out = pull(a.channel_id, a.kit, _load(a.guide))
    else:
        out = push(a.channel_id, a.kit, _load(a.guide), a.made_by, a.guide_version)
    if getattr(a, "json", None):
        with open(a.json, "w") as f:
            json.dump(out, f, indent=1)
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
