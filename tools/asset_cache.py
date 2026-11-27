#!/usr/bin/env python3
"""The Hub's asset cache (worker contract 24, §3.15): a file made once — a TTS
line, an ElevenLabs sound effect, a render bundle — is kept in R2 under
ytch/cache/ by the hash of what made it, so the same thing is never paid
for (or uploaded) twice. Used by tools/eleven_tts.py, tools/sfx_cache.py
and tools/render_job.py; no CLI of its own.

    key(kind, *parts)                -> the 64-hex sha256 of ["<kind>", *parts] (JSON, sorted keys)
    get(kind, hashes)                -> {hash: {r2_key, url, bytes, meta}}  (bin/hub asset_cache_get; {} when the Hub fails)
    put(kind, hash, path, meta, ...) -> {"hash", "stored"} or None          (upload_url kind=asset_cache, PUT, asset_cache_put)
    fetch(entry, path)               -> path                                (a public r2.dev URL; plain download)

The cache never blocks the work: a Hub or upload failure is a warning on
stderr and the file is simply made (or kept) as usual.
"""
import hashlib
import json
import os
import re
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

KINDS = ("tts", "sfx", "music", "bundle")
MAX_HASHES = 200


def key(kind, *parts):
    """The cache hash: sha256 of ["<kind>/1", *parts] as canonical JSON."""
    raw = json.dumps([f"{kind}/1", *parts], sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def file_sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def hub(tool, args):
    import sfx
    return sfx.hub(tool, args)


# A cache write is best-effort: one quick retry and a short wait, never minutes of backoff while a Studio panel waits
# for news (a sample's voicing step once sat ~4 minutes on each lip-sync write and the Hub's 15-minute watchdog
# stopped it).
QUICK = {"HUB_RETRIES": "1", "HUB_TIMEOUT_S": "60"}


def quick_hub(tool, args):
    import sfx
    return sfx.hub(tool, args, env=QUICK)


def _warn(msg):
    print(f"asset_cache: {msg}", file=sys.stderr)


def get(kind, hashes, hub_fn=None):
    """{hash: entry} for the hashes the Hub has (deleted files are misses)."""
    hub_fn = hub_fn or hub
    hashes = sorted(set(h for h in hashes if h))
    out = {}
    for i in range(0, len(hashes), MAX_HASHES):
        try:
            ans = hub_fn("asset_cache_get", {"kind": kind, "hashes": hashes[i:i + MAX_HASHES]}) or {}
        except Exception as e:  # noqa: BLE001 — the cache never stops the work
            _warn(f"asset_cache_get failed ({e}); making everything")
            return {}
        out.update((ans.get("hits") or {}) if isinstance(ans, dict) else {})
    return out


def put_file(url, path, content_type):
    with open(path, "rb") as f:
        req = urllib.request.Request(url, data=f.read(), method="PUT", headers={"Content-Type": content_type})
    with urllib.request.urlopen(req, timeout=600):
        pass


def put(kind, digest, path, meta=None, hub_fn=None, put_fn=None, channel_id=None, guide_version=None):
    """Upload the file (kind asset_cache) and record it under the hash. None when it could not be stored."""
    hub_fn, put_fn = hub_fn or quick_hub, put_fn or put_file
    ext = os.path.splitext(path)[1].lower() or ".bin"
    name = f"{kind}-{digest[:20]}{re.sub(r'[^a-z0-9.]', '', ext)}"
    try:
        u = hub_fn("upload_url", {"file_name": name, "kind": "asset_cache", **({"channel_id": channel_id} if channel_id else {})})
        put_fn(u["signedUrl"], path, u["contentType"])
        args = {"hash": digest, "kind": kind, "r2_key": u["key"], "bytes": os.path.getsize(path), "meta": meta or {}}
        if channel_id:
            args["channel_id"] = channel_id
        if guide_version is not None:
            args["guide_version"] = int(guide_version)
        ans = hub_fn("asset_cache_put", args) or {}
        return {"hash": digest, "stored": bool(ans.get("stored", True)), "r2_key": ans.get("r2_key") or u["key"], "url": u.get("publicUrl")}
    except Exception as e:  # noqa: BLE001
        # hub batch 5 (rule 10: re-read the state before deciding): the write may have happened after all (a 409
        # "still running", a lost answer) — the cache's own entry says so
        try:
            hit = (get(kind, [digest], hub_fn) or {}).get(digest)
        except Exception:  # noqa: BLE001
            hit = None
        if hit:
            return {"hash": digest, "stored": False, "r2_key": hit.get("r2_key"), "url": hit.get("url"), "recovered": True}
        _warn(f"could not keep {os.path.basename(path)} in the cache ({e}); going on")
        return None


def fetch(entry, path, download_fn=None):
    """The cached file at its public URL -> path."""
    if download_fn:
        return download_fn(entry["url"], path)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    req = urllib.request.Request(entry["url"], headers={"User-Agent": "caparison-hub-worker/1.0"})
    with urllib.request.urlopen(req, timeout=300) as r, open(path, "wb") as f:
        while True:
            buf = r.read(1 << 20)
            if not buf:
                break
            f.write(buf)
    return path
