#!/usr/bin/env python3
"""Fill every planned SFX cue with an ElevenLabs sound — reused or made — never silent (contract 17, §3.8).

    python3 tools/sfx.py fill work/sfx/cues.json --episode work/episode.json [--items work/sfx/items.json] \\
        [--feel "…"] [--out work/sfx/fill.json] [--cues-out work/sfx_cues.json]
    python3 tools/sfx.py redo <old sfx_cues.json> --episode work/episode.json [--comment "Redo the SFX for: …"] \\
        [--out work/sfx/fill.json] [--cues-out work/sfx_cues.json]
    python3 tools/sfx.py log work/sfx/fill.json   # log_sound_needs ONCE, save + index every new sound, log_sound_use
    python3 tools/sfx.py mux <old render.mp4> <master.wav> <out.mp4>   # new sound on the same picture

Every sound effect comes from ElevenLabs. No Freesound, no sound made with
code, no SFX people uploaded ("own"), even when search_sounds finds one.

The order for every cue (fill). Hub batch 3: a stored sound is reused ONLY
when what it is matches the cue — the same object and the same action
(tools/sfx_semantics.py matches: a phone ring is never two glasses, a
coffee spill never a train) — never because its TYPE or name matches.
  1. name     — what the cue is (2–5 words: "telephone ring", "coffee
                spill", "rain behind window"), reusing a Sounds to add name
                (--items = list_sounds_to_add status=all; else the open list
                in get_episode.sounds_to_add) only when that item is the same
                object and action.
  2. reused   — that item's own ElevenLabs sound (its sounds[] with
                source "elevenlabs"; r2_url used directly) when the sound's
                own words (name, description, prompt) match the cue.
  3. reused   — a close ElevenLabs sound in the Sound library: CLAP text
                embedding, search_sounds kind=sfx source=elevenlabs (shared by
                all channels), CLAP ≥ 0.08, not much shorter than the cue, AND
                its name / description / prompt / tags match the cue.
  4. elevenlabs — made now (tools/sfx_eleven.py: the natural length with its
                tail; a bed as a smooth loop; the rich prompt of
                tools/sfx_semantics.py; checked; one sharper retry; the better
                take). The same thing made earlier in this stage (same object,
                action, bed or one-shot: sfx_semantics.key) is used again.
  At most 60 new ElevenLabs sounds per video (PER_VIDEO): past that, a
  matching ElevenLabs library sound whatever its CLAP score; with no match it
  is still made (never the wrong sound), and the note says so.
  ElevenLabs fails (credits, key, plan, busy): the cue waits, the others go
  on, and each waiting cue is tried ONCE more at the end of the stage; still
  failing -> the stage fails (exit 3, fill.json "failed": the plain message
  for finish_stage ok=false). Never silence, never another kind of sound.

Every sound goes through tools/mixdown.py process (trim, the cut to the
cue, curved fades, EQ, level; the mixer keeps it under the voice).

cues.json (you write it, Animation, from the plan's sfx[] and the shots):
  [{"scene_id": "S4", "at_s": 134.2, "cue": "the receipt flies off the desk",
    "name": "soft paper whoosh",           # the sound TYPE (2–5 words), never the scene
    "category": "whoosh",                   # the Hub's need categories
    "description": "A light, airy paper swish, under half a second.",
    "query": "soft paper whoosh",           # optional: the text for CLAP (else name)
    "length_s": 0.6, "min_s": 0.2, "max_s": 1.2, "gain_db": 0, "pan": 0,
    # hub batch 3 (optional, from the plan): a bed and what the prompt says
    "kind": "ambience", "until_s": 151.0,   # a bed: loops with crossfades from at_s to until_s
    "outdoor": false, "object": "rain", "action": null, "material": "…", "space": "…", "distance": "…",
    "intensity": "soft"}]

fill writes
  --cues-out  the mixer's cue list: [{file, at_s, gain_db, pan, cue, scene_id,
              name, category, source, sound_id, base_gain_db, clip}]
  --out       the report: every cue with its source (elevenlabs | reused) and
              sound; "needs" (the log_sound_needs list: EVERY cue, filled_by
              elevenlabs | reused); "new_sounds" (to save, link and index);
              "uses"; "notes" (the Sound: lines, with the estimated credits);
              "credits"; "shots_sfx".

redo (an SFX-only round): the old cue list keeps every cue as it is — same
file, time, gain and pan — except the cues whose need now has an ElevenLabs
sound of its own (only the names the comment lists, when --comment is
given): those get that sound, processed, at the same time.

log: log_sound_needs ONCE for the stage (split only above 100 needs; the
answer gives each need's item_id), then every new sound: upload_url
kind=sound + PUT, add_elevenlabs_sound (prompt, model, length, to_add_id =
the item, episode_id), save_sound_index right away (CLAP embedding,
loudness); then log_sound_use for every sound used.

mux: copies the old render's picture stream as is (no re-encode, no new
frames) and puts the new master under it (AAC 192 kbps).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import sfx_eleven as el  # noqa: E402
import sfx_semantics as sem  # noqa: E402

MIN_SIMILARITY = 0.08          # CLAP: under this is no match (as in the Sound section)
SOURCES = ("elevenlabs", "reused")
CATEGORIES = {"whoosh", "impact", "riser", "ui", "money", "foley", "nature", "ambience", "mechanical", "animal",
              "human", "cartoon", "musical", "other"}
NEEDS_PER_CALL = 100
PER_VIDEO = el.PER_VIDEO

GENERIC = {   # sound type -> (need name, description) when a cue has no name of its own
    "whoosh": ("soft whoosh", "A soft, airy whoosh for a transition, about a second."),
    "riser": ("soft riser", "A gentle build that rises into a reveal, two to three seconds."),
    "hit": ("soft thud", "A soft, low thud for something landing; no crack."),
    "pop": ("soft pop", "A small, round pop for something appearing."),
    "tick": ("soft tick", "A small, dry tick, like a counter or a clock."),
    "chime": ("soft chime", "A gentle single bell ding, warm, not shrill."),
    "swell": ("warm swell", "A warm, soft swell that grows and fades, for a reveal."),
    "paper": ("paper rustle", "A light rustle of paper, short and close."),
    "coin": ("coin clink", "A small coin clinking once on a hard surface."),
    "click": ("soft ui click", "A soft, short interface click."),
    "other": ("soft accent", "A short, soft sound for this moment."),
}


class StageFailed(Exception):
    """ElevenLabs could not make a sound even after the retry: the stage fails with this plain message."""

    def __init__(self, message, report=None):
        super().__init__(message)
        self.message, self.report = message, report


# ---------------------------------------------------------------- names

def norm_name(s):
    """The Hub's identity for a name: case and spaces ignored."""
    return re.sub(r"\s+", "", (s or "").lower())


