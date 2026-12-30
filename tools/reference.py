#!/usr/bin/env python3
"""Reference videos (worker contract 21, docs/WORKER_CONTRACT.md §3.12): the
Studio Guide is the only rulebook. One tool for the parts a run must get
exactly right; the task files say when to call each one.

    python3 tools/reference.py snapshot work/episode.json [--json work/ref/plan.json]
        (a Studio sample, contract 23: sample_claim's answer instead of the episode)
        the pinned Guide (get_episode.guide) → each aspect's reference (or the
        kit), the rules and lessons for this video, the cast and its voices,
        subtitles on/off, the sample state. Exit 2 = not a reference video.
    python3 tools/reference.py script work/script.md --episode work/episode.json [--json out.json]
        parse a multi-speaker script ("L001 ROSA: …"; speakers from the cast
        only) → its lines and speakers (for set_speakers). Exit 1 = a problem.
    python3 tools/reference.py scenes work/ref/scene-plan.json --script work/script.md --episode work/episode.json
        the scene-by-scene visual plan a person reviews with the script at
        Script ready (save_scene_plan): the Hub's shape rules, and against the
        script: its line ids exist, scenes run in order without overlap, and
        every spoken line is in a scene. Exit 1 = problems (printed).
    python3 tools/reference.py tts-plan work/script.md --episode work/episode.json --json work/vo/jobs.json
        one TTS job per line, in script order, with the speaker's voice_id and
        the lines around it as context. Exit 1 = a speaker has no voice yet.
    python3 tools/reference.py assemble work/vo/clips.json [--gap 0.25] --json work/vo/timeline.json [--wav work/vo/vo.wav] [--no-level] [--narrator <speaker>]
                                       # hub batch 5: --wav levels every line to the narrator's loudness (tools/vo_level.py)
        the per-line clips (in any order) → one timeline in script order: each
        line's start/end and every word's time in the video (vo_words for QC).
        --wav (contract 24) also joins the clips at their starts into one
        44.1 kHz stereo vo.wav; a missing, broken or silent clip → exit 1.
    python3 tools/reference.py recipe-check work/build/recipe.json
    python3 tools/reference.py analysis-check work/ref/analysis.json
        the shapes save_recipe / reference_save_analysis accept (the Hub's
        studio.ts rules). Exit 1 = problems (printed).
    python3 tools/reference.py analysis-from-report work/ref/out/report.json --json work/ref/analysis.json
        a start for the analysis JSON from tools/analyze_video.py's report:
        cuts, shot lengths (average, median, per section), motion moves,
        palette. Claude fills hook timings, type, text, sound and the recipe.
    python3 tools/reference.py sample-window work/build/recipe.json
        the 18–32 s window for the sample: from 0, ending on a shot end.
    python3 tools/reference.py qc work/render.mp4 --episode work/episode.json --audio work/qc/audio.json
            [--recipe work/build/recipe.json] [--words work/vo/timeline.json] [--cues work/sfx_cues.json] --json work/qc/safety.json
        the safety gates only (a reference video's QC): loudness −14 LUFS and
        true peak ≤ −1 dBTP (from measure.py audio's JSON), photosensitivity,
        no frozen frame of 4 s or more, no silent planned SFX cue, and text
        on its word within 0.3 s when the Guide turns subtitles on. Every
        other hard gate is skipped. Exit 1 = a safety gate failed.
        Contract 24: --narration planned|none [--vo-stem stems/vo.wav]
        adds audio.speech_present (tools/speech.py: every spoken line is in
        the final mix; it FAILS when planned and the stem or the timeline
        is missing; skipped for none — a No voice sample). With --words and
        no --narration, narration counts as planned. --no-audio (no voice,
        no SFX, no music) skips the loudness gates.

Python 3 standard library; `qc` also uses tools/measure.py (numpy, ffmpeg).
"""
import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

ASPECTS = ("hook", "pacing", "motion", "look", "text", "sound")
SAMPLE_MIN_S, SAMPLE_MAX_S = 18.0, 32.0
FROZEN_MIN_S = 4.0
TEXT_TOL_S = 0.3
# The only hard gates of a reference video's QC (name → what it checks).
SAFETY_GATES = {
    "audio.loudness": "integrated loudness −14 LUFS ± 1",
    "audio.true_peak": "true peak ≤ −1 dBTP",
    "render.photosensitivity": "at most 3 flashes in any second",
    "render.frozen": f"no frozen frame of {FROZEN_MIN_S:g} s or more",
    # 4 Dec 2026: a cloud render of a 2.5D Depth video repeated one piece of the picture over the whole frame
    "render.tiled": "no frame drawn as a repeated grid (tools/tile_check.py)",
    # 4 Dec 2026: no empty frame (only a background, or one line of text on it) for more than 1 s
    "render.empty_frames": "no stretch of over 1 s where the frame is empty (tools/frame_check.py)",
    "sfx.no_silent_cue": "every planned SFX cue has its sound",
    "render.text_on_word": f"on-screen text within {TEXT_TOL_S:g} s of its word (when subtitles are on)",
    "audio.speech_present": "every planned spoken line is heard in the final mix (contract 24)",
}
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)
HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


class NotReference(Exception):
    pass


class ScriptError(Exception):
    def __init__(self, problems):
        super().__init__("; ".join(problems))
        self.problems = problems


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


# ───────────────────────────────────────────────────────── the Guide snapshot

def snapshot_of(doc):
    """get_episode's answer (mode + guide), guide_snapshot's answer, or (contract 23) sample_claim's
    answer ({sample, snapshot}: a Studio sample's pinned Guide) → the snapshot dict."""
    if not isinstance(doc, dict):
        raise NotReference("not a JSON object")
    if isinstance(doc.get("sample"), dict) and isinstance(doc.get("snapshot"), dict):
        return doc["snapshot"]
    if "aspects" in doc and "guide_version" in doc:
        return doc
    if doc.get("mode") != "reference" or not isinstance(doc.get("guide"), dict):
        raise NotReference("this is a standard video: follow the standard stages (tasks/production-worker.md)")
    return doc["guide"]


