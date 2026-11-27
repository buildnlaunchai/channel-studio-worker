#!/usr/bin/env python3
"""Where a sample's time went (worker contract 24, §3.15).

    python3 tools/sample_timings.py collect $W/stats [--json $W/timings.json]
    python3 tools/sample_timings.py mark $W/stats <name> --seconds 12.3 [--note "…"]

collect — every tool's --stats file in $W/stats (tts.json from
  eleven_tts.py, sfx.json from sfx_cache.py, bundle.json / upload.json /
  wait.json / render.json from render_job.py, and any mark) merged into
  `{"detail": {"<name>": {...}}, "summary": "tts 7.9 s (2 of 6 cached) · …"}`
  — the `timings` that sample_save takes. The Hub records each step's time
  itself (from sample_progress); this is the detail inside the steps.
mark — a timing of your own (e.g. the script, the music bed, the mix):
  writes $W/stats/<name>.json {"seconds": …, "note": …}.

Unreadable files are skipped (a timing never stops a sample). Python 3
standard library only.
"""
import argparse
import json
import os
import re
import sys

MAX_BYTES = 20000


def collect(stats_dir):
    detail = {}
    if os.path.isdir(stats_dir):
        for name in sorted(os.listdir(stats_dir)):
            if not name.endswith(".json"):
                continue
            try:
                with open(os.path.join(stats_dir, name), encoding="utf-8") as f:
                    v = json.load(f)
            except (OSError, ValueError):
                continue
            if isinstance(v, dict):
                detail[re.sub(r"[^a-z0-9_]+", "_", name[:-5].lower())[:40]] = v
    out = {"detail": detail, "summary": summary(detail)}
    while len(json.dumps(out)) > MAX_BYTES and detail:          # keep it small for the Hub
        detail.pop(sorted(detail, key=lambda k: -len(json.dumps(detail[k])))[0])
        out = {"detail": detail, "summary": summary(detail)}
    return out


def _secs(v):
    for k in ("seconds", "render_s", "wait_s", "bundle_s", "upload_bundle_s", "s"):
        if isinstance(v.get(k), (int, float)):
            return float(v[k])
    return None


def summary(detail):
    parts = []
    for k, v in detail.items():
        s = _secs(v)
        if s is None:
            continue
        extra = ""
        if isinstance(v.get("lines"), int):
            extra = f" ({v.get('cached', 0)} of {v['lines']} lines cached)"
        elif isinstance(v.get("cues"), int):
            extra = f" ({v.get('cached', 0)} of {v['cues']} cues cached)"
        elif v.get("where"):
            extra = f" ({v['where']}{', moved' if v.get('moved') else ''})"
        parts.append(f"{k} {s:.1f} s{extra}")
    return " · ".join(parts)[:500]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect")
    c.add_argument("stats_dir")
    c.add_argument("--json")
    m = sub.add_parser("mark")
    m.add_argument("stats_dir")
    m.add_argument("name")
    m.add_argument("--seconds", type=float, required=True)
    m.add_argument("--note")
    a = ap.parse_args(argv)
    if a.cmd == "mark":
        os.makedirs(a.stats_dir, exist_ok=True)
        name = re.sub(r"[^a-z0-9_]+", "_", a.name.lower())[:40] or "step"
        with open(os.path.join(a.stats_dir, f"{name}.json"), "w") as f:
            json.dump({"seconds": round(a.seconds, 2), **({"note": a.note[:200]} if a.note else {})}, f)
        return 0
    out = collect(a.stats_dir)
    if a.json:
        os.makedirs(os.path.dirname(os.path.abspath(a.json)), exist_ok=True)
        with open(a.json, "w") as f:
            json.dump(out, f, indent=1)
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
