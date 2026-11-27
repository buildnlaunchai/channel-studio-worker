#!/usr/bin/env python3
"""Look figures: a Guide cast member with no Character, drawn in code from its Look.

    python3 tools/look_figures.py figures $W/claim.json [--cast $W/characters.json] [--out $W/figures.json]
                         # the Guide's cast (a sample's claim, get_episode of a Reference-mode video, or
                         # guide_snapshot) -> one figure spec per cast member who is seen and has no Character
    python3 tools/look_figures.py spec "<look>" [--role "<role>"] [--age "<age>"] [--key k] [--name n]
                         # one spec, to see what a Look turns into

When a Guide cast member (Studio › Guide › Cast) speaks or is on screen and
no Character (Studio › Characters, a rig) is assigned to it, the video still
shows it: a simple, consistent cut-out figure drawn in code from the cast
member's **Look** (hair, clothes, colours, props, glasses, hat), **age** and
**role** (gender words: "mother", "he", "waitress", …), in the Guide's style
(its palette, outline, flat or shaded). `kits/libraries/look-figure.ts` draws
the spec with rig-core, so a figure blinks, talks from the voice-over, sways,
changes between a few poses (stand, explain, point, wave, think, cross_arms)
and moves like any other cast member.

The spec is worked out here, once per video, and written into
characters.json (`figures`); every shot draws from that file, so a person
looks the same in every shot. The same Look, role, age, key and style always
give the same spec. Rules:
  - an assigned Character always wins: a cast member whose key or name is a
    Character's key or name is never a figure;
  - a Look that says "voice only" is never drawn: that person is heard, off screen;
  - anything the Look asks for that a figure cannot show is listed in the
    spec's `unshown` (say so in the run's note), never guessed.
"""
import argparse
import hashlib
import json
import re
import sys

SCHEMA = "ytch.figure/1"
HEX = re.compile(r"\A#[0-9A-Fa-f]{6}\Z")
GUIDE_KEY = re.compile(r"\A[a-z0-9_]{1,40}\Z")

GENDERS = ("female", "male", "neutral")
AGES = ("child", "teen", "adult", "older", "elder")
BUILDS = ("slim", "average", "broad")
HAIR_STYLES = ("bald", "buzz", "short", "curly", "afro", "bob", "long", "ponytail", "bun", "braids")
FACIAL_HAIR = ("beard", "mustache", "stubble")
HEADWEAR = ("cap", "beanie", "hat", "hard_hat", "headscarf")
TOPS = ("tshirt", "shirt", "sweater", "hoodie", "dress", "scrubs", "uniform")
LAYERS = ("jacket", "coat", "blazer", "vest", "apron", "cardigan", "lab_coat", "overalls")
BOTTOMS = ("trousers", "jeans", "skirt", "shorts", "none")
CHEST = ("badge", "lanyard", "stethoscope")
PROPS = ("clipboard", "phone", "mug", "laptop", "briefcase", "book", "tablet", "wrench", "pen", "bag", "cane",
         "folder", "flashlight", "umbrella", "microphone", "magnifier", "camera", "calculator")
# kits/libraries/look-figure.ts draws these poses; every figure has every pose, except
# cross_arms when it holds a prop (both hands are busy). Kept equal to FIGURE_POSES there
# (tools/tests/test_look_figures.py reads that file).
POSES = ("stand", "explain", "point", "wave", "think", "cross_arms")
ACTIONS = ("point", "wave", "think", "explain", "cross_arms", "jump")

VOICE_ONLY = re.compile(r"\bvoice[\s_-]*only\b|\bonly\s+(?:a\s+|the\s+)?voice\b|\bnever\s+(?:seen|on\s+screen)\b|\bnot\s+(?:seen|shown|on\s+screen)\b|\boff[\s_-]*screen\b", re.I)


class FigureError(ValueError):
    """A figure spec (or the input for one) cannot be used; the message says what to fix."""


# ───────────────────────────────────────────────────────── colours

