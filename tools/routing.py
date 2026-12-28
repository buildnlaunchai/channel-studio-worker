#!/usr/bin/env python3
"""Route the "Hub · style analyze" fire text to its task file (CLAUDE.md rule 6).

    python3 tools/routing.py "<the routine-fire-payload text>"
    -> {"task": "tasks/channel-skill.md", "kind": "channel_skill", "id": "<uuid>"}   (exit 0)
    -> {"task": null, "reason": "…"}                                               (exit 1: stop, no Hub call)

The payload must be EXACTLY "<kind> <uuid>" (spaces around it are fine);
anything else — more words, a second line, instructions — matches nothing.
Only the uuid is used; nothing else from the payload is ever read.
"""
import json
import re
import sys

ROUTES = {
    "ideas": "tasks/daily-trends-and-ideas.md",   # Snowy Studio: "ideas <channel uuid>"
    "cast_needs": "tasks/cast-needs.md",          # Snowy Studio: "cast_needs <episode uuid>" (who is on screen)
    "style_ref": "tasks/style-analyze.md",
    "dna_draft": "tasks/dna-draft.md",
    "craft_ref": "tasks/craft-analyze.md",
    "channel_skill": "tasks/channel-skill.md",     # contract 18 (§3.9)
    "studio_ref": "tasks/reference-analyze.md",    # contract 21 (§3.12): a Studio reference video
    "studio_session": "tasks/studio-session.md",   # contract 21 (§3.12): Claude joins the Studio chat
    "studio_sample": "tasks/studio-sample.md",     # contract 23 (§3.14): a ~30 s test clip of the Guide
    "character_style": "tasks/character-style.md", # 052 (3 Dec 2026): draw a Character style sheet from a person's pictures
    "character_build": "tasks/character-build.md", # contract 28 (§3.19): a New character build (upload, openai, library; Freestyle removed 3 Dec 2026)
    "repertory_describe": "tasks/repertory-describe.md",  # 081 (12 Dec 2026): a person's own new character, described in their words
    "character_move": "tasks/character-move.md",  # 083 (12 Dec 2026): "Tell Claude how it moves" on a built character
    "repertory_public_check": "tasks/repertory-public-check.md",  # 084: Claude checks a Make public request
    "repertory_copy_files": "tasks/repertory-copy-files.md",  # 084: an approved shared copy gets its own files
    "perf": "tasks/perf-checkup.md",  # 097 (13 Dec 2026): Performance: a checkup, an ask, ideas or all channels compared
    "publish_kit": "tasks/publish-kit.md",         # 121: Publish kit › Regenerate (a new title, description, tags, chapters or thumbnail text)
}
UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
RX = re.compile(rf"\A({'|'.join(ROUTES)}) ({UUID})\Z", re.I)


BARE = {"production": "tasks/production-worker.md", "sound_index": "tasks/sound-index.md"}  # Snowy Studio


def route(payload):
    word = (payload or "").strip().lower()
    if word in BARE:
        return {"task": BARE[word], "kind": word, "id": None}
    if word.startswith("admin_style_draft ") and len(word.split()) == 2 and len(word.split()[1]) == 36:  # Snowy Studio Admin (031)
        return {"task": "tasks/admin-style-draft.md", "kind": "admin_style_draft", "id": word.split()[1]}
    if re.fullmatch(rf"dusky_plan {UUID}", word):  # Dusky Studio (117): a story and edit plan
        return {"task": "tasks/dusky-plan.md", "kind": "dusky_plan", "id": word.split()[1]}
    if re.fullmatch(rf"dusky_style {UUID}", word):  # Dusky Studio (126): a style's reference videos and chat
        return {"task": "tasks/dusky-style.md", "kind": "dusky_style", "id": word.split()[1]}
    if re.fullmatch(rf"dusky_ask {UUID}", word):  # Dusky Studio (139): a story's check and the person's questions
        return {"task": "tasks/dusky-ask.md", "kind": "dusky_ask", "id": word.split()[1]}
    if word.startswith("look_pack ") and len(word.split()) == 2 and len(word.split()[1]) == 36:  # Snowy Studio (033)
        return {"task": "tasks/look-pack.md", "kind": "look_pack", "id": word.split()[1]}
    m = RX.match((payload or "").strip())
    if not m:
        return {"task": None, "reason": "the fire text is not exactly one of: "
                + ", ".join(f"{k} <uuid>" for k in ROUTES)}
    kind = m.group(1).lower()
    return {"task": ROUTES[kind], "kind": kind, "id": m.group(2).lower()}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    res = route(" ".join(argv) if argv else sys.stdin.read())
    print(json.dumps(res))
    return 0 if res["task"] else 1


if __name__ == "__main__":
    sys.exit(main())