def tidy_name(s):
    return re.sub(r"\s+", " ", (s or "").strip().lower())[:80]


STOP = {"a", "an", "the", "of", "on", "in", "into", "for", "with", "and", "to", "at", "sound", "sfx", "effect"}


def _words(s):
    out = set()
    for w in re.findall(r"[a-z0-9]+", (s or "").lower()):
        if w in STOP:
            continue
        if len(w) > 4 and w.endswith("es") and w[:-2].endswith(("sh", "ch", "x", "ss", "s")):
            w = w[:-2]
        elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.add(w)
    return out


def name_problems(name):
    """A need name is the sound TYPE: lower case, 2–5 words, ≤ 80 characters, no scene or person."""
    p = []
    words = (name or "").split()
    if not 2 <= len(words) <= 5:
        p.append("2–5 words")
    if len(name or "") > 80:
        p.append("at most 80 characters")
    if re.search(r"\b[sS]\d+\b|\bscene\b|\d+:\d\d", name or ""):
        p.append("a sound type, not a scene or a time")
    if re.search(r"[’']s\b", name or ""):
        p.append("no one's name (a type: 'soft paper whoosh')")
    return p


def item_text(it):
    """What a Sounds to add item (or need) is: its name and description."""
    return " ".join(str(it.get(k) or "") for k in ("name", "description", "cue"))


def reuse_name(name, category, items, cue=None):
    """An open (or any listed) item's name when it is the SAME sound (hub batch 3: the same object and action,
    tools/sfx_semantics.matches, when the cue is given), else None. Never the same name for a different thing."""
    n = norm_name(name)
    text = sem.cue_text(cue) if cue else name
    bed = sem.is_bed(cue) if cue else None
    for it in items or []:
        if norm_name(it.get("name")) == n and sem.matches(text, item_text(it), cue_bed=bed)[0]:
            return it["name"]
    w = _words(name)
    best, score = None, 0.0
    for it in items or []:
        iw = _words(it.get("name"))
        if not w or not iw:
            continue
        j = len(w & iw) / len(w | iw)
        same_cat = not category or not it.get("category") or it.get("category") == category
        if same_cat and j > score and sem.matches(text, item_text(it), cue_bed=bed)[0]:
            best, score = it, j
    return best["name"] if best and score >= 0.6 else None


def need_name(cue, items):
    """-> (name, description, category): what the cue is (its own name, else sfx_semantics.name_for: "telephone
    ring", never a catch-all like "soft accent"), reusing a listed item's name only when it is the same sound."""
    kind = el.cue_type(cue)
    gname, gdesc = GENERIC.get(kind, GENERIC["other"])
    if kind == "ambience":
        gname, gdesc = "room tone ambience", "The quiet room tone of the scene, soft and steady, under everything."
    category = cue.get("category") if cue.get("category") in CATEGORIES else el.CATEGORY.get(kind, "other")
    own = tidy_name(cue.get("name"))
    if own and name_problems(own):
        own = ""
    semantic = sem.name_for(cue)
    if semantic and name_problems(semantic):
        semantic = None
    if own and semantic and not sem.matches(semantic, own)[0] and sem.signature(own)["objects"][:1] != sem.signature(semantic)["objects"][:1]:
        own = semantic if not sem.signature(own)["objects"] else own
    base = own or semantic or gname
    name = reuse_name(base, cue.get("category"), items, cue) or base
    item = next((it for it in items or [] if norm_name(it.get("name")) == norm_name(name)), None)
    desc = (cue.get("description") or (item or {}).get("description") or gdesc).replace("\n", " ").strip()[:300]
    if item and item.get("category") in CATEGORIES:
        category = item["category"]
    return name, desc, category


# ---------------------------------------------------------------- the order

def eleven_sounds(sounds):
    """Only ElevenLabs sounds: never an own upload or a Freesound sound."""
    return [s for s in sounds or [] if (s.get("source") or "").lower() == "elevenlabs" and s.get("r2_url")]


def own_sound(name, items, needs=None, cue=None):
    """The item's own ElevenLabs sound for this need (by name) — hub batch 3: only when the sound (its name,
    description, prompt) and the item are the same object and action as the cue. -> (sound, item) | (None, None)."""
    n = norm_name(name)
    text = sem.cue_text(cue) if cue else name
    bed = sem.is_bed(cue) if cue else None
    for it in list(items or []) + list(needs or []):
        if norm_name(it.get("name")) == n:
            for snd in eleven_sounds(it.get("sounds")):
                words = sem.sound_text(snd) + " " + item_text(it)
                if sem.matches(text, words, cue_bed=bed)[0]:
                    return snd, it
    return None, None


def find_linked(cue, needs):
    """The need of this video for this cue that now has an ElevenLabs sound: same scene and (name or cue text)."""
    scene, nn, ct = cue.get("scene_id"), norm_name(cue.get("name")), norm_name(cue.get("cue"))
    for need in needs or []:
        if not eleven_sounds(need.get("sounds")):
            continue
        if need.get("scene_id") not in (None, scene):
            continue
        if (nn and norm_name(need.get("name")) == nn) or (ct and norm_name(need.get("cue")) == ct):
            return need
    return None


def choose_sfx(results, min_s=None, max_s=None, min_similarity=MIN_SIMILARITY, cue=None):
    """The library step: the best clear ElevenLabs match. -> (sound, why).
    No upper length limit; not much shorter than the cue (half of min_s). Hub batch 3: with the cue, the sound's
    own words (name, description, prompt, tags) must be the same object and action (sfx_semantics.matches) —
    CLAP alone never decides (it called two glasses a phone)."""
    text = sem.cue_text(cue) if cue else None
    bed = sem.is_bed(cue) if cue else None

    def ok(s):
        if (s.get("kind") or "sfx") != "sfx" or (s.get("source") or "").lower() != "elevenlabs":
            return False
        if (s.get("similarity") or 0) < min_similarity:
            return False
        d = s.get("duration_s")
        if not (d is None or min_s is None or d >= min_s * 0.5):
            return False
        return text is None or sem.matches(text, sem.sound_text(s), cue_bed=bed)[0]
    good = sorted((s for s in results or [] if ok(s)), key=lambda s: -(s.get("similarity") or 0))
    if good:
        return good[0], None
    return None, ("no ElevenLabs sound in the library is the same thing (same object and action, CLAP ≥ %.2f)"
                  % min_similarity)


