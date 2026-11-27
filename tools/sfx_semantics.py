#!/usr/bin/env python3
"""What a sound cue IS (object + action + where), for every channel (hub batch 3, phase 1).

    python3 tools/sfx_semantics.py sig "the phone rings on the desk"          # -> objects, actions, bed?, outdoor?
    python3 tools/sfx_semantics.py match "phone rings" "two glasses clinking"  # -> ok false + why
    python3 tools/sfx_semantics.py prompt work/sfx/cue.json [--feel "…"]        # the rich ElevenLabs prompt
    python3 tools/sfx_semantics.py plan work/plan/save.json [--script work/script.md] [--write]
        # the planner's sound pass: an ambience bed for every scene whose words name weather or a place,
        # a tick for every visible clock, a ring for every phone, a flutter for every flying insect;
        # --write adds the missing cues to the plan (scenes[].sfx[]), else it only lists them.

Why: QC of DIT "The Case of the Lost Hour" V1 found a coffee spill that
sounded like a train, a phone ring like two glasses clinking, wrong
envelope / door / light sounds. The old order reused a stored sound when its
TYPE matched ("soft accent", "soft chime"), so any cue without a known type
got whatever sound had that type. Now a stored sound is reused ONLY when what
it is matches the cue: the same object and the same action
(`matches`), and the bed / one-shot and indoor / outdoor sides agree.
Anything else is made new with a rich prompt (`prompt`): object, action,
material, room or space, distance, intensity, then "realistic recorded
foley, natural, soft, no music".

Beds (`is_bed`): rain, wind, room tone, a street, a café, a ticking clock,
a fluorescent hum … play for the whole scene as a crossfaded loop
(tools/mixdown.py process --kind ambience, ElevenLabs `loop: true`), quieter
than one-shots. Weather beds are "distant, muffled, soft, behind a window"
unless the scene is outside in it (`outdoor`).
"""
import argparse
import json
import os
import re
import sys

# ---------------------------------------------------------------- vocabulary
# canonical -> words (singular stems; plural "s" is stripped before lookup). Order matters only for the
# "primary" object: the first one named in the cue's own words.

OBJECTS = {
    "phone": "phone telephone cellphone smartphone landline receiver handset payphone",
    "door": "door doorway doorknob doorhandle",
    "envelope": "envelope",
    "paper": "paper page sheet letter document receipt newspaper notebook map card ticket folder dossier file",
    "liquid": "coffee tea water liquid drink juice wine milk soup",
    "cup": "cup mug saucer teacup",
    "glass": "glass glasses bottle tumbler jar",
    "rain": "rain rainfall downpour drizzle raindrop storm rainstorm shower",
    "thunder": "thunder thunderclap lightning",
    "wind": "wind breeze gust gale",
    "clock": "clock grandfather timepiece",
    "watch": "watch pocketwatch stopwatch wristwatch",
    "insect": "moth insect bug bee wasp mosquito butterfly beetle housefly cricket cicada",
    "light": "light lamp bulb lightbulb neon fluorescent lantern torch flashlight chandelier",
    "switch": "switch lightswitch",
    "footsteps": "footstep step shoe heel boot sneaker",
    "keys": "keys keyring keychain",
    "lock": "lock padlock deadbolt latch",
    "box": "box crate carton package parcel case briefcase suitcase",
    "drawer": "drawer cabinet filing",
    "table": "table desk counter",
    "chair": "chair stool armchair sofa bench",
    "typewriter": "typewriter",
    "keyboard": "keyboard computer laptop mouse",
    "car": "car engine motor taxi van truck",
    "train": "train subway tram railway locomotive",
    "traffic": "traffic",
    "bell": "bell doorbell",
    "fire": "fire fireplace flame campfire match",
    "crowd": "crowd people chatter audience",
    "birds": "bird birdsong pigeon crow seagull",
    "water_body": "ocean sea wave waves river stream lake harbor harbour",
    "room": "roomtone room office study apartment hallway corridor library kitchen bedroom",
    "street": "street city sidewalk alley road town",
    "cafe": "cafe café diner restaurant bar pub",
    "night": "night nighttime",
    "forest": "forest woods jungle park garden",
    "pen": "pen pencil",
    "camera": "camera shutter polaroid",
    "coin": "coin penny cent nickel dime quarter",
    "cash_register": "register till",
    "gun": "gun pistol revolver",
    "book": "book",
    "bag": "bag backpack purse handbag",
    "window": "window windowpane shutters blind blinds curtain",
    "fan": "fan ventilator",
    "radio": "radio static",
    "tv": "tv television",
    "whoosh": "whoosh woosh swoosh swish swoop",
    "riser": "riser uplifter crescendo",
    "swell": "swell shimmer sparkle",
    "chime": "chime ding",
}