def aspect_plan(snap):
    """{aspect: {source: reference, reference_id, filename, recipe, analysis} | {source: kit}} — who decides each aspect."""
    out = {}
    aspects = snap.get("aspects") or {}
    for a in ASPECTS:
        own = aspects.get(a)
        if isinstance(own, dict) and own.get("reference_id"):
            out[a] = {"source": "reference", "reference_id": own["reference_id"], "filename": own.get("filename"),
                      "recipe": own.get("recipe"), "analysis": own.get("analysis")}
        else:
            out[a] = {"source": "kit"}
    return out


def owners_from_body(body):
    """The same ownership straight from a Guide body's references section (each aspect at most once)."""
    out = {}
    for s in (body or {}).get("sections") or []:
        if s.get("kind") != "references":
            continue
        for it in (s.get("data") or {}).get("items") or []:
            for a in it.get("takes") or []:
                if a in out:
                    raise ValueError(f"two references take the {a}")
                out[a] = it.get("id")
    return out


def rules_for(snap):
    """Rules and lessons this video follows, oldest first: [{kind, text, scope}]."""
    out = []
    for kind in ("rules", "learned"):
        for it in snap.get(kind) or []:
            if isinstance(it, dict) and it.get("text"):
                out.append({"kind": kind, "text": it["text"].strip(), "scope": it.get("scope", "every_video")})
    return out


# 20 Dec 2026: a wordless channel (no narrator AND no dialogue). The Guide's Style › Voice or a rule says so; a sample
# whose Voice option is still "Guide cast" is then made with No voice instead of failing at the save.
_WORDLESS = re.compile(r"\bwordless\b|\bsilent (film|movie|video|cartoon|comedy)\b|\bno (spoken )?words\b|\bwithout (any )?words\b"
                       r"|\bno speech\b|\bnever speaks?\b", re.I)
_NO_NARRATOR = re.compile(r"\b(no|without|never( add)?( a)?|zero)\s+(narration|narrator|voice[- ]?over|vo)\b", re.I)
_NO_DIALOGUE = re.compile(r"\b(no|without|never( any)?|zero)\s+(dialogue|dialog|spoken lines|speech|talking)\b"
                          r"|\b(no|without)\s+(narration|narrator)\s+(and|or|,)\s+(no\s+)?(dialogue|dialog)\b", re.I)


def wordless_text(text):
    """True when a text says the video has no voice at all: 'wordless', or both no narrator and no dialogue."""
    t = text if isinstance(text, str) else ""
    return bool(_WORDLESS.search(t) or (_NO_NARRATOR.search(t) and _NO_DIALOGUE.search(t)))


def wordless_reason(snap, idea=None):
    """Why this sample has no voice at all, or None: the Guide's Style › Voice, one of its rules, or the person's note
    (the sample's idea). A Guide whose cast speaks is never wordless by a rule about the narrator alone."""
    style = (snap or {}).get("style") or {}
    for k, v in style.items():
        if re.search(r"voice|narrat|dialog", k, re.I) and wordless_text(v):
            return f"the Guide's {k}: no narrator, no dialogue"
    for r in rules_for(snap or {}):
        if wordless_text(r["text"]):
            return "a Guide rule: no narrator, no dialogue"
    note = idea if isinstance(idea, str) else ""
    # 31 Dec 2026: the note can be a whole story now ("he never speaks" is then about the story): a long one turns the
    # voice off only when it says plainly: no narrator and no dialogue
    if wordless_text(note) if len(note) <= 300 else (_NO_NARRATOR.search(note) and _NO_DIALOGUE.search(note)):
        return "your note: no narrator, no dialogue"
    return None


_OFF = re.compile(r"^\s*(no|off|false|none|never|without)\b", re.I)
_ON = re.compile(r"^\s*(yes|on|true|always|burned|burnt|word|every)\b", re.I)


def subtitles_on(snap):
    """True when the Guide turns subtitles (captions) on: a basics/style field, the golden recipe, or a rule."""
    for part in ("style", "basics"):
        for k, v in (snap.get(part) or {}).items():
            if re.search(r"subtitle|caption", k, re.I):
                if isinstance(v, bool):
                    return v
                if isinstance(v, str) and _OFF.match(v):
                    return False
                if isinstance(v, str) and (_ON.match(v) or v.strip()):
                    return True
    golden = ((snap.get("golden") or {}).get("recipe") or {}).get("text") or {}
    if isinstance(golden.get("subtitles"), bool):
        return golden["subtitles"]
    on = False
    for r in rules_for(snap):
        t = r["text"].lower()
        if "subtitle" in t or "caption" in t:
            on = not re.search(r"\b(no|never|without|don't|do not)\b[^.]*\b(subtitle|caption)", t)
    return on


def cast_of(snap):
    """{key: {name, voice_id, ...}} from the snapshot's cast (voices are the current Guide's)."""
    out = {}
    for c in snap.get("cast") or []:
        if isinstance(c, dict) and c.get("key"):
            v = c.get("voice") or {}
            m = v.get("model_id") if isinstance(v.get("model_id"), str) and re.match(r"^eleven_[a-z0-9_]{1,50}$", v["model_id"]) else None
            out[c["key"]] = {**c, "voice_id": v.get("voice_id") or None, "model_id": m}
    return out


def voice_model_of(snap):
    """Hub batch 3: the channel's default ElevenLabs model (Studio › Guide › Voice model = basics.voice_model, or a
    "Voice model" field people typed); None = the newest expressive one on the account (eleven_tts --model auto)."""
    for k, v in (snap.get("basics") or {}).items():
        if re.match(r"^voice[ _-]?model$", str(k).strip(), re.I) and isinstance(v, str) and re.match(r"^eleven_[a-z0-9_]{1,50}$", v.strip()):
            return v.strip()
    return None


def voices_to_make(snap, speakers):
    """The speakers with no voice yet, in order (Voice Design makes them)."""
    cast = cast_of(snap)
    return [k for k in speakers if not cast.get(k, {}).get("voice_id")]


# ───────────────────────────────────────────────────────── the script

LINE_RE = re.compile(r"^\s*(?:[-*]\s*)?(?:\*\*)?(L\d{3,4})(?:\*\*)?[.:)]?\s+(?:\[([^\]]+)\]\s*:?|([A-Za-z][\w .'-]{0,40}?)\s*:)\s*(.*)$")
TAG_RE = re.compile(r"\[[^\]]*\]")


