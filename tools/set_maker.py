#!/usr/bin/env python3
"""A set's back picture from the channel's set maker (2 Dec 2026, the Guide's "How sets are made", admin only).

The makers: `claude` (you draw the whole set in code: nothing here), `recraft_vector` (Recraft V4.1 vector, SVG),
`flux2` (FLUX.2 Pro), `nano_banana` (Nano Banana 2), `openai` (gpt-image through the Hub's place_image). Every
picture-maker answers ONE still back set, asked for EMPTY (no people, no words, nothing that will move): the walls,
the sky, the far world, the furniture that stays put. Everything that moves is drawn by you in code, on top.

    python3 tools/set_maker.py prompt --maker recraft_vector --place "throne hall of a mountain castle" \\
        --look "<the Guide's Look in one paragraph>" [--time "golden late afternoon"] [--things "a, b, c"]
    python3 tools/set_maker.py make <channel_id> --maker recraft_vector --key throne_hall --prompt-file $W/p.txt \\
        (--episode <id> | --sample <id>) --out <kit>/public/places/throne_hall

`make` writes still.png (an SVG is rendered to 1920 x 1080, the SVG kept as set.svg) and location.json; then cut it
into whole objects (`tools/place_cut.py cut <folder> --objects …`, see that tool) and save it as a Place
(`tools/place_plates.py save`), so every later video reuses it. Exit 4 = no picture (the mode is off, the budget is
used, the maker failed): draw the set in code, the video never fails for it.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

MAKERS = ("claude", "recraft_vector", "flux2", "nano_banana", "openai")
W, H = 1920, 1080


def prompt(maker, place, look, time=None, things=None):
    style = ("Clean flat vector illustration, bold simple shapes, thin dark outlines, soft gradients"
             if maker == "recraft_vector" else "A painted 2D animation background")
    parts = [f"A wide 16:9 background for a 2D animated video: {place}, empty"]
    if time:
        parts.append(f"at {time}")
    s = ", ".join(parts) + "."
    if things:
        s += f" It holds: {things}."
    s += (f" {style}, in this look: {look.strip()}. Clear depth: a far wall or sky, a middle, a near floor. "
          "No people, no characters, no animals, no text, no letters, no logos, no watermark.")
    return s


def _hub(tool, args):
    cmd = [os.path.join(os.path.dirname(HERE), "bin", "hub"), tool] + [f"{k}={v}" for k, v in args.items() if v is not None]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
    out = (r.stdout or "").strip()
    try:
        data = json.loads(out) if out else None
    except ValueError:
        data = None
    if r.returncode != 0 or not isinstance(data, dict) or not data.get("url"):
        raise RuntimeError((data or {}).get("error") if isinstance(data, dict) else (r.stderr or out or "no answer").strip()[-400:])
    return data


def _chrome():
    """A headless Chrome the run already has (Remotion renders with it): google-chrome, chromium, or Remotion's shell."""
    import glob
    for c in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome-headless-shell"):
        if shutil.which(c):
            return shutil.which(c)
    for pat in ("/usr/bin/google-chrome", os.path.expanduser("~/.cache/remotion/*/chrome-headless-shell*/chrome-headless-shell"),
                "**/node_modules/.remotion/chrome-headless-shell/*/chrome-headless-shell*/chrome-headless-shell"):
        hits = glob.glob(pat, recursive=True)
        if hits:
            return hits[0]
    return None


def svg_to_png(svg_path, png_path):
    """An SVG at 1920 x 1080: rsvg-convert, else ImageMagick, else headless Chrome (3 Dec 2026: the cloud worker has
    neither of the first two, so a Recraft set was thrown away and drawn in code)."""
    for cmd in (["rsvg-convert", "-w", str(W), "-h", str(H), "--keep-aspect-ratio", svg_path, "-o", png_path],
                ["convert", "-background", "none", "-density", "192", svg_path, "-resize", f"{W}x{H}", png_path]):
        if shutil.which(cmd[0]):
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            if r.returncode == 0 and os.path.isfile(png_path):
                return png_path
    chrome = _chrome()
    if chrome:
        page = os.path.abspath(png_path) + ".html"
        with open(page, "w", encoding="utf-8") as fh:
            fh.write(f'<!doctype html><html><body style="margin:0;background:#000"><img src="file://{os.path.abspath(svg_path)}" '
                     f'style="display:block;width:{W}px;height:{H}px;object-fit:cover"></body></html>')
        r = subprocess.run([chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files",
                            f"--window-size={W},{H}", f"--screenshot={os.path.abspath(png_path)}", "--virtual-time-budget=3000",
                            "file://" + page], capture_output=True, text=True, timeout=180)
        try:
            os.remove(page)
        except OSError:
            pass
        if r.returncode == 0 and os.path.isfile(png_path) and os.path.getsize(png_path) > 1000:
            return png_path
    raise RuntimeError("no SVG renderer here (rsvg-convert, ImageMagick or a headless Chrome)")