ACTIONS = {
    "ring": "ring ringing rings rang buzz-ring",
    "dial": "dial dialing dialling dialtone",
    "hang_up": "hangup hang",
    "open": "open opens opening opened unlatch",
    "close": "close closes closing closed shut shuts shutting",
    "slam": "slam slams slammed",
    "creak": "creak creaks creaking squeak squeaks",
    "knock": "knock knocks knocking rap",
    "spill": "spill spills spilled spilling spilt tip tips tipped topple knock-over",
    "pour": "pour pours pouring",
    "splash": "splash splashes splashing",
    "drip": "drip drips dripping",
    "drop": "drop drops dropped dropping fall falls falling fell tumble",
    "land": "land lands landing thud thump",
    "tick": "tick ticks ticking tock",
    "flutter": "flutter flutters fluttering flap flaps flapping",
    "fly": "fly flies flying buzz buzzing hover hovering",
    "hum": "hum hums humming drone droning",
    "click": "click clicks clicking",
    "switch_on": "flick flicks flicked on turn-on switch-on",
    "switch_off": "turn-off switch-off",
    "flicker": "flicker flickers flickering",
    "tear": "tear tears tearing rip rips ripping torn",
    "rustle": "rustle rustles rustling shuffle shuffling",
    "fold": "fold folds folding unfold unfolds",
    "slide": "slide slides sliding slid",
    "step": "walk walks walking step steps stepping",
    "run": "run runs running",
    "set_down": "put puts placed place places set sets down",
    "pick_up": "pick picks picked lift lifts lifted take takes took grab grabs grabbed",
    "type": "type types typing",
    "write": "write writes writing scribble scribbles sign signs",
    "crackle": "crackle crackles crackling",
    "jingle": "jingle jingles jingling jangle",
    "honk": "honk honks honking horn",
    "pass": "pass passes passing passby",
    "fall_rain": "pour pouring patter pattering",
    "blow": "blow blows blowing howl howls howling",
    "chatter": "chatter murmur murmurs talk talking",
    "snap": "snap snaps snapping",
    "wind_up": "wind winds winding",
    "lock": "lock locks locked unlock unlocks",
    "hit": "hit hits impact strike strikes smack",
}

BED_OBJECTS = {"rain", "wind", "room", "street", "cafe", "night", "forest", "water_body", "crowd", "traffic", "birds",
               "fire", "fan", "radio"}
BED_WORDS = re.compile(r"\b(ambien[ct]e|ambient|atmos(phere)?|room ?tone|bed|background|loop(ing)?|steady|constant|"
                       r"throughout|all scene|whole scene|outside the window|behind the window)\b", re.I)
OUTDOOR = re.compile(r"\b(outside|outdoors?|in the rain|on the street|street level|exterior|ext\.|open air|"
                     r"under the sky|in the storm|on the sidewalk|in the alley|in the park|in the forest)\b", re.I)
INDOOR_HINT = re.compile(r"\b(inside|indoors?|interior|int\.|behind (a|the) window|through (a|the) window|office|room|"
                         r"study|apartment|hallway|kitchen|bedroom|library|diner|cafe|café)\b", re.I)
BEHIND_WINDOW = re.compile(r"\b(outside|beyond|behind|through|against|on) (the|a) (window|glass|windowpane|pane)\b|\bwindow\b.{0,20}\b(muffled|behind)\b", re.I)


def outdoor_words(text):
    """Outside in it (rain on the street) — but "rain outside the window" is heard from inside."""
    low = (text or "").lower()
    return bool(OUTDOOR.search(BEHIND_WINDOW.sub(" ", low)))


# a ticking clock, a humming light: steady sounds that run as a loop while they are on screen
LOOP_PAIRS = {("clock", "tick"), ("watch", "tick"), ("light", "hum"), ("fan", "hum"), ("insect", "fly"),
              ("insect", "flutter"), ("rain", None), ("fire", "crackle")}