def _norm(s):
    return re.sub(r"[^a-z0-9]+", "_", s.strip().lower()).strip("_")


def parse_script(text, cast):
    """A multi-speaker script → [{id, speaker, text}] in order. Each spoken line is
    "L001 ROSA: …" or "L001 [rosa] …"; the speaker is a cast key or a cast name
    (any case). Tags in [brackets] are not spoken. Lines without an id
    (headings, the cast list) are skipped. Raises ScriptError with every problem."""
    by = {}
    for key, c in (cast or {}).items():
        by[_norm(key)] = key
        if c.get("name"):
            by[_norm(c["name"])] = key
    lines, problems, seen = [], [], set()
    for n, raw in enumerate(text.splitlines(), 1):
        m = LINE_RE.match(raw)
        if not m:
            if re.match(r"^\s*(?:[-*]\s*)?(?:\*\*)?L\d{3,4}\b", raw):
                problems.append(f"line {n}: no speaker tag (write \"L001 NAME: …\")")
            continue
        lid, tag, name, body = m.group(1), m.group(2), m.group(3), m.group(4)
        who = by.get(_norm(tag or name or ""))
        spoken = re.sub(r"\s+", " ", TAG_RE.sub(" ", body)).strip()
        if lid in seen:
            problems.append(f"{lid}: the same line id twice")
        seen.add(lid)
        if who is None:
            problems.append(f"{lid}: \"{(tag or name or '').strip()}\" is not in the Guide's cast")
            continue
        if not spoken:
            problems.append(f"{lid}: nothing to say")
            continue
        # hub batch 3: the line with its directions ([beat], [whispering]) for an expressive model's audio tags
        lines.append({"id": lid, "speaker": who, "text": spoken, "raw": re.sub(r"\s+", " ", body).strip()})
    if not lines and not problems:
        problems.append("no spoken lines (L001 NAME: …) found")
    if problems:
        raise ScriptError(problems)
    return lines


SCENE_MAX = 60
_LID = re.compile(r"L(\d{3,4})")


def scene_ranges(spec):
    """"L001–L004, L006" → [(1, 4), (6, 6)]; a part with no line id → ValueError."""
    out = []
    for part in re.split(r"[,;]", spec or ""):
        ids = [int(x) for x in _LID.findall(part)]
        if not part.strip():
            continue
        if not ids or len(ids) > 2:
            raise ValueError(part.strip())
        lo, hi = ids[0], ids[-1]
        out.append((min(lo, hi), max(lo, hi)))
    if not out:
        raise ValueError(spec)
    return out


def validate_scenes(scenes, lines=None):
    """save_scene_plan's shape (the Hub's studio.ts rules) and, with the
    script's lines, the plan against the script. Returns problems."""
    if isinstance(scenes, dict):
        scenes = scenes.get("scenes")
    if not isinstance(scenes, list) or not 1 <= len(scenes) <= SCENE_MAX:
        return [f"scenes: a list of 1–{SCENE_MAX} scenes"]
    p = []
    text = lambda v, m: isinstance(v, str) and v.strip() != "" and len(v) <= m
    spans = []
    for i, sc in enumerate(scenes):
        if not isinstance(sc, dict):
            p.append(f"scenes[{i}]: {{lines, shows, camera?, on_screen?}}")
            spans.append(None)
            continue
        if not text(sc.get("lines"), 40):
            p.append(f"scenes[{i}].lines: the script lines it covers, e.g. \"L001–L004\" (1–40 characters)")
        if not text(sc.get("shows"), 600):
            p.append(f"scenes[{i}].shows: what the scene shows (1–600 characters)")
        for k in ("camera", "on_screen"):
            v = sc.get(k)
            if v is not None and not (isinstance(v, str) and len(v) <= 200):
                p.append(f"scenes[{i}].{k}: text of at most 200 characters")
        try:
            spans.append(scene_ranges(sc["lines"]) if text(sc.get("lines"), 40) else None)
        except ValueError as e:
            p.append(f"scenes[{i}].lines: \"{e}\" names no script line (L001, L001–L004)")
            spans.append(None)
    if lines is None or p:
        return p
    nums = {int(ln["id"][1:]): ln["id"] for ln in lines}
    covered, last = set(), 0
    for i, rs in enumerate(spans):
        for lo, hi in rs:
            for n in sorted({lo, hi}):
                if n not in nums:
                    p.append(f"scenes[{i}].lines: L{n:03d} is not a line of the script")
            covered.update(n for n in nums if lo <= n <= hi)
        first = min(lo for lo, _ in rs)
        if first <= last:
            p.append(f"scenes[{i}]: starts at L{first:03d}, before the scene before it ends (keep script order, no overlap)")
        last = max(hi for _, hi in rs)
    missing = [nums[n] for n in sorted(nums) if n not in covered]
    if missing:
        p.append(f"spoken lines in no scene: {', '.join(missing[:12])}{' …' if len(missing) > 12 else ''}")
    return p


def speakers_of(lines):
    out = []
    for ln in lines:
        if ln["speaker"] not in out:
            out.append(ln["speaker"])
    return out


def tts_jobs(lines, cast, default_model=None):
    """One TTS job per line in script order, with the speaker's voice and the
    neighbouring lines as context. Raises ScriptError when a speaker has no voice.
    Hub batch 3: model_id = the cast member's model, else the Guide's channel default (None = eleven_tts's
    --model, "auto"); raw = the line with its directions (tools/eleven_tts.py direct)."""
    missing = [k for k in speakers_of(lines) if not (cast.get(k) or {}).get("voice_id")]
    if missing:
        raise ScriptError([f"{k} has no voice yet (make it with Voice Design and cast_set_voice first)" for k in missing])
    jobs = []
    for i, ln in enumerate(lines):
        jobs.append({"n": i + 1, "line_id": ln["id"], "speaker": ln["speaker"], "voice_id": cast[ln["speaker"]]["voice_id"],
                     "text": ln["text"], "previous_text": lines[i - 1]["text"] if i > 0 else None,
                     "next_text": lines[i + 1]["text"] if i + 1 < len(lines) else None,
                     "raw": ln.get("raw") or ln["text"],
                     "model_id": (cast.get(ln["speaker"]) or {}).get("model_id") or default_model})
    return jobs


