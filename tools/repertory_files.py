#!/usr/bin/env python3
"""tools/repertory_files.py — a shared character's own copy of its files (084, tasks/repertory-copy-files.md).

    python3 tools/repertory_files.py copy work/cf/get.json --out work/cf/save.json [--dir work/cf/files]
"""
import argparse
import json
import os
import subprocess
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
HUB = os.path.join(os.path.dirname(HERE), "bin", "hub")


def files_of(manifest):
    out = set()

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == "file" and isinstance(v, str) and ".." not in v and not v.startswith("/"):
                    out.add(v)
                else:
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(manifest)
    return sorted(out)


def _get(url, path):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with urllib.request.urlopen(url, timeout=60) as r, open(path, "wb") as fh:
        fh.write(r.read())


def _hub(*args):
    r = subprocess.run([HUB, *args], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def upload(local, cid, rel, hub=_hub, put=None):
    u = hub("upload_url", f"file_name={cid}/{rel}", "kind=character")
    if put:
        put(local, u)
    else:
        subprocess.run(["curl", "-sf", "-X", "PUT", "-H", f"Content-Type: {u['contentType']}", "--upload-file", local, u["signedUrl"]], check=True)
        with urllib.request.urlopen(urllib.request.Request(u["publicUrl"], method="HEAD"), timeout=60):
            pass
    return u["publicUrl"]


def copy(get, work, hub=_hub, put=None, fetch=_get):
    cid = get["character_id"]
    base = (get.get("files_base") or "").rstrip("/") + "/"
    man_rel = get["manifest_url"][len(base):] if get["manifest_url"].startswith(base) else "parts.json"
    man_local = os.path.join(work, man_rel)
    fetch(get["manifest_url"], man_local)
    rels = files_of(json.load(open(man_local)))
    for rel in rels:
        fetch(base + rel, os.path.join(work, rel))
    prev_rel = None
    if get.get("preview_url") and get["preview_url"].startswith(base):
        prev_rel = get["preview_url"][len(base):]
        fetch(get["preview_url"], os.path.join(work, prev_rel))
    urls = {}
    for rel in [man_rel, *rels, *([prev_rel] if prev_rel else [])]:
        urls[rel] = upload(os.path.join(work, rel), cid, rel, hub, put)
    man_url = urls[man_rel]
    new_base = man_url[: len(man_url) - len(man_rel)]
    save = {"character_id": cid, "files_base": new_base, "manifest_url": man_url}
    if prev_rel:
        save["preview_url"] = urls[prev_rel]
    return save, len(urls)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="repertory_files.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("copy"); c.add_argument("get"); c.add_argument("--out", required=True); c.add_argument("--dir", default="work/cf/files")
    a = ap.parse_args(argv)
    get = json.load(open(a.get))
    if get.get("own_files"):
        print(json.dumps({"ok": True, "skipped": "already has its own files"}))
        return 0
    save, n = copy(get, a.dir)
    json.dump(save, open(a.out, "w"))
    print(json.dumps({"ok": True, "files": n, "out": a.out}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
