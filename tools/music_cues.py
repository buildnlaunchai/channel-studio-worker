#!/usr/bin/env python3
"""Music cues (hub batch 3, phase 5): at most 3 moods per video, one 60-second ElevenLabs loop per mood.

    python3 tools/music_cues.py plan work/plan/save.json --length S [--write]     # the cue list from the plan's moods
    python3 tools/music_cues.py check work/music/music.json [--length S]         # <= 3 tracks, cues in order, no gaps
    python3 tools/music_cues.py loops work/music/music.json --channel CH --out-dir work/music [--episode-id EP]
            [--redo T2 --exclude <sound id> --note "…"] [--feel "…"] [--out work/music/loops.json]
    python3 tools/music_cues.py build work/music/music.json --loops work/music/loops.json --length S
            --out work/music/cues.wav [--report work/music/build.json] [--seed 1]
    python3 tools/music_cues.py redo work/music/music.json --at 312.4        # which mood a music comment at 5:12 is about
    python3 tools/music_cues.py save work/music/music.json --loops work/music/loops.json --episode-id EP   # Review's list

PLAN. The Plan stage reads the script and decides the music: one mood when one mood covers the story, 2–3 only for
real mood changes (suspense → a heart-touching reveal). `plan` proposes it from the scenes' music_cue, energy and
story words (MOODS): a mood covering less than MIN_SHARE of the video (or under MIN_S) joins its neighbour, the rest
is cut to the 3 longest moods; "none"/"silence" are intentional silences. The plan's `music` block:
  {"tracks": [{"id": "T1", "mood": "suspense", "tempo": 70, "instruments": "…", "intensity": "low"}, …],
   "cues": [{"start_s": 0, "end_s": 212.5, "track": "T1", "intensity": "low"},
            {"start_s": 212.5, "end_s": 220, "track": null},           # an intentional silence
            {"start_s": 220, "end_s": 540, "track": "T2", "intensity": "medium"}]}

13 Dec 2026 (every video had the same music): a track's instruments come from one of several palettes of its mood,
picked by THIS story, and Plan writes each track's `style` from the story (its place, era, people, what the music
carries: "a lonely 1950s farm at night: harmonica and bowed saw over a low drone"), which leads the prompt.

LOOPS. Each track gets ONE loop: the Sound library's ElevenLabs loop made from this SAME prompt (this video's own,
kept between rounds; never another video's loop of the same mood), else a new one made with the ElevenLabs Music API (POST /v1/music, model music_v2_5 — the API's
default is still the deprecated music_v1 — music_length_ms 60000, force_instrumental, a prompt that asks for a
seamless loopable instrumental bed with no vocals and no intro or outro), checked (length, not silent, steady),
uploaded and added to the library with its mood (bin/hub add_music_loop) and its cost: the account's credits
before and after (GET /v1/user/subscription), else an estimate. ElevenLabs fails -> that mood is composed with
code (tools/music.py compose), never silence. `--redo T2` (a music review comment) makes a NEW loop for that one
mood (`--exclude` the rejected sound, the comment folded into the prompt); the other moods keep theirs.

BUILD. Each cue loops its track to the cue's length with equal-power crossfades at the seams (SEAM_S, no audible
jump), a small, slow level variation and a different start point in the loop per cue (repeats are less obvious),
its intensity (low a little softer and darker), a fade in (FADE_IN_S) at the start and after a silence, a
CROSSFADE_S crossfade between moods, a fade out into a silence, and the last cue fades to silence over the last
END_FADE_S. tools/mixdown.py mix then ducks it under the voice (and under the SFX hits). tools/music.py stays: its
`map`/`build` take this stem as the base under a person's music requests.
"""
import argparse
import json
import math
import os
import re
import subprocess
import sys
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)

SR = 44100
MAX_TRACKS = 3
MIN_SHARE = 0.12          # a mood under this share of the video joins its neighbour …
MIN_S = 20.0              # … or under this many seconds
LOOP_S = 60.0
SEAM_S = 2.0              # the crossfade at each loop seam
FADE_IN_S = 2.0
CROSSFADE_S = 3.0         # between two moods (2–4 s)
END_FADE_S = 2.0          # the last cue fades to silence over the last 2 s
MUSIC_PATH = "/v1/music"
MUSIC_MODEL = "music_v2_5"
MUSIC_CREDITS_PER_S = 30  # an ESTIMATE, used only when the account's credits cannot be read before and after