ABSTRACT = {"whoosh", "riser", "swell", "chime"}
# actions that change what the sound IS (a phone that rings is not a phone hung up); a sound must share one of
# these with the cue. Motion words ("flies", "slides", "lands") only describe the moment: an object match does.
DEFINING = {"ring", "dial", "hang_up", "open", "close", "slam", "knock", "spill", "pour", "tear", "switch_on",
            "switch_off", "set_down", "pick_up", "drop", "type", "write", "flicker", "splash", "crackle", "honk",
            "tick", "flutter", "jingle", "creak", "lock", "wind_up"}
CONFLICTS = [{"open", "close"}, {"open", "slam"}, {"ring", "dial"}, {"ring", "hang_up"}, {"switch_on", "switch_off"},
             {"pick_up", "set_down"}, {"pick_up", "drop"}, {"spill", "set_down"}]

_STOP = {"a", "an", "the", "of", "on", "in", "into", "for", "with", "and", "to", "at", "by", "from", "her", "his",
         "their", "its", "it", "is", "are", "be", "as", "sound", "sfx", "effect", "soft", "light", "small", "big",
         "very", "one", "two", "then", "while", "who", "that", "this", "up", "out"}


def _stem(w):
    w = w.lower()
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 4 and w.endswith("es") and w[:-2].endswith(("sh", "ch", "x", "ss")):
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def _index(table):
    out = {}
    for canon, words in table.items():
        for w in words.split():
            out.setdefault(w.lower(), canon)
            out.setdefault(_stem(w), canon)
    return out


_OBJ = _index(OBJECTS)
_ACT = _index(ACTIONS)


def _tokens(text):
    t = (text or "").lower().replace("light switch", "lightswitch").replace("pocket watch", "pocketwatch") \
        .replace("door handle", "doorhandle").replace("dial tone", "dialtone").replace("room tone", "roomtone") \
        .replace("pick up", "pick").replace("hang up", "hangup").replace("put down", "put") \
        .replace("set down", "set").replace("turns on", "turn-on").replace("switches on", "switch-on") \
        .replace("turned on", "turn-on").replace("knocks over", "knock-over").replace("knocked over", "knock-over")
    return re.findall(r"[a-z][a-z\-']*", t)


def signature(text):
    """-> {"objects": [canon…] (in the order named), "actions": [...], "words": set, "bed": bool, "outdoor": bool}."""
    objs, acts, words = [], [], set()
    toks = _tokens(text)
    for i, w in enumerate(toks):
        s = _stem(w)
        if s in _STOP or w in _STOP:
            # "light" is a stop word as an adjective ("light paper rustle") but an object before switch/bulb or
            # as a lamp: keep it when a light word follows or it is the last word
            if s == "light" and (i + 1 == len(toks) or _stem(toks[i + 1]) in ("switch", "bulb", "flicker", "hum")):
                objs.append("light")
            continue
        words.add(s)
        o = _OBJ.get(w) or _OBJ.get(s)
        a = _ACT.get(w) or _ACT.get(s)
        # "watch" as a verb ("she watches") is rare in sound cues; "fly" is an action, never the insect
        if o and o not in objs:
            objs.append(o)
        if a and a not in acts:
            acts.append(a)
    if objs and objs[0] in ("rain", "thunder", "wind"):       # rain "falls", wind "blows": that is the rain itself
        acts = [a for a in acts if a not in ("fall_rain", "drop", "blow", "pour")]
    low = (text or "").lower()
    bed = bool(BED_WORDS.search(low)) or (bool(objs) and objs[0] in BED_OBJECTS and not set(acts) - {"fall_rain", "blow", "chatter", "crackle", "hum"})
    return {"objects": objs, "actions": acts, "words": words, "bed": bed, "outdoor": outdoor_words(low)}


def _conflict(a1, a2):
    return any(len(pair & set(a1)) == 1 and len(pair & set(a2)) == 1 and (pair & set(a1)) != (pair & set(a2))
               for pair in CONFLICTS)