COLOURS = {
    "black": "#1F1F24", "white": "#F2F0EA", "grey": "#8C8F96", "gray": "#8C8F96", "charcoal": "#3A3C42",
    "silver": "#BFC2C7", "red": "#C2413A", "crimson": "#A3263A", "scarlet": "#C8322B", "maroon": "#6E2433",
    "burgundy": "#6E2433", "wine": "#6E2433", "pink": "#E59AB0", "rose": "#D8798F", "magenta": "#B83A87",
    "orange": "#E07B39", "rust": "#A9502F", "coral": "#E8775E", "peach": "#F2B38D", "yellow": "#E9C74A",
    "mustard": "#C9973A", "gold": "#C9A13E", "golden": "#C9A13E", "green": "#4C8A4F", "olive": "#6B7442",
    "forest": "#2F5A3A", "emerald": "#2E8B62", "lime": "#9BC53D", "mint": "#9ED8C0", "sage": "#9CAF88",
    "teal": "#2E7C7A", "turquoise": "#3AAFA9", "cyan": "#4CB7C9", "blue": "#3C6BB0", "navy": "#26344F",
    "cobalt": "#2B55A6", "royal": "#2F56B0", "sky": "#8EC2E6", "denim": "#4A6A8F", "indigo": "#3B3D7A",
    "purple": "#6B4A9A", "violet": "#7A55B5", "lavender": "#B8A6DB", "lilac": "#C2A8D8", "plum": "#6A3E5E",
    "brown": "#6E4B33", "chocolate": "#4E3426", "tan": "#C4A57B", "beige": "#D9C7A7", "khaki": "#B8A97A",
    "camel": "#BE9563", "cream": "#EDE3CC", "ivory": "#F1EBDA", "mauve": "#A57C93",
    "hi-vis": "#E8E23A", "high-vis": "#E8E23A", "neon": "#D6E53A",
}
TONE = {"dark": 0.72, "deep": 0.7, "light": 1.25, "pale": 1.35, "bright": 1.12, "faded": 1.15, "muted": 0.92, "dusty": 0.95}
HAIR_COLOURS = {
    "black": "#22201F", "jet": "#151414", "dark": "#2E2420", "brown": "#5A3D2B", "brunette": "#4A3226",
    "chestnut": "#6B3F26", "auburn": "#87381F", "red": "#A8452A", "ginger": "#B5592C", "redhead": "#B5592C",
    "copper": "#B0602F", "strawberry": "#C9845A", "blonde": "#D8B56E", "blond": "#D8B56E", "golden": "#D3A955",
    "sandy": "#C9A876", "platinum": "#E8E1CF", "grey": "#9B9B9D", "gray": "#9B9B9D", "silver": "#C6C7CA",
    "white": "#ECE8E0", "salt": "#8E8C88", "pink": "#E59AB0", "blue": "#3C6BB0", "purple": "#7A55B5", "green": "#4C8A4F",
}
SKIN = {
    "pale": "#F6D9C4", "fair": "#F2D0B5", "light": "#ECC3A0", "olive": "#C9A17A", "tan": "#C68E62",
    "tanned": "#C68E62", "golden": "#D19E6E", "brown": "#9A643F", "dark": "#6E4429", "deep": "#5A3520",
    "black": "#4E2F1E", "ebony": "#3F2618", "rosy": "#F0C2A8", "freckled": "#EDC09E",
}
SKIN_DEFAULTS = ("#F2D0B5", "#E3B58F", "#C98E64", "#A86D45", "#7A4A2C", "#5A3520")
DEFAULT_GARMENTS = ("#26344F", "#2E6E6A", "#C9973A", "#A9502F", "#6B7442", "#6A3E5E", "#5A6472", "#3C6BB0", "#8C3B3B")
DEFAULT_BOTTOMS = ("#2B2F3A", "#4A6A8F", "#5A5148", "#3A3C42", "#6E4B33")


def _rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def _hex(rgb):
    return "#" + "".join(f"{max(0, min(255, round(v))):02X}" for v in rgb)


def _tone(h, f):
    r = _rgb(h)
    if f >= 1:  # lighten toward white
        k = min(1.0, f - 1)
        return _hex([v + (255 - v) * k for v in r])
    return _hex([v * f for v in r])


def _dist(a, b):
    (r1, g1, b1), (r2, g2, b2) = _rgb(a), _rgb(b)
    rm = (r1 + r2) / 2  # a cheap perceptual weighting
    return ((2 + rm / 256) * (r1 - r2) ** 2 + 4 * (g1 - g2) ** 2 + (2 + (255 - rm) / 256) * (b1 - b2) ** 2) ** 0.5


def _lum(h):
    r, g, b = (v / 255 for v in _rgb(h))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _mix(a, b, t):
    ra, rb = _rgb(a), _rgb(b)
    return _hex([x + (y - x) * t for x, y in zip(ra, rb)])


def in_style(colour, palette, exact=False):
    """A colour the Look asked for, in the Guide's palette: the nearest palette colour when it is
    close, else the colour pulled a quarter of the way toward it. `exact` (a hex the Look wrote) stays."""
    if exact or not palette:
        return colour.upper()
    near = min(palette, key=lambda p: _dist(colour, p))
    d = _dist(colour, near)
    if d <= 80:
        return near.upper()
    return _mix(colour, near, 0.25)


# ───────────────────────────────────────────────────────── the Guide's style

def _texts(v):
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for k, x in v.items():
            yield str(k)
            yield from _texts(x)
    elif isinstance(v, list):
        for x in v:
            yield from _texts(x)


def guide_style(snap):
    """The Guide snapshot -> {palette, outline, line, shade, ink}: the palette (hex colours in the
    style section, the look reference's measured palette), outline on/off, its weight and colour,
    flat or shaded. Nothing in the Guide = a thin dark outline, flat colour, no palette."""
    snap = snap or {}
    palette = []

    def add(c):
        if isinstance(c, str) and HEX.match(c.strip()) and c.strip().upper() not in palette:
            palette.append(c.strip().upper())

    words = []
    for part in ("style", "basics"):
        sec = snap.get(part) or {}
        if isinstance(sec, dict):
            for k, v in sec.items():
                if part == "basics" and not re.search(r"look|style|visual|art|colou?r|palette|line", str(k), re.I):
                    continue
                for t in _texts({k: v}):
                    words.append(t)
                    for h in re.findall(r"#[0-9A-Fa-f]{6}\b", t):
                        add(h)
    look = ((snap.get("aspects") or {}).get("look") or {})
    analysis = (look.get("analysis") or {}) if isinstance(look, dict) else {}
    la = analysis.get("look") if isinstance(analysis, dict) else None
    if isinstance(la, dict):
        for c in la.get("palette") or []:
            add(c)
        if isinstance(la.get("notes"), str):
            words.append(la["notes"])
    text = " ".join(words).lower()
    outline = True
    if re.search(r"\b(no|without|zero)\s+(out)?lines?\b|\boutline[\s-]*(free|less)\b|\blineless\b|\bno\s+strokes?\b", text):
        outline = False
    line = 6
    if re.search(r"\b(thick|bold|heavy|chunky|fat)\s+([a-z]+\s+)?(out)?lines?\b|\bthick\s+ink\b", text):
        line = 10
    elif re.search(r"\b(thin|fine|delicate|hairline|light)\s+([a-z]+\s+)?(out)?lines?\b", text):
        line = 3.5
    ink = "#1E1E24"
    m = re.search(r"\b(white|cream|brown|navy|blue)\s+(out)?lines?\b", text)
    if m:
        ink = {"white": "#F2F0EA", "cream": "#EDE3CC", "brown": "#4E3426", "navy": "#26344F", "blue": "#26344F"}[m.group(1)]
    elif palette:
        darkest = min(palette, key=_lum)
        if _lum(darkest) < 0.18:
            ink = darkest
    shade = bool(re.search(r"\b(shad(ed|ing|ow|ows)|soft light|gradient|3d|depth|paper[\s-]*cut|cut[\s-]*out|collage)\b", text)) \
        and not re.search(r"\bflat\b(?![\s-]*(lay|ten))|\bno\s+shad", text)
    return {"palette": palette[:12], "outline": ink if outline else None, "line": line if outline else 0, "shade": shade,
            "ink": ink if _lum(ink) < 0.5 else "#1E1E24"}


