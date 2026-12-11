#!/usr/bin/env python3
"""Shot check (3 Dec 2026): measured mistakes on a sample's or a video's shots, before every render (Fast samples
too: one review pass). Not a taste check and no quota: only what makes a frame read wrong.

    python3 tools/shot_check.py $W/build/shots.json [--stills <dir>]

shots.json (the build writes it from the composition's own layout: the same numbers it draws with):
    {"duration_s": 30, "people_story": true,
     "shots": [{"id": "S1a", "at_s": 0, "end_s": 4.5, "size": "wide", "kind": "story" | "establishing" | "insert" | "title",
                "still": "still-01.png",
                "people": [{"name": "Victor", "main": true, "box": [x, y, w, h], "facing": "left" | "right" | "camera" | "away",
                            "speaks": false, "moves": "sits down on the step, rubs his knee"}],
                "props": [{"what": "hammer", "box": [x, y, w, h], "held_by": "Victor" | null}]}]}
Boxes are shares of the frame (0-1, top left x, y, width, height).

It refuses:
  - every shot the same size in a piece of 20 s or more;
  - the main person never taller than 45 % of the frame (they are never seen up close);
  - in a story about people, fewer than half the shots with anyone in them;
  - a shot with no people longer than 3 s that is not establishing, insert or title;
  - two people in a shot where someone speaks, both facing the camera, or turned away from each other;
  - a prop over a head or face that nobody holds (it floats);
  - a story shot longer than 3 s where nobody moves (12 Dec 2026, people move freely: each person's "moves" says what
    their body does in the shot, decided by Claude for the story; stillness on purpose: the shot's "still_because");
  - with --stills: a washed-out or black still before the last shot;
  - with --stills: text the browser drew out of its card, box or the frame (6 Dec 2026: text-problems.json, written
    by tools/stills_review.py shoot from '@motion''s text guard);
  - with --stills: an EMPTY still (4 Dec 2026, tools/frame_check.py: nothing but the background, e.g. one short line
    of text on a dark gradient), on any shot (a title or an end card has its words and design on it too);
  - on-screen text (4 Dec 2026, a shot's "texts": [{"text", "box": [x, y, w, h], "px": <cap height at 1080p>}]):
    two texts that overlap, text smaller than 24 px at 1080p (unreadable on a phone), text cut by the frame's edge.
"""
import argparse
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import png_io  # noqa: E402

VARIETY_FROM_S = 20.0
MAIN_TALL = 0.45
EMPTY_MAX_S = 3.0
STILL_MAX_S = 3.0
NO_PEOPLE_KINDS = ("establishing", "insert", "title")
HEAD_SHARE = 0.25
BRIGHT, DARK = 0.9, 0.04
MIN_TEXT_PX = 24


def _box(b):
    try:
        x, y, w, h = (float(v) for v in b)
    except (TypeError, ValueError):
        return None
    return (x, y, w, h) if w > 0 and h > 0 else None


