#!/usr/bin/env python3
"""Render jobs for a Studio sample (worker contract 24, §3.15 and §7): the
cloud prepares, a person's Mac or PC renders when its render agent is
online, and the cloud renders from the SAME prepared bundle when it is not
(or goes offline mid-render) — no new script, voice or SFX.

    python3 tools/render_job.py bundle --project kits/<kit> [--entry src/index.ts] --composition Sample --frames 0-899 \\
        [--fps 30] [--quality draft|final|best] [--vertical] [--audio $W/master.wav] [--props '{…}'] \\
        --out $W/bundle.tgz [--json $W/render.json] [--stats $W/stats/bundle.json]
    python3 tools/render_job.py create --bundle $W/bundle.tgz --sample $SAMPLE --claim $CLAIM \\
        [--channel $CH --guide-version N] [--json $W/job.json] [--stats $W/stats/upload.json]
    python3 tools/render_job.py wait --job <job_id> --sample $SAMPLE --claim $CLAIM [--download $W/sample.mp4] \\
        [--every 5] [--timeout 2700] [--json $W/wait.json] [--stats $W/stats/wait.json]
    python3 tools/render_job.py render-here --bundle $W/bundle.tgz --out $W/sample.mp4 --sample $SAMPLE --claim $CLAIM \\
        [--remotion-dir kits/<kit>] [--moved] [--json $W/render-here.json] [--stats $W/stats/render.json]

bundle — `npx remotion bundle <entry> --out-dir <tmp>/site` in the project
  (the kit or the sample's project), then bundle.tgz with render.json
  (`schema: "ytch.render/1"`: composition, fps, the frames of the 18–70 s
  window only, 1920×1080 composition (1080×1920 vertical) rendered at
  1280×720 for draft (Fast, scale 0.6667) or 1920×1080 for final and best (Best: crf 16, 20M), codec h264,
  webgl when the project imports three.js (tools/toolchain.py uses-3d),
  crf, video_bitrate (VideoToolbox), the Remotion version of the project),
  site/ and audio.wav (the mastered mix; none when nothing is heard).
create — the bundle's content hash: a bundle made before (asset_cache kind
  bundle) is not uploaded again; else upload_url kind=render_bundle + PUT,
  kept in the cache; then render_job_create. Exit 0 = a render agent takes
  it (then `wait`) · 10 = render here (no agent online) · 1 = failed.
wait — render_job_poll every --every seconds. Exit 0 = done (the agent
  uploaded the mp4; --download fetches it) · 10 = render here (the agent is
  offline or failed: the Hub moved the job to the cloud; the panel says
  "Moved to cloud") · 3 = STOP (a person cancelled, or a newer run took
  over) · 11 = the chosen computer could not render it (offline too long, its
  GPU off, a render error): Render on is the person's choice, so never the
  cloud — the sample fails with the answer's message (create answers
  target "none" the same way when no computer of theirs can take it) · 1 =
  the Hub could not be reached for a long time, or --timeout.
render-here — the same renderer as the agent, here:
  `node ytch-render-agent/bin/agent.mjs render <bundle> --out <mp4>
  --json-progress [--remotion-dir <dir>]`; its progress goes to the Hub
  (tools/progress.py sample … rendering, "Rendering in the cloud · frame n
  of N"). Exit 0 · 3 STOP (the child is stopped) · 1 the render failed.
Every subcommand's --stats is a timings file for tools/sample_timings.py.
"""
import argparse
import hashlib
import json
import re
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import asset_cache  # noqa: E402
import toolchain  # noqa: E402

SCHEMA = "ytch.render/1"
RENDER_HERE, STOP = 10, 3
COMPUTER_FAILED = 11   # the person chose a computer (Render on) and it cannot render: no cloud fallback, the sample fails
QUALITY = {   # quality -> scale, crf (CPU x264), video_bitrate (hardware encoders: Remotion refuses crf with them)
    "draft": {"scale": 0.6667, "crf": 20, "video_bitrate": "6M"},     # Fast: 720p
    "final": {"scale": 1.0, "crf": 18, "video_bitrate": "12M"},
    "best": {"scale": 1.0, "crf": 16, "video_bitrate": "20M"},        # Best (Quality unlock): 1080p, no banding on gradients and grain
}
AGENT = os.path.join(REPO, "ytch-render-agent", "bin", "agent.mjs")
REPORT_EVERY_S = 10.0