KIND_WORDS = tuple((kind, _words(text)) for kind, text in (   # in this order: "reverse whoosh" is a riser
    ("riser", "riser rise rising build buildup swell uplifter reverse reversed crescendo suck suckback tension"),
    ("ambience", "ambience ambiance ambient atmosphere atmos bed roomtone background drone loop rain crowd traffic "
                 "hum forest ocean waves city birds night office cafe street"),
    ("whoosh", "whoosh woosh swoosh swish swoop whip sweep pass passby transition fly flyby air wind"),
    ("hit", "hit thud impact boom slam punch stamp pop tick click chime ding bell coin clink knock snap tap drop "
            "beep blip notification register cash bubble plop smack thump clap crack button ui glass metal wood"),
))
CATEGORY_KIND = {"whoosh": "whoosh", "riser": "riser", "ambience": "ambience", "impact": "hit", "ui": "hit",
                 "money": "hit"}


def _kind_of(text_or_words):
    w = text_or_words if isinstance(text_or_words, set) else _words(text_or_words)
    for kind, words in KIND_WORDS:
        if w & words:
            return kind
    return None


def sound_kind(cue=None, sound=None):
    """hit | whoosh | riser | ambience | None (unknown: keep the onset). Picks the cut rule and the fades.
    A bed (sfx_semantics.is_bed: rain, room tone, a ticking clock) is ambience: looped for its whole span.
    The cue's category (plan or shots.json) first, then the cue's own words, then the sound's tags and name."""
    cue, sound = cue or {}, sound or {}
    if cue and sem.is_bed(cue):
        return "ambience"
    k = CATEGORY_KIND.get(cue.get("category") or "")
    if k:
        return k
    k = _kind_of(" ".join(str(cue.get(f) or "") for f in ("name", "query", "cue")))
    if k:
        return k
    k = CATEGORY_KIND.get(sound.get("category") or "")
    if k:
        return k
    tags = sound.get("tags") or []
    return _kind_of(" ".join([str(t) for t in tags] + [str(sound.get("name") or "")]))


def cut_length(cue):
    """A bed: its span (until_s - at_s; the mixer loops it to cover the scene). A one-shot: the cue's length_s,
    else its max_s — the SHORTEST it plays (mixdown.process never cuts a one-shot before its tail has died away);
    None = the whole sound."""
    cue = cue or {}
    if sem.is_bed(cue):
        span = el.span_of(cue)
        if span:
            return round(span, 3)
    v = cue.get("length_s") or cue.get("max_s")
    return float(v) if v else None


def clip_info(res):
    """The part of the file used and the fades, for shots.json and the mixer's cue list."""
    res = res or {}
    keys = ("start_s", "end_s", "fade_in_ms", "fade_out_ms", "cut", "kind", "loops", "muffled", "ended")
    return {k: res[k] for k in keys if k in res}


def feel_for(episode):
    """The channel's look and sound feel for the prompt: the look's sound, else the DNA tone."""
    v = episode.get("variant") or {}
    ch = episode.get("channel") or {}
    dna = ch.get("dna") or episode.get("dna") or {}
    for x in (v.get("sound"), dna.get("sound") if isinstance(dna, dict) else None,
              dna.get("tone") if isinstance(dna, dict) else None):
        if isinstance(x, str) and x.strip():
            return x.strip()[:200]
    return None


