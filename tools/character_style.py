#!/usr/bin/env python3
"""Character style (052, 3 Dec 2026): a person's pictures of a drawing style -> a written style and a sheet of four NEW
people drawn in it, in code (SVG: the same way videos draw people), for the person to accept, change or reject.

    python3 tools/character_style.py start <style_id> --out $W/cs          # claim, download the pictures, brief.json
    python3 tools/character_style.py check $W/cs/sheet.svg                   # the sheet's rules (exit 1 + problems)
    python3 tools/character_style.py render $W/cs/sheet.svg --out $W/cs/sheet.png
    python3 tools/character_style.py save <style_id> <claim_id> --channel <id> --spec $W/cs/spec.json \
        --svg $W/cs/sheet.svg --png $W/cs/sheet.png                          # upload + character_style_save
    python3 tools/character_style.py fail <style_id> <claim_id> "<plain reason>"
    python3 tools/character_style.py get <channel_id> --out $W/character_style.json   # for a video or a sample

Exit codes: 0 ok, 1 a check failed (fix and run again), 2 a usage or Hub error, 3 stop (nothing to do).
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

GROUPS = ["person-1", "person-2", "person-3", "person-4", "turns", "faces"]
MAX_SVG = 300_000
BAD = [r"<script\b", r"<image\b", r"<foreignObject\b", r"\bhref\s*=\s*[\"'](?:https?:|//|data:)", r"url\(\s*['\"]?(?:https?:|//)", r"\bon[a-z]+\s*="]


def _hub(tool, args):
    cmd = [os.path.join(os.path.dirname(HERE), "bin", "hub"), tool] + [f"{k}={json.dumps(v) if isinstance(v, (dict, list)) else v}" for k, v in args.items()]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError((p.stderr or p.stdout or "bin/hub failed").strip()[-400:])
    out = (p.stdout or "").strip()
    return json.loads(out) if out else None


def check_svg(text):
    """The sheet's rules -> a list of problems (empty = fine)."""
    problems = []
    if len(text.encode("utf-8")) > MAX_SVG:
        problems.append(f"the sheet's SVG is over {MAX_SVG // 1000} kB: draw simpler shapes")
    if not re.search(r"<svg\b[^>]*\bviewBox\s*=", text):
        problems.append("the root <svg> needs a viewBox")
    for g in GROUPS:
        if not re.search(rf"\bid\s*=\s*[\"']{g}[\"']", text):
            problems.append(f"no element with id=\"{g}\" (four people person-1..4, then turns and faces)")
    for pat in BAD:
        if re.search(pat, text, re.I):
            problems.append(f"not allowed in the sheet: {pat} (no scripts, pictures, outside links or event handlers: shapes only)")
    return problems


def start(style_id, out, hub_fn=_hub, fetch=None):
    ans = hub_fn("character_style_claim", {"style_id": style_id}) or {}
    if ans.get("stop"):
        print(json.dumps({"stop": True, "message": ans.get("message")}))
        return 3
    os.makedirs(os.path.join(out, "refs"), exist_ok=True)
    st = ans.get("style") or {}
    import set_maker
    fetch = fetch or set_maker.download
    files = []
    for i, r in enumerate(st.get("refs") or []):
        ext = os.path.splitext((r.get("name") or r.get("url") or "").split("?")[0])[1].lower() or ".png"
        path = os.path.join(out, "refs", f"ref-{i + 1}{ext if len(ext) <= 5 else '.png'}")
        try:
            with open(path, "wb") as fh:
                fh.write(fetch(r["url"]))
            files.append(path)
        except Exception as e:  # noqa: BLE001 - a missing picture is reported, the rest still count
            print(f"picture {i + 1} could not be downloaded: {e}", file=sys.stderr)
    brief = {"style_id": style_id, "claim_id": ans.get("claim_id"), "channel": ans.get("channel"), "version": st.get("version"),
             "takes": st.get("takes") or {}, "change_note": st.get("change_note"), "pictures": files,
             "based_on": {k: (ans.get("based_on") or {}).get(k) for k in ("version", "spec", "sheet_url")} if ans.get("based_on") else None}
    with open(os.path.join(out, "brief.json"), "w", encoding="utf-8") as fh:
        json.dump(brief, fh, indent=1)
    print(json.dumps({"stop": False, "brief": os.path.join(out, "brief.json"), "pictures": len(files), "claim_id": ans.get("claim_id")}))
    return 0 if files or brief["based_on"] else 2