class Failed(Exception):
    pass


# ---------------------------------------------------------------- render.json and the bundle

def parse_frames(spec):
    a, _, b = str(spec).partition("-")
    lo, hi = int(a), int(b if b else a)
    if lo < 0 or hi < lo:
        raise ValueError(f'--frames "{spec}": first-last, e.g. 0-899')
    return [lo, hi]


def render_spec(composition, frames, fps=30, quality="draft", vertical=False, audio=True, remotion_version=None, props=None,
                webgl=False, depth=False):
    """render.json (§5 of the contract): the composition stays 1920×1080 (1080×1920 vertical); draft is rendered smaller.
    webgl: the project draws with three.js (the cloud then renders it with SwiftShader through ANGLE: same look, slower)."""
    if quality not in QUALITY:
        raise ValueError("quality is draft, final or best")
    q = QUALITY[quality]
    w, h = (1080, 1920) if vertical else (1920, 1080)
    ow, oh = (round(w * q["scale"] / 2) * 2, round(h * q["scale"] / 2) * 2)
    lo, hi = frames
    seconds = (hi - lo + 1) / fps
    if not 18 <= seconds <= 70.5:      # 6 Dec 2026 (Hub 063): a Studio sample is about 60 s (18–70 s)
        raise ValueError(f"the window is {seconds:.1f} s; a sample renders 18–70 s")
    return {"schema": SCHEMA, "composition": composition, "site": "site", "fps": fps, "frames": [lo, hi],
            "width": w, "height": h, "scale": q["scale"], "out_width": ow, "out_height": oh, "quality": quality,
            "codec": "h264", "crf": q["crf"], "video_bitrate": q["video_bitrate"], "audio": "audio.wav" if audio else None,
            "audio_bitrate": "192k", "remotion_version": remotion_version, "props": props or {}, "webgl": bool(webgl),
            "depth": bool(depth)}


DEPTH_RE = re.compile(r"<DepthSpace\b|preserve-3d|<DepthStage\b")


def uses_depth(project):
    """Does the project draw a real CSS 3D space (2.5D Depth)? The renderer then uses fewer browser tabs at once."""
    src = os.path.join(project, "src")
    for root, _dirs, files in os.walk(src if os.path.isdir(src) else project):
        if "node_modules" in root:
            continue
        for f in files:
            if f.endswith((".tsx", ".ts", ".jsx", ".js")):
                try:
                    with open(os.path.join(root, f), encoding="utf-8", errors="ignore") as fh:
                        if DEPTH_RE.search(fh.read()):
                            return True
                except OSError:
                    continue
    return False


def remotion_version(project):
    p = os.path.join(project, "node_modules", "remotion", "package.json")
    try:
        with open(p) as f:
            return json.load(f)["version"]
    except (OSError, ValueError, KeyError):
        raise Failed(f"Remotion is not installed in {project} (npm ci there first).")


def find_entry(project, entry=None):
    for e in ([entry] if entry else ["src/index.ts", "src/index.tsx", "src/index.js"]):
        if e and os.path.exists(os.path.join(project, e)):
            return e
    raise Failed(f"No Remotion entry point in {project} (src/index.ts); pass --entry.")


def run_cmd(cmd, cwd):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return p.returncode, (p.stdout + p.stderr)[-2000:]