class Filler:
    """Runs the order for a list of cues. The library search, ElevenLabs, downloads and processing are
    injected (library_fn, make_fn, download_fn, process_fn) so the order is testable."""

    def __init__(self, episode, workdir, library_fn=None, make_fn=None, download_fn=None, process_fn=None,
                 items=None, feel=None, limit=PER_VIDEO):
        self.ep = episode
        self.workdir = workdir
        self.needs = episode.get("sound_needs") or []
        self.items = list(items or []) + [it for it in episode.get("sounds_to_add") or []
                                          if norm_name(it.get("name")) not in {norm_name(i.get("name")) for i in items or []}]
        self.library_fn = library_fn or (lambda cue, min_similarity=MIN_SIMILARITY: (None, "library search not available"))
        self.make_fn = make_fn
        self.download_fn = download_fn or download
        self.process_fn = process_fn or process
        self.feel = feel if feel is not None else feel_for(episode)
        self.limit = limit
        self.made = {}                     # norm name -> the result of make (one sound per type per video)
        self.errors = []

    # each step -> a result dict or None
    def own(self, cue):
        snd, item = own_sound(cue["name"], self.items, self.needs, cue)
        if not snd:
            return None
        ext = os.path.splitext(snd.get("r2_url", ""))[1] or ".mp3"
        raw = self.download_fn(snd["r2_url"], os.path.join(self.workdir, "raw", f"{_slug(cue)}-reused{ext}"))
        return {"source": "reused", "raw": raw, "how": f'the sound type\'s own ElevenLabs sound ("{item.get("name")}")',
                "sound": {"sound_id": snd.get("id"), "name": snd.get("name"), "r2_url": snd.get("r2_url"),
                          "category": item.get("category"), "source": "elevenlabs"}}

    def library(self, cue, min_similarity=MIN_SIMILARITY):
        snd, why = self.library_fn(cue, min_similarity=min_similarity)
        if not snd:
            return None, why
        ext = os.path.splitext(snd.get("r2_url", ""))[1] or ".mp3"
        raw = self.download_fn(snd["r2_url"], os.path.join(self.workdir, "raw", f"{_slug(cue)}-library{ext}"))
        return {"source": "reused", "raw": raw, "to_add_name": snd.get("to_add_name"),
                "how": "a close ElevenLabs sound from the library (CLAP %.2f)" % float(snd.get("similarity") or 0),
                "sound": {"sound_id": snd.get("id"), "name": snd.get("name"), "r2_url": snd.get("r2_url"),
                          "tags": snd.get("tags") or [], "source": "elevenlabs"}}, None

    def make(self, cue):
        """-> result. Raises el.ElevenError (the caller defers the cue). One sound per distinct thing
        (sfx_semantics.key: object, action, bed or one-shot, inside or out), never per type name."""
        key = sem.key(cue)
        if key in self.made:
            m = self.made[key]
            return {"source": "elevenlabs", "raw": m["file"], "how": f"made with {m.get('maker', 'ElevenLabs')} earlier in this stage",
                    "sound": {"sound_id": None, "name": cue["name"], "prompt": m["prompt"], "model": m["model"]},
                    "new_key": key, "credits": 0}
        m = self.make_fn(cue)
        self.made[key] = dict(m, name=cue["name"], description=cue.get("description"), category=cue.get("category"))
        how = f"made with {m.get('maker', 'ElevenLabs')}" + (f" ({m['note']})" if m.get("note") else "")
        return {"source": "elevenlabs", "raw": m["file"], "how": how,
                "sound": {"sound_id": None, "name": cue["name"], "prompt": m["prompt"], "model": m["model"]},
                "new_key": key, "credits": m.get("credits", 0)}

    def closest(self, cue):
        """Past the per-video limit: a library sound that IS this thing, whatever its CLAP score; none -> made
        anyway (a wrong sound is worse than one more sound), with a note."""
        r, _ = self.library(cue, min_similarity=-1.0)
        if not r:
            r = self.make(cue)
            r["how"] = f"made with ElevenLabs past the {self.limit}-sound guide: no library sound is the same thing"
            r["over_limit"] = True
            return r
        r["how"] = f"the closest matching ElevenLabs library sound: {self.limit} new sounds already made for this video"
        r["over_limit"] = True
        return r

    def step(self, cue):
        r = self.own(cue)
        if r:
            return r
        r, _ = self.library(cue)
        if r:
            return r
        if sem.key(cue) not in self.made and len(self.made) >= self.limit:
            return self.closest(cue)
        return self.make(cue)

    def fill(self, cues):
        out, deferred = [None] * len(cues), []
        named = []
        for cue in cues:
            name, desc, cat = need_name(cue, self.items)
            named.append(dict(cue, name=name, description=desc,
                              category=cue.get("category") if cue.get("category") in CATEGORIES else cat))
        for i, cue in enumerate(named):
            try:
                out[i] = self._done(cue, self.step(cue))
            except el.ElevenError as e:
                deferred.append(i)                                # finish the others first
                self.errors.append({"cue": cue.get("cue"), "first": e.reason})
        failed = []
        for i in deferred:                                        # once more, at the end of the stage
            try:
                out[i] = self._done(named[i], self.step(named[i]))
            except el.ElevenError as e:
                failed.append(e)
        rep = self._report([e for e in out if e])
        rep["retried"] = [named[i].get("cue") for i in deferred]
        if failed:
            raise StageFailed(el.fail_message(failed[0]), rep)
        return rep

    def _done(self, cue, r):
        os.makedirs(os.path.join(self.workdir, "processed"), exist_ok=True)
        f = os.path.join(self.workdir, "processed", f"{_slug(cue)}-{r['source']}.wav")
        res = self.process_fn(r["raw"], f, r["source"], cue=cue, sound=r.get("sound"))
        base = min(0.0, float(cue.get("gain_db", 0) or 0))
        name = tidy_name(r.get("to_add_name")) or cue["name"]
        entry = dict(cue, **{k: v for k, v in r.items() if k != "raw"}, raw=r["raw"], file=f,
                     base_gain_db=base, gain_db=base, clip=clip_info(res), name=name)
        item = next((it for it in self.items if norm_name(it.get("name")) == norm_name(name)), {})
        cat = item.get("category") if item.get("category") in CATEGORIES else cue.get("category")
        entry["need"] = {"name": name, "description": (cue.get("description") or item.get("description") or name)[:300],
                         "category": cat if cat in CATEGORIES else "other", "scene_id": cue.get("scene_id"),
                         "cue": (cue.get("cue") or name)[:300], "filled_by": r["source"]}
        return entry

    def _report(self, entries):
        rep = report(entries)
        rep["new_sounds"] = [{"key": k, "name": m["name"], "description": (m.get("description") or m["name"])[:2000],
                              "category": m.get("category"), "file": m["file"], "prompt": m["prompt"],
                              "model": m["model"], "duration_s": m["duration_s"], "format": m.get("format"),
                              "credits": m.get("credits", 0), "tags": m.get("tags") or [], "check": m.get("check"),
                              "takes": len(m.get("takes") or [1])}
                             for k, m in self.made.items()]
        rep["credits"] = sum(s["credits"] for s in rep["new_sounds"])
        rep["limit"] = {"per_video": self.limit, "made": len(self.made),
                        "over": sum(1 for e in entries if e.get("over_limit"))}
        rep["notes"] = rep["notes"] + [summary_line(rep)]
        return rep


def report(entries):
    needs, seen = [], {}
    for e in entries:
        n = e.get("need")
        if not n:
            continue
        assert n["filled_by"] in SOURCES, "contract 17: filled_by elevenlabs or reused, never silence"
        key = (n.get("scene_id"), norm_name(n["name"]))
        if key in seen:                                   # the Hub counts video+scene+name once: keep the newest
            needs[seen[key]] = n
        else:
            seen[key] = len(needs)
            needs.append(n)
    uses = [{"sound_id": (e.get("sound") or {}).get("sound_id"), "new_key": e.get("new_key"),
             "cue": (e.get("cue") or "")[:200], "at_seconds": round(float(e["at_s"]), 2)} for e in entries]
    return {"cues": entries, "needs": needs, "uses": uses, "notes": [note_line(e) for e in entries],
            "sources": {s: sum(1 for e in entries if e["source"] == s) for s in SOURCES}}


def fmt_t(s):
    s = float(s)
    return f"{int(s // 60)}:{int(s % 60):02d}"


def note_line(e):
    snd = e.get("sound") or {}
    if e["source"] == "elevenlabs":
        cost = f", about {e.get('credits')} credits" if e.get("credits") else ", made earlier in this stage"
        what = f'"{e.get("name")}" (elevenlabs, new: {snd.get("model") or el.MODEL}{cost})'
    else:
        what = f'"{snd.get("name")}" (reused: {e.get("how", "an ElevenLabs sound from the library")})'
    return f"Sound: {fmt_t(e['at_s'])} {e.get('cue')} → {what}"


def summary_line(rep):
    s = rep["sources"]
    line = (f"Sound: {sum(s.values())} cues — {s['elevenlabs']} made with ElevenLabs "
            f"({len(rep['new_sounds'])} new sounds, about {rep['credits']} credits), {s['reused']} reused; "
            f"{len(rep['needs'])} needs logged.")
    if rep["limit"]["over"]:
        line += (f" {rep['limit']['over']} cues reused the closest ElevenLabs sound: the video reached "
                 f"{rep['limit']['per_video']} new sounds.")
    return line


