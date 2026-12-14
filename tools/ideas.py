#!/usr/bin/env python3
"""tools/ideas.py — the daily idea run's checks (Ideas from the Studio Guide, ERP yt_channel_hub_v43.sql).

`bin/hub idea_context channel_id=<id>` answers the brief a run writes ideas from: Channel DNA, the Studio Guide's
current version, or both merged (the Guide wins; `conflicts` says where they differed), the rules, the lessons, the
banned topics, the cast (each member: `approved_rig` = a Character a person approved, `on_screen` = false for a
"voice only" Look), `ready_characters` and every `past_titles` (videos and ideas). `source.source` null = the
channel has neither: skip it.

    python3 tools/ideas.py source work/idea_context.json
        one line: "guide v20", "dna v3", "both: guide v20 + dna v3" or "none" (exit 2 = none: skip the channel)
    python3 tools/ideas.py brief work/idea_context.json
        the brief as text, to write from
    python3 tools/ideas.py check work/ideas.json --context work/idea_context.json [--out work/ideas.ready.json]
        fills dna_version / guide_version from the source, lower-cases the cast keys, marks needs_new_character
        for any key that is not a ready character, refuses a repeat of a past title, an unknown cast key without
        new_character, and fewer than READY_SHARE of the ideas on the ready cast (when the channel has one).
        exit 1 = problems (printed); the --out file is what `bin/hub save_ideas @...` sends.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

IDEAS_PER_RUN = 5
#: at least this share of a run's ideas use only characters with an approved rig (4 of 5)
READY_SHARE = 0.8
KEY_RE = re.compile(r"^[a-z][a-z0-9_-]{0,39}$")


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", (t or "").strip().lower())


def source_of(ctx: dict) -> dict:
    s = ctx.get("source") or {}
    return {
        "source": s.get("source"),
        "dna_version": s.get("dna_version"),
        "guide_version": s.get("guide_version"),
        "label": s.get("label"),
    }


def source_line(ctx: dict) -> str:
    s = source_of(ctx)
    if s["source"] == "both":
        return f"both: guide v{s['guide_version']} + dna v{s['dna_version']}"
    if s["source"] == "guide":
        return f"guide v{s['guide_version']}"
    if s["source"] == "dna":
        return f"dna v{s['dna_version']}"
    return "none"


def ready_keys(ctx: dict) -> set[str]:
    """Cast keys an idea may use freely: approved characters, and voices that are never on screen."""
    out = {str(k).lower() for k in ctx.get("ready_characters") or []}
    for c in ctx.get("cast") or []:
        if c.get("key") and c.get("on_screen") is False:
            out.add(str(c["key"]).lower())
    return out


def cast_keys(ctx: dict) -> set[str]:
    return {str(c["key"]).lower() for c in ctx.get("cast") or [] if c.get("key")}


def brief_text(ctx: dict) -> str:
    ch = ctx.get("channel") or {}
    s = source_of(ctx)
    lines = [f"# Ideas for {ch.get('name') or ch.get('id')} — {s['label'] or 'no source'}", ""]
    for k, v in (ctx.get("brief") or {}).items():
        lines.append(f"- **{k}**: {v}")
    for c in ctx.get("conflicts") or []:
        lines.append(f"- (DNA said {c.get('field')}: {c.get('dna')!r}; the Guide wins: {c.get('guide')!r})")
    if ctx.get("banned_topics"):
        lines += ["", "## Never", *[f"- {t}" for t in ctx["banned_topics"]]]
    if ctx.get("rules"):
        lines += ["", "## Rules", *[f"- {t}" for t in ctx["rules"]]]
    if ctx.get("lessons"):
        lines += ["", "## Lessons", *[f"- {t}" for t in ctx["lessons"]]]
    ready = ready_keys(ctx)
    if ctx.get("cast"):
        lines += ["", "## Cast (prefer the ready ones)"]
        for c in ctx["cast"]:
            tag = "ready" if str(c.get("key", "")).lower() in ready else (
                f"needs a character ({c.get('character_status') or 'none yet'})")
            lines.append(f"- `{c.get('key')}` {c.get('name') or ''} — {c.get('role') or ''}; {c.get('look') or ''} [{tag}]")
    rep = ctx.get("repertory") or {}
    if rep.get("supporting_repertory") and rep.get("repertory"):
        lines += ["", "## Repertory (shared characters for supporting roles: ready; name the role in new_character)"]
        for r in rep["repertory"]:
            lines.append(f"- {r.get('name')} — plays {', '.join(r.get('roles') or []) or r.get('role') or '?'}"
                         + (f" ({', '.join(r.get('tags') or [])})" if r.get("tags") else "") + (f": {r['description']}" if r.get("description") else ""))
    titles = ctx.get("past_titles") or []
    if titles:
        lines += ["", f"## Past titles (never repeat; {len(titles)})", *[f"- {t}" for t in titles[:60]]]
        if len(titles) > 60:
            lines.append(f"- … and {len(titles) - 60} more (all checked by `tools/ideas.py check`)")
    return "\n".join(lines) + "\n"


def repertory_for(text, ctx: dict):
    """ERP v44: the Repertory characters that play `text` (one or more roles: "a doctor and a pilot") when the channel
    uses the Repertory (`ctx.repertory` = bin/hub repertory, merged by --repertory); None when any role has nobody."""
    rep = ctx.get("repertory") or {}
    if not rep.get("supporting_repertory"):
        return None
    import repertory as rp
    names = []
    for part in re.split(r"[,;/]| and ", str(text)):
        part = part.strip()
        if not part:
            continue
        hit = rp.resolve({"role": part, "appearance": "repertory"}, rep)
        if hit["as"] != "repertory":
            return None
        names.append(hit["name"])
    return names or None


def viral_problems(r: dict) -> list[str]:
    """105 (15 Dec 2026): an idea from a viral video carries how its format carries over. Checked when present;
    an idea from a viral video (source_trend_id set) must have a format and its parts."""
    out: list[str] = []
    if r.get("source_trend_id") and not (r.get("format") and r.get("parts")):
        out.append("an idea from a viral video needs format and parts (their part and yours)")
    if "format" in r and (not isinstance(r["format"], str) or len(r["format"]) > 300):
        out.append("format is one line of at most 300 characters")
    if "parts" in r:
        p = r["parts"]
        if not isinstance(p, list) or not 2 <= len(p) <= 10 or not all(
                isinstance(x, dict) and all(isinstance(x.get(k), str) and 0 < len(x[k]) <= 300 for k in ("part", "theirs", "yours")) for x in p):
            out.append("parts is a list of 2-10 {part, theirs, yours}, each at most 300 characters")
    if "why" in r and (not isinstance(r["why"], list) or len(r["why"]) > 8 or not all(isinstance(x, str) and len(x) <= 300 for x in r["why"])):
        out.append("why is a list of at most 8 short lines")
    if "shape" in r and r["shape"] not in ("horizontal", "vertical"):
        out.append("shape is horizontal or vertical")
    if "length_s" in r and (not isinstance(r["length_s"], int) or not 15 <= r["length_s"] <= 3600):
        out.append("length_s is whole seconds, 15-3600")
    if "fit" in r and (not isinstance(r["fit"], str) or len(r["fit"]) > 500):
        out.append("fit is one sentence of at most 500 characters")
    return out


def check(doc: dict, ctx: dict) -> tuple[dict, list[str]]:
    """The save_ideas file, filled and checked against the context. Returns (fixed doc, problems)."""
    problems: list[str] = []
    s = source_of(ctx)
    if not s["source"]:
        return doc, ["the channel has neither Channel DNA nor a Studio Guide: skip it"]
    rows = doc.get("rows")
    if not isinstance(rows, list) or not rows:
        return doc, ["rows must be a non-empty list"]
    past = {_norm(t) for t in ctx.get("past_titles") or []}
    ready, known = ready_keys(ctx), cast_keys(ctx)
    seen: set[str] = set()
    out_rows = []
    on_ready = 0
    for i, r in enumerate(rows, 1):
        r = dict(r)
        title = (r.get("title") or "").strip()
        if not title:
            problems.append(f"idea {i}: no title")
        elif _norm(title) in past:
            problems.append(f"idea {i}: \"{title}\" repeats a past video or idea")
        elif _norm(title) in seen:
            problems.append(f"idea {i}: \"{title}\" is in this run twice")
        seen.add(_norm(title))
        r["dna_version"] = s["dna_version"]
        r["guide_version"] = s["guide_version"]
        chars = r.get("characters") or []
        if not isinstance(chars, list):
            problems.append(f"idea {i}: characters must be a list of cast keys")
            chars = []
        chars = sorted({str(k).strip().lower() for k in chars if str(k).strip()})
        bad = [k for k in chars if not KEY_RE.match(k)]
        if bad:
            problems.append(f"idea {i}: not a cast key: {', '.join(bad)}")
        unknown = [k for k in chars if k not in known]
        new_char = (r.get("new_character") or "").strip() or None
        if unknown and not new_char:
            problems.append(f"idea {i}: {', '.join(unknown)} is not in the cast: name them in new_character")
        not_ready = [k for k in chars if k not in ready]
        # ERP v44: with the Guide switch "Supporting roles: use Repertory" on, a new character the Repertory can play
        # (its role words match a Repertory character's) is available: the idea does not need a new character
        rep = repertory_for(new_char, ctx) if new_char and not not_ready else None
        if rep:
            r["repertory"] = rep
            new_char = None
        needs = bool(not_ready or new_char or (r.get("needs_new_character") and not rep))
        if needs and not new_char and not_ready:
            new_char = ", ".join(not_ready)
        problems += [f"idea {i}: {m}" for m in viral_problems(r)]
        r["characters"] = chars
        r["needs_new_character"] = needs
        r["new_character"] = new_char
        if not needs:
            on_ready += 1
        out_rows.append(r)
    if ctx.get("ready_characters"):  # the channel has someone with an approved rig (on screen)
        need = math.ceil(READY_SHARE * len(out_rows))
        if on_ready < need:
            problems.append(f"only {on_ready} of {len(out_rows)} ideas use only ready characters: at least {need} must "
                            "(the others are marked needs_new_character)")
    return {**doc, "rows": out_rows}, problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("source"); a.add_argument("context")
    b = sub.add_parser("brief"); b.add_argument("context"); b.add_argument("--repertory")
    c = sub.add_parser("check"); c.add_argument("ideas"); c.add_argument("--context", required=True); c.add_argument("--out")
    c.add_argument("--repertory", help="bin/hub repertory (ERP v44): Repertory matches count as available characters")
    args = ap.parse_args(argv)
    ctx = json.loads(Path(args.context).read_text())
    if getattr(args, "repertory", None):
        ctx["repertory"] = json.loads(Path(args.repertory).read_text())
    if args.cmd == "source":
        line = source_line(ctx)
        print(line)
        return 2 if line == "none" else 0
    if args.cmd == "brief":
        sys.stdout.write(brief_text(ctx))
        return 0
    doc = json.loads(Path(args.ideas).read_text())
    fixed, problems = check(doc, ctx)
    if args.out:
        Path(args.out).write_text(json.dumps(fixed, indent=2) + "\n")
    for p in problems:
        print(f"problem: {p}")
    if not problems:
        n = sum(1 for r in fixed["rows"] if r["needs_new_character"])
        print(f"ok: {len(fixed['rows'])} ideas ({source_line(ctx)}), {n} need a new character")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
