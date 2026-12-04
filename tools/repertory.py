#!/usr/bin/env python3
"""The shared Repertory (ERP v44): CUSTOM characters (each its own fixed look, built from a parts sheet like any
character) that any channel may use for SUPPORTING roles, when its Guide switch "Supporting roles: use Repertory" is on
(default off: nothing changes).

    python3 tools/repertory.py fetch <channel_id> --out $W/repertory.json [--public <kit>/public]
                                       # bin/hub repertory: the switch, the restyle and the Repertory characters (their files)
    python3 tools/repertory.py plan $W/plan.json --cast $W/characters.json --repertory $W/repertory.json [--out $W/who.json]
                                       # who plays every person of every scene (and the alternatives), "Claude draws them"
    python3 tools/repertory.py people $W/cast-needs.json --cast $W/characters.json --repertory $W/repertory.json --out $W/cast-needs.ready.json
                                       # 4 Dec 2026: the who-is-on-screen list with the Repertory applied (save THAT one)
    python3 tools/repertory.py channel $W/repertory.json --cast $W/characters.json --out <kit>/public/built
                                       # the Repertory characters in this channel's outline and colors (as the Extras)

WHO PLAYS A PERSON a scene needs (the Hub shows the same: _shared/hubRepertory.ts):
  (a) the channel's own approved character (`cast:` in the plan, its name or role) — the main cast always wins;
  (b) with the switch on, the best Repertory match for a supporting role (`appearance: "repertory"` with its `role`):
      its role words first (x3), then its gender and age tags against the person's words (x1), then its description and
      look (x1); a tie is broken by name, then id, so the same plan always gets the same character; the others that
      also match are listed as `alternatives`;
  (c) 3 Dec 2026: no role match -> the NEAREST Repertory character (its gender, age and look words against the person's;
      `nearest: true`). Never the nearest member of the channel's own cast: a cast member plays only themselves;
  (d) 4 Dec 2026: nobody near by words, but an everyday person (a shareholder, a customer, a neighbour: EVERYDAY) ->
      the least used Repertory character of the same age group (and gender, when given): `fallback: true`;
  (e) nobody at all (a role that needs its own outfit or body, an astronaut, a knight, a dog): Claude draws the person
      in code (`appearance: "new"`). A plan's "new" person is cast by these rules too (`plan` exits 1 and lists them
      under `use_repertory`); only a `reason` keeps them "new" (e.g. "a real person, drawn as an original figure").
A person's choice wins: `plays: "<character id>"` on the plan's person, from a note line of Review script and plan
("Plays for S3 · the doctor: Dana (character id …)"). Crowds and Extras are unchanged.

In Remotion: cast.ts `repertoryActor(repertory, characterId, moves)` — the channel-style copy when it was made
(`channel` above, repertory_restyle "channel"), else the character as drawn.
"""
import argparse
import colorsys
import json
import os
import re
import shutil
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import png_io  # noqa: E402

STOP = {"the", "and", "with", "for", "from", "into", "his", "her", "their", "she", "him", "who", "are", "was", "has", "this",
        "that", "a", "an", "of", "in", "on", "at", "to"}
# a few role words people write differently (a word → the word the Repertory uses)
SYNONYMS = {"cop": "police", "officer": "police", "policeman": "police", "policewoman": "police", "physician": "doctor", "medic": "nurse",
            "grandfather": "grandpa", "granddad": "grandpa", "grandmother": "grandma", "granny": "grandma", "grandmom": "grandma",
            "journalist": "reporter", "correspondent": "reporter", "guard": "security", "watchman": "security", "presenter": "anchor",
            "newsreader": "anchor", "kid": "child", "toddler": "child", "baby": "child", "scammer": "scam", "fraudster": "scam",
            "cook": "chef", "boss": "manager", "executive": "manager", "attorney": "lawyer", "builder": "construction",
            "janitor": "cleaner", "trucker": "driver", "cabbie": "driver", "taxi": "driver", "shopkeeper": "shop", "storekeeper": "shop",
            "programmer": "hacker", "coder": "hacker", "lady": "woman", "gentleman": "man", "guy": "man", "old": "elder", "elderly": "elder",
            "senior": "elder", "teenager": "teen", "teenage": "teen", "pupil": "student", "schoolboy": "boy", "schoolgirl": "girl"}
