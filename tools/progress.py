#!/usr/bin/env python3
"""tools/progress.py — progress and cancel for the Studio runs (worker
contract 22, docs/WORKER_CONTRACT.md §3.13; contracts 23 and 24, §3.14 and §3.15: samples).
Every Hub call goes through bin/hub.

    python3 tools/progress.py ref REF CLAIM STEP [--part 0.5] [--detail "12 of 30 shots"]
    python3 tools/progress.py download URL OUT --ref REF --claim CLAIM [--size BYTES] [--every 15]
    python3 tools/progress.py session SID STEP [--percent 40] [--detail "Rosa"]
    python3 tools/progress.py sample SAMPLE CLAIM STEP [--part 0.5] [--detail "Rosa · 2 of 4 lines"]

ref       a reference analysis's step (reference_progress). The percent sent
          is of the WHOLE analysis: the step's start, plus --part (0–1) of
          its share (STEPS below), so the bar only moves forward.
download  streams the reference video to OUT (any size, never into memory),
          reporting "downloading" with the bytes done about every --every
          seconds, and checks for a cancel each time. Up to 3 tries; a broken
          download resumes where it stopped when the server allows it.
session   what Claude is doing in a Studio chat (studio_progress; a heartbeat).
sample    a Studio sample's step (sample_progress, contract 23): the percent
          sent is of the WHOLE sample (SAMPLE_STEPS below), like ref.

Exit codes:
    0  go on
    3  STOP — a person cancelled or removed the reference (or cancelled the
       sample), a newer run took over, or the chat ended. Delete every local copy, save nothing,
       finish the run (not a failure). The Hub's answer is printed.
    1  the download failed after 3 tries (the partial file is deleted)
    2  wrong arguments
A Hub call that fails (network, a Hub before v23) never stops the work: a
warning goes to stderr and the exit code is 0. An empty CLAIM (a Hub before
v23 answers no claim_id) skips the report.
Python 3 standard library only.
"""
import argparse
import http.client
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STOP = 3

# A reference analysis's steps: (step, starts at %, ends at %) of the whole analysis.
STEPS = [
    ("downloading", 0, 30),
    ("measuring_cuts", 30, 55),
    ("sampling_frames", 55, 70),
    ("measuring_hook", 70, 80),
    ("measuring_sound", 80, 90),
    ("writing_analysis", 90, 100),
]
SESSION_STEPS = ("reading", "looking", "checking_guide", "searching_voices", "writing_reply")
# A Studio sample's steps (contract 24; contract 23 had no sound or checking):
# (step, starts at %, ends at %) of the whole sample. The Hub (v25) records
# each step's time on the sample from these calls and mirrors a render
# agent's progress into rendering (65 + percent x 0.25).
SAMPLE_STEPS = [
    ("writing_script", 0, 10),
    ("voicing", 10, 30),
    ("sound", 30, 40),
    ("building", 40, 65),
    ("rendering", 65, 90),
    ("checking", 90, 95),
    ("uploading", 95, 100),
]
CHUNK = 1024 * 1024
TRIES = 3


def percent_of(step, part=0.0, steps=None):
    """The whole run's percent at `part` (0–1) of `step` (a reference analysis's STEPS, or SAMPLE_STEPS)."""
    steps = steps or STEPS
    for name, lo, hi in steps:
        if name == step:
            part = min(1.0, max(0.0, float(part or 0)))
            return int(round(lo + part * (hi - lo)))
    raise ValueError(f"step must be one of: {', '.join(s for s, _, _ in steps)}")


def fmt_size(n):
    """1234567890 → "1.2 GB", 820000000 → "820 MB", 5000 → "5 KB"."""
    n = float(n or 0)
    for unit, size in (("GB", 1e9), ("MB", 1e6), ("KB", 1e3)):
        if n >= size:
            v = n / size
            return f"{v:.1f} {unit}" if v < 10 and unit == "GB" else f"{v:.0f} {unit}"
    return f"{int(n)} B"


def hub(tool, args):
    """One bin/hub call (as one JSON object, so a detail like "42" stays text).
    The answer, or None when the call failed (a warning on stderr)."""
    cmd = [os.environ.get("HUB_BIN", os.path.join(REPO, "bin", "hub")), tool, json.dumps(args)]
    env = dict(os.environ, HUB_RETRIES=os.environ.get("HUB_RETRIES", "2"))
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=180, env=env)
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"progress: bin/hub {tool} did not answer ({e}); going on", file=sys.stderr)
        return None
    if p.returncode != 0:
        print(f"progress: bin/hub {tool} failed; going on: {p.stdout.strip()[:500]}", file=sys.stderr)
        return None
    try:
        return json.loads(p.stdout)
    except json.JSONDecodeError:
        print(f"progress: bin/hub {tool} answered no JSON; going on", file=sys.stderr)
        return None


def report_ref(ref, claim, step, part=0.0, detail=None):
    """reference_progress; the Hub's answer (or None)."""
    args = {"reference_id": ref, "claim_id": claim, "step": step, "percent": percent_of(step, part)}
    if detail:
        args["detail"] = str(detail)[:200]
    return hub("reference_progress", args)