# ───────────────────────────────────────────────────────── reading a Look

WORD = re.compile(r"#[0-9a-f]{6}\b|[a-z]+(?:[-'_][a-z]+)*|[,.;:()/!?]", re.I)
STOP = {",", ".", ";", ":", "(", ")", "/", "!", "?"}

FEMALE_P = re.compile(r"\b(she|her|hers|herself)\b", re.I)
MALE_P = re.compile(r"\b(he|him|his|himself)\b", re.I)
FEMALE = re.compile(r"\b(woman|women|female|girl|lady|ladies|mother|mom|mum|mama|wife|daughter|sister|aunt|auntie|"
                    r"grandma|grandmother|granny|nan|niece|queen|princess|actress|waitress|hostess|stewardess|businesswoman|"
                    r"policewoman|chairwoman|saleswoman|spokeswoman|widow|bride|girlfriend|ms|mrs|miss|madam|matriarch|nun|"
                    r"heroine|landlady|councilwoman|congresswoman|grandmom|stepmom|stepmother|mommy|gal|maid)\b", re.I)
MALE = re.compile(r"\b(man|men|male|boy|guy|gentleman|father|dad|papa|husband|son|brother|uncle|grandpa|"
                  r"grandfather|granddad|nephew|king|prince|actor|waiter|host|steward|businessman|policeman|chairman|"
                  r"salesman|spokesman|fireman|widower|groom|boyfriend|mr|sir|patriarch|monk|hero|landlord|"
                  r"councilman|congressman|stepdad|stepfather|daddy|lad|bloke|fella|dude)\b", re.I)
CHILD = re.compile(r"\b(child|kid|kids|toddler|little\s+(girl|boy)|schoolgirl|schoolboy|youngster|infant|baby|grade[\s-]*schooler)\b", re.I)
TEEN = re.compile(r"\b(teen|teens|teenager|teenage|adolescent|high[\s-]*schooler|student)\b", re.I)
ELDER = re.compile(r"\b(elderly|old|aged|senior|retired|retiree|grandma|grandpa|grandmother|grandfather|granny|pensioner|octogenarian|frail)\b", re.I)


def read_age(age, role, look):
    """The age field ("34", "30s", "late 60s", "teen") first, then words in the role and Look."""
    a = str(age or "").lower()
    m = re.search(r"(\d{1,3})", a)
    if m:
        n = int(m.group(1))
        if re.search(r"\d\s*0\s*'?s\b|\d0s", a) and n % 10 == 0 and n >= 10:
            n += 5 if "late" in a else (2 if "early" in a else 4)
        if n < 13:
            return "child"
        if n < 20:
            return "teen"
        if n < 55:
            return "adult"
        if n < 70:
            return "older"
        return "elder"
    text = f"{a} {role or ''} {look or ''}"
    if CHILD.search(text) or re.search(r"\b(girl|boy)\b", f"{a} {role or ''}", re.I) and not TEEN.search(text):
        return "child"
    if TEEN.search(text):
        return "teen"
    if re.search(r"\b(very old|elderly|frail|octogenarian|nonagenarian|ancient)\b", text, re.I):
        return "elder"
    if ELDER.search(text):
        return "older"
    if re.search(r"\b(middle[\s-]*aged|mid[\s-]*life)\b", text, re.I):
        return "adult"
    return "adult"


def read_gender(role, look, age_text=""):
    """From the role (the Guide's gender words), then the Look. No word either way = neutral."""
    # a noun says who this person is ("her son" is a son); a pronoun only when no noun does
    for pair in ((FEMALE, MALE), (FEMALE_P, MALE_P)):
        for text in (role or "", age_text or "", look or ""):
            f, m = bool(pair[0].search(text)), bool(pair[1].search(text))
            if f and not m:
                return "female"
            if m and not f:
                return "male"
    look = (look or "").lower()
    if re.search(r"\b(beard|bearded|mustache|moustache|stubble|goatee)\b", look):
        return "male"
    if re.search(r"\b(dress|skirt|gown|blouse|lipstick|earrings)\b", look):
        return "female"
    return "neutral"