ROLE_W, TAG_W, DESC_W = 3, 1, 1
# 4 Dec 2026: an everyday person (a shareholder, a customer, a neighbour) needs no costume, so when nothing in the
# Repertory is near by its words, any Repertory character of the same age group (and gender, when given) can play
# them. A role that needs its own outfit or body (an astronaut, a knight, a dog) never falls back: Claude draws it.
EVERYDAY = {"shareholder", "investor", "stockholder", "customer", "client", "shopper", "buyer", "consumer", "user",
            "viewer", "voter", "citizen", "resident", "neighbor", "neighbour", "person", "people", "man", "woman",
            "worker", "employee", "staff", "owner", "homeowner", "renter", "tenant", "taxpayer", "saver", "parent",
            "father", "mother", "dad", "mom", "friend", "passenger", "commuter", "tourist", "traveler", "traveller",
            "businessman", "businesswoman", "businessperson", "entrepreneur", "founder", "member", "fan", "audience",
            "public", "spectator", "onlooker", "bystander", "stranger", "local", "villager", "townsperson", "guest",
            "visitor", "caller", "applicant", "candidate", "colleague", "coworker", "partner", "spouse", "husband",
            "wife", "boyfriend", "girlfriend", "adult", "young", "elder", "teen", "child", "boy", "girl", "everyday",
            "ordinary", "average", "typical", "regular", "random", "generic", "original", "figure", "stylized",
            "stylised", "simple", "anonymous", "unnamed", "small", "retail", "amazon", "company", "investor"}
CHILD_WORDS = {"child", "boy", "girl", "teen", "infant", "minor"}


class RepertoryError(ValueError):
    pass


def hub(tool, args):
    import characters as ch
    return ch.hub(tool, args)


# ---------------------------------------------------------------- words and matching

def stem(w):
    w = re.sub(r"'s$", "", w)
    w = re.sub(r"ies$", "y", w) if len(w) > 4 else w
    w = re.sub(r"(es|s)$", "", w) if len(w) > 3 and not w.endswith("ss") else w
    return SYNONYMS.get(w, w)


def words_of(text):
    """The words of a text that can name a role, a gender or an age (stemmed, synonyms folded, no little words)."""
    out = set()
    for w in re.sub(r"[^a-z0-9\s-]+", " ", str(text or "").lower()).replace("-", " ").split():
        if len(w) > 1 and w not in STOP:
            out.add(stem(w))
    return out


def score(r, role, words=""):
    """How well a Repertory character fits a person (0 = not at all). Its role words must meet the person's role."""
    want = words_of(role)
    roles = set().union(*[words_of(x) for x in (r.get("roles") or [])], words_of(r.get("role")))
    hit = want & roles
    if not hit:
        return 0, []
    extra = words_of(words) | want
    tags = set().union(*[words_of(x) for x in (r.get("tags") or [])]) if r.get("tags") else set()
    desc = words_of(" ".join(str(r.get(k) or "") for k in ("description", "look")))
    s = ROLE_W * len(hit) + TAG_W * len(extra & tags) + DESC_W * len(extra & desc - hit)
    return s, sorted(hit | (extra & tags))


def usage_of(r, plan_ref=None):
    """A Repertory character's use in this channel (bin/hub repertory → `uses`, ERP v45), leaving out the plan being made
    (so the same plan always gets the same answer) -> (count, last_at ISO text or "")."""
    uses = [u for u in (r.get("uses") or []) if isinstance(u, dict) and (not plan_ref or u.get("ref") != plan_ref)]
    return len(uses), max((str(u.get("at") or "") for u in uses), default="")