def matches(cue_text, sound_text, cue_bed=None, sound_bed=None):
    """Is the stored sound (its name, description, prompt, tags) the same thing as the cue?
    -> (ok, why). Never by type alone:
      - the cue names an object  -> the sound names the SAME primary object, and when the cue names an
                                    action, the sound has that action (no conflicting one: open vs close,
                                    ring vs dial);
      - only an action (whoosh)  -> the same action / abstract word;
      - neither                  -> their own words overlap (Jaccard ≥ 0.5);
      - a bed never stands in for a one-shot (or back), an outdoor rain never for a muffled one."""
    c, s = signature(cue_text), signature(sound_text)
    cb = c["bed"] if cue_bed is None else bool(cue_bed)
    sb = s["bed"] if sound_bed is None else bool(sound_bed)
    if cb != sb:
        return False, "a bed and a one-shot are different sounds"
    if cb and c["outdoor"] != s["outdoor"] and (set(c["objects"]) & {"rain", "wind", "thunder"}):
        return False, "outside in the weather and behind a window sound different"
    if c["objects"]:
        prim = c["objects"][0]
        if prim not in s["objects"]:
            return False, f'the sound is not a {prim.replace("_", " ")} ({", ".join(s["objects"]) or "no object named"})'
        if c["actions"]:
            if _conflict(c["actions"], s["actions"]):
                return False, f'a different action ({", ".join(s["actions"])} vs {", ".join(c["actions"])})'
            need = set(c["actions"]) & DEFINING
            if need and not need & set(s["actions"]):
                return False, f'not the same action ({", ".join(sorted(need))} wanted; the sound: {", ".join(s["actions"]) or "none named"})'
        return True, f"same {prim.replace('_', ' ')}" + (f" and {c['actions'][0].replace('_', ' ')}" if c["actions"] else "")
    if c["actions"]:
        if set(c["actions"]) & set(s["actions"]) and not _conflict(c["actions"], s["actions"]):
            return True, f"same {c['actions'][0]}"
        return False, "not the same action"
    if not c["words"] or not s["words"]:
        return False, "nothing to compare"
    j = len(c["words"] & s["words"]) / len(c["words"] | s["words"])
    return (j >= 0.5), f"word overlap {j:.2f}"


def cue_text(cue):
    """The words that say what a cue is: its name, query, description and on-screen action."""
    return " ".join(str(cue.get(k) or "") for k in ("object", "action", "name", "query", "cue", "description"))


def sound_text(sound):
    """The words that say what a stored sound is (search_sounds result, a need's sound, a made sound)."""
    tags = sound.get("tags") or []
    extra = sound.get("extra") or {}
    return " ".join(str(x or "") for x in (sound.get("name"), sound.get("to_add_name"), sound.get("description"),
                                           sound.get("prompt") or extra.get("prompt"), " ".join(map(str, tags))))


def is_bed(cue):
    """An ambience bed or a steady loop (rain, room tone, a ticking clock): plays for the whole scene."""
    if cue.get("kind") in ("ambience", "bed", "loop") or cue.get("loop") is True or cue.get("category") == "ambience" \
            or cue.get("type") == "ambience":
        return True
    if cue.get("kind") in ("oneshot", "one_shot", "hit", "whoosh", "riser"):
        return False
    sig = signature(cue_text(cue))
    if sig["bed"]:
        return True
    o = sig["objects"][0] if sig["objects"] else None
    a = sig["actions"][0] if sig["actions"] else None
    return (o, a) in LOOP_PAIRS or (o, None) in LOOP_PAIRS and a is None


def is_outdoor(cue):
    if isinstance(cue.get("outdoor"), bool):
        return cue["outdoor"]
    return signature(" ".join(str(cue.get(k) or "") for k in ("cue", "description", "space", "set"))).get("outdoor", False)


def key(cue):
    """One sound per distinct thing in a video: primary object + action + bed/outdoor (never only the type)."""
    sig = signature(cue_text(cue))
    if sig["objects"] or sig["actions"]:
        return "|".join([",".join(sig["objects"][:1]), ",".join(sorted(sig["actions"][:2])),
                         "bed" if is_bed(cue) else "one", "out" if is_outdoor(cue) else "in"])
    return "words|" + " ".join(sorted(sig["words"]))[:120]


