#!/usr/bin/env python3
"""tools/perf_checkup.py — Performance checkups (097, 13 Dec 2026).

    python3 tools/perf_checkup.py facts work/perf/get.json --out work/perf/facts.json
        the numbers made easy to read: per channel the 28-day totals, every video (views, AVD, % viewed, CTR,
        Short or long, its Hub episode when it was made here), Shorts against long videos, the best and weakest, and
        the biggest drops in each retention curve (where viewers left: second, share left, how steep).
    python3 tools/perf_checkup.py check work/perf/out.json --get work/perf/get.json --out work/perf/save.json
        checks Claude's run (report + suggestions) against what the Hub accepts and writes the perf_save file.

out.json: {"report": {...} | null, "suggestions": [...]}  (see tasks/perf-checkup.md).
"""
import argparse
import json
import re
import sys

VERDICTS = ("growing", "steady", "needs_attention")
FITS = ("fits", "replaces", "merged")
KINDS = ("instruction", "lesson", "idea")
LIMITS = {"instruction": 6, "lesson": 6, "idea": 6}


def _num(v):
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


def mmss(s):
    s = int(round(s or 0))
    return f"{s // 60}:{s % 60:02d}"


def drops(curve, duration_s, top=2):
    """The steepest falls of a retention curve [[ratio, watch_ratio, rel], ...] -> [{from_s, to_s, at, left_pct, fell_pct}].
    The first 2% (the usual start-up fall) is skipped; windows of ~5% of the video."""
    pts = [(float(p[0]), float(p[1])) for p in (curve or []) if p and len(p) >= 2 and p[0] is not None and p[1] is not None]
    pts.sort()
    if len(pts) < 6 or not duration_s:
        return []
    out = []
    w = max(1, round(len(pts) * 0.05))
    for i in range(len(pts) - w):
        (r0, a0), (r1, a1) = pts[i], pts[i + w]
        if r0 < 0.02:
            continue
        out.append({"from_s": round(r0 * duration_s), "to_s": round(r1 * duration_s), "fell_pct": round((a0 - a1) * 100, 1),
                    "left_pct": round((1 - a1) * 100, 1)})
    out.sort(key=lambda d: -d["fell_pct"])
    picked = []
    for d in out:
        if d["fell_pct"] <= 0:
            break
        if all(abs(d["from_s"] - p["from_s"]) > max(5, duration_s * 0.08) for p in picked):
            d["at"] = f'{mmss(d["from_s"])}–{mmss(d["to_s"])}'
            picked.append(d)
        if len(picked) >= top:
            break
    return picked


def _vid_episode(vid_id, episodes):
    for e in episodes or []:
        url = e.get("youtube_url") or ""
        if vid_id and re.search(r"(v=|youtu\.be/|shorts/)" + re.escape(vid_id), url):
            return e.get("episode_id")
    return None


