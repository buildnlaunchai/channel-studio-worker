#!/usr/bin/env python3
"""Sound effects for a Studio sample (worker contract 24, §3.15): one
ElevenLabs sound per planned cue, kept in R2 by the hash of its prompt so the
same sound is never paid for twice; the Sound library when ElevenLabs fails.

    python3 tools/sfx_cache.py fill work/sample-X/sfx/cues.json --out-dir work/sample-X/sfx \\
        --cues-out work/sample-X/sfx_cues.json [--out work/sample-X/sfx/fill.json] [--feel "warm paper world"] \\
        [--sample S --claim C] [--channel CH --guide-version N] [--no-cache] [--concurrency 3] \\
        [--stats work/sample-X/stats/sfx.json] [--fail-json work/sample-X/sfx/fail.json]

For every cue (the recipe's sound.cues: {id, at_s, type|name, cue,
description, length_s, gain_db, pan}):
  1. the prompt and length of tools/sfx_eleven.py (hub batch 3: the natural
     length with its tail, a bed as a loop; the rich prompt of
     tools/sfx_semantics.py and the channel's sound feel), and its hash:
     sha256(["sfx/1", model, prompt, length_s, prompt_influence]);
  2. cached → that file (no ElevenLabs call, no credits);
  3. else made now with ElevenLabs (sfx_eleven.make: checked, one sharper
     retry) and kept in the cache (bin/hub upload_url kind=asset_cache, PUT,
     asset_cache_put);
  4. ElevenLabs fails (credits, key, plan, busy) → the closest ElevenLabs
     sound of the Sound library (tools/sfx.py library search, the same CLAP
     bar);
  5. nothing at all → exit 4: never a silent cue.
Two cues with the same prompt share one sound. Every sound goes through
tools/mixdown.py process (tools/sfx.py process: the cut to the cue, curved
fades, EQ, level). 3 sounds are made at a time.

Writes --cues-out, the mixer's cue list for tools/mixdown.py mix and the
silent-cue QC gate: [{id, file, at_s, gain_db, pan, cue, name, source
(cached | elevenlabs | library), hash, prompt, sound_id}], and --out with
"new_sounds" in tools/sfx.py's shape (so `tools/sfx.py log … --library-only`
can add them to the Sound library). A sample with SFX off never runs this.

Exit codes: 0 every cue has its sound · 4 a cue has none ({error,
suggestion, failed_cues} printed and in --fail-json) · 3 STOP (a person
cancelled; progress step "sound") · 2 bad arguments.
"""
import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import asset_cache  # noqa: E402
import sfx  # noqa: E402
import sfx_eleven as el  # noqa: E402

STOP, NO_SOUND, BAD_ARGS = 3, 4, 2


class Stopped(Exception):
    pass


def cue_id(cue, i):
    return str(cue.get("id") or cue.get("cue_id") or f"C{i + 1:02d}")


def plan(cue, feel=None):
    """-> (type, length_s, prompt, hash) for one cue (the same prompt the ElevenLabs call sends)."""
    kind = el.cue_type(cue)
    length = el.length_for(kind, cue.get("length_s"), cue)
    prompt = el.prompt_for(dict(cue, name=cue.get("name") or kind), feel)
    if kind == "ambience":                            # hub batch 3: a bed is made as a smooth loop
        return kind, length, prompt, asset_cache.key("sfx", el.MODEL, prompt, length, el.INFLUENCE, "loop")
    return kind, length, prompt, asset_cache.key("sfx", el.MODEL, prompt, length, el.INFLUENCE)


def _library_or_none(hub_fn):
    try:
        return sfx.library_search(hub_fn)
    except Exception:  # noqa: BLE001 — no CLAP here: the fallback has nothing
        return lambda cue, min_similarity=sfx.MIN_SIMILARITY: (None, "the Sound library search is not available here")