# mood -> (words that mean it, tempo, instruments, the words of the prompt)
MOODS = {
    "suspense": (r"suspens|eerie|myster|tense|uneas|ominous|dark|creep|horror|uncanny|strange|impossible|cold case",
                 70, "low sustained strings, a soft heartbeat pulse, felt piano, a dark ambient pad", "quiet, eerie, suspenseful"),
    "tension": (r"chase|urgent|danger|race|escalat|panic|deadline|fight|action|run",
                108, "staccato strings, a low synth bass ostinato, light taiko and toms", "driving, tense, urgent"),
    "curious": (r"curious|playful|quirk|investigat|wonder|clue|discover|light|whimsical|puzzle",
                96, "pizzicato strings, celesta, soft marimba, brushed percussion", "light, curious, playful"),
    "heart_touching": (r"heart|warm|tender|emotion|reveal|hope|bittersweet|reunion|love|touching|gentle|kind",
                       76, "warm felt piano, soft strings, a solo cello, a gentle pad", "warm, tender, heart-touching"),
    "melancholy": (r"sad|loss|grief|lonely|regret|mourn|melanchol|sorrow",
                   66, "solo piano, cello, a soft ambient pad", "sad, reflective, melancholic"),
    "triumphant": (r"triumph|victory|uplift|inspir|payoff|win|celebrat|proud",
                   100, "full strings, soft brass swells, light drums, piano", "uplifting, hopeful, triumphant"),
    "calm": (r"calm|reflect|quiet|peace|neutral|night|soft|still|explain",
             80, "soft piano, a warm pad, light plucked guitar", "calm, steady, reflective"),
}
# 13 Dec 2026 (every video sounded the same): each mood has several instrument palettes; a plan picks one by its own
# story (a hash of its scenes), so two videos of the same mood are scored differently. A track's own `style` (written
# by Plan from THIS story: its place, era, people, what the music should carry) wins over all of them.
VARIANTS = {
    "suspense": ["low sustained strings, a soft heartbeat pulse, felt piano, a dark ambient pad",
                 "bowed metal and a cello drone, sparse prepared piano, distant low reverb hits",
                 "a detuned music box over a low organ drone and soft sub pulses",
                 "slow harmonium chords, scraped strings, a ticking clock-like rimshot, tape hiss"],
    "tension": ["staccato strings, a low synth bass ostinato, light taiko and toms",
                "a pulsing analog synth arpeggio, tight electronic drums, string swells",
                "fast col legno strings, frame drum, low brass stabs",
                "a driving muted guitar riff, kick and floor tom, a rising synth pad"],
    "curious": ["pizzicato strings, celesta, soft marimba, brushed percussion",
                "plucked kalimba, light woodblock, bass clarinet, soft vibraphone",
                "playful upright bass, brushed snare, glockenspiel, muted trumpet",
                "a bouncy toy piano, ukulele, shaker and finger snaps"],
    "heart_touching": ["warm felt piano, soft strings, a solo cello, a gentle pad",
                       "fingerpicked acoustic guitar, a soft violin line, warm pad",
                       "a slow solo piano with a distant string choir",
                       "a soft harp, flute and low strings, very gentle"],
    "melancholy": ["solo piano, cello, a soft ambient pad",
                   "a lonely nylon guitar with a distant harmonica and room tone",
                   "slow viola and a muted piano, a soft tape warble",
                   "a slow electric piano with a soft reverb tail and a low pad"],
    "triumphant": ["full strings, soft brass swells, light drums, piano",
                   "a rising string ostinato, French horns, timpani rolls",
                   "bright acoustic guitars, claps, a warm synth pad and kick",
                   "a choir pad, piano octaves, wide strings, light percussion"],
    "calm": ["soft piano, a warm pad, light plucked guitar",
             "a gentle Rhodes, soft brushed drums, upright bass",
             "an ambient guitar with long reverb and a soft synth pad",
             "slow marimba, a warm string pad, a soft shaker"],
}


def _seed_index(seed, n):
    """A stable pick 0..n-1 from any text (the plan's scenes, an episode id)."""
    import hashlib
    return int(hashlib.sha256(str(seed or "").encode()).hexdigest()[:8], 16) % max(1, n)


def palette(mood, seed=None):
    """The instruments for a mood, chosen by the story (seed), so not every video of this mood sounds alike."""
    opts = VARIANTS.get(mood) or [MOODS.get(mood, MOODS["calm"])[2]]
    return opts[_seed_index(f"{seed}|{mood}", len(opts))]


NEAR = {  # the closest kept mood when a mood is merged away
    "suspense": ["tension", "calm", "melancholy"], "tension": ["suspense", "triumphant"], "curious": ["calm", "heart_touching"],
    "heart_touching": ["calm", "melancholy", "triumphant"], "melancholy": ["heart_touching", "calm", "suspense"],
    "triumphant": ["heart_touching", "tension"], "calm": ["curious", "heart_touching", "suspense"],
}
SILENT = re.compile(r"^\s*(none|silence|no music|silent)\s*$", re.I)


# ---------------------------------------------------------------- plan

def mood_of(text, energy=3):
    """A scene's mood from its words (music_cue first), else from its energy."""
    t = (text or "").lower()
    for mood, (rx, *_rest) in MOODS.items():
        if re.search(rx, t):
            return mood
    return "tension" if energy >= 5 else "curious" if energy >= 4 else "calm"


def _intensity(energy):
    return "low" if energy <= 2 else "high" if energy >= 4 else "medium"