def _overlap(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    w = min(ax + aw, bx + bw) - max(ax, bx)
    h = min(ay + ah, by + bh) - max(ay, by)
    return max(0.0, w) * max(0.0, h)


def _faces_each_other(left, right):
    """Left person faces right (or the camera at three-quarter turned in), right person faces left."""
    lf, rf = left.get("facing"), right.get("facing")
    if lf == "camera" and rf == "camera":
        return False
    if lf in ("away",) or rf in ("away",):
        return False
    if lf == "left" and rf == "right":          # back to back
        return False
    return lf in ("right", "camera") and rf in ("left", "camera")


def check(doc, stills_dir=None):
    probs = []
    shots = (doc or {}).get("shots") or []
    if not shots:
        return {"ok": False, "problems": ["shots.json has no shots"], "summary": {}}
    dur = float(doc.get("duration_s") or max(float(s.get("end_s") or 0) for s in shots))
    sizes = {s.get("size") for s in shots if s.get("size")}
    if dur >= VARIETY_FROM_S and len(shots) > 1 and len(sizes) <= 1:
        probs.append(f"every shot is {next(iter(sizes), 'the same size')} for {round(dur)} s: mix in closer and wider "
                     f"framings (a medium or close shot on the main moment, a wide one to place it)")
    tallest, with_people = 0.0, 0
    for s in shots:
        sid = s.get("id") or "?"
        length = float(s.get("end_s") or 0) - float(s.get("at_s") or 0)
        people = [p for p in s.get("people") or [] if isinstance(p, dict)]
        if people:
            with_people += 1
        for p in people:
            b = _box(p.get("box"))
            if b and p.get("main"):
                tallest = max(tallest, b[3])
        if not people and length > EMPTY_MAX_S and s.get("kind") not in NO_PEOPLE_KINDS:
            probs.append(f"{sid}: {round(length, 1)} s with nobody in the frame: put the people in, or make it a short "
                         f"establishing / insert shot")
        if (people and length > STILL_MAX_S and s.get("kind") not in NO_PEOPLE_KINDS
                and not str(s.get("still_because") or "").strip()
                and not any(str(p.get("moves") or "").strip() for p in people)):
            probs.append(f"{sid}: {round(length, 1)} s and nobody moves: decide how the people move for the story (a pose, "
                         f"a walk, hands that talk, sitting, reaching…) and write it in each person's \"moves\", or say "
                         f"why stillness is the point in the shot's \"still_because\"")
        talking = any(p.get("speaks") for p in people)
        boxed = sorted([p for p in people if _box(p.get("box"))], key=lambda p: _box(p["box"])[0])
        if talking and len(boxed) >= 2:
            for a, b in zip(boxed, boxed[1:]):
                if not _faces_each_other(a, b):
                    probs.append(f"{sid}: {a.get('name')} and {b.get('name')} talk but do not face each other "
                                 f"({a.get('facing')}, {b.get('facing')}): turn them three-quarter toward each other")
        for pr in s.get("props") or []:
            pb = _box(pr.get("box"))
            if not pb or pr.get("held_by"):
                continue
            for p in people:
                b = _box(p.get("box"))
                if not b:
                    continue
                head = (b[0], b[1], b[2], b[3] * HEAD_SHARE)
                if _overlap(pb, head) > 0.3 * pb[2] * pb[3]:
                    probs.append(f"{sid}: the {pr.get('what') or 'prop'} floats over {p.get('name')}'s head: put it in a "
                                 f"hand (hold move) or on something")
    for s in shots:
        texts = [t for t in s.get("texts") or [] if isinstance(t, dict) and _box(t.get("box"))]
        for t in texts:
            b = _box(t["box"])
            name = str(t.get("text") or "text")[:40]
            if b[0] < -0.001 or b[1] < -0.001 or b[0] + b[2] > 1.001 or b[1] + b[3] > 1.001:
                probs.append(f"{s.get('id') or '?'}: “{name}” is cut by the edge of the frame: keep it inside (with a margin)")
            px = t.get("px")
            if isinstance(px, (int, float)) and 0 < px < MIN_TEXT_PX:
                probs.append(f"{s.get('id') or '?'}: “{name}” is {round(px)} px tall at 1080p: at least {MIN_TEXT_PX} px, or it "
                             f"cannot be read on a phone")
        for i, a in enumerate(texts):
            for b in texts[i + 1:]:
                ba, bb = _box(a["box"]), _box(b["box"])
                if _overlap(ba, bb) > 0.1 * min(ba[2] * ba[3], bb[2] * bb[3]):
                    probs.append(f"{s.get('id') or '?'}: “{str(a.get('text'))[:30]}” and “{str(b.get('text'))[:30]}” overlap: move "
                                 f"one, or show them one after the other")
    mains = [p for s in shots for p in s.get("people") or [] if isinstance(p, dict) and p.get("main")]
    if mains and tallest < MAIN_TALL:
        probs.append(f"the main person is never taller than {round(tallest * 100)}% of the frame: give the key moments a "
                     f"medium or close shot (at least {round(MAIN_TALL * 100)}%)")
    if doc.get("people_story") and with_people < len(shots) / 2:
        probs.append(f"a story about people with people in only {with_people} of {len(shots)} shots")
    if stills_dir:
        for s in shots[:-1]:
            f = s.get("still")
            if not f:
                continue
            path = os.path.join(stills_dir, f)
            if not os.path.isfile(path):
                probs.append(f"{s.get('id')}: its still {f} is missing")
                continue
            a = png_io.read_rgba(path)[..., :3].astype(np.float64) / 255.0
            mean = float((a @ np.array([0.2126, 0.7152, 0.0722])).mean())
            if mean > BRIGHT:
                probs.append(f"{s.get('id')}: the frame is washed out (a white haze or a dip to white over the picture)")
            elif mean < DARK:
                probs.append(f"{s.get('id')}: the frame is black mid-video")
        import frame_check
        for s in shots:
            f = s.get("still")
            path = os.path.join(stills_dir, f) if f else None
            if path and os.path.isfile(path) and frame_check.is_empty(png_io.read_rgba(path)[..., :3]):
                probs.append(f"{s.get('id')}: the frame is empty (only its background, or a line of text on it): put the "
                             f"shot's subject on screen: the chart, the document, the people, the place")
        # 6 Dec 2026: what the browser drew (tools/stills_review.py shoot -> text-problems.json): text out of its box
        tp = os.path.join(stills_dir, "text-problems.json")
        if os.path.isfile(tp):
            try:
                found = json.load(open(tp))
            except ValueError:
                found = {}
            by_still = {s.get("still"): s.get("id") for s in shots if s.get("still")}
            for still, items in sorted(found.items()):
                for t in items or []:
                    who = by_still.get(still) or still
                    if t.get("kind") == "out_of_box":
                        probs.append(f"{who}: “{t.get('text')}” runs {t.get('by')} px out of its card or box ({t.get('side')}): "
                                     f"put it in <Fit> (or <FitBox>) with the box's inner size, or shorten it")
                    elif t.get("kind") == "out_of_frame":
                        probs.append(f"{who}: “{t.get('text')}” is cut by the frame's edge ({t.get('side')}, {t.get('by')} px): "
                                     f"keep it inside the safe margin")
                    elif t.get("kind") == "too_long":
                        probs.append(f"{who}: “{t.get('text')}” is too long for its box even at half size: shorten the words")
    return {"ok": not probs, "problems": probs,
            "summary": {"shots": len(shots), "sizes": sorted(x for x in sizes if x), "with_people": with_people,
                        "main_tallest": round(tallest, 3)}}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("shots")
    ap.add_argument("--stills")
    a = ap.parse_args(argv)
    with open(a.shots, encoding="utf-8") as fh:
        doc = json.load(fh)
    rep = check(doc, a.stills)
    print(json.dumps(rep, indent=1))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