def fill(cues, out_dir, feel=None, hub_fn=None, make_fn=None, library_fn=None, download_fn=None, process_fn=None,
         put_fn=None, progress_fn=None, concurrency=3, channel_id=None, guide_version=None, use_cache=True):
    """-> {"cues": mixer cues, "failed": [...], "new_sounds": [...], "stats": {...}}. Raises Stopped."""
    hub_fn = hub_fn or asset_cache.hub
    download_fn = download_fn or sfx.download
    process_fn = process_fn or sfx.process
    state = {}
    make_fn = make_fn or (lambda cue: el.make(cue, os.path.join(out_dir, "raw"), feel, state=state))
    t0 = time.monotonic()
    os.makedirs(os.path.join(out_dir, "processed"), exist_ok=True)
    items = []
    for i, cue in enumerate(cues):
        kind, length, prompt, digest = plan(cue, feel)
        items.append({"i": i, "cue": dict(cue, id=cue_id(cue, i), type=kind, name=cue.get("name") or kind),
                      "length": length, "prompt": prompt, "hash": digest})
    hits = asset_cache.get("sfx", [it["hash"] for it in items], hub_fn) if use_cache and items else {}
    library = {"fn": library_fn}
    stats = {"cues": len(items), "cached": 0, "made": 0, "library": 0, "credits": 0}
    raws, new_sounds = {}, []                         # hash -> {raw, source, sound_id, credits, ...}

    def get_raw(it):
        """The raw sound for one prompt hash: cached, made, or None (ElevenLabs failed: the library decides)."""
        h = it["hash"]
        hit = hits.get(h)
        if hit:
            ext = os.path.splitext(hit.get("r2_key") or hit.get("url") or "")[1] or ".mp3"
            path = os.path.join(out_dir, "raw", f"cache-{h[:16]}{ext}")
            try:
                asset_cache.fetch(hit, path, download_fn)
                return {"raw": path, "source": "cached", "credits": 0}
            except Exception:  # noqa: BLE001 — a broken cache entry: make it again
                pass
        try:
            m = make_fn(dict(it["cue"], length_s=it["length"]))
        except el.ElevenError as e:
            return {"error": e}
        if use_cache:
            asset_cache.put("sfx", h, m["file"], {"prompt": m.get("prompt", it["prompt"]), "model": m.get("model", el.MODEL),
                                                  "duration_s": m.get("duration_s", it["length"]), "type": it["cue"]["type"],
                                                  "format": m.get("format")},
                            hub_fn, put_fn, channel_id, guide_version)
        new_sounds.append({"key": h[:16], "name": it["cue"]["name"], "description": (it["cue"].get("description") or it["cue"]["name"])[:2000],
                           "category": it["cue"].get("category"), "file": m["file"], "prompt": m.get("prompt", it["prompt"]),
                           "model": m.get("model", el.MODEL), "duration_s": m.get("duration_s", it["length"]),
                           "format": m.get("format"), "credits": m.get("credits", 0), "tags": m.get("tags") or []})
        return {"raw": m["file"], "source": "elevenlabs", "credits": m.get("credits", 0)}

    unique = {}
    for it in items:
        unique.setdefault(it["hash"], it)
    done = 0
    with ThreadPoolExecutor(max_workers=max(1, int(concurrency))) as pool:
        futs = {pool.submit(get_raw, it): h for h, it in unique.items()}
        for fut in as_completed(futs):
            raws[futs[fut]] = fut.result()
            done += 1
            if progress_fn and progress_fn(0.8 * done / max(1, len(unique)), f"sound {done} of {len(unique)}") == "stop":
                pool.shutdown(wait=False, cancel_futures=True)
                raise Stopped()

    out, failed, errors = [], [], []
    for it in items:
        cue, r = it["cue"], raws[it["hash"]]
        sound_id = None
        if "error" in r:
            errors.append(r["error"])
            if library["fn"] is None:
                library["fn"] = _library_or_none(hub_fn)
            snd, why = library["fn"](cue)
            if not snd:
                failed.append({"id": cue["id"], "cue": cue.get("cue") or cue["name"], "at_s": cue.get("at_s"),
                               "elevenlabs": r["error"].reason, "library": why})
                continue
            ext = os.path.splitext(snd.get("r2_url", ""))[1] or ".mp3"
            raw = download_fn(snd["r2_url"], os.path.join(out_dir, "raw", f"library-{cue['id']}{ext}"))
            source, sound_id = "library", snd.get("id")
            stats["library"] += 1
        else:
            raw, source = r["raw"], r["source"]
            stats["cached" if source == "cached" else "made"] += 1
        f = os.path.join(out_dir, "processed", f"{cue['id']}-{source}.wav")
        res = process_fn(raw, f, source, cue=dict(cue, length_s=cue.get("length_s") or it["length"]))
        base = min(0.0, float(cue.get("gain_db", 0) or 0))
        out.append({"id": cue["id"], "file": f, "at_s": float(cue["at_s"]), "gain_db": base, "pan": float(cue.get("pan", 0) or 0),
                    "cue": cue.get("cue") or cue["name"], "name": cue["name"], "type": cue["type"], "source": source,
                    "hash": it["hash"], "prompt": it["prompt"], "sound_id": sound_id, "clip": sfx.clip_info(res),
                    **({"kind": "ambience", "until_s": cue.get("until_s")} if cue["type"] == "ambience" else {})})
    stats["credits"] = sum(r.get("credits", 0) for r in raws.values() if "error" not in r)
    stats["sounds_made"] = len(new_sounds)            # cues sharing a prompt share one sound
    stats["seconds"] = round(time.monotonic() - t0, 2)
    if progress_fn and not failed and progress_fn(1.0, f"{len(out)} sounds ready") == "stop":
        raise Stopped()
    return {"cues": out, "failed": failed, "errors": [e.reason for e in errors], "first_error": errors[0] if errors else None,
            "new_sounds": new_sounds, "stats": stats}