def make_bundle(project, out, spec, audio=None, entry=None, run_fn=None):
    """`npx remotion bundle` → site/, + render.json + audio.wav → out (tar.gz). -> {"out", "hash", "bytes", "seconds"}."""
    run_fn = run_fn or run_cmd
    t0 = time.monotonic()
    entry = find_entry(project, entry)
    with tempfile.TemporaryDirectory(prefix="ytch-bundle-") as tmp:
        site = os.path.join(tmp, "site")
        code, log = run_fn(["npx", "remotion", "bundle", entry, "--out-dir", site], project)
        if code != 0 or not os.path.exists(os.path.join(site, "index.html")):
            raise Failed(f"remotion bundle failed (exit {code}): {log.strip()[-600:]}")
        with open(os.path.join(tmp, "render.json"), "w") as f:
            json.dump(spec, f, indent=1)
        if spec.get("audio"):
            if not audio or not os.path.exists(audio):
                raise Failed("render.json names audio.wav but no --audio file was given")
            dst = os.path.join(tmp, "audio.wav")
            if audio.lower().endswith(".wav"):
                shutil.copy(audio, dst)
            else:
                import mixdown
                subprocess.run([mixdown.ffmpeg(), "-v", "error", "-y", "-i", audio, "-c:a", "pcm_s24le", dst], check=True)
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        with tarfile.open(out, "w:gz") as tar:
            for name in ("render.json", "audio.wav", "site"):
                p = os.path.join(tmp, name)
                if os.path.exists(p):
                    tar.add(p, arcname=name)
    return {"out": out, "hash": bundle_hash(out), "bytes": os.path.getsize(out), "seconds": round(time.monotonic() - t0, 2)}


def bundle_hash(tgz):
    """The bundle's CONTENT hash (names and bytes of its files, not the tar's dates): the same project twice = one upload."""
    h = hashlib.sha256()
    with tarfile.open(tgz, "r:gz") as tar:
        for m in sorted((m for m in tar.getmembers() if m.isfile()), key=lambda m: m.name):
            h.update(m.name.encode() + b"\0")
            f = tar.extractfile(m)
            h.update(hashlib.sha256(f.read()).digest())
    return h.hexdigest()


def read_spec(tgz):
    with tarfile.open(tgz, "r:gz") as tar:
        return json.load(tar.extractfile("render.json"))


# ---------------------------------------------------------------- create

def create(bundle, sample, claim, channel=None, guide_version=None, hub_fn=None, put_fn=None):
    """-> {"job_id", "target", "render_here", "agent", "bundle_key", "bundle_hash", "uploaded", "upload_s"}."""
    hub_fn, put_fn = hub_fn or asset_cache.hub, put_fn or asset_cache.put_file
    spec = read_spec(bundle)
    digest = bundle_hash(bundle)
    hit = asset_cache.get("bundle", [digest], hub_fn).get(digest)
    t0 = time.monotonic()
    if hit:
        key, uploaded = hit["r2_key"], False
    else:
        args = {"file_name": f"bundle-{digest[:16]}.tgz", "kind": "render_bundle"}
        if channel:
            args["channel_id"] = channel
        u = hub_fn("upload_url", args)
        put_fn(u["signedUrl"], bundle, u["contentType"])
        key, uploaded = u["key"], True
        try:
            cache = {"hash": digest, "kind": "bundle", "r2_key": key, "bytes": os.path.getsize(bundle),
                     "meta": {"composition": spec.get("composition"), "frames": spec.get("frames"), "quality": spec.get("quality")}}
            if channel:
                cache["channel_id"] = channel
            if guide_version is not None:
                cache["guide_version"] = int(guide_version)
            hub_fn("asset_cache_put", cache)
        except Exception as e:  # noqa: BLE001 — the cache never stops the work
            print(f"render_job: the bundle was not kept in the cache ({e}); going on", file=sys.stderr)
    ans = hub_fn("render_job_create", {"sample_id": sample, "claim_id": claim, "bundle_key": key, "spec": spec}) or {}
    return dict(ans, bundle_key=key, bundle_hash=digest, uploaded=uploaded, upload_s=round(time.monotonic() - t0, 2))


# ---------------------------------------------------------------- wait (the handoff)