def name_for(cue):
    """A sound-type name (2–5 words, lower case) from what the cue is: "telephone ring", "coffee spill",
    "rain behind window"; None when the cue names nothing we know."""
    sig = signature(cue_text(cue))
    if not sig["objects"] and not sig["actions"]:
        return None
    o = sig["objects"][0] if sig["objects"] else None
    a = sig["actions"][0] if sig["actions"] else None
    noun = {"phone": "telephone", "liquid": "coffee" if "coffee" in sig["words"] else "liquid", "water_body": "waves",
            "room": "room tone", "insect": "moth" if "moth" in sig["words"] else "insect", "footsteps": "footsteps",
            "cash_register": "cash register", "switch": "light switch"}.get(o, (o or "").replace("_", " "))
    verb = {"ring": "ring", "dial": "dial tone", "open": "open", "close": "close", "spill": "spill",
            "tick": "ticking", "flutter": "flutter", "fly": "flying", "switch_on": "click on", "set_down": "set down",
            "pick_up": "pick up", "tear": "tear", "step": "", "drop": "drop", "knock": "knock", "hum": "hum",
            "creak": "creak", "slam": "slam", "rustle": "rustle", "pour": "pour", "flicker": "flicker",
            "fall_rain": "", "blow": "", "chatter": ""}.get(a, (a or "").replace("_", " "))
    if not verb and len(sig["objects"]) > 1 and sig["objects"][1] in ABSTRACT:
        verb = sig["objects"][1]                       # "soft paper whoosh" -> "paper whoosh"
    parts = [p for p in (noun, verb) if p]
    if is_bed(cue) and o in ("rain", "wind", "thunder"):
        parts.append("outside" if is_outdoor(cue) else "behind window")
    elif is_bed(cue) and o in BED_OBJECTS and "ambience" not in parts and o not in ("room",):
        parts.append("ambience")
    words = " ".join(parts).split()
    if len(words) < 2:
        words.append("sound" if not is_bed(cue) else "ambience")
    return " ".join(words[:5])


# ---------------------------------------------------------------- the prompt

# (object, action) -> a realistic description of the recorded event. None = any action.
FOLEY = {
    ("phone", "ring"): "a real landline telephone ringing: the classic electromechanical bell ring, two full rings "
                       "with the natural pause between them",
    ("phone", "dial"): "a real telephone: the handset lifted off its cradle, a steady dial tone, then the number "
                       "dialled",
    ("phone", "hang_up"): "a telephone handset put back on its cradle with a soft plastic clunk",
    ("phone", "pick_up"): "a telephone handset lifted off its cradle, a soft plastic click",
    ("phone", None): "a real telephone handset being handled",
    ("liquid", "spill"): "hot coffee spilling from a tipped ceramic mug onto a wooden table: a short liquid splash, "
                         "then a few drips running off the edge",
    ("liquid", "pour"): "coffee poured from a pot into a ceramic mug",
    ("cup", "set_down"): "a ceramic mug set down gently on a wooden table",
    ("cup", "drop"): "a ceramic mug knocked over on a wooden table, a dull clatter",
    ("envelope", "open"): "a paper envelope torn open by hand along the flap, then the contents slid out",
    ("envelope", "tear"): "a paper envelope torn open by hand",
    ("envelope", None): "a paper envelope handled, soft paper sounds",
    ("door", "open"): "an old interior wooden door: the handle turns, the latch clicks, the door swings open with a "
                      "soft creak",
    ("door", "close"): "an interior wooden door pushed shut: a soft thud and the latch clicking",
    ("door", "slam"): "a wooden door slammed shut, a heavy thud with a short rattle",
    ("door", "knock"): "knuckles knocking three times on a solid wooden door",
    ("door", "creak"): "a wooden door slowly creaking on old hinges",
    ("switch", None): "a wall light switch flicked: one small plastic click",
    ("light", "switch_on"): "a wall light switch flicked on: one small plastic click, then the faint hum of a lamp",
    ("light", "switch_off"): "a wall light switch flicked off: one small plastic click",
    ("light", "flicker"): "an old fluorescent tube flickering on: soft electric ticks and a low buzz",
    ("light", "hum"): "the steady low electrical hum of an old desk lamp",
    ("clock", "tick"): "a mechanical wall clock ticking steadily, one soft tick per second, wood case",
    ("clock", None): "a mechanical wall clock ticking steadily, one soft tick per second",
    ("watch", "tick"): "a brass pocket watch ticking softly and quickly, very close",
    ("watch", None): "a brass pocket watch ticking softly, very close",
    ("insect", "flutter"): "a small moth fluttering its papery wings close by, soft dry flutter that passes",
    ("insect", "fly"): "a small moth flying around a lamp: soft papery wing flutter, faint taps against glass",
    ("insect", None): "a small moth fluttering its wings close by",
    ("footsteps", None): "footsteps on an old wooden floor at a steady walking pace, leather shoes",
    ("keys", None): "a small ring of metal keys jingling in a hand",
    ("lock", None): "a key turning in an old door lock, a solid metal clack",
    ("paper", "rustle"): "a few sheets of paper rustling in hands",
    ("paper", "slide"): "a sheet of paper slid across a wooden desk",
    ("paper", "fold"): "a letter unfolded by hand, crisp paper",
    ("paper", None): "paper handled close, crisp and light",
    ("box", "set_down"): "a cardboard box set down on a wooden floor, a soft hollow thud",
    ("box", "pick_up"): "a cardboard box lifted, its contents shifting",
    ("box", None): "a cardboard box handled, soft hollow cardboard sounds",
    ("watch", "set_down"): "a brass pocket watch set down on a wooden table, a small metal tap",
    ("drawer", "open"): "a wooden desk drawer pulled open, a soft wooden slide",
    ("drawer", "close"): "a wooden desk drawer pushed shut, a soft knock",
    ("typewriter", None): "an old manual typewriter typing a few keys, then the bell",
    ("glass", "set_down"): "a drinking glass set down on a wooden table, a short clear tap",
    ("glass", None): "a drinking glass handled on a table",
    ("chair", None): "a wooden chair scraping back on a wooden floor",
    ("bell", None): "a small shop door bell ringing once",
    ("coin", None): "a single coin dropped on a wooden counter, a small metallic clink and spin",
    ("pen", "write"): "a pen writing on paper, quick scratchy strokes",
    ("camera", None): "an old film camera shutter click",
    ("car", "pass"): "a car driving past on a wet street",
    ("car", None): "a car engine idling outside",
    ("train", None): "a train passing in the distance",
    ("thunder", None): "a distant low roll of thunder",
}