GARMENTS = {
    # word: (slot, kind)
    "t-shirt": ("top", "tshirt"), "tshirt": ("top", "tshirt"), "tee": ("top", "tshirt"), "tank": ("top", "tshirt"),
    "shirt": ("top", "shirt"), "button-down": ("top", "shirt"), "button-up": ("top", "shirt"), "blouse": ("top", "shirt"),
    "polo": ("top", "shirt"), "flannel": ("top", "shirt"),
    "sweater": ("top", "sweater"), "jumper": ("top", "sweater"), "pullover": ("top", "sweater"), "turtleneck": ("top", "sweater"),
    "knit": ("top", "sweater"), "sweatshirt": ("top", "hoodie"), "hoodie": ("top", "hoodie"), "hoody": ("top", "hoodie"),
    "dress": ("top", "dress"), "gown": ("top", "dress"), "sundress": ("top", "dress"), "frock": ("top", "dress"),
    "scrubs": ("top", "scrubs"), "uniform": ("top", "uniform"),
    "jacket": ("layer", "jacket"), "bomber": ("layer", "jacket"), "windbreaker": ("layer", "jacket"), "anorak": ("layer", "jacket"),
    "coat": ("layer", "coat"), "overcoat": ("layer", "coat"), "trench": ("layer", "coat"), "raincoat": ("layer", "coat"),
    "parka": ("layer", "coat"), "peacoat": ("layer", "coat"), "blazer": ("layer", "blazer"), "suit": ("layer", "blazer"),
    "vest": ("layer", "vest"), "waistcoat": ("layer", "vest"), "gilet": ("layer", "vest"), "apron": ("layer", "apron"),
    "cardigan": ("layer", "cardigan"), "overalls": ("layer", "overalls"), "dungarees": ("layer", "overalls"),
    "jeans": ("bottom", "jeans"), "denims": ("bottom", "jeans"), "trousers": ("bottom", "trousers"), "pants": ("bottom", "trousers"),
    "slacks": ("bottom", "trousers"), "chinos": ("bottom", "trousers"), "khakis": ("bottom", "trousers"), "joggers": ("bottom", "trousers"),
    "sweatpants": ("bottom", "trousers"), "leggings": ("bottom", "trousers"), "skirt": ("bottom", "skirt"), "shorts": ("bottom", "shorts"),
    "shoes": ("shoes", None), "boots": ("shoes", None), "sneakers": ("shoes", None), "trainers": ("shoes", None),
    "heels": ("shoes", None), "loafers": ("shoes", None), "sandals": ("shoes", None),
    "tie": ("tie", None), "necktie": ("tie", None), "bowtie": ("tie", None), "scarf": ("scarf", None),
    "cap": ("headwear", "cap"), "beanie": ("headwear", "beanie"), "toque": ("headwear", "beanie"), "hat": ("headwear", "hat"),
    "fedora": ("headwear", "hat"), "trilby": ("headwear", "hat"), "bowler": ("headwear", "hat"), "cowboy": ("headwear", "hat"),
    "helmet": ("headwear", "hard_hat"), "headscarf": ("headwear", "headscarf"), "hijab": ("headwear", "headscarf"),
    "headwrap": ("headwear", "headscarf"), "bandana": ("headwear", "headscarf"), "turban": ("headwear", "headscarf"),
    "hair": ("hair", None), "skin": ("skin", None),
}
PROP_WORDS = {
    "clipboard": "clipboard", "phone": "phone", "smartphone": "phone", "cellphone": "phone", "iphone": "phone",
    "mug": "mug", "coffee": "mug", "cup": "mug", "tea": "mug", "thermos": "mug", "latte": "mug",
    "laptop": "laptop", "briefcase": "briefcase", "book": "book", "notebook": "book", "journal": "book", "notepad": "book",
    "ledger": "book", "bible": "book", "tablet": "tablet", "ipad": "tablet", "wrench": "wrench", "spanner": "wrench",
    "toolbox": "wrench", "pen": "pen", "pencil": "pen", "marker": "pen", "bag": "bag", "handbag": "bag", "purse": "bag",
    "tote": "bag", "satchel": "bag", "cane": "cane", "folder": "folder", "file": "folder", "papers": "folder",
    "documents": "folder", "envelope": "folder", "paperwork": "folder", "flashlight": "flashlight", "torch": "flashlight",
    "umbrella": "umbrella", "microphone": "microphone", "mic": "microphone", "magnifying": "magnifier",
    "magnifier": "magnifier", "camera": "camera", "calculator": "calculator",
}
UNSHOWN_WORDS = {"backpack", "rucksack", "earrings", "necklace", "bracelet", "watch", "ring", "tattoo", "tattoos", "scar",
                 "freckles", "dog", "cat", "cigarette", "pipe", "gloves", "mask", "wheelchair", "crutches", "keys", "map",
                 "mohawk"}


def _phrase_tokens(look):
    """(lowercased words, with "walking stick", "lab coat", … joined)."""
    t = " " + (look or "").lower().replace("’", "'") + " "
    joins = {
        r"walking\s+stick": "cane", r"lab\s+coat": "lab_coat", r"white\s+coat": "white lab_coat",
        r"hard\s+hat": "hard_hat", r"hi[\s-]*vis(?:ibility)?|high[\s-]*vis(?:ibility)?": "hi-vis",
        r"baseball\s+cap": "cap", r"bow\s+tie": "bowtie", r"name\s+tag|name\s+badge|id\s+badge|badge": "badge",
        r"salt[\s-]*and[\s-]*pepper": "salt", r"button[\s-]*(?:down|up)": "button-down", r"t[\s-]*shirt": "t-shirt",
        r"tank\s+top": "tank", r"cell\s+phone|mobile\s+phone|mobile": "phone", r"magnifying\s+glass": "magnifier",
        r"tool\s*box": "toolbox", r"sport\s+coat|suit\s+jacket": "blazer", r"knit\s+hat|wool\s+hat|woolly\s+hat": "beanie",
        r"sun\s*glasses|spectacles|specs|eyeglasses|reading\s+glasses": "glasses", r"pony\s*tail": "ponytail",
        r"buzz[\s-]*cut|crew[\s-]*cut|close[\s-]*cropped|shaved\s+head|shaven": "buzz", r"top\s*knot|up\s*do": "bun",
        r"corn\s*rows|dread\s*locks|locs": "braids", r"five\s+o'?clock\s+shadow": "stubble", r"moustache": "mustache",
        r"goatee": "beard", r"light\s+blue": "sky", r"dark\s+blue": "navy", r"navy\s+blue": "navy",
        r"bright\s+red": "red", r"lime\s+green": "lime", r"forest\s+green": "forest", r"royal\s+blue": "royal",
        r"sky\s+blue": "sky", r"off[\s-]*white": "cream",
    }
    for pat, rep in joins.items():
        t = re.sub(r"(?<![a-z])(?:" + pat + r")(?![a-z])", f" {rep} ", t)
    return WORD.findall(t)


