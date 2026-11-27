#!/usr/bin/env python3
"""Measure how a reference video is cut, coloured and moved.

    python3 tools/analyze_video.py <video> <out_dir> [--analysis-fps 12] [--max-shot-frames 300]

Writes to <out_dir>:
    report.json            every number below
    shots/shot_NNN.jpg     one frame from the middle of each shot (full size)
    peaks/peak_NN_MM.jpg   8 frames per second for 1 second around each of the
                           10 biggest motion peaks
    contact_sheet_NN.jpg   the shot frames in a labelled grid (60 per sheet)

report.json holds: duration, fps, size; cut times; shots (start, end,
length, rough camera move, a 6-colour palette); average shot length; cuts
per minute; motion energy per second; the motion peaks; an overall palette.

Packages: imageio-ffmpeg, opencv-python-headless, numpy (nothing else).
The numbers are rough on purpose: they describe a style, not a frame-exact edit.
"""
import argparse
import json
import math
import os
import subprocess
import sys

import cv2
import imageio_ffmpeg
import numpy as np

ANALYSIS_WIDTH = 320      # frames are decoded at this width for measuring
FLOW_WIDTH = 160          # optical flow runs on an even smaller copy
PALETTE_W = 96            # colours are measured on a tiny copy
CUT_DISTANCE = 0.45       # 1 - histogram correlation above this = a cut
MIN_SHOT_S = 0.3          # cuts closer than this are merged
PALETTE_K = 6
PEAKS = 10
PEAK_FPS = 8
SHEET_COLS = 6
SHEET_PER_PAGE = 60
THUMB_W = 320


def probe(path):
    """Source size, fps and duration from ffmpeg's own header parse."""
    gen = imageio_ffmpeg.read_frames(path)
    meta = gen.__next__()
    gen.close()
    w, h = meta["size"]
    fps = float(meta.get("fps") or 0) or 25.0
    duration = float(meta.get("duration") or 0)
    if duration <= 0:
        _, secs = imageio_ffmpeg.count_frames_and_secs(path)
        duration = float(secs)
    return int(w), int(h), fps, duration


def decode(path, width, height, fps):
    """Yields (time_s, rgb ndarray) at `fps`, scaled to width x height."""
    gen = imageio_ffmpeg.read_frames(
        path, output_params=["-vf", f"fps={fps},scale={width}:{height}"],
    )
    gen.__next__()  # meta
    expected = width * height * 3
    i = 0
    for raw in gen:
        if len(raw) != expected:
            raise RuntimeError(f"Frame {i} has {len(raw)} bytes, expected {expected}.")
        yield i / fps, np.frombuffer(raw, dtype=np.uint8).reshape(height, width, 3)
        i += 1


def hs_hist(rgb):
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    h = cv2.calcHist([hsv], [0, 1], None, [32, 32], [0, 180, 0, 256])
    cv2.normalize(h, h)
    return h


def palette(pixels_rgb, k=PALETTE_K):
    """k-means colours, biggest share first: [{hex, share}]."""
    px = pixels_rgb.reshape(-1, 3).astype(np.float32)
    if len(px) > 20000:
        px = px[np.random.default_rng(0).choice(len(px), 20000, replace=False)]
    k = min(k, len(np.unique(px, axis=0)))
    if k < 1:
        return []
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0)
    _, labels, centers = cv2.kmeans(px, k, None, criteria, 3, cv2.KMEANS_PP_CENTERS)
    counts = np.bincount(labels.flatten(), minlength=k)
    order = np.argsort(-counts)
    out = []
    for j in order:
        r, g, b = (int(round(c)) for c in centers[j])
        out.append({"hex": f"#{r:02X}{g:02X}{b:02X}", "share": round(float(counts[j]) / float(counts.sum()), 3)})
    return out


def motion_energy(prev_gray, gray):
    """Mean dense optical-flow magnitude: how much is moving, camera or not."""
    flow = cv2.calcOpticalFlowFarneback(prev_gray, gray, None, 0.5, 3, 15, 3, 5, 1.2, 0)
    return float(np.sqrt(flow[..., 0] ** 2 + flow[..., 1] ** 2).mean())


def global_motion(prev_gray, gray):
    """Camera motion between two frames from tracked corners (RANSAC similarity):
    (dx, dy) of the image centre in pixels, and log(scale). Flat cartoon areas
    have no texture, so a dense-flow median would read ~0 even on a pan."""
    pts = cv2.goodFeaturesToTrack(prev_gray, 300, 0.01, 6)
    if pts is None or len(pts) < 8:
        return 0.0, 0.0, 0.0
    nxt, st, _ = cv2.calcOpticalFlowPyrLK(prev_gray, gray, pts, None)
    ok = st.reshape(-1) == 1
    if ok.sum() < 8:
        return 0.0, 0.0, 0.0
    m, _ = cv2.estimateAffinePartial2D(pts[ok], nxt[ok], method=cv2.RANSAC, ransacReprojThreshold=2.0)
    if m is None:
        return 0.0, 0.0, 0.0
    h, w = gray.shape
    c = np.array([(w - 1) / 2.0, (h - 1) / 2.0, 1.0])
    moved = m @ c
    scale = math.hypot(m[0, 0], m[1, 0])
    return float(moved[0] - c[0]), float(moved[1] - c[1]), float(math.log(max(scale, 1e-6)))