BEDS = {
    "rain": ("steady rain falling on the street outside, heard from inside a quiet room behind a closed window: "
             "distant, muffled, soft, even, no thunder, no drips close to the microphone"),
    "rain_out": "steady rain falling around the listener outside on a city street, soft and even, no thunder",
    "wind": "soft wind outside heard from inside behind a closed window: distant, muffled, gentle, even",
    "wind_out": "gentle wind outdoors, soft and even",
    "room": "the quiet room tone of an old office at night: soft air, a very low hum, nothing else",
    "street": "a quiet city street heard from inside behind a window: distant traffic, muffled, soft",
    "street_out": "a quiet city street: distant traffic, a few far footsteps, soft",
    "cafe": "a quiet diner: soft distant murmur of voices, a few far cups and plates, no music",
    "night": "a quiet night outside a window: distant crickets, very soft",
    "forest": "a calm forest: soft leaves and distant birds",
    "water_body": "calm sea waves on a shore, distant and soft",
    "crowd": "a soft distant crowd murmur, no clear words",
    "traffic": "distant city traffic heard from inside behind a window, muffled and soft",
    "birds": "a few distant birds outside a window, soft",
    "fire": "a small fireplace crackling softly in a quiet room",
    "fan": "a ceiling fan turning slowly: a soft, steady whir",
    "radio": "very soft radio static from across the room",
}

SUFFIX = "Realistic recorded foley, natural, soft, no music, no voice."
BED_SUFFIX = "Seamless loop, steady and even, no sudden sounds, no music, no voice."


def _clean(s, n=200):
    return re.sub(r"\s+", " ", str(s or "")).strip().rstrip(".")[:n]


def spec(cue):
    """What the prompt says: object, action, material, space, distance, intensity (from the cue's own fields
    when the plan wrote them, else from its words)."""
    sig = signature(cue_text(cue))
    bed = is_bed(cue)
    out = is_outdoor(cue)
    return {"object": cue.get("object") or (sig["objects"][0] if sig["objects"] else None),
            "action": cue.get("action") or (sig["actions"][0] if sig["actions"] else None),
            "material": cue.get("material"),
            "space": cue.get("space") or ("outdoors" if out else ("the room, behind a closed window" if bed else "a quiet room")),
            "distance": cue.get("distance") or ("distant" if bed and not out else "close, a few feet away"),
            "intensity": cue.get("intensity") or "soft",
            "bed": bed, "outdoor": out}