def _colour_at(words, i, table, back=4):
    """The colour words just before words[i] ("dark navy wool coat") -> (hex, exact) or None."""
    tone = 1.0
    found = None
    for j in range(i - 1, max(-1, i - 1 - back), -1):
        w = words[j]
        if w in STOP:
            break
        if w.startswith("#") and len(w) == 7:
            return w.upper(), True
        base = w.split("-")[0] if w not in table else w
        if base in table and found is None:
            found = table[base]
            continue
        if w in TONE and found is not None:
            tone = TONE[w]
            break
        if w in ("and", "with", "a", "an", "the", "her", "his", "their", "in", "over", "under", ",") and found is not None:
            break
        if w in GARMENTS or w in PROP_WORDS:
            break
    if found is None:
        return None
    return (_tone(found, tone) if tone != 1.0 else found), False


def _colour_after(words, i, table):
    """"a coat in navy" / "coat: red" -> the colour just after."""
    for j in range(i + 1, min(len(words), i + 3)):
        w = words[j]
        if w in STOP:
            break
        if w.startswith("#") and len(w) == 7:
            return w.upper(), True
        if w in table and (j == i + 1 or words[i + 1] in ("in", "of", "colored", "coloured")):
            return table[w], False
        if w not in ("in", "of"):
            break
    return None


def _seeded(key, what, n):
    return int(hashlib.sha256(f"{key}|{what}".encode()).hexdigest(), 16) % n


