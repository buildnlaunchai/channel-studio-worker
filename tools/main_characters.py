#!/usr/bin/env python3
"""Hub batch 2 (contract 30): who a new person in a script becomes — reuse, OpenAI or Freestyle.

    python3 tools/main_characters.py library <channel_id> --out $W/library.json
                      # bin/hub character_library: every channel's characters (approved and drafts)
    python3 tools/main_characters.py status <channel_id> --out $W/openai.json
                      # bin/hub openai_status: may a MAIN character use OpenAI now (key, setting, monthly cap)?
    python3 tools/main_characters.py decide $W/people.json --library $W/library.json --openai $W/openai.json \
                      [--script $W/script.md] --out $W/decisions.json
                      # every `designs_needed` person -> reuse | openai | freestyle, with the reason (the run log)
    python3 tools/main_characters.py fallback "<bin/hub's error text>"
                      # an openai_image refusal or failure -> the reason for "Built without OpenAI: <reason>"

A person a script needs who is not in the cast (`appearance: "new"` in the plan) is MAIN when the plan says so
(`importance: "main"`), or when they are named (a proper name, not just a role), speak, appear in 2 or more scenes;
else SIDE (the plan may say `importance: "side"`). A crowd or a passer-by stays a silhouette or off screen.

  MAIN  1. The team's library (every channel; approved and drafts) is searched by name, role, aliases and look:
           fuzzy — "landlady" finds a landlord, "Grave's father" finds "Mr. Grave senior". A match is reused
           (`bin/hub character_reuse`; already in this channel: its key), never built again; the reason goes into
           the run log.
        2. No match: an OpenAI parts sheet and torso (`bin/hub openai_image purpose=sheet|torso`), cut and rigged
           as an upload (tools/character_build.py draft --sheet … --torso …), in the channel's family style, a Draft.
        3. Without OpenAI (no key, Claude only, the monthly cap, an error, a rate limit, no credit): Freestyle, and
           the draft says "Built without OpenAI: <reason>" (`--without-openai`). A video never fails for it.
  SIDE  Freestyle, as before (no OpenAI).
Two people in one script whose roles match ("the landlord", "the landlady") are one character.
"""
import argparse
import difflib
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

MAIN_SCENES = 2          # a new person in this many scenes or more is MAIN
MATCH_AT = 0.6           # a library character matches from this score (0-1) on
STOP = {"a", "an", "the", "of", "and", "s", "his", "her", "their", "our", "my", "who", "with", "in", "at", "on"}
TITLES = {"mr", "mrs", "ms", "miss", "mx", "sir", "madam", "dame", "lady", "lord", "jr"}
# words that name the same role (a group's first word is its canonical form)
ROLE_GROUPS = [
    ["landlord", "landlady", "landowner", "building owner", "property owner", "superintendent", "super", "owner"],
    ["father", "dad", "daddy", "papa", "pa", "pop", "senior", "sr", "old man"],
    ["mother", "mom", "mum", "mama", "ma", "mommy", "mummy"],
    ["grandmother", "grandma", "granny", "gran", "nana", "nonna", "abuela", "oma", "grandmom"],
    ["grandfather", "grandpa", "granddad", "grandad", "nonno", "abuelo", "opa"],
    ["son", "junior", "boy"], ["daughter", "girl"],
    ["child", "kid", "kiddo", "youngster"], ["teen", "teenager", "adolescent"],
    ["police", "policeman", "policewoman", "officer", "cop", "detective", "sheriff", "constable"],
    ["doctor", "dr", "physician", "surgeon", "medic"], ["nurse", "caregiver"],
    ["boss", "manager", "supervisor", "chief", "director"],
    ["teacher", "professor", "instructor", "tutor", "lecturer"],
    ["shopkeeper", "grocer", "storekeeper", "store owner", "shop owner", "vendor", "merchant"],
    ["cashier", "clerk", "teller"], ["waiter", "waitress", "server"], ["chef", "cook"],
    ["driver", "courier", "delivery", "delivery boy", "delivery girl", "rider"],
    ["neighbor", "neighbour"], ["wife", "husband", "spouse", "partner"],
    ["friend", "buddy", "pal", "mate"], ["janitor", "caretaker", "custodian"],
    ["guard", "security", "bouncer", "watchman"], ["lawyer", "attorney", "solicitor"],
]
CANON = {}
for g in ROLE_GROUPS:
    for w in g:
        CANON.setdefault(w, g[0])


