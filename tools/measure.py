#!/usr/bin/env python3
"""One measuring tool for every stage: script, plan, render and audio.

    python3 tools/measure.py script <script.md> [--dna channel.json] [--short] [--json out.json]
    python3 tools/measure.py plan <plan.json> [--script script.md] [--dna channel.json] [--techniques episode.json] [--json out.json]
    python3 tools/measure.py plan-vs-shots <plan.json> <shots.json> [<shots.json> …] [--json out.json]
    python3 tools/measure.py render <video.mp4> --plan plan.json [--cues cue_sheet.csv] [--shots shots.json …] [--words vo_words.json] [--json out.json]
    python3 tools/measure.py audio <mix.wav|render.mp4> [--vo vo.wav] [--sfx sfx.wav] [--sfx-cues cues.json] [--json out.json]
    python3 tools/measure.py edits <old_script.md> <new_script.md> [--max-share 0.05] [--json out.json]
    python3 tools/measure.py scorecard <report.json> […] --episode-id <id> --version <N> [--cues cue_sheet.csv] --json scorecard.json

Every mode prints a report: first the HARD GATES (measurable mistakes, each
PASS or FAIL), then CHECKS (things a person or the checker judges by reading),
then the measures. The exit code is 1 when a hard gate fails, 0 otherwise
(2 = bad input). `--json` also writes everything as JSON.

Hard gates (defaults; a number the DNA sets wins, see "DNA" below):
  question   the first spoken question ends by 5 s
  promise    the [promise] line ends by 30 s (long videos)
  cold_open  the cold open ends within the DNA's limit (no DNA limit = report only)
  beat_gap   no gap between beats over 45 s (from 0 s to the end)
  length     the total length is inside the DNA range (a Short: <= 60 s)
  labels     on-screen text <= 7 words, on screen >= words / 3 + 0.5 s (plan)
  energy     the energy never stays the same for over 60 s (plan)
  technique_conflicts  no two techniques that conflict in one plan (plan,
             with --techniques: the get_episode answer; contract 15). Ids
             not among the card's active techniques are a check.

Script format (what `script` mode reads):
  - a spoken line starts with its id: `L001 NARRATOR: text` (also `- L001`,
    `**L001**`, `L001.`; the speaker part is optional);
  - tags in square brackets are never spoken and may sit on the line or on
    the lines right under it:
      [show: $300 -> $900]   a number or noun to show on screen
      [promise]              this line makes the promise
      [beat: reveal]         a beat lands on this line (question, reveal,
                             escalation, payoff, pattern_break)
      [cold open end]        the cold open ends after this line (or put the
                             cold open under a "## Cold open" heading)
      [fact]                 a new fact with no show mark
      [pause 1.5]            a deliberate silence before the next line (s)
  - everything else (headings, the Cast list, Sources) is not spoken.

Timing is an estimate: spoken words / words per minute, plus 0.3 s at each
sentence end. Numbers count as they are read ("$1,480" = 6 words). Words per
minute come from the DNA (a "150 words per minute" or "150 wpm" line in its
format or notes), else 145; `--wpm` overrides.

DNA (`--dna`): the JSON from `bin/hub get_channel` (or just the DNA object).
Read from it: target_length_min (one number = that length +/- 20 %), and from
its format and notes: "N wpm", "8-12 minutes", "cold open ... N s",
"question ... by N s", "promise ... by N s". The report prints every DNA
rule it applied and every DNA line with a number it did not use: read those
and pass a flag (--question-by, --promise-by, --cold-open-max, --beat-gap,
--length MIN-MAX, --wpm) when one changes a gate.

edits: what a Plan check changed in the script, one line per changed line in
the report's format (`L003: "old" -> "new"`), with the share of words changed
(gate: at most 5 %), the line order (gate: unchanged) and any number or name
that appears nowhere in the old script (a check: no new facts).

plan-vs-shots: compares Animation's shots.json (one per chapter) with the
final plan. Gates: every scene of the chapter has shots; scene changes use
the plan's transition (a hard cut only where the plan has one); the plan's
camera move is in the scene; every on-screen text of the plan is there word
for word; every planned SFX cue is there with a sound (contract 16: a
planned cue is never left silent; each says its "source");
every text and element enters and exits with an eased animation of at least
6 frames (never a pop). shots.json:
  {"schema": "ytch.shots/1", "chapter_id": "C1", "fps": 30, "shots": [
    {"id": "C1-01", "scene_id": "S1", "start_s": 0, "end_s": 2.4,
     "camera": {"move": "slow push in", "speed_curve": "ease_out",
                "moves": [{"type": "push", "at_s": 1.2, "end_s": 2.2, "speed_curve": "ramp"}]},
     "transition_in": {"type": "none|hard_cut|camera_travel|match_cut|morph|cut|crossfade", "frames": 12},
     "transition_out": {"type": "camera_travel", "frames": 12},
     "texts": [{"text": "Paid to climb all night?", "at_s": 0.6, "end_s": 4.0,
                "enter": {"type": "fade", "frames": 8, "easing": "ease_out"},
                "exit": {"type": "with_scene"}}],
     "elements": [{"name": "ladder", "enter": {"type": "draw_on", "frames": 18, "easing": "ease_in_out"},
                   "exit": {"type": "with_scene"}}],
     "sfx": [{"cue": "soft riser into the reveal", "at_s": 1.5, "sound": "soft riser", "source": "reused",
              "start_s": 3.46, "end_s": 4.99, "fade_in_ms": 122.5, "fade_out_ms": 300.0, "cut": "peak_end"}],
     "components": ["Camera", "SpokenWords", "Particles:dust"]}]}
  `transition_in.type`: the first shot of a scene uses the plan's
  `continuity.from_previous`; a later shot of the same scene is a "cut" (or
  a continuous move). Enter/exit types: fade, slide, scale, mask, draw_on,
  blur, wipe, morph, count_up, typewriter; exit may be "with_scene" (it
  leaves with the scene's transition). "easing" is anything but "linear".
  `components` (optional) lists the pipeline/motion components the shot
  uses; `techniques` (optional) the Craft technique ids it builds. `camera.moves[]` (optional) times the moves; one with speed_curve "ramp"
  or "whip" is a planned fast move. A count-up text has "enter": {"type":
  "count_up", "frames": 36}.
  A review comment may remove or change an on-screen text or card the plan
  requires ("do not show the chapter cards"): Animation does it and marks
  it on the shot, "changed_by_review": [{"kind": "text" | "card",
  "planned": "<the plan's exact words>", "now": "<new words>" | null,
  "round": 2, "comment": "<the comment>", "comment_id": "…"}] (or on the
  text item: "changed_by_review": {"planned", "round", "comment"}). The
  on_screen_text gate accepts exactly those planned texts (a changed one
  must show its "now" words); the review_changes gate fails a mark with no
  round or comment, one for anything but a text or card (scenes,
  transitions, camera, SFX: a story change goes back to Plan), or one for a
  text the scene's plan does not have. Measures changed_by_review lists them.
  Every SFX names its source (contract 17): "elevenlabs" (made with
  ElevenLabs for this video) or "reused" (an ElevenLabs sound from the
  library). An older source ("linked", "library", "freesound", "synth") is
  a check: that cue was made before contract 17. A planned SFX with
  "sound": null fails the sfx gate: a planned cue is never left silent
  (tools/sfx.py fills every cue, or the stage fails).
  Measures plan_adherence_pct: the % of the plan's scenes whose shots follow
  it (shots present, the planned transition, camera move, every text and
  every SFX cue), with the scenes that do not.

render: photosensitivity (a hard gate, whatever any skill or plan says):
more than 3 large luminance flashes, or 3 saturated-red flashes, in any
1-second window fails (WCAG 2.3.1 "three flashes"). A flash is a pair of
opposing changes of >= 10 % relative luminance (the darker state below
0.80), or of > 20 in (R - G - B) x 320 for saturated red; "large" = cells
covering >= 10 % of the frame change together. Measures flashes_max_per_s.
pops: at 30 fps, a large local change between two frames that is
not spread over the frames around it (an element appearing or vanishing in
one frame), listed with time and screen region; a whole-frame change counts
as a pop unless it is a planned cut (from --shots, else a plan hard cut).
With --shots, changes inside planned transitions, count-ups and speed-ramped
camera moves are not pops (the frame moves fast there on purpose).
Then frame difference at 6 fps on a small gray copy -> cuts per minute and
motion per scene, compared with the plan's energy (scene times from the VO cue
sheet's line times when given, else the plan's own estimates scaled to the
video). Measures energy_match_pct: the % of scenes whose motion fits the
plan's energy (no unplanned freeze, no contradiction, not near-still at
energy 4-5, no cut storm at energy 1-2). With --shots and --words (the VO word
timings: a list of {text, start, end}, or the per-line vo.json shape) the gate
text_on_word: every on-screen text within 0.3 s (--text-tol) of the spoken
word it shows (its first content word said within 6 s of it); a text whose
words are never said nearby is a check, not counted. Needs numpy and ffmpeg.

audio: loudness and true peak (ffmpeg ebur128), clipping, harsh high
frequencies, SFX louder than the voice, SFX density, silences. Pass the mix
stems that `tools/mixdown.py mix` wrote (--vo, --sfx) for the SFX checks.
Needs numpy, scipy, soundfile and ffmpeg.

scorecard: QC's save_scorecard file (contract 13, section 7) from the other
modes' --json reports: metrics.key (hook_question_s, hook_promise_s,
longest_beat_gap_s, pops, frozen_frames, text_off_word, plan_adherence_pct,
energy_match_pct, loudness_lufs, true_peak_dbtp, sfx_per_min; a key a report
did not measure is left out or null), metrics.gates, metrics.reports, and
gates_passed / gates_failed as <mode>.<gate>. With --cues the hook times come
from the real voice-over (the cue sheet's line times) instead of the
script estimate. Always exit 0 (2 = bad input): it reports, it never gates.
"""
import argparse
import csv
import json
import math
import os
import re
import shutil
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_WPM = 145
SENTENCE_PAUSE = 0.3
GATES = {"question_by": 5.0, "promise_by": 30.0, "beat_gap": 45.0, "label_words": 7,
         "flat_energy": 60.0, "short_max": 60.0}
# Default shot length per energy (s): starting points for craft, never gates.
SHOT_RANGE = {1: (6.0, 8.0), 2: (4.0, 6.0), 3: (3.0, 4.0), 4: (1.5, 3.0), 5: (0.8, 2.0)}
NEWS_GAP = 20.0


def read_text(path):
    with open(path) as f:
        return f.read()


def read_json(path):
    with open(path) as f:
        return json.load(f)


def write_json(path, obj):
    with open(path, "w") as f:
        json.dump(obj, f, indent=2)


# ---------------------------------------------------------------- spoken words

_SMALL = 20


