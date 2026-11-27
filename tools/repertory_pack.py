#!/usr/bin/env python3
"""The Repertory prompt pack (ERP v44): ready ChatGPT prompts for shared characters, written FROM THE BUILDER'S OWN
parts-sheet prompt and layout (tools/parts_sheet.py PROMPT, LAYOUT_V3), so every sheet made with them cuts and builds
exactly like today's characters (Studio › Characters › New character › Upload rig).

    python3 tools/repertory_pack.py --out DIR     # CHARACTER_SHEET_PROMPT.md, REPERTORY_CHARACTERS.md, WORKFLOW.md, ROUTINE_PROMPT.md
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import parts_sheet as ps  # noqa: E402

STYLE = ("flat 2D cartoon in the Hub's style: clean dark outlines of one even weight, flat colors with at most one soft shade per area, "
         "no gradients, no texture, friendly rounded shapes, one clean consistent look")
FIELDS = ("ROLE", "AGE", "BUILD", "SKIN", "HAIR", "OUTFIT", "ACCESSORIES")

# (name, roles, tags (gender / age / look), appearance, outfit, accessories, note, first 12)
CHARACTERS = [
    ("Pip", ["toddler", "child", "kid"], ["child", "toddler", "boy"], "a 3-year-old toddler, round cheeks, light brown skin, curly black hair in two small puffs",
     "a yellow raincoat with big buttons, blue rain boots", "", None, False),
    ("Leo", ["boy", "student", "child"], ["boy", "child", "freckles"], "an 8-year-old boy, small and slim, fair skin with freckles, messy red hair, a gap-toothed grin",
     "a white school polo shirt, navy shorts, navy knee socks, black school shoes", "", None, True),
    ("Amara", ["girl", "student", "child"], ["girl", "child"], "an 8-year-old girl, small, deep brown skin, black hair in two braids with yellow beads",
     "a purple T-shirt with a star, denim shorts, pink sneakers", "", None, True),
    ("Jae", ["teen", "student", "gamer"], ["boy", "teen", "glasses"], "a slim 16-year-old boy, light tan East Asian skin, straight black hair with a fringe, thin round glasses",
     "a grey hoodie, black jeans, white sneakers", "round glasses", None, False),
    ("Nadia", ["teen", "student"], ["girl", "teen", "hijab"], "a slim 15-year-old girl, olive skin, a soft lilac hijab",
     "a long mint-green tunic over loose jeans, white sneakers", "a lilac hijab", None, False),
    ("Marcus", ["student", "university"], ["man", "young adult", "beard"], "a 21-year-old man, average build, dark brown skin, short twists, a light beard",
     "a red varsity jacket over a grey T-shirt, jeans, white sneakers", "a backpack strap over one shoulder", None, False),
    ("Sofia", ["student", "university"], ["woman", "young adult"], "a 20-year-old woman, slim, light olive skin, long wavy brown hair, a nose stud",
     "an oversized yellow sweater, black leggings, white sneakers", "", None, False),
    ("Ethan", ["office worker", "employee", "clerk"], ["man", "young adult"], "a 26-year-old man, slim, pale skin, short blond hair, clean shaven",
     "a light blue shirt with a dark tie, grey trousers, black shoes", "an ID badge on a lanyard", None, False),
    ("Priya", ["office worker", "employee", "clerk"], ["woman", "young adult"], "a 27-year-old woman, average build, medium brown South Asian skin, long black hair in a low ponytail",
     "a teal blazer over a white top, black trousers, black flats", "an ID badge on a lanyard", None, True),
    ("Kofi", ["courier", "delivery", "rider"], ["man", "young adult"], "a 24-year-old man, athletic, dark skin, short fade haircut, a friendly smile",
     "an orange courier jacket with reflective stripes, dark cargo trousers, black work sneakers", "a delivery bag on the back (drawn on the torso)", None, True),
    ("Lucia", ["barista", "cafe", "waitress"], ["woman", "young adult"], "a 23-year-old woman, petite, light tan skin, short black bob with bangs",
     "a black T-shirt, brown canvas apron, dark jeans, black sneakers", "", None, False),
    ("Dev", ["gamer", "tech", "streamer"], ["man", "young adult", "glasses"], "a 25-year-old man, slim, medium brown skin, messy black hair, square black glasses, stubble",
     "a graphic T-shirt with a pixel heart, an open grey zip hoodie, jeans, sneakers", "a gaming headset around the neck", None, False),
    ("Chloe", ["influencer", "creator", "vlogger"], ["woman", "young adult"], "a 24-year-old woman, slim, fair skin, long pastel-pink hair, bold eyeliner",
     "a cropped white blazer, pink top, wide light trousers, chunky sneakers", "a phone in hand (draw it in the hands row as the grip hand)", None, False),
    ("Dan", ["dad", "father", "parent"], ["man", "adult", "beard"], "a 38-year-old man, a soft middle, light skin, short brown hair, a short brown beard",
     "a plaid flannel shirt, jeans, brown work boots", "", None, False),
    ("Grace", ["mom", "mother", "parent"], ["woman", "adult"], "a 36-year-old woman, average build, deep brown skin, natural curly hair in a puff",
     "a coral cardigan over a white top, dark jeans, flat shoes", "", None, False),
    ("Richard", ["manager", "boss", "executive"], ["man", "adult"], "a 44-year-old man, tall and lean, light skin, neat dark hair greying at the temples, clean shaven",
     "a charcoal two-piece suit, white shirt, burgundy tie, black oxford shoes", "", None, False),
    ("Mei", ["manager", "boss", "executive"], ["woman", "adult"], "a 40-year-old woman, slim, light East Asian skin, shoulder-length straight black hair, small gold earrings",
     "a navy skirt suit (skirt to the knee), cream blouse, black low heels", "", None, False),
    ("Dr. Fatima", ["doctor", "physician", "hospital"], ["woman", "adult", "hijab", "glasses"], "a 39-year-old woman, average build, medium brown skin, a navy hijab, rectangular glasses",
     "a white doctor's coat over teal scrubs, white clogs", "a stethoscope around the neck, a navy hijab", None, True),
    ("Sam", ["nurse", "hospital", "medic"], ["man", "adult"], "a 33-year-old man, stocky, light brown skin, short black curly hair, a neat mustache",
     "light blue nurse scrubs, white sneakers", "a watch", None, False),
    ("Officer Reyes", ["police officer", "cop", "police"], ["man", "adult"], "a 35-year-old man, broad shoulders, tan skin, short black hair, strong jaw",
     "a navy police uniform shirt with a badge and shoulder patches, navy trousers, a duty belt, black boots", "a police cap (drawn on the head)", None, True),
    ("Officer Hale", ["police officer", "cop", "police"], ["woman", "adult"], "a 34-year-old woman, athletic, light skin, red hair in a low bun",
     "a navy police uniform shirt with a badge, navy trousers, a duty belt, black boots", "", None, False),
    ("Big Tom", ["construction worker", "builder", "worker"], ["man", "adult", "beard", "heavy"], "a 41-year-old man, big and burly, ruddy light skin, shaved head, a thick ginger beard",
     "a high-visibility orange vest over a grey T-shirt, work jeans, tan work boots", "a yellow hard hat (drawn on the head)", None, True),
    ("Hassan", ["shop owner", "shopkeeper", "store"], ["man", "adult", "beard"], "a 43-year-old man, average build, medium brown skin, short black hair, a trimmed beard",
     "a green apron over a white shirt with rolled sleeves, dark trousers, brown shoes", "", None, False),
    ("Ms. Okafor", ["teacher", "school", "tutor"], ["woman", "adult", "glasses"], "a 37-year-old woman, average build, deep brown skin, short natural hair, round red glasses",
     "a mustard cardigan over a patterned blouse, long navy skirt, flat shoes", "round red glasses", None, True),
    ("Arthur", ["lawyer", "attorney", "court"], ["man", "adult", "glasses"], "a 42-year-old man, slim, light skin, slicked-back brown hair, thin glasses",
     "a navy pinstripe suit, light blue shirt, dark tie, brown oxford shoes", "a leather briefcase (row 9 prop)", None, False),
    ("Mr. Whitlock", ["businessman", "boss", "executive", "rich"], ["man", "middle-aged", "heavy"], "a heavy-set 55-year-old man, light pink skin, balding with grey sides, a double chin",
     "a large grey three-piece suit, gold tie, a pocket watch chain", "", "A heavy body: draw the torso and hips wide and round; the builder keeps his shape.", False),
    ("Linda", ["businesswoman", "executive", "business"], ["woman", "middle-aged"], "a 52-year-old woman, slim, light skin, short silver-blonde bob, pearl earrings",
     "a red tailored blazer, black blouse, black trousers, black heels", "", None, False),
    ("Walt", ["farmer", "farm", "rancher"], ["man", "middle-aged"], "a 56-year-old man, wiry, weathered tan skin, grey stubble, short grey hair",
     "denim overalls over a red checked shirt with rolled sleeves, muddy brown boots", "a straw hat (drawn on the head)", None, False),
    ("Chef Marco", ["chef", "cook", "kitchen", "restaurant"], ["man", "middle-aged"], "a 50-year-old man, round belly, olive skin, black hair greying, a thick black mustache",
     "a white double-breasted chef jacket, black-and-white check trousers, black kitchen clogs", "a tall white chef's hat (drawn on the head)", None, False),
    ("Rosa", ["cleaner", "janitor", "housekeeping"], ["woman", "middle-aged"], "a 51-year-old woman, short and sturdy, tan skin, black hair with grey streaks in a bun",
     "a light grey cleaner's tunic with short sleeves, dark grey trousers, black non-slip shoes", "yellow rubber gloves (the hands)", None, False),
    ("Big Mike", ["taxi driver", "driver", "cab"], ["man", "middle-aged"], "a 54-year-old man, big belly, medium brown skin, short grey hair, a grey goatee",
     "a short-sleeved checked shirt over a white T-shirt, jeans, sneakers", "a flat cap (drawn on the head)", None, False),
    ("Grandpa Joe", ["grandpa", "grandfather", "retired"], ["man", "elder"], "a 78-year-old man, thin and slightly stooped, pale skin, white hair at the sides, a white mustache",
     "a brown cardigan over a checked shirt, grey trousers, brown shoes", "a wooden walking cane (row 9 prop: the object he always carries)",
     "The cane is the sheet's optional row 9 prop: the rig carries it; a hold move puts it in his hand.", False),
    ("Grandma Rose", ["grandma", "grandmother", "retired"], ["woman", "elder", "glasses"], "a 75-year-old woman, small and round, light brown skin, white hair in a bun, small round glasses",
     "a lavender knit cardigan over a floral blouse, long grey skirt, comfortable shoes", "small round glasses", None, True),
    ("Professor Hart", ["professor", "scientist", "retired", "academic"], ["man", "elder", "glasses", "beard"], "a 70-year-old man, lean, dark skin, short white hair, a white beard, half-moon glasses",
     "a tweed jacket with elbow patches over a sweater vest and shirt, brown trousers, brown brogues", "half-moon glasses", None, False),
    ("Mrs. Gupta", ["grandma", "old woman", "retired"], ["woman", "elder", "wheelchair"], "an 80-year-old woman, frail, medium brown skin, grey hair in a long braid",
     "a maroon salwar kameez with a cream shawl", "",
     "Build her from a normal standing sheet, then Studio › Characters › Add an action: \"sits in a grey wheelchair and rolls\" (the wheelchair is that action's prop).", False),
    ("Vince", ["scam caller", "scammer", "call center"], ["man", "adult"], "a 30-year-old man, skinny, light skin, greasy dark hair, a smug grin, a thin mustache",
     "a wrinkled white shirt with a loose tie, dark trousers, scuffed shoes", "a call-center headset with a mic (drawn on the head)", None, True),
    ("Byte", ["hacker", "cyber", "programmer"], ["man", "young adult"], "a 27-year-old man, slim, pale skin, shaggy black hair, dark circles under the eyes",
     "a black hoodie with the hood down, black cargo trousers, black sneakers", "", None, True),
    ("Diane", ["news anchor", "anchor", "presenter", "tv"], ["woman", "adult"], "a 41-year-old woman, slim, deep brown skin, sleek straight shoulder-length hair",
     "a royal blue blazer, white blouse, black skirt to the knee, black heels", "a small lapel mic", None, True),
    ("Gus", ["security guard", "guard", "night guard"], ["man", "middle-aged", "heavy"], "a 47-year-old man, thick-set, light skin, buzz-cut grey hair, a thick neck",
     "a black shirt with a SECURITY patch, black trousers, a duty belt with a radio, black boots", "", None, False),
    ("Tariq", ["reporter", "journalist", "correspondent"], ["man", "adult", "beard"], "a 34-year-old man, average build, medium brown skin, short wavy black hair, a neat beard",
     "a tan field jacket over a blue shirt, dark trousers, brown boots", "a microphone (row 9 prop)", None, False),
]


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def filled_prompt(c):
    name, roles, tags, look, outfit, acc, note, first = c
    full_look = f"{look}; wearing {outfit}" + (f"; {acc}" if acc else "")
    return ps.prompt(name, full_look, STYLE)


def layout_words():
    rows = ps.LAYOUT_V3
    out = []
    for i, (row, parts) in enumerate(rows, 1):
        out.append(f"{i}. **{row}** ({len(parts)}): " + ", ".join(parts))
    out.append(f"{len(rows) + 1}. **extras** (optional): " + ", ".join(ps.EXTRA_PARTS) + " — only what the character has")
    return out


def template_doc():
    blank = ps.prompt("NAME (the ROLE)", "a AGE-year-old BUILD person, SKIN skin, HAIR; wearing OUTFIT; ACCESSORIES", STYLE)
    return "\n".join([
        "# Character parts sheet prompt (Repertory)", "",
        "One ChatGPT prompt for a shared character's **parts sheet**: the picture the Hub's builder cuts into parts and rigs "
        "(Studio › Characters › New character › Upload rig). It is the builder's own prompt (`tools/parts_sheet.py`, layout v3) with the "
        "Hub's style filled in; only the CHARACTER line changes. Every Repertory character is a normal Custom character: its own shape, "
        "its one outfit, built exactly like the channels' characters.", "",
        "## The fields", "",
        "| Field | What to write | Example |", "| --- | --- | --- |",
        "| NAME | a first name (what the Hub calls it) | Dana |",
        "| ROLE | the job or part it plays | hospital doctor |",
        "| AGE | a number or a range | 39 |",
        "| BUILD | slim, average, athletic, stocky, heavy, small, tall… | average build |",
        "| SKIN | light, fair, olive, tan, light brown, medium brown, dark brown… | medium brown |",
        "| HAIR | style and color (or bald; a hijab or hat goes here or in ACCESSORIES) | dark hair under a navy hijab |",
        "| OUTFIT | ONE outfit, top to shoes | a white doctor's coat over teal scrubs, white clogs |",
        "| ACCESSORIES | glasses, beard, hat, headset, a carried object (or leave it out) | rectangular glasses, a stethoscope |", "",
        "Put the fields into the **Look** line: `a AGE-year-old BUILD person, SKIN skin, HAIR; wearing OUTFIT; ACCESSORIES`.", "",
        "## The sheet the builder expects (layout v3)", "",
        *layout_words(), "",
        "A hat, cap, hijab, helmet or glasses are drawn ON the head pieces (rows 1-2). Something the character always carries (a cane, a "
        "briefcase, a microphone) is the optional row 9 **prop**; a hand holding it is the row 9 **hand-grip**. A wheelchair, a bicycle or a "
        "scooter is not part of the sheet: after the build, use Studio › Characters › **Add an action** (\"sits in a wheelchair and rolls\").", "",
        "Attach the channel's style pictures if you have them; see a good sheet: Studio › Characters › New character › Upload rig › "
        "\"See a good sheet\". Then download the picture and upload it in the Hub.", "",
        "## The prompt (fill in the CAPITAL words)", "", "```", blank, "```", ""])


def characters_doc():
    first = [c for c in CHARACTERS if c[7]]
    L = ["# The Repertory: 40 characters", "",
         f"Shared supporting characters for every channel (Library › Repertory). Each is a normal character with ONE outfit, built from "
         f"its parts sheet. Skin tones, builds, hair, glasses, beards and hijabs vary across the set. All 40 are already ideas in "
         f"Library › Repertory › Ideas (ERP v45; the 12 marked ★ first): open one there and Copy prompt — the same prompt as below. "
         f"Then follow WORKFLOW.md.", "",
         f"## Start with these {len(first)} (the most variety)", "",
         "| # | Name | Plays | Tags |", "| --- | --- | --- | --- |"]
    for i, c in enumerate(first, 1):
        L.append(f"| {i} | [{c[0]}](#{_slug(c[0])}) | {', '.join(c[1])} | {', '.join(c[2])} |")
    L += ["", "## All 40", "", "| Name | Plays (roles) | Tags | First 12 |", "| --- | --- | --- | --- |"]
    for c in CHARACTERS:
        L.append(f"| [{c[0]}](#{_slug(c[0])}) | {', '.join(c[1])} | {', '.join(c[2])} | {'★' if c[7] else ''} |")
    L.append("")
    for c in CHARACTERS:
        name, roles, tags, look, outfit, acc, note, first_ = c
        L += [f"## {name}", "", f"- **Roles** (Add to Library): {', '.join(roles)}", f"- **Tags**: {', '.join(tags)}",
              f"- **Appearance**: {look}", f"- **Outfit**: {outfit}"]
        if acc:
            L.append(f"- **Accessories**: {acc}")
        if note:
            L.append(f"- **Note**: {note}")
        L += [f"- **Description** (Add to Library): {name}, {roles[0]}: {outfit.split(',')[0]}", "", "```", filled_prompt(c), "```", ""]
    return "\n".join(L)


WORKFLOW = """# Repertory: the steps (Library › Repertory › Ideas)