def norm(s):
    s = str(s or "").lower().replace("’", "'")
    s = re.sub(r"'s\b", " ", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def tokens(s):
    """Content words, each in its role group's canonical form; two-word role names first ("building owner")."""
    words = [w for w in norm(s).split() if w not in STOP]
    out, i = [], 0
    while i < len(words):
        two = " ".join(words[i:i + 2])
        if len(words) > i + 1 and two in CANON:
            out.append(CANON[two]); i += 2; continue
        w = words[i]
        if w in TITLES:
            i += 1; continue
        out.append(CANON.get(w, w)); i += 1
    return out


def similarity(a, b):
    """0-1: the same text 1; else the overlap of their content words (roles in canonical form), with a little
    spelling slack (difflib) for words of 5 letters or more."""
    na, nb = norm(a), norm(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    ta, tb = set(tokens(a)), set(tokens(b))
    if not ta or not tb:
        return 0.0
    if ta == tb:
        return 0.95
    hit = 0.0
    for x in ta:
        best = 0.0
        for y in tb:
            if x == y:
                best = 1.0
            elif len(x) >= 5 and len(y) >= 5:
                best = max(best, 0.9 if difflib.SequenceMatcher(None, x, y).ratio() >= 0.85 else 0.0)
        hit += best
    return round(hit / max(len(ta | tb), 1), 3)


def proper_name(name, role):
    """Is `name` a person's own name (not just their role: "Gerald Grave", "Mrs. Okafor"; not "the grocer")?"""
    if not name or not str(name).strip():
        return False
    words = [w for w in re.split(r"[\s.,]+", str(name).strip()) if w]
    if not words or norm(name) == norm(role):
        return False
    if words[0].lower() in ("a", "an", "the", "some", "another"):
        return False
    caps = [w for w in words if w[:1].isupper() and w.lower() not in STOP]
    role_words = set(norm(role).split())
    return any(w.lower() not in role_words and w.lower().strip(".") not in CANON for w in caps) or \
        any(w.lower().strip(".") in TITLES for w in words)


def importance(person, speakers=()):
    """main | side, and why: the plan's own word wins; else named, speaks, or in 2+ scenes is main."""
    said = person.get("importance")
    if said in ("main", "side"):
        return said, f"the plan says {said}"
    why = []
    if proper_name(person.get("name"), person.get("role")):
        why.append(f"named ({person.get('name')})")
    spk = {norm(s) for s in speakers or ()}
    if person.get("speaks") or (spk and (norm(person.get("name")) in spk or norm(person.get("role")) in spk)):
        why.append("speaks")
    if len(person.get("scenes") or []) >= MAIN_SCENES:
        why.append(f"in {len(person['scenes'])} scenes")
    return ("main", ", ".join(why)) if why else ("side", "unnamed, silent, in one scene")


def _labels(c):
    # the role first: on a tie the reason names the roles ("role \"landlady\" ≈ role \"landlord\"")
    return [(k, v) for k in ("role", "name") for v in [c.get(k)] if v] + [("alias", a) for a in (c.get("aliases") or []) if a]


def match(person, library):
    """The best library character for a person (name, role, aliases, look) -> {character, score, reason} or None."""
    best = None
    plabels = _labels(person)
    for c in library:
        top, why = 0.0, ""
        for pk, pv in plabels:
            for ck, cv in _labels(c):
                s = similarity(pv, cv)
                if s > top:
                    top = s
                    why = (f'{pk} "{pv}" = {ck} "{cv}"' if norm(pv) == norm(cv) else f'{pk} "{pv}" ≈ {ck} "{cv}"')
        look = similarity(person.get("look"), c.get("look")) if person.get("look") and c.get("look") else 0.0
        score = top + (0.15 * look if top >= 0.4 else 0.0)
        # two people with their own, different names are not one character for a near-miss role
        pn, cn = person.get("name"), c.get("name")
        if proper_name(pn, person.get("role")) and proper_name(cn, c.get("role")) and similarity(pn, cn) == 0 and top < 0.95:
            score -= 0.2
        if look >= 0.3:
            why += f"; look matches ({int(round(look * 100))} %)"
        rank = (score, c.get("key_here") is not None, c.get("status") == "approved")
        if score >= MATCH_AT and (best is None or rank > best["rank"]):
            best = {"character": c, "score": round(min(score, 1.0), 3), "reason": why, "rank": rank}
    if best:
        best.pop("rank")
    return best


def merge_designs(designs):
    """People in one script whose roles or names match are one character (never built twice)."""
    out = []
    for d in designs:
        same = next((o for o in out if max(similarity(d.get("role"), o.get("role")), similarity(d.get("name"), o.get("name"))) >= 0.95), None)
        if same:
            same["scenes"] = sorted(set(same.get("scenes") or []) | set(d.get("scenes") or []))
            same.setdefault("aliases", [])
            for v in (d.get("role"), d.get("name")):
                if v and v not in same["aliases"] and norm(v) not in (norm(same.get("role")), norm(same.get("name"))):
                    same["aliases"].append(v)
            if d.get("importance") == "main":
                same["importance"] = "main"
            continue
        out.append(dict(d))
    return out


def decide(designs, library, openai_status, speakers=()):
    """designs_needed (tools/characters.py people) -> one decision per character: reuse | openai | freestyle."""
    lib = (library or {}).get("characters") if isinstance(library, dict) else (library or [])
    st = openai_status or {"available": False, "code": "unknown", "reason": "OpenAI's status is unknown"}
    out, log = [], []
    for d in merge_designs(designs or []):
        imp, why = importance(d, speakers)
        dec = {"role": d.get("role"), "name": d.get("name"), "importance": imp, "why": why, "scenes": d.get("scenes") or [],
               "aliases": d.get("aliases") or [], "look": d.get("look")}
        who = f'{d.get("name") or d.get("role")} ({d.get("role")})'
        if imp == "main":
            m = match(d, lib)
            if m:
                c = m["character"]
                dec.update(action="reuse", character_id=c.get("id"), key=c.get("key_here"), match_name=c.get("name"),
                           match_status=c.get("status"), score=m["score"], reason=m["reason"])
                log.append(f'{who}: MAIN ({why}) -> reuse "{c.get("name")}" ({c.get("status")}'
                           f'{", already here as " + c["key_here"] if c.get("key_here") else ""}): {m["reason"]}')
            elif st.get("available"):
                dec.update(action="openai", estimate_usd=st.get("estimate_usd"))
                log.append(f"{who}: MAIN ({why}) -> no library match; built from an OpenAI parts sheet + torso "
                           f"(about {st.get('estimate_usd', 0):.2f} USD)")
            else:
                dec.update(action="freestyle", without_openai=st.get("reason") or "OpenAI is not available")
                log.append(f"{who}: MAIN ({why}) -> no library match; Freestyle. Built without OpenAI: {dec['without_openai']}")
        else:
            dec.update(action="freestyle")
            log.append(f"{who}: SIDE ({why}) -> Freestyle")
        out.append(dec)
    return {"decisions": out, "log": log, "openai": {k: st.get(k) for k in ("available", "code", "reason", "spent_usd", "cap_usd", "remaining_usd")}}


def fallback_reason(text):
    """An openai_image refusal or failure (bin/hub's error output) -> the reason for "Built without OpenAI: <reason>"."""
    t = str(text or "")
    try:
        j = json.loads(t[t.index("{"):]) if "{" in t else {}
        if isinstance(j, dict) and j.get("reason"):
            return str(j["reason"])[:300]
    except ValueError:
        pass
    m = re.search(r"OpenAI not used: (.+?)\. Build the character with Freestyle", t)
    if m:
        return m.group(1)[:300]
    if re.search(r"\b429\b|rate limit", t, re.I):
        return "OpenAI is busy (rate limit)"
    if re.search(r"quota|credit|billing", t, re.I):
        return "the OpenAI account has no credit left"
    return "OpenAI could not make the picture"


def speakers_of(script_path):
    """The speakers of a script (`L001 ROSA: …` lines; tools/measure.py's reading)."""
    sys.path.insert(0, HERE)
    import measure  # noqa: E402
    with open(script_path, encoding="utf-8") as fh:
        return sorted({ln["speaker"] for ln in measure.parse_script(fh.read()) if ln.get("speaker")})


def hub(tool, args):
    r = subprocess.run([os.path.join(ROOT, "bin", "hub"), tool, *[f"{k}={v}" for k, v in args.items()]], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[:500])
    return json.loads(r.stdout)


def main(argv):
    ap = argparse.ArgumentParser(prog="main_characters.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    lb = sub.add_parser("library"); lb.add_argument("channel_id"); lb.add_argument("--out", required=True)
    s = sub.add_parser("status"); s.add_argument("channel_id"); s.add_argument("--out", required=True)
    s.add_argument("--episode"); s.add_argument("--sample")   # Hub 041: the video's or sample's own OpenAI choice
    d = sub.add_parser("decide"); d.add_argument("people"); d.add_argument("--library", required=True)
    d.add_argument("--openai", required=True); d.add_argument("--script"); d.add_argument("--out", required=True)
    f = sub.add_parser("fallback"); f.add_argument("text")
    a = ap.parse_args(argv)
    if a.cmd in ("library", "status"):
        try:
            args = {"channel_id": a.channel_id}
            if a.cmd == "status" and getattr(a, "episode", None):
                args["episode_id"] = a.episode
            if a.cmd == "status" and getattr(a, "sample", None):
                args["sample_id"] = a.sample
            got = hub("character_library" if a.cmd == "library" else "openai_status", args)
        except RuntimeError as e:
            if a.cmd == "library":
                print(f"error: {e}", file=sys.stderr)
                return 2
            got = {"available": False, "code": "error", "reason": fallback_reason(str(e))}     # never fail: Freestyle
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(got, fh, indent=1)
        print(json.dumps(got if a.cmd == "status" else {"characters": len(got.get("characters") or [])}))
        return 0
    if a.cmd == "decide":
        with open(a.people, encoding="utf-8") as fh:
            people = json.load(fh)
        with open(a.library, encoding="utf-8") as fh:
            library = json.load(fh)
        with open(a.openai, encoding="utf-8") as fh:
            status = json.load(fh)
        rep = decide(people.get("designs_needed") or [], library, status, speakers_of(a.script) if a.script else ())
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(rep, fh, indent=1)
        print("\n".join(rep["log"]) or "no new people")
        return 0
    if a.cmd == "fallback":
        print(fallback_reason(a.text))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