def assemble(clips, order=None, gap_s=0.25, pauses=None):
    """Per-line clips → one timeline. clips: [{line_id, speaker, duration_s, file?, words: [{word, start, end}], mouth?}]
    (times inside the clip). order: the line ids in script order (default: the clips' line id order).
    Between lines: gap_s, plus pauses[line_id] seconds before that line. → {lines, words, duration_s}."""
    by = {}
    for c in clips:
        if c["line_id"] in by:
            raise ValueError(f"{c['line_id']}: two clips")
        if not _num(c.get("duration_s")) or c["duration_s"] <= 0:
            raise ValueError(f"{c['line_id']}: duration_s must be > 0")
        by[c["line_id"]] = c
    order = list(order) if order else sorted(by, key=lambda x: int(re.sub(r"\D", "", x) or 0))
    missing = [x for x in order if x not in by]
    if missing:
        raise ValueError("no clip for " + ", ".join(missing))
    t, lines, words = 0.0, [], []
    for i, lid in enumerate(order):
        c = by[lid]
        if i > 0:
            t += gap_s
        t += float((pauses or {}).get(lid, 0.0))
        start = round(t, 3)
        for w in c.get("words") or []:
            ws, we = float(w["start"]), float(w.get("end", w["start"]))
            if ws < -1e-6 or we > c["duration_s"] + 0.05 or we < ws:
                raise ValueError(f"{lid}: a word time is outside its clip")
            words.append({"word": w.get("word", w.get("text", "")), "start": round(start + ws, 3), "end": round(start + we, 3),
                          "line_id": lid, "speaker": c.get("speaker")})
        t += float(c["duration_s"])
        line = {"line_id": lid, "speaker": c.get("speaker"), "file": c.get("file"), "start_s": start, "end_s": round(t, 3)}
        if c.get("mouth"):
            # contract 28: Rhubarb's mouth cues on the timeline (lipSyncFor({mouth, words}, fps) in the composition;
            # a line without them falls back to its words)
            line["mouth"] = [{"start": round(start + float(m["start"]), 3), "end": round(start + float(m["end"]), 3), "value": m["value"]}
                             for m in c["mouth"]]
        lines.append(line)
    return {"lines": lines, "words": words, "duration_s": round(t, 3)}


def join_wav(timeline, out, base=".", level=True, narrator=None):
    """Contract 24: the timeline's clips at their starts → one 44.1 kHz stereo WAV (the VO stem
    for the mix). A clip that is missing, does not decode or is silent raises ValueError — the
    voice-over is never quietly left out. Hub batch 5: every line is first levelled to the
    narrator's loudness, true-peak safe (tools/vo_level.py; `level=False` joins them as they
    came) — the answer's `levels` says what each line got."""
    import numpy as np
    import soundfile as sf
    import mixdown
    sr = mixdown.SR
    parts = []
    for ln in timeline["lines"]:
        f = ln.get("file")
        if not f:
            raise ValueError(f"{ln['line_id']}: no clip file")
        path = f if os.path.isabs(f) else os.path.join(base, f)
        if not os.path.exists(path) and os.path.exists(f):
            path = f
        try:
            x = mixdown.load(path)
        except Exception:
            raise ValueError(f"{ln['line_id']}: the clip {f} does not decode")
        if not len(x) or float(np.abs(x).max()) < 1e-3:
            raise ValueError(f"{ln['line_id']}: the clip {f} is silent")
        parts.append((int(round(float(ln["start_s"]) * sr)), x))
    report = None
    if level and parts:
        import vo_level
        lv, report = vo_level.level_parts([{"line_id": ln["line_id"], "speaker": ln.get("speaker"), "audio": x}
                                           for ln, (_, x) in zip(timeline["lines"], parts)], sr, narrator)
        parts = [(i, p["audio"]) for (i, _), p in zip(parts, lv)]
    n = max([i + len(x) for i, x in parts] + [int(round(float(timeline.get("duration_s") or 0) * sr))])
    mix = np.zeros((n, 2))
    for i, x in parts:
        mix[i:i + len(x)] += x
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    sf.write(out, mix.astype(np.float32), sr, subtype="FLOAT")
    res = {"file": out, "seconds": round(n / sr, 3), "clips": len(parts)}
    if report is not None:
        res["levels"] = report
    return res


# ───────────────────────────────────────────────────────── shapes (the Hub's studio.ts)

def validate_recipe(r):
    if not isinstance(r, dict):
        return ["recipe: a JSON object"]
    p = []
    if r.get("schema") != "ytch.recipe/1":
        p.append('schema: exactly "ytch.recipe/1"')
    if not isinstance(r.get("hook"), dict) or not _num(r["hook"].get("end_s")) or r["hook"]["end_s"] < 0:
        p.append("hook: {end_s: when the hook ends, seconds}")
    for k in ("motion", "look", "sound"):
        if not isinstance(r.get(k), dict):
            p.append(f"{k}: an object")
    if not isinstance(r.get("text"), dict) or not isinstance(r["text"].get("subtitles"), bool):
        p.append("text: {subtitles: true|false, …}")
    shots = r.get("shots")
    if not isinstance(shots, list) or not 1 <= len(shots) <= 3000:
        p.append("shots: 1–3000 shots")
    else:
        prev = 0.0
        for i, s in enumerate(shots):
            if not isinstance(s, dict) or not _num(s.get("start_s")) or not _num(s.get("end_s")) or s["start_s"] < 0 or s["end_s"] <= s["start_s"]:
                p.append(f"shots[{i}]: {{start_s, end_s (after start)}}")
                continue
            if s["start_s"] < prev - 0.001:
                p.append(f"shots[{i}]: starts before the shot before it ends")
            prev = s["end_s"]
    if len(json.dumps(r)) > 400_000:
        p.append("recipe: at most 400,000 characters")
    return p