def figure_spec(member, style=None):
    """One Guide cast member ({key, name, age, role, look, …}) -> its figure spec, or None when its
    Look says "voice only" (it is heard, never seen)."""
    if not isinstance(member, dict):
        raise FigureError("a cast member must be an object {key, name, look, role, age}")
    key = str(member.get("key") or "").strip()
    if not GUIDE_KEY.match(key):
        raise FigureError(f"cast key must be a-z 0-9 _ (got {key!r})")
    look = str(member.get("look") or "").strip()
    role = str(member.get("role") or "").strip()
    age_text = str(member.get("age") or "").strip()
    if VOICE_ONLY.search(look):
        return None
    style = style or guide_style({})
    palette = style.get("palette") or []
    words = _phrase_tokens(look)
    seed = int(hashlib.sha256(key.encode()).hexdigest()[:6], 16) % 9973 + 1
    age = read_age(age_text, role, look)
    gender = read_gender(role, look, age_text)
    unshown = []

    build = "average"
    if re.search(r"\b(slim|thin|skinny|slender|petite|lanky|wiry|gaunt|small)\b", look, re.I):
        build = "slim"
    if re.search(r"\b(heavy|heavyset|stocky|broad|burly|large|big|chubby|plump|portly|stout|muscular|hefty|round)\b", look, re.I):
        build = "broad"

    got = {}            # slot -> {kind, color, exact}
    prop, chest, glasses, facial = None, None, False, None
    hair_style, hair_colour = None, None
    for i, w in enumerate(words):
        if w in ("glasses",):
            glasses = True
            continue
        if w in ("beard", "bearded"):
            facial = "beard"
        elif w in ("mustache", "mustached"):
            facial = facial or "mustache"
        elif w in ("stubble", "stubbled", "unshaven"):
            facial = facial or "stubble"
        if w == "badge" or w == "lanyard":
            chest = chest or ("lanyard" if w == "lanyard" else "badge")
            continue
        if w == "stethoscope":
            chest = "stethoscope"
            continue
        if w == "lab_coat":
            got.setdefault("layer", {"kind": "lab_coat", "color": "#F4F4F1", "exact": False})
            continue
        if w == "hard_hat":
            c = _colour_at(words, i, COLOURS) or ("#E9C74A", False)
            got.setdefault("headwear", {"kind": "hard_hat", "color": c[0], "exact": c[1]})
            continue
        if w in PROP_WORDS:
            kind = PROP_WORDS[w]
            if prop is None:
                c = _colour_at(words, i, COLOURS) or _colour_after(words, i, COLOURS)
                prop = {"kind": kind, "color": c[0] if c else None, "exact": bool(c and c[1])}
            elif prop["kind"] != kind and kind not in unshown:
                unshown.append(f"a second prop ({w}): a figure holds one")
            continue
        # hair words
        if w in ("bald", "balding", "hairless"):
            hair_style = "bald"
        elif w in ("buzz",):
            hair_style = "buzz"
        elif w in ("afro",):
            hair_style = "afro"
        elif w in ("braids", "braid", "braided", "plaits", "pigtails"):
            hair_style = "braids"
        elif w == "ponytail":
            hair_style = "ponytail"
        elif w in ("bun", "chignon"):
            hair_style = "bun"
        elif w == "bob":
            hair_style = "bob"
        elif w in ("curly", "curls", "frizzy", "wavy") and _near_hair(words, i):
            hair_style = hair_style or "curly"
        elif w in ("long", "shoulder-length", "flowing") and _near_hair(words, i):
            hair_style = hair_style or "long"
        elif w in ("short", "cropped", "pixie", "neat", "slicked", "spiky", "messy", "tousled") and _near_hair(words, i):
            hair_style = hair_style or "short"
        if w.endswith("-haired") or w == "hair":
            c = _colour_at(words, i, HAIR_COLOURS) if w == "hair" else None
            if w.endswith("-haired"):
                base = w[: -len("-haired")].split("-")[-1]
                if base in HAIR_COLOURS:
                    c = (HAIR_COLOURS[base], False)
                elif base in ("long", "short", "curly"):
                    hair_style = hair_style or {"long": "long", "short": "short", "curly": "curly"}[base]
            if c is None and w == "hair":
                c = _colour_after(words, i, HAIR_COLOURS)
            if c:
                hair_colour = c[0]
            continue
        if w in ("blonde", "blond", "ginger", "redhead", "brunette", "auburn", "platinum") and hair_colour is None:
            hair_colour = HAIR_COLOURS[w]
        if w == "salt":
            hair_colour = HAIR_COLOURS["salt"]
        if w.endswith("-skinned") or w == "skin":
            base = w[: -len("-skinned")].split("-")[-1] if w.endswith("-skinned") else None
            tone = SKIN.get(base) if base else None
            if tone is None and w == "skin":
                for j in range(i - 1, max(-1, i - 4), -1):
                    if words[j] in SKIN:
                        tone = SKIN[words[j]]
                        break
            if tone:
                got["skin"] = {"color": tone}
            continue
        if w in GARMENTS:
            slot, kind = GARMENTS[w]
            if slot in ("hair", "skin"):
                continue
            c = _colour_at(words, i, COLOURS) or _colour_after(words, i, COLOURS)
            if w == "suit":
                for s, k in (("layer", "blazer"), ("bottom", "trousers")):
                    if s not in got:
                        got[s] = {"kind": k, "color": c[0] if c else None, "exact": bool(c and c[1])}
                continue
            if w in ("khakis",) and not c:
                c = (COLOURS["khaki"], False)
            if w in ("jeans", "denims") and not c:
                c = (COLOURS["denim"], True)          # jeans are denim blue whatever the palette
            if slot == "headwear" and w == "cowboy":
                kind = "hat"
            if slot in got and got[slot].get("kind") not in (None, kind) and slot in ("top", "layer", "bottom"):
                unshown.append(f"a second {slot.replace('layer', 'jacket or coat')} ({w})")
                continue
            if slot in got and slot not in ("top", "layer", "bottom", "headwear"):
                continue
            got.setdefault(slot, {"kind": kind, "color": c[0] if c else None, "exact": bool(c and c[1])})
            if got[slot]["color"] is None and c:
                got[slot]["color"], got[slot]["exact"] = c[0], c[1]
            continue
        if w in UNSHOWN_WORDS:
            if w not in unshown:
                unshown.append(w)
    if "hi-vis" in words and "layer" not in got:
        got["layer"] = {"kind": "vest", "color": COLOURS["hi-vis"], "exact": False}

    # defaults: what the Look did not say, worked out from the key, so it never changes
    if age == "child":
        build = "slim" if build == "broad" else build
    pick = lambda what, opts: opts[_seeded(key, what, len(opts))]  # noqa: E731
    garments = palette or list(DEFAULT_GARMENTS)
    mids = [c for c in garments if 0.08 < _lum(c) < 0.75] or garments

    def colour_for(slot, entry, opts):
        if entry and entry.get("color"):
            return in_style(entry["color"], palette, entry.get("exact"))
        return pick(slot, opts).upper()

    top = got.get("top") or {"kind": "dress" if gender == "female" and _seeded(key, "dress", 4) == 0 and "bottom" not in got
                              and age != "elder" else pick("topkind", ["tshirt", "shirt", "sweater", "shirt", "hoodie" if age in ("teen", "child") else "shirt"])}
    if top.get("kind") == "dress" and got.get("bottom") and got["bottom"]["kind"] in ("trousers", "jeans", "shorts", "skirt"):
        top = {**top, "kind": "shirt"}
    top_colour = colour_for("top", top, mids)
    layer = got.get("layer")
    layer_colour = colour_for("layer", layer, [c for c in mids if c != top_colour] or mids) if layer else None
    if top["kind"] == "dress":
        bottom = {"kind": "none", "color": None}
        bottom_colour = None
    else:
        bottom = got.get("bottom") or {"kind": pick("bottomkind", ["trousers", "jeans", "trousers"]) if gender != "female"
                                       else pick("bottomkind", ["trousers", "jeans", "skirt"])}
        darks = [c for c in palette if _lum(c) < 0.35] or list(DEFAULT_BOTTOMS)
        bottom_colour = colour_for("bottom", bottom, darks) if bottom["kind"] != "jeans" or bottom.get("color") else COLOURS["denim"]
        if bottom_colour == top_colour and not (bottom.get("color")):
            bottom_colour = _tone(top_colour, 0.7)
    if layer and layer["kind"] == "overalls":
        bottom = {"kind": "trousers"}
        bottom_colour = layer_colour
    if top["kind"] == "scrubs" and not got.get("bottom"):
        bottom, bottom_colour = {"kind": "trousers"}, top_colour      # scrubs come as a set
    dressed_up = got.get("tie") or (layer and layer["kind"] == "blazer")
    if dressed_up and not got.get("top"):
        lights = [c for c in palette if _lum(c) > 0.8]
        top, top_colour = {"kind": "shirt"}, (lights[0] if lights else "#F2F0EA")

    skin = (got.get("skin") or {}).get("color") or pick("skin", list(SKIN_DEFAULTS))
    if hair_style is None:
        if age == "elder" and gender == "male":
            hair_style = pick("hair", ["short", "bald", "short"])
        elif gender == "female":
            hair_style = pick("hair", ["long", "bob", "bun", "ponytail", "long", "curly"] if age not in ("elder", "older")
                              else ["bob", "bun", "short", "curly"])
        elif gender == "male":
            hair_style = pick("hair", ["short", "short", "curly", "buzz"])
        else:
            hair_style = pick("hair", ["short", "bob", "curly", "short"])
    if hair_colour is None:
        if age == "elder":
            hair_colour = pick("haircolour", [HAIR_COLOURS["white"], HAIR_COLOURS["grey"], HAIR_COLOURS["silver"]])
        elif age == "older":
            hair_colour = pick("haircolour", [HAIR_COLOURS["grey"], HAIR_COLOURS["salt"], HAIR_COLOURS["brown"]])
        else:
            hair_colour = pick("haircolour", [HAIR_COLOURS["black"], HAIR_COLOURS["brown"], HAIR_COLOURS["dark"],
                                              HAIR_COLOURS["chestnut"], HAIR_COLOURS["blonde"]])
    if facial and (gender == "female" or age in ("child",)):
        facial = None if age == "child" else facial
    headwear = got.get("headwear")
    hw = None
    if headwear:
        hw = {"kind": headwear["kind"], "color": colour_for("headwear", headwear, mids)}
    if hw and hw["kind"] in ("headscarf",) and hair_style in ("afro", "bun", "ponytail", "braids", "long"):
        hair_style = "short"      # the scarf covers it
    shoes = (got.get("shoes") or {}).get("color")
    shoes = in_style(shoes, palette, (got.get("shoes") or {}).get("exact")) if shoes else pick("shoes", ["#2A2522", "#3A3C42", "#5A3D2B", "#1F1F24"])
    tie = got.get("tie")
    tie_colour = colour_for("tie", tie, [c for c in mids if c not in (top_colour, layer_colour)] or mids) if tie else None
    if tie and top["kind"] in ("tshirt", "hoodie", "dress", "sweater"):
        top = {**top, "kind": "shirt"}
    scarf = got.get("scarf")
    scarf_colour = colour_for("scarf", scarf, mids) if scarf else None
    if prop is not None:
        default_prop = {"clipboard": "#B8875A", "phone": "#2A2D34", "mug": "#F2F0EA", "laptop": "#9AA0A8", "briefcase": "#5A3D2B",
                        "book": "#8C3B3B", "tablet": "#2A2D34", "wrench": "#9AA0A8", "pen": "#26344F", "bag": "#6E4B33",
                        "cane": "#5A3D2B", "folder": "#D9B26A", "flashlight": "#3A3C42", "umbrella": "#26344F",
                        "microphone": "#3A3C42", "magnifier": "#C9A13E", "camera": "#2A2D34", "calculator": "#5A6472"}[prop["kind"]]
        prop = {"kind": prop["kind"], "color": in_style(prop["color"], palette, prop["exact"]) if prop["color"] else default_prop}
    if prop and prop["kind"] == "cane" and age in ("child", "teen"):
        unshown.append("a cane on a child")
        prop = None

    return {
        "schema": SCHEMA, "key": key, "name": str(member.get("name") or key).strip()[:60], "role": role[:60] or None,
        "seed": seed, "gender": gender, "age": age, "build": build, "skin": skin.upper(),
        "hair": {"style": hair_style, "color": hair_colour.upper()},
        "facial_hair": facial, "glasses": glasses, "headwear": hw,
        "top": {"kind": top["kind"], "color": top_colour},
        "layer": {"kind": layer["kind"], "color": layer_colour} if layer else None,
        "bottom": {"kind": bottom["kind"], "color": bottom_colour},
        "shoes": shoes.upper(), "tie": tie_colour, "scarf": scarf_colour, "chest": chest,
        "prop": prop,
        "style": {"outline": style.get("outline"), "line": style.get("line", 6), "shade": bool(style.get("shade")),
                  "ink": style.get("ink") or "#1E1E24"},
        "poses": [p for p in POSES if not (p == "cross_arms" and prop)],
        "actions": [a for a in ACTIONS if not (a == "cross_arms" and prop)],
        "from": {"look": look[:600], "role": role[:60] or None, "age": age_text[:40] or None},
        "unshown": unshown[:20],
    }