def camera_label(total_dx, total_dy, total_log_scale, width):
    """Rough camera move for a whole shot from summed frame-to-frame motion."""
    if abs(total_log_scale) > 0.03:                      # > ~3 % size change
        return "zoom in" if total_log_scale > 0 else "zoom out"
    if max(abs(total_dx), abs(total_dy)) > 0.04 * width:  # > 4 % of the frame
        # Content moving left means the camera pans right.
        if abs(total_dx) >= abs(total_dy):
            return "pan right" if total_dx < 0 else "pan left"
        return "tilt down" if total_dy < 0 else "tilt up"
    return "static"


def ffmpeg_frames(ffmpeg, src, out_pattern, start, duration=None, fps=None, single=False):
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{max(0.0, start):.3f}", "-i", src]
    if single:
        cmd += ["-frames:v", "1"]
    if duration is not None:
        cmd += ["-t", f"{duration:.3f}"]
    if fps is not None:
        cmd += ["-vf", f"fps={fps}"]
    cmd += ["-q:v", "3", out_pattern]
    subprocess.run(cmd, check=True)


def contact_sheets(shot_files, shots, out_dir):
    pages = []
    for p in range(0, len(shot_files), SHEET_PER_PAGE):
        tiles = []
        for f, s in zip(shot_files[p:p + SHEET_PER_PAGE], shots[p:p + SHEET_PER_PAGE]):
            img = cv2.imread(f)
            if img is None:
                continue
            h = int(round(img.shape[0] * THUMB_W / img.shape[1]))
            t = cv2.resize(img, (THUMB_W, h), interpolation=cv2.INTER_AREA)
            label = f"#{s['index']}  {s['start']:.1f}s  {s['camera']}"
            cv2.rectangle(t, (0, 0), (THUMB_W, 22), (0, 0, 0), -1)
            cv2.putText(t, label, (6, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)
            tiles.append(t)
        if not tiles:
            continue
        th = max(t.shape[0] for t in tiles)
        tiles = [cv2.copyMakeBorder(t, 0, th - t.shape[0], 0, 0, cv2.BORDER_CONSTANT, value=(0, 0, 0)) for t in tiles]
        while len(tiles) % SHEET_COLS:
            tiles.append(np.zeros_like(tiles[0]))
        rows = [np.hstack(tiles[i:i + SHEET_COLS]) for i in range(0, len(tiles), SHEET_COLS)]
        name = os.path.join(out_dir, f"contact_sheet_{len(pages) + 1:02d}.jpg")
        cv2.imwrite(name, np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 85])
        pages.append(os.path.basename(name))
    return pages


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("out_dir")
    ap.add_argument("--analysis-fps", type=float, default=12.0)
    ap.add_argument("--max-shot-frames", type=int, default=300)
    a = ap.parse_args()

    if not os.path.isfile(a.video):
        sys.exit(f"Not a file: {a.video}")
    os.makedirs(os.path.join(a.out_dir, "shots"), exist_ok=True)
    os.makedirs(os.path.join(a.out_dir, "peaks"), exist_ok=True)
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

    src_w, src_h, src_fps, duration = probe(a.video)
    afps = min(a.analysis_fps, src_fps)
    aw = ANALYSIS_WIDTH
    ah = max(2, int(round(src_h * aw / src_w / 2.0)) * 2)
    fw = FLOW_WIDTH
    fh = max(2, int(round(src_h * fw / src_w / 2.0)) * 2)

    times, dists, motion, flows = [], [], [], []
    prev_hist = prev_gray = None
    small_frames = []  # (t, rgb at PALETTE_W) for palettes
    ph = max(2, int(round(src_h * PALETTE_W / src_w)))
    prev_big = None
    for t, rgb in decode(a.video, aw, ah, afps):
        hist = hs_hist(rgb)
        big = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        gray = cv2.resize(big, (fw, fh), interpolation=cv2.INTER_AREA)
        if prev_hist is None:
            dists.append(0.0)
            motion.append(0.0)
            flows.append((0.0, 0.0, 0.0))
        else:
            dists.append(1.0 - float(cv2.compareHist(prev_hist, hist, cv2.HISTCMP_CORREL)))
            motion.append(motion_energy(prev_gray, gray))
            flows.append(global_motion(prev_big, big))
        prev_big = big
        times.append(t)
        # A tiny copy is enough for colours and keeps a long video in memory.
        small_frames.append((t, cv2.resize(rgb, (PALETTE_W, ph), interpolation=cv2.INTER_AREA)))
        prev_hist, prev_gray = hist, gray
    if not times:
        sys.exit("No frames could be read from this video.")
    if duration <= 0:
        duration = times[-1] + 1.0 / afps

    # Cuts.
    cuts = []
    for i, d in enumerate(dists):
        if i == 0 or d < CUT_DISTANCE:
            continue
        if cuts and times[i] - cuts[-1] < MIN_SHOT_S:
            continue
        if times[i] < MIN_SHOT_S or duration - times[i] < MIN_SHOT_S:
            continue
        cuts.append(round(times[i], 3))
    cut_set = {i for i, t in enumerate(times) if round(t, 3) in set(cuts)}
    # Motion across a cut is the cut, not movement.
    for i in cut_set:
        motion[i] = 0.0
        flows[i] = (0.0, 0.0, 0.0)

    bounds = [0.0] + cuts + [round(duration, 3)]
    shots = []
    for n in range(len(bounds) - 1):
        s, e = bounds[n], bounds[n + 1]
        idx = [i for i, t in enumerate(times) if s <= t < e and i not in cut_set]
        dx = float(sum(flows[i][0] for i in idx))
        dy = float(sum(flows[i][1] for i in idx))
        z = float(sum(flows[i][2] for i in idx))
        sample = [small_frames[i][1] for i in idx[:: max(1, len(idx) // 5)]][:5] or [small_frames[min(range(len(times)), key=lambda i: abs(times[i] - s))][1]]
        shots.append({
            "index": n + 1,
            "start": round(s, 3),
            "end": round(e, 3),
            "duration": round(e - s, 3),
            "camera": camera_label(dx, dy, z, aw),
            # Summed over the shot: centre shift in px at ANALYSIS_WIDTH, and log(scale).
            "camera_dx": round(dx, 2), "camera_dy": round(dy, 2), "camera_log_scale": round(z, 4),
            "palette": palette(np.concatenate([f.reshape(-1, 3) for f in sample])),
        })

    # Motion energy per second (mean optical-flow magnitude, FLOW_WIDTH pixels per frame).
    seconds = int(math.ceil(duration))
    per_second = []
    for sec in range(seconds):
        vals = [motion[i] for i, t in enumerate(times) if sec <= t < sec + 1]
        per_second.append(round(float(np.mean(vals)), 4) if vals else 0.0)

    # Peaks: the biggest per-frame motion values at least 1 s apart.
    order = sorted(range(len(motion)), key=lambda i: -motion[i])
    peaks = []
    for i in order:
        if motion[i] <= 0 or len(peaks) >= PEAKS:
            break
        if all(abs(times[i] - p["t"]) >= 1.0 for p in peaks):
            peaks.append({"t": round(times[i], 3), "energy": round(motion[i], 4)})
    peaks.sort(key=lambda p: p["t"])

    # Frames: one per shot (middle), capped and spread evenly if there are very many shots.
    pick = shots
    if len(shots) > a.max_shot_frames:
        step = len(shots) / float(a.max_shot_frames)
        pick = [shots[int(i * step)] for i in range(a.max_shot_frames)]
    shot_files = []
    for s in pick:
        name = os.path.join(a.out_dir, "shots", f"shot_{s['index']:03d}.jpg")
        ffmpeg_frames(ffmpeg, a.video, name, (s["start"] + s["end"]) / 2.0, single=True)
        if os.path.exists(name):
            s["frame"] = os.path.relpath(name, a.out_dir)
            shot_files.append(name)
    for n, p in enumerate(peaks, 1):
        pattern = os.path.join(a.out_dir, "peaks", f"peak_{n:02d}_%02d.jpg")
        start = max(0.0, min(p["t"] - 0.5, duration - 1.0))
        ffmpeg_frames(ffmpeg, a.video, pattern, start, duration=1.0, fps=PEAK_FPS)
        p["frames"] = sorted(
            os.path.join("peaks", f) for f in os.listdir(os.path.join(a.out_dir, "peaks")) if f.startswith(f"peak_{n:02d}_")
        )

    sheets = contact_sheets(shot_files, [s for s in pick if "frame" in s], a.out_dir)

    every = np.concatenate([f.reshape(-1, 3) for _, f in small_frames[:: max(1, len(small_frames) // 40)]])
    shot_lengths = [s["duration"] for s in shots]
    report = {
        "source": os.path.basename(a.video),
        "duration_s": round(duration, 3),
        "fps": round(src_fps, 3),
        "width": src_w,
        "height": src_h,
        "analysis_fps": afps,
        "cuts": cuts,
        "shot_count": len(shots),
        "avg_shot_s": round(float(np.mean(shot_lengths)), 3),
        "median_shot_s": round(float(np.median(shot_lengths)), 3),
        "cuts_per_minute": round(len(cuts) / (duration / 60.0), 2) if duration > 0 else 0,
        "camera_moves": {k: sum(1 for s in shots if s["camera"] == k) for k in sorted({s["camera"] for s in shots})},
        "overall_palette": palette(every),
        "motion_per_second": per_second,
        "motion_unit": f"mean optical-flow magnitude, pixels per frame at {FLOW_WIDTH}px width, {afps} fps",
        "motion_peaks": peaks,
        "shots": shots,
        "contact_sheets": sheets,
    }
    with open(os.path.join(a.out_dir, "report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(json.dumps({k: report[k] for k in ("duration_s", "shot_count", "avg_shot_s", "cuts_per_minute", "camera_moves", "contact_sheets")}, indent=2))


if __name__ == "__main__":
    main()