def validate_analysis(a):
    if not isinstance(a, dict):
        return ["analysis: a JSON object"]
    p = []
    if a.get("schema") != "ytch.reference_analysis/1":
        p.append('schema: exactly "ytch.reference_analysis/1"')
    dur = a.get("duration_s")
    if not _num(dur) or dur <= 0:
        p.append("duration_s: the video's length in seconds (> 0)")
        dur = float("inf")
    h = a.get("hook")
    if not isinstance(h, dict):
        p.append("hook: {first_cut_s, first_text_s, first_voice_s, hook_end_s}")
    else:
        for k in ("first_cut_s", "hook_end_s"):
            if not _num(h.get(k)) or h[k] < 0:
                p.append(f"hook.{k}: seconds ≥ 0")
        for k in ("first_text_s", "first_voice_s"):
            if h.get(k) is not None and (not _num(h[k]) or h[k] < 0):
                p.append(f"hook.{k}: seconds ≥ 0, or null")
    s = a.get("shots")
    if not isinstance(s, dict):
        p.append("shots: {count, avg_s, median_s, per_section}")
    else:
        if not isinstance(s.get("count"), int) or s["count"] < 0:
            p.append("shots.count: a whole number ≥ 0")
        for k in ("avg_s", "median_s"):
            if not _num(s.get(k)) or s[k] <= 0:
                p.append(f"shots.{k}: seconds (> 0)")
        ps = s.get("per_section")
        if not isinstance(ps, list) or len(ps) > 50:
            p.append("shots.per_section: a list of at most 50 sections")
        else:
            for i, x in enumerate(ps):
                if not (isinstance(x, dict) and _num(x.get("start_s")) and _num(x.get("end_s")) and x["end_s"] > x["start_s"] >= 0
                        and _num(x.get("avg_shot_s")) and x["avg_shot_s"] > 0):
                    p.append(f"shots.per_section[{i}]: {{start_s, end_s (after start), avg_shot_s (> 0)}}")
    cuts = a.get("cuts")
    if not isinstance(cuts, list) or len(cuts) > 5000:
        p.append("cuts: the cut times in seconds, a list of at most 5000")
    else:
        prev = -1.0
        for i, c in enumerate(cuts):
            if not _num(c) or c < 0 or c > dur + 0.5:
                p.append(f"cuts[{i}]: seconds inside the video")
            elif c < prev:
                p.append(f"cuts[{i}]: in ascending order")
            else:
                prev = c
    m = a.get("motion")
    if not isinstance(m, dict) or not isinstance(m.get("moves"), list):
        p.append("motion: {moves: [{type, count}], notes}")
    else:
        for i, x in enumerate(m["moves"]):
            if not (isinstance(x, dict) and isinstance(x.get("type"), str) and x["type"].strip() and isinstance(x.get("count"), int) and x["count"] >= 0):
                p.append(f"motion.moves[{i}]: {{type (text), count (a whole number)}}")
    lk = a.get("look")
    if not isinstance(lk, dict) or not isinstance(lk.get("palette"), list) or not 1 <= len(lk["palette"]) <= 12:
        p.append("look.palette: 1–12 hex colours")
    else:
        for i, c in enumerate(lk["palette"]):
            if not isinstance(c, str) or not HEX_RE.match(c):
                p.append(f'look.palette[{i}]: a hex colour like "#1A2B3C"')
    if not isinstance(a.get("type"), dict):
        p.append("type: {family_guess, weight, case, size_ratio, notes}")
    t = a.get("text")
    if not isinstance(t, dict) or not isinstance(t.get("behaviour"), str) or not 1 <= len(t["behaviour"].strip()) <= 1000:
        p.append("text.behaviour: how on-screen text behaves, 1–1000 characters")
    so = a.get("sound")
    if not isinstance(so, dict) or not isinstance(so.get("music_bed"), bool) or not _num(so.get("sfx_per_min")) or so["sfx_per_min"] < 0:
        p.append("sound: {music_bed: true|false, sfx_per_min (≥ 0), notes}")
    rc = a.get("recipe")
    if not isinstance(rc, str) or not 1 <= len(rc.strip()) <= 4000:
        p.append("recipe: a short recipe text, 1–4000 characters")
    p += bible_problems(a.get("bible"))
    p += list_item_problems(a.get("list_items"))
    return p


LIST_TOPICS = ("look", "people", "motion", "camera", "light", "text", "pacing", "voice", "story", "sound", "other")


def list_item_problems(items):
    """27 Dec 2026 (Hub 135): what this reference gives to a Guide of three lists. Only for such a Guide."""
    if items is None:
        return []
    if not isinstance(items, list) or not 1 <= len(items) <= 30:
        return ["list_items: 1 to 30 {topic, text, pictures?}"]
    p = []
    for i, x in enumerate(items):
        if not isinstance(x, dict):
            p.append(f"list_items[{i}]: {{topic, text, pictures?}}")
            continue
        if x.get("topic") not in LIST_TOPICS:
            p.append(f"list_items[{i}].topic: one of {', '.join(LIST_TOPICS)}")
        if not isinstance(x.get("text"), str) or not 1 <= len(x["text"].strip()) <= 4000:
            p.append(f"list_items[{i}].text: 1-4000 characters")
        pics = x.get("pictures")
        if pics is not None and not (isinstance(pics, list) and len(pics) <= 4 and all(isinstance(u, str) and u.startswith("https://") for u in pics)):
            p.append(f"list_items[{i}].pictures: at most 4 https links")
    return p


BIBLE_FIELDS = ("Look", "Animation", "Camera", "Depth and light", "On-screen text", "Voice", "Script", "Sound",
                "Pacing", "How to build")