def facts(get):
    chans = []
    for c in get.get("channels") or []:
        ch = c.get("channel") or {}
        l28 = ch.get("last28") or {}
        vids = []
        for v in c.get("videos") or []:
            row = {"id": v.get("id"), "title": v.get("title"), "published": (v.get("published_at") or "")[:10],
                   "short": bool(v.get("short")), "duration": mmss(v.get("duration_s")), "views": v.get("views"),
                   "avd": mmss(v["avd_s"]) if v.get("avd_s") is not None else None,
                   "viewed_pct": v.get("avg_view_pct"), "ctr_pct": v.get("ctr"), "impressions": v.get("impressions"),
                   "likes": v.get("likes"), "comments": v.get("comments"), "subs": v.get("subs_gained"),
                   "episode_id": _vid_episode(v.get("id"), get.get("episodes"))}
            if v.get("retention"):
                row["drops"] = drops(v["retention"], v.get("duration_s"))
            vids.append(row)
        shorts = [v for v in vids if v["short"]]
        longs = [v for v in vids if not v["short"]]
        avg = lambda xs: round(sum(x or 0 for x in xs) / len(xs)) if xs else None
        by_views = sorted(vids, key=lambda v: -(v["views"] or 0))
        chans.append({
            "link_id": c.get("link_id"), "title": c.get("title"), "note": c.get("note"),
            "numbers_from": c.get("fetched_at"), "sync_error": c.get("sync_error"),
            "subscribers": ch.get("subscribers"), "total_views": ch.get("total_views"), "videos_total": ch.get("video_count"),
            "last28": {"views": l28.get("views"), "watch_hours": round((_num(l28.get("estimatedMinutesWatched")) or 0) / 60, 1),
                       "avd": mmss(l28["averageViewDuration"]) if l28.get("averageViewDuration") is not None else None,
                       "viewed_pct": l28.get("averageViewPercentage"), "ctr_pct": l28.get("videoThumbnailImpressionsClickRate"),
                       "impressions": l28.get("videoThumbnailImpressions"),
                       "subs_net": (l28.get("subscribersGained") or 0) - (l28.get("subscribersLost") or 0)},
            "shorts": {"count": len(shorts), "avg_views": avg([v["views"] for v in shorts])},
            "long": {"count": len(longs), "avg_views": avg([v["views"] for v in longs])},
            "best": [v["title"] for v in by_views[:3]], "weakest": [v["title"] for v in by_views[-3:]][::-1] if len(by_views) > 3 else [],
            "analytics_missing": all(v["avd"] is None for v in vids) if vids else True,
            "videos": vids, "last_checkup": c.get("last_checkup"),
        })
    return {"job": get.get("job"), "hub_channel": get.get("hub_channel"), "channels": chans,
            "guide_rules": _items(get.get("guide"), "rules"), "guide_learned": _items(get.get("guide"), "learned"),
            "already_proposed": get.get("suggestions") or [], "ideas_taken": get.get("ideas") or [],
            "synced": get.get("synced")}


def _items(guide, kind):
    for s in (guide or {}).get("sections") or []:
        if s.get("kind") == kind:
            return [{"id": i.get("id"), "text": i.get("text"), "scope": i.get("scope")} for i in (s.get("data") or {}).get("items") or []]
    return []