def resolve(person, rep, cast_keys=(), scene_text="", exclude=(), plan_ref=None, fallback=False):
    """Who plays one person: {"as": "cast"|"repertory"|"new", …} (the order above). `rep` = bin/hub repertory.
    hub batch v45: matches with the same score go to the one this channel used least often, then least recently (the
    plan being made left out: `plan_ref`), then by name and id; `exclude` = characters already playing someone else in
    this video (the same face never plays two roles): the next match plays, else "Claude draws them"."""
    if not isinstance(person, dict):
        raise RepertoryError("a person is an object")
    ck = person.get("cast")
    if ck and ck in cast_keys:
        return {"as": "cast", "key": ck}
    role = str(person.get("role") or person.get("name") or "").strip()
    rep = rep or {}
    exclude = set(exclude or ())
    if rep.get("supporting_repertory") and role:
        words = " ".join(str(person.get(k) or "") for k in ("name", "look", "description")) + " " + scene_text
        scored = []
        for r in rep.get("repertory") or []:
            s, why = score(r, role, words)
            if s > 0:
                n, last = usage_of(r, plan_ref)
                scored.append((-s, n, last, str(r.get("name") or ""), str(r.get("character_id")), r, why))
        scored.sort(key=lambda x: x[:5])
        free = [x for x in scored if x[4] not in exclude]
        if scored and not free:
            who = f"{role[:1].upper()}{role[1:]}"
            near = nearest(person, rep, scene_text, exclude, plan_ref, fallback)
            if near:
                return near
            return {"as": "new", "text": f"{who}: Claude draws them in code", "same_face": True,
                    "warning": f"{who}: every Repertory match already plays someone else in this video "
                               f"({', '.join(x[3] for x in scored)}); give them appearance new"}
        if free:
            pick = person.get("plays")
            chosen = next((x for x in free if x[4] == pick), None) if pick else None
            if pick and not chosen and pick not in exclude:
                hit = next((r for r in rep.get("repertory") or [] if str(r.get("character_id")) == pick), None)
                if hit:
                    chosen = (0, 0, "", hit.get("name"), pick, hit, ["picked for this scene"])
            best = chosen or free[0]
            out = {"as": "repertory", "character_id": best[4], "name": best[5].get("name"), "score": -best[0], "why": best[6],
                   "picked": bool(chosen), "alternatives": [{"character_id": x[4], "name": x[5].get("name"), "score": -x[0]}
                                                            for x in free if x[4] != best[4]][:5]}
            if pick and not chosen and pick in exclude:
                out["warning"] = f"{best[5].get('name')} plays {role}: the picked character already plays someone else in this video"
            tie = [x for x in free if x[0] == best[0]]
            if not chosen and len(tie) > 1:
                out["tie"] = {"of": len(tie), "uses": best[1]}       # the variety rule decided between equal matches
            return out
    who = f"{role[:1].upper()}{role[1:]}" if role else "This person"
    if rep.get("supporting_repertory") and role:
        near = nearest(person, rep, scene_text, exclude, plan_ref, fallback)
        if near:
            return near
    return {"as": "new", "text": f"{who}: Claude draws them in code"}


def near_score(r, words):
    """How close a Repertory character is to a person when no role matches: its tags (gender, age) and its
    description and look against the person's words (0 = nothing in common)."""
    tags = set().union(*[words_of(x) for x in (r.get("tags") or [])]) if r.get("tags") else set()
    desc = words_of(" ".join(str(r.get(k) or "") for k in ("description", "look", "role")))
    desc |= set().union(*[words_of(x) for x in (r.get("roles") or [])]) if r.get("roles") else set()
    return TAG_W * len(words & tags) + DESC_W * len(words & desc - tags), sorted(words & (tags | desc))


