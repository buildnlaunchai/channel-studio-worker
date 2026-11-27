#!/usr/bin/env python3
"""tools/lessons_sync.py — push each channel's kits/<folder>/LESSONS.md to the Hub (bin/hub save_lessons).

Hub batch 4: Studio › Guide › "Import from Channel DNA" brings a channel's lessons into the Guide's "Learned from
feedback" section. The Hub cannot read this repo, so the worker pushes the file (the Hub keeps the "## Lessons"
bullets, parsed by ytch-worker, and the whole text).

    python3 tools/lessons_sync.py push --all [--dry-run]
        every active Hub channel whose kit folder has a LESSONS.md
    python3 tools/lessons_sync.py push --channel <channel uuid> [--folder <kit folder>] [--dry-run]
        one channel (after a stage commits a lesson: tasks/production-worker.md › "Lessons")
    python3 tools/lessons_sync.py folder "<channel name>"
        the kit folder of a name ("The Lost World" → the-lost-world)

The folder is the slug of the channel's name (kits/README.md). sha = the file's git blob sha, so the Hub can tell
whether it changed. A channel without a LESSONS.md is skipped and listed. Exit 0 when every push worked, else 1.
Python 3 standard library only.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
KITS = os.path.join(ROOT, "kits")


def folder_of(name):
    """A channel's kit folder: the slug of its name."""
    s = unicodedata.normalize("NFKD", name or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    out, dash = [], False
    for c in s:
        if c.isascii() and c.isalnum():
            out.append(c)
            dash = False
        elif not dash and out:
            out.append("-")
            dash = True
    return "".join(out).strip("-")[:80]


def blob_sha(data):
    """git hash-object of the bytes (what `git ls-files -s` shows)."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def lessons_path(folder, kits=KITS):
    p = os.path.join(kits, folder, "LESSONS.md")
    return p if folder and os.path.isfile(p) else None


def hub(tool, args):
    """bin/hub <tool> @args.json → the result (raises on an error)."""
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as fh:
        json.dump(args, fh)
        path = fh.name
    try:
        r = subprocess.run([os.path.join(ROOT, "bin", "hub"), tool, "@" + path], capture_output=True, text=True)
    finally:
        os.unlink(path)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[:500])
    got = json.loads(r.stdout)
    return got.get("result", got) if isinstance(got, dict) else got


def plan(channels, kits=KITS, folder=None):
    """[(channel, folder, path | None)] for these channels (the given folder for a single channel)."""
    out = []
    for c in channels:
        f = folder or folder_of(c.get("name") or "")
        out.append((c, f, lessons_path(f, kits)))
    return out


def push(rows, call=hub, dry_run=False, log=print):
    """Push every row that has a file. Answers (pushed, skipped, failed) lists."""
    pushed, skipped, failed = [], [], []
    for c, f, path in rows:
        name = c.get("name") or c.get("id")
        if not path:
            skipped.append(name)
            log(f"skip  {name}: no kits/{f}/LESSONS.md")
            continue
        with open(path, "rb") as fh:
            data = fh.read()
        args = {"channel_id": c["id"], "kit_folder": f, "text": data.decode("utf-8"), "sha": blob_sha(data)}
        if dry_run:
            pushed.append(name)
            log(f"would push {name}: kits/{f}/LESSONS.md ({len(data)} bytes, sha {args['sha'][:10]})")
            continue
        try:
            got = call("save_lessons", args)
        except Exception as e:  # noqa: BLE001 — every channel is tried; the failures are listed
            failed.append(name)
            log(f"FAIL  {name}: {e}")
            continue
        pushed.append(name)
        log(f"push  {name}: {got.get('lessons')} lessons{' (changed)' if got.get('changed') else ' (no change)'}")
    return pushed, skipped, failed


def main(argv, call=hub):
    ap = argparse.ArgumentParser(prog="lessons_sync.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("push")
    who = p.add_mutually_exclusive_group(required=True)
    who.add_argument("--all", action="store_true")
    who.add_argument("--channel")
    p.add_argument("--folder")
    p.add_argument("--dry-run", action="store_true")
    f = sub.add_parser("folder")
    f.add_argument("name")
    a = ap.parse_args(argv)
    if a.cmd == "folder":
        print(folder_of(a.name))
        return 0
    got = call("list_channels", {})
    channels = got if isinstance(got, list) else (got.get("channels") or [])
    if a.channel:
        channels = [c for c in channels if c.get("id") == a.channel]
        if not channels:
            print(f"error: no channel {a.channel}", file=sys.stderr)
            return 2
    else:
        channels = [c for c in channels if c.get("active", True)]
        if a.folder:
            print("error: --folder needs --channel", file=sys.stderr)
            return 2
    _, _, failed = push(plan(channels, folder=a.folder), call=call, dry_run=a.dry_run)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
