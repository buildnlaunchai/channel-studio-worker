#!/usr/bin/env python3
"""Repertory ideas (ERP v45): Library › Repertory › Ideas is a production queue of the shared characters still to make.
Claude (the "Hub · daily ideas" routine, no API) decides which characters are needed and writes them as ideas (name,
roles, tags, description, why it is needed, the Look line its ChatGPT prompt is made from); a person copies the prompt,
makes the parts sheet in ChatGPT, uploads it on the idea's card, the Hub builds the rig, the person approves and the
character joins the Library (shared, with the idea's roles, tags and description).

    python3 tools/repertory_ideas.py context $W/rep_ideas.json            # bin/hub repertory_ideas: a short brief to write from
    python3 tools/repertory_ideas.py gaps $W/rep_ideas.json [--limit 12]  # the coverage map's EMPTY cells (age x gender x skin x role family)
    python3 tools/repertory_ideas.py check $W/new_ideas.json --context $W/rep_ideas.json --out $W/new_ideas.ready.json
                                       # fills prompts and tags, drops near-duplicates of the Library and the queue (exit 1 = problems)
    bin/hub repertory_ideas_add @$W/new_ideas.ready.json                   # saves them (the Hub skips the same name again)
    python3 tools/repertory_ideas.py record $W/who.json --plan $W/plan.json --repertory $W/repertory.json \\
            --channel <id> --episode <id>                                  # a video's demand (roles nobody plays) and Repertory usage
    python3 tools/repertory_ideas.py prompt "<name>" "<look>" [--style-ref "<name or url>"]

The SAME rules are in the Hub (supabase/functions/_shared/hubRepertoryIdeas.ts; its test checks the same cases):
  * classify: an idea or a Library character -> role family, age band, gender, skin tone (from its roles, tags,
    description and Look line; None when it does not say);
  * near_duplicate: the same name, or a shared role word with the same gender, age band and skin tone (each where both
    say it) and no look feature (glasses, beard, hijab, cane, wheelchair, ...) that tells them apart;
  * coverage: every allowed cell (family x age band x gender x skin tone) with the Library characters and the pending
    ideas in it; a cell with neither is a GAP; gaps are listed round-robin across families (the emptiest first);
  * prompt: the builder's own parts-sheet prompt (tools/parts_sheet.py, layout v3) with the Repertory style and the
    idea's Look line (exactly the pack's CHARACTER_SHEET_PROMPT); with a style reference it asks to attach that picture.
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import parts_sheet as ps  # noqa: E402
import repertory as rp  # noqa: E402

STYLE = ("flat 2D cartoon in the Hub's style: clean dark outlines of one even weight, flat colors with at most one soft shade per area, "
         "no gradients, no texture, friendly rounded shapes, one clean consistent look")
SOURCES = ("seed", "demand", "coverage", "manual", "variant")
STATUSES = ("to_make", "sheet_uploaded", "building", "review", "done", "fix_needed", "skipped")
PENDING = ("to_make", "sheet_uploaded", "building", "review", "fix_needed")

AGES = ("child", "teen", "young adult", "adult", "middle-aged", "elder")
GENDERS = ("male", "female")
SKINS = ("light", "tan", "brown", "dark")
SKIN_TAG = {"light": "light skin", "tan": "tan skin", "brown": "brown skin", "dark": "dark skin"}
SKIN_LOOK = {"light": "light", "tan": "olive", "brown": "medium brown", "dark": "deep brown"}
BUILDS = ("slim", "average build", "athletic", "heavy")
AGE_YEARS = {"child": 8, "teen": 15, "young adult": 25, "adult": 37, "middle-aged": 52, "elder": 75}
FEATURES = ("glasses", "beard", "mustache", "hijab", "cane", "wheelchair", "freckles", "headset", "hat", "bald")

# role families (ordered): the words of a role that put it in a family (stemmed like tools/repertory.py words_of)
FAMILIES = (
    ("kids", "Kids", ("child", "toddler", "boy", "girl", "kid", "teen")),
    ("school", "School and science", ("teacher", "tutor", "school", "professor", "academic", "scientist", "student", "university")),
    ("family", "Family and home", ("mom", "dad", "mother", "father", "parent", "grandma", "grandpa", "retired", "neighbor", "neighbour")),
    ("office", "Office and business", ("office", "employee", "clerk", "manager", "business", "businessman", "businesswoman", "lawyer", "court",
                                       "rich", "banker", "accountant")),
    ("health", "Health", ("doctor", "nurse", "hospital", "pharmacist", "dentist", "vet", "paramedic")),
    ("safety", "Police and security", ("police", "security", "firefighter", "soldier", "detective", "sheriff")),
    ("trades", "Trades and transport", ("construction", "worker", "farmer", "farm", "rancher", "cleaner", "housekeeping", "driver", "cab",
                                        "courier", "delivery", "rider", "mechanic", "plumber", "electrician", "pilot")),
    ("service", "Food, shops and service", ("chef", "kitchen", "restaurant", "barista", "cafe", "waitress", "waiter", "shop", "store",
                                            "cashier", "baker", "bartender", "hotel")),
    ("media", "Media and tech", ("anchor", "tv", "reporter", "influencer", "creator", "vlogger", "streamer", "gamer", "hacker", "cyber",
                                 "tech", "photographer", "celebrity", "singer")),
    ("crime", "Scams and crime", ("scam", "caller", "call", "thief", "criminal", "burglar", "con", "robber")),
    # 12 Dec 2026: the map grows (as the Hub's hubRepertoryIdeas.ts)
    ("sports", "Sports and fitness", ("athlete", "coach", "footballer", "soccer", "basketball", "runner", "boxer", "swimmer", "tennis", "trainer",
                                      "gym", "cyclist", "referee")),
    ("arts", "Arts and music", ("musician", "guitarist", "drummer", "pianist", "dancer", "actor", "actress", "painter", "artist", "sculptor",
                                "designer", "writer", "author", "poet")),
    ("faith", "Faith and community", ("priest", "imam", "monk", "nun", "rabbi", "pastor", "volunteer", "charity", "community", "mayor",
                                      "politician")),
    ("history", "History and costume", ("knight", "king", "queen", "prince", "princess", "pirate", "viking", "samurai", "pharaoh", "cowboy",
                                        "explorer", "medieval", "ancient", "victorian", "noble")),
    ("fantasy", "Fantasy and sci-fi", ("wizard", "witch", "fairy", "elf", "dwarf", "superhero", "hero", "villain", "astronaut", "alien", "robot",
                                       "space", "magic", "vampire")),
    ("outdoors", "Travel and outdoors", ("tourist", "traveler", "traveller", "hiker", "ranger", "lifeguard", "sailor", "fisherman", "fisher",
                                         "camper", "climber", "guide", "backpacker")),
)
FAMILY_IDS = tuple(f[0] for f in FAMILIES)
FAMILY_LABEL = {f[0]: f[1] for f in FAMILIES}
GROWN = ("young adult", "adult", "middle-aged")
ALLOWED_AGES = {"kids": ("child", "teen"), "school": ("young adult", "adult", "middle-aged", "elder"),
                "family": ("adult", "middle-aged", "elder"), "office": GROWN, "health": GROWN, "safety": GROWN, "trades": GROWN,
                "service": GROWN, "media": GROWN, "crime": GROWN,
                "sports": ("teen", "young adult", "adult", "middle-aged"), "arts": ("young adult", "adult", "middle-aged", "elder"),
                "faith": ("adult", "middle-aged", "elder"), "history": ("young adult", "adult", "middle-aged", "elder"),
                "fantasy": ("child", "young adult", "adult", "elder"), "outdoors": ("young adult", "adult", "middle-aged", "elder")}
# what a gap idea starts from: (roles, outfit) per family (the person edits them before saving)
GAP_DEFAULTS = {
    "kids": (("child", "student"), "a bright T-shirt, jeans and sneakers"),
    "school": (("teacher", "school"), "a cardigan over a shirt, smart trousers, comfortable shoes"),
    "family": (("parent",), "a casual sweater, jeans and comfortable shoes"),
    "office": (("office worker", "employee"), "a shirt and blazer, dark trousers, smart shoes, an ID badge on a lanyard"),
    "health": (("doctor", "hospital"), "a white doctor's coat over blue scrubs, white clogs, a stethoscope around the neck"),
    "safety": (("police officer", "police"), "a navy police uniform shirt with a badge, navy trousers, a duty belt, black boots"),
    "trades": (("construction worker", "worker"), "a high-visibility orange vest over a T-shirt, work jeans, tan work boots"),
    "service": (("shop owner", "store"), "an apron over a shirt with rolled sleeves, dark trousers, comfortable shoes"),
    "media": (("reporter", "journalist"), "a smart jacket over a shirt, dark trousers, a microphone in hand"),
    "crime": (("scam caller", "call center"), "a wrinkled shirt with a loose tie, dark trousers, a call-center headset"),
    "sports": (("athlete", "coach"), "a tracksuit jacket over a sports T-shirt, track pants, running shoes, a whistle"),
    "arts": (("musician", "artist"), "a denim jacket over a band T-shirt, black jeans, boots, a guitar strap over the shoulder"),
    "faith": (("volunteer", "community"), "a bright volunteer vest over a sweater, comfortable trousers, a clipboard"),
    "history": (("explorer", "victorian"), "a khaki explorer jacket with many pockets, a pith helmet, tall leather boots"),
    "fantasy": (("wizard", "magic"), "a long star-patterned robe, a pointed hat, a wooden staff"),
    "outdoors": (("hiker", "traveler"), "a rain jacket, hiking trousers, a big backpack, hiking boots"),
}
FIRST_NAMES = {
    "male": ("Omar", "Luis", "Kenji", "Tunde", "Felix", "Ravi", "Mateo", "Elijah", "Yusuf", "Theo", "Andre", "Sanjay", "Jonah", "Kwame", "Diego",
             "Hiro", "Ibrahim", "Noah", "Carlos", "Malik"),
    "female": ("Aisha", "Lena", "Yuki", "Zara", "Maya", "Carmen", "Ngozi", "Hana", "Ines", "Ruth", "Leila", "Mira", "Tess", "Asha", "Valeria",
               "Keiko", "Farah", "Nora", "Imani", "Elena"),
}


class IdeaError(ValueError):
    pass


# ---------------------------------------------------------------- words and the four dimensions

def _low(*xs):
    return " ".join(str(x or "") for x in xs).lower()


def _has(text, *words):
    return any(re.search(rf"(?<![a-z]){re.escape(w)}(?![a-z])", text) for w in words)


def role_family(roles):
    """The family of a list of roles: the first role (in order) with a family word decides."""
    for r in roles or []:
        ws = rp.words_of(r)
        for fid, _label, fwords in FAMILIES:
            if ws & {rp.stem(w) for w in fwords}:
                return fid
    return None


def age_band(tags_text, look_text=""):
    t = tags_text
    if _has(t, "elder", "elderly", "old", "senior", "grandma", "grandpa"):
        return "elder"
    if _has(t, "middle-aged", "middle aged"):
        return "middle-aged"
    if _has(t, "young adult"):
        return "young adult"
    if _has(t, "teen", "teenager", "teenage"):
        return "teen"
    if _has(t, "child", "toddler", "kid", "baby", "boy", "girl"):
        return "child"
    if _has(t, "adult"):
        return "adult"
    m = re.search(r"(\d{1,3})[- ]year[- ]old", look_text)
    if m:
        n = int(m.group(1))
        return "child" if n < 13 else "teen" if n < 20 else "young adult" if n < 30 else "adult" if n < 46 else "middle-aged" if n < 65 else "elder"
    return None


def gender_of(text):
    if _has(text, "woman", "women", "girl", "female", "lady", "mom", "mother", "grandma", "grandmother", "businesswoman", "waitress", "she", "her"):
        return "female"
    if _has(text, "man", "men", "boy", "male", "guy", "dad", "father", "grandpa", "grandfather", "businessman", "waiter", "he", "his"):
        return "male"
    return None


def skin_of(tags_text, look_text=""):
    for tone, tag in SKIN_TAG.items():
        if _has(tags_text, tag):
            return tone
    m = re.search(r"((?:[a-z]+[ -]){1,3})skin(?![a-z])", look_text)
    if not m:
        return None
    w = m.group(1)
    if _has(w, "deep", "dark"):
        return "dark"
    if _has(w, "brown"):
        return "brown"
    if _has(w, "olive", "tan", "tanned"):
        return "tan"
    if _has(w, "light", "fair", "pale", "pink", "ruddy", "porcelain"):
        return "light"
    return None


def build_of(look_text):
    t = look_text
    if _has(t, "heavy", "heavy-set", "stocky", "sturdy", "burly", "belly", "thick-set", "plump", "soft middle", "and round"):
        return "heavy"
    if _has(t, "athletic", "broad", "muscular", "strong"):
        return "athletic"
    if _has(t, "slim", "thin", "lean", "skinny", "petite", "wiry", "small", "frail"):
        return "slim"
    if _has(t, "average"):
        return "average build"
    return None


def _roles(x):
    rs = list(x.get("roles") or x.get("repertory_roles") or [])
    if x.get("role") and x.get("role") not in rs:
        rs.append(x["role"])
    return rs


def _tags(x):
    return list(x.get("tags") or x.get("repertory_tags") or [])


def _look(x):
    return _low(x.get("look"), x.get("description"), x.get("repertory_description"), x.get("notes") if x.get("kind") == "library" else "")


def classify(x):
    """An idea or a Library character (either shape) -> {family, age, gender, skin} (None = it does not say)."""
    tags = _low(" , ".join(_tags(x)))
    look = _look(x)
    roles = _roles(x)
    return {"family": role_family(roles), "age": age_band(tags, look) or age_band(_low(" , ".join(roles)), ""),
            "gender": gender_of(tags) or gender_of(_low(" , ".join(roles))) or gender_of(look),
            "skin": skin_of(tags, look)}


def features(x):
    t = _low(" , ".join(_tags(x)), x.get("look"), x.get("description"), x.get("repertory_description"))
    return {f for f in FEATURES if _has(t, f, f + "es", f + "s")}


def norm_name(s):
    return re.sub(r"[^a-z0-9]+", " ", str(s or "").lower()).strip()


def fill_tags(idea):
    """An idea's tags with its gender, age band, skin tone and build words added where its Look line says them
    (at most 12, the database's limit)."""
    look = _low(idea.get("look"), idea.get("description"))
    tags = [t for t in (str(x).lower().strip() for x in idea.get("tags") or []) if t]
    tt = _low(" , ".join(tags))
    c = classify({**idea, "tags": tags})
    add = []
    if c["gender"] and not gender_of(tt):
        age = c["age"]
        add.append(("girl" if c["gender"] == "female" else "boy") if age in ("child", "teen") else ("woman" if c["gender"] == "female" else "man"))
    if c["age"] and not age_band(tt):
        add.append(c["age"])
    if c["skin"] and not skin_of(tt):
        add.append(SKIN_TAG[c["skin"]])
    b = build_of(look)
    if b and not build_of(tt):
        add.append(b)
    out = []
    for t in tags + add:
        if t not in out:
            out.append(t)
    return out[:12]


# ---------------------------------------------------------------- duplicates

def near_duplicate(a, b):
    """(True, why) when b is a near-duplicate of a: the same name; or a shared role word, the same gender, age band and
    skin tone (each where both say it) and no look feature that tells them apart. A variant is never a duplicate of
    what it is a variant of."""
    ida, idb = str(a.get("id") or ""), str(b.get("id") or "")
    if ida and ida == idb:
        return False, []
    for x, y in ((a, b), (b, a)):
        if x.get("variant_of_character") and str(x["variant_of_character"]) in (str(y.get("id") or ""), str(y.get("character_id") or "")):
            return False, []
        if x.get("variant_of_idea") and str(x["variant_of_idea"]) == str(y.get("id") or ""):
            return False, []
    if norm_name(a.get("name")) and norm_name(a.get("name")) == norm_name(b.get("name")):
        return True, ["the same name"]
    ra = set().union(*[rp.words_of(r) for r in _roles(a)]) if _roles(a) else set()
    rb = set().union(*[rp.words_of(r) for r in _roles(b)]) if _roles(b) else set()
    shared = ra & rb
    if not shared:
        return False, []
    ca, cb = classify(a), classify(b)
    same = []
    for dim in ("gender", "age", "skin"):
        if ca[dim] and cb[dim]:
            if ca[dim] != cb[dim]:
                return False, []
            same.append(ca[dim])
    if features(a) ^ features(b):
        return False, []
    return True, [f"plays {', '.join(sorted(shared))}"] + ([f"also {', '.join(same)}"] if same else [])


def duplicates_of(idea, library=(), ideas=()):
    """Every Library character and live idea (not deleted) that `idea` nearly duplicates -> [{kind, id, name, why}]."""
    out = []
    for kind, xs in (("library", library), ("idea", ideas)):
        for x in xs or []:
            if kind == "idea" and x.get("deleted_at"):
                continue
            dup, why = near_duplicate(idea, x)
            if dup:
                out.append({"kind": kind, "id": x.get("id") or x.get("character_id"), "name": x.get("name"), "why": why})
    return out


# ---------------------------------------------------------------- coverage

def coverage(library=(), ideas=()):
    """The coverage map: cells[family][age][gender][skin] -> {"library": [names], "ideas": [names]} for every allowed
    cell, plus `gaps` (allowed cells with neither; round-robin across families, the emptiest family first) and
    `unplaced` (items that do not say their family, age, gender or skin)."""
    cells = {f: {a: {g: {s: {"library": [], "ideas": []} for s in SKINS} for g in GENDERS} for a in ALLOWED_AGES[f]} for f in FAMILY_IDS}
    unplaced = []
    items = [("library", x) for x in library or []] + [("ideas", x) for x in ideas or []
                                                        if not x.get("deleted_at") and x.get("status", "to_make") in PENDING]
    for kind, x in items:
        c = classify(x)
        if not all(c.values()) or c["age"] not in cells.get(c["family"], {}):
            unplaced.append({"kind": kind, "name": x.get("name"), "missing": [k for k, v in c.items() if not v] or ["age"]})
            continue
        cells[c["family"]][c["age"]][c["gender"]][c["skin"]][kind].append(x.get("name"))
    filled = {f: sum(1 for a in cells[f] for g in GENDERS for s in SKINS if cells[f][a][g][s]["library"] or cells[f][a][g][s]["ideas"])
              for f in FAMILY_IDS}
    per = {}
    for f in FAMILY_IDS:
        per[f] = [{"family": f, "family_label": FAMILY_LABEL[f], "age": a, "gender": g, "skin": s}
                  for a in ALLOWED_AGES[f] for g in GENDERS for s in SKINS
                  if not cells[f][a][g][s]["library"] and not cells[f][a][g][s]["ideas"]]
        # spread a family's gaps: vary the skin tone, gender and age between consecutive picks
        per[f].sort(key=lambda c: (SKINS.index(c["skin"]) + GENDERS.index(c["gender"]) + ALLOWED_AGES[f].index(c["age"])) % 4)
    order = sorted(FAMILY_IDS, key=lambda f: (filled[f], FAMILY_IDS.index(f)))
    gaps, i = [], 0
    while any(per[f][i:] for f in order):
        for f in order:
            if i < len(per[f]):
                gaps.append(per[f][i])
        i += 1
    total = sum(len(ALLOWED_AGES[f]) * len(GENDERS) * len(SKINS) for f in FAMILY_IDS)
    return {"cells": cells, "gaps": gaps, "unplaced": unplaced, "filled": filled, "total": total,
            "covered": sum(filled.values())}


def gap_idea(gap, taken_names=()):
    """A gap -> a prefilled idea (source coverage) a person or the routine edits: roles of the family, gender, age band,
    skin tone, a first name nobody has, a Look line and a description."""
    f, age, g, skin = gap["family"], gap["age"], gap["gender"], gap["skin"]
    roles, outfit = GAP_DEFAULTS[f]
    roles = list(roles)
    if f == "family":
        roles = (["grandma", "grandmother"] if g == "female" else ["grandpa", "grandfather"]) if age == "elder" else \
            (["mom", "mother", "parent"] if g == "female" else ["dad", "father", "parent"])
    young = age in ("child", "teen")
    noun = ("girl" if g == "female" else "boy") if young else ("woman" if g == "female" else "man")
    hair = "shoulder-length hair" if g == "female" else "short hair"
    taken = {norm_name(n) for n in taken_names}
    name = next((n for n in FIRST_NAMES[g] if norm_name(n) not in taken), f"New {roles[0]}")
    look = f"a {AGE_YEARS[age]}-year-old {noun}, average build, {SKIN_LOOK[skin]} skin, {hair}; wearing {outfit}"
    tags = [noun, age, SKIN_TAG[skin], "average build"]
    return {"name": name, "roles": roles, "tags": tags, "look": look, "source": "coverage",
            "description": f"{roles[0][:1].upper()}{roles[0][1:]}: {noun}, {age}, {SKIN_TAG[skin]}.",
            "reason": f"Coverage gap: no {FAMILY_LABEL[f].lower()} character who is a {age} {noun} with {SKIN_TAG[skin]} yet."}


# ---------------------------------------------------------------- the prompt

def style_line(style_ref):
    """The line every prompt gets while the Repertory has a fixed style reference (a character or an uploaded picture)."""
    if not style_ref:
        return ""
    what = style_ref.get("name") or "the Repertory style reference picture"
    return (f"\n\nStyle reference: attach the picture of {what} (Library › Repertory › Ideas › Style reference: download it) to this chat "
            "and draw this character in exactly its style: the same outline weight, flat colors, shading, head-to-body proportions and "
            "level of detail. Only the character is new.")


def prompt(idea, style_ref=None):
    """The ready ChatGPT prompt: the idea's own, else the builder's parts-sheet prompt with its name and Look line."""
    own = str(idea.get("prompt") or "").strip()
    base = own or ps.prompt(str(idea.get("name") or "the character"), str(idea.get("look") or idea.get("description") or "").strip() or None, STYLE)
    return base + style_line(style_ref)


# ---------------------------------------------------------------- the seed (the 40 of the prompt pack)

def seed_ideas():
    """The prompt pack's 40 characters as ideas (tools/repertory_pack.py CHARACTERS): the first 12 get priorities 1-12."""
    import repertory_pack as pack
    out, first_n = [], 0
    for i, c in enumerate(pack.CHARACTERS):
        name, roles, tags, look, outfit, acc, note, first = c
        full = f"{look}; wearing {outfit}" + (f"; {acc}" if acc else "")
        if first:
            first_n += 1
        idea = {"seed_key": "pack-" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"), "name": name, "roles": list(roles),
                "tags": list(tags), "look": full, "source": "seed",
                "description": f"{roles[0][:1].upper()}{roles[0][1:]}: {look}."[:300],
                "reason": "Starter set (the prompt pack): one of the 12 with the most variety." if first else
                          "Starter set (the prompt pack): a common supporting role.",
                "notes": note, "priority": first_n if first else 20 + i}
        idea["tags"] = fill_tags(idea)
        out.append(idea)
    return out


def seed_sql():
    """The VALUES rows of ytch_repertory_ideas_seed() in yt_channel_hub_v45.sql (generated from the pack)."""
    def q(v):
        return "NULL" if v is None else "'" + str(v).replace("'", "''") + "'"

    def arr(v):
        return "ARRAY[" + ", ".join(q(x) for x in v) + "]::TEXT[]"
    rows = []
    for s in seed_ideas():
        rows.append(f"    ({q(s['seed_key'])}, {q(s['name'])}, {arr(s['roles'])}, {arr(s['tags'])}, {q(s['description'])},\n"
                    f"     {q(s['look'])},\n     {q(s['reason'])}, {q(s['notes'])}, {s['priority']})")
    return ",\n".join(rows)


# ---------------------------------------------------------------- the routine: check new ideas

def check(new, ctx, style_ref=None):
    """The routine's new ideas -> (ready rows, problems, skipped). Each idea needs a name, roles, a Look line (or its own
    prompt), a reason and a source; tags are filled; near-duplicates of the Library, the queue or an idea above it are
    skipped (with why); demand ideas carry the role they answer (`demand_role`)."""
    rows, problems, skipped = [], [], []
    library = (ctx or {}).get("library") or []
    ideas = list((ctx or {}).get("ideas") or [])
    for i, x in enumerate(new.get("rows") if isinstance(new, dict) else new or []):
        where = f"idea {i + 1} ({x.get('name') or 'no name'})"
        if not isinstance(x, dict):
            problems.append(f"idea {i + 1} is not an object")
            continue
        name = str(x.get("name") or "").strip()
        roles = [str(r).strip().lower() for r in x.get("roles") or [] if str(r).strip()]
        if not 1 <= len(name) <= 60:
            problems.append(f"{where}: a name of 1-60 characters")
        if not roles:
            problems.append(f"{where}: at least one role")
        if not str(x.get("look") or "").strip() and not str(x.get("prompt") or "").strip():
            problems.append(f"{where}: a Look line (age, build, skin, hair; wearing one outfit; accessories)")
        if not str(x.get("reason") or "").strip():
            problems.append(f"{where}: why it is needed (reason)")
        src = x.get("source") or "demand"
        if src not in ("demand", "coverage", "variant", "manual"):
            problems.append(f"{where}: source is demand, coverage, variant or manual")
        if src == "demand" and not str(x.get("demand_role") or "").strip():
            problems.append(f"{where}: a demand idea names the role it answers (demand_role)")
        if src == "variant" and not (x.get("variant_of_character") or x.get("variant_of_idea")):
            problems.append(f"{where}: a variant names what it is a variant of (variant_of_character or variant_of_idea)")
        if problems and problems[-1].startswith(where):
            continue
        idea = {**x, "name": name, "roles": roles[:12], "source": src}
        idea["tags"] = fill_tags(idea)
        dups = duplicates_of(idea, library, ideas)
        if dups:
            skipped.append({"name": name, "why": "; ".join(f"{d['kind']} {d['name']}: {', '.join(d['why'])}" for d in dups)})
            continue
        if not idea.get("prompt"):
            idea.pop("prompt", None)
        rows.append({k: v for k, v in idea.items() if v not in (None, "", [])})
        ideas.append({**idea, "status": "to_make"})
    return rows, problems, skipped


# ---------------------------------------------------------------- a video's demand and usage

def demand_and_usage(who, plan=None, rep=None):
    """tools/repertory.py plan's answer (+ the plan) -> (demand roles, usage). Demand: every SUPPORTING person nobody can
    play (appearance repertory with no match, or appearance new and not a main character) whose role no Repertory
    character plays at all; one per role. Usage: every Repertory character cast in the plan, with the role."""
    rep = rep or {}
    allroles = [r for x in (rep.get("all_roles") or rep.get("repertory") or []) for r in (x.get("roles") or [])]
    have = set().union(*[rp.words_of(r) for r in allroles]) if allroles else set()
    demand, seen = [], set()

    def add(role, desc=None):
        role = str(role or "").strip()
        key = norm_name(role)
        if not key or key in seen or (rp.words_of(role) & have):
            return
        seen.add(key)
        demand.append({"role": role[:60], "description": (desc or None) and str(desc)[:300]})
    for n in (who or {}).get("needs_new") or []:
        add(n.get("role"))
    for s in (plan or {}).get("scenes") or []:
        for p in s.get("characters") or []:
            if isinstance(p, dict) and p.get("appearance") == "new" and p.get("importance") != "main":
                add(p.get("role") or p.get("name"), p.get("look"))
    usage, used = [], set()
    for x in (who or {}).get("people") or []:
        if x.get("as") == "repertory" and not x.get("was_new") and x.get("character_id") not in used:
            used.add(x["character_id"])
            usage.append({"character_id": x["character_id"], "role": str(x.get("name") or "")[:60]})
    return demand, usage


def record(who, plan, rep, channel_id, episode_id=None, plan_ref=None, hub_fn=None):
    """Saves a video's demand and usage (replacing what this plan saved before: a re-plan never counts twice)."""
    hub_fn = hub_fn or rp.hub
    ref = plan_ref or (f"episode:{episode_id}" if episode_id else None)
    if not ref:
        raise IdeaError("record needs --episode (or --plan-ref)")
    demand, usage = demand_and_usage(who, plan, rep)
    base = {"plan_ref": ref, "channel_id": channel_id, "episode_id": episode_id}
    d = hub_fn("repertory_demand", {**base, "roles": demand})
    u = hub_fn("repertory_usage", {**base, "uses": usage})
    return {"demand": demand, "usage": usage, "hub": {"demand": d, "usage": u}}


# ---------------------------------------------------------------- the brief

def brief(ctx):
    lib = ctx.get("library") or []
    ideas = [x for x in ctx.get("ideas") or [] if not x.get("deleted_at")]
    counts = {s: sum(1 for x in ideas if x.get("status") == s) for s in STATUSES}
    cov = coverage(lib, ideas)
    L = [f"Library: {len(lib)} characters. Ideas: " + ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in counts.items() if v) + ".",
         f"Coverage: {cov['covered']} of {cov['total']} cells filled (" +
         ", ".join(f"{FAMILY_LABEL[f]} {cov['filled'][f]}" for f in FAMILY_IDS) + ")."]
    dem = [d for d in ctx.get("demand") or [] if not d.get("idea_id")]
    if dem:
        L.append("Top demand with no idea yet: " + "; ".join(f"{d['role']} (needed {d['count']}x)" for d in dem[:10]))
    L.append("First gaps: " + "; ".join(f"{g['family_label']} · {g['age']} {g['gender']} · {g['skin']}" for g in cov["gaps"][:10]))
    if ctx.get("style_ref"):
        L.append(f"Style reference: {ctx['style_ref'].get('name') or ctx['style_ref'].get('url')}")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("context")
    c.add_argument("context")
    g = sub.add_parser("gaps")
    g.add_argument("context")
    g.add_argument("--limit", type=int, default=12)
    k = sub.add_parser("check")
    k.add_argument("ideas")
    k.add_argument("--context", required=True)
    k.add_argument("--out", required=True)
    r = sub.add_parser("record")
    r.add_argument("who")
    r.add_argument("--plan")
    r.add_argument("--repertory")
    r.add_argument("--channel", required=True)
    r.add_argument("--episode")
    r.add_argument("--plan-ref")
    p = sub.add_parser("prompt")
    p.add_argument("name")
    p.add_argument("look")
    p.add_argument("--style-ref")
    sub.add_parser("seed-sql")
    a = ap.parse_args(argv)

    def load(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    if a.cmd == "context":
        print(brief(load(a.context)))
        return 0
    if a.cmd == "gaps":
        ctx = load(a.context)
        cov = coverage(ctx.get("library") or [], ctx.get("ideas") or [])
        taken = [x.get("name") for x in (ctx.get("library") or []) + (ctx.get("ideas") or [])]
        out = []
        for gap in cov["gaps"][:a.limit]:
            idea = gap_idea(gap, taken)
            taken.append(idea["name"])
            out.append({"gap": gap, "idea": idea})
        print(json.dumps(out, indent=1))
        return 0
    if a.cmd == "check":
        ctx = load(a.context)
        rows, problems, skipped = check(load(a.ideas), ctx, ctx.get("style_ref"))
        for s in skipped:
            print(f"skipped (near-duplicate): {s['name']} — {s['why']}")
        if problems:
            for x in problems:
                print("problem:", x)
            return 1
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump({"rows": rows}, fh, indent=1)
        print(f"{len(rows)} ready, {len(skipped)} skipped -> {a.out}")
        return 0
    if a.cmd == "record":
        res = record(load(a.who), load(a.plan) if a.plan else None, load(a.repertory) if a.repertory else None,
                     a.channel, a.episode, a.plan_ref)
        print(json.dumps({"demand": res["demand"], "usage": res["usage"]}, indent=1))
        return 0
    if a.cmd == "prompt":
        print(prompt({"name": a.name, "look": a.look}, {"name": a.style_ref} if a.style_ref else None))
        return 0
    if a.cmd == "seed-sql":
        print(seed_sql())
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