def plan_cues(plan, length=None, seed=None):
    """The plan's scenes -> {tracks, cues}: at most 3 moods, one when one mood covers the story. Each track's
    instruments come from its mood's palettes, picked by this story (seed, else the plan's own words), and it gets
    a `style` stub for Plan to rewrite from the story."""
    plan = plan.get("plan", plan)
    scenes = sorted(plan.get("scenes") or [], key=lambda s: float(s.get("start_s") or 0))
    if not scenes:
        raise ValueError("the plan has no scenes")
    end = float(length or max(float(s.get("end_s") or 0) for s in scenes))
    raw, prev = [], None
    for s in scenes:
        cue = s.get("music_cue")
        if cue is None and prev is not None:
            mood = prev                                           # null continues the cue before
        elif isinstance(cue, str) and SILENT.match(cue):
            mood = None
        else:
            mood = mood_of(" ".join(str(x or "") for x in (cue, s.get("story_reason"), s.get("set"))), int(s.get("energy") or 3))
        prev = mood if mood is not None else prev
        raw.append({"start_s": float(s.get("start_s") or 0), "end_s": float(s.get("end_s") or 0), "mood": mood,
                    "energy": int(s.get("energy") or 3)})
    raw[0]["start_s"] = 0.0
    raw[-1]["end_s"] = max(raw[-1]["end_s"], end)
    for a, b in zip(raw, raw[1:]):                               # no gaps between scenes
        a["end_s"] = b["start_s"]
    # merge small moods into a neighbour, then keep the 3 longest
    def totals():
        t = {}
        for r in raw:
            if r["mood"]:
                t[r["mood"]] = t.get(r["mood"], 0.0) + r["end_s"] - r["start_s"]
        return t
    while True:
        t = totals()
        small = [m for m, s in t.items() if (s < MIN_SHARE * end or s < MIN_S) and len(t) > 1]
        if not small:
            break
        m = min(small, key=lambda x: t[x])
        kept = [k for k in t if k != m]
        to = next((n for n in NEAR[m] if n in kept), max(kept, key=lambda k: t[k]))
        for r in raw:
            if r["mood"] == m:
                r["mood"] = to
    t = totals()
    keep = sorted(t, key=lambda k: -t[k])[:MAX_TRACKS]
    for r in raw:
        if r["mood"] and r["mood"] not in keep:
            r["mood"] = next((n for n in NEAR[r["mood"]] if n in keep), keep[0])
    order = []
    for r in raw:
        if r["mood"] and r["mood"] not in order:
            order.append(r["mood"])
    ids = {m: f"T{i + 1}" for i, m in enumerate(order)}
    cues = []
    for r in raw:
        tr = ids.get(r["mood"]) if r["mood"] else None
        if cues and cues[-1]["track"] == tr:
            cues[-1]["end_s"] = r["end_s"]
            cues[-1]["_e"].append(r["energy"])
            continue
        cues.append({"start_s": round(r["start_s"], 3), "end_s": round(r["end_s"], 3), "track": tr, "_e": [r["energy"]]})
    for c in cues:
        e = c.pop("_e")
        c["end_s"] = round(c["end_s"], 3)
        if c["track"]:
            c["intensity"] = _intensity(sum(e) / len(e))
    tracks = []
    for m in order:
        energies = [r["energy"] for r in raw if r["mood"] == m]
        _, tempo, _inst, _w = MOODS[m]
        story = seed or json.dumps([[s.get("music_cue"), s.get("story_reason"), s.get("set")] for s in scenes], sort_keys=True)
        tracks.append({"id": ids[m], "mood": m, "tempo": tempo + (_seed_index(story + m, 9) - 4) * 2, "instruments": palette(m, story),
                       "intensity": _intensity(sum(energies) / len(energies))})
    return {"tracks": tracks, "cues": cues}


def check(music, length=None):
    """-> problems (empty = fine): at most 3 tracks, every cue in time order without gaps or overlaps, every track
    used, the cues reach the end."""
    p = []
    tracks, cues = music.get("tracks") or [], music.get("cues") or []
    if len(tracks) > MAX_TRACKS:
        p.append(f"{len(tracks)} music tracks: at most {MAX_TRACKS} moods per video (1 when one mood covers the story)")
    ids = [t.get("id") for t in tracks]
    if len(set(ids)) != len(ids):
        p.append("two tracks have the same id")
    for t in tracks:
        if not re.match(r"^[a-z][a-z0-9_]{1,39}$", str(t.get("mood") or "")):
            p.append(f"track {t.get('id')}: mood must be a slug (suspense, heart_touching, …)")
    last = 0.0
    for i, c in enumerate(cues):
        a, b = float(c.get("start_s", -1)), float(c.get("end_s", -1))
        if b <= a:
            p.append(f"cue {i}: end_s after start_s")
        if abs(a - last) > 0.05:
            p.append(f"cue {i} starts at {a} s but the cue before ends at {last} s (say a silence with track null)")
        last = b
        if c.get("track") is not None and c["track"] not in ids:
            p.append(f"cue {i}: track {c['track']} is not in tracks")
    for t in ids:
        if not any(c.get("track") == t for c in cues):
            p.append(f"track {t} is in no cue")
    if length and cues and abs(last - float(length)) > 0.6:
        p.append(f"the cues end at {last} s, the video at {length} s")
    return p


