#!/usr/bin/env python3
"""Which models this run can use, checked once at the start (6 Dec 2026).

    python3 tools/models.py check [--fetch]     # -> {"ok", "models": {...}, "missing": [...], "message"}

The cloud runs reach only the hosts the account allows. A model that cannot load used to show up deep inside a stage
(the Bezos round 2: the cut-out model could not come from Hugging Face). Now every run knows at once:

- cutout   ISNet (tools/cutout.py), from GitHub: always reachable.
- depth    Depth Anything V2 Small, in this repo (tools/models/).
- lipsync  Rhubarb, from GitHub (tools/lipsync.py).
- clap     laion/larger_clap_general (the Hub's copy on R2, `local("clap")`): Sound library search and indexing. Without it the run still
           makes every sound with ElevenLabs; the person's computer indexes them when it is online.
- whisper  faster-whisper small.en (the Hub's copy on R2, `local("whisper")`): DNA drafts and reference analysis. Without it those jobs go
           to the person's computer when it is online, else they fail with this message.

`message` is the plain line for the person when something is missing (heartbeat note, a failed job's error): which
model and what it is for. Nobody has to allow a domain: every model comes from GitHub, this repo or the Hub's R2.
--fetch downloads what can be downloaded (ISNet, CLAP, Whisper) before checking.

    python3 tools/models.py path clap|whisper   # the local folder (downloads it once); exit 1 = not available
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

HF_DOMAINS = "huggingface.co, *.hf.co, *.xethub.hf.co"

# 6 Dec 2026: copies of the Hugging Face models on the Hub's R2 (public, the same host every run downloads renders
# from), so no person ever has to allow a domain. Unchanged files under their own licenses: CLAP = LAION
# laion/larger_clap_general (Apache-2.0), Whisper = Systran/faster-whisper-small.en (MIT).
MIRROR = {
    "clap": {"url": "https://pub-6d98704424684a438b574f11b126c5b2.r2.dev/ws/370d7f67-c1cd-43aa-ae63-f66ae1efe328/ytch/other/2026-12/6a5a6168-3839-4a6e-8476-0fbfefe60eb4-worker-model-clap.tar", "sha256": "ca2f8937ed19dc82220b86294f57c3913b035294924071dea5593c5a3e880e68", "dir": "clap"},
    "whisper": {"url": "https://pub-6d98704424684a438b574f11b126c5b2.r2.dev/ws/370d7f67-c1cd-43aa-ae63-f66ae1efe328/ytch/other/2026-12/6a49d114-1f62-49ad-b900-467cf3ca51fb-worker-model-whisper.tar", "sha256": "2786e49b2e178481c9343d4432d78102caf0031a3a4dcaea495cc2a29f32abf4", "dir": "whisper"},
}
MODEL_DIRS = ("/opt/models", os.path.expanduser("~/.cache/ytch-models"))


def _sha256(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def local(name, fetch=True):
    """The folder of a mirrored model on this machine (clap: transformers files; whisper: CTranslate2 files),
    downloaded once from the Hub's copy and checked by sha256. -> path or None."""
    import tarfile
    m = MIRROR[name]
    for d in MODEL_DIRS:
        p = os.path.join(d, m["dir"])
        if os.path.isfile(os.path.join(p, ".ok")):
            return p
    if not fetch or not m["url"]:
        return None
    for d in MODEL_DIRS:
        try:
            os.makedirs(d, exist_ok=True)
            tar = os.path.join(d, m["dir"] + ".tar")
            r = subprocess.run(["curl", "-sfL", "--retry", "3", "-o", tar, m["url"]], capture_output=True, timeout=1800)
            if r.returncode != 0 or _sha256(tar) != m["sha256"]:
                if os.path.exists(tar):
                    os.remove(tar)
                continue
            with tarfile.open(tar) as t:
                t.extractall(d, filter="data")
            os.remove(tar)
            open(os.path.join(d, m["dir"], ".ok"), "w").write(m["sha256"])
            return os.path.join(d, m["dir"])
        except (OSError, subprocess.SubprocessError, tarfile.TarError):
            continue
    return None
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
    m["cutout"] = bool(cutout.model_path(fetch=fetch)) or reach(cutout.MODEL_URL)   # fetched on first use
    m["depth"] = os.path.isfile(os.path.join(HERE, "models", "depth-anything-v2-small-q8.onnx"))
    try:
        import lipsync
        m["lipsync"] = bool(lipsync.which())
    except Exception:  # noqa: BLE001
        m["lipsync"] = False
    if not m["lipsync"]:                              # not installed yet: it comes from GitHub on first use
        m["lipsync"] = reach("https://github.com/DanielSWolf/rhubarb-lip-sync/releases")
    m["clap"] = bool(local("clap", fetch=fetch)) or _hf_cached("models--laion--larger_clap_general") or \
        bool(MIRROR["clap"]["url"] and reach(MIRROR["clap"]["url"]))
    m["whisper"] = bool(local("whisper", fetch=fetch)) or _hf_cached("models--Systran--faster-whisper-small.en") or \
        bool(MIRROR["whisper"]["url"] and reach(MIRROR["whisper"]["url"]))
    missing = [k for k, v in m.items() if not v]
    msg = ""
    hf_missing = [k for k in missing if k in USES]
    if hf_missing:
        msg = ("This run could not download " + " and ".join(f"{k.upper()} ({USES[k]})" for k in hf_missing)
               + " from the Hub's model copies; these jobs use the person's computer when it is online. "
               "(The Hub's admin: check the model files in Library › Files.)")
    other = [k for k in missing if k not in USES]
    if other:
        msg = (msg + " " if msg else "") + "Also missing here: " + ", ".join(other) + " (see tools/models.py)."
    return {"ok": not missing, "models": m, "missing": missing, "message": msg}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--fetch", action="store_true")
    p = sub.add_parser("path")
    p.add_argument("name", choices=sorted(MIRROR))
    a = ap.parse_args(argv)
    if a.cmd == "path":
        d = local(a.name)
        print(d or "")
        return 0 if d else 1
    print(json.dumps(check(fetch=a.fetch), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