def mixer_cues(entries):
    """The mixer's cue list. Each cue also says how to rebuild its processed file on a fresh machine (restore):
    source_url (the library sound, or the saved ElevenLabs original), cut_length_s and reverb, plus — once
    `keep` uploaded it — processed_url / processed_bytes / processed_sha256."""
    keep = ("file", "at_s", "gain_db", "pan", "cue", "scene_id", "name", "category", "source", "base_gain_db",
            "new_key", "processed_url", "processed_key", "processed_bytes", "processed_sha256",
            "kind", "until_s", "outdoor")
    out = []
    for e in entries:
        c = {k: e[k] for k in keep if k in e and e[k] is not None}
        c.setdefault("pan", 0)
        if sem.is_bed(e):
            c["kind"] = "ambience"                     # the mixer's bed bus: lower, ducked deeper, looped
        snd = e.get("sound") or {}
        c["sound_id"] = snd.get("sound_id") or e.get("sound_id")
        url = snd.get("r2_url") or e.get("source_url")
        if url:
            c["source_url"] = url
        c["cut_length_s"] = e.get("cut_length_s", cut_length(e))
        c["reverb"] = e.get("reverb", 0.0 if sem.is_bed(e) else 0.1)
        if e.get("clip"):
            c["clip"] = e["clip"]
        out.append(c)
    return out


def shots_sfx(entries):
    """The sfx[] items for shots.json: the sound used, its source (elevenlabs | reused), the part of the file used
    (start_s, end_s, in the source file's seconds) and the curved fades (fade_in_ms, fade_out_ms)."""
    out = []
    for e in entries:
        item = {"cue": e.get("cue"), "at_s": e["at_s"], "sound": (e.get("sound") or {}).get("name") or e.get("name"),
                "source": e["source"]}
        if e["source"] == "elevenlabs" and e.get("credits"):
            item["credits"] = e["credits"]
        item.update({k: v for k, v in (e.get("clip") or {}).items() if k in ("start_s", "end_s", "fade_in_ms", "fade_out_ms", "cut")})
        out.append(item)
    return out


# ---------------------------------------------------------------- redo

REDO_RX = re.compile(r"redo the sfx for:\s*(.+?)(?:,\s*with the new sounds|\.\s*keep|$)", re.I | re.S)


def parse_redo_comment(text):
    """The Hub's redo note -> the item names, or None when it is not one."""
    m = REDO_RX.search(text or "")
    if not m:
        return None
    names = [n.strip(" .\"'“”") for n in re.split(r",|\band\b", m.group(1))]
    return [n for n in names if n]


def redo(old_cues, episode, workdir, names=None, download_fn=None, process_fn=None):
    """An SFX-only redo: only cues whose need now has an ElevenLabs sound of its own (and is named) change."""
    download_fn, process_fn = download_fn or download, process_fn or process
    wanted = {norm_name(n) for n in names} if names else None
    needs = episode.get("sound_needs") or []
    entries, swaps = [], []
    for c in old_cues:
        e = dict(c)
        e.setdefault("source", "reused" if e.get("sound_id") else "elevenlabs")
        e.setdefault("sound", {"sound_id": c.get("sound_id"), "name": c.get("name")})
        need = find_linked(c, needs)
        sounds = eleven_sounds((need or {}).get("sounds"))
        if need and (wanted is None or norm_name(need.get("name")) in wanted) and \
                not (c.get("sound_id") in {s.get("id") for s in sounds}):
            sound = sounds[0]
            ext = os.path.splitext(sound.get("r2_url", ""))[1] or ".mp3"
            raw = download_fn(sound["r2_url"], os.path.join(workdir, "raw", f"{_slug(c)}-reused{ext}"))
            os.makedirs(os.path.join(workdir, "processed"), exist_ok=True)
            f = os.path.join(workdir, "processed", f"{_slug(c)}-reused.wav")
            snd = {"sound_id": sound.get("id"), "name": sound.get("name"), "r2_url": sound.get("r2_url"),
                   "category": need.get("category"), "source": "elevenlabs"}
            res = process_fn(raw, f, "reused", cue=c, sound=snd)
            base = c.get("base_gain_db")
            if base is None:                              # an older code-made cue sat 4 dB lower: it gets that back
                base = min(0.0, float(c.get("gain_db", 0) or 0) + (4.0 if c.get("source") == "synth" else 0.0))
            swaps.append({"cue": c.get("cue"), "at_s": c["at_s"], "need": need["name"], "was": c.get("source"),
                          "sound": sound.get("name"), "sound_id": sound.get("id")})
            e.update(file=f, raw=raw, source="reused", gain_db=base, base_gain_db=base, sound_id=sound.get("id"),
                     sound=snd, clip=clip_info(res), how=f'the sound type\'s own ElevenLabs sound ("{need["name"]}")')
            e["need"] = {"name": need["name"], "description": (need.get("description") or need["name"])[:300],
                         "category": need.get("category") if need.get("category") in CATEGORIES else "other",
                         "scene_id": c.get("scene_id", need.get("scene_id")),
                         "cue": (c.get("cue") or need.get("cue") or need["name"])[:300], "filled_by": "reused"}
        else:
            e.pop("need", None)                           # unchanged cues are not logged again
        entries.append(e)
    rep = report(entries)
    swapped = {s["sound_id"] for s in swaps}
    rep["uses"] = [u for u in rep["uses"] if u["sound_id"] in swapped]
    rep["swaps"] = swaps
    rep["new_sounds"], rep["credits"] = [], 0
    rep["notes"] = [f'Sound: {fmt_t(s["at_s"])} {s["cue"]} → "{s["sound"]}" (reused: the ElevenLabs sound of '
                    f'"{s["need"]}"; was {s["was"]})' for s in swaps] or \
        ["Sound: no cue had a new ElevenLabs sound; the SFX stay as they were."]
    return rep


# ---------------------------------------------------------------- I/O

def _slug(cue):
    s = re.sub(r"[^a-z0-9]+", "-", f'{cue.get("scene_id") or "x"}-{cue.get("at_s", 0):.2f}'.lower())
    return s.strip("-")


