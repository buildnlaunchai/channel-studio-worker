#!/usr/bin/env python3
"""The pinned animation toolchain (Quality unlock, docs/ART_DIRECTION.md › 3).

A sample's or an episode's Remotion project may use these packages, at these exact versions,
added by a run for its own scenes (never because a channel skill file asks; tools/skills.py keeps
refusing anything but @remotion/* for skills):

    python3 tools/toolchain.py list                               # the allowlist (JSON)
    python3 tools/toolchain.py add <project> gsap three ...        # npm install --save-exact at the pinned versions
    python3 tools/toolchain.py check <project>                     # every dependency is allowed and pinned (exit 1 = not)
    python3 tools/toolchain.py can-3d --claim $W/claim.json        # 3D (three.js) only when a GPU render agent is online
    python3 tools/toolchain.py uses-3d <project>                   # does the project import three / @remotion/three?

`add` resolves a package's companions (three -> @react-three/fiber, @remotion/three; @remotion/lottie
-> lottie-web) and pins every @remotion/* package to the project's own Remotion version (Remotion
refuses mixed versions). `can-3d` answers {"ok": bool, "why": "..."}: the cloud renders WebGL in
software (swiftshader), so a cloud render prefers 2D and 2.5D; if a 3D bundle moves to the cloud
mid-render the cloud still renders the same bundle (the same look, only slower).
"""
import argparse
import json
import os
import re
import subprocess
import sys

# Exact versions, each published at least two weeks before it was pinned (2026-11-22).
PINNED = {
    "gsap": "3.15.1",
    "three": "0.187.0",
    "@react-three/fiber": "8.18.0",     # the React 18 line (the kits run React 18.3)
    "lottie-web": "5.13.0",
}
# @remotion/* packages follow the project's own `remotion` version.
REMOTION_EXTRA = ("@remotion/three", "@remotion/lottie", "@remotion/transitions", "@remotion/paths", "@remotion/shapes",
                  "@remotion/noise", "@remotion/google-fonts", "@remotion/media-utils", "@remotion/motion-blur",
                  "@remotion/layout-utils", "@remotion/light-leaks", "@remotion/animation-utils")
COMPANIONS = {
    "three": ["@react-three/fiber", "@remotion/three"],
    "@remotion/three": ["three", "@react-three/fiber"],
    "@react-three/fiber": ["three", "@remotion/three"],
    "@remotion/lottie": ["lottie-web"],
    "lottie-web": ["@remotion/lottie"],
}
BASE = {"remotion", "react", "react-dom", "@remotion/cli", "@remotion/bundler", "@remotion/renderer"}
THREE = ("three", "@react-three/fiber", "@remotion/three")
GPU_PLATFORMS = ("darwin", "win32")      # the render agent's Mac (Metal via ANGLE) or PC (NVIDIA via ANGLE)


class ToolchainError(ValueError):
    pass


def allowed(name):
    return name in PINNED or name in REMOTION_EXTRA or name in BASE or name.startswith("@fontsource/") or name.startswith("@types/")


def _pkg(project):
    p = os.path.join(project, "package.json")
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError) as e:
        raise ToolchainError(f"{p}: {e}")


def remotion_version(project):
    """The project's installed Remotion version (node_modules), else its package.json spec without ^ or ~."""
    try:
        with open(os.path.join(project, "node_modules", "remotion", "package.json"), encoding="utf-8") as fh:
            return json.load(fh)["version"]
    except (OSError, ValueError, KeyError):
        spec = (_pkg(project).get("dependencies") or {}).get("remotion")
        if not spec:
            raise ToolchainError("The project has no remotion dependency.")
        return re.sub(r"^[\^~=]", "", spec)


def resolve(names, rv):
    """Package names -> {name: exact version} with companions; refuses anything not on the list."""
    out, todo = {}, list(names)
    while todo:
        n = todo.pop(0)
        if n in out:
            continue
        if n in PINNED:
            out[n] = PINNED[n]
        elif n in REMOTION_EXTRA:
            out[n] = rv
        else:
            raise ToolchainError(f"{n} is not on the toolchain allowlist ({', '.join(sorted(PINNED) + list(REMOTION_EXTRA))}). "
                                 "A person adds a package to tools/toolchain.py by hand.")
        todo += COMPANIONS.get(n, [])
    return out