def bible_problems(b):
    """8 Dec 2026 (Hub 067): the style bible, required: the reference written up like a brief to an editor. It becomes
    the Guide's Style, the brief every sample and video of the channel follows."""
    if not isinstance(b, dict) or not isinstance(b.get("fields"), dict):
        return ['bible: {"fields": {"Look": "…", "Animation": "…", …}, "frames": ["https://…"]} (tasks/reference-analyze.md › 2b)']
    p, f = [], b["fields"]
    if not 1 <= len(f) <= 14:
        p.append("bible.fields: 1–14 fields")
    for k, v in f.items():
        if not 1 <= len(k.strip()) <= 80 or k in ("items", "From reference", "Reference frames"):
            p.append(f'bible.fields: "{k[:90]}" is not a field name')
        elif not isinstance(v, str) or not 1 <= len(v.strip()) <= 4000:
            p.append(f'bible.fields."{k}": text, 1–4000 characters')
    missing = [k for k in ("Look", "Animation", "Camera", "On-screen text", "Pacing") if k not in f]
    if missing:
        p.append("bible.fields: also write " + ", ".join(missing))
    short = [k for k, v in f.items() if isinstance(v, str) and k in ("Look", "Animation", "Camera") and len(v.strip()) < 200]
    if short:
        p.append("bible.fields: " + ", ".join(short) + " too short (concrete: sizes, hex colours, seconds, percentages)")
    fr = b.get("frames", [])
    if not isinstance(fr, list) or len(fr) > 40 or any(not isinstance(u, str) or not re.match(r"^https://\S+$", u) for u in fr):
        p.append("bible.frames: at most 40 https picture URLs")
    return p


# ───────────────────────────────────────────────────────── reference analysis

def _moves(camera_moves):
    return [{"type": str(k), "count": int(v)} for k, v in sorted((camera_moves or {}).items(), key=lambda kv: (-kv[1], kv[0])) if int(v) > 0][:50]


def per_section(shots, duration, hook_end=None, parts=3):
    """Shot length per section: the hook (0 → hook_end, when given), then `parts` equal parts of the rest."""
    bounds = []
    start = 0.0
    if hook_end and 0 < hook_end < duration:
        bounds.append((0.0, float(hook_end)))
        start = float(hook_end)
    step = (duration - start) / parts if duration > start else 0
    for i in range(parts):
        a, b = start + i * step, (start + (i + 1) * step if i < parts - 1 else duration)
        if b > a:
            bounds.append((a, b))
    out = []
    for a, b in bounds:
        inside = [s for s in shots if a - 1e-6 <= (s["start"] + s["end"]) / 2 < b + 1e-6]
        lengths = [s["end"] - s["start"] for s in inside] or [b - a]
        out.append({"start_s": round(a, 3), "end_s": round(b, 3), "avg_shot_s": round(sum(lengths) / len(lengths), 3), "shots": len(inside)})
    return out


def analysis_from_report(report, hook_end=None):
    """A start for the analysis JSON from tools/analyze_video.py's report.json. Claude fills
    hook timings it can see, type, text, sound and the recipe; analysis-check says what is missing."""
    dur = float(report["duration_s"])
    shots = [{"start": float(s["start"]), "end": float(s["end"])} for s in report.get("shots") or []]
    cuts = sorted(float(c) for c in report.get("cuts") or [] if 0 <= float(c) <= dur)
    pal = [str(c).upper() for c in report.get("overall_palette") or [] if isinstance(c, str) and HEX_RE.match(c)][:12]
    return {
        "schema": "ytch.reference_analysis/1",
        "duration_s": round(dur, 3),
        "hook": {"first_cut_s": round(cuts[0], 3) if cuts else round(dur, 3), "first_text_s": None, "first_voice_s": None,
                 "hook_end_s": round(float(hook_end), 3) if hook_end is not None else None},
        "shots": {"count": int(report.get("shot_count", len(shots))), "avg_s": float(report.get("avg_shot_s") or dur),
                  "median_s": float(report.get("median_shot_s") or report.get("avg_shot_s") or dur),
                  "per_section": per_section(shots, dur, hook_end)},
        "cuts": [round(c, 3) for c in cuts][:5000],
        "motion": {"moves": _moves(report.get("camera_moves")), "cuts_per_minute": report.get("cuts_per_minute")},
        "look": {"palette": pal},
        "type": {},
        "text": {"behaviour": ""},
        "sound": {},
        "recipe": "",
    }


# ───────────────────────────────────────────────────────── the sample

def sample_window(recipe, lo=SAMPLE_MIN_S, hi=SAMPLE_MAX_S):
    """(0, end): the sample starts with the hook and ends on a shot end between lo and hi seconds
    (the one nearest 30 s); without such a shot end, at min(hi, the video)."""
    ends = [float(s["end_s"]) for s in recipe.get("shots") or [] if _num(s.get("end_s"))]
    total = max(ends) if ends else hi
    fits = [e for e in ends if lo <= e <= hi]
    if fits:
        return 0.0, min(fits, key=lambda e: abs(e - 30.0))
    end = min(hi, total)
    if end < lo:
        raise ValueError(f"the video is {total:.1f} s; a sample is {lo:g}–{hi:g} s")
    return 0.0, end


# ───────────────────────────────────────────────────────── QC: the safety gates only

def safety_gate_names(subtitles, narration=True, audio=True):
    """The gates a QC runs: text on its word only with subtitles, speech only with planned narration,
    loudness only when the video has audio at all."""
    out = []
    for g in SAFETY_GATES:
        if g == "render.text_on_word" and not subtitles:
            continue
        if g == "audio.speech_present" and not narration:
            continue
        if g in ("audio.loudness", "audio.true_peak") and not audio:
            continue
        out.append(g)
    return out


def frozen_stretches(diff, fps, threshold=0.15, min_s=FROZEN_MIN_S, holds=()):
    """Frame differences (measure.video_motion) → [(start_s, end_s)] of stretches with no motion
    for min_s or more, outside the recipe's planned holds [(start_s, end_s)]."""
    out, run_start = [], None
    n = len(diff)
    for i in range(n + 1):
        still = i < n and float(diff[i]) < threshold
        if still and run_start is None:
            run_start = i
        elif not still and run_start is not None:
            a, b = run_start / fps, i / fps
            if b - a >= min_s - 1e-9 and not any(ha - 0.5 <= a and b <= hb + 0.5 for ha, hb in holds):
                out.append((round(a, 2), round(b, 2)))
            run_start = None
    return out


def silent_cues(planned, filled):
    """Planned SFX cues ([{id|cue, at_s}]) that have no sound in the mixer's cue list ([{id|cue, file}])."""
    have = {str(c.get("id") or c.get("cue")) for c in filled or [] if c.get("file")}
    return [str(c.get("id") or c.get("cue")) for c in planned or [] if str(c.get("id") or c.get("cue")) not in have]