def _near_hair(words, i):
    return any(w in ("hair", "haired", "locks", "curls") or w.endswith("-haired") for w in words[i + 1:i + 4]) \
        or (i + 1 < len(words) and words[i + 1].endswith("-haired"))


# ───────────────────────────────────────────────────────── checking a spec (a characters.json read again)

def _hex_ok(v, nullable=False):
    return (v is None and nullable) or (isinstance(v, str) and bool(HEX.match(v)))


def check_figure(f):
    """A figure spec (as figure_spec wrote it) -> its problems; empty = usable."""
    p = []
    if not isinstance(f, dict):
        return ["a figure must be an object"]
    if f.get("schema") != SCHEMA:
        p.append(f"schema must be {SCHEMA}")
    if not isinstance(f.get("key"), str) or not GUIDE_KEY.match(f["key"]):
        p.append("key: a Guide cast key (a-z 0-9 _)")
    if not isinstance(f.get("name"), str) or not 1 <= len(f["name"]) <= 60:
        p.append("name: 1-60 characters")
    if not isinstance(f.get("seed"), int) or isinstance(f.get("seed"), bool):
        p.append("seed: a whole number")
    for k, opts in (("gender", GENDERS), ("age", AGES), ("build", BUILDS)):
        if f.get(k) not in opts:
            p.append(f"{k}: one of {', '.join(opts)}")
    if not _hex_ok(f.get("skin")):
        p.append("skin: #RRGGBB")
    h = f.get("hair")
    if not isinstance(h, dict) or h.get("style") not in HAIR_STYLES or not _hex_ok(h.get("color")):
        p.append(f"hair: {{style: {'|'.join(HAIR_STYLES)}, color}}")
    if f.get("facial_hair") not in (None,) + FACIAL_HAIR:
        p.append(f"facial_hair: null or {', '.join(FACIAL_HAIR)}")
    if not isinstance(f.get("glasses"), bool):
        p.append("glasses: true or false")
    for k, opts in (("headwear", HEADWEAR), ("layer", LAYERS), ("prop", PROPS)):
        v = f.get(k)
        if v is not None and (not isinstance(v, dict) or v.get("kind") not in opts or not _hex_ok(v.get("color"))):
            p.append(f"{k}: null or {{kind: {'|'.join(opts)}, color}}")
    t = f.get("top")
    if not isinstance(t, dict) or t.get("kind") not in TOPS or not _hex_ok(t.get("color")):
        p.append(f"top: {{kind: {'|'.join(TOPS)}, color}}")
    b = f.get("bottom")
    if not isinstance(b, dict) or b.get("kind") not in BOTTOMS or not _hex_ok(b.get("color"), nullable=b.get("kind") == "none" if isinstance(b, dict) else False):
        p.append(f"bottom: {{kind: {'|'.join(BOTTOMS)}, color}}")
    for k in ("shoes",):
        if not _hex_ok(f.get(k)):
            p.append(f"{k}: #RRGGBB")
    for k in ("tie", "scarf"):
        if not _hex_ok(f.get(k), nullable=True):
            p.append(f"{k}: null or #RRGGBB")
    if f.get("chest") not in (None,) + CHEST:
        p.append(f"chest: null or {', '.join(CHEST)}")
    s = f.get("style")
    if not isinstance(s, dict) or not _hex_ok(s.get("outline"), nullable=True) or not _hex_ok(s.get("ink")) \
            or not isinstance(s.get("line"), (int, float)) or not 0 <= s["line"] <= 16 or not isinstance(s.get("shade"), bool):
        p.append("style: {outline: #RRGGBB|null, line: 0-16, shade, ink}")
    for k, opts in (("poses", POSES), ("actions", ACTIONS)):
        v = f.get(k)
        if not isinstance(v, list) or not v or any(x not in opts for x in v):
            p.append(f"{k}: a list from {', '.join(opts)}")
    if f.get("prop") and "cross_arms" in (f.get("poses") or []):
        p.append("poses: no cross_arms while it holds a prop")
    return p