def cue_at(music, at_s):
    """The cue (and its track) a moment of the video is in: a music review comment redoes only that mood."""
    for c in music.get("cues") or []:
        if float(c["start_s"]) - 1e-6 <= float(at_s) < float(c["end_s"]) + 1e-6:
            tr = next((t for t in music.get("tracks") or [] if t["id"] == c.get("track")), None)
            return c, tr
    return None, None


# ---------------------------------------------------------------- loops

def loop_prompt(track, feel=None, note=None, seed=None, loop=True):
    """The ElevenLabs Music prompt for one mood's loop (loop=False: one piece of the video's length, a sample's bed).
    The track's own `style` (this story's music, written by Plan) leads; else its instruments, else a palette of
    its mood picked by `seed`."""
    _rx, tempo, _inst, words = MOODS.get(track["mood"], MOODS["calm"])
    inst = track.get("instruments") or palette(track["mood"], seed)
    inten = {"low": "Soft and sparse, low intensity.", "high": "Fuller, with more movement, but still under a voice.",
             "medium": "Moderate intensity."}.get(track.get("intensity") or "medium", "")
    style = str(track.get("style") or "").strip()
    kind = "seamless, loopable" if loop else "short"
    parts = [f"A {kind} {words} instrumental background bed for a story narrated by a voice-over, "
             f"{int(track.get('tempo') or tempo)} BPM, {inst}.", (f"This story's music: {style[:400]}." if style else ""), inten,
             ("Steady and even from the first second to the last: no intro, no outro, no big build, no ending, no fills "
              "at the end; it starts and ends at the same energy and key so it loops cleanly." if loop else
              "It may breathe and grow a little with the story, without a big ending; it fades out at the end."),
             "No vocals, no singing, no lyrics, no spoken words. Leave room for the voice: no busy lead melody, soft dynamics."]
    if feel:
        parts.append(f"Feel: {str(feel)[:160]}.")
    if note:
        parts.append(f"Change from the last version: {str(note)[:300]}.")
    return " ".join(p for p in parts if p)


def compose_loop(prompt, out_path, post_fn=None, length_s=LOOP_S, model=MUSIC_MODEL):
    """POST /v1/music (ElevenLabs docs, checked 23 Nov 2026): {prompt, music_length_ms, model_id, force_instrumental};
    the answer is the audio file. Raises sfx_eleven.ElevenError."""
    import sfx_eleven as el
    post_fn = post_fn or (lambda q, b: el.http("POST", MUSIC_PATH, q, b, timeout=600))
    body = {"prompt": prompt, "music_length_ms": int(round(length_s * 1000)), "model_id": model, "force_instrumental": True}
    for fmt in ("mp3_44100_192", "mp3_44100_128"):
        status, data = post_fn({"output_format": fmt}, body)
        if status == 200 and data:
            with open(out_path, "wb") as f:
                f.write(data)
            return {"file": out_path, "format": fmt, "model": model}
        if el.format_problem(status, data) and fmt != "mp3_44100_128":
            continue
        raise el.explain(status, data)
    raise el.explain(None)


def story_bed(words, out_path, length_s, style=None, feel=None, seed=None, post_fn=None):
    """13 Dec 2026: a Studio sample's music made with ElevenLabs for THIS sample (it was always the same bed composed in
    code): one piece of the sample's length, its mood from `words` ("tense, eerie"), this story's `style` and the
    Guide's sound `feel`. Raises sfx_eleven.ElevenError. -> {file, prompt, mood}."""
    mood = mood_of(words or "")
    _rx, tempo, _i, _w = MOODS[mood]
    track = {"mood": mood, "tempo": tempo, "intensity": "medium", "style": " ".join(x for x in (words, style) if x)}
    prompt = loop_prompt(track, feel, seed=seed, loop=False)
    compose_loop(prompt, out_path, post_fn, length_s=max(10.0, min(120.0, float(length_s))))
    return {"file": out_path, "prompt": prompt, "mood": mood}


def check_loop(path, want_s=LOOP_S):
    """A loop is long enough (within 15 % of 60 s), not silent, and steady (its loudest 5 s are within 9 dB of its
    quietest 5 s outside the first and last 2 s). -> (ok, why)."""
    import numpy as np
    import mixdown
    x = mixdown.load(path).mean(axis=1)
    dur = len(x) / SR
    if dur < want_s * 0.85:
        return False, f"only {dur:.1f} s long"
    if np.abs(x).max() < 1e-3:
        return False, "silent"
    mid = x[int(2 * SR): len(x) - int(2 * SR)]
    n = int(5 * SR)
    lv = [20 * np.log10(np.sqrt(np.mean(mid[i:i + n] ** 2)) + 1e-9) for i in range(0, max(1, len(mid) - n), n)]
    if lv and max(lv) - min(lv) > 9:
        return False, f"not steady ({max(lv) - min(lv):.0f} dB between its loudest and quietest 5 s)"
    return True, None