def download(url, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    if not os.path.exists(path):
        req = urllib.request.Request(url, headers={"User-Agent": "caparison-hub-worker/1.0"})
        with urllib.request.urlopen(req, timeout=120) as r, open(path, "wb") as f:
            f.write(r.read())
    return path


def process(raw, out, source, cue=None, sound=None):
    """tools/mixdown.py process: every sound. A sound longer than its cue is cut to the part the cue needs (by
    sound_kind: onset, peak at the end, or a steady stretch) and every sound gets curved fades at both ends."""
    import mixdown
    kind = sound_kind(cue, sound)
    muffled = kind == "ambience" and not sem.is_outdoor(cue or {}) and bool(sem.signature(sem.cue_text(cue or {}))["objects"][:1]
                                                                              and sem.signature(sem.cue_text(cue or {}))["objects"][0] in ("rain", "wind", "street", "traffic", "thunder", "night", "birds"))
    return mixdown.process(raw, out, reverb=0.0 if kind == "ambience" else 0.1, length_s=cut_length(cue), kind=kind,
                           muffled=muffled)


def hub(tool, args, env=None):
    """bin/hub <tool> with args as JSON; env (optional) overrides its environment (HUB_RETRIES, HUB_TIMEOUT_S)."""
    p = subprocess.run([sys.executable, os.path.join(REPO, "bin", "hub"), tool, "-"], input=json.dumps(args),
                       capture_output=True, text=True, cwd=REPO, timeout=900,
                       env={**os.environ, **env} if env else None)
    try:
        data = json.loads(p.stdout) if p.stdout.strip() else None
    except ValueError:
        data = None
    if p.returncode != 0:
        raise RuntimeError((data or {}).get("error") if isinstance(data, dict) else (p.stderr.strip()[-300:] or "bin/hub failed"))
    return data


def library_search(hub_fn=None):
    """The library step: CLAP text embedding, search_sounds kind=sfx source=elevenlabs (shared by all channels)."""
    import sound_index as si
    hub_fn = hub_fn or hub
    cache = {}

    def fn(cue, min_similarity=MIN_SIMILARITY):
        q = cue.get("query") or cue.get("name") or cue.get("cue")
        if q not in cache:
            try:
                emb = [float(v) for v in si.embed_text([q])[0]]
            except Exception as e:  # noqa: BLE001 — Channel Studio
                return None, f"library search not available ({str(e)[:80]})"
            res = hub_fn("search_sounds", {"query_embedding": emb, "kind": "sfx", "source": "elevenlabs", "limit": 10}) or []
            cache[q] = res.get("results", res) if isinstance(res, dict) else res
        return choose_sfx(cache[q], cue.get("min_s"), cue.get("max_s"), min_similarity, cue=cue)
    return fn


def eleven_make(workdir, feel=None):
    state = {}

    def fn(cue):
        return el.make(cue, os.path.join(workdir, "raw", "eleven"), feel, state=state)
    return fn


def sfx_maker(hub_fn=None):
    """Settings › Sound effects (Channel Studio): "claude" (free, made in code) or "elevenlabs"."""
    try:
        return ((hub_fn or hub)("has_work", {}) or {}).get("sfx_maker") or "claude"
    except Exception:  # noqa: BLE001
        return "claude"


FALLBACK_REASONS = {"not enough credits", "the ElevenLabs key was refused",
                    "the ElevenLabs plan does not allow sound effects"}


def make_for(workdir, feel=None, maker=None, eleven_fn=None):
    """The new-sound maker the person chose. ElevenLabs that cannot make sounds for this account (key, credits,
    plan) → Claude makes them, with a note on each, so a video never stops for it."""
    import sfx_claude

    def here(cue):
        return sfx_claude.make(cue, os.path.join(workdir, "raw", "claude"), feel)
    if (maker or sfx_maker()) != "elevenlabs":
        return here
    eleven, state = eleven_fn or eleven_make(workdir, feel), {}

    def fn(cue):
        if state.get("note"):
            return dict(here(cue), note=state["note"])
        try:
            return eleven(cue)
        except el.ElevenError as e:
            if e.reason not in FALLBACK_REASONS:
                raise
            state["note"] = f"ElevenLabs: {e.reason}"
            return dict(here(cue), note=state["note"])
    return fn


def upload(path, name, episode_id, hub_fn=None):
    """upload_url kind=sound + PUT with the exact contentType. -> (r2_key, r2_url)."""
    hub_fn = hub_fn or hub
    ext = os.path.splitext(path)[1] or ".mp3"
    fname = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] + ext
    args = {"file_name": fname, "kind": "sound"}
    if episode_id:
        args["episode_id"] = episode_id
    u = hub_fn("upload_url", args)
    with open(path, "rb") as f:
        req = urllib.request.Request(u["signedUrl"], data=f.read(), method="PUT",
                                     headers={"Content-Type": u["contentType"]})
    with urllib.request.urlopen(req, timeout=300):
        pass
    return u["key"], u["publicUrl"]


def index_sound(path, url=None):
    """sound_index: measure + CLAP embedding + suggested tags (for save_sound_index)."""
    import sound_index as si
    m, audio = si.measure(path, "sfx")
    emb = si.embed_audio(audio, url=url)
    m["embedding"] = [round(float(x), 6) for x in emb]
    m["embedding_model"] = si.MODEL_ID
    m["tags"] = [t for t, _ in si.suggest_tags(emb, "sfx", 8)]
    return m


def log(fill_report, episode_id, hub_fn=None, upload_fn=None, index_fn=None, library_only=False):
    """log_sound_needs ONCE (≤ 100 per call) -> item ids; every new sound: upload, add_elevenlabs_sound (linked
    to its item), save_sound_index; then log_sound_use for every sound used.
    library_only (a skill sample, tasks/channel-skill.md): only save and index the new sounds — no card, so no
    needs, no uses, no episode_id."""
    hub_fn = hub_fn or hub
    upload_fn = upload_fn or (lambda p, n, e: upload(p, n, e, hub_fn))
    index_fn = index_fn or index_sound
    if library_only:
        episode_id = None
    needs = [] if library_only else fill_report.get("needs", [])
    if any(n.get("filled_by") not in SOURCES for n in needs):
        raise ValueError("contract 17: every need is filled_by elevenlabs or reused (never silence)")
    item_ids, calls = {}, 0
    for i in range(0, len(needs), NEEDS_PER_CALL):
        ans = hub_fn("log_sound_needs", {"episode_id": episode_id, "needs": needs[i:i + NEEDS_PER_CALL]}) or {}
        calls += 1
        for row in ans.get("logged", []):
            if row.get("item_id"):
                item_ids[norm_name(row.get("name"))] = row["item_id"]
    saved = {}
    for s in fill_report.get("new_sounds", []):
        key, url = upload_fn(s["file"], s["name"], episode_id)  # Channel Studio: first, so the computer can embed it
        try:
            m = index_fn(s["file"], url)
        except TypeError:
            m = index_fn(s["file"])
        except ImportError:  # no CLAP anywhere: the sound is kept, only not searchable yet
            import sound_index as si
            m = dict(si.measure(s["file"], "sfx")[0], embedding=None, embedding_model=None, tags=[])
        args = {"r2_key": key, "r2_url": url, "name": s["name"], "description": s["description"],
                "prompt": s["prompt"], "model": s["model"], "duration_s": round(float(m["duration_s"]), 3),
                "tags": sorted(set((s.get("tags") or []) + (m.get("tags") or [])))[:40]}
        if episode_id:
            args["episode_id"] = episode_id
        if item_ids.get(norm_name(s["name"])):
            args["to_add_id"] = item_ids[norm_name(s["name"])]
        try:
            ans = hub_fn("add_elevenlabs_sound", args)
        except RuntimeError as e:
            if "dismissed" not in str(e) or "to_add_id" not in args:
                raise
            args.pop("to_add_id")                         # a person dismissed the item: add the sound without it
            ans = hub_fn("add_elevenlabs_sound", args)
        sid = ans["id"]
        if m.get("embedding") is not None:
            hub_fn("save_sound_index", {"sound_id": sid, "name": s["name"], "tags": args["tags"], "description": s["description"],
                                    "duration_s": args["duration_s"], "loudness_lufs": m.get("loudness_lufs"),
                                    "extra": {"onset_s": m.get("onset_s"), "prompt": s["prompt"], "model": s["model"]},
                                    "embedding": m["embedding"], "embedding_model": m["embedding_model"]})
        saved[s["key"]] = {"id": sid, "name": s["name"], "to_add_id": args.get("to_add_id"), "url": url}
    uses = 0
    for u in ([] if library_only else fill_report.get("uses", [])):
        sid = u.get("sound_id") or (saved.get(u.get("new_key")) or {}).get("id")
        if sid:
            hub_fn("log_sound_use", {"episode_id": episode_id, "sound_id": sid, "cue": u["cue"], "at_seconds": u["at_seconds"]})
            uses += 1
    return {"needs": len(needs), "calls": calls, "new_sounds": list(saved.values()), "saved": saved, "uses": uses,
            "credits": fill_report.get("credits", 0)}