# ───────────────────────────────────────────────────────── the Guide's cast -> figures

def _n(s):
    return re.sub(r"[^a-z0-9]+", " ", str(s or "").lower()).strip()


def figures_for(snap, rigs=None):
    """A Guide snapshot (its `cast` and style) and the channel's Characters (rigs) ->
    {"figures": [spec, …], "skipped": [{key, name, why: "character" | "voice_only", character?}]}.
    A cast member whose key or name is a Character's key or name is that Character (rigs win)."""
    rigs = rigs or []
    rig_by = {}
    for c in rigs:
        for n in (c.get("key"), c.get("name")):
            if n:
                rig_by.setdefault(_n(n), c.get("key"))
    style = guide_style(snap)
    out, skipped, seen = [], [], set()
    for m in (snap or {}).get("cast") or []:
        if not isinstance(m, dict) or not m.get("key"):
            continue
        key = str(m["key"])
        if key in seen:
            continue
        seen.add(key)
        rig = rig_by.get(_n(key)) or rig_by.get(_n(m.get("name")))
        if rig:
            skipped.append({"key": key, "name": m.get("name") or key, "why": "character", "character": rig})
            continue
        spec = figure_spec(m, style)
        if spec is None:
            skipped.append({"key": key, "name": m.get("name") or key, "why": "voice_only"})
            continue
        out.append(spec)
    return {"figures": out, "skipped": skipped, "style": style}


def _load(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError) as e:
        raise FigureError(f"{path}: {e}")


def snapshot_from(doc):
    """A sample's claim, get_episode (Reference mode) or guide_snapshot -> the snapshot; a standard
    video (no Guide) -> None (no figures: its people are the channel's Characters, silhouettes or off screen)."""
    import reference
    try:
        return reference.snapshot_of(doc)
    except reference.NotReference:
        return None


def main(argv):
    ap = argparse.ArgumentParser(prog="look_figures.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("figures"); f.add_argument("guide"); f.add_argument("--cast"); f.add_argument("--out")
    s = sub.add_parser("spec"); s.add_argument("look"); s.add_argument("--role"); s.add_argument("--age")
    s.add_argument("--key", default="someone"); s.add_argument("--name")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "spec":
            spec = figure_spec({"key": a.key, "name": a.name or a.key, "look": a.look, "role": a.role, "age": a.age})
            print(json.dumps(spec, indent=1) if spec else '{"voice_only": true}')
            return 0
        snap = snapshot_from(_load(a.guide))
        rigs = (_load(a.cast) or {}).get("characters", []) if a.cast else []
        rep = figures_for(snap, rigs) if snap else {"figures": [], "skipped": [], "style": None,
                                                    "note": "a standard video: no Guide cast, so no figures"}
        text = json.dumps(rep, indent=1)
        if a.out:
            with open(a.out, "w", encoding="utf-8") as fh:
                fh.write(text + "\n")
        print(text)
        return 0
    except FigureError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
    sys.exit(main(sys.argv[1:]))