def _fallback(person, rep, exclude=(), plan_ref=None):
    """4 Dec 2026: nothing near by its words, and the person is an everyday person (EVERYDAY) -> the least used
    Repertory character of the same age group (a child only plays a child) and, when the person's words give one,
    the same gender. None for a role that needs its own outfit or body."""
    role_words = words_of(" ".join(str(person.get(k) or "") for k in ("role", "name")))
    if not role_words or not role_words <= EVERYDAY:
        return None
    words = role_words | words_of(" ".join(str(person.get(k) or "") for k in ("look", "description", "gender", "age")))
    child = bool(words & CHILD_WORDS)
    gender = {"man"} if words & {"man", "boy", "father", "dad", "husband", "boyfriend", "businessman"} else \
        {"woman"} if words & {"woman", "girl", "mother", "mom", "wife", "girlfriend", "businesswoman"} else set()
    picks = []
    for r in rep.get("repertory") or []:
        cid = str(r.get("character_id"))
        if cid in set(exclude or ()):
            continue
        tags = set().union(*[words_of(x) for x in (r.get("tags") or [])]) if r.get("tags") else set()
        tags |= set().union(*[words_of(x) for x in (r.get("roles") or [])]) if r.get("roles") else set()
        if bool(tags & CHILD_WORDS) != child:
            continue
        if gender and gender == {"man"} and tags & {"woman", "girl"}:
            continue
        if gender and gender == {"woman"} and tags & {"man", "boy"}:
            continue
        n, last = usage_of(r, plan_ref)
        picks.append((n, last, str(r.get("name") or ""), cid, r))
    if not picks:
        return None
    picks.sort(key=lambda x: x[:4])
    n, last, name, cid, r = picks[0]
    return {"as": "repertory", "character_id": cid, "name": r.get("name"), "score": 0,
            "why": ["an everyday person: the least used Repertory character of the same age group"],
            "nearest": True, "fallback": True, "picked": False,
            "alternatives": [{"character_id": x[3], "name": x[4].get("name"), "score": 0} for x in picks[1:6]]}


def nearest(person, rep, scene_text="", exclude=(), plan_ref=None, fallback=False):
    """3 Dec 2026: no Repertory role matches -> the Repertory character nearest to the person (never a cast member).
    `fallback` (4 Dec 2026, who_plays and `people`): nothing near by its words -> an everyday person still gets one
    (`_fallback`)."""
    # the person's own words only (never the scene's: a hospital scene does not make a stranger a doctor)
    words = words_of(" ".join(str(person.get(k) or "") for k in ("role", "name", "look", "description", "gender", "age")))
    scored = []
    for r in rep.get("repertory") or []:
        if str(r.get("character_id")) in set(exclude or ()):
            continue
        s, why = near_score(r, words)
        if s > 0:
            n, last = usage_of(r, plan_ref)
            scored.append((-s, n, last, str(r.get("name") or ""), str(r.get("character_id")), r, why))
    if not scored:
        return _fallback(person, rep, exclude, plan_ref) if fallback else None
    scored.sort(key=lambda x: x[:5])
    best = scored[0]
    return {"as": "repertory", "character_id": best[4], "name": best[5].get("name"), "score": -best[0], "why": best[6],
            "nearest": True, "picked": False,
            "alternatives": [{"character_id": x[4], "name": x[5].get("name"), "score": -x[0]} for x in scored[1:6]]}


def scene_text(scene):
    parts = []
    for k in ("set", "title", "text", "vo", "narration", "action", "description", "summary", "visual", "story_reason"):
        v = scene.get(k)
        if isinstance(v, str):
            parts.append(v)
    return " ".join(parts)


def _ident(p, name):
    """Who a person IS across the video's scenes: their name, else their role (the same person keeps one character)."""
    return re.sub(r"\s+", " ", str(p.get("name") or p.get("role") or name or "").strip().lower())


