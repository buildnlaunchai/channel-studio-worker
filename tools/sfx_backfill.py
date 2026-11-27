#!/usr/bin/env python3
"""One-time: give every open Sounds to add item an ElevenLabs sound (tasks/sfx-backfill.md).

    bin/hub list_sounds_to_add status=all > work/backfill/items.json
    python3 tools/sfx_backfill.py check --items work/backfill/items.json [--out work/backfill/check.json]
    python3 tools/sfx_backfill.py run --items work/backfill/items.json [--feel "…"] [--out work/backfill/report.json]

check: the items to fill (status open — new, or reopened by v17 — and no
       sound with source "elevenlabs"), the ones skipped and why, the
       estimated credits (items × length by type × CREDITS_PER_S; one take
       each, and the worst case with a second take each) and the account's
       remaining credits (GET /v1/user/subscription). Exit 2 when they are
       not enough: stop and report both numbers.
run:   check first (stops the same way), then for each item: make it with
       ElevenLabs as in production (tools/sfx_eleven.py: length by type,
       ≤ 3 s, the prompt, the check, one sharper retry), upload_url
       kind=sound + PUT, add_elevenlabs_sound with to_add_id = the item (it
       becomes done), save_sound_index right away. ElevenLabs busy: the item
       waits and is tried once more at the end. Not enough credits, the key
       or the plan refused: stop; the rest are skipped with that reason.
       Then it finds the videos at Review whose needs now have a new sound
       (a person presses "Add a redo note" on them).
       The report: filled, skipped (with why), credits used, review videos.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import sfx  # noqa: E402
import sfx_eleven as el  # noqa: E402

STOP_REASONS = {"not enough credits", "the ElevenLabs key was refused",
                "the ElevenLabs plan does not allow sound effects"}


def has_eleven(item):
    return bool(sfx.eleven_sounds(item.get("sounds")))


def todo(items):
    """-> (to fill, skipped [{name, why}])."""
    fill, skipped = [], []
    for it in items or []:
        st = (it.get("status") or "open").lower()
        if has_eleven(it):
            skipped.append({"id": it.get("id"), "name": it.get("name"), "why": "already has an ElevenLabs sound"})
        elif st == "dismissed":
            skipped.append({"id": it.get("id"), "name": it.get("name"), "why": "dismissed by a person"})
        elif st != "open":
            skipped.append({"id": it.get("id"), "name": it.get("name"), "why": f"status {st}, not open"})
        else:
            fill.append(it)
    return fill, skipped


def item_cue(item):
    """An item as a cue for tools/sfx_eleven.py: its name is the sound type."""
    return {"name": item.get("name"), "description": item.get("description"), "category": item.get("category"),
            "cue": item.get("description") or item.get("name")}


def lengths(items):
    return [el.length_for(el.cue_type(item_cue(it)), None, item_cue(it)) for it in items]


def credit_check(items, remaining):
    """items × length × the per-second rate against the remaining credits."""
    ls = lengths(items)
    est = el.estimate_credits(ls)
    return {"items": len(items), "seconds": round(sum(ls), 2), "rate_per_s": el.CREDITS_PER_S,
            "estimate": est, "worst_case": el.estimate_credits(ls, takes=2), "remaining": remaining,
            "enough": remaining is not None and remaining >= est}


def check(items, credits_fn=None):
    fill, skipped = todo(items)
    remaining = (credits_fn or el.remaining_credits)()["remaining"]
    res = credit_check(fill, remaining)
    res.update(fill=[{"id": it.get("id"), "name": it.get("name")} for it in fill], skipped=skipped)
    return res


def run(items, workdir, feel=None, make_fn=None, hub_fn=None, upload_fn=None, index_fn=None, credits_fn=None):
    hub_fn = hub_fn or sfx.hub
    chk = check(items, credits_fn)
    if not chk["enough"]:
        return dict(chk, stopped=f"Not enough ElevenLabs credits: about {chk['estimate']} needed, "
                                 f"{chk['remaining']} left. Nothing was made.")
    state = {}
    make_fn = make_fn or (lambda cue: el.make(cue, os.path.join(workdir, "raw"), feel, state=state))
    upload_fn = upload_fn or (lambda p, n: sfx.upload(p, n, None, hub_fn))
    index_fn = index_fn or sfx.index_sound
    fill, skipped = todo(items)
    filled, waiting, credits, stopped = [], [], 0, None

    def one(it):
        nonlocal credits
        m = make_fn(item_cue(it))
        credits += m.get("credits", 0)
        idx = index_fn(m["file"])
        key, url = upload_fn(m["file"], it["name"])
        tags = sorted(set((m.get("tags") or []) + (idx.get("tags") or [])))[:40]
        args = {"r2_key": key, "r2_url": url, "name": it["name"],
                "description": (it.get("description") or it["name"])[:2000], "prompt": m["prompt"],
                "model": m["model"], "duration_s": round(float(idx["duration_s"]), 3), "tags": tags,
                "to_add_id": it["id"]}
        ans = hub_fn("add_elevenlabs_sound", args)
        hub_fn("save_sound_index", {"sound_id": ans["id"], "name": it["name"], "tags": tags,
                                    "description": args["description"], "duration_s": args["duration_s"],
                                    "loudness_lufs": idx.get("loudness_lufs"),
                                    "extra": {"onset_s": idx.get("onset_s"), "prompt": m["prompt"], "model": m["model"]},
                                    "embedding": idx["embedding"], "embedding_model": idx["embedding_model"]})
        filled.append({"id": it["id"], "name": it["name"], "sound_id": ans["id"], "credits": m.get("credits", 0),
                       "item_status": ans.get("item_status")})

    queue = list(fill)
    for rnd in (1, 2):                                       # the second round: the busy ones, once more
        for i, it in enumerate(queue):
            if stopped:
                skipped.append({"id": it.get("id"), "name": it.get("name"), "why": f"not started: {stopped}"})
                continue
            try:
                one(it)
            except el.ElevenError as e:
                if e.reason in STOP_REASONS:
                    stopped = el.fail_message(e)
                    skipped.append({"id": it.get("id"), "name": it.get("name"), "why": stopped})
                elif rnd == 1:
                    waiting.append(it)
                else:
                    skipped.append({"id": it.get("id"), "name": it.get("name"), "why": el.fail_message(e)})
            except RuntimeError as e:                          # the Hub refused (e.g. dismissed meanwhile)
                skipped.append({"id": it.get("id"), "name": it.get("name"), "why": f"the Hub refused: {e}"})
        queue, waiting = waiting, []
    rep = dict(chk, filled=filled, skipped=skipped, credits_used=credits, stopped=stopped)
    try:
        rep["review_videos"] = review_videos({f["id"] for f in filled}, {sfx.norm_name(f["name"]) for f in filled}, hub_fn)
    except RuntimeError as e:
        rep["review_videos"], rep["review_error"] = [], str(e)
    return rep


def review_videos(item_ids, names, hub_fn=None):
    """Videos at Review (not uploaded) whose needs now have a new sound: [{episode_id, title, channel, needs}]."""
    hub_fn = hub_fn or sfx.hub
    out = []
    chans = hub_fn("list_channels", {}) or []
    chans = chans.get("channels", chans) if isinstance(chans, dict) else chans
    for ch in chans:
        eps = hub_fn("list_recent_episodes", {"channel_id": ch["id"], "limit": 50}) or []
        eps = eps.get("episodes", eps) if isinstance(eps, dict) else eps
        for e in eps:
            if (e.get("stage") or "") != "review":
                continue
            ep = hub_fn("get_episode", {"episode_id": e["id"]}) or {}
            hits = sorted({n.get("name") for n in ep.get("sound_needs") or []
                           if n.get("item_id") in item_ids or sfx.norm_name(n.get("name")) in names})
            if hits:
                out.append({"episode_id": e["id"], "title": e.get("title") or (ep.get("card") or {}).get("title"),
                            "channel": ch.get("name"), "needs": hits})
    return out


def _items(path):
    with open(path) as f:
        d = json.load(f)
    return d.get("items", d) if isinstance(d, dict) else d


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("check", "run"):
        p = sub.add_parser(name)
        p.add_argument("--items", required=True)
        p.add_argument("--out")
        if name == "run":
            p.add_argument("--feel")
            p.add_argument("--workdir", default=os.path.join(REPO, "work", "backfill"))
    a = ap.parse_args(argv)
    items = _items(a.items)
    try:
        res = check(items) if a.cmd == "check" else run(items, a.workdir, a.feel)
    except el.ElevenError as e:                              # the credits could not be read
        res = {"stopped": el.fail_message(e)}
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w") as f:
            json.dump(res, f, indent=1, ensure_ascii=False)
    print(json.dumps({k: v for k, v in res.items() if k not in ("fill",)}, indent=1, ensure_ascii=False))
    if res.get("stopped") and not res.get("filled"):
        return 2
    return 0 if res.get("enough", True) else 2


if __name__ == "__main__":
    sys.exit(main())