def int_words(n):
    """How many words an integer takes when read in US English."""
    n = abs(int(n))
    if n < _SMALL:
        return 1
    if n < 100:
        return 1 if n % 10 == 0 else 2
    if n < 1000:
        return 2 + (int_words(n % 100) if n % 100 else 0)
    for scale in (10 ** 12, 10 ** 9, 10 ** 6, 10 ** 3):
        if n >= scale:
            rest = n % scale
            return int_words(n // scale) + 1 + (int_words(rest) if rest else 0)
    return 1


def number_words(tok):
    """Words spoken for a token that holds a digit: $1,480 -> 6, 1790s -> 2, 3.5% -> 4."""
    words = 0
    if "$" in tok:
        words += 1                      # "dollars"
    if "%" in tok:
        words += 1                      # "percent"
    core = re.sub(r"[^\d.,\-–—/:A-Za-z]", "", tok)
    if re.search(r"\d[kKmMbB]\b", core):
        words += 1                      # thousand / million / billion
    parts = [p for p in re.split(r"[-–—/]", core) if p]
    nums = [p for p in parts if re.search(r"\d", p)]
    words += max(0, len(nums) - 1)       # "1-2" -> "one to two"
    for p in nums:
        m = re.match(r"(\d[\d,]*)(?:\.(\d+))?", p)
        if not m:
            words += 1
            continue
        whole = m.group(1).replace(",", "")
        val = int(whole) if whole else 0
        if "," not in m.group(1) and len(whole) == 4 and (1100 <= val <= 1999 or 2010 <= val <= 2099):
            hi, lo = divmod(val, 100)    # 1790 -> "seventeen ninety"
            words += int_words(hi) + (int_words(lo) if lo else 1)
        else:
            words += int_words(val)
        if m.group(2):
            words += 1 + len(m.group(2))  # "point" + a word per digit
    return max(words, 1)


def token_words(tok):
    if re.search(r"\d", tok):
        return number_words(tok)
    if tok == "&":
        return 1
    return 1 if re.search(r"[A-Za-z]", tok) else 0


# ---------------------------------------------------------------- script

ID_RE = re.compile(r"^\s*(?:[-*]\s+)?(?:\*\*)?(L\d{3,4})(?:\*\*)?(?=[\s:.)\]—–-]|$)[\s:.)\]—–-]*(.*)$")
SPEAKER_RE = re.compile(r"^(?:\*\*)?([A-Z][A-Za-z.'’ -]{0,40}?)(?:\*\*)?\s*:\s*(?:\*\*)?\s*(.*)$")
TAG_RE = re.compile(r"\[([^\]]*)\]")


def parse_tags(text):
    tags = {"show": [], "promise": False, "beats": [], "cold_open_end": False, "fact": False,
            "pause": 0.0, "on_screen": []}
    for raw in TAG_RE.findall(text):
        t = raw.strip()
        low = t.lower()
        if low.startswith("show:"):
            tags["show"].append(t[5:].strip())
        elif low.startswith(("on screen:", "on-screen:", "text:")):
            tags["on_screen"].append(t.split(":", 1)[1].strip())
        elif low == "promise":
            tags["promise"] = True
        elif low.startswith("beat"):
            kind = low.split(":", 1)[1].strip() if ":" in low else "beat"
            tags["beats"].append(kind)
        elif low.replace("-", " ") in ("cold open end", "cold open ends", "end cold open"):
            tags["cold_open_end"] = True
        elif low in ("fact", "new fact"):
            tags["fact"] = True
        elif low.startswith("pause"):
            m = re.search(r"(\d+(?:\.\d+)?)", low)
            tags["pause"] += float(m.group(1)) if m else 1.0
    return tags


def merge_tags(a, b):
    for k in ("show", "beats", "on_screen"):
        a[k] += b[k]
    for k in ("promise", "cold_open_end", "fact"):
        a[k] = a[k] or b[k]
    a["pause"] += b["pause"]


def parse_script(text):
    """-> list of lines {id, speaker, text, tags, cold_open}."""
    lines, in_cold, heading_cold_seen = [], False, False
    for raw in text.splitlines():
        s = raw.strip()
        if s.startswith("#"):
            in_cold = "cold open" in s.lower()
            heading_cold_seen = heading_cold_seen or in_cold
            continue
        m = ID_RE.match(raw)
        if m:
            body = m.group(2)
            sp = SPEAKER_RE.match(body)
            speaker, spoken = (sp.group(1).strip(), sp.group(2)) if sp and len(sp.group(1).split()) <= 4 else (None, body)
            tags = parse_tags(spoken)
            spoken = TAG_RE.sub(" ", spoken)
            spoken = re.sub(r"[*_`]", "", spoken).strip()
            lines.append({"id": m.group(1), "speaker": speaker, "text": spoken, "tags": tags,
                          "cold_open": in_cold})
        elif lines and s.startswith("[") and s.endswith("]"):
            merge_tags(lines[-1]["tags"], parse_tags(s))
    return lines, heading_cold_seen


def time_script(lines, wpm):
    """Adds start, end, words and the time of the first '?' to every line."""
    per_word = 60.0 / wpm
    t = 0.0
    for ln in lines:
        ln["start"] = round(t, 2)
        ln["question_at"] = None
        words = 0
        toks = ln["text"].split()
        for i, tok in enumerate(toks):
            w = token_words(tok)
            words += w
            t += w * per_word
            if "?" in tok and ln["question_at"] is None:
                ln["question_at"] = round(t, 2)
            if re.search(r"[.?!…]['\"’”)]*$", tok) and i < len(toks) - 1:
                t += SENTENCE_PAUSE
        ln["words"] = words
        ln["end"] = round(t, 2)
        t += SENTENCE_PAUSE + ln["tags"]["pause"]
    return lines


# ---------------------------------------------------------------- DNA

def find_dna(obj):
    if isinstance(obj, dict):
        if "target_length_min" in obj or ("format" in obj and ("tone" in obj or "niche" in obj)):
            return obj
        for k in ("dna", "current_dna", "channel_dna", "channel"):
            if isinstance(obj.get(k), dict):
                d = find_dna(obj[k])
                if d:
                    return d
        for v in obj.values():
            d = find_dna(v) if isinstance(v, (dict, list)) else None
            if d:
                return d
    elif isinstance(obj, list):
        for v in obj:
            d = find_dna(v)
            if d:
                return d
    return None


def _secs(num, unit):
    v = float(num)
    return v * 60 if unit and unit.lower().startswith("m") else v


def dna_rules(dna):
    """-> (rules dict, applied [text], unused number lines [text])."""
    rules, applied, unused = {}, [], []
    if not dna:
        return rules, applied, unused
    text = "\n".join(str(dna.get(k) or "") for k in ("format", "notes"))
    patterns = [
        ("wpm", r"(\d{2,3})\s*(?:wpm|words\s+(?:per|a|each)\s+minute)", lambda m: float(m.group(1))),
        ("length", r"(\d+(?:\.\d+)?)\s*(?:–|-|to)\s*(\d+(?:\.\d+)?)\s*(min|minutes|s|sec|seconds)\b",
         lambda m: (_secs(m.group(1), m.group(3)), _secs(m.group(2), m.group(3)))),
        ("cold_open_max", r"cold[ -]open[^.\n]{0,60}?(\d+(?:\.\d+)?)\s*(s|sec|seconds|min|minutes)\b",
         lambda m: _secs(m.group(1), m.group(2))),
        ("question_by", r"question[^.\n]{0,40}?(?:by|within|in the first|under|before)\s*(\d+(?:\.\d+)?)\s*(s|sec|seconds)\b",
         lambda m: _secs(m.group(1), m.group(2))),
        ("promise_by", r"promise[^.\n]{0,40}?(?:by|within|in the first|under|before)\s*(\d+(?:\.\d+)?)\s*(s|sec|seconds)\b",
         lambda m: _secs(m.group(1), m.group(2))),
    ]
    used_spans = []
    for key, pat, conv in patterns:
        m = re.search(pat, text, re.I)
        if m:
            rules[key] = conv(m)
            used_spans.append(m.group(0))
            applied.append(f"{key} = {rules[key]} (DNA: \"{m.group(0).strip()}\")")
    if "length" not in rules and dna.get("target_length_min"):
        mins = float(dna["target_length_min"])
        rules["length"] = (mins * 60 * 0.8, mins * 60 * 1.2)
        applied.append(f"length = {rules['length'][0]:.0f}–{rules['length'][1]:.0f} s "
                       f"(DNA target_length_min {mins:g} ± 20 %)")
    for line in re.split(r"[\n.]", text):
        if re.search(r"\d", line) and re.search(r"hook|question|promise|cold|open|beat|second|minute|length|label|word", line, re.I):
            if not any(u.strip() and u.strip() in line for u in used_spans):
                unused.append(line.strip())
    return rules, applied, unused


# ---------------------------------------------------------------- report helpers

class Report:
    def __init__(self, mode):
        self.mode = mode
        self.gates = []      # {name, ok, detail}
        self.checks = []     # text
        self.measures = {}

    def gate(self, name, ok, detail):
        self.gates.append({"name": name, "ok": bool(ok), "detail": detail})

    def check(self, text):
        self.checks.append(text)

    @property
    def ok(self):
        return all(g["ok"] for g in self.gates)

    def text(self):
        out = [f"measure {self.mode}: {'ALL HARD GATES PASS' if self.ok else 'HARD GATE FAILED'}", "", "HARD GATES"]
        for g in self.gates:
            out.append(f"  {'PASS' if g['ok'] else 'FAIL'}  {g['name']}: {g['detail']}")
        out += ["", "CHECKS (judge by reading; not gates)"]
        out += [f"  - {c}" for c in self.checks] or ["  (none)"]
        out += ["", "MEASURES"]
        for k, v in self.measures.items():
            if isinstance(v, list):
                out.append(f"  {k}:")
                out += [f"    {x}" for x in v]
            else:
                out.append(f"  {k}: {v}")
        return "\n".join(out)

    def json(self):
        return {"mode": self.mode, "ok": self.ok, "gates": self.gates, "checks": self.checks,
                "measures": self.measures}


def fmt_t(s):
    s = max(0.0, float(s))
    return f"{int(s // 60)}:{s % 60:04.1f}"


def gate_value(args, rules, key, default):
    v = getattr(args, key, None)
    if v is not None:
        return v
    return rules.get(key, default)


def parse_range(text):
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*[-–:]\s*(\d+(?:\.\d+)?)\s*$", text or "")
    if not m:
        raise SystemExit(f"--length must look like 480-720 (seconds), got {text!r}")
    return float(m.group(1)), float(m.group(2))


# ---------------------------------------------------------------- script mode

def measure_script(text, args, rep=None, rules=None):
    rep = rep or Report("script")
    rules = rules if rules is not None else {}
    lines, heading_cold = parse_script(text)
    if not lines:
        rep.gate("script", False, "no lines with ids (L001 …) found")
        return rep, []
    wpm = gate_value(args, rules, "wpm", DEFAULT_WPM)
    time_script(lines, wpm)
    total = lines[-1]["end"]
    short = getattr(args, "short", False)

    seen = set()
    for ln in lines:
        if ln["id"] in seen:
            rep.check(f"line id {ln['id']} is used twice")
        seen.add(ln["id"])

    q_by = gate_value(args, rules, "question_by", GATES["question_by"])
    q = next((ln for ln in lines if ln["question_at"] is not None), None)
    rep.gate("question", q is not None and q["question_at"] <= q_by,
             f"first spoken question ends at {q['question_at']:.1f} s ({q['id']}; limit {q_by:g} s)" if q
             else "no spoken question (a line with '?')")

    p_by = gate_value(args, rules, "promise_by", GATES["promise_by"])
    prom = next((ln for ln in lines if ln["tags"]["promise"]), None)
    if short and prom is None:
        rep.gate("promise", True, "a Short may leave the promise out")
    else:
        rep.gate("promise", prom is not None and prom["end"] <= p_by,
                 f"promise line {prom['id']} ends at {prom['end']:.1f} s (limit {p_by:g} s)" if prom
                 else "no [promise] mark on any line")

    co_lines = [ln for ln in lines if ln["tags"]["cold_open_end"]]
    co_end = co_lines[0]["end"] if co_lines else (
        max(ln["end"] for ln in lines if ln["cold_open"]) if heading_cold and any(ln["cold_open"] for ln in lines) else None)
    co_max = gate_value(args, rules, "cold_open_max", None)
    if co_max is None:
        rep.gate("cold_open", True, (f"ends at {co_end:.1f} s" if co_end is not None else "not marked")
                 + " (the DNA sets no limit: report only)")
    else:
        rep.gate("cold_open", co_end is not None and co_end <= co_max,
                 f"ends at {co_end:.1f} s (limit {co_max:g} s)" if co_end is not None
                 else f"not marked (add [cold open end]; limit {co_max:g} s)")

    beats = [(ln["start"], b, ln["id"]) for ln in lines for b in ln["tags"]["beats"]]
    bt = sorted(b[0] for b in beats)
    marks = [0.0] + bt + [total]
    gaps = [(b - a, a, b) for a, b in zip(marks, marks[1:])]
    worst = max(gaps) if gaps else (total, 0.0, total)
    gmax = gate_value(args, rules, "beat_gap", GATES["beat_gap"])
    rep.gate("beat_gap", bool(beats) and worst[0] <= gmax,
             f"{len(beats)} beats; longest gap {worst[0]:.0f} s ({fmt_t(worst[1])}–{fmt_t(worst[2])}; limit {gmax:g} s)"
             if beats else "no [beat: …] marks")

    if short:
        rep.gate("length", total <= GATES["short_max"], f"{total:.1f} s (a Short: at most {GATES['short_max']:g} s)")
        if not 30 <= total <= 50:
            rep.check(f"a Short script aims at 30–50 s; this one is {total:.0f} s")
    else:
        rng = getattr(args, "length", None) or rules.get("length")
        if rng:
            rep.gate("length", rng[0] <= total <= rng[1], f"{fmt_t(total)} ({total:.0f} s; range {rng[0]:.0f}–{rng[1]:.0f} s)")
        else:
            rep.gate("length", True, f"{fmt_t(total)} (no DNA length: report only)")

    news = sorted({0.0} | {ln["start"] for ln in lines if ln["tags"]["show"] or ln["tags"]["beats"] or ln["tags"]["promise"]
                           or ln["tags"]["fact"] or ln["tags"]["on_screen"] or ln["question_at"] is not None} | {total})
    stretches = []
    for a, b in zip(news, news[1:]):
        if b - a > NEWS_GAP:
            ids = [ln["id"] for ln in lines if a <= ln["start"] < b]
            stretches.append(f"{fmt_t(a)}–{fmt_t(b)} ({b - a:.0f} s, {ids[0]}–{ids[-1]}) with no show mark or new fact")
    for s in stretches:
        rep.check(s)
    for ln in lines:
        for sh in ln["tags"]["show"] + ln["tags"]["on_screen"]:
            if len(sh.split()) > GATES["label_words"]:
                rep.check(f"{ln['id']}: on-screen words \"{sh}\" are {len(sh.split())} words (labels ≤ {GATES['label_words']})")

    rep.measures.update({
        "words_per_minute": wpm,
        "total": f"{fmt_t(total)} ({total:.1f} s), {sum(ln['words'] for ln in lines)} spoken words, {lines[0]['id']}–{lines[-1]['id']}",
        "first_question": f"{q['question_at']:.1f} s ({q['id']})" if q else None,
        "promise": f"{prom['end']:.1f} s ({prom['id']})" if prom else None,
        # Numbers for the scorecard; hook_lines lets `scorecard --cues` move them onto the real VO.
        "first_question_s": round(q["question_at"], 2) if q else None,
        "promise_s": round(prom["end"], 2) if prom else None,
        "hook_lines": {ln["id"]: {"start": ln["start"], "end": ln["end"], "question_at": ln["question_at"]}
                       for ln in (q, prom) if ln},
        "first_question_line": q["id"] if q else None,
        "promise_line": prom["id"] if prom else None,
        "cold_open_end": f"{co_end:.1f} s" if co_end is not None else None,
        "beats": [f"{fmt_t(t)} {kind} ({lid})" for t, kind, lid in sorted(beats)],
        "longest_beat_gap_s": round(worst[0], 1) if beats else None,
        "stretches_over_20s_without_news": stretches,
        "show_marks": sum(len(ln["tags"]["show"]) for ln in lines),
        "lines": [f"{ln['id']} {ln['start']:7.1f}–{ln['end']:7.1f} s  {ln['words']:3d} w" for ln in lines],
    })
    return rep, lines


# ---------------------------------------------------------------- plan mode

def load_plan(path):
    p = read_json(path)
    for k in ("plan", "body"):
        if isinstance(p, dict) and "scenes" not in p and isinstance(p.get(k), dict):
            p = p[k]
    if "scenes" not in p:
        raise SystemExit(f"{path}: no scenes (expected a ytch.plan/1 plan)")
    return p


def energy_runs(scenes):
    runs, cur = [], [scenes[0]]
    for s in scenes[1:]:
        if s["energy"] == cur[-1]["energy"]:
            cur.append(s)
        else:
            runs.append(cur)
            cur = [s]
    runs.append(cur)
    return [(r[0]["id"], r[-1]["id"], r[0]["energy"], r[-1]["end_s"] - r[0]["start_s"]) for r in runs]


def norm(s):
    return re.sub(r"[^a-z0-9$%]+", " ", s.lower()).strip()


def measure_plan(plan, args, rules, script_text=None):
    rep = Report("plan")
    sc = sorted(plan["scenes"], key=lambda s: s["start_s"])
    end = max(s["end_s"] for s in sc)
    long_video = plan.get("video", {}).get("target_length_s", end) > 60

    # Script gates first (they are the same gates the Script stage passed).
    lines = []
    if script_text is not None:
        args.short = not long_video
        _, lines = measure_script(script_text, args, rep, rules)
        for g in rep.gates:
            g["name"] = "script " + g["name"]

    # Beats in the plan.
    bt = sorted(b["at_s"] for b in plan.get("beats", []))
    marks = [0.0] + bt + [end]
    gaps = [(b - a, a, b) for a, b in zip(marks, marks[1:])]
    worst = max(gaps)
    gmax = gate_value(args, rules, "beat_gap", GATES["beat_gap"])
    rep.gate("plan beat_gap", worst[0] <= gmax,
             f"{len(bt)} beats; longest gap {worst[0]:.0f} s ({fmt_t(worst[1])}–{fmt_t(worst[2])}; limit {gmax:g} s)")

    # Labels: length and reading time.
    bad = []
    for s in sc:
        for t in s.get("on_screen_text", []):
            w = len(t["text"].split())
            need = w / 3 + 0.5
            has = s["end_s"] - t["at_s"]
            if w > GATES["label_words"] or has < need:
                bad.append(f"{s['id']} \"{t['text']}\" {w} words, needs {need:.1f} s, has {has:.1f} s")
            if not s["start_s"] - 0.5 <= t["at_s"] <= s["end_s"]:
                rep.check(f"{s['id']}: text \"{t['text']}\" at {t['at_s']} s is outside the scene ({s['start_s']}–{s['end_s']} s)")
    rep.gate("labels", not bad, "; ".join(bad) if bad else
             f"{sum(len(s.get('on_screen_text', [])) for s in sc)} labels, all ≤ {GATES['label_words']} words and readable")

    # Energy never flat.
    runs = energy_runs(sc)
    flat = [r for r in runs if r[3] > GATES["flat_energy"]]
    rep.gate("energy", not flat, "; ".join(f"{a}–{b} energy {e} for {d:.0f} s" for a, b, e, d in flat) if flat
             else f"longest stretch at one energy {max(r[3] for r in runs):.0f} s (limit {GATES['flat_energy']:g} s)")

    # Checks the checker judges.
    for l in plan.get("open_loops", []):
        if l.get("closed_at_s") is None or l["closed_at_s"] > end:
            rep.check(f"open loop {l['id']} (\"{l.get('question', '')}\") never closes")
    for s in sc:
        if s["end_s"] - s["start_s"] > NEWS_GAP and not s.get("on_screen_text") and not s.get("props"):
            rep.check(f"{s['id']}: {s['end_s'] - s['start_s']:.0f} s with no on-screen text or props: is something new shown every 20 s?")
    hard = [s["id"] for s in sc[1:] if s["continuity"]["from_previous"] == "hard_cut"]
    for s in sc[1:]:
        if s["continuity"]["from_previous"] == "hard_cut" and not s["continuity"].get("reason"):
            rep.check(f"{s['id']}: hard cut with no reason")
    mv = [s["camera"]["move"].strip().lower() for s in sc]
    for i in range(2, len(mv)):
        if mv[i] == mv[i - 1] == mv[i - 2]:
            rep.check(f"{sc[i]['id']}: camera '{mv[i]}' three scenes in a row (fine only if the plan says why)")
    for c in plan.get("chapters", []):
        n = c["end_s"] - c["start_s"]
        if long_video and not 90 <= n <= 150:
            rep.check(f"chapter {c['id']}: {n:.0f} s (contract: 90–150 s)")
    for a, b in zip(sc, sc[1:]):
        if b["start_s"] < a["end_s"] - 0.5:
            rep.check(f"{a['id']}/{b['id']} overlap")
        if b["start_s"] > a["end_s"] + 0.5:
            rep.check(f"gap {a['end_s']}–{b['start_s']} s between {a['id']} and {b['id']}")

    # Craft techniques: never two that conflict (contract 15).
    techs = getattr(args, "techniques", None)
    if techs is not None:
        import techniques as tq
        r = tq.check(plan, techs)
        n = r["names"]
        rep.gate("technique_conflicts", not r["conflicts"],
                 "; ".join(f"\"{n.get(a, a)}\" conflicts with \"{n.get(b, b)}\"" for a, b in r["conflicts"])
                 if r["conflicts"] else f"{len(tq.plan_technique_ids(plan))} techniques, none in conflict")
        for i in r["not_active"]:
            rep.check(f"technique {i} is not an active technique for this card (retired, or another channel or format)")

    # Energy against the story: beats that usually run high or low.
    for b in plan.get("beats", []):
        s = next((x for x in sc if x["start_s"] - 0.5 <= b["at_s"] < x["end_s"]), None)
        if not s:
            continue
        if b["type"] in ("escalation", "payoff") and s["energy"] <= 2:
            rep.check(f"{s['id']}: energy {s['energy']} at a {b['type']} beat ({fmt_t(b['at_s'])}): does the story really calm here?")

    # Shot length per energy (craft defaults, never gates).
    rows, outside = [], []
    for s in sc:
        lo, hi = SHOT_RANGE.get(int(s["energy"]), SHOT_RANGE[3])
        n = s["end_s"] - s["start_s"]
        shots = max(1, round(n / ((lo + hi) / 2)))
        rows.append(f"{s['id']} {fmt_t(s['start_s'])}–{fmt_t(s['end_s'])} energy {s['energy']} · {n:.0f} s · "
                    f"default shots {lo:g}–{hi:g} s → about {shots} shot(s), {60 / ((lo + hi) / 2):.0f} cuts/min · "
                    f"{s['continuity']['from_previous']} · {s['camera']['move']}")
        if n < lo and s.get("energy", 3) <= 2:
            outside.append(f"{s['id']} is {n:.1f} s at energy {s['energy']} (default {lo:g}–{hi:g} s)")
    for o in outside:
        rep.check(o + ": fine when the plan says why")

    # Plan against the script.
    if lines:
        times = {ln["id"]: ln for ln in lines}
        order = [ln["id"] for ln in lines]
        used = []
        for s in sc:
            for lid in s["script_line_ids"]:
                if lid not in times:
                    rep.check(f"{s['id']}: line {lid} is not in the script")
                used.append(lid)
        missing = [lid for lid in order if lid not in used]
        twice = sorted({lid for lid in used if used.count(lid) > 1})
        if missing:
            rep.check(f"script lines in no scene: {', '.join(missing)}")
        if twice:
            rep.check(f"script lines in more than one scene: {', '.join(twice)}")
        known = [lid for lid in used if lid in times]
        if known != sorted(known, key=order.index):
            rep.check("scenes do not follow the script's line order")
        for s in sc:
            ids = [lid for lid in s["script_line_ids"] if lid in times]
            if not ids:
                continue
            est = times[ids[0]]["start"]
            if abs(est - s["start_s"]) > 3:
                rep.check(f"{s['id']}: starts at {s['start_s']} s in the plan, its first line at {est:.1f} s in the script estimate")
            shown = norm(" ".join([t["text"] for t in s.get("on_screen_text", [])] + s.get("props", [])))
            for lid in ids:
                for mark in times[lid]["tags"]["show"]:
                    words = [w for w in norm(mark).split() if len(w) > 2 or re.search(r"\d", w)]
                    if words and not any(w in shown for w in words):
                        rep.check(f"{s['id']}: show mark \"{mark}\" ({lid}) is not in its on-screen text or props (fine if it is drawn)")

    cont = [s["continuity"]["from_previous"] for s in sc[1:]]
    rep.measures.update({
        "scenes": len(sc), "chapters": len(plan.get("chapters", [])), "length": f"{fmt_t(end)} ({end:.0f} s)",
        "longest_beat_gap_s": round(worst[0], 1),
        "continuous_transitions": f"{sum(c != 'hard_cut' for c in cont)}/{len(cont)}; hard cuts: {hard}",
        "energy_curve": " ".join(f"{s['id']}={s['energy']}" for s in sc),
        "energy_runs": [f"{a}–{b}: energy {e} for {d:.0f} s" for a, b, e, d in runs],
        "scene_rows": rows,
    })
    return rep


# ---------------------------------------------------------------- edits mode

def measure_edits(old_text, new_text, args):
    import difflib
    rep = Report("edits")
    old, _ = parse_script(old_text)
    new, _ = parse_script(new_text)
    o = {ln["id"]: ln for ln in old}
    n = {ln["id"]: ln for ln in new}
    total = sum(len(ln["text"].split()) for ln in old) or 1
    changed_words, rows = 0, []
    for ln in new:
        lid = ln["id"]
        if lid not in o:
            changed_words += len(ln["text"].split())
            rows.append(f'{lid}: (new line) → "{ln["text"]}"')
        elif o[lid]["text"] != ln["text"]:
            a, b = (re.findall(r"[\w$%'’.,-]+", t.lower()) for t in (o[lid]["text"], ln["text"]))
            a, b = [w.strip(".,") for w in a], [w.strip(".,") for w in b]
            for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
                if op != "equal":
                    changed_words += max(i2 - i1, j2 - j1)
            rows.append(f'{lid}: "{o[lid]["text"]}" → "{ln["text"]}"')
    for ln in old:
        if ln["id"] not in n:
            changed_words += len(ln["text"].split())
            rows.append(f'{ln["id"]}: "{ln["text"]}" → (cut)')
    share = changed_words / total
    rep.gate("edit_size", share <= args.max_share,
             f"{changed_words} of {total} words changed ({share * 100:.1f} %; limit {args.max_share * 100:g} %)")
    common_old = [ln["id"] for ln in old if ln["id"] in n]
    common_new = [ln["id"] for ln in new if ln["id"] in o]
    rep.gate("order", common_old == common_new, "line order unchanged" if common_old == common_new
             else "the line order changed (story order must stay)")
    old_all = old_text.lower()
    for ln in new:
        if ln["id"] in o and o[ln["id"]]["text"] == ln["text"]:
            continue
        toks = re.findall(r"\$?\d[\d,.]*%?|(?<=\s)[A-Z][a-z]+", " " + ln["text"])
        fresh = sorted({t for t in toks if t.lower().strip(",.") not in old_all})
        if fresh:
            rep.check(f"{ln['id']}: {', '.join(fresh)} is not in the old script: no new facts (is it in the sources?)")
    rep.measures.update({"changed_lines": len(rows), "edits": rows})
    return rep


# ---------------------------------------------------------------- plan-vs-shots mode

ANIM_TYPES = {"fade", "slide", "scale", "mask", "mask_reveal", "draw_on", "blur", "blur_in", "blur_out", "wipe",
              "morph", "count_up", "typewriter", "pop_scale"}
CUT_TYPES = {"cut", "hard_cut"}
MIN_ANIM_FRAMES = 6
CAMERA_FAMILIES = [
    ("push", r"push|zoom in|dolly in|move in|close in"), ("pull", r"pull|zoom out|dolly out|move out|back out|reveal wide"),
    ("track", r"track|truck|follow"), ("pan", r"\bpan"), ("tilt", r"tilt"), ("orbit", r"orbit|arc"),
    ("crane", r"crane|boom|rise|descend|drop down"), ("hold", r"hold|static|locked"), ("drift", r"drift"),
    ("whip", r"whip"),
]


def camera_family(move):
    m = (move or "").lower()
    return {name for name, pat in CAMERA_FAMILIES if re.search(pat, m)}


def load_shots(paths):
    shots, chapters = [], set()
    for p in paths:
        d = read_json(p)
        if isinstance(d, list):
            d = {"shots": d}
        if d.get("chapter_id"):
            chapters.add(d["chapter_id"])
        for sh in d.get("shots", []):
            sh = dict(sh)
            sh.setdefault("_fps", d.get("fps", 30))
            shots.append(sh)
    return sorted(shots, key=lambda x: x["start_s"]), chapters


def anim_problem(a, kind, allow_with_scene):
    if not isinstance(a, dict) or not a.get("type"):
        return f"no {kind} animation"
    t = str(a["type"]).lower()
    if t == "with_scene" and allow_with_scene:
        return None
    if t not in ANIM_TYPES:
        return f"{kind} '{t}' (not an animation: a pop)"
    if float(a.get("frames", 0)) < MIN_ANIM_FRAMES:
        return f"{kind} '{t}' over {a.get('frames', 0)} frames (at least {MIN_ANIM_FRAMES})"
    if str(a.get("easing", "")).lower() in ("", "linear", "none"):
        return f"{kind} '{t}' not eased"
    return None


REVIEW_KINDS = {"text", "card"}   # what a review comment may change in Animation without going back to Plan
# Quality unlock: Animation may improve the plan's VISUALS (never its story: text, SFX, timing, order). A shot marks
# each change with its reason: "improved": {"camera": "a slow push reads the reveal better", ...}.
IMPROVE_KINDS = ("camera", "transition", "framing", "set", "light")


def improvement_marks(ss):
    """A scene's shots -> ({kind: [(shot id, reason)]}, problems)."""
    marks, problems = {}, []
    for sh in ss:
        imp = sh.get("improved")
        if imp is None:
            continue
        if not isinstance(imp, dict):
            problems.append(f"{sh.get('id')}: improved is an object {{kind: reason}}")
            continue
        for k, why in imp.items():
            if k not in IMPROVE_KINDS:
                problems.append(f"{sh.get('id')}: improved.{k} (only {', '.join(IMPROVE_KINDS)} may change; text, SFX and "
                                "timing follow the plan)")
            elif not isinstance(why, str) or len(why.strip()) < 8:
                problems.append(f"{sh.get('id')}: improved.{k} needs the reason in a few words")
            else:
                marks.setdefault(k, []).append((sh.get("id"), why.strip()))
    return marks, problems


def review_marks(ss):
    """Every changed_by_review mark of a scene's shots -> (valid marks, problems).

    A shot's "changed_by_review": [{"kind": "text" | "card", "planned": "<the plan's exact words>",
    "now": "<the words shown now>" | null (removed), "round": 2, "comment": "<the comment>", "comment_id"}],
    or a text item's own "changed_by_review": {"planned", "round", "comment"} (its text is "now")."""
    found = []
    for sh in ss:
        raw = sh.get("changed_by_review") or []
        found += [(dict(m), sh) for m in (raw if isinstance(raw, list) else [raw])]
        for t in sh.get("texts", []):
            m = t.get("changed_by_review")
            if isinstance(m, dict):
                found.append((dict(m, now=m.get("now", t.get("text"))), sh))
    marks, problems = [], []
    for m, sh in found:
        kind = str(m.get("kind") or "text").lower()
        where = f"{sh.get('id')}: changed_by_review"
        if kind not in REVIEW_KINDS:
            problems.append(f"{where} for a {kind}: only on-screen text and cards change in Animation "
                            "(a story change goes back to Plan)")
            continue
        if not isinstance(m.get("planned"), str) or not m["planned"].strip():
            problems.append(f"{where} names no planned text (\"planned\": the plan's exact words)")
            continue
        try:
            rnd = int(m.get("round"))
        except (TypeError, ValueError):
            rnd = 0
        if rnd < 1 or not str(m.get("comment") or "").strip():
            problems.append(f"{where} \"{m['planned']}\" needs the review round and the comment that asked for it")
            continue
        marks.append(dict(m, round=rnd, kind=kind, shot=sh.get("id")))
    return marks, problems


def measure_plan_vs_shots(plan, shots, chapters):
    rep = Report("plan-vs-shots")
    sc = sorted(plan["scenes"], key=lambda s: s["start_s"])
    scenes = [s for s in sc if not chapters or s.get("chapter_id") in chapters]
    by_scene = {}
    for sh in shots:
        by_scene.setdefault(sh.get("scene_id"), []).append(sh)
    known = {s["id"] for s in sc}

    missing = [s["id"] for s in scenes if s["id"] not in by_scene]
    unknown = sorted({sid for sid in by_scene if sid not in known})
    order = [sh.get("scene_id") for sh in shots]
    seen = []
    for sid in order:
        if not seen or seen[-1] != sid:
            seen.append(sid)
    want = [s["id"] for s in scenes if s["id"] in by_scene]
    rep.gate("scenes", not missing and seen == want,
             (f"scenes with no shots: {', '.join(missing)}. " if missing else "")
             + ("" if seen == want else f"scene order differs: shots {seen} vs plan {want}")
             if missing or seen != want else f"{len(scenes)} scenes, {len(shots)} shots, in the plan's order")
    if unknown:
        rep.check(f"shots for scenes not in the plan: {', '.join(unknown)}")

    trans, cams, texts, sfx, anims, rows = [], [], [], [], [], []
    reviewed, review_bad = [], []     # planned texts a review changed (accepted) / marks that excuse nothing
    improved, improve_bad = [], []    # visual improvements over the plan (accepted, with their reason) / bad marks
    off_plan = {sid: ["no shots"] for sid in missing}   # scene id -> what differs (transition, camera, text, SFX)
    for s in scenes:
        ss = by_scene.get(s["id"], [])
        if not ss:
            continue
        n_before = {"transition": len(trans), "camera": len(cams), "text": len(texts), "sfx": len(sfx)}
        imp, bad_imp = improvement_marks(ss)
        improve_bad += [f"{s['id']} {b}" for b in bad_imp]
        want_t = s["continuity"]["from_previous"]
        first = ss[0].get("transition_in") or {}
        got_t = str(first.get("type", "none")).lower()
        if s is not sc[0] and got_t != want_t:
            why = next((w for sid, w in imp.get("transition", []) if sid == ss[0].get("id")), None)
            if why:
                improved.append(f"{s['id']}: transition {want_t} -> {got_t} ({why.strip()})")
            else:
                trans.append(f"{s['id']}: plan {want_t}, shots {got_t}")
        for sh in ss[1:]:
            t = str((sh.get("transition_in") or {}).get("type", "")).lower()
            if t == "hard_cut":
                trans.append(f"{sh.get('id')}: a hard cut inside {s['id']} (use 'cut' between shots of a scene, or a continuous move)")
        for sh in ss:
            ti = sh.get("transition_in") or {}
            t = str(ti.get("type", "")).lower()
            if t and t not in CUT_TYPES | {"none"} and float(ti.get("frames", 0)) < MIN_ANIM_FRAMES:
                anims.append(f"{sh.get('id')}: transition '{t}' over {ti.get('frames', 0)} frames (at least {MIN_ANIM_FRAMES})")
        fam = camera_family(s["camera"]["move"])
        got = set().union(*(camera_family((sh.get("camera") or {}).get("move")) for sh in ss))
        if fam and not fam & got:
            moves = sorted({(sh.get('camera') or {}).get('move', '') for sh in ss})
            if "camera" in imp:
                improved.append(f"{s['id']}: camera '{s['camera']['move']}' -> {moves} ({imp['camera'][0][1]})")
            else:
                cams.append(f"{s['id']}: plan '{s['camera']['move']}', shots {moves}")
        for k in ("framing", "set", "light"):
            for sid, why in imp.get(k, []):
                improved.append(f"{s['id']} {sid}: {k} ({why})")
        shown = [norm_space(t.get("text", "")) for sh in ss for t in sh.get("texts", [])]
        marks, bad = review_marks(ss)
        review_bad += [f"{s['id']} {b}" for b in bad]
        planned = {norm_space(t["text"]) for t in s.get("on_screen_text", [])}
        for m in marks:
            if norm_space(m["planned"]) not in planned:
                review_bad.append(f"{s['id']} {m['shot']}: changed_by_review \"{m['planned']}\" is not a text "
                                  "the plan has in this scene")
        for t in s.get("on_screen_text", []):
            if norm_space(t["text"]) in shown:
                continue
            m = next((m for m in marks if norm_space(m["planned"]) == norm_space(t["text"])), None)
            if m is None:
                texts.append(f"{s['id']}: \"{t['text']}\"")
            elif m.get("now") and norm_space(m["now"]) not in shown:
                texts.append(f"{s['id']}: \"{t['text']}\" was changed by review to \"{m['now']}\", "
                             "but no shot shows that")
            else:
                what = f"changed to \"{m['now']}\"" if m.get("now") else "removed"
                reviewed.append(f"{s['id']}: \"{t['text']}\" {what} (round {m['round']}: \"{m['comment']}\")")
        shot_sfx = [x for sh in ss for x in sh.get("sfx", [])]
        for cue in s.get("sfx", []):
            words = {w for w in norm(cue["cue"]).split() if len(w) > 3}
            match = next((x for x in shot_sfx if words & set(norm(x.get("cue", "")).split()) or not words), None)
            if match is None:
                sfx.append(f"{s['id']}: \"{cue['cue']}\" at {cue['at_s']} s")
            elif match.get("sound") is None:
                why = f" ({match['reason']})" if match.get("reason") else ""
                sfx.append(f"{s['id']}: \"{cue['cue']}\" left silent{why}: a planned cue always gets a sound "
                           "(an ElevenLabs sound, reused or made)")
            elif match.get("source") in LEGACY_SFX_SOURCES:
                rep.check(f"{s['id']}: SFX \"{cue['cue']}\" is a {match['source']} sound from before contract 17 "
                          "(sound effects now come only from ElevenLabs)")
            elif match.get("source") not in SFX_SOURCES:
                rep.check(f"{s['id']}: SFX \"{cue['cue']}\" says no source (one of {', '.join(SFX_SOURCES)})")
        for sh in ss:
            for kind, items, label in (("text", sh.get("texts", []), "text"), ("element", sh.get("elements", []), "name")):
                for it in items:
                    for which in ("enter", "exit"):
                        p = anim_problem(it.get(which), which, which == "exit")
                        if p:
                            anims.append(f"{sh.get('id')}: {kind} \"{it.get(label, '?')}\" {p}")
        diffs = [k for k, v in (("transition", trans), ("camera", cams), ("text", texts), ("sfx", sfx))
                 if len(v) > n_before[k]]
        if diffs:
            off_plan[s["id"]] = diffs
        lens = [sh["end_s"] - sh["start_s"] for sh in ss]
        lo, hi = SHOT_RANGE.get(int(s["energy"]), SHOT_RANGE[3])
        avg = sum(lens) / len(lens)
        rows.append(f"{s['id']} energy {s['energy']}: {len(ss)} shot(s), average {avg:.1f} s (default {lo:g}–{hi:g} s)")
        if (avg > 2 * hi and len(ss) > 1) or avg < lo / 2:
            rep.check(f"{s['id']}: shots average {avg:.1f} s at energy {s['energy']} (default {lo:g}–{hi:g} s): "
                      "fine when the plan's story_reason says why")
    rep.gate("transitions", not trans, "; ".join(trans) if trans else "every scene change uses the plan's transition")
    rep.gate("camera", not cams, "; ".join(cams) if cams else "every scene has the plan's camera move")
    rep.gate("on_screen_text", not texts, "missing or different: " + "; ".join(texts) if texts
             else "every planned text is there, word for word"
             + (f" (or changed by review: {len(reviewed)})" if reviewed else ""))
    rep.gate("review_changes", not review_bad, "; ".join(review_bad) if review_bad else
             (f"{len(reviewed)} planned text(s) changed by review, each with its round and comment"
              if reviewed else "no planned text changed by review"))
    rep.gate("sfx", not sfx, "missing: " + "; ".join(sfx) if sfx else "every planned SFX cue is there")
    rep.gate("improvements", not improve_bad, "; ".join(improve_bad) if improve_bad else
             (f"{len(improved)} visual improvement(s) over the plan, each with its reason" if improved
              else "no visual change from the plan"))
    rep.gate("no_pops", not anims, "; ".join(anims) if anims else
             f"every text and element enters and exits with an eased animation of ≥ {MIN_ANIM_FRAMES} frames")
    followed = len(scenes) - len(off_plan)
    rep.measures.update({
        "chapters": sorted(chapters) or "all",
        # % of the plan's scenes (in these chapters) whose shots follow the plan:
        # shots present, the planned transition, camera move, every text and every SFX cue.
        "plan_adherence_pct": round(100 * followed / len(scenes), 1) if scenes else None,
        "scenes_off_plan": [f"{sid}: {', '.join(v)}" for sid, v in off_plan.items()],
        "pops": len(anims),   # texts, elements and transitions without an eased animation of >= 6 frames
        "changed_by_review": reviewed,   # planned texts and cards a review comment removed or changed
        "improved": improved,            # visual improvements over the plan (camera, transition, framing, set, light)
        "scenes": rows,
    })
    return rep


def norm_space(t):
    return re.sub(r"\s+", " ", t.strip())


# ---------------------------------------------------------------- render mode

SFX_SOURCES = ("elevenlabs", "reused")                          # contract 17
LEGACY_SFX_SOURCES = ("linked", "library", "freesound", "synth")   # contract 16 and before


def ffmpeg_bin():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        raise SystemExit("ffmpeg not found")


def read_cues(path):
    """Cue sheet (CSV with ID/Start/End columns, or JSON list of {id, start, end}) -> {id: (start, end)}."""
    out = {}
    if path.endswith(".json"):
        for r in read_json(path):
            out[str(r.get("id") or r.get("ID"))] = (float(r.get("start", r.get("start_s"))), float(r.get("end", r.get("end_s"))))
        return out
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            keys = {k.lower().split(" ")[0]: v for k, v in r.items() if k}
            out[keys["id"]] = (float(keys["start"]), float(keys["end"]))
    return out


def video_motion(path, fps=6.0, w=160, h=90):
    import numpy as np
    cmd = [ffmpeg_bin(), "-v", "error", "-i", path, "-vf", f"fps={fps},scale={w}:{h},format=gray",
           "-f", "rawvideo", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    frames = np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.float32)
    diff = np.abs(np.diff(frames, axis=0)).mean(axis=(1, 2))
    hist = np.stack([np.histogram(f, bins=32, range=(0, 256))[0] / f.size for f in frames])
    hd = 0.5 * np.abs(np.diff(hist, axis=0)).sum(axis=1)
    cuts, last = [], -1e9
    for i, (d, x) in enumerate(zip(diff, hd)):
        t = (i + 1) / fps
        if d > 25 and x > 0.3 and t - last >= 0.3:
            cuts.append(t)
            last = t
    return frames.shape[0] / fps, diff, cuts


def gray_frames(path, fps=10.0, w=320, h=180):
    """The video as small gray frames (n, h, w) float32, `fps` a second."""
    import numpy as np
    cmd = [ffmpeg_bin(), "-v", "error", "-i", path, "-vf", f"fps={fps},scale={w}:{h},format=gray", "-f", "rawvideo", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.float32)


def edge_strips(frames, fps=10.0, band=3, inner=12, darker=28.0, flat=6.0, min_s=0.3):
    """Hub batch 3: a dark, flat strip along an edge of the picture (a background plate that does not reach the edge
    while the camera moves). For each frame and side: the outer `band` px (at 320 px wide) much darker than the
    `inner` px next to it, and flat (little detail). -> [(start_s, end_s, side)] lasting at least `min_s`.
    A frame that is dark everywhere (a fade to black) is not a strip."""
    import numpy as np
    sides = {
        "left": (lambda f: f[:, :band], lambda f: f[:, band:band + inner]),
        "right": (lambda f: f[:, -band:], lambda f: f[:, -band - inner:-band]),
        "top": (lambda f: f[:band, :], lambda f: f[band:band + inner, :]),
        "bottom": (lambda f: f[-band:, :], lambda f: f[-band - inner:-band, :]),
    }
    out = []
    for side, (outer, nxt) in sides.items():
        run = None
        for i, f in enumerate(frames):
            o, n = outer(f), nxt(f)
            hit = float(f.mean()) > 20 and float(n.mean()) - float(o.mean()) > darker and float(o.std()) < flat
            t = i / fps
            if hit and run is None:
                run = t
            elif not hit and run is not None:
                if t - run >= min_s:
                    out.append((run, t, side))
                run = None
        if run is not None and len(frames) / fps - run >= min_s:
            out.append((run, len(frames) / fps, side))
    return sorted(out)


def end_black(frames, fps=10.0, level=12.0):
    """Hub batch 3: how many seconds the video ends on black (every frame's mean under `level`)."""
    n = 0
    for f in frames[::-1]:
        if float(f.mean()) >= level:
            break
        n += 1
    return n / fps


ENDING_BLACK_S = 2.0      # pipeline/motion layout.ts ENDING_BLACK_S: every video ends on at least this much black


def find_pops(path, fps=30.0, w=192, h=108, gx=8, gy=6, lasting=20.0, ratio=0.6, global_share=0.6, isolated=0.5):
    """Frames where part of the picture changes in one frame and stays changed.

    For each frame t: c1 = mean |f[t] - f[t-1]| per grid cell, c8 = mean
    |f[t+4] - f[t-4]|. A cell pops when c8 >= `lasting` (a real, lasting
    change), c1 >= `ratio` * c8 (most of it in one frame) and the frames
    either side change much less (each <= `isolated` * c1): a pop is a
    one-frame spike. An animated entrance spreads the change over 6+ frames,
    so c1 stays small; a thin object moving steadily (a lamp post sliding
    past in a tracking shot) changes every frame, so it is no spike.
    -> [(time_s, kind 'local'|'global', (x0, y0, x1, y1) in % of the frame)].
    """
    import collections
    import numpy as np
    cmd = [ffmpeg_bin(), "-v", "error", "-i", path, "-vf", f"fps={fps},scale={w}:{h},format=gray",
           "-f", "rawvideo", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    try:
        return _scan_pops(proc, w, h, gx, gy, lasting, ratio, global_share, fps, isolated)
    finally:
        proc.stdout.close()
        proc.wait()


def _scan_pops(proc, w, h, gx, gy, lasting, ratio, global_share, fps, isolated=0.5):
    import collections
    import numpy as np
    buf = collections.deque(maxlen=9)
    cw, ch = w // gx, h // gy
    out, i = [], 0

    def cells(img):
        return img[: gy * ch, : gx * cw].reshape(gy, ch, gx, cw).mean(axis=(1, 3))

    while True:
        raw = proc.stdout.read(w * h)
        if len(raw) < w * h:
            break
        buf.append(np.frombuffer(raw, np.uint8).astype(np.float32))
        i += 1
        if len(buf) < 9:
            continue
        f = [b.reshape(h, w) for b in buf]
        c1 = cells(np.abs(f[4] - f[3]))
        c8 = cells(np.abs(f[8] - f[0]))
        hit = (c8 >= lasting) & (c1 >= ratio * c8)
        if hit.any():
            near = np.maximum(cells(np.abs(f[3] - f[2])), cells(np.abs(f[5] - f[4])))
            hit &= near <= isolated * c1
        if not hit.any():
            continue
        t = (i - 5) / fps
        ys, xs = np.nonzero(hit)
        kind = "global" if hit.mean() >= global_share else "local"
        box = (100 * xs.min() / gx, 100 * ys.min() / gy, 100 * (xs.max() + 1) / gx, 100 * (ys.max() + 1) / gy)
        if out and t - out[-1][0] <= 3 / fps and out[-1][1] == kind:
            continue
        out.append((round(t, 2), kind, tuple(round(v) for v in box)))
    return out


# ---------------------------------------------------------------- photosensitivity (WCAG 2.3.1, three flashes)

FLASH_MAX_PER_S = 3          # more than three flashes in any 1-second window fails
FLASH_LUM = 0.10             # a transition: relative luminance changes by >= 10 % of the maximum …
FLASH_DARK = 0.80            # … and the darker state is below 0.80
FLASH_RED = 20.0             # a saturated-red transition: (R - G - B) x 320 changes by > 20 (R/(R+G+B) >= 0.8)
FLASH_AREA = 0.10            # "large": the cells changing together cover >= 10 % of the frame (WCAG's 25 % of a
                             # 10-degree field, scaled for a phone or a TV seen close)


def _transitions(v, thr, dark=None):
    """Opposing changes of >= thr in one cell's series (hysteresis from the last extreme). -> [(frame, +1|-1)]."""
    out = []
    lo = hi = float(v[0])
    lo_i = hi_i = 0
    last = 0
    for i in range(1, len(v)):
        x = float(v[i])
        if x > hi:
            hi, hi_i = x, i
        if x < lo:
            lo, lo_i = x, i
        if last <= 0 and x - lo >= thr and (dark is None or lo < dark):
            out.append((i, 1))
            last, hi, hi_i = 1, x, i
        elif last >= 0 and hi - x >= thr and (dark is None or x < dark):
            out.append((i, -1))
            last, lo, lo_i = -1, x, i
    return out


def find_flashes(path, fps=30.0, w=96, h=54, gx=16, gy=9):
    """Large general (luminance) flashes and saturated-red flashes per 1-s window.

    The frame is a gx x gy grid; each cell's mean relative luminance (linear sRGB) and saturated-red value are
    followed frame by frame. A large transition is a moment when cells covering >= FLASH_AREA of the frame change
    together (within 2 frames, the same direction) by >= FLASH_LUM (darker state < FLASH_DARK), or by > FLASH_RED
    in red. A flash is a pair of opposing transitions. -> {"general": [(t, n_flashes)], "red": [...], "max": n,
    "windows": [(start_s, end_s, kind, flashes)]}."""
    import numpy as np
    cmd = [ffmpeg_bin(), "-v", "error", "-i", path, "-vf", f"fps={fps},scale={w}:{h}", "-pix_fmt", "rgb24",
           "-f", "rawvideo", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    n = len(raw) // (w * h * 3)
    if n < 2:
        return {"max": 0, "windows": [], "events": {"general": [], "red": []}}
    cw, ch = w // gx, h // gy
    lum = np.empty((n, gy * gx), np.float32)
    red = np.empty((n, gy * gx), np.float32)
    for i in range(n):
        f = np.frombuffer(raw, np.uint8, w * h * 3, i * w * h * 3).reshape(h, w, 3)[: gy * ch, : gx * cw]
        c = f.astype(np.float32) / 255.0
        lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
        L = 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]
        tot = c.sum(axis=2) + 1e-6
        r = np.where(c[..., 0] / tot >= 0.8, np.maximum(0.0, c[..., 0] - c[..., 1] - c[..., 2]) * 320.0, 0.0)
        lum[i] = L.reshape(gy, ch, gx, cw).mean(axis=(1, 3)).ravel()
        red[i] = r.reshape(gy, ch, gx, cw).mean(axis=(1, 3)).ravel()

    def large_events(series, thr, dark):
        up = np.zeros(series.shape, bool)
        down = np.zeros(series.shape, bool)
        for k in range(series.shape[1]):
            v = series[:, k]
            if float(v.max() - v.min()) < thr:
                continue
            for i, d in _transitions(v, thr, dark):
                (up if d > 0 else down)[i, k] = True
        events = []
        for d, m in ((1, up), (-1, down)):
            near = m.copy()
            for sft in (1, 2):                                  # the same change, a frame or two apart
                near[sft:] |= m[:-sft]
                near[:-sft] |= m[sft:]
            area = near.mean(axis=1)
            i, last = 0, -10
            while i < n:
                if area[i] >= FLASH_AREA:
                    j = i
                    while j + 1 < n and area[j + 1] >= FLASH_AREA:
                        j += 1
                    peak = i + int(np.argmax(area[i:j + 1]))
                    if peak - last > 2:
                        events.append((peak / fps, d))
                        last = peak
                    i = j + 1
                else:
                    i += 1
        return sorted(events)

    out = {"events": {"general": large_events(lum, FLASH_LUM, FLASH_DARK),
                      "red": large_events(red, FLASH_RED, None)}, "windows": [], "max": 0}
    for kind, ev in out["events"].items():
        times = [t for t, _ in ev]
        j = 0
        for i, t in enumerate(times):
            while times[j] < t - 1.0 + 1e-9:
                j += 1
            flashes = (i - j + 1) // 2                        # a flash = a pair of opposing transitions
            out["max"] = max(out["max"], flashes)
            if flashes > FLASH_MAX_PER_S:
                a = round(times[j], 2)
                if out["windows"] and out["windows"][-1][2] == kind and a <= out["windows"][-1][1]:
                    out["windows"][-1] = (out["windows"][-1][0], round(t, 2), kind, max(out["windows"][-1][3], flashes))
                else:
                    out["windows"].append((a, round(t, 2), kind, flashes))
    return out


def region_name(box):
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    v = "top" if cy < 33 else "bottom" if cy > 67 else "middle"
    hz = "left" if cx < 33 else "right" if cx > 67 else "center"
    return f"{v} {hz} (x {x0}–{x1} %, y {y0}–{y1} %)"


def planned_cuts(plan, starts, shots):
    if shots:
        return [sh["start_s"] for sh in shots
                if str((sh.get("transition_in") or {}).get("type", "")).lower() in CUT_TYPES]
    sc = sorted(plan["scenes"], key=lambda s: s["start_s"])
    return [t for s, t in zip(sc, starts) if s["continuity"]["from_previous"] == "hard_cut"]


FAST_CAMERA = {"ramp", "speed_ramp", "whip", "fast"}


def transition_windows(shots, fps=30.0):
    """(start, end) seconds where the shots plan fast change on purpose, so a
    fast change there is not a pop: every animated transition (a push, a
    liquid wipe, a zoom-through, …; cuts get no window), every count-up while
    its digits spin, and every camera move marked as a speed ramp or whip
    (camera.moves[] with at_s, end_s and speed_curve)."""
    wins = []
    for sh in shots or []:
        for t in (sh.get("texts") or []) + (sh.get("elements") or []):
            en = t.get("enter") or {}
            if str(en.get("type", "")).lower() == "count_up" and t.get("at_s") is not None:
                a = float(t["at_s"])
                wins.append((a - 0.1, a + float(en.get("frames") or 36) / fps + 0.2))
        for mv in ((sh.get("camera") or {}).get("moves") or []):
            if str(mv.get("speed_curve", "")).lower() in FAST_CAMERA and mv.get("at_s") is not None:
                wins.append((float(mv["at_s"]) - 0.1, float(mv.get("end_s", mv["at_s"])) + 0.1))
        for key, edge in (("transition_in", "start_s"), ("transition_out", "end_s")):
            tr = sh.get(key) or {}
            typ = str(tr.get("type", "")).lower()
            n = float(tr.get("frames") or 0)
            if n <= 0 or typ in CUT_TYPES or typ in ("none", "with_scene", ""):
                continue
            t = float(sh.get(edge, 0))
            d = n / fps
            # either convention: the transition runs just before or just after the edge
            wins.append((t - d - 0.1, t + d + 0.15))
    return wins


def read_words(path):
    """VO word timings -> sorted [(normalized word, start_s, end_s)].

    Accepts a list of {text|word, start, end}, {"words": [...]}, or per line
    {"L001": {"at": 1.0, "words": [...]}} (the pipeline/motion vo.json shape).
    Times are seconds from the start of the video."""
    d = read_json(path)
    items = []
    if isinstance(d, dict) and isinstance(d.get("words"), list):
        items = d["words"]
    elif isinstance(d, dict):
        for v in d.values():
            if isinstance(v, dict) and isinstance(v.get("words"), list):
                items += v["words"]
            elif isinstance(v, list):
                items += v
    elif isinstance(d, list):
        items = d
    out = []
    for w in items:
        t = word_key(str(w.get("text", w.get("word", ""))))
        if t:
            out.append((t, float(w["start"]), float(w.get("end", w["start"]))))
    return sorted(out, key=lambda x: x[1])


def word_key(t):
    """A word to compare: lower case, letters and digits of ANY script with their vowel signs (16 Dec 2026: the
    a-z only key dropped every Bangla letter, so no Bangla text ever matched its spoken word), and $ %."""
    import unicodedata
    t = unicodedata.normalize("NFC", str(t).lower())
    return "".join(ch for ch in t if ch in "$%" or unicodedata.category(ch)[0] in "LMN")


STOP = {"the", "a", "an", "and", "or", "of", "to", "in", "on", "at", "for", "is", "it", "its", "was", "by", "with"}


def text_on_word(shots, words, tol=0.3, window=6.0):
    """Each on-screen text (shots.json texts with at_s) against the VO word it
    shows. The anchor is the text's first word that is spoken within `window`
    s of the text (stop words skipped when the text has others); its nearest
    occurrence is the spoken word. -> (off [desc], unmatched [desc], texts)."""
    off, unmatched, n = [], [], 0
    for sh in shots:
        for t in sh.get("texts") or []:
            if t.get("at_s") is None or not t.get("text"):
                continue
            n += 1
            at = float(t["at_s"])
            toks = [word_key(x) for x in str(t["text"]).split()]
            toks = [x for x in toks if x]
            content = [x for x in toks if x not in STOP] or toks
            best = None
            for tok in content:
                bare = tok.strip("$%")
                near = [w for w in words if (w[0] == tok or (bare and w[0].strip("$%") == bare))
                        and abs(w[1] - at) <= window]
                if near:
                    best = min(near, key=lambda w: abs(w[1] - at))
                    break
            label = f"\"{t['text']}\" at {fmt_t(at)}"
            if best is None:
                unmatched.append(label)
            elif abs(at - best[1]) > tol:
                off.append(f"{label} ({at - best[1]:+.2f} s from \"{best[0]}\" at {fmt_t(best[1])})")
    return off, unmatched, n


def measure_render(path, plan, args):
    rep = Report("render")
    dur, diff, cuts = video_motion(path, args.fps)
    fps = args.fps
    sc = sorted(plan["scenes"], key=lambda s: s["start_s"])
    plan_end = max(s["end_s"] for s in sc)
    cues = read_cues(args.cues) if args.cues else None
    starts = []
    for s in sc:
        if cues and any(l in cues for l in s["script_line_ids"]):
            starts.append(min(cues[l][0] for l in s["script_line_ids"] if l in cues))
        else:
            starts.append(s["start_s"] * dur / plan_end)
    starts[0] = 0.0
    bounds = list(zip(starts, starts[1:] + [dur]))
    still_thr, freeze_thr = 0.6, 0.15
    rows, frozen, contra, off_energy = [], [], [], []
    for s, (a, b) in zip(sc, bounds):
        i0, i1 = int(a * fps), max(int(a * fps) + 1, int(b * fps))
        d = diff[i0:i1]
        n_cuts = sum(a <= c < b for c in cuts)
        mins = max(b - a, 1e-6) / 60
        longest_still = longest_frozen = run_s = run_f = 0
        for x in d:
            run_s = run_s + 1 if x < still_thr else 0
            run_f = run_f + 1 if x < freeze_thr else 0
            longest_still = max(longest_still, run_s)
            longest_frozen = max(longest_frozen, run_f)
        ls, lf = longest_still / fps, longest_frozen / fps
        motion = float(d.mean()) if len(d) else 0.0
        e = int(s["energy"])
        lo, hi = SHOT_RANGE.get(e, SHOT_RANGE[3])
        rows.append(f"{s['id']} {fmt_t(a)}–{fmt_t(b)} energy {e}: {n_cuts} cuts ({n_cuts / mins:.0f}/min; "
                    f"default {60 / hi:.0f}–{60 / lo:.0f}/min) · motion {motion:.2f} · longest still {ls:.1f} s")
        held = s["camera"].get("speed_curve") == "hold" or "hold" in s["camera"].get("move", "").lower()
        fits = True   # the scene's measured motion fits the plan's energy (energy_match_pct)
        if lf >= 4 and not held:
            frozen.append(f"{s['id']} ({fmt_t(a)}–{fmt_t(b)}): {lf:.1f} s with no motion at all; the plan does not hold here")
            fits = False
        if e >= 4 and ls >= 10:
            contra.append(f"{s['id']} ({fmt_t(a)}–{fmt_t(b)}): energy {e} in the plan, {ls:.1f} s without motion")
            fits = False
        elif e >= 4 and motion < still_thr and b - a >= 4:
            rep.check(f"{s['id']}: energy {e} in the plan but almost no motion (mean {motion:.2f})")
            fits = False
        if e <= 2 and n_cuts / mins > 2 * 60 / lo and n_cuts >= 3:
            rep.check(f"{s['id']}: energy {e} in the plan but {n_cuts / mins:.0f} cuts/min (a review note at most)")
            fits = False
        if not fits:
            off_energy.append(s["id"])
    rep.gate("frozen", not frozen, "; ".join(frozen) if frozen else "no frozen stretch the plan did not ask for")

    # hub batch 3: no dark strip at the frame's edges (a plate that does not reach the edge), a long enough black end
    small = gray_frames(path, 10.0)
    strips = edge_strips(small, 10.0)
    rep.gate("edge_strips", not strips,
             "a dark strip at the frame's edge: " + ", ".join(f"{side} {fmt_t(a)}–{fmt_t(b)}" for a, b, side in strips[:10])
             + " (draw the background bigger: overscan, or keep the camera inside it)" if strips
             else "no dark strip at the frame's edges")
    # 4 Dec 2026: no empty frame (only its background, or one line of text) for more than 1 s
    import frame_check
    empty = frame_check.check_video(path)
    rep.gate("empty_frames", not empty,
             "empty frames at " + ", ".join(f"{fmt_t(e['start_s'])}–{fmt_t(e['end_s'])}" for e in empty[:10])
             + " (put the shot's subject on screen there)" if empty else "no empty frame")
    black = end_black(small, 10.0)
    if getattr(args, "short", False):
        rep.measures["end_black_s"] = round(black, 2)
    else:
        rep.gate("end_black", black >= ENDING_BLACK_S - 0.05,
                 f"the video ends on {black:.1f} s of black (at least {ENDING_BLACK_S:g} s: <EndHold />)")

    shots = load_shots(args.shots)[0] if args.shots else None
    cut_times = planned_cuts(plan, starts, shots)
    tol = 0.2 if shots else 0.6
    wins = transition_windows(shots, fps)
    pops, unplanned = [], []
    for t, kind, box in find_pops(path):
        if any(a <= t <= b for a, b in wins):
            continue
        if kind == "global":
            if any(abs(t - c) <= tol for c in cut_times):
                continue
            if shots:
                pops.append(f"{fmt_t(t)} whole frame (a cut no shot plans)")
            else:
                unplanned.append(t)
        else:
            pops.append(f"{fmt_t(t)} {region_name(box)}")
    rep.gate("pops", not pops, f"{len(pops)} pop(s): " + "; ".join(pops[:20]) if pops
             else "no element appears or vanishes in a single frame")
    if unplanned:
        rep.check("whole-frame changes away from the plan's hard cuts at " + ", ".join(fmt_t(t) for t in unplanned[:20])
                  + " (cuts between shots of a scene are fine; pass --shots to check them exactly)")
    if shots:
        found = [c for c in cuts]
        for c in cut_times:
            if c > 0.1 and not any(abs(c - x) <= 0.3 for x in found):
                rep.check(f"shots.json plans a cut at {fmt_t(c)}; none seen in the render")
    rep.gate("energy_contradiction", not contra, "; ".join(contra) if contra else "no clear contradiction with the plan's energy")

    fl = find_flashes(path)
    bad = [f"{fmt_t(a)}–{fmt_t(b)}: {k} {'saturated-red' if kind == 'red' else 'large'} flashes in a second"
           for a, b, kind, k in fl["windows"]]
    rep.gate("photosensitivity", not bad,
             f"more than {FLASH_MAX_PER_S} flashes in a second (WCAG 2.3.1): " + "; ".join(bad[:20])
             + ". Slow them to at most 3 a second, shrink the flashing area, lower the contrast, or replace the "
               "strobe with a soft pulse" if bad
             else f"at most {fl['max']} large or saturated-red flash(es) in any second (the limit is {FLASH_MAX_PER_S})")

    off_word = None
    if shots and getattr(args, "words", None):
        off, unmatched, n = text_on_word(shots, read_words(args.words), args.text_tol)
        off_word = len(off)
        rep.gate("text_on_word", not off, f"{len(off)} of {n} on-screen texts more than {args.text_tol:g} s off their "
                 "spoken word: " + "; ".join(off[:20]) if off
                 else f"{n - len(unmatched)} on-screen texts within {args.text_tol:g} s of their spoken word")
        for u in unmatched[:20]:
            rep.check(f"text {u}: no spoken word found near it (a label nobody says is fine; check it by eye)")
    else:
        rep.check("text on its spoken word not measured: pass --shots and --words (the VO word timings)")

    rep.measures.update({
        "duration_s": round(dur, 1), "cuts": len(cuts), "cuts_per_minute": round(len(cuts) / max(dur / 60, 1e-6), 1),
        "scene_times_from": "the VO cue sheet" if cues else "the plan, scaled to the video",
        "pops": len(pops), "frozen": len(frozen), "text_off_word": off_word,
        "flashes_max_per_s": fl["max"],
        # % of scenes whose measured motion fits the plan's energy: no unplanned freeze,
        # no contradiction, no near-stillness at energy 4-5, no cut storm at energy 1-2.
        "energy_match_pct": round(100 * (len(sc) - len(off_energy)) / len(sc), 1) if sc else None,
        "scenes_off_energy": off_energy,
        "scenes": rows,
    })
    return rep


# ---------------------------------------------------------------- audio mode

def load_audio(path, sr=44100, channels=False):
    """Decode to float. Mono is the plain average of the channels: ffmpeg's
    own `-ac 1` sums them at -3 dB, which reads centered sound 3 dB hot.
    channels=True returns the samples per channel (n, channels) for the clipping check.
    The channel count comes from the WAV header ffmpeg writes to the pipe, so no
    ffprobe is needed (setup.sh's fallback, imageio's ffmpeg, comes without one)."""
    import numpy as np
    raw = subprocess.run([ffmpeg_bin(), "-v", "error", "-i", path, "-vn", "-ar", str(sr), "-c:a", "pcm_f32le",
                          "-f", "wav", "-"], capture_output=True, check=True).stdout
    ch, data = _wav_channels_and_data(raw)
    x = np.frombuffer(data[:len(data) // 4 * 4], np.float32).astype(np.float64)
    x = x[:len(x) // ch * ch].reshape(-1, ch)
    return x if channels else x.mean(axis=1)


def _wav_channels_and_data(raw):
    """A WAV written to a pipe -> (channels, the data bytes). The data chunk's size
    is a placeholder on a pipe, so the data is everything after its header."""
    if raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise ValueError("ffmpeg did not write a WAV")
    pos, ch = 12, None
    while pos + 8 <= len(raw):
        cid, size = raw[pos:pos + 4], int.from_bytes(raw[pos + 4:pos + 8], "little")
        if cid == b"fmt ":
            ch = int.from_bytes(raw[pos + 10:pos + 12], "little")
        elif cid == b"data":
            if not ch:
                raise ValueError("WAV without a channel count")
            return ch, raw[pos + 8:]
        pos += 8 + size + (size & 1)
    raise ValueError("WAV without audio data")


def ebur128(path):
    r = subprocess.run([ffmpeg_bin(), "-hide_banner", "-nostats", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    summary = r[r.rfind("Summary:"):] if "Summary:" in r else r
    i = re.search(r"I:\s*(-?[\d.]+|-inf)\s*LUFS", summary)
    p = re.search(r"Peak:\s*(-?[\d.]+|-inf)\s*dBFS", summary)
    f = lambda m: float(m.group(1)) if m and m.group(1) != "-inf" else float("-inf")
    return f(i), f(p)


def short_db(x, sr, win=0.4, hop=0.1):
    import numpy as np
    n, h = int(win * sr), int(hop * sr)
    if len(x) < n:
        x = np.pad(x, (0, n - len(x)))
    idx = np.arange(0, len(x) - n + 1, h)
    cs = np.concatenate([[0.0], np.cumsum(x * x)])
    rms = np.sqrt((cs[idx + n] - cs[idx]) / n)
    return 20 * np.log10(rms + 1e-9), idx / sr + win / 2


def hf_ratio(x, sr, cut=9000.0, win=2048, hop=1024):
    import numpy as np
    if len(x) < win:
        x = np.pad(x, (0, win - len(x)))
    frames = np.lib.stride_tricks.sliding_window_view(x, win)[::hop] * np.hanning(win)
    spec = np.abs(np.fft.rfft(frames, axis=1)) ** 2
    freqs = np.fft.rfftfreq(win, 1 / sr)
    hi = spec[:, freqs >= cut].sum(axis=1)
    tot = spec[:, freqs >= 40].sum(axis=1) + 1e-18
    level = 10 * np.log10(tot / (win * win / 4) + 1e-18)
    return hi / tot, level, (np.arange(len(frames)) * hop + win / 2) / sr


def events(times, mask, min_gap=0.3):
    out = []
    for t, m in zip(times, mask):
        if m:
            if out and t - out[-1][1] <= min_gap:
                out[-1][1] = t
            else:
                out.append([t, t])
    return out


def onsets(x, sr, thr_db=-45.0):
    import numpy as np
    db, t = short_db(x, sr, win=0.05, hop=0.025)
    out, active, quiet = [], False, 0
    for v, tt in zip(db, t):
        if v > thr_db and not active:
            out.append(float(tt))
            active, quiet = True, 0
        elif v <= thr_db - 6:
            quiet += 1
            if quiet >= 6:
                active = False
    return out


def _low_band(x, sr, cut=250.0):
    from scipy.signal import butter, sosfiltfilt
    return sosfiltfilt(butter(2, cut, "low", fs=sr, output="sos"), x)


def _sfx_file_gates(rep, cues, cues_path):
    """Hub batch 3: every processed SFX starts and ends in a fade (no cut without one) and a bed covers its scene."""
    import numpy as np
    base = os.path.dirname(os.path.abspath(cues_path))
    unfaded, short = [], []
    seen = 0
    for c in cues:
        f = c.get("file")
        if not f:
            continue
        path = next((p for p in (f, os.path.join(base, f), os.path.join(REPO, f)) if os.path.exists(p)), None)
        if not path:
            continue
        seen += 1
        x = load_audio(path, 44100)
        if not len(x):
            continue
        pk = float(np.abs(x).max()) or 1.0
        head = float(np.sqrt(np.mean(x[: 44] ** 2))) / pk            # the first 1 ms
        tail = float(np.sqrt(np.mean(x[-220:] ** 2))) / pk           # the last 5 ms
        if head > 0.05 or tail > 0.02:
            unfaded.append(f'"{c.get("cue") or c.get("name")}" at {fmt_t(c.get("at_s", 0))}')
        if c.get("kind") == "ambience" and c.get("until_s") is not None:
            need = float(c["until_s"]) - float(c.get("at_s", 0))
            if len(x) / 44100 < need - 0.1:
                short.append(f'"{c.get("cue") or c.get("name")}" ({len(x) / 44100:.1f} s of {need:.1f} s)')
    if seen:
        rep.gate("sfx_fades", not unfaded, "no fade in or out on " + ", ".join(unfaded[:8]) if unfaded
                 else f"all {seen} SFX ease in and out (no cut without a fade)")
        rep.gate("beds_cover_scene", not short, "a bed stops before its scene ends: " + ", ".join(short[:8]) if short
                 else "every bed covers its scene")


def measure_audio(path, args):
    import numpy as np
    rep = Report("audio")
    sr = 44100
    per_channel = load_audio(path, sr, channels=True)
    mix = per_channel.mean(axis=1)
    integ, tp = ebur128(path)
    target, tol = args.lufs, 1.0
    rep.gate("loudness", abs(integ - target) <= tol, f"{integ:.1f} LUFS integrated (target {target:g} ± {tol:g})")
    rep.gate("true_peak", tp <= -1.0, f"{tp:.1f} dBTP (≤ -1.0)")

    clipped = np.abs(per_channel) >= 0.999                                        # per channel
    runs = int(np.sum(clipped[2:] & clipped[1:-1] & clipped[:-2]))
    rep.gate("clipping", runs == 0, f"{runs} runs of 3+ samples at full scale" if runs else "no clipping")

    # Harsh highs: the SFX stem when given (that is where harshness comes from), else the mix.
    src, name = (load_audio(args.sfx, sr), "SFX stem") if args.sfx else (mix, "mix")
    ratio, level, t = hf_ratio(src, sr)
    peak_level = float(level.max()) if len(level) else -120
    thr = 0.35 if args.sfx else 0.5
    harsh = events(t, (ratio > thr) & (level > max(peak_level - 20, -45)))
    rep.gate("harsh_highs", not harsh,
             f"{len(harsh)} harsh moment(s) in the {name} (energy above 9 kHz > {int(thr * 100)} %): "
             + ", ".join(fmt_t(a) for a, _ in harsh[:12]) if harsh else f"no harsh high-frequency peaks in the {name}")

    if args.vo and args.sfx:
        vo = load_audio(args.vo, sr)
        sfx = src
        n = max(len(vo), len(sfx))
        vo, sfx = np.pad(vo, (0, n - len(vo))), np.pad(sfx, (0, n - len(sfx)))
        vdb, tt = short_db(vo, sr)
        sdb, _ = short_db(sfx, sr)
        voiced = vdb > -40
        speech_level = float(np.median(vdb[voiced])) if voiced.any() else -20.0
        speech = vdb > speech_level - 15      # clearly speaking (not a breath or a fade)
        louder = events(tt, (sdb > -50) & (sdb > np.where(speech, vdb, speech_level)))
        rep.gate("sfx_under_voice", not louder,
                 "SFX louder than the voice at " + ", ".join(fmt_t(a) for a, _ in louder[:12]) if louder
                 else f"no SFX louder than the voice (speech level {speech_level:.1f} dBFS short-term)")
        # hub batch 3: a gate, not a hint — SFX at least 8 dB under the voice while someone speaks and 6 dB under
        # the speech level between lines, in every 400 ms window (tools/mixdown.py mix aims for 10 and 8)
        close = events(tt, (sdb > -50) & (sdb > np.where(speech, vdb - 8, speech_level - 6)))
        rep.gate("sfx_margin", not close,
                 "SFX within 8 dB of the voice (6 dB of the speech level between lines) at "
                 + ", ".join(fmt_t(a) for a, _ in close[:12]) + ": mix again with tools/mixdown.py mix (its sidechain)"
                 if close else "SFX at least 8 dB under the voice in every window")
        low = _low_band(sfx, sr)
        ldb, _ = short_db(low, sr)
        lows = events(tt, (ldb > -50) & (ldb + 6 > np.where(speech, vdb - 8, speech_level - 6)))
        rep.gate("sfx_low_under_voice", not lows,
                 "a thump or rumble (under 250 Hz) sits over the voice at " + ", ".join(fmt_t(a) for a, _ in lows[:12])
                 if lows else "no thump or rumble over the voice (the band under 250 Hz, +6 dB)")
        rep.measures["speech_level_dbfs"] = round(speech_level, 1)
    elif args.vo or args.sfx:
        rep.check("pass both --vo and --sfx (the mix stems) to check SFX against the voice")
    # hub batch 3: the music stem never over the voice (6 dB under it while someone speaks, under the speech level between lines)
    if args.vo and getattr(args, "music", None):
        vo_m = load_audio(args.vo, sr)
        mus = load_audio(args.music, sr)
        n = max(len(vo_m), len(mus))
        vo_m, mus = np.pad(vo_m, (0, n - len(vo_m))), np.pad(mus, (0, n - len(mus)))
        vdb2, tt2 = short_db(vo_m, sr)
        mdb, _ = short_db(mus, sr)
        voiced2 = vdb2 > -40
        sl = float(np.median(vdb2[voiced2])) if voiced2.any() else -20.0
        sp2 = vdb2 > sl - 15
        over = events(tt2, (mdb > -55) & (mdb > np.where(sp2, vdb2 - 6, sl - 6)))
        rep.gate("music_under_voice", not over, "music within 6 dB of the voice at " + ", ".join(fmt_t(a) for a, _ in over[:12])
                 if over else "the music sits under the voice everywhere")
    else:
        rep.check("no stems given: SFX-under-voice not checked (pass --vo and --sfx from tools/mixdown.py mix)")

    if args.sfx_cues:
        cue_list = read_json(args.sfx_cues)
        # a bed (rain, room tone) plays under the scene: it is not a hit, so it does not count for density
        times = sorted(float(c.get("at_s", c.get("at"))) for c in cue_list if c.get("kind") != "ambience")
        _sfx_file_gates(rep, cue_list, args.sfx_cues)
    elif args.sfx:
        times = onsets(src, sr)
    else:
        times = None
    if times is not None:
        win, most = 8.0, 0
        worst = None
        for i, a in enumerate(times):
            k = sum(1 for b in times[i:] if b < a + win)
            if k > most:
                most, worst = k, a
        rep.gate("sfx_density", most <= win, f"at most {most} SFX in any {win:g} s"
                 + (f" (from {fmt_t(worst)})" if worst is not None else "") + f" (limit about 1 per second)")
        rep.measures["sfx_count"] = len(times)
        rep.measures["sfx_per_min"] = round(len(times) / max(len(mix) / sr / 60, 1e-6), 2)

    db, tt = short_db(mix, sr, win=0.1, hop=0.05)
    quiet = db < -50
    sil, start = [], None
    for v, x in zip(quiet, tt):
        if v and start is None:
            start = x
        elif not v and start is not None:
            sil.append((start, x))
            start = None
    if start is not None:
        sil.append((start, tt[-1] + 0.05))
    dur = len(mix) / sr
    # hub batch 3: the last 2 s fade every sound to silence (no sound cut by the end of the file)
    end_db, _ = short_db(mix[-int(min(dur, 2.5) * sr):], sr, win=0.1, hop=0.05)
    last = float(end_db[-1]) if len(end_db) else -120.0
    first = float(end_db[: max(1, len(end_db) // 5)].max()) if len(end_db) else -120.0
    rep.gate("end_fade", last < -45 or first < -50,
             f"the last 2 s fade to silence (last 100 ms at {last:.0f} dBFS)" if (last < -45 or first < -50)
             else f"the video ends on sound ({last:.0f} dBFS in its last 100 ms): mix with --end-fade 2")
    lead = next((b - a for a, b in sil if a <= 0.1), 0.0)
    tail = next((b - a for a, b in sil if b >= dur - 0.1), 0.0)
    rep.gate("dead_air", lead <= 0.5 and tail <= 1.5,
             f"silence at the start {lead:.1f} s (≤ 0.5), at the end {tail:.1f} s (≤ 1.5)")
    middle = [(a, b) for a, b in sil if b - a >= 1.5 and a > 0.1 and b < dur - 0.1]
    for a, b in middle:
        rep.check(f"silence {fmt_t(a)}–{fmt_t(b)} ({b - a:.1f} s): unwanted unless the plan has a pause here")
    rep.measures.update({"duration_s": round(dur, 1), "integrated_lufs": round(integ, 1), "true_peak_dbtp": round(tp, 1),
                         "silences_over_1_5s": [f"{fmt_t(a)}–{fmt_t(b)}" for a, b in middle]})
    return rep


# ---------------------------------------------------------------- scorecard mode

SCORECARD_MAX_CHARS = 190_000   # the Hub takes metrics up to 200,000 characters of JSON


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return None
    return v


def build_scorecard(reports, episode_id, version, cues=None):
    """measure.py --json reports (any of script, plan, plan-vs-shots, render,
    audio) -> the save_scorecard arguments (contract 13, section 7)."""
    by_mode = {}
    for r in reports:
        if not isinstance(r, dict) or "mode" not in r or "gates" not in r:
            raise ValueError("not a measure.py --json report")
        by_mode[r["mode"]] = r
    m = {k: (by_mode[k].get("measures") or {}) if k in by_mode else None
         for k in ("script", "plan", "plan-vs-shots", "render", "audio")}
    key, sources = {}, {}

    hook = next((x for x in (m["script"], m["plan"]) if x and "first_question_s" in x), None)
    if hook is not None:
        q, p = hook.get("first_question_s"), hook.get("promise_s")
        lines = hook.get("hook_lines") or {}
        sources["hook"] = "script estimate"
        if cues:
            ql, pl = hook.get("first_question_line"), hook.get("promise_line")
            if ql in cues and ql in lines:
                (cs, ce), est = cues[ql], lines[ql]
                span = est["end"] - est["start"]
                frac = (est["question_at"] - est["start"]) / span if span > 0 else 1.0
                q = cs + frac * (ce - cs)
                sources["hook"] = "VO cue sheet"
            if pl in cues:
                p = cues[pl][1]
        key["hook_question_s"] = round(q, 2) if _num(q) is not None else None
        key["hook_promise_s"] = round(p, 2) if _num(p) is not None else None
    gap_from = m["plan"] if m["plan"] and "longest_beat_gap_s" in m["plan"] else m["script"]
    if gap_from and "longest_beat_gap_s" in gap_from:
        key["longest_beat_gap_s"] = _num(gap_from["longest_beat_gap_s"])
    pops = [int(x["pops"]) for x in (m["render"], m["plan-vs-shots"]) if x and _num(x.get("pops")) is not None]
    if pops:
        key["pops"] = max(pops)   # both often see the same pop: the larger count, never the sum
    if m["render"]:
        r = m["render"]
        if "frozen" in r:
            key["frozen_frames"] = int(r["frozen"])
        if "text_off_word" in r:
            key["text_off_word"] = int(r["text_off_word"]) if _num(r["text_off_word"]) is not None else None
        if "energy_match_pct" in r:
            key["energy_match_pct"] = _num(r["energy_match_pct"])
    if m["plan-vs-shots"] and "plan_adherence_pct" in m["plan-vs-shots"]:
        key["plan_adherence_pct"] = _num(m["plan-vs-shots"]["plan_adherence_pct"])
    if m["audio"]:
        a = m["audio"]
        for src, dst in (("integrated_lufs", "loudness_lufs"), ("true_peak_dbtp", "true_peak_dbtp"),
                         ("sfx_per_min", "sfx_per_min")):
            if src in a:
                key[dst] = _num(a[src])

    passed, failed, gates = [], [], []
    for mode, r in by_mode.items():
        for g in r["gates"]:
            name = f"{mode}.{re.sub(r'[^A-Za-z0-9_-]+', '_', g['name']).strip('_')}"[:80]
            gates.append({"name": name, "ok": bool(g["ok"]), "detail": str(g.get("detail", ""))[:2000]})
            (passed if g["ok"] else failed).append(name)
    failed = sorted(set(failed))
    passed = sorted(set(passed) - set(failed))

    metrics = {"key": key, "gates": gates, "reports": by_mode, "sources": sources}
    if len(json.dumps(metrics)) > SCORECARD_MAX_CHARS:     # long videos: drop the per-line rows first
        metrics["reports"] = {k: {**v, "measures": {mk: mv for mk, mv in (v.get("measures") or {}).items()
                                                    if not isinstance(mv, list)}}
                              for k, v in by_mode.items()}
    if len(json.dumps(metrics)) > SCORECARD_MAX_CHARS:
        del metrics["reports"]
    return {"episode_id": episode_id, "version": version, "metrics": metrics,
            "gates_passed": passed, "gates_failed": failed}


# ---------------------------------------------------------------- main

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="mode", required=True)

    def gate_flags(p):
        p.add_argument("--dna", help="get_channel JSON (or the DNA object)")
        p.add_argument("--wpm", type=float)
        p.add_argument("--question-by", dest="question_by", type=float)
        p.add_argument("--promise-by", dest="promise_by", type=float)
        p.add_argument("--cold-open-max", dest="cold_open_max", type=float)
        p.add_argument("--beat-gap", dest="beat_gap", type=float)
        p.add_argument("--length", type=parse_range, help="MIN-MAX seconds")
        p.add_argument("--json")

    p = sub.add_parser("script")
    p.add_argument("script")
    p.add_argument("--short", action="store_true", help="a Short: no promise needed, at most 60 s")
    gate_flags(p)
    p = sub.add_parser("plan")
    p.add_argument("plan")
    p.add_argument("--script")
    p.add_argument("--techniques", help="get_episode JSON (its techniques with conflicts_with)")
    gate_flags(p)
    p = sub.add_parser("edits")
    p.add_argument("old")
    p.add_argument("new")
    p.add_argument("--max-share", dest="max_share", type=float, default=0.05)
    p.add_argument("--json")
    p = sub.add_parser("plan-vs-shots")
    p.add_argument("plan")
    p.add_argument("shots", nargs="+")
    p.add_argument("--json")
    p = sub.add_parser("render")
    p.add_argument("video")
    p.add_argument("--plan", required=True)
    p.add_argument("--cues", help="VO cue sheet (CSV or JSON) with line ids")
    p.add_argument("--shots", nargs="+", help="Animation's shots.json files")
    p.add_argument("--words", help="VO word timings (JSON) for text on its spoken word")
    p.add_argument("--text-tol", dest="text_tol", type=float, default=0.3,
                   help="seconds a text may sit off its spoken word (default 0.3)")
    p.add_argument("--fps", type=float, default=6.0)
    p.add_argument("--short", action="store_true", help="a Short (it loops): the 2 s black ending is not required")
    p.add_argument("--json")
    p = sub.add_parser("audio")
    p.add_argument("mix")
    p.add_argument("--vo")
    p.add_argument("--sfx")
    p.add_argument("--sfx-cues", dest="sfx_cues")
    p.add_argument("--music", help="the music stem (tools/mixdown.py mix): never over the voice")
    p.add_argument("--lufs", type=float, default=-14.0)
    p.add_argument("--json")
    p = sub.add_parser("scorecard")
    p.add_argument("reports", nargs="+", help="measure.py --json reports (script, plan, plan-vs-shots, render, audio)")
    p.add_argument("--episode-id", dest="episode_id", required=True)
    p.add_argument("--version", type=int, required=True, help="the review version (V-number) measured")
    p.add_argument("--cues", help="VO cue sheet: hook times from the real voice-over instead of the estimate")
    p.add_argument("--json", required=True, help="where to write the save_scorecard JSON")
    args = ap.parse_args(argv)

    if args.mode == "scorecard":
        try:
            card = build_scorecard([read_json(r) for r in args.reports], args.episode_id, args.version,
                                   read_cues(args.cues) if args.cues else None)
        except (KeyError, ValueError, TypeError) as e:
            print(f"measure scorecard: bad input: {e!r}", file=sys.stderr)
            return 2
        write_json(args.json, card)
        k = card["metrics"]["key"]
        print(f"scorecard V{args.version}: " + ", ".join(f"{n} {v}" for n, v in k.items()))
        print(f"gates passed {len(card['gates_passed'])}, failed {len(card['gates_failed'])}"
              + (": " + ", ".join(card["gates_failed"]) if card["gates_failed"] else ""))
        return 0

    rules, applied, unused = {}, [], []
    if getattr(args, "dna", None):
        rules, applied, unused = dna_rules(find_dna(read_json(args.dna)))
    try:
        if args.mode == "script":
            rep, _ = measure_script(read_text(args.script), args, rules=rules)
        elif args.mode == "plan":
            if args.techniques:
                import techniques as tq
                args.techniques = tq.techniques_of(read_json(args.techniques))
            rep = measure_plan(load_plan(args.plan), args, rules,
                               read_text(args.script) if args.script else None)
        elif args.mode == "edits":
            rep = measure_edits(read_text(args.old), read_text(args.new), args)
        elif args.mode == "plan-vs-shots":
            shots, chapters = load_shots(args.shots)
            rep = measure_plan_vs_shots(load_plan(args.plan), shots, chapters)
        elif args.mode == "render":
            rep = measure_render(args.video, load_plan(args.plan), args)
        else:
            rep = measure_audio(args.mix, args)
    except (KeyError, ValueError, TypeError) as e:
        print(f"measure {args.mode}: bad input: {e!r}", file=sys.stderr)
        return 2
    if applied or unused:
        rep.measures["dna_rules_applied"] = applied
        rep.measures["dna_lines_to_read"] = unused
    print(rep.text())
    if args.json:
        write_json(args.json, rep.json())
    return 0 if rep.ok else 1


if __name__ == "__main__":
    sys.exit(main())
