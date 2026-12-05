#!/usr/bin/env python3
"""Which models this run can use, checked once at the start (6 Dec 2026).

    python3 tools/models.py check [--fetch]     # -> {"ok", "models": {...}, "missing": [...], "message"}

The cloud runs reach only the hosts the account allows. A model that cannot load used to show up deep inside a stage
(the Bezos round 2: the cut-out model could not come from Hugging Face). Now every run knows at once:

- cutout   ISNet (tools/cutout.py), from GitHub: always reachable.
- depth    Depth Anything V2 Small, in this repo (tools/models/).
- lipsync  Rhubarb, from GitHub (tools/lipsync.py).
- clap     laion/larger_clap_general, Hugging Face only: Sound library search and indexing. Without it the run still
           makes every sound with ElevenLabs; the person's computer indexes them when it is online.
- whisper  faster-whisper small.en, Hugging Face only: DNA drafts and reference analysis. Without it those jobs go
           to the person's computer when it is online, else they fail with this message.

`message` is the plain line for the person when something is missing (heartbeat note, a failed job's error): which
model, what it is for, and which domains to allow (claude.ai › Settings › Capabilities › allowed domains).
--fetch downloads what can be downloaded (ISNet) before checking.
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

HF_DOMAINS = "huggingface.co, *.hf.co, *.xethub.hf.co"
USES = {"clap": "finding sounds in the Sound library", "whisper": "DNA drafts and reference analysis"}


def _reach(url, timeout=15):
    """The host answers through this run's proxy (any HTTP status), not refused."""
    try:
        r = subprocess.run(["curl", "-s", "-o", "/dev/null", "-r", "0-0", "-w", "%{http_code}", "--max-time",
                            str(timeout), url], capture_output=True, text=True, timeout=timeout + 5)
        code = (r.stdout or "").strip()
        return code not in ("", "000")
    except (OSError, subprocess.SubprocessError):
        return False


def _hf_cached(repo_dir):
    for root in (os.environ.get("HF_HOME"), "/opt/hf-cache", os.path.expanduser("~/.cache/huggingface")):
        if root and os.path.isdir(os.path.join(root, "hub", repo_dir)):
            return True
    return False


def check(fetch=False, reach=_reach):
    import cutout
    m = {}
    m["cutout"] = bool(cutout.model_path(fetch=fetch))
    m["depth"] = os.path.isfile(os.path.join(HERE, "models", "depth-anything-v2-small-q8.onnx"))
    try:
        import lipsync
        m["lipsync"] = bool(lipsync.which())
    except Exception:  # noqa: BLE001
        m["lipsync"] = False
    if not m["lipsync"]:                              # not installed yet: it comes from GitHub on first use
        m["lipsync"] = reach("https://github.com/DanielSWolf/rhubarb-lip-sync/releases")
    hf = reach("https://huggingface.co/api/models/laion/larger_clap_general") and \
        reach("https://cas-bridge.xethub.hf.co/")
    m["clap"] = _hf_cached("models--laion--larger_clap_general") or hf
    m["whisper"] = _hf_cached("models--Systran--faster-whisper-small.en") or hf
    missing = [k for k, v in m.items() if not v]
    msg = ""
    hf_missing = [k for k in missing if k in USES]
    if hf_missing:
        msg = ("This run cannot reach Hugging Face, so " + " and ".join(f"{k.upper()} ({USES[k]})" for k in hf_missing)
               + f" cannot load here. Allow {HF_DOMAINS} in claude.ai › Settings › Capabilities (allowed domains); "
               "until then these jobs use the person's computer when it is online.")
    other = [k for k in missing if k not in USES]
    if other:
        msg = (msg + " " if msg else "") + "Also missing here: " + ", ".join(other) + " (see tools/models.py)."
    return {"ok": not missing, "models": m, "missing": missing, "message": msg}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--fetch", action="store_true")
    a = ap.parse_args(argv)
    print(json.dumps(check(fetch=a.fetch), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
