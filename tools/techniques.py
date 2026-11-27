#!/usr/bin/env python3
"""Craft techniques in a plan: conflicts and choosing (contract 15).

    python3 tools/techniques.py check <plan.json> <episode.json>
    python3 tools/techniques.py pick <episode.json> <id> [<id> …] [--used <id> …]
    python3 tools/techniques.py drafts <drafts.json> <craft_ref.json>

A conflict goes both ways: technique A conflicts with B when A lists B in
`conflicts_with`, or B lists A (get_episode.techniques[].conflicts_with).
Two conflicting techniques are never used in the same video: the Hub's
log_technique_use refuses the second one.

check → the plan's technique ids (scenes[].techniques) against the active
        techniques: conflicting pairs (exit 1), and ids that are not active
        for this card (retired, or another channel or format).
pick  → the ids in your order of preference (best fit first; ties: the
        less-used first, see `rank`), keeping each one that conflicts with
        nothing kept so far nor with --used (already logged on the card).
        Prints {"kept": […], "dropped": [{"id", "conflicts_with"}]}.
drafts → the Craft Lab run's cards (save_technique_drafts file) against
        get_craft_ref, before saving: names unique and not an active card's
        name (ignoring case), channel_ids only active channels (and not with
        channel_id), conflicts_with only active card ids, a check
        {passed, note} on every card, and with claude_decides false no
        channel_ids or format (the person's scope stays). Exit 1 and the
        problems when any; a card that conflicts with an active card is fine
        when the pair is listed in conflicts_with.
Standard library only.
"""
import argparse
import json
import sys


def techniques_of(obj):
    """get_episode answer, {"techniques": […]} or a list -> the list."""
    if isinstance(obj, dict):
        if isinstance(obj.get("techniques"), list):
            return obj["techniques"]
        for k in ("episode", "result"):
            if isinstance(obj.get(k), dict):
                return techniques_of(obj[k])
        return []
    return obj if isinstance(obj, list) else []


def conflict_map(techniques):
    """{id: {ids it must never meet}}, both ways."""
    m = {}
    for t in techniques:
        for other in t.get("conflicts_with") or []:
            m.setdefault(t["id"], set()).add(other)
            m.setdefault(other, set()).add(t["id"])
    return m


def conflicts_in(ids, techniques):
    """Sorted conflicting pairs among ids."""
    m = conflict_map(techniques)
    ids = list(dict.fromkeys(ids))
    pairs = set()
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            if b in m.get(a, ()):
                pairs.add(tuple(sorted((a, b))))
    return sorted(pairs)


def pick(candidates, techniques, used=()):
    """Greedy, in the given order: keep a technique only when it conflicts
    with nothing kept and nothing already used. -> (kept, dropped)."""
    m = conflict_map(techniques)
    kept, dropped = [], []
    for c in dict.fromkeys(candidates):
        hit = sorted(x for x in list(kept) + list(used) if x in m.get(c, ()))
        if hit:
            dropped.append({"id": c, "conflicts_with": hit})
        else:
            kept.append(c)
    return kept, dropped


def rank(techniques):
    """Less-used first: by use_count, then the oldest last_used_at (never used first)."""
    return sorted(techniques, key=lambda t: (t.get("use_count") or 0, t.get("last_used_at") or "", t.get("name") or ""))


def plan_technique_ids(plan):
    out = []
    for s in plan.get("scenes", []):
        out += s.get("techniques") or []
    return list(dict.fromkeys(out))


def check(plan, techniques):
    """-> {"conflicts": [(a, b)], "not_active": [ids], "names": {id: name}}."""
    ids = plan_technique_ids(plan)
    active = {t["id"] for t in techniques}
    return {"conflicts": conflicts_in(ids, techniques), "not_active": [i for i in ids if i not in active],
            "names": {t["id"]: t.get("name", t["id"]) for t in techniques}}


def validate_drafts(drafts, craft_ref):
    """-> problems (plain English), [] = ready to save."""
    cards = drafts.get("techniques") if isinstance(drafts, dict) else drafts
    ref = craft_ref.get("ref") or {}
    active = {c["id"]: c for c in craft_ref.get("active_cards") or []}
    active_names = {(c.get("name") or "").strip().lower(): c for c in active.values()}
    channels = {c["id"]: c for c in craft_ref.get("channels") or []}
    decides = bool(ref.get("claude_decides"))
    problems, seen = [], {}
    if not isinstance(cards, list) or not 1 <= len(cards) <= 20:
        return ["techniques: 1–20 cards"]
    for i, c in enumerate(cards):
        at = f'card {i + 1} "{c.get("name", "?")}"'
        name = (c.get("name") or "").strip().lower()
        if name in seen:
            problems.append(f"{at}: the same name as card {seen[name] + 1}")
        seen.setdefault(name, i)
        if name in active_names:
            problems.append(f"{at}: an active card is already called that (it would stay a draft): leave it out "
                            "if it does the same job, or name what is new")
        if "channel_id" in c and "channel_ids" in c:
            problems.append(f"{at}: give channel_ids or channel_id, not both")
        if not decides and ("channel_ids" in c or "channel_id" in c or "format" in c):
            problems.append(f"{at}: the person chose the scope (claude_decides is false): leave channel_ids, "
                            "channel_id and format out")
        for cid in c.get("channel_ids") or []:
            ch = channels.get(cid)
            if ch is None:
                problems.append(f"{at}: channel {cid} is not a channel")
            elif ch.get("active") is False:
                problems.append(f"{at}: channel \"{ch.get('name', cid)}\" is inactive (the card would stay a draft)")
        for tid in c.get("conflicts_with") or []:
            if tid not in active:
                problems.append(f"{at}: conflicts_with lists {tid}, which is not an active card")
        chk = c.get("check")
        if not isinstance(chk, dict) or not isinstance(chk.get("passed"), bool) \
                or not (isinstance(chk.get("note"), str) and 1 <= len(chk["note"].strip()) <= 2000):
            problems.append(f"{at}: check must be {{passed: true|false, note: 1–2000 characters}}")
    return problems


def _load(path):
    with open(path) as f:
        return json.load(f)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("plan")
    c.add_argument("episode")
    p = sub.add_parser("pick")
    p.add_argument("episode")
    p.add_argument("ids", nargs="+")
    p.add_argument("--used", nargs="*", default=[])
    d = sub.add_parser("drafts")
    d.add_argument("drafts")
    d.add_argument("craft_ref")
    a = ap.parse_args(argv)
    if a.cmd == "drafts":
        problems = validate_drafts(_load(a.drafts), _load(a.craft_ref))
        print(json.dumps({"ok": not problems, "problems": problems}, indent=1, ensure_ascii=False))
        return 1 if problems else 0
    techs = techniques_of(_load(a.episode))
    if a.cmd == "pick":
        kept, dropped = pick(a.ids, techs, a.used)
        print(json.dumps({"kept": kept, "dropped": dropped}, indent=1))
        return 0
    plan = _load(a.plan)
    for k in ("plan", "body"):
        if "scenes" not in plan and isinstance(plan.get(k), dict):
            plan = plan[k]
    r = check(plan, techs)
    n = r["names"]
    print(json.dumps({"conflicts": [[n.get(x, x), n.get(y, y)] for x, y in r["conflicts"]],
                      "not_active": r["not_active"]}, indent=1, ensure_ascii=False))
    return 1 if r["conflicts"] else 0


if __name__ == "__main__":
    sys.exit(main())