def who_plays(plan, cast, rep, plan_ref=None):
    """Every person of every scene: who plays them (cast, Repertory with its alternatives, or new). -> {"people",
    "needs_new", "warnings"} — `needs_new` lists the supporting roles nobody in the Repertory matches (make them
    appearance new). ERP v45 rules: the same person keeps one Repertory character in every scene; the same character
    never plays two different people in one video (a person's own pick is placed first, then scene order; the next
    match plays, else a warning and "Claude draws them"); ties go to the least used in this channel (`plan_ref`
    leaves this plan out of the counts)."""
    by_key = {c["key"]: c for c in (cast or {}).get("characters") or []}
    by_name = {}
    for c in by_key.values():
        for n in (c.get("name"), c.get("role"), c.get("key")):
            if n:
                by_name.setdefault(str(n).strip().lower(), c["key"])
    slots, rep_people = [], []
    for s in plan.get("scenes") or []:
        sid, text = s.get("id", "?"), scene_text(s)
        for p in s.get("characters") or []:
            if not isinstance(p, dict):
                continue
            name = p.get("name") or p.get("role") or p.get("cast") or ""
            key = p.get("cast") or (by_name.get(str(name).strip().lower()) if p.get("appearance") is None else None)
            if key in by_key:
                slots.append({"scene": sid, "name": p.get("name") or by_key[key]["name"], "as": "cast", "key": key})
            elif p.get("appearance") == "repertory" or (p.get("appearance") == "new" and (rep or {}).get("supporting_repertory")
                                                        and not (p.get("reason") or p.get("new_reason"))
                                                        and p.get("importance") != "main"):
                # 4 Dec 2026: "new" is only for someone the Repertory cannot play (or with a `reason`, e.g. a real
                # person drawn as an original figure): with the switch on, a "new" person is cast like a supporting role
                slot = {"scene": sid, "name": name, "_p": p, "_text": text, "_ident": _ident(p, name),
                        "_was_new": p.get("appearance") == "new"}
                slots.append(slot)
                rep_people.append(slot)
            else:
                slots.append({"scene": sid, "name": name, "as": p.get("appearance") or "unknown"})
    plays_of, ident_of, warnings = {}, {}, []
    # a person's own pick first (it claims its character), then everyone else in scene order
    for slot in sorted(rep_people, key=lambda x: 0 if x["_p"].get("plays") else 1):
        ident = slot["_ident"]
        if ident in plays_of:
            slot["_res"] = dict(plays_of[ident])
            continue
        taken = {cid for cid, who in ident_of.items() if who != ident}
        r = resolve(slot["_p"], rep, by_key, slot["_text"], exclude=taken, plan_ref=plan_ref, fallback=True)
        if r.get("warning"):
            warnings.append(f"{slot['scene']}: {r['warning']}")
        if r["as"] == "repertory":
            ident_of[r["character_id"]] = ident
        plays_of[ident] = r
        slot["_res"] = r
    out, needs = [], []
    for slot in slots:
        if "_p" not in slot:
            out.append(slot)
            continue
        r, p, sid, name = slot["_res"], slot["_p"], slot["scene"], slot["name"]
        if slot.get("_was_new"):
            if r["as"] == "new":
                out.append({"scene": sid, "name": name, "as": "new"})
                continue
            warnings.append(f"{sid}: {name} was appearance new, but the Repertory's {r['name']} can play them: "
                            f"set appearance repertory (or give a reason why Claude must draw them)")
            out.append({**{k: v for k, v in r.items() if k not in ("name", "warning")}, "scene": sid, "name": name,
                        "played_by": r["name"], "was_new": True})
            continue
        if r["as"] == "new":
            needs.append({"scene": sid, "role": p.get("role") or name, "text": r["text"], **({"same_face": True} if r.get("same_face") else {})})
            out.append({"scene": sid, "name": name, "as": "missing", "text": r["text"]})
        else:
            out.append({**{k: v for k, v in r.items() if k not in ("name", "warning")}, "scene": sid, "name": name, "played_by": r["name"]})
    promote = [x for x in out if x.get("was_new")]
    return {"people": out, "needs_new": needs, "warnings": sorted(set(warnings)), "use_repertory": promote}