def prompt(cue, feel=None, sharper=False):
    """The ElevenLabs prompt for one cue: what is recorded (object + action, realistic), its material, the
    room or space, the distance and intensity, the channel's sound feel, then SUFFIX (BED_SUFFIX for beds)."""
    sp = spec(cue)
    sig = signature(cue_text(cue))
    o = sig["objects"][0] if sig["objects"] else None
    a = sig["actions"][0] if sig["actions"] else None
    if sp["bed"] and o in BEDS or (sp["bed"] and o is None and "roomtone" in sig["words"]):
        base = BEDS.get(f"{o}_out" if sp["outdoor"] and f"{o}_out" in BEDS else o) or BEDS["room"]
        parts = [base[0].upper() + base[1:]]
        desc = _clean(cue.get("description"))
        if desc:
            parts.append(desc)
        parts.append(f"{sp['intensity']}, low in the mix")
    else:
        base = FOLEY.get((o, a)) or FOLEY.get((o, None))
        if base is None:
            name = _clean(cue.get("name") or cue.get("query") or "sound", 80)
            act = _clean(cue.get("cue"), 160)
            base = name + (f": {act}" if act and act.lower() not in name.lower() else "")
        parts = [base[0].upper() + base[1:]]
        desc = _clean(cue.get("description"))
        if desc and desc.lower() not in base.lower():
            parts.append(desc)
        if sp["material"]:
            parts.append(f"material: {_clean(sp['material'], 80)}")
        if sp["bed"]:
            parts.append(f"in {sp['space']}, {sp['distance']}, {sp['intensity']}, steady")
        else:
            parts.append(f"in {sp['space']}, {sp['distance']}, {sp['intensity']}, with its full natural tail")
    if sharper:
        parts.insert(1, "one clear, realistic take of exactly this, nothing else in the recording")
    if feel:
        parts.append(f"sound feel: {_clean(feel, 140)}")
    return ". ".join(parts) + ". " + (BED_SUFFIX + " " + SUFFIX.split(", no music")[0] + "." if sp["bed"] else SUFFIX)


# ---------------------------------------------------------------- the planner's sound pass

SCENE_TEXT = ("set", "location", "visual", "description", "story_reason", "props", "acting")
PLACE_BEDS = [  # words in a scene -> a bed (object word used for the cue)
    (re.compile(r"\b(rain|raining|rainy|downpour|drizzle|storm)\b", re.I), "rain"),
    (re.compile(r"\b(wind|windy|gust|gale)\b", re.I), "wind"),
    (re.compile(r"\b(diner|cafe|café|restaurant|bar|pub)\b", re.I), "cafe"),
    (re.compile(r"\b(street|alley|sidewalk|city)\b", re.I), "street"),
    (re.compile(r"\b(forest|woods|park)\b", re.I), "forest"),
    (re.compile(r"\b(sea|ocean|harbou?r|beach|waves)\b", re.I), "water_body"),
    (re.compile(r"\b(office|study|room|apartment|hallway|library|archive|bedroom|kitchen)\b", re.I), "room"),
]
VISIBLE = [  # words in a scene -> a cue for the thing on screen
    (re.compile(r"\b(clock|grandfather clock|wall clock)\b", re.I), "a wall clock ticking", "clock", True),
    (re.compile(r"\b(pocket ?watch|stopwatch|wristwatch)\b", re.I), "a pocket watch ticking", "watch", True),
    (re.compile(r"\b(phone|telephone)\b.{0,40}\b(rings?|ringing)\b|\b(rings?|ringing)\b.{0,20}\b(phone|telephone)\b", re.I),
     "the telephone rings", "phone", False),
    (re.compile(r"\b(dials?|dialing|dialling|calls?|calling)\b.{0,40}\b(phone|telephone|number)\b|\b(phone|telephone)\b.{0,30}\b(dials?|dialing)\b", re.I),
     "telephone dial tone and dialing", "phone", False),
    (re.compile(r"\b(moth|moths|fly|flies|insect|bee|wasp|mosquito)\b.{0,40}\b(fly|flies|flying|flutter|flutters|fluttering|buzz|circles?|circling|around)\b|\b(flying|fluttering)\b.{0,20}\b(moth|insect|bee)\b", re.I),
     "a moth fluttering around", "insect", True),
]


def _scene_words(sc, lines=None):
    bits = []
    for k in SCENE_TEXT:
        v = sc.get(k)
        if isinstance(v, list):
            bits += [str(x) for x in v]
        elif v:
            bits.append(str(v))
    for ch in sc.get("characters") or []:
        bits.append(str(ch.get("acting") or ""))
    for t in sc.get("on_screen_text") or []:
        bits.append(str(t.get("text") or ""))
    for lid in sc.get("script_line_ids") or []:
        if lines and lid in lines:
            bits.append(lines[lid])
    return " ".join(bits)


def script_lines(path):
    """Line id -> text from a script.md ("[L12] …" or "L12: …" lines); {} when there is none."""
    if not path or not os.path.exists(path):
        return {}
    out = {}
    with open(path, encoding="utf-8") as f:
        for ln in f:
            m = re.match(r"\s*\[?([A-Za-z]{0,3}\d+[a-z]?)\]?[:.)\]]?\s+(.*)", ln)
            if m:
                out[m.group(1)] = m.group(2).strip()
    return out