The Repertory is a production queue. Claude (the "Hub · daily ideas" routine, no API) decides which shared characters are
needed and writes them as ideas; you make them one by one. You need ChatGPT (image generation) and the Hub — no keys, no code.

1. **Open the queue.** Library › **Repertory** › **Ideas**. The bar at the top says how many are done ("12 of 40 done").
   The 40 characters of REPERTORY_CHARACTERS.md are already there (the 12 marked ★ first); Claude adds more each day:
   roles plans needed that nobody plays ("needed 4 times"), then gaps in the Coverage map. "Most needed, no idea yet"
   lists roles still waiting for an idea: **Create idea** makes one.
2. **Optional, once: a style reference.** Ideas › **Style reference** › pick an approved character (or upload a picture).
   Every prompt then asks you to attach that picture, so all the sheets come out in one style; **Download** it here.
3. **Make the sheet.** Click an idea › **Copy prompt** (the builder's own parts-sheet prompt with this character's Look
   line), paste it into a new ChatGPT chat (attach the style reference if you set one) and download the picture.
   **Copy next 5 prompts** copies the next five, numbered and separated: one chat per prompt.
4. **Upload sheet** on the idea's card. The Hub builds the rig inside the Repertory (no channel): the card shows
   Sheet uploaded › Building › Review. If the builder's sheet check fails the card shows **Fix needed** with its exact
   reasons: make the sheet again and upload it (it is never Done until you approve it).
