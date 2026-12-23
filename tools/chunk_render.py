#!/usr/bin/env python3
"""A video's render, chunk by chunk, on the person's computer or here in the cloud (Snowy Studio, 021).

    python3 tools/chunk_render.py bundle --project <remotion project> --composition <id> --frames 0-8999 \\
        --episode-id <id> [--fps 30] [--quality final|best] [--vertical] [--entry src/index.ts] [--webgl] \\
        [--out work/render/bundle.json]
    python3 tools/chunk_render.py chunk --bundle-json work/render/bundle.json --episode-id <id> --frames 0-1499 \\
        --out work/render/chunk-01.mp4

bundle — `npx remotion bundle` once for the whole video (render.json names every frame, no audio: the sound is
  mixed and muxed at the end), a tar.gz kept in the asset cache by its content hash (the same source twice = one
  upload). Writes {bundle, bundle_url, hash, frames} to --out.
chunk — asks the Hub where this video renders (render_place):
  computer → an agent job of kind `render` {bundle_url, frames}; waits, prints its progress; the computer's MP4
             is downloaded to --out. The computer goes away mid-chunk (no sign of it for 90 s) → the job is
             cancelled, the Hub moves the video to the cloud, and this chunk renders here. A chunk the computer
             sends back drawn as a repeated grid (a render agent older than 1.2.0 on a 2.5D Depth video draws
             one 3D space in several tabs) also renders here; the video stays on the computer.
  cloud    → renders here with the same renderer the computer uses (ytch-render-agent render), so every chunk
             looks the same wherever it was made.
  A video that moved to the cloud stays there until the person asks for their computer again (the Hub asks them).
  Prints {"where", "moved", "seconds", "out"}. Exit 0 · 1 failed.
"""
import argparse
import functools
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import asset_cache  # noqa: E402
import render_job as rj  # noqa: E402
import toolchain  # noqa: E402
from fetch_url import download_to  # noqa: E402

GONE_AFTER_S = 90          # no sign of the computer this long during a chunk → the cloud takes it
POLL_S = 5


class Failed(Exception):
    pass


def hub(tool, args):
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


def chunk_spec(composition, frames, fps=30, quality="final", vertical=False, remotion_version=None, webgl=False, depth=False):
    """render.json for a whole video (frames = every frame; each chunk job narrows it). No audio."""
    q = rj.QUALITY[quality]
    w, h = (1080, 1920) if vertical else (1920, 1080)
    return {"schema": rj.SCHEMA, "composition": composition, "site": "site", "fps": fps, "frames": list(frames),
            "width": w, "height": h, "scale": q["scale"], "out_width": round(w * q["scale"] / 2) * 2,
            "out_height": round(h * q["scale"] / 2) * 2, "quality": quality, "codec": "h264", "crf": q["crf"],
            "video_bitrate": q["video_bitrate"], "audio": None, "audio_bitrate": "192k",
            "remotion_version": remotion_version, "props": {}, "webgl": bool(webgl),
            # 3 Dec 2026: a 2.5D Depth video renders with few tabs and swangle (it was missing here: cloud chunks came
            # out as a 3 x 3 grid)
            "depth": bool(depth)}


def make_bundle(project, composition, frames, out_json, episode_id, fps=30, quality="final", vertical=False, entry=None,
                webgl=False, hub_fn=None, put_fn=None, bundle_fn=None):
    hub_fn, put_fn = hub_fn or hub, put_fn or asset_cache.put_file
    spec = chunk_spec(composition, frames, fps, quality, vertical, rj.remotion_version(project) if not bundle_fn else None,
                      webgl or bool(os.path.isdir(project) and toolchain.uses_3d(project)),      # Look: 3D needs no flag
                      rj.uses_depth(project) if os.path.isdir(project) else False)
    tgz = os.path.join(os.path.dirname(os.path.abspath(out_json)), "bundle.tgz")
    (bundle_fn or rj.make_bundle)(project, tgz, spec, None, entry)
    digest = rj.bundle_hash(tgz)
    hit = asset_cache.get("bundle", [digest], hub_fn).get(digest)
    if hit:
        url = hit.get("r2_url") or hit.get("url")
    else:
        u = hub_fn("upload_url", {"file_name": f"bundle-{digest[:16]}.tgz", "kind": "render_bundle", "episode_id": episode_id})
        put_fn(u["signedUrl"], tgz, u["contentType"])
        url = u["publicUrl"]
        try:
            hub_fn("asset_cache_put", {"hash": digest, "kind": "bundle", "r2_key": u["key"], "bytes": os.path.getsize(tgz),
                                       "meta": {"composition": composition, "frames": list(frames), "quality": quality}})
        except Exception as e:  # noqa: BLE001 — the cache never stops the work
            print(f"chunk_render: the bundle was not kept in the cache ({e}); going on", file=sys.stderr)
    info = {"bundle": tgz, "bundle_url": url, "hash": digest, "frames": list(frames), "composition": composition}
    with open(out_json, "w") as f:
        json.dump(info, f, indent=1)
    return info


def download(url, path):
    # 5 Dec 2026: with a browser-like User-Agent, retries and curl last (Cloudflare answered urllib's own with 403)
    download_to(url, path, timeout=600)