def add(project, names, run=subprocess.run):
    rv = remotion_version(project)
    want = resolve(names, rv)
    args = ["npm", "install", "--save-exact", "--no-audit", "--no-fund", "--loglevel=error"] + [f"{k}@{v}" for k, v in sorted(want.items())]
    r = run(args, cwd=project, capture_output=True, text=True)
    if r.returncode != 0:
        raise ToolchainError(f"npm install failed: {(r.stderr or r.stdout or '').strip()[-400:]}")
    return {"added": want, "remotion": rv}


def check(project):
    """Every dependency allowed; every toolchain package pinned exactly (an @remotion/* one at the project's Remotion)."""
    pkg = _pkg(project)
    deps = {**(pkg.get("dependencies") or {}), **(pkg.get("devDependencies") or {})}
    rv = None
    problems = []
    for n, spec in sorted(deps.items()):
        if not allowed(n):
            problems.append(f"{n}: not on the toolchain allowlist")
            continue
        if n in PINNED and spec != PINNED[n]:
            problems.append(f"{n}: {spec} (pinned: exactly {PINNED[n]})")
        if n in REMOTION_EXTRA:
            rv = rv or remotion_version(project)
            if spec != rv:
                problems.append(f"{n}: {spec} (exactly the project's Remotion, {rv})")
    return {"ok": not problems, "problems": problems, "dependencies": deps}


IMPORT_3D = re.compile(r"""from\s+['"](three|@react-three/fiber|@remotion/three|@motion/three)(/[^'"]*)?['"]|require\(\s*['"](three|@remotion/three)""")


def uses_3d(project):
    """Does the project's src import three.js (or @remotion/three)? -> list of files."""
    hits = []
    src = os.path.join(project, "src")
    for root, dirs, files in os.walk(src if os.path.isdir(src) else project):
        dirs[:] = [d for d in dirs if d not in ("node_modules", ".git", "out", "build")]
        for f in files:
            if f.endswith((".ts", ".tsx", ".js", ".jsx", ".mjs")):
                p = os.path.join(root, f)
                try:
                    with open(p, encoding="utf-8", errors="replace") as fh:
                        if IMPORT_3D.search(fh.read()):
                            hits.append(os.path.relpath(p, project))
                except OSError:
                    pass
    return sorted(hits)


def can_3d(claim):
    """A sample claim (sample_claim's answer) -> may this sample use three.js?"""
    s = (claim or {}).get("sample") or claim or {}
    r = s.get("render") or (claim or {}).get("render") or {}
    if not r.get("agent_online"):
        return {"ok": False, "why": "No render agent is online: the cloud renders WebGL in software (slow). Use 2D or 2.5D "
                                    "(layered SVG, parallax, CSS 3D transforms)."}
    pf = ((r.get("agent") or {}).get("platform"))
    if pf and pf not in GPU_PLATFORMS:
        return {"ok": False, "why": f"The render agent runs on {pf} without a GPU path. Use 2D or 2.5D."}
    return {"ok": True, "why": "A render agent with a GPU is online. If it goes offline mid-render the cloud renders the same "
                               "bundle (same look, slower)."}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    a = sub.add_parser("add")
    a.add_argument("project")
    a.add_argument("names", nargs="+")
    c = sub.add_parser("check")
    c.add_argument("project")
    g = sub.add_parser("can-3d")
    g.add_argument("--claim", required=True)
    u = sub.add_parser("uses-3d")
    u.add_argument("project")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "list":
            out = {"pinned": PINNED, "remotion_follow": list(REMOTION_EXTRA), "companions": COMPANIONS}
        elif args.cmd == "add":
            out = add(args.project, args.names)
        elif args.cmd == "check":
            out = check(args.project)
        elif args.cmd == "can-3d":
            with open(args.claim, encoding="utf-8") as fh:
                out = can_3d(json.load(fh))
        else:
            out = {"files": uses_3d(args.project)}
            out["ok"] = bool(out["files"])
        print(json.dumps(out, indent=1))
        return 0 if out.get("ok", True) else 1
    except ToolchainError as e:
        print(json.dumps({"error": str(e)}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