def report_sample(sample, claim, step, part=0.0, detail=None):
    """sample_progress; the Hub's answer (or None)."""
    args = {"sample_id": sample, "claim_id": claim, "step": step, "percent": percent_of(step, part, SAMPLE_STEPS)}
    if detail:
        args["detail"] = str(detail)[:200]
    return hub("sample_progress", args)


def _stopped(answer):
    return isinstance(answer, dict) and answer.get("stop") is True


def download(url, out, ref=None, claim=None, size=None, every=15.0, report=None, opener=None, clock=time.monotonic,
             sleep=time.sleep, chunk=CHUNK):
    """Streams url to out. 0 = done, STOP = told to stop (out deleted), 1 = failed (out deleted).
    report(part, detail) → the Hub's answer; default: reference_progress "downloading"."""
    opener = opener or urllib.request.urlopen
    if report is None:
        def report(part, detail):
            return report_ref(ref, claim, "downloading", part, detail) if claim else None
    total = int(size) if size else None
    got = 0
    last_error = None

    def stop(answer):
        if _stopped(answer):
            print(json.dumps(answer))
            if os.path.exists(out):
                os.remove(out)
            return True
        return False

    if stop(report(0.0, f"0 of {fmt_size(total)}" if total else None)):
        return STOP
    if os.path.exists(out):
        os.remove(out)
    for attempt in range(TRIES):
        req = urllib.request.Request(url, headers={"Range": f"bytes={got}-"} if got else {})
        try:
            with opener(req, timeout=60) as resp:
                status = getattr(resp, "status", 200)
                if got and status != 206:
                    got = 0                                  # the server cannot resume: start over
                length = resp.headers.get("Content-Length")
                if length and length.isdigit():
                    total = got + int(length) if status == 206 else int(length)
                last = clock()
                with open(out, "ab" if got else "wb") as f:
                    while True:
                        buf = resp.read(chunk)
                        if not buf:
                            break
                        f.write(buf)
                        got += len(buf)
                        if clock() - last >= every:
                            last = clock()
                            part = got / total if total else 0.0
                            detail = f"{fmt_size(got)} of {fmt_size(total)}" if total else fmt_size(got)
                            if stop(report(part, detail)):
                                return STOP
            if total and got < total:
                raise ConnectionError(f"the connection closed at {got} of {total} bytes")
            if stop(report(1.0, fmt_size(got))):
                return STOP
            return 0
        except (urllib.error.URLError, socket.timeout, ConnectionError, http.client.IncompleteRead, OSError) as e:
            last_error = e
            if attempt < TRIES - 1:
                sleep(5 * (attempt + 1))
    if os.path.exists(out):
        os.remove(out)
    print(json.dumps({"error": f"The download failed {TRIES} times: {last_error}"}))
    return 1


def main(argv=None):
    ap = argparse.ArgumentParser(prog="tools/progress.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("ref"); r.add_argument("ref"); r.add_argument("claim"); r.add_argument("step", choices=[s for s, _, _ in STEPS])
    r.add_argument("--part", type=float, default=0.0); r.add_argument("--detail")
    d = sub.add_parser("download"); d.add_argument("url"); d.add_argument("out")
    d.add_argument("--ref", required=True); d.add_argument("--claim", default=""); d.add_argument("--size", type=int)
    d.add_argument("--every", type=float, default=15.0)
    sm = sub.add_parser("sample"); sm.add_argument("sample"); sm.add_argument("claim"); sm.add_argument("step", choices=[s for s, _, _ in SAMPLE_STEPS])
    sm.add_argument("--part", type=float, default=0.0); sm.add_argument("--detail")
    s = sub.add_parser("session"); s.add_argument("sid"); s.add_argument("step", choices=SESSION_STEPS)
    s.add_argument("--percent", type=float); s.add_argument("--detail")
    a = ap.parse_args(argv)

    if a.cmd == "ref":
        if not a.claim:
            print(json.dumps({"skipped": "no claim_id (a Hub before v23): no progress reported"}))
            return 0
        answer = report_ref(a.ref, a.claim, a.step, a.part, a.detail)
        print(json.dumps(answer if answer is not None else {"warning": "progress not reported; going on"}))
        return STOP if _stopped(answer) else 0
    if a.cmd == "sample":
        answer = report_sample(a.sample, a.claim, a.step, a.part, a.detail)
        print(json.dumps(answer if answer is not None else {"warning": "progress not reported; going on"}))
        return STOP if _stopped(answer) else 0
    if a.cmd == "download":
        return download(a.url, a.out, a.ref, a.claim or None, a.size, a.every)
    args = {"session_id": a.sid, "step": a.step}
    if a.percent is not None:
        args["percent"] = a.percent
    if a.detail:
        args["detail"] = a.detail[:200]
    answer = hub("studio_progress", args)
    print(json.dumps(answer if answer is not None else {"warning": "progress not reported; going on"}))
    return STOP if _stopped(answer) else 0


if __name__ == "__main__":
    sys.exit(main())