def gate_results(audio_report, flashes, frozen, silent, text_off, subtitles, speech=None, narration=False, audio=True, tiled=None, empty=None):
    """→ {gates: [{name, ok, detail}], passed, failed, skipped} for the safety gates only.
    speech: tools/speech.py check's answer (None = not measured) when narration is planned.
    tiled: tools/tile_check.py check_video's answer ([{t, repeat}]; None = not measured: the gate is skipped)."""
    gates = []
    by_name = {g.get("name"): g for g in (audio_report or {}).get("gates") or []}
    for name in ("loudness", "true_peak") if audio else ():
        g = by_name.get(name)
        gates.append({"name": f"audio.{name}", "ok": bool(g and g.get("ok")),
                      "detail": (g or {}).get("detail") or "not measured (run measure.py audio first)"})
    if narration:
        if speech is None:
            gates.append({"name": "audio.speech_present", "ok": False,
                          "detail": "not measured: narration is planned, so pass --vo-stem and --words (never save a silent sample)"})
        else:
            gates.append({"name": "audio.speech_present", "ok": bool(speech.get("speech_present")),
                          "detail": (f"{speech.get('lines_voiced', 0)} of {speech.get('lines', 0)} lines heard in the final mix"
                                     + ("; " + "; ".join((speech.get("problems") or [])[:12]) if speech.get("problems") else ""))})
    gates.append({"name": "render.photosensitivity", "ok": not flashes,
                  "detail": "; ".join(flashes[:20]) if flashes else "at most 3 flashes in any second"})
    gates.append({"name": "render.frozen", "ok": not frozen,
                  "detail": "; ".join(f"{a:.1f}–{b:.1f} s frozen" for a, b in frozen) if frozen else f"no frozen frame of {FROZEN_MIN_S:g} s or more"})
    if tiled is not None:
        gates.append({"name": "render.tiled", "ok": not tiled,
                      "detail": (f"{len(tiled)} sampled frames drawn as a repeated grid, e.g. at "
                                 + ", ".join(f"{t['t']:.1f} s" for t in tiled[:8])
                                 + ": render those chunks again with one browser tab") if tiled else "no frame drawn as a repeated grid"})
    if empty is not None:
        gates.append({"name": "render.empty_frames", "ok": not empty,
                      "detail": ("empty frames at " + ", ".join(f"{e['start_s']:.1f}–{e['end_s']:.1f} s" for e in empty[:10])
                                 + ": put the shot's subject on screen there, then render again") if empty else "no empty frame"})
    gates.append({"name": "sfx.no_silent_cue", "ok": not silent,
                  "detail": "silent: " + ", ".join(silent) if silent else "every planned SFX cue has its sound"})
    if subtitles:
        gates.append({"name": "render.text_on_word", "ok": not text_off,
                      "detail": "; ".join(text_off[:20]) if text_off else f"every text within {TEXT_TOL_S:g} s of its word"})
    names = {g["name"] for g in gates}
    skipped = [g for g in SAFETY_GATES if g not in names]
    out = {"gates": gates, "passed": [g["name"] for g in gates if g["ok"]], "failed": [g["name"] for g in gates if not g["ok"]],
           "skipped": skipped, "ok": all(g["ok"] for g in gates)}
    if narration:
        out["speech"] = {"narration": "planned", "speech_present": bool(speech and speech.get("speech_present")),
                         "lines": (speech or {}).get("lines", 0), "lines_voiced": (speech or {}).get("lines_voiced", 0)}
    else:
        out["speech"] = {"narration": "none", "speech_present": False, "lines": 0, "lines_voiced": 0}
    return out


def is_subtitle(t):
    """A shots.json text that is a subtitle (a caption of the spoken words), not a label, plate, card or stamp."""
    if not isinstance(t, dict):
        return False
    k = str(t.get("kind") or t.get("role") or t.get("type") or "").lower()
    return bool(t.get("subtitle") or t.get("caption")) or k in ("subtitle", "subtitles", "caption", "captions")


def run_qc(video, snap, audio_report, recipe=None, words_path=None, cues=None, narration=None, vo_stem=None, audio=True):
    """narration: "planned" | "none" | None (= planned when words_path is given). audio=False: no voice, SFX or music."""
    import measure  # numpy + ffmpeg
    subs = subtitles_on(snap) if recipe is None else bool((recipe.get("text") or {}).get("subtitles", subtitles_on(snap)))
    fl = measure.find_flashes(video)
    flashes = [f"{a:.1f}–{b:.1f} s: {k} {'saturated-red' if kind == 'red' else 'large'} flashes in a second" for a, b, kind, k in fl["windows"]]
    fps = 6.0
    _dur, diff, _cuts = measure.video_motion(video, fps=fps)
    holds = [(float(s["start_s"]), float(s["end_s"])) for s in (recipe or {}).get("shots") or [] if s.get("hold")]
    frozen = frozen_stretches(diff, fps, holds=holds)
    planned = ((recipe or {}).get("sound") or {}).get("cues") or []
    silent = silent_cues(planned, cues or [])
    text_off = []
    if subs and words_path:
        words = measure.read_words(words_path)
        # 16 Dec 2026 (বাকরখানি, stuck in QC 4 times): the safety gate is the SUBTITLES on their words; labels, plates
        # and stamps are design (the reference QC skips label gates), and a label nobody says is fine
        subs_shots = [{**sh, "texts": [t for t in sh.get("texts") or [] if is_subtitle(t)]} for sh in (recipe or {}).get("shots") or []]
        off, _unmatched, _n = measure.text_on_word(subs_shots, words, tol=TEXT_TOL_S)
        text_off = off
    planned = (narration or ("planned" if words_path else "none")) == "planned"
    speech_res = None
    if planned and vo_stem and words_path and os.path.exists(vo_stem) and os.path.exists(words_path):
        import speech
        try:
            speech_res = speech.check(video, vo_stem, words_path)
        except (ValueError, OSError, KeyError) as e:
            speech_res = {"speech_present": False, "lines": 0, "lines_voiced": 0, "problems": [str(e)]}
    import tile_check
    tiled = tile_check.check_video(video)
    import frame_check
    empty = frame_check.check_video(video)
    return gate_results(audio_report, flashes, frozen, silent, text_off, subs, speech=speech_res, narration=planned, audio=audio, tiled=tiled, empty=empty)