def people(needs, cast, rep, plan_ref=None):
    """4 Dec 2026: the "who is on screen" list (bin/hub set_cast_needs: [{name, kind, cast_key?, role?, scenes}]) with
    the Repertory applied: every person marked `new` (no `reason`) or `repertory` is cast by the rules above (role
    match, else the nearest, else an everyday person's fallback); only someone nobody in the Repertory can play stays
    `new`. -> {"people": the list to save (each Repertory one with `character_id` and `played_by`), "changed",
    "warnings"}. The switch off (or Only Claude) -> the list as it was."""
    items = needs.get("people") if isinstance(needs, dict) else needs
    if not isinstance(items, list):
        raise RepertoryError("the who-is-on-screen list is a JSON list (or {\"people\": [...]})")
    keys = {c.get("key") for c in (cast or {}).get("characters") or []}
    out, changed, taken = [], [], {}
    on = bool((rep or {}).get("supporting_repertory"))
    for p in items:
        if not isinstance(p, dict):
            raise RepertoryError("every person is an object")
        kind = p.get("kind")
        if not on or kind == "cast" or (kind == "new" and (p.get("reason") or p.get("new_reason") or p.get("importance") == "main")) \
                or kind not in ("new", "repertory"):
            out.append(p)
            continue
        ident = _ident(p, p.get("name"))
        person = {"name": p.get("name"), "role": p.get("role") or p.get("name"), "look": p.get("look"),
                  "plays": p.get("character_id") or p.get("plays")}
        excl = {cid for cid, who in taken.items() if who != ident}
        r = resolve(person, rep, keys, "", exclude=excl, plan_ref=plan_ref, fallback=True)
        if r["as"] == "repertory":
            taken[r["character_id"]] = ident
            q = {**p, "kind": "repertory", "character_id": r["character_id"], "played_by": r["name"]}
            if r.get("nearest"):
                q["nearest"] = True
            if kind != "repertory" or p.get("character_id") != r["character_id"]:
                changed.append(f"{p.get('name')}: played by the Repertory's {r['name']}"
                               + (" (nearest)" if r.get("nearest") else ""))
            out.append(q)
        else:
            q = {**p, "kind": "new"}
            if kind != "new":
                changed.append(f"{p.get('name')}: nobody in the Repertory can play them: Claude draws them")
            out.append(q)
    return {"people": out, "changed": changed, "warnings": []}


# ---------------------------------------------------------------- the channel's style (outline and colors), as the Extras

def _hex(h):
    return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], float) / 255.0


def _skinlike(rgb):
    h, l, s = colorsys.rgb_to_hls(*rgb)
    return h <= 0.14 and 0.25 <= l <= 0.9 and 0.15 <= s <= 0.8


def restyle_piece(rgba, style):
    """A piece in the channel's style (tools/family_style.py: line, ink, palette): its outline (the darkest
    pixels) in the channel's ink, each clothing color moved to the nearest palette color (extras._nearest; skin,
    near-black and near-white kept). Float RGBA."""
    import family_style as extras
    a = np.array(rgba, dtype=np.float64, copy=True)
    if a.max() > 1.0 + 1e-6:
        a /= 255.0
    op = a[..., 3] > 0.05
    if not op.any():
        return a
    rgb = a[..., :3]
    lum = rgb @ np.array([0.299, 0.587, 0.114])
    dark = op & (lum < 0.22)
    t = np.clip((0.22 - lum) / 0.22, 0, 1)[..., None]
    rgb[dark] = (rgb * (1 - t) + _hex(style.get("ink") or extras.NEUTRAL["ink"]) * t)[dark]
    pal = style.get("palette") or []
    if pal:
        q = (np.round(rgb[op & ~dark] * 15) / 15).reshape(-1, 3)
        if q.size:
            cols, counts = np.unique(q, axis=0, return_counts=True)
            for c in cols[np.argsort(-counts)][:8]:
                _h, l, s = colorsys.rgb_to_hls(*c)
                if s < 0.18 or l < 0.12 or l > 0.92 or _skinlike(c):
                    continue
                target = _hex(extras._nearest("#%02X%02X%02X" % tuple(int(round(v * 255)) for v in c), pal))
                near = op & ~dark & (np.abs(rgb - c).max(axis=2) < 0.1)
                rgb[near] = np.clip(rgb[near] + (target - c), 0, 1)
    a[..., :3] = rgb
    return a


