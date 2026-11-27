#!/usr/bin/env python3
"""Lip sync from the voice itself: Rhubarb Lip Sync (contract 28), pinned, with the word-time mouth as the fallback.

    python3 tools/lipsync.py install [--dir DIR]          # the pinned Rhubarb for this machine (setup.sh, the render agent's prepare)
    python3 tools/lipsync.py which                        # where the pinned Rhubarb is (exit 1 when it is not installed)
    python3 tools/lipsync.py run <audio> [--text "…"] [--out cues.json]   # one line -> its mouth cues
    python3 tools/lipsync.py clips <clips.json> [--jobs jobs.json]        # every voice line in clips.json gets `mouth` (in place)

After the voice is made (tools/eleven_tts.py run does this itself), Rhubarb runs once per line (up
to 4 lines side by side, each line at most LINE_TIMEOUT_S, all of them at most BUDGET_S, with the
progress on the panel; a line's result is cached, so a retry never runs it again) and writes the
line's mouth shapes: `mouth: [{start, end, value}]` in seconds, value one of Rhubarb's
nine shapes A-H and X. rig-core's `lipSyncFor(clip, fps, start)` turns them into frames and every
kind of character uses them (rig characters draw each shape; libraries without mouth shapes open
and close their mouth; frames libraries talk while it is open). A line Rhubarb could not read keeps
`mouth: null` and `mouth_error`; lipSyncFor then uses the line's word times (the word-time mouth
of contract 27), so a failure never stops a video or a sample.

Rhubarb is pinned (RHUBARB below: the version and each download's SHA-256). `install` downloads
the release zip, checks its hash and unpacks it under the install folder (Rhubarb needs its `res/`
folder next to the binary). `which` and `run` use only that exact version: $RHUBARB_BIN (when it
reports the pinned version), else the install folders below. Nothing here reads a secret.
"""
import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

RHUBARB = {
    "version": "1.14.0",
    "assets": {
        "linux": {"file": "Rhubarb-Lip-Sync-1.14.0-Linux.zip", "bytes": 87225003,
                  "sha256": "a9a9074862cff47b2d59b8bf399a678a3b0b74f9452ad6ad94cb292913dd8667"},
        "macos": {"file": "Rhubarb-Lip-Sync-1.14.0-macOS.zip", "bytes": 86870942,
                  "sha256": "f991deacac6c973a14a4431a16a58b842f436531e120cfaea142c87c0d3ab4c5"},
        "windows": {"file": "Rhubarb-Lip-Sync-1.14.0-Windows.zip", "bytes": 87374842,
                    "sha256": "62fa416a8d5e382a3828ee4bef358ce520d0b4cabdeaea75a7ac266d098d1fe3"},
    },
    "url": "https://github.com/DanielSWolf/rhubarb-lip-sync/releases/download/v{version}/{file}",
}
SHAPES = ("A", "B", "C", "D", "E", "F", "G", "H", "X")
TIMEOUT_S = 180          # one tool call (install, --version, `run` on one line by hand)
# The voice step (annotate): lines run side by side, each at most LINE_TIMEOUT_S, all of them together
# at most BUDGET_S. A line that is not done in time keeps its word-time mouth, so lip sync can never hold
# a sample up (it once ran ~10 lines one after the other, silent, up to 180 s each).
LINE_TIMEOUT_S = 45
BUDGET_S = 90
MAX_WORKERS = 4
BEAT_S = 20              # while lines are still running, the progress is sent again this often

_LIVE = set()            # running Rhubarb / ffmpeg processes (killed on a stop)
_LIVE_LOCK = threading.Lock()


def _run(cmd, capture_output=True, text=True, timeout=None, **_kw):
    """subprocess.run that never reads stdin (ffmpeg would) and can be killed by kill_all()."""
    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE if capture_output else None,
                         stderr=subprocess.PIPE if capture_output else None, text=text)
    with _LIVE_LOCK:
        _LIVE.add(p)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        p.communicate()
        raise
    finally:
        with _LIVE_LOCK:
            _LIVE.discard(p)
    return subprocess.CompletedProcess(cmd, p.returncode, out, err)


def kill_all():
    """Kill every Rhubarb / ffmpeg this process started (a person cancelled)."""
    with _LIVE_LOCK:
        procs = list(_LIVE)
    for p in procs:
        try:
            p.kill()
        except OSError:
            pass


def workers_for(n):
    try:
        cpus = len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        cpus = os.cpu_count() or 1
    return max(1, min(MAX_WORKERS, cpus, n))