def wait(job, claim, hub_fn=None, sleep_fn=time.sleep, clock=time.monotonic, every=5.0, timeout=2700.0, max_misses=24):
    """Polls render_job_poll until done / render_here / stop. -> (exit code, answer)."""
    hub_fn = hub_fn or asset_cache.hub
    t0, misses = clock(), 0
    while True:
        try:
            ans = hub_fn("render_job_poll", {"job_id": job, "claim_id": claim}) or {}
            misses = 0
        except Exception as e:  # noqa: BLE001 — the Hub may blink; keep asking for a while
            misses += 1
            if misses >= max_misses:
                return 1, {"state": "error", "message": f"The Hub did not answer render_job_poll {misses} times ({e})."}
            sleep_fn(every)
            continue
        state = ans.get("state")
        if state == "done":
            return 0, ans
        if state == "render_here":
            return RENDER_HERE, ans
        if state == "stop":
            return STOP, ans
        if state == "failed":
            return COMPUTER_FAILED, ans
        if state != "waiting":
            return 1, {"state": "error", "message": f"render_job_poll answered an unknown state: {json.dumps(ans)[:300]}"}
        if clock() - t0 >= timeout:
            return 1, {"state": "error", "message": f"The render did not finish in {timeout / 60:.0f} minutes."}
        sleep_fn(every)


def download(url, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "caparison-hub-worker/1.0"})
    with urllib.request.urlopen(req, timeout=600) as r, open(path, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
    return path


# ---------------------------------------------------------------- render here

def popen(cmd):
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)


def agent_cmd(bundle, out, remotion_dir=None, node="node"):
    cmd = [node, AGENT, "render", bundle, "--out", out, "--json-progress"]
    if remotion_dir:
        cmd += ["--remotion-dir", remotion_dir]
    return cmd


def render_here(bundle, out, report_fn=None, remotion_dir=None, popen_fn=None, clock=time.monotonic, label="Rendering in the cloud"):
    """Runs the agent's renderer here. report_fn(part, detail) -> "stop" to stop. -> (exit code, final answer)."""
    popen_fn = popen_fn or popen
    t0 = clock()
    proc = popen_fn(agent_cmd(bundle, out, remotion_dir))
    last_t, last_phase, final = None, None, None
    if report_fn and report_fn(0.0, f"{label} · starting") == "stop":
        proc.kill()
        return STOP, {"stopped": True}
    for line in proc.stdout:
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        if msg.get("done"):
            final = msg
            continue
        phase, pct = msg.get("phase"), msg.get("percent")
        due = last_t is None or clock() - last_t >= REPORT_EVERY_S or phase != last_phase
        if report_fn and due and (pct is not None or phase != last_phase):
            part = max(0.0, min(1.0, float(pct) / 100)) if pct is not None else 0.0
            detail = f"{label} · {msg.get('detail') or phase}"[:200]
            last_t, last_phase = clock(), phase
            if report_fn(part, detail) == "stop":
                proc.kill()
                proc.wait()
                return STOP, {"stopped": True}
    code = proc.wait()
    err = ""
    if getattr(proc, "stderr", None) is not None:
        try:
            err = proc.stderr.read()[-800:]
        except (OSError, ValueError):
            err = ""
    if code != 0 or not final:
        return 1, {"error": f"The render failed here (exit {code}): {err.strip() or 'no output'}"}
    final = dict(final, where="cloud", wall_s=round(clock() - t0, 2))
    if report_fn:
        report_fn(1.0, f"{label} · done")
    return 0, final


# ---------------------------------------------------------------- CLI

def _dump(obj, path):
    if path:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=1, ensure_ascii=False)


def _report_fn(sample, claim, progress=None):
    if not (sample and claim):
        return None
    if progress is None:
        import progress as progress

    def fn(part, detail):
        ans = progress.report_sample(sample, claim, "rendering", part, detail)
        if isinstance(ans, dict) and ans.get("stop") is True:
            print(json.dumps(ans))
            return "stop"
        return None
    return fn