def plan_pass(plan, lines=None):
    """The sound pass over a plan: -> [{scene_id, cue, at_s, kind, until_s, reason}] the plan is missing.
    A bed per scene whose words name weather or a place (rain first: a rainy night is a rain bed, muffled
    unless the scene is outside), a tick for every visible clock or watch (a loop while on screen), a ring or
    a dial tone for every phone that rings or is dialled, a flutter for every flying insect. Cues the scene
    already has (same object, same action, by `matches`) are not added again."""
    missing = []
    for sc in plan.get("scenes") or []:
        words = _scene_words(sc, lines)
        a, z = float(sc.get("start_s") or 0), float(sc.get("end_s") or 0)
        have = [s.get("cue") or "" for s in sc.get("sfx") or []]
        want = []
        bed = next((obj for rx, obj in PLACE_BEDS if rx.search(words)), None)
        if bed:
            outdoor = outdoor_words(words) and bed in ("rain", "wind", "street", "forest", "water_body")
            label = {"rain": "rain " + ("falling outside" if outdoor else "outside the window, muffled"),
                     "wind": "wind " + ("outside" if outdoor else "outside the window, muffled"),
                     "cafe": "diner ambience", "street": "street ambience" + ("" if outdoor else " behind the window"),
                     "forest": "forest ambience", "water_body": "sea ambience", "room": "room tone"}[bed]
            want.append({"cue": label, "kind": "ambience", "outdoor": outdoor,
                         "reason": f"the scene is set {'in the ' + bed if bed != 'room' else 'indoors'}: a bed under the whole scene"})
        for rx, label, obj, loop in VISIBLE:
            if rx.search(words):
                want.append({"cue": label, "kind": "ambience" if loop else "oneshot",
                             "reason": f"a {obj.replace('_', ' ')} is on screen or heard"})
        for w in want:
            bedw = w["kind"] == "ambience"
            if any(matches(w["cue"], h, cue_bed=bedw, sound_bed=None)[0] for h in have):
                continue
            if bedw and any(is_bed({"cue": h}) and signature(h)["objects"][:1] == signature(w["cue"])["objects"][:1] for h in have):
                continue
            item = {"scene_id": sc.get("id"), "cue": w["cue"], "at_s": round(a, 2), "kind": w["kind"],
                    "reason": w["reason"]}
            if bedw:
                item["until_s"] = round(z, 2)
                if "outdoor" in w:
                    item["outdoor"] = w["outdoor"]
            missing.append(item)
    return missing


def apply_pass(plan, missing):
    """Adds the missing cues to their scenes' sfx[] (in time order)."""
    by = {}
    for m in missing:
        by.setdefault(m["scene_id"], []).append({k: v for k, v in m.items() if k not in ("scene_id", "reason")})
    for sc in plan.get("scenes") or []:
        add = by.get(sc.get("id"))
        if add:
            sc["sfx"] = sorted(list(sc.get("sfx") or []) + add, key=lambda s: float(s.get("at_s") or 0))
    return plan


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sig")
    s.add_argument("text")
    m = sub.add_parser("match")
    m.add_argument("cue")
    m.add_argument("sound")
    p = sub.add_parser("prompt")
    p.add_argument("cue")
    p.add_argument("--feel")
    pl = sub.add_parser("plan")
    pl.add_argument("plan")
    pl.add_argument("--script")
    pl.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "sig":
        sig = signature(a.text)
        print(json.dumps(dict(sig, words=sorted(sig["words"]), name=name_for({"cue": a.text}),
                              bed=is_bed({"cue": a.text})), indent=1))
    elif a.cmd == "match":
        ok, why = matches(a.cue, a.sound)
        print(json.dumps({"ok": ok, "why": why}))
    elif a.cmd == "prompt":
        with open(a.cue) as f:
            print(json.dumps({"prompt": prompt(json.load(f), a.feel)}, indent=1))
    else:
        with open(a.plan) as f:
            doc = json.load(f)
        plan = doc.get("plan", doc)
        missing = plan_pass(plan, script_lines(a.script))
        if a.write and missing:
            apply_pass(plan, missing)
            with open(a.plan, "w") as f:
                json.dump(doc, f, indent=1, ensure_ascii=False)
        print(json.dumps({"missing": missing, "written": bool(a.write and missing)}, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