class LipSyncError(RuntimeError):
    """Rhubarb could not give a line's mouth (the message is plain words)."""


def os_key(system=None):
    s = (system or platform.system()).lower()
    if s.startswith("linux"):
        return "linux"
    if s == "darwin":
        return "macos"
    if s.startswith("win"):
        return "windows"
    raise LipSyncError(f"Rhubarb has no build for {system or platform.system()}")


def install_dirs():
    """Where the pinned Rhubarb may be installed, first match wins."""
    v = RHUBARB["version"]
    home = os.path.expanduser("~")
    out = []
    if os.environ.get("RHUBARB_HOME"):
        out.append(os.environ["RHUBARB_HOME"])
    out += [f"/opt/rhubarb/{v}", os.path.join(home, ".ytch-render-agent", "rhubarb", v),
            os.path.join(home, ".cache", "caparison", "rhubarb", v)]
    return out


def _exe_name():
    return "rhubarb.exe" if os.name == "nt" else "rhubarb"


def version_of(exe, run=_run):
    try:
        out = run([exe, "--version"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    words = (out.stdout or "").split()
    return words[-1] if words else None


def which(run=_run):
    """The pinned Rhubarb binary, or None."""
    want = RHUBARB["version"]
    env = os.environ.get("RHUBARB_BIN")
    if env and os.path.isfile(env) and version_of(env, run) == want:
        return env
    for d in install_dirs():
        if not os.path.isdir(d):
            continue
        for root, _dirs, files in os.walk(d):
            if _exe_name() in files:
                exe = os.path.join(root, _exe_name())
                if version_of(exe, run) == want:
                    return exe
    return None


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def install(target=None, system=None, fetch=None, log=print):
    """Download the pinned release for this OS, check its SHA-256, unpack it. -> the binary's path."""
    key = os_key(system)
    asset = RHUBARB["assets"][key]
    target = target or next((d for d in install_dirs() if _writable(d)), install_dirs()[-1])
    os.makedirs(target, exist_ok=True)
    have = which()
    if have and os.path.abspath(have).startswith(os.path.abspath(target)):
        log(f"Rhubarb {RHUBARB['version']} is already installed: {have}")
        return have
    url = RHUBARB["url"].format(version=RHUBARB["version"], file=asset["file"])
    with tempfile.TemporaryDirectory() as tmp:
        zpath = os.path.join(tmp, asset["file"])
        log(f"downloading {url}")
        (fetch or _fetch)(url, zpath)
        got = sha256_of(zpath)
        if got != asset["sha256"]:
            raise LipSyncError(f"the Rhubarb download does not match its pinned SHA-256 (got {got[:12]}…); nothing was installed")
        with zipfile.ZipFile(zpath) as z:
            for m in z.infolist():
                name = m.filename
                if name.startswith("/") or ".." in name.replace("\\", "/").split("/"):
                    raise LipSyncError(f"the Rhubarb zip has an unsafe path ({name}); nothing was installed")
            z.extractall(target)
    # Rhubarb 1.14.0 crashes (SIGSEGV) when the path to its res/ folder is long: keep it short, <target>/r/rhubarb
    tops = [d for d in os.listdir(target) if d.startswith("Rhubarb-Lip-Sync-") and os.path.isdir(os.path.join(target, d))]
    if tops and not os.path.exists(os.path.join(target, "r")):
        os.rename(os.path.join(target, tops[0]), os.path.join(target, "r"))
    exe = None
    for root, _dirs, files in os.walk(target):
        if _exe_name() in files:
            exe = os.path.join(root, _exe_name())
            break
    if not exe:
        raise LipSyncError("the Rhubarb zip has no rhubarb binary")
    os.chmod(exe, 0o755)
    log(f"Rhubarb {RHUBARB['version']} installed: {exe}")
    return exe


def _writable(d):
    p = d
    while p and not os.path.exists(p):
        p = os.path.dirname(p)
    return bool(p) and os.access(p, os.W_OK)


def _fetch(url, path):
    req = urllib.request.Request(url, headers={"User-Agent": "caparison-hub-worker"})
    with urllib.request.urlopen(req, timeout=600) as r, open(path, "wb") as fh:
        shutil.copyfileobj(r, fh, 1 << 20)


def to_wav(audio, out, run=_run, timeout=TIMEOUT_S):
    """Any voice clip (mp3, …) -> 16 kHz mono WAV, which Rhubarb reads."""
    if audio.lower().endswith(".wav"):
        return audio
    try:
        r = run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", audio, "-ac", "1", "-ar", "16000", out], capture_output=True, text=True,
                timeout=timeout)
    except subprocess.TimeoutExpired:
        raise LipSyncError(f"ffmpeg took longer than {round(timeout)} s on {os.path.basename(audio)}")
    if r.returncode != 0 or not os.path.isfile(out):
        raise LipSyncError(f"could not read the voice clip {os.path.basename(audio)} (ffmpeg)")
    return out


def check_cues(cues, duration=None):
    """Rhubarb's cues, checked: in time order, known shapes, inside the clip."""
    out = []
    t = 0.0
    for c in cues:
        v, a, b = c.get("value"), float(c.get("start", -1)), float(c.get("end", -1))
        if v not in SHAPES or a < t - 1e-6 or b <= a:
            raise LipSyncError(f"Rhubarb gave an unusable cue {c!r}")
        out.append({"start": round(a, 3), "end": round(b, 3), "value": v})
        t = b
    if not out:
        raise LipSyncError("Rhubarb gave no mouth cues")
    if duration and out[-1]["end"] > duration + 0.5:
        raise LipSyncError("Rhubarb's cues run past the end of the clip")
    return out


def run_line(audio, text=None, exe=None, run=_run, timeout=TIMEOUT_S):
    """One voice line -> its mouth cues [{start, end, value}] (raises LipSyncError). timeout: the whole line."""
    exe = exe or which(run)
    if not exe:
        raise LipSyncError(f"Rhubarb {RHUBARB['version']} is not installed (python3 tools/lipsync.py install)")
    t0 = time.monotonic()
    with tempfile.TemporaryDirectory() as tmp:
        wav = to_wav(audio, os.path.join(tmp, "line.wav"), run, timeout=min(30, timeout))
        timeout = max(1.0, timeout - (time.monotonic() - t0))
        out = os.path.join(tmp, "cues.json")
        cmd = [exe, "-q", "-f", "json", "-o", out]
        if text and text.strip():
            dialog = os.path.join(tmp, "dialog.txt")
            with open(dialog, "w", encoding="utf-8") as fh:
                fh.write(text.strip() + "\n")
            cmd += ["--dialogFile", dialog]
        cmd.append(wav)
        try:
            r = run(cmd, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise LipSyncError(f"Rhubarb took longer than {round(timeout)} s on {os.path.basename(audio)}")
        if r.returncode in (-11, 139):
            raise LipSyncError(f"Rhubarb crashed on {os.path.basename(audio)} (a known Rhubarb 1.14.0 crash when its folder path is long: "
                               f"install it in a short folder, e.g. RHUBARB_HOME=/opt/rhubarb/{RHUBARB['version']})")
        if r.returncode != 0 or not os.path.isfile(out):
            last = ((r.stderr or "").strip().splitlines() or ["no output"])[-1][:200]
            raise LipSyncError(f"Rhubarb failed on {os.path.basename(audio)}: {last}")
        with open(out, encoding="utf-8") as fh:
            data = json.load(fh)
    return check_cues(data.get("mouthCues") or [], (data.get("metadata") or {}).get("duration"))


def annotate(clips, texts=None, exe=None, run=_run, log=lambda *_: None, progress=None, cached=None,
             budget_s=BUDGET_S, line_timeout_s=LINE_TIMEOUT_S, workers=None, beat_s=BEAT_S, clock=time.monotonic):
    """Every clip ({line_id, file, words, …}) gets `mouth` (cues, or None + `mouth_error`). Never raises.

    cached: {line_id: cues} already known (the Hub's cache, or this run's own files); those lines are not run.
    progress(done, total) is called after every line and every beat_s seconds while lines run; when it
    answers "stop", the running Rhubarbs are killed and the rest is skipped (stats["stopped"] = True).
    The lines run side by side (workers), each at most line_timeout_s, all together at most budget_s: a
    line that does not fit keeps its word-time mouth.
    -> {"rhubarb": n, "cached": n, "words": n, "error": first error or None, "seconds": s[, "stopped": True]}."""
    texts = texts or {}
    cached = cached or {}
    exe = exe if exe is not None else which(run)
    stats = {"rhubarb": 0, "cached": 0, "words": 0, "error": None}
    t0 = clock()
    deadline = t0 + budget_s
    total = len(clips)
    done = 0
    stopped = threading.Event()

    def word_mouth(c, why):
        c["mouth"] = None
        c["mouth_error"] = why
        stats["words"] += 1
        stats["error"] = stats["error"] or why
        log(f"lip sync: {c.get('line_id')}: {why} (the word-time mouth is used)")

    def ask():
        if progress is None:
            return
        try:
            if progress(done, total) == "stop":
                stopped.set()
                kill_all()
        except Exception as e:  # noqa: BLE001 — the panel's progress never breaks the voice
            log(f"lip sync: progress failed ({e})")

    todo = []
    for c in clips:
        cues = cached.get(c.get("line_id"))
        if cues:
            c["mouth"] = cues
            c.pop("mouth_error", None)
            stats["cached"] += 1
            done += 1
        elif not exe:
            word_mouth(c, f"Rhubarb {RHUBARB['version']} is not installed")
            done += 1
        else:
            todo.append(c)
    if todo:
        ask()

    def one(c):
        if stopped.is_set():
            raise LipSyncError("stopped")
        left = deadline - clock()
        if left < min(2.0, line_timeout_s / 2):     # too little time left for a line to finish
            raise LipSyncError(f"skipped: lip sync ran over its {round(budget_s)} s budget")
        return run_line(c["file"], texts.get(c.get("line_id")), exe=exe, run=run, timeout=min(line_timeout_s, left))

    if todo:
        pool = ThreadPoolExecutor(max_workers=workers or workers_for(len(todo)))
        futs = {pool.submit(one, c): c for c in todo}
        pending = set(futs)
        try:
            while pending and not stopped.is_set():
                finished, pending = wait(pending, timeout=beat_s, return_when=FIRST_COMPLETED)
                for f in finished:
                    c = futs[f]
                    try:
                        c["mouth"] = f.result()
                        c.pop("mouth_error", None)
                        stats["rhubarb"] += 1
                    except (LipSyncError, OSError, ValueError) as e:
                        word_mouth(c, str(e))
                    except Exception as e:  # noqa: BLE001 — never fails the voice
                        word_mouth(c, f"lip sync broke ({type(e).__name__}: {str(e)[:120]})")
                    done += 1
                ask()
        finally:
            pool.shutdown(wait=not stopped.is_set(), cancel_futures=True)
        for c in todo:
            if "mouth" not in c:
                word_mouth(c, "stopped")
    if stopped.is_set():
        stats["stopped"] = True
    stats["seconds"] = round(clock() - t0, 2)
    return stats


def frames(cues, fps=30, offset=0):
    """Mouth cues -> [{from, to, shape}] in frames (as rig-core's visemesFromRhubarb)."""
    out = []
    for c in cues:
        a = int(round(c["start"] * fps)) + offset
        b = max(a + 1, int(round(c["end"] * fps)) + offset)
        if out and out[-1]["to"] > a:
            out[-1]["to"] = a
        if out and out[-1]["shape"] == c["value"] and out[-1]["to"] >= a:
            out[-1]["to"] = b
            continue
        out.append({"from": a, "to": b, "shape": c["value"]})
    return [v for v in out if v["to"] > v["from"]]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("install")
    i.add_argument("--dir")
    sub.add_parser("which")
    r = sub.add_parser("run")
    r.add_argument("audio")
    r.add_argument("--text")
    r.add_argument("--out")
    c = sub.add_parser("clips")
    c.add_argument("clips")
    c.add_argument("--jobs", help="the TTS jobs file (its lines' text helps Rhubarb)")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "install":
            install(a.dir)
            return 0
        if a.cmd == "which":
            exe = which()
            print(exe or f"Rhubarb {RHUBARB['version']} is not installed")
            return 0 if exe else 1
        if a.cmd == "run":
            cues = run_line(a.audio, a.text)
            text = json.dumps({"mouth": cues}, indent=1)
            if a.out:
                with open(a.out, "w", encoding="utf-8") as fh:
                    fh.write(text)
            print(json.dumps({"cues": len(cues), "shapes": sorted({x["value"] for x in cues})}))
            return 0
        with open(a.clips, encoding="utf-8") as fh:
            doc = json.load(fh)
        texts = {}
        if a.jobs:
            with open(a.jobs, encoding="utf-8") as fh:
                jobs = json.load(fh)
            for j in jobs.get("jobs", jobs if isinstance(jobs, list) else []):
                texts[j.get("line_id")] = j.get("text")
        stats = annotate(doc["clips"], texts, log=lambda m: print(m, file=sys.stderr))
        with open(a.clips, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=1)
        print(json.dumps(stats))
        return 0
    except LipSyncError as e:
        print(f"lipsync: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