def check(out, get):
    errs = []
    job = (get or {}).get("job") or {}
    kind = job.get("kind")
    rep = out.get("report")
    sugg = out.get("suggestions") or []
    rule_ids = {i["id"] for i in _items((get or {}).get("guide"), "rules")}
    learned_ids = {i["id"] for i in _items((get or {}).get("guide"), "learned")}
    if kind in ("checkup", "compare"):
        if not isinstance(rep, dict) or len((rep.get("summary") or "").strip()) < 10:
            errs.append("report.summary: 2-4 plain sentences")
        else:
            if kind == "checkup" and rep.get("verdict") not in VERDICTS:
                errs.append(f"report.verdict: one of {', '.join(VERDICTS)}")
            if kind == "checkup" and not (rep.get("verdict_note") or "").strip():
                errs.append("report.verdict_note: one short line for the channel table")
            for k in ("working", "hurting"):
                if not isinstance(rep.get(k, []), list) or len(rep.get(k, [])) > 5:
                    errs.append(f"report.{k}: a list of at most 5 short lines")
            for a in rep.get("advice") or []:
                if not (a.get("title") and a.get("text")) or a.get("for") not in ("video", "you"):
                    errs.append("report.advice: each {title, text, for: video|you}")
                    break
            if len(rep.get("advice") or []) > 6:
                errs.append("report.advice: at most 6")
            if kind == "compare" and not isinstance(rep.get("channels", []), list):
                errs.append("report.channels: a list")
    elif rep is not None and kind in ("ask", "ideas"):
        errs.append(f"a {kind} run has no report (report: null)")
    if kind == "compare" and sugg:
        errs.append("a comparison has no suggestions")
    counts = {}
    for n, s in enumerate(sugg, 1):
        k = s.get("kind")
        counts[k] = counts.get(k, 0) + 1
        if k not in KINDS:
            errs.append(f"suggestion {n}: kind is {', '.join(KINDS)}")
            continue
        if kind == "ask" and k != "instruction":
            errs.append(f"suggestion {n}: an ask makes instructions only")
        if kind == "ideas" and k != "idea":
            errs.append(f"suggestion {n}: an ideas run makes ideas only")
        t = (s.get("text") or "").strip()
        if not 2 <= len(t) <= 1000:
            errs.append(f"suggestion {n}: text 2-1000 characters")
        if k in ("instruction", "lesson"):
            sec = "rules" if k == "instruction" else "learned"
            ids = rule_ids if sec == "rules" else learned_ids
            if s.get("fit") not in FITS:
                errs.append(f"suggestion {n}: fit is {', '.join(FITS)}")
            ops = s.get("ops")
            if not isinstance(ops, list) or not 1 <= len(ops) <= 5:
                errs.append(f"suggestion {n}: 1-5 Guide ops")
                continue
            for o in ops:
                if o.get("section") != sec:
                    errs.append(f"suggestion {n}: a{'n instruction' if k == 'instruction' else ' lesson'} changes the {sec} section only")
                if o.get("op") == "add_item":
                    it = o.get("item") or {}
                    if (it.get("text") or "").strip() != t:
                        errs.append(f"suggestion {n}: the added item's text is the suggestion's text")
                    if it.get("scope", "every_video") != "every_video":
                        errs.append(f"suggestion {n}: scope every_video")
                elif o.get("op") in ("update_item", "remove_item"):
                    if o.get("id") not in ids:
                        errs.append(f"suggestion {n}: {o.get('op')} names an item the Guide's {sec} does not have ({o.get('id')})")
                else:
                    errs.append(f"suggestion {n}: ops are add_item, update_item or remove_item")
            if s.get("fit") in ("replaces", "merged"):
                if not any(o.get("op") in ("update_item", "remove_item") for o in ops):
                    errs.append(f"suggestion {n}: {s.get('fit')} changes or removes the Guide line it replaces")
                if not (s.get("old_text") or "").strip():
                    errs.append(f"suggestion {n}: old_text = the Guide line it replaces, word for word")
            if k == "lesson" and not isinstance(s.get("video"), dict):
                errs.append(f"suggestion {n}: a lesson has video {{video_id, title, from_s, to_s, left_pct, what_happened}}")
        if k == "idea":
            i = s.get("idea") or {}
            if not 2 <= len((i.get("title") or "").strip()) <= 100:
                errs.append(f"suggestion {n}: idea.title 2-100 characters")
            if not (i.get("hook") or "").strip():
                errs.append(f"suggestion {n}: idea.hook (how it opens)")
            taken = {x.lower().strip() for x in (get or {}).get("ideas") or []}
            if (i.get("title") or "").lower().strip() in taken:
                errs.append(f"suggestion {n}: \"{i.get('title')}\" is already one of the channel's ideas")
        if not (s.get("why") or "").strip():
            errs.append(f"suggestion {n}: why (the numbers behind it)")
    for k, lim in LIMITS.items():
        if counts.get(k, 0) > lim:
            errs.append(f"at most {lim} {k}s a run")
    return errs


def main(argv=None):
    ap = argparse.ArgumentParser(prog="perf_checkup.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("facts")
    f.add_argument("get")
    f.add_argument("--out", required=True)
    c = sub.add_parser("check")
    c.add_argument("out")
    c.add_argument("--get", required=True)
    c.add_argument("--out", dest="save", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "facts":
        get = json.load(open(a.get))
        json.dump(facts(get), open(a.out, "w"), ensure_ascii=False, indent=1)
        print(json.dumps({"ok": True, "out": a.out}))
        return 0
    get = json.load(open(a.get))
    out = json.load(open(a.out))
    errs = check(out, get)
    if errs:
        print(json.dumps({"ok": False, "fix": errs}, ensure_ascii=False, indent=1))
        return 1
    save = {"job_id": (get.get("job") or {}).get("id"), "report": out.get("report"),
            "suggestions": out.get("suggestions") or []}
    json.dump(save, open(a.save, "w"), ensure_ascii=False)
    print(json.dumps({"ok": True, "save": a.save, "suggestions": len(save["suggestions"])}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