def render(svg, png):
    import set_maker
    set_maker.svg_to_png(svg, png)
    return png


def save(style_id, claim_id, channel, spec_path, svg_path, png_path, hub_fn=_hub, put=None):
    with open(spec_path, encoding="utf-8") as fh:
        spec = json.load(fh)
    with open(svg_path, encoding="utf-8") as fh:
        svg = fh.read()
    problems = check_svg(svg)
    if not (spec.get("summary") or "").strip():
        problems.append("spec.summary: one or two sentences on the style")
    if problems:
        print(json.dumps({"ok": False, "problems": problems}, indent=1))
        return 1
    spec["svg"] = svg
    up = hub_fn("upload_url", {"file_name": f"character-style-{style_id[:8]}.png", "kind": "look_sample", "channel_id": channel})
    r = (put or subprocess.run)(["curl", "-sf", "-X", "PUT", "-H", f"Content-Type: {up['contentType']}", "--upload-file", png_path, up["signedUrl"]],
                                 capture_output=True, text=True)
    if getattr(r, "returncode", 1) != 0:
        print(json.dumps({"ok": False, "problems": ["the sheet picture did not upload"]}))
        return 2
    hub_fn("character_style_save", {"style_id": style_id, "claim_id": claim_id, "spec": spec, "sheet_url": up["publicUrl"]})
    print(json.dumps({"ok": True, "sheet_url": up["publicUrl"]}))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start"); s.add_argument("style_id"); s.add_argument("--out", required=True)
    c = sub.add_parser("check"); c.add_argument("svg")
    r = sub.add_parser("render"); r.add_argument("svg"); r.add_argument("--out", required=True)
    v = sub.add_parser("save"); v.add_argument("style_id"); v.add_argument("claim_id"); v.add_argument("--channel", required=True)
    v.add_argument("--spec", required=True); v.add_argument("--svg", required=True); v.add_argument("--png", required=True)
    f = sub.add_parser("fail"); f.add_argument("style_id"); f.add_argument("claim_id"); f.add_argument("error")
    g = sub.add_parser("get"); g.add_argument("channel_id"); g.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "start":
            return start(a.style_id, a.out)
        if a.cmd == "check":
            with open(a.svg, encoding="utf-8") as fh:
                p = check_svg(fh.read())
            print(json.dumps({"ok": not p, "problems": p}, indent=1))
            return 1 if p else 0
        if a.cmd == "render":
            print(render(a.svg, a.out))
            return 0
        if a.cmd == "save":
            return save(a.style_id, a.claim_id, a.channel, a.spec, a.svg, a.png)
        if a.cmd == "fail":
            _hub("character_style_fail", {"style_id": a.style_id, "claim_id": a.claim_id, "error": a.error})
            return 0
        if a.cmd == "get":
            ans = _hub("character_style_get", {"channel_id": a.channel_id})
            with open(a.out, "w", encoding="utf-8") as fh:
                json.dump(ans, fh, indent=1)
            print(json.dumps({"style": bool(ans), "version": (ans or {}).get("version")}))
            return 0
    except Exception as e:  # noqa: BLE001 - one plain line for the run
        print(json.dumps({"ok": False, "error": str(e)[-400:]}))
        return 2
    return 2


if __name__ == "__main__":
    sys.exit(main())