def fail_message(res):
    """{error, suggestion, failed_cues}: the plain message for sample_fail / finish_stage."""
    names = ", ".join(f"{c['id']} ({c['cue']})" for c in res["failed"][:6]) + (" …" if len(res["failed"]) > 6 else "")
    first = res.get("first_error")
    why = el.fail_message(first) if first else "ElevenLabs sound effects failed."
    return {"error": f"{why} The Sound library had no close sound for {len(res['failed'])} cue(s): {names}.",
            "suggestion": "Add ElevenLabs credits (or wait a few minutes when it is busy), or turn SFX off for the sample, then make it again.",
            "failed_cues": res["failed"]}


def _dump(obj, path):
    if path:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=1, ensure_ascii=False)


def main(argv=None, hub_fn=None, make_fn=None, library_fn=None, download_fn=None, process_fn=None, put_fn=None, progress=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fill")
    f.add_argument("cues")
    f.add_argument("--out-dir", required=True)
    f.add_argument("--cues-out", required=True)
    f.add_argument("--out")
    f.add_argument("--feel")
    f.add_argument("--sample")
    f.add_argument("--claim")
    f.add_argument("--channel")
    f.add_argument("--guide-version", dest="guide_version", type=int)
    f.add_argument("--no-cache", dest="no_cache", action="store_true")
    f.add_argument("--concurrency", type=int, default=3)
    f.add_argument("--stats")
    f.add_argument("--fail-json", dest="fail_json")
    a = ap.parse_args(argv)
    with open(a.cues, encoding="utf-8") as fh:
        d = json.load(fh)
    cues = d.get("cues", d) if isinstance(d, dict) else d
    if not isinstance(cues, list) or any(not isinstance(c, dict) or "at_s" not in c for c in cues):
        print(json.dumps({"error": "cues.json: a list of cues, each with at_s (the recipe's sound.cues)."}))
        return BAD_ARGS
    progress_fn = None
    if a.sample and a.claim:
        if progress is None:
            import progress as progress_mod
            progress = progress_mod

        def progress_fn(part, detail):
            ans = progress.report_sample(a.sample, a.claim, "sound", part, detail)
            if isinstance(ans, dict) and ans.get("stop") is True:
                print(json.dumps(ans))
                return "stop"
            return None
    try:
        res = fill(cues, a.out_dir, a.feel, hub_fn, make_fn, library_fn, download_fn, process_fn, put_fn, progress_fn,
                   a.concurrency, a.channel, a.guide_version, not a.no_cache)
    except Stopped:
        return STOP
    _dump(res["stats"], a.stats)
    if res["failed"]:
        msg = fail_message(res)
        _dump(msg, a.fail_json)
        print(json.dumps(msg, indent=1, ensure_ascii=False))
        return NO_SOUND
    _dump(res["cues"], a.cues_out)
    _dump({"cues": res["cues"], "new_sounds": res["new_sounds"], "stats": res["stats"], "errors": res["errors"]}, a.out)
    print(json.dumps({"cues": len(res["cues"]), "sfx_cues": a.cues_out, "stats": res["stats"]}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