# ---------------------------------------------------------------- processed SFX across runs (keep, restore)

def _abs(path):
    return path if os.path.isabs(path) else os.path.join(REPO, path)


def _sha(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def put_file(url, path, content_type):
    with open(path, "rb") as f:
        req = urllib.request.Request(url, data=f.read(), method="PUT", headers={"Content-Type": content_type})
    with urllib.request.urlopen(req, timeout=300):
        pass


def head_size(url):
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "caparison-hub-worker/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            n = r.headers.get("Content-Length")
            return int(n) if n is not None else -1
    except (urllib.error.URLError, OSError, ValueError):
        return None


def keep(cues, episode_id, hub_fn=None, put_fn=None):
    """Upload every processed SFX that is here and not yet on the Hub (or changed), as soon as a chapter made it,
    so a later run on a fresh machine can restore it. -> the cues, with processed_url/_key/_bytes/_sha256."""
    hub_fn, put_fn = hub_fn or hub, put_fn or put_file
    done = 0
    for c in cues:
        f = c.get("file")
        if not f or not os.path.exists(_abs(f)):
            continue
        digest = _sha(_abs(f))
        if c.get("processed_url") and c.get("processed_sha256") == digest:
            continue
        name = "sfx-" + re.sub(r"[^a-z0-9]+", "-", os.path.splitext(os.path.basename(f))[0].lower()).strip("-") + ".wav"
        u = hub_fn("upload_url", {"file_name": name, "episode_id": episode_id, "kind": "other"})
        put_fn(u["signedUrl"], _abs(f), u["contentType"])
        c.update(processed_url=u["publicUrl"], processed_key=u["key"], processed_bytes=os.path.getsize(_abs(f)),
                 processed_sha256=digest)
        done += 1
    return cues, done


def _sound_urls(episode):
    """sound id -> r2_url, from the episode's needs and the Sounds to add list (ElevenLabs sounds only)."""
    out = {}
    for it in list(episode.get("sound_needs") or []) + list(episode.get("sounds_to_add") or []):
        for snd in eleven_sounds(it.get("sounds")):
            out.setdefault(snd.get("id"), snd.get("r2_url"))
    return out


def find_source(cue, hub_fn=None):
    """An older cue list has no source_url: find the SAME library sound again (search by the cue's name, keep the
    result with the cue's sound_id). Never a different sound, never a new one. -> r2_url | None."""
    if not cue.get("sound_id"):
        return None
    try:
        import sound_index as si
        q = cue.get("query") or cue.get("name") or cue.get("cue")
        emb = [float(v) for v in si.embed_text([q])[0]]
        res = (hub_fn or hub)("search_sounds", {"query_embedding": emb, "kind": "sfx", "source": "elevenlabs", "limit": 50}) or []
    except Exception:                                  # no CLAP here, or the Hub did not answer: not found
        return None
    res = res.get("results", res) if isinstance(res, dict) else res
    return next((r.get("r2_url") for r in res if r.get("id") == cue["sound_id"] and r.get("r2_url")), None)


def restore(cues, episode=None, workdir=None, download_fn=None, head_fn=None, process_fn=None, lookup_fn=None):
    """Make every cue's processed SFX present again without making a new sound: the stored copy from the Hub
    (its size and sha256 checked), else rebuilt from its source sound (the library sound, or the saved
    ElevenLabs original) with the same cut and curved fades. Never ElevenLabs.
    -> {"restored": [...], "rebuilt": [...], "failed": [plain lines naming the cue]}."""
    download_fn, head_fn = download_fn or download, head_fn or head_size
    workdir = workdir or os.path.join(REPO, "work", "sfx")
    urls = _sound_urls(episode or {})
    out = {"restored": [], "rebuilt": [], "failed": []}
    for c in cues:
        f = c.get("file")
        label = f'"{c.get("cue") or c.get("name")}" at {fmt_t(c.get("at_s", 0))}'
        if not f:
            out["failed"].append(f"the processed SFX for {label}: the cue list names no file")
            continue
        target = _abs(f)
        if os.path.exists(target):
            continue
        os.makedirs(os.path.dirname(target), exist_ok=True)
        why = []
        if c.get("processed_url"):
            size = head_fn(c["processed_url"])
            if size is not None and (not c.get("processed_bytes") or size in (-1, c["processed_bytes"])):
                tmp = target + ".part"
                try:
                    download_fn(c["processed_url"], tmp)
                    if c.get("processed_sha256") and _sha(tmp) != c["processed_sha256"]:
                        why.append("the stored copy on the Hub does not match")
                    else:
                        os.replace(tmp, target)
                        out["restored"].append(c.get("cue"))
                        continue
                except (urllib.error.URLError, OSError) as e:
                    why.append(f"the stored copy could not be downloaded ({e})")
                finally:
                    if os.path.exists(tmp):
                        os.remove(tmp)
            else:
                why.append("the stored copy is not on the Hub")
        src = c.get("source_url") or urls.get(c.get("sound_id"))
        if not src and lookup_fn and c.get("sound_id"):
            src = lookup_fn(c)
            if src:
                c["source_url"] = src
        if src:
            ext = os.path.splitext(src.split("?")[0])[1] or ".mp3"
            raw = os.path.join(workdir, "raw", "rebuild", os.path.splitext(os.path.basename(target))[0] + ext)
            try:
                if os.path.exists(raw):
                    os.remove(raw)
                download_fn(src, raw)
                clip = c.get("clip") or {}
                length = c.get("cut_length_s")
                if length is None and clip.get("cut") and clip.get("cut") != "loop" and clip.get("end_s") is not None:
                    length = float(clip["end_s"]) - float(clip["start_s"])
                if clip.get("muffled"):
                    (process_fn or _reprocess)(raw, target, length, clip.get("kind"), c.get("reverb", 0.1), True)
                else:
                    (process_fn or _reprocess)(raw, target, length, clip.get("kind"), c.get("reverb", 0.1))
                out["rebuilt"].append(c.get("cue"))
                continue
            except (urllib.error.URLError, OSError, RuntimeError, SystemExit) as e:
                why.append(f"its source sound could not be fetched or processed ({e})")
        else:
            why.append("no source sound is recorded for it")
        out["failed"].append(f"the processed SFX for {label} ({f}) cannot be rebuilt: " + "; ".join(why))
    return out


def _reprocess(raw, out, length_s, kind, reverb=0.1, muffled=False):
    """The same processing the cue had: trim, its natural end or loop, the curved fades, EQ and level."""
    import mixdown
    return mixdown.process(raw, out, reverb=reverb, length_s=length_s, kind=kind, muffled=muffled)


def ffmpeg():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def mux(video, audio, out):
    """The old render's picture, copied packet for packet, with the new master under it."""
    subprocess.run([ffmpeg(), "-v", "error", "-y", "-i", video, "-i", audio, "-map", "0:v:0", "-map", "1:a:0",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out], check=True)
    return out


def _load(p):
    with open(p) as f:
        return json.load(f)


def _dump(obj, p):
    os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    with open(p, "w") as f:
        json.dump(obj, f, indent=1, ensure_ascii=False)


def _episode(path):
    ep = _load(path)
    return ep.get("result", ep) if isinstance(ep, dict) else ep


def _items(path):
    if not path or not os.path.exists(path):
        return None
    d = _load(path)
    return d.get("items", d) if isinstance(d, dict) else d


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fill")
    f.add_argument("cues")
    f.add_argument("--episode", required=True)
    f.add_argument("--items", help="list_sounds_to_add status=all (for the names and each type's own sound)")
    f.add_argument("--feel", help="the channel's look and sound feel for the prompts (default: from the episode)")
    f.add_argument("--limit", type=int, default=PER_VIDEO)
    f.add_argument("--workdir", default=os.path.join(REPO, "work", "sfx"))
    f.add_argument("--out", default=os.path.join(REPO, "work", "sfx", "fill.json"))
    f.add_argument("--cues-out", default=os.path.join(REPO, "work", "sfx_cues.json"))
    r = sub.add_parser("redo")
    r.add_argument("old_cues")
    r.add_argument("--episode", required=True)
    r.add_argument("--comment", help="the Hub's redo note: only the names it lists")
    r.add_argument("--workdir", default=os.path.join(REPO, "work", "sfx"))
    r.add_argument("--out", default=os.path.join(REPO, "work", "sfx", "fill.json"))
    r.add_argument("--cues-out", default=os.path.join(REPO, "work", "sfx_cues.json"))
    lg = sub.add_parser("log")
    lg.add_argument("fill")
    lg.add_argument("--episode-id")
    lg.add_argument("--cues", help="the mixer's cue list: new sounds get their sound_id and source_url")
    lg.add_argument("--library-only", action="store_true",
                    help="a skill sample: save and index the new sounds only (no needs, no uses, no card)")
    kp = sub.add_parser("keep", help="upload every processed SFX not yet on the Hub (each chapter run)")
    kp.add_argument("cues")
    kp.add_argument("--episode-id", required=True)
    rs = sub.add_parser("restore", help="make every cue's processed SFX present again (stored copy, else rebuilt)")
    rs.add_argument("cues")
    rs.add_argument("--episode")
    m = sub.add_parser("mux")
    m.add_argument("video")
    m.add_argument("audio")
    m.add_argument("out")
    a = ap.parse_args(argv)
    if a.cmd == "mux":
        print(json.dumps({"out": mux(a.video, a.audio, a.out)}))
        return 0
    if a.cmd == "keep":
        cues, n = keep(_load(a.cues), a.episode_id)
        _dump(cues, a.cues)
        print(json.dumps({"uploaded": n, "cues": len(cues)}))
        return 0
    if a.cmd == "restore":
        cues = _load(a.cues)
        res = restore(cues, _episode(a.episode) if a.episode else None, lookup_fn=find_source)
        _dump(cues, a.cues)
        print(json.dumps(res, indent=1, ensure_ascii=False))
        return 4 if res["failed"] else 0
    if a.cmd == "log":
        rep = _load(a.fill)
        if rep.get("failed"):
            raise SystemExit(f"fill failed, nothing to log: {rep['failed']}")
        res = log(rep, a.episode_id or rep.get("episode_id"), library_only=a.library_only)
        if a.cues and os.path.exists(a.cues):
            cues = _load(a.cues)
            for c in cues:
                saved = next((v for k, v in res.get("saved", {}).items() if k == c.get("new_key")), None)
                if saved:
                    c["sound_id"], c["source_url"] = saved["id"], saved.get("url")
            _dump(cues, a.cues)
        print(json.dumps(res, indent=1))
        return 0
    ep = _episode(a.episode)
    eid = (ep.get("card") or {}).get("id") or ep.get("episode_id")
    if a.cmd == "fill":
        filler = Filler(ep, a.workdir, items=_items(a.items), feel=a.feel, limit=a.limit)
        filler.library_fn = library_search()
        filler.make_fn = make_for(a.workdir, filler.feel)  # Channel Studio: Settings › Sound effects
        try:
            rep = filler.fill(_load(a.cues))
        except StageFailed as e:
            rep = dict(e.report or {}, failed=e.message, episode_id=eid)
            _dump(rep, a.out)
            print(json.dumps({"failed": e.message, "out": a.out}, ensure_ascii=False))
            return 3
    else:
        old = _load(a.old_cues)
        names = parse_redo_comment(a.comment) if a.comment else None
        rep = redo(old, ep, a.workdir, names)
    rep["episode_id"] = eid
    _dump(mixer_cues(rep["cues"]), a.cues_out)
    rep["sfx_cues"] = a.cues_out
    rep["shots_sfx"] = shots_sfx(rep["cues"])
    _dump(rep, a.out)
    print(json.dumps({k: rep[k] for k in ("sources", "notes", "credits") if k in rep} |
                     {"needs": len(rep["needs"]), "swaps": rep.get("swaps"), "out": a.out, "sfx_cues": a.cues_out},
                     indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
