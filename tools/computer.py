"""The person's own computer does heavy work for the worker (Channel Studio, 017 agent jobs).

run(kind, input) asks the render agent on the person's computer to do one job (tts, transcribe, clap_text,
clap_audio) and waits for its answer. -> the job's output dict, or None when no computer is online or the Hub
cannot be asked (the caller then does it here, if it can). A job the computer took and failed raises RuntimeError.
"""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
_offline = {"seen": False}          # one "no computer" answer per run is enough: do not ask again


def _hub(tool, args):
    p = subprocess.run([sys.executable, os.path.join(REPO, "bin", "hub"), tool, json.dumps(args)],
                       capture_output=True, text=True, env={**os.environ, "HUB_RETRIES": "3"})
    try:
        ans = json.loads(p.stdout or "null")
    except ValueError:
        ans = None
    if p.returncode != 0:
        err = (ans or {}).get("error") if isinstance(ans, dict) else None
        raise RuntimeError(err or (p.stdout or p.stderr or "bin/hub failed").strip()[-300:])
    return ans


def run(kind, job_input, wait_s=600, poll_s=1.0):
    if _offline["seen"]:
        return None
    try:
        made = _hub("agent_job_create", {"kind": kind, "input": job_input})
    except (RuntimeError, OSError) as e:          # no computer online, or the Hub cannot be asked: do it here
        if "No computer is online" not in str(e):
            print(f"computer: {kind} not sent ({str(e)[:160]}); doing it here", file=sys.stderr)
        _offline["seen"] = True
        return None
    job_id, t0 = made["job_id"], time.monotonic()
    while True:
        st = _hub("agent_job_get", {"job_id": job_id}) or {}
        if st.get("status") == "done":
            return st.get("output") or {}
        if st.get("status") == "failed":
            raise RuntimeError(st.get("error") or f"The computer could not do the {kind} job.")
        if time.monotonic() - t0 > wait_s:
            raise RuntimeError(f"The computer did not finish the {kind} job within {wait_s // 60} minutes (is it asleep?).")
        time.sleep(poll_s)