def make_loops(music, channel_id, out_dir, hub_fn=None, post_fn=None, credits_fn=None, fallback_fn=None, upload_fn=None,
               episode_id=None, redo=None, exclude=None, note=None, feel=None, length=None):
    """Every track's loop: the library's (same mood, this channel first), else made with ElevenLabs Music (saved to the
    library with its cost), else composed with code. `redo` = a track id to make again (a music comment).
    -> {track id: {file, source: library|elevenlabs|fallback, sound_id, mood, credits, prompt, why?}}."""
    import sfx_eleven as el
    from sfx import hub as default_hub, download, upload as default_upload
    hub_fn = hub_fn or default_hub
    upload_fn = upload_fn or (lambda p, n, e: default_upload(p, n, e, hub_fn))
    credits_fn = credits_fn or (lambda: el.remaining_credits()["remaining"])
    os.makedirs(out_dir, exist_ok=True)
    out = {}
    maker = music_maker(hub_fn)
    if maker == "claude":
        for t in music.get("tracks") or []:
            fb = os.path.join(out_dir, f"loop-{t['mood']}-composed.wav")
            (fallback_fn or compose_fallback)(t, fb, length or LOOP_S)
            out[t["id"]] = {"file": fb, "source": "composed", "sound_id": None, "mood": t["mood"], "credits": 0,
                             "why": "Settings › Music: made by Claude in code"}
        return out
    if maker == "library":
        own = (hub_fn("channel_music", {"channel_id": channel_id}) or {}).get("tracks") or []
        own = [x for x in own if str(x.get("id")) not in set(map(str, exclude or []))]
        used = set()
        for t in music.get("tracks") or []:
            pick = pick_own(own, t, used)
            if not pick:
                fb = os.path.join(out_dir, f"loop-{t['mood']}-composed.wav")
                (fallback_fn or compose_fallback)(t, fb, length or LOOP_S)
                out[t["id"]] = {"file": fb, "source": "composed", "sound_id": None, "mood": t["mood"], "credits": 0,
                                 "why": "The channel's Music library is empty: made by Claude in code"}
                continue
            used.add(str(pick["id"]))
            ext = os.path.splitext(str(pick.get("r2_url") or "").split("?")[0])[1] or ".mp3"
            path = download(pick["r2_url"], os.path.join(out_dir, f"own-{t['mood']}-{str(pick['id'])[:8]}{ext}"))
            out[t["id"]] = {"file": path, "source": "own", "sound_id": pick["id"], "mood": t["mood"], "credits": 0,
                             "title": pick.get("title"), "artist": pick.get("artist")}
        return out
    for t in music.get("tracks") or []:
        tid, mood = t["id"], t["mood"]
        again = redo == tid
        prompt = loop_prompt(t, feel, note if again else None, seed=episode_id)
        if not again:
            # 13 Dec 2026: the library gave every later video the FIRST loop ever made of a mood (one "suspense" loop
            # for every horror video). A library loop is used again only when it was made from this same prompt (this
            # video's own loop, kept between rounds), never another video's.
            found = hub_fn("music_loops", {"channel_id": channel_id, "mood": mood}) or {}
            loops = [x for x in (found.get("loops") or []) if (x.get("prompt") or "").strip() == prompt.strip()]
            if loops:
                lp = loops[0]
                path = download(lp["r2_url"], os.path.join(out_dir, f"loop-{mood}-{str(lp['id'])[:8]}.mp3"))
                out[tid] = {"file": path, "source": "library", "sound_id": lp["id"], "mood": mood, "credits": 0,
                            "here": bool(lp.get("here")), "prompt": lp.get("prompt")}
                continue
        path = os.path.join(out_dir, f"loop-{mood}-new.mp3")
        try:
            before = None
            try:
                before = credits_fn()
            except Exception:  # noqa: BLE001 — the cost is then an estimate
                pass
            compose_loop(prompt, path, post_fn)
            ok, why = check_loop(path)
            if not ok:
                compose_loop(prompt + " It must stay steady and loop seamlessly for the whole 60 seconds.", path, post_fn)
                ok, why = check_loop(path)
            used = None
            if before is not None:
                try:
                    used = max(0, int(before) - int(credits_fn()))
                except Exception:  # noqa: BLE001
                    used = None
            credits = used if used else int(LOOP_S * MUSIC_CREDITS_PER_S)
            key, url = upload_fn(path, f"music loop {mood}", episode_id)
            ans = hub_fn("add_music_loop", {"channel_id": channel_id, "r2_key": key, "r2_url": url, "mood": mood,
                                            "name": f"{mood.replace('_', ' ')} loop", "description": f"A 60 s seamless {mood.replace('_', ' ')} "
                                            f"instrumental bed ({t.get('instruments') or MOODS[mood][2]}).", "prompt": prompt, "model": MUSIC_MODEL,
                                            "duration_s": LOOP_S, "bpm": t.get("tempo"), "credits": credits, "tags": ["loop", mood],
                                            **({"episode_id": episode_id} if episode_id else {})}) or {}
            out[tid] = {"file": path, "source": "elevenlabs", "sound_id": ans.get("id"), "mood": mood, "credits": credits,
                        "credits_measured": used is not None and used > 0, "prompt": prompt, **({"check": why} if not ok else {})}
        except (el.ElevenError, urllib.error.URLError, OSError, RuntimeError) as e:
            reason = getattr(e, "reason", str(e))
            fb = os.path.join(out_dir, f"loop-{mood}-composed.wav")
            (fallback_fn or compose_fallback)(t, fb, length or LOOP_S)
            out[tid] = {"file": fb, "source": "fallback", "sound_id": None, "mood": mood, "credits": 0,
                        "why": f"ElevenLabs Music failed ({reason}): composed with code (tools/music.py)"}
    return out