def on_computer(bundle_url, frames, out, hub_fn=None, sleep_fn=time.sleep, clock=time.monotonic, download_fn=None, log=print,
                episode_id=None):
    """-> True (the computer made it) | False (it went away: render here).
    6 Dec 2026 (Hub 061): with episode_id the chunk goes to the video's own computer (the one the person works on)."""
    hub_fn, download_fn = hub_fn or hub, download_fn or download
    inp = {"bundle_url": bundle_url, "frames": list(frames)}
    if episode_id:
        inp["episode_id"] = episode_id
    try:
        job = hub_fn("agent_job_create", {"kind": "render", "input": inp})
    except RuntimeError as e:
        if "No computer is online" in str(e):
            return False
        raise
    job_id, seen_at, last_pct = job["job_id"], clock(), None
    while True:
        st = hub_fn("agent_job_get", {"job_id": job_id}) or {}
        if st.get("status") == "done":
            download_fn((st.get("output") or {})["url"], out)
            return True
        if st.get("status") in ("failed", "cancelled"):
            log(f"chunk_render: the computer could not render frames {frames[0]}-{frames[1]} ({st.get('error')}); rendering here")
            return False
        if st.get("agent_online") or (st.get("status") == "queued" and st.get("computer_online")):
            seen_at = clock()
        elif clock() - seen_at > GONE_AFTER_S:
            hub_fn("agent_job_cancel", {"job_id": job_id})
            log("chunk_render: the computer went away; this chunk and the rest render in the cloud")
            return False
        pct = (st.get("progress") or {}).get("percent")
        if pct is not None and pct != last_pct:
            log(f"chunk_render: on the computer, frames {frames[0]}-{frames[1]}: {pct}%")
            last_pct = pct
        sleep_fn(POLL_S)


def here(bundle_tgz, frames, out, render_fn=None):
    """Render this chunk here, with the computer's own renderer (the bundle's render.json narrowed to the chunk)."""
    with tempfile.TemporaryDirectory(prefix="cs-chunk-") as tmp:
        with tarfile.open(bundle_tgz, "r:gz") as tar:
            tar.extractall(tmp)  # noqa: S202 — our own bundle
        spec_file = os.path.join(tmp, "render.json")
        with open(spec_file) as f:
            spec = json.load(f)
        spec["frames"] = list(frames)
        with open(spec_file, "w") as f:
            json.dump(spec, f)
        code, final = (render_fn or rj.render_here)(tmp, out, None, None, None, time.monotonic, "Rendering in the cloud")
        if code != 0:
            raise Failed((final or {}).get("error") or "the render failed here")


def tiled_frames(path):
    """The computer's frames drawn as a repeated grid (tools/tile_check.py); [] when there is nothing to look at or
    the check cannot run (it never stops the work: QC's render.tiled gate looks at the whole video again)."""
    if not os.path.exists(path):
        return []
    try:
        import tile_check
        return tile_check.check_video(path)
    except Exception as e:  # noqa: BLE001
        print(f"chunk_render: could not look for tiled frames ({e}); going on", file=sys.stderr)
        return []


def chunk(bundle_json, episode_id, frames, out, hub_fn=None, computer_fn=None, here_fn=None, clock=time.monotonic,
          check_fn=None):
    hub_fn = hub_fn or hub
    with open(bundle_json) as f:
        b = json.load(f)
    t0 = clock()
    place = hub_fn("render_place", {"episode_id": episode_id}) or {}
    where, moved = place.get("place", "cloud"), bool(place.get("moved"))
    tiled = 0
    if where == "computer":
        if (computer_fn or functools.partial(on_computer, episode_id=episode_id))(b["bundle_url"], frames, out):
            bad = (check_fn or tiled_frames)(out)
            if not bad:
                return {"where": "computer", "moved": moved, "seconds": round(clock() - t0, 1), "out": out}
            # 4 Dec 2026: the Bezos video came out tiled. An agent older than 1.2.0 still draws a Depth video in
            # several tabs of one browser; this renderer (one tab per browser) draws the chunk again here.
            tiled = len(bad)
            print(f"chunk_render: the computer's frames {frames[0]}-{frames[1]} came out tiled ({tiled} checked frames, "
                  f"first at {bad[0]['t']} s, {bad[0]['repeat']}); rendering them here. Update the render agent on "
                  "the computer to 1.2.0 or newer.", file=sys.stderr)
        else:
            place = hub_fn("render_place", {"episode_id": episode_id}) or {}  # the Hub notes the move to the cloud
            moved = True
        where = "cloud"
    if not os.path.exists(b.get("bundle") or ""):
        download(b["bundle_url"], b["bundle"])                                   # a later run: fetch the bundle again
    (here_fn or here)(b["bundle"], frames, out)
    res = {"where": "cloud", "moved": moved, "seconds": round(clock() - t0, 1), "out": out}
    if tiled:
        res["tiled_on_computer"] = tiled
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("bundle")
    b.add_argument("--project", required=True)
    b.add_argument("--composition", required=True)
    b.add_argument("--frames", required=True)
    b.add_argument("--episode-id", required=True)
    b.add_argument("--fps", type=int, default=30)
    b.add_argument("--quality", default="final", choices=sorted(rj.QUALITY))
    b.add_argument("--vertical", action="store_true")
    b.add_argument("--webgl", action="store_true")
    b.add_argument("--entry")
    b.add_argument("--out", default=os.path.join(REPO, "work", "render", "bundle.json"))
    c = sub.add_parser("chunk")
    c.add_argument("--bundle-json", default=os.path.join(REPO, "work", "render", "bundle.json"))
    c.add_argument("--episode-id", required=True)
    c.add_argument("--frames", required=True)
    c.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "bundle":
            os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
            res = make_bundle(a.project, a.composition, rj.parse_frames(a.frames), a.out, a.episode_id, a.fps, a.quality,
                              a.vertical, a.entry, a.webgl)
        else:
            res = chunk(a.bundle_json, a.episode_id, rj.parse_frames(a.frames), a.out)
    except (Failed, rj.Failed, RuntimeError, OSError, ValueError) as e:
        print(json.dumps({"error": str(e)[:600]}))
        return 1
    print(json.dumps(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