def style_of_cast(cast, built_root=None):
    """The channel's family style, (tools/family_style.py)."""
    import characters as ch
    import family_style as extras
    return extras.style_of(ch.family(cast, built_root))


def restyle_character(folder, style, out_root):
    """A downloaded Repertory character (its built library folder) -> a copy in the channel's style under a new library
    id built-rs<style>-…, cached by the style (the same style again is not redone). -> (folder, library id)."""
    import family_style as extras
    with open(os.path.join(folder, "parts.json"), encoding="utf-8") as fh:
        m = json.load(fh)
    lid = re.sub(r"[^a-z0-9-]", "", f"built-rs{extras.style_hash(style)[:6]}-{m['library'][len('built-'):]}")[:40].rstrip("-")
    dest = os.path.join(out_root, lid)
    if os.path.isfile(os.path.join(dest, "parts.json")):
        return dest, lid
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    shutil.copytree(folder, dest, ignore=shutil.ignore_patterns("source"))
    for f in m.get("files") or []:
        p = os.path.join(dest, f)
        if f.endswith(".png") and "/thumbs/" not in f and os.path.isfile(p):
            img = restyle_piece(png_io.read_rgba(p), style)
            png_io.write_png(p, (np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8))
    m["library"] = lid
    m["name"] = (m.get("name") or "") + " (channel style)"
    with open(os.path.join(dest, "parts.json"), "w", encoding="utf-8") as fh:
        json.dump(m, fh, separators=(",", ":"))
    return dest, lid


# ---------------------------------------------------------------- fetch