# ───────────────────────────────────────────────────────── CLI

def _load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def _out(obj, path=None):
    if path:
        d = os.path.dirname(os.path.abspath(path))
        os.makedirs(d, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=2, ensure_ascii=False)
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("snapshot"); s.add_argument("episode"); s.add_argument("--json")
    sc = sub.add_parser("script"); sc.add_argument("script"); sc.add_argument("--episode", required=True); sc.add_argument("--json")
    scn = sub.add_parser("scenes"); scn.add_argument("plan"); scn.add_argument("--script"); scn.add_argument("--episode")
    tp = sub.add_parser("tts-plan"); tp.add_argument("script"); tp.add_argument("--episode", required=True); tp.add_argument("--json")
    asm = sub.add_parser("assemble"); asm.add_argument("clips"); asm.add_argument("--gap", type=float, default=0.25); asm.add_argument("--json")
    asm.add_argument("--wav", help="contract 24: also join the clips at their starts into one 44.1 kHz stereo vo.wav")
    asm.add_argument("--no-level", dest="level", action="store_false", help="hub batch 5: join the lines as they came (default: every line at the narrator's loudness)")
    asm.add_argument("--narrator", help="hub batch 5: the speaker whose loudness every line gets (default: one called narrator, else the one who speaks longest)")
    rc = sub.add_parser("recipe-check"); rc.add_argument("recipe")
    ac = sub.add_parser("analysis-check"); ac.add_argument("analysis")
    afr = sub.add_parser("analysis-from-report"); afr.add_argument("report"); afr.add_argument("--hook-end", type=float); afr.add_argument("--json")
    sw = sub.add_parser("sample-window"); sw.add_argument("recipe")
    q = sub.add_parser("qc"); q.add_argument("video"); q.add_argument("--episode", required=True); q.add_argument("--audio")
    q.add_argument("--recipe"); q.add_argument("--words"); q.add_argument("--cues"); q.add_argument("--json")
    q.add_argument("--narration", choices=("planned", "none"), help="contract 24: planned = the speech gate runs (default when --words is given)")
    q.add_argument("--vo-stem", dest="vo_stem", help="the mixer's stems/vo.wav (for audio.speech_present)")
    q.add_argument("--no-audio", dest="no_audio", action="store_true", help="no voice, no SFX, no music: skip the loudness gates")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "snapshot":
            snap = snapshot_of(_load(a.episode))
            _out({"guide_version": snap.get("guide_version"), "aspects": aspect_plan(snap), "rules": rules_for(snap),
                  "cast": cast_of(snap), "subtitles": subtitles_on(snap), "sample": snap.get("sample"),
                  "voiceover": snap.get("voiceover"), "golden": bool(snap.get("golden")), "kit": snap.get("kit")}, a.json)
            return 0
        if a.cmd in ("script", "tts-plan"):
            snap = snapshot_of(_load(a.episode))
            with open(a.script, encoding="utf-8") as f:
                lines = parse_script(f.read(), cast_of(snap))
            if a.cmd == "script":
                _out({"lines": lines, "speakers": speakers_of(lines), "voices_to_make": voices_to_make(snap, speakers_of(lines))}, a.json)
            else:
                _out({"jobs": tts_jobs(lines, cast_of(snap), voice_model_of(snap))}, a.json)
            return 0
        if a.cmd == "scenes":
            lines = None
            if a.script:
                if not a.episode:
                    raise ValueError("--script needs --episode (the cast)")
                with open(a.script, encoding="utf-8") as f:
                    lines = parse_script(f.read(), cast_of(snapshot_of(_load(a.episode))))
            plan = _load(a.plan)
            p = validate_scenes(plan, lines)
            n = len(plan.get("scenes") if isinstance(plan, dict) else plan or [])
            print(json.dumps({"ok": not p, "scenes": n, "problems": p}, indent=2, ensure_ascii=False))
            return 1 if p else 0
        if a.cmd == "assemble":
            d = _load(a.clips)
            clips = d["clips"] if isinstance(d, dict) else d
            tl = assemble(clips, order=d.get("order") if isinstance(d, dict) else None, gap_s=a.gap,
                          pauses=d.get("pauses") if isinstance(d, dict) else None)
            if a.wav:
                base = os.path.dirname(os.path.abspath(a.clips))
                tl["wav"] = join_wav(tl, a.wav, base, level=a.level, narrator=a.narrator)
            _out(tl, a.json)
            return 0
        if a.cmd in ("recipe-check", "analysis-check"):
            p = (validate_recipe if a.cmd == "recipe-check" else validate_analysis)(_load(a.recipe if a.cmd == "recipe-check" else a.analysis))
            print(json.dumps({"ok": not p, "problems": p}, indent=2, ensure_ascii=False))
            return 1 if p else 0
        if a.cmd == "analysis-from-report":
            _out(analysis_from_report(_load(a.report), a.hook_end), a.json)
            return 0
        if a.cmd == "sample-window":
            start, end = sample_window(_load(a.recipe))
            print(json.dumps({"start_s": start, "end_s": end}))
            return 0
        if a.cmd == "qc":
            if not a.audio and not a.no_audio:
                raise ValueError("--audio (measure.py audio's JSON) is required unless --no-audio")
            res = run_qc(a.video, snapshot_of(_load(a.episode)), _load(a.audio) if a.audio else None,
                         _load(a.recipe) if a.recipe else None, a.words, _load(a.cues) if a.cues else None,
                         narration=a.narration, vo_stem=a.vo_stem, audio=not a.no_audio)
            _out(res, a.json)
            return 0 if res["ok"] else 1
    except NotReference as e:
        print(json.dumps({"ok": False, "error": str(e)}))
        return 2
    except ScriptError as e:
        print(json.dumps({"ok": False, "problems": e.problems}, indent=2, ensure_ascii=False))
        return 1
    except (ValueError, KeyError) as e:
        print(json.dumps({"ok": False, "error": str(e)}))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