5. **Review.** The character is drawn live and large (front, three-quarter, idle, walk, run, point; Idle, Walk and Run
   loop, **Play all** / **Pause**; click a pose to enlarge it, ← → step through the poses). The **build check** shows
   OK, or its warnings one line per kind with the frames; the **sheet from the build** is open below it (click it to
   zoom). Not right? **Reject and rebuild** with a note ("the head is separated from the neck"), or upload a new sheet.
6. **Approve.** Check its roles, tags and description (editable on the card), then **Approve**: it joins the Library at
   once (shared with every channel), the idea is **Done**, and **Next idea** opens the next one To make.
7. **Turn on the Guide switch** for each channel that should use them: Studio › Guide › **Supporting roles: use
   Repertory** (off by default), "In this channel's style" or "As drawn".
8. **Check a plan.** Review script and plan shows who plays whom (the same face never plays two people in one video;
   equal matches go to the one the channel used least). **Needs a new character** › **Add to Repertory ideas** counts
   the need and adds (or links) an idea. Studio › Characters has the same button on a draft or proposed character.
9. **Coverage** shows role family x age x gender x skin tone: Library characters, ideas and empty gaps; click a gap to
   create an idea for it.
10. **Later.** On a Library card: **Variant of X** (a new outfit or look = a new sheet; there is no dress system),
    **Retire** (it leaves the Library, stays in the database, its idea goes back To make with your note; channels'
    adopted copies stay), **Adopt into the channel** (a copy that is that channel's own).
11. **Back up or move them.** **Export** on a Library card saves that character as a .zip (its files and checksums, no
    voice); **Export all Repertory characters** saves them all in one. **Import character** brings a .zip in as a NEW
    character (checked, drawn live first; the same package again is skipped). The format:
    docs/character-package/FORMAT.md.

Special cases: Grandpa Joe's cane is in his sheet (row 9 prop). Mrs. Gupta: after the build, Studio › Characters ›
**Add an action** "sits in a grey wheelchair and rolls" (in a channel that adopted her).
"""

ROUTINE_PROMPT = """# The "Hub · daily ideas" routine prompt

Paste this as the prompt of the existing scheduled routine "Hub · daily ideas" (the one that runs
tasks/daily-trends-and-ideas.md in the caparison-hub-worker repo), replacing its old prompt. It adds no API: Claude writes the
ideas itself in the run.

```
You are the Caparison Hub worker. Read CLAUDE.md, then follow tasks/daily-trends-and-ideas.md exactly, all steps:
the video ideas for every active channel (or only the channel the fire text names), then step 4, Repertory ideas.

Repertory ideas (step 4): bin/hub repertory_ideas > work/rep_ideas.json, then python3 tools/repertory_ideas.py
context and gaps on it. Add at most 5 new ideas (none when 30 or more are To make): first the most needed roles that
have no idea yet, then the first coverage gaps (vary family, age, gender and skin tone), a variant only when demand
shows a Library character needs another look. Each idea: a first name, 2-4 roles, tags (gender, age, skin tone,
build, features), a one-line description, the Look line (age, build, skin, hair; ONE outfit top to shoes;
accessories), why it is needed, the source (demand, coverage or variant) and, for demand, demand_role. Never a real
person, a brand or a character from a film, show or game; never write a prompt (the Hub makes it from the Look
line). Check them with python3 tools/repertory_ideas.py check (fix every problem; near-duplicates are dropped), then
bin/hub repertory_ideas_add @work/rep_new.ready.json. If bin/hub says "Unknown tool", skip step 4 and say so.

Finish the run with bin/hub finish_run and a result line per channel plus "Repertory ideas: N added (demand a,
coverage b, variant c), M skipped as near-duplicates". Never approve, skip or delete anything; people do that.
```
"""


def write(out):
    os.makedirs(out, exist_ok=True)
    for name, text in (("CHARACTER_SHEET_PROMPT.md", template_doc()), ("REPERTORY_CHARACTERS.md", characters_doc()), ("WORKFLOW.md", WORKFLOW),
                       ("ROUTINE_PROMPT.md", ROUTINE_PROMPT)):
        with open(os.path.join(out, name), "w", encoding="utf-8") as fh:
            fh.write(text.rstrip() + "\n")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True)
    print(write(ap.parse_args(argv).out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