def main(argv=None, hub_fn=None, put_fn=None, run_fn=None, popen_fn=None, sleep_fn=time.sleep, download_fn=None, progress=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("bundle")
    b.add_argument("--project", required=True)
    b.add_argument("--entry")
    b.add_argument("--composition", default="Sample")
    b.add_argument("--frames", required=True)
    b.add_argument("--fps", type=int, default=30)
    b.add_argument("--quality", choices=tuple(QUALITY), default="draft")
    b.add_argument("--vertical", action="store_true")
    b.add_argument("--audio")
    b.add_argument("--props")
    b.add_argument("--out", required=True)
    c = sub.add_parser("create")
    c.add_argument("--bundle", required=True)
    c.add_argument("--channel")
    c.add_argument("--guide-version", dest="guide_version", type=int)
    w = sub.add_parser("wait")
    w.add_argument("--job", required=True)
    w.add_argument("--download")
    w.add_argument("--every", type=float, default=5.0)
    w.add_argument("--timeout", type=float, default=2700.0)
    r = sub.add_parser("render-here")
    r.add_argument("--bundle", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--remotion-dir", dest="remotion_dir")
    r.add_argument("--moved", action="store_true", help="the job moved here from an agent (the progress detail says so)")
    for p in (b, c, w, r):
        p.add_argument("--json")
        p.add_argument("--stats")
    for p in (c, w, r):
        p.add_argument("--sample", required=p is not r)
        p.add_argument("--claim", required=p is not r)
    a = ap.parse_args(argv)

    try:
        if a.cmd == "bundle":
            spec = render_spec(a.composition, parse_frames(a.frames), a.fps, a.quality, a.vertical, audio=bool(a.audio),
                               remotion_version=remotion_version(a.project), props=json.loads(a.props) if a.props else None,
                               webgl=bool(toolchain.uses_3d(a.project)), depth=uses_depth(a.project))
            res = make_bundle(a.project, a.out, spec, a.audio, a.entry, run_fn)
            _dump(spec, a.json)
            _dump({"bundle_s": res["seconds"], "bundle_bytes": res["bytes"]}, a.stats)
            print(json.dumps(dict(res, spec=spec), indent=1))
            return 0
        if a.cmd == "create":
            res = create(a.bundle, a.sample, a.claim, a.channel, a.guide_version, hub_fn, put_fn)
            _dump(res, a.json)
            _dump({"upload_bundle_s": res["upload_s"], "bundle_cached": not res["uploaded"], "target": res.get("target")}, a.stats)
            print(json.dumps(res, indent=1))
            if res.get("target") == "none":
                return COMPUTER_FAILED
            return RENDER_HERE if res.get("render_here") or res.get("target") == "cloud" else 0
        if a.cmd == "wait":
            t0 = time.monotonic()
            code, ans = wait(a.job, a.claim, hub_fn, sleep_fn, every=a.every, timeout=a.timeout)
            if code == 0 and a.download:
                (download_fn or download)(ans["output_url"], a.download)
                ans = dict(ans, file=a.download)
            _dump(ans, a.json)
            _dump({"wait_s": round(time.monotonic() - t0, 2), "where": ans.get("where") or ("cloud" if code == RENDER_HERE else None),
                   "moved": bool(ans.get("moved")), "moved_reason": ans.get("reason"), "agent_timings": ans.get("timings")}, a.stats)
            print(json.dumps(ans, indent=1))
            return code
        label = "Moved to cloud · rendering" if a.moved else "Rendering in the cloud"
        code, ans = render_here(a.bundle, a.out, _report_fn(a.sample, a.claim, progress), a.remotion_dir, popen_fn, label=label)
        _dump(ans, a.json)
        if code == 0:
            _dump({"where": "cloud", "moved": a.moved, "render_s": ans.get("wall_s"), "render_timings": ans.get("timings")}, a.stats)
        print(json.dumps(ans, indent=1))
        return code
    except (Failed, ValueError) as e:
        print(json.dumps({"error": str(e)}))
        return 1
    except RuntimeError as e:                             # bin/hub refused (its message is plain)
        print(json.dumps({"error": str(e)}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