UA = "Mozilla/5.0 (compatible; SnowyStudio-worker/1.0)"


def download(url, timeout=120, tries=3):
    """A set picture from the Hub's storage. Cloudflare (r2.dev) can refuse Python's default User-Agent with 403,
    so send a browser-like one, retry, and fall back to curl (3 Dec 2026: a FLUX.2 sample failed on that 403)."""
    import time
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "image/*,*/*"})
            data = urllib.request.urlopen(req, timeout=timeout).read()
            if data:
                return data
        except Exception as e:  # noqa: BLE001 - tried again below
            last = e
        time.sleep(2 * (i + 1))
    curl = shutil.which("curl")
    if curl:
        r = subprocess.run([curl, "-sSfL", "--retry", "3", "--max-time", str(timeout), "-A", UA, url],
                           capture_output=True, timeout=timeout + 30)
        if r.returncode == 0 and r.stdout:
            return r.stdout
        last = RuntimeError((r.stderr or b"").decode("utf-8", "replace").strip() or f"curl exit {r.returncode}")
    raise RuntimeError(f"the set picture could not be downloaded from storage ({last})")


def make(channel, maker, key, text, out, episode=None, sample=None, hub_fn=_hub, fetch=None):
    if maker == "claude":
        raise RuntimeError("the set maker is Claude: draw the set in code")
    scope = {"channel_id": channel, "episode_id": episode, "sample_id": sample, "place": key, "prompt": text}
    pic = hub_fn("place_image", scope) if maker == "openai" else hub_fn("set_image", {**scope, "maker": maker})
    os.makedirs(out, exist_ok=True)
    data = (fetch or download)(pic["url"])
    if (pic.get("content_type") or "").startswith("image/svg") or pic["url"].endswith(".svg"):
        svg = os.path.join(out, "set.svg")
        with open(svg, "wb") as fh:
            fh.write(data)
        svg_to_png(svg, os.path.join(out, "still.png"))
    else:
        with tempfile.NamedTemporaryFile(suffix=".img", delete=False) as fh:
            fh.write(data)
            tmp = fh.name
        try:
            import cv2
            im = cv2.imread(tmp, cv2.IMREAD_COLOR)
            if im is None:
                raise RuntimeError("the picture could not be read")
            h, w = im.shape[:2]
            s = max(W / w, H / h)
            im = cv2.resize(im, (int(round(w * s)), int(round(h * s))), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
            y0, x0 = (im.shape[0] - H) // 2, (im.shape[1] - W) // 2
            cv2.imwrite(os.path.join(out, "still.png"), im[y0:y0 + H, x0:x0 + W])
        finally:
            os.unlink(tmp)
    loc_path = os.path.join(out, "location.json")
    loc = {}
    if os.path.isfile(loc_path):
        with open(loc_path, encoding="utf-8") as fh:
            loc = json.load(fh)
    loc.update({"key": key, "maker": maker, "model": pic.get("model"), "cost_usd": pic.get("cost_usd"), "source_url": pic["url"],
                "prompt": text[:2000], "horizon": loc.get("horizon", 0.52)})
    with open(loc_path, "w", encoding="utf-8") as fh:
        json.dump(loc, fh, indent=1)
    return loc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prompt")
    p.add_argument("--maker", choices=MAKERS, required=True); p.add_argument("--place", required=True)
    p.add_argument("--look", required=True); p.add_argument("--time"); p.add_argument("--things")
    m = sub.add_parser("make")
    m.add_argument("channel"); m.add_argument("--maker", choices=MAKERS, required=True); m.add_argument("--key", required=True)
    m.add_argument("--prompt-file", required=True); m.add_argument("--out", required=True)
    g = m.add_mutually_exclusive_group(); g.add_argument("--episode"); g.add_argument("--sample")
    a = ap.parse_args(argv)
    if a.cmd == "prompt":
        print(prompt(a.maker, a.place, a.look, a.time, a.things))
        return 0
    with open(a.prompt_file, encoding="utf-8") as fh:
        text = fh.read().strip()
    try:
        loc = make(a.channel, a.maker, a.key, text, a.out, a.episode, a.sample)
    except Exception as e:  # noqa: BLE001 — every failure is "draw it in code", with the reason
        print(json.dumps({"made": False, "reason": str(e)[:400], "do": "draw the set in code (the video never fails for it)"}))
        return 4
    print(json.dumps({"made": True, "folder": a.out, "maker": loc["maker"], "cost_usd": loc.get("cost_usd"),
                      "do": f"cut it into whole objects: python3 tools/place_cut.py cut {a.out} --objects $W/objects.json"}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