def fetch(channel_id, hub_fn=None, built_root=None, download_fn=None, public=None):
    """bin/hub repertory -> the answer, each Repertory character's built files downloaded (built_root; with `public`,
    copied into <kit>/public/built/<lib>) and registered under `built` like a built cast member (cast.ts)."""
    import characters as ch
    ans = (hub_fn or hub)("repertory", {"channel_id": channel_id})
    if not isinstance(ans, dict):
        raise RepertoryError("repertory answered nothing usable")
    built = {}
    for r in ans.get("repertory") or []:
        lib = str(r.get("library") or "")
        if lib.startswith(ch.BUILT_PREFIX) and r.get("rig"):
            got = ch.download_built({**r, "key": f"rep-{str(r.get('character_id'))[:8]}"}, built_root, download_fn, public)
            built[lib] = {**got, "folder": os.path.join(built_root or ch.BUILT_ROOT, lib)}
    if built:
        ans["built"] = built
    return ans


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("channel_id")
    f.add_argument("--out", required=True)
    f.add_argument("--public")
    p = sub.add_parser("plan")
    p.add_argument("plan")
    p.add_argument("--cast", required=True)
    p.add_argument("--repertory", required=True)
    p.add_argument("--out")
    p.add_argument("--episode", help="ERP v45: this plan's episode id (its own Repertory use is left out of the variety counts)")
    pe = sub.add_parser("people", help="4 Dec 2026: the who-is-on-screen list with the Repertory applied (before set_cast_needs)")
    pe.add_argument("needs")
    pe.add_argument("--cast", required=True)
    pe.add_argument("--repertory", required=True)
    pe.add_argument("--out", required=True)
    pe.add_argument("--episode")
    c = sub.add_parser("channel")
    c.add_argument("repertory")
    c.add_argument("--cast", required=True)
    c.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "fetch":
        ans = fetch(a.channel_id, public=a.public)
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(ans, fh, indent=1)
        print(json.dumps({"supporting_repertory": ans.get("supporting_repertory"), "repertory": len(ans.get("repertory") or [])}))
        return 0
    if a.cmd == "people":
        with open(a.needs, encoding="utf-8") as fh:
            needs = json.load(fh)
        with open(a.cast, encoding="utf-8") as fh:
            cast = json.load(fh)
        with open(a.repertory, encoding="utf-8") as fh:
            rep = json.load(fh)
        res = people(needs, cast, rep, plan_ref=f"episode:{a.episode}" if a.episode else None)
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(res["people"], fh, indent=1)
        for line in res["changed"]:
            print(line)
        n_rep = sum(1 for x in res["people"] if x.get("kind") == "repertory")
        n_new = sum(1 for x in res["people"] if x.get("kind") == "new")
        print(json.dumps({"people": len(res["people"]), "repertory": n_rep, "new": n_new, "changed": len(res["changed"])}))
        return 0
    with open(a.cast if a.cmd == "channel" else a.plan, encoding="utf-8") as fh:
        first = json.load(fh)
    if a.cmd == "plan":
        with open(a.cast, encoding="utf-8") as fh:
            cast = json.load(fh)
        with open(a.repertory, encoding="utf-8") as fh:
            rep = json.load(fh)
        res = who_plays(first, cast, rep, plan_ref=f"episode:{a.episode}" if a.episode else None)
        if a.out:
            with open(a.out, "w", encoding="utf-8") as fh:
                json.dump(res, fh, indent=1)
        for x in res["people"]:
            if x["as"] == "repertory":
                alts = ", ".join(y["name"] for y in x["alternatives"])
                print(f"{x['scene']}: {x['name']} — played by {x['played_by']} ({', '.join(x['why'])})" + (f"; also matches: {alts}" if alts else ""))
        for x in res["needs_new"]:
            print(f"Claude draws: {x['scene']}: {x['text']}")
        for w in res.get("warnings") or []:
            print(f"warning: {w}")
        # 4 Dec 2026: a person the plan marked "new" whom the Repertory can play: fix the plan (exit 1)
        return 1 if res.get("use_repertory") else 0
    with open(a.repertory, encoding="utf-8") as fh:
        rep = json.load(fh)
    if rep.get("repertory_restyle") == "original":
        print("this channel draws Repertory characters as drawn: nothing to restyle")
        return 0
    style = style_of_cast(first)
    print(json.dumps(channel_copies(rep, style, a.out)))
    with open(a.repertory, "w", encoding="utf-8") as fh:
        json.dump(rep, fh, indent=1)
    return 0


def channel_copies(rep, style, out):
    """Every downloaded Repertory character in the channel's style (out = <kit>/public/built): `rep.restyled` maps each
    library to its copy, and the copies join `rep.built` (cast.ts repertoryActor draws them). -> rep.restyled."""
    rep.setdefault("restyled", {})
    for lib, b in list((rep.get("built") or {}).items()):
        if isinstance(b, dict) and b.get("folder") and os.path.isdir(b["folder"]) and lib not in rep["restyled"].values():
            dest, lid = restyle_character(b["folder"], style, out)
            with open(os.path.join(dest, "parts.json"), encoding="utf-8") as fh:
                rep["built"][lid] = {"manifest": json.load(fh), "base": f"built/{lid}", "folder": dest}
            rep["restyled"][lib] = lid
    return rep["restyled"]


if __name__ == "__main__":
    sys.exit(main())