def music_maker(hub_fn=None):
    """Settings › Music (Snowy Studio): elevenlabs | claude | library."""
    from sfx import hub as default_hub
    try:
        return ((hub_fn or default_hub)("has_work", {}) or {}).get("music_maker") or "elevenlabs"
    except Exception:  # noqa: BLE001 — an older Hub: as before
        return "elevenlabs"


def pick_own(own, track, used):
    """The channel's own track for a mood: words of the mood in its title, description or tags first, then one not
    used yet in this video, then any."""
    if not own:
        return None
    words = set(str(track.get("mood", "")).replace("_", " ").lower().split())
    def score(x):
        text = " ".join([str(x.get("title") or ""), str(x.get("description") or ""), " ".join(x.get("tags") or [])]).lower()
        return (sum(w in text for w in words), str(x.get("id")) not in used)
    return max(own, key=score)


def own_uses(music, loops):
    """log_music_use's list: every piece of music that is a Sound library sound (the channel's own music, an ElevenLabs
    loop from the library or one made now), each with the cues' time ranges, so the video's credits and the publish
    kit name it (3 Dec 2026: only own music was logged, so no video had music credits). A bed composed in code has
    no sound and is not listed."""
    out = {}
    for c in music.get("cues") or []:
        lp = (loops or {}).get(c.get("track")) or {}
        if lp.get("source") in ("own", "library", "elevenlabs") and lp.get("sound_id"):
            out.setdefault(str(lp["sound_id"]), []).append({"start_s": round(float(c["start_s"]), 2), "end_s": round(float(c["end_s"]), 2)})
    return [{"sound_id": k, "ranges": v} for k, v in out.items()]


def compose_fallback(track, out_path, length):
    """tools/music.py compose for one mood: a one-scene plan with that mood as its cue."""
    import tempfile
    _rx, tempo, _inst, words = MOODS.get(track["mood"], MOODS["calm"])
    plan = {"scenes": [{"id": "S1", "start_s": 0, "end_s": float(length), "energy": 3, "music_cue": words, "script_line_ids": ["L1"]}]}
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
        json.dump(plan, fh)
    subprocess.run([sys.executable, os.path.join(HERE, "music.py"), "compose", "--plan", fh.name, "--length", str(min(float(length), LOOP_S)),
                    "--out", out_path], check=True, capture_output=True)
    os.unlink(fh.name)
    return out_path


# ---------------------------------------------------------------- build

def _curve(n, rising=True):
    import numpy as np
    if n <= 1:
        return np.ones(max(n, 0))
    t = np.linspace(0, 1, n)
    c = np.sin(t * np.pi / 2) if rising else np.cos(t * np.pi / 2)      # equal power
    return c


def loop_to(x, n, start=0, seam_s=SEAM_S):
    """x (a loop) repeated to n samples from `start`, with equal-power crossfades of seam_s at every seam.
    -> (y, seam sample positions)."""
    import numpy as np
    L = len(x)
    xf = int(min(seam_s * SR, 0.25 * L))
    body = x[: L - xf] if L > 2 * xf else x
    head, tail = x[:xf], x[L - xf:]
    # one period of the loop, its end already crossfaded into its start: seamless by construction
    period = body.copy()
    period[:xf] = head * _curve(xf, True)[:, None] + tail * _curve(xf, False)[:, None]
    P = len(period)
    s = start % P
    reps = (n + s) // P + 2
    y = np.concatenate([period] * reps)[s: s + n]
    seams = [k * P - s for k in range(1, reps) if 0 < k * P - s < n]
    return y, seams


def build(music, loops, length, out, seed=1, report=None):
    """The music stem from the cue list and the loops (see the module's BUILD)."""
    import numpy as np
    import soundfile as sf
    import mixdown
    n = int(round(float(length) * SR))
    y = np.zeros((n, 2))
    rng = np.random.default_rng(seed)
    cache = {}
    rep = {"cues": [], "seams": [], "length_s": round(n / SR, 3)}
    cues = music.get("cues") or []
    half = CROSSFADE_S / 2
    for i, c in enumerate(cues):
        if not c.get("track"):
            rep["cues"].append({"start_s": c["start_s"], "end_s": c["end_s"], "track": None})
            continue
        lp = loops.get(c["track"])
        if not lp:
            raise ValueError(f"no loop for {c['track']}")
        if c["track"] not in cache:
            x = mixdown.load(lp["file"])
            r = np.sqrt(np.mean(x ** 2)) + 1e-9
            cache[c["track"]] = x * (10 ** (-20 / 20) / r)              # every loop at -20 dBFS RMS
        x = cache[c["track"]]
        prev = cues[i - 1] if i > 0 else None
        nxt = cues[i + 1] if i + 1 < len(cues) else None
        # a mood change crosses over CROSSFADE_S around the boundary; after a silence or at the start, a fade in
        a = float(c["start_s"]) - (half if prev and prev.get("track") else 0)
        b = float(c["end_s"]) + (half if nxt and nxt.get("track") else 0)
        a, b = max(0.0, a), min(n / SR, b)
        i0, i1 = int(round(a * SR)), int(round(b * SR))
        seg, seams = loop_to(x, i1 - i0, int(rng.integers(0, len(x))))
        # repeats are less obvious: a slow, small level drift (±1 dB) that differs per cue
        t = np.arange(len(seg)) / SR
        drift = 1.0 * np.sin(2 * np.pi * t / rng.uniform(17, 29) + rng.uniform(0, 6.28)) + 0.4 * np.sin(2 * np.pi * t / rng.uniform(5, 9))
        gain = {"low": -4.0, "medium": 0.0, "high": 2.0}.get(c.get("intensity") or "medium", 0.0)
        seg = seg * (10 ** ((gain + drift) / 20))[:, None]
        if c.get("intensity") == "low":
            from scipy.signal import butter, sosfiltfilt
            seg = sosfiltfilt(butter(2, 5000, "low", fs=SR, output="sos"), seg, axis=0)
        fi = int((CROSSFADE_S if prev and prev.get("track") else FADE_IN_S) * SR)
        fo = int(CROSSFADE_S * SR) if nxt and nxt.get("track") else int(FADE_IN_S * SR) if nxt else 0
        fi, fo = min(fi, len(seg) // 2), min(fo, len(seg) // 2)
        # equal power where two moods cross; a raised cosine from or into a silence
        if fi:
            seg[:fi] *= (_curve(fi, True) if prev and prev.get("track") else mixdown.curve(fi, True))[:, None]
        if fo:
            seg[-fo:] *= (_curve(fo, False) if nxt and nxt.get("track") else mixdown.curve(fo, False))[:, None]
        y[i0:i1] += seg
        rep["seams"] += [round((i0 + s) / SR, 3) for s in seams]
        rep["cues"].append({"start_s": c["start_s"], "end_s": c["end_s"], "track": c["track"], "mood": lp.get("mood"),
                            "source": lp.get("source"), "fade_in_s": round(fi / SR, 2), "fade_out_s": round(fo / SR, 2)})
    # the end: everything fades to silence over the last END_FADE_S
    k = min(n, int(END_FADE_S * SR))
    y[n - k:] *= mixdown.curve(k, False)[:, None]                     # raised cosine: truly silent at the end
    pk = np.abs(y).max()
    if pk > 10 ** (-3 / 20):
        y *= 10 ** (-3 / 20) / pk
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    sf.write(out, y.astype(np.float32), SR, subtype="FLOAT")
    rep["out"] = out
    if report:
        with open(report, "w") as fh:
            json.dump(rep, fh, indent=1)
    return rep


def cue_list(music, loops):
    """What Review shows and save_music_cues stores: tracks with their source and cost, cues with times."""
    tracks = []
    for t in music.get("tracks") or []:
        lp = (loops or {}).get(t["id"]) or {}
        tracks.append({k: v for k, v in {**t, "source": lp.get("source"), "sound_id": lp.get("sound_id"), "credits": lp.get("credits"),
                                         "why": lp.get("why")}.items() if v is not None})
    return {"tracks": tracks, "cues": [{k: c[k] for k in ("start_s", "end_s", "track", "intensity") if k in c} for c in music.get("cues") or []]}


def notes(music, loops):
    """The `Music:` note: one line per cue, with the loop's source and cost."""
    out = []
    for c in music.get("cues") or []:
        a, b = f"{int(c['start_s'] // 60)}:{int(c['start_s'] % 60):02d}", f"{int(c['end_s'] // 60)}:{int(c['end_s'] % 60):02d}"
        if not c.get("track"):
            out.append(f"Music: {a}–{b} silence (planned)")
            continue
        t = next(t for t in music["tracks"] if t["id"] == c["track"])
        lp = loops.get(c["track"]) or {}
        src = {"library": "the channel's loop" if lp.get("here") else "a library loop", "elevenlabs": f"new ElevenLabs loop, {lp.get('credits')} credits"
               + ("" if lp.get("credits_measured") else " (estimate)"), "fallback": "composed with code (ElevenLabs Music failed)",
               "composed": "made by Claude in code", "own": f"your music: {lp.get('title') or 'a track'}"}.get(lp.get("source"), "?")
        out.append(f"Music: {a}–{b} {t['mood'].replace('_', ' ')} ({t.get('tempo')} bpm, {c.get('intensity', 'medium')}) · {src}")
    return out


# ---------------------------------------------------------------- CLI

def _load(p):
    with open(p) as fh:
        d = json.load(fh)
    return d


def _music(path):
    d = _load(path)
    if isinstance(d, dict) and "music" in d and "tracks" not in d:
        return d["music"]
    if isinstance(d, dict) and "plan" in d:
        return d["plan"].get("music") or {}
    return d


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan"); p.add_argument("plan"); p.add_argument("--length", type=float); p.add_argument("--write", action="store_true")
    c = sub.add_parser("check"); c.add_argument("music"); c.add_argument("--length", type=float)
    lo = sub.add_parser("loops"); lo.add_argument("music"); lo.add_argument("--channel", required=True); lo.add_argument("--out-dir", required=True)
    lo.add_argument("--episode-id"); lo.add_argument("--redo"); lo.add_argument("--exclude", action="append", default=[]); lo.add_argument("--note")
    lo.add_argument("--feel"); lo.add_argument("--length", type=float); lo.add_argument("--out")
    b = sub.add_parser("build"); b.add_argument("music"); b.add_argument("--loops", required=True); b.add_argument("--length", type=float, required=True)
    b.add_argument("--out", required=True); b.add_argument("--report"); b.add_argument("--seed", type=int, default=1)
    r = sub.add_parser("redo"); r.add_argument("music"); r.add_argument("--at", type=float, required=True)
    s = sub.add_parser("save"); s.add_argument("music"); s.add_argument("--loops", required=True); s.add_argument("--episode-id", required=True)
    u = sub.add_parser("uses"); u.add_argument("music"); u.add_argument("--loops", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "plan":
        doc = _load(a.plan)
        m = plan_cues(doc, a.length)
        if a.write:
            (doc.get("plan", doc))["music"] = m
            with open(a.plan, "w") as fh:
                json.dump(doc, fh, indent=1, ensure_ascii=False)
        print(json.dumps(m, indent=1))
        return 0
    if a.cmd == "check":
        probs = check(_music(a.music), a.length)
        print(json.dumps({"ok": not probs, "problems": probs}, indent=1))
        return 0 if not probs else 1
    if a.cmd == "redo":
        cue, tr = cue_at(_music(a.music), a.at)
        print(json.dumps({"cue": cue, "track": tr}, indent=1))
        return 0 if tr else 1
    if a.cmd == "loops":
        loops_path = a.out or os.path.join(a.out_dir, "loops.json")
        old = _load(loops_path) if a.redo and os.path.exists(loops_path) else {}
        music = _music(a.music)
        if a.redo:
            keep = {k: v for k, v in old.items() if k != a.redo}
            only = {"tracks": [t for t in music["tracks"] if t["id"] == a.redo]}
            res = {**keep, **make_loops(only, a.channel, a.out_dir, episode_id=a.episode_id, redo=a.redo, exclude=a.exclude, note=a.note,
                                         feel=a.feel, length=a.length)}
        else:
            res = make_loops(music, a.channel, a.out_dir, episode_id=a.episode_id, feel=a.feel, length=a.length)
        with open(loops_path, "w") as fh:
            json.dump(res, fh, indent=1)
        print(json.dumps({"loops": loops_path, "sources": {k: v["source"] for k, v in res.items()},
                          "credits": sum(v.get("credits") or 0 for v in res.values()), "notes": notes(music, res)}, indent=1))
        return 0
    if a.cmd == "uses":
        print(json.dumps(own_uses(_music(a.music), _load(a.loops)), indent=1))
        return 0
    if a.cmd == "build":
        rep = build(_music(a.music), _load(a.loops), a.length, a.out, a.seed, a.report)
        print(json.dumps({k: rep[k] for k in ("out", "length_s")} | {"cues": len(rep["cues"]), "seams": len(rep["seams"])}, indent=1))
        return 0
    from sfx import hub
    ans = hub("save_music_cues", {"episode_id": a.episode_id, "cues": cue_list(_music(a.music), _load(a.loops))})
    print(json.dumps(ans))
    return 0


if __name__ == "__main__":
    sys.exit(main())
