"""Tests for tools/sfx.py (contract 17): every SFX cue gets an ElevenLabs sound —
the sound type's own one, a close one from the library, or one made now —
else the stage fails (one retry at the end); never Freesound, a code-made or
an uploaded ("own") sound; at most 60 new sounds per video; the needs logged
once, every new sound saved, linked and indexed; the SFX-only redo; long
library sounds cut to the cue.

The Hub, ElevenLabs and the audio are faked (standard library only). The
Audio class (numpy, scipy, soundfile and ffmpeg) mixes and muxes for real.
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import sfx  # noqa: E402
import sfx_eleven as el  # noqa: E402

try:
    import numpy as np
    import scipy  # noqa: F401
    import soundfile as sf
    HAVE = shutil.which("ffmpeg") is not None
except ImportError:
    HAVE = False


def snd(i, name, source="elevenlabs", sim=0.3, dur=1.0, to_add=None):
    return {"id": i, "name": name, "kind": "sfx", "source": source, "similarity": sim, "duration_s": dur,
            "r2_url": f"https://x.r2.dev/{i}.mp3", "to_add_name": to_add}


def episode(needs=None, to_add=None):
    return {
        "card": {"id": "ep-1", "channel_id": "ch-1"},
        "channel": {"id": "ch-1", "freesound_enabled": False},
        "variant": {"sound": "warm, soft, paper-cut world"},
        "sound_needs": needs if needs is not None else [
            {"id": "n1", "item_id": "it-coin", "name": "coin drop on wood", "category": "money", "scene_id": "S5",
             "cue": "A coin falls", "filled_by": "synth",
             "sounds": [{"id": "snd-coin", "name": "coin drop on wood", "r2_url": "https://x.r2.dev/coin.mp3",
                         "source": "elevenlabs"}]}],
        "sounds_to_add": to_add if to_add is not None else [
            {"id": "it-paper", "name": "soft paper whoosh", "category": "whoosh", "description": "A light, airy paper swish.",
             "sounds": []},
            {"id": "it-ding", "name": "cash register ding", "category": "money", "description": "A bright old-style register bell.",
             "sounds": [{"id": "own-ding", "name": "my ding.wav", "r2_url": "https://x.r2.dev/own.wav", "source": "own"}]}],
    }


CUES = [
    {"scene_id": "S1", "at_s": 2.0, "cue": "the title lands", "name": "soft thud", "category": "impact", "length_s": 0.8},
    {"scene_id": "S2", "at_s": 10.0, "cue": "The receipt flies off the desk", "name": "Soft paper whooshes",
     "category": "whoosh", "length_s": 0.6},
    {"scene_id": "S5", "at_s": 30.0, "cue": "A coin falls", "name": "coin drop on wood", "category": "money"},
    {"scene_id": "S6", "at_s": 40.0, "cue": "The total appears", "name": "register ding", "category": "money"},
]


class Fakes:
    """The library (search_sounds source=elevenlabs, with an own and a Freesound sound mixed in), ElevenLabs,
    downloads and processing."""

    def __init__(self, library=None, fail=None, fail_times=1):
        self.calls, self.processed, self.made, self.downloads = [], [], [], []
        self.lib = library if library is not None else {
            "soft thud": [snd("own-thud", "my thud", source="own", sim=0.9),
                          snd("fs-thud", "Thud 3", source="freesound", sim=0.8),
                          snd("el-thud", "soft thud", sim=0.31, to_add="soft thud")]}
        self.fail, self.fail_times = fail, fail_times

    def library(self, cue, min_similarity=sfx.MIN_SIMILARITY):
        self.calls.append(("library", cue["scene_id"]))
        return sfx.choose_sfx(self.lib.get(cue["name"], []), cue.get("min_s"), cue.get("max_s"), min_similarity, cue=cue)

    def make(self, cue):
        self.calls.append(("elevenlabs", cue["scene_id"]))
        if self.fail and self.fail_times > 0:
            self.fail_times -= 1
            raise el.explain(*self.fail)
        self.made.append(cue["name"])
        length = el.length_for(el.cue_type(cue), cue.get("length_s"), cue)
        return {"file": f"/tmp/el-{len(self.made)}.wav", "prompt": el.prompt_for(cue, "warm"), "model": el.MODEL,
                "duration_s": length, "format": "wav_48000", "credits": round(length * el.CREDITS_PER_S),
                "takes": [{}], "check": {"ok": True}, "tags": ["paper"]}

    def download(self, url, path):
        self.downloads.append(url)
        return path

    def process(self, raw, out, source, cue=None, sound=None):
        self.processed.append((os.path.basename(raw), source))
        return {"start_s": 0.0, "end_s": 0.6, "fade_in_ms": 5.0, "fade_out_ms": 120.0, "cut": None, "kind": "hit"}


def fill(fakes, ep=None, cues=CUES, limit=sfx.PER_VIDEO, items=None):
    with tempfile.TemporaryDirectory() as d:
        f = sfx.Filler(ep or episode(), d, library_fn=fakes.library, make_fn=fakes.make, download_fn=fakes.download,
                       process_fn=fakes.process, items=items, limit=limit)
        return f.fill([dict(c) for c in cues])


class Order(unittest.TestCase):
    def test_own_then_library_then_new_never_freesound_code_made_or_uploads(self):
        fk = Fakes()
        rep = fill(fk)
        by = {c["scene_id"]: c for c in rep["cues"]}
        self.assertEqual(by["S5"]["source"], "reused")                       # the type's own ElevenLabs sound
        self.assertEqual(by["S5"]["sound"]["sound_id"], "snd-coin")
        self.assertNotIn(("library", "S5"), fk.calls)                       # comes first
        self.assertEqual(by["S1"]["source"], "reused")                       # a close ElevenLabs library sound
        self.assertEqual(by["S1"]["sound"]["sound_id"], "el-thud")           # not the own (0.9) or Freesound (0.8) one
        self.assertEqual(by["S2"]["source"], "elevenlabs")                   # made now
        self.assertEqual(by["S6"]["source"], "elevenlabs")                   # the own upload on its item is never used
        self.assertNotIn("https://x.r2.dev/own.wav", fk.downloads)
        self.assertEqual(fk.made, ["soft paper whoosh", "cash register ding"])
        self.assertEqual(rep["sources"], {"elevenlabs": 2, "reused": 2})
        self.assertTrue(all(c.get("file") for c in rep["cues"]))              # every cue has a sound
        self.assertEqual(sorted(s for _, s in fk.processed), ["elevenlabs", "elevenlabs", "reused", "reused"])
        self.assertFalse(hasattr(sfx, "freesound_best") or hasattr(sfx, "make_synth") or hasattr(sfx, "palette_match"))

    def test_a_type_is_made_once_per_video(self):
        fk = Fakes()
        rep = fill(fk, cues=[CUES[1], dict(CUES[1], scene_id="S8", at_s=80.0)])
        self.assertEqual(fk.made, ["soft paper whoosh"])
        self.assertEqual([c["source"] for c in rep["cues"]], ["elevenlabs", "elevenlabs"])
        self.assertEqual(len(rep["new_sounds"]), 1)
        self.assertEqual(rep["credits"], round(1.8 * el.CREDITS_PER_S))      # a whoosh with its tail (1.8 s), once

    def test_the_library_names_the_need_with_its_item(self):
        fk = Fakes(library={"landing thud": [snd("el-1", "Soft thud 2", sim=0.3, to_add="soft landing thud")]})
        rep = fill(fk, cues=[dict(CUES[0], name="landing thud")])
        self.assertEqual(rep["needs"][0]["name"], "soft landing thud")
        self.assertEqual(rep["needs"][0]["filled_by"], "reused")

    def test_notes_and_shots_say_each_source_and_the_credits(self):
        rep = fill(Fakes())
        self.assertTrue(any('(elevenlabs, new: eleven_text_to_sound_v3, about 72 credits)' in n for n in rep["notes"]))
        self.assertTrue(any("(reused: a close ElevenLabs sound from the library" in n for n in rep["notes"]))
        self.assertTrue(rep["notes"][-1].startswith("Sound: 4 cues — 2 made with ElevenLabs (2 new sounds, about"))
        items = sfx.shots_sfx(rep["cues"])
        self.assertEqual({i["source"] for i in items}, {"elevenlabs", "reused"})
        self.assertTrue(all("credits" in i for i in items if i["source"] == "elevenlabs"))


class Failing(unittest.TestCase):
    def test_a_failure_is_retried_once_at_the_end_then_used(self):
        fk = Fakes(fail=(429, b'{"detail": "busy"}'), fail_times=1)
        rep = fill(fk)
        made = [s for k, s in fk.calls if k == "elevenlabs"]
        self.assertEqual(made, ["S2", "S6", "S2"])                           # S2 waits, S6 goes on, S2 again
        self.assertEqual(rep["retried"], ["The receipt flies off the desk"])
        self.assertEqual(rep["cues"][-1]["source"], "elevenlabs")

    def test_still_failing_fails_the_stage_with_a_plain_message(self):
        fk = Fakes(fail=(402, b'{"detail": {"status": "quota_exceeded"}}'), fail_times=10)
        with self.assertRaises(sfx.StageFailed) as ctx:
            fill(fk)
        msg = ctx.exception.message
        self.assertTrue(msg.startswith("ElevenLabs sound effects failed: not enough credits. Add credits, then Retry."), msg)
        self.assertEqual([s for k, s in fk.calls if k == "elevenlabs"], ["S2", "S6", "S2", "S6"])   # one retry each
        self.assertEqual(fk.made, [])
        self.assertNotIn("xi-api-key", msg)

    def test_the_failure_reasons_are_plain(self):
        cases = {401: "the ElevenLabs key was refused", 403: "the ElevenLabs plan does not allow sound effects",
                 429: "ElevenLabs is busy", 503: "ElevenLabs is busy", None: "ElevenLabs did not answer",
                 402: "not enough credits"}
        for status, reason in cases.items():
            self.assertEqual(el.explain(status, b"").reason, reason)
        self.assertIn("Retry", el.fail_message(el.explain(401, b"")))


class DocumentedErrors(unittest.TestCase):
    """elevenlabs.io/docs (errors): {"detail": {"type", "code", "message", "status"}} and the 422 list (contract 24)."""
    def body(self, code, message="", status=None):
        return json.dumps({"detail": {"type": "x", "code": code, "message": message, "status": status or code}}).encode()

    def test_codes(self):
        self.assertEqual(el.explain(400, self.body("insufficient_credits")).reason, "not enough credits")
        self.assertEqual(el.explain(401, self.body("invalid_api_key")).reason, "the ElevenLabs key was refused")
        self.assertEqual(el.explain(400, self.body("missing_api_key")).reason, "the ElevenLabs key was refused")
        for code in ("rate_limit_exceeded", "concurrent_limit_exceeded", "system_busy"):
            self.assertEqual(el.explain(429, self.body(code)).reason, "ElevenLabs is busy")
        # "exceeded" alone is not credits: a too-long text is a refused request.
        self.assertEqual(el.explain(400, self.body("max_character_limit_exceeded", "text too long")).reason,
                         "ElevenLabs refused the request")
        bad = json.dumps({"detail": [{"loc": ["body", "duration_seconds"], "msg": "must be >= 0.5", "type": "value_error"}]}).encode()
        e = el.explain(422, bad)
        self.assertEqual(e.reason, "ElevenLabs refused the request")
        self.assertEqual(el.error_code(bad), ("invalid_parameters", "must be >= 0.5"))

    def test_a_format_the_plan_lacks_moves_to_the_next(self):
        self.assertTrue(el.format_problem(400, self.body("invalid_output_format")))
        self.assertTrue(el.format_problem(403, b'{"detail": {"message": "wav_44100 needs the Pro tier"}}'))
        self.assertFalse(el.format_problem(402, self.body("insufficient_credits")))

    def test_the_request_stays_in_the_documented_ranges(self):
        sent = []
        el.generate("a hit", 0.1, influence=1.4, post_fn=lambda q, b: (sent.append(b), (200, b"RIFF"))[1])
        self.assertEqual((sent[0]["duration_seconds"], sent[0]["prompt_influence"], sent[0]["model_id"]),
                         (0.5, 1.0, "eleven_text_to_sound_v3"))


class Limit(unittest.TestCase):
    WORDS = [a + b + c for a in "bdfgk" for b in "aeiou" for c in "lmnrt"][:63]       # 63 different things

    def test_past_60_new_sounds_a_matching_library_sound_is_reused_whatever_its_score(self):
        cues = [{"scene_id": f"S{i}", "at_s": float(i), "cue": f"the {w} chirps", "name": f"{w} chirp",
                 "category": "other"} for i, w in enumerate(self.WORDS)]
        lib = {f"{w} chirp": [snd(f"el-{i}", f"{w} chirp", sim=0.02)] for i, w in enumerate(self.WORDS)}
        fk = Fakes(library=lib)
        rep = fill(fk, cues=cues)
        self.assertEqual(len(fk.made), 60)
        self.assertEqual(rep["sources"], {"elevenlabs": 60, "reused": 3})
        self.assertEqual(rep["limit"]["over"], 3)
        self.assertTrue(all(c.get("over_limit") for c in rep["cues"][60:]))
        self.assertIn("reached 60 new sounds", rep["notes"][-1])

    def test_past_the_limit_with_no_matching_sound_it_is_made_never_the_wrong_one(self):
        # batch 3: the library has a sound, but it is not the same thing: it is never used
        fk = Fakes(library={"register ding": [snd("el-glass", "two glasses clinking", sim=0.02)]})
        rep = fill(fk, limit=1)
        by = {c["scene_id"]: c for c in rep["cues"]}
        self.assertEqual(by["S6"]["source"], "elevenlabs")
        self.assertTrue(by["S6"]["over_limit"])
        self.assertNotIn("https://x.r2.dev/el-glass.mp3", fk.downloads)


class Lengths(unittest.TestCase):
    def test_lengths_leave_room_for_the_natural_tail(self):
        for kind in ("hit", "pop", "tick", "click", "coin"):
            lo, hi, default = el.RANGES[kind]
            self.assertEqual(el.length_for(kind, 0.1), default)                      # never shorter than natural
            self.assertEqual(el.length_for(kind, 9.0), hi)
            self.assertGreaterEqual(lo, 0.8)
        for kind in ("whoosh", "riser", "swell", "chime"):
            self.assertGreaterEqual(el.length_for(kind, 0.2), 1.8)
            self.assertLessEqual(el.length_for(kind, 12.0), 6.0)
        for kind in list(el.RANGES) + ["unknown"]:
            for want in (None, 0.1, 1.0, 30.0):
                self.assertLessEqual(el.length_for(kind, want), max(el.MAX_S, el.BED_MAX_S))
        # a real event's own length: a phone rings twice (5 s), a door opens (3 s)
        self.assertEqual(el.length_for("other", 0.5, {"cue": "the phone rings"}), 5.0)
        self.assertEqual(el.length_for("other", None, {"cue": "Gus opens the door"}), 3.0)
        # a bed is made as a loop of its span (+1 s), 8–22 s
        self.assertEqual(el.length_for("ambience", None, {"cue": "rain", "at_s": 10, "until_s": 15}), 8.0)
        self.assertEqual(el.length_for("ambience", None, {"cue": "rain", "at_s": 10, "until_s": 24}), 15.0)
        self.assertEqual(el.length_for("ambience", None, {"cue": "rain", "at_s": 0, "until_s": 90}), 22.0)
        self.assertEqual(el.sound_type("a coin falls"), "coin")
        self.assertEqual(el.sound_type("soft riser into the reveal"), "riser")
        self.assertEqual(el.sound_type("button click"), "click")

    def test_the_prompt_is_rich_and_ends_with_the_foley_suffix(self):
        cue = {"name": "soft paper whoosh", "description": "A light, airy paper swish.", "cue": "the receipt flies off"}
        for sharper in (False, True):
            p = el.prompt_for(cue, "warm, soft, paper-cut world", sharper)
            self.assertTrue(p.endswith("Realistic recorded foley, natural, soft, no music, no voice."), p)
            self.assertIn("paper", p)
            self.assertIn("paper-cut world", p)
            self.assertIn("a quiet room", p)                                          # the space
            self.assertIn("close", p)                                                 # the distance
        self.assertNotEqual(el.prompt_for(cue), el.prompt_for(cue, sharper=True))


class Eleven(unittest.TestCase):
    def test_the_newest_model_and_wav_first(self):
        sent = []

        def post(q, body):
            sent.append((q["output_format"], body))
            return (200, b"RIFF....") if q["output_format"] == "mp3_44100_192" else \
                (403, b'{"detail": {"status": "output_format_not_allowed", "message": "requires Pro tier"}}')
        state = {}
        data, fmt = el.generate("soft whoosh. " + el.SUFFIX, 1.2, post_fn=post, state=state)
        self.assertEqual(fmt, "mp3_44100_192")
        self.assertEqual([f for f, _ in sent], ["wav_48000", "wav_44100", "mp3_44100_192"])
        self.assertEqual(sent[0][1]["model_id"], "eleven_text_to_sound_v3")
        self.assertNotEqual(sent[0][1]["model_id"], "eleven_text_to_sound_v2")
        self.assertEqual(sent[0][1]["duration_seconds"], 1.2)
        sent.clear()
        el.generate("x", 1.0, post_fn=post, state=state)
        self.assertEqual([f for f, _ in sent], ["mp3_44100_192"])           # the run remembers what the plan allows

    def test_a_failed_check_gets_one_sharper_take_and_the_better_is_kept(self):
        prompts, scores = [], iter([{"ok": False, "score": 0.03, "problems": ["not a clear match"]},
                                    {"ok": True, "score": 0.21, "problems": []}])

        def post(q, body):
            prompts.append((body["text"], body["prompt_influence"]))
            return 200, b"audio"
        with tempfile.TemporaryDirectory() as d:
            m = el.make({"name": "soft paper whoosh", "cue": "the receipt flies off", "length_s": 0.6}, d, "warm",
                        post_fn=post, check_fn=lambda p: next(scores))
        self.assertEqual(len(prompts), 2)
        self.assertGreater(prompts[1][1], prompts[0][1])                     # the retry follows the prompt more
        self.assertIn("one clear, realistic take of exactly this", prompts[1][0])
        self.assertTrue(m["file"].endswith("-2.wav"))
        self.assertEqual(m["duration_s"], 1.8)                               # a whoosh with its tail
        self.assertEqual(m["credits"], round(2 * 1.8 * el.CREDITS_PER_S))    # two takes of 1.8 s
        self.assertEqual(m["model"], "eleven_text_to_sound_v3")

    def test_a_good_first_take_is_kept_alone(self):
        n = []
        with tempfile.TemporaryDirectory() as d:
            m = el.make({"name": "coin clink"}, d, post_fn=lambda q, b: n.append(1) or (200, b"x"),
                        check_fn=lambda p: {"ok": True, "score": 0.2, "problems": []})
        self.assertEqual((len(n), m["credits"], m["duration_s"]), (1, round(1.6 * el.CREDITS_PER_S), 1.6))


class SaveAndLink(unittest.TestCase):
    def hub(self, calls, dismissed=()):
        def fn(tool, args):
            calls.append((tool, dict(args)))
            if tool == "log_sound_needs":
                return {"logged": [{"index": i, "item_id": f"item-{n['name']}", "name": n["name"]}
                                   for i, n in enumerate(args["needs"])]}
            if tool == "add_elevenlabs_sound":
                if args.get("to_add_id") and args["name"] in dismissed:
                    raise RuntimeError(f'"{args["name"]}" is dismissed: a person decided not to add it.')
                return {"id": f"sound-{args['name']}", "created": True, "item_status": "done"}
            return {}
        return fn

    def index(self, path):
        return {"duration_s": 1.02, "loudness_lufs": -21.0, "onset_s": 0.01, "embedding": [0.0] * 512,
                "embedding_model": "laion/larger_clap_general", "tags": ["whoosh"]}

    def test_needs_then_save_link_index_then_uses(self):
        rep = fill(Fakes())
        calls = []
        res = sfx.log(rep, "ep-1", self.hub(calls), upload_fn=lambda p, n, e: (f"ytch/sounds/{n}.wav", f"https://r2/{n}.wav"),
                      index_fn=self.index)
        tools = [t for t, _ in calls]
        self.assertEqual(tools.count("log_sound_needs"), 1)
        self.assertEqual(tools.index("log_sound_needs"), 0)                  # first: it gives the item ids
        adds = [a for t, a in calls if t == "add_elevenlabs_sound"]
        self.assertEqual([a["name"] for a in adds], ["soft paper whoosh", "cash register ding"])
        a = adds[0]
        self.assertEqual(a["to_add_id"], "item-soft paper whoosh")           # linked: the item becomes done
        self.assertEqual((a["model"], a["episode_id"], a["duration_s"]), ("eleven_text_to_sound_v3", "ep-1", 1.02))
        self.assertTrue(a["prompt"].endswith(el.SUFFIX))
        self.assertTrue(a["r2_key"].startswith("ytch/sounds/"))
        idx = [x for t, x in calls if t == "save_sound_index"]
        self.assertEqual([x["sound_id"] for x in idx], ["sound-soft paper whoosh", "sound-cash register ding"])
        self.assertEqual(tools.index("save_sound_index"), tools.index("add_elevenlabs_sound") + 1)   # right away
        uses = [x for t, x in calls if t == "log_sound_use"]
        self.assertEqual(len(uses), 4)                                       # every cue, new ones by their new id
        self.assertIn("sound-soft paper whoosh", {u["sound_id"] for u in uses})
        needs = [x for t, x in calls if t == "log_sound_needs"][0]["needs"]
        self.assertEqual({n["filled_by"] for n in needs}, {"elevenlabs", "reused"})
        self.assertEqual(res["calls"], 1)

    def test_a_skill_sample_saves_and_indexes_new_sounds_only(self):
        rep = fill(Fakes())
        calls = []
        res = sfx.log(rep, "ep-1", self.hub(calls), upload_fn=lambda p, n, e: (f"k/{n}", f"u/{n}"),
                      index_fn=self.index, library_only=True)
        tools = [t for t, _ in calls]
        self.assertNotIn("log_sound_needs", tools)
        self.assertNotIn("log_sound_use", tools)
        adds = [a for t, a in calls if t == "add_elevenlabs_sound"]
        self.assertEqual(len(adds), 2)
        self.assertFalse(any("episode_id" in a or "to_add_id" in a for a in adds))
        self.assertEqual(tools.count("save_sound_index"), 2)
        self.assertEqual(res["needs"], 0)

    def test_a_dismissed_item_gets_the_sound_without_the_link(self):
        rep = fill(Fakes())
        calls = []
        sfx.log(rep, "ep-1", self.hub(calls, dismissed={"cash register ding"}),
                upload_fn=lambda p, n, e: ("k", "u"), index_fn=self.index)
        adds = [a for t, a in calls if t == "add_elevenlabs_sound" and a["name"] == "cash register ding"]
        self.assertEqual(len(adds), 2)
        self.assertNotIn("to_add_id", adds[1])

    def test_more_than_100_are_split_and_only_contract_17_values(self):
        calls = []
        many = {"needs": [{"name": f"sound {i}", "filled_by": "elevenlabs"} for i in range(150)], "uses": []}
        sfx.log(many, "ep-1", lambda t, a: calls.append(len(a["needs"])) or {"logged": []})
        self.assertEqual(calls, [100, 50])
        for bad in ("silence", "synth", "freesound", "linked"):
            with self.assertRaises(ValueError):
                sfx.log({"needs": [{"name": "x y", "filled_by": bad}]}, "ep-1", lambda t, a: None)


class Names(unittest.TestCase):
    def test_open_names_are_reused(self):
        rep = fill(Fakes())
        needs = {n["scene_id"]: n for n in rep["needs"]}
        self.assertEqual(needs["S2"]["name"], "soft paper whoosh")           # "Soft paper whooshes"
        self.assertEqual(needs["S6"]["name"], "cash register ding")          # "register ding", same category
        self.assertEqual(len(rep["needs"]), 4)                               # every cue is a need

    def test_a_new_name_is_a_short_general_type(self):
        self.assertEqual(sfx.need_name({"name": "Soft Ladder Creak", "cue": "S3 the ladder"}, [])[0], "soft ladder creak")
        name, desc, cat = sfx.need_name({"name": "Sam's T-shirt whoosh", "cue": "Sam pulls his T-shirt off"}, [])
        self.assertEqual((name, cat), ("whoosh sound", "whoosh"))           # batch 3: what it is, never a catch-all
        self.assertTrue(desc)
        self.assertEqual(sfx.name_problems("soft paper whoosh"), [])
        self.assertTrue(sfx.name_problems("receipt flies off the desk in S2"))

    def test_the_same_scene_and_name_count_once(self):
        rep = fill(Fakes(), cues=[dict(CUES[3]), dict(CUES[3], at_s=41.0)])
        self.assertEqual(len(rep["needs"]), 1)
        self.assertEqual(len(rep["cues"]), 2)


class BinHub(unittest.TestCase):
    def test_contract_18(self):
        import importlib.machinery
        import importlib.util
        path = os.path.join(os.path.dirname(os.path.dirname(HERE)), "bin", "hub")
        spec = importlib.util.spec_from_loader("bin_hub", importlib.machinery.SourceFileLoader("bin_hub", path))
        hub = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hub)
        self.assertEqual(hub.TOOLS["claim_episode"], "run_id contract=21")   # the current number
        self.assertIn("add_elevenlabs_sound", hub.WRITE_TOOLS)
        self.assertIn("elevenlabs|reused", hub.TOOLS["log_sound_needs"])
        self.assertIn("source=elevenlabs", hub.TOOLS["search_sounds"])
        with mock.patch.dict(os.environ, {"HUB_RETRIES": "1"}):
            self.assertEqual(hub.retry_waits(), [2])


OLD = [  # the cue list a Render stage mixed (sfx.mixer_cues), from before contract 17
    {"file": "work/sfx/processed/s1.wav", "at_s": 2.0, "gain_db": 0.0, "pan": 0, "cue": "the title lands",
     "scene_id": "S1", "name": "soft thud", "source": "library", "sound_id": "lib-S1", "base_gain_db": 0.0},
    {"file": "work/sfx/processed/s2.wav", "at_s": 10.0, "gain_db": -2.0, "pan": 0.3, "cue": "The receipt flies off the desk",
     "scene_id": "S2", "name": "soft paper whoosh", "source": "freesound", "sound_id": "lib-fs-1", "base_gain_db": -2.0},
    {"file": "work/sfx/processed/s5.wav", "at_s": 30.0, "gain_db": -4.0, "pan": 0, "cue": "A coin falls",
     "scene_id": "S5", "name": "coin drop on wood", "source": "synth", "sound_id": None},
]


def needs_with_sounds():
    n = episode()["sound_needs"]
    n.append({"id": "n2", "item_id": "it-paper", "name": "soft paper whoosh", "category": "whoosh", "scene_id": "S2",
              "cue": "The receipt flies off the desk", "filled_by": "freesound",
              "sounds": [{"id": "own-paper", "name": "Paper swish (upload)", "r2_url": "https://x.r2.dev/own.wav", "source": "own"},
                         {"id": "snd-paper", "name": "soft paper whoosh", "r2_url": "https://x.r2.dev/paper.mp3",
                          "source": "elevenlabs"}]})
    return n


class Redo(unittest.TestCase):
    COMMENT = ("Redo the SFX for: soft paper whoosh, with the new sounds from Sounds to add. "
               "Keep voice, music and visuals the same.")

    def redo(self, names=None, old=OLD):
        fk = Fakes()
        with tempfile.TemporaryDirectory() as d:
            rep = sfx.redo([dict(c) for c in old], episode(needs=needs_with_sounds()), d, names,
                           download_fn=fk.download, process_fn=fk.process)
        return rep, fk

    def test_the_hub_redo_note_is_read(self):
        self.assertEqual(sfx.parse_redo_comment(self.COMMENT), ["soft paper whoosh"])
        self.assertIsNone(sfx.parse_redo_comment("The whoosh at 0:10 is too loud"))

    def test_only_the_named_cues_change_to_their_elevenlabs_sound(self):
        rep, fk = self.redo(sfx.parse_redo_comment(self.COMMENT))
        old, new = OLD, rep["cues"]
        self.assertEqual(new[0]["file"], old[0]["file"])                     # unchanged
        self.assertEqual(new[2]["file"], old[2]["file"])                     # coin: not named this round
        self.assertEqual((new[1]["source"], new[1]["sound_id"]), ("reused", "snd-paper"))   # never the own upload
        self.assertEqual((new[1]["at_s"], new[1]["pan"], new[1]["gain_db"]), (10.0, 0.3, -2.0))
        self.assertEqual(fk.downloads, ["https://x.r2.dev/paper.mp3"])
        self.assertEqual(fk.processed, [("s2-10-00-reused.mp3", "reused")])
        self.assertIn('"soft paper whoosh" (reused: the ElevenLabs sound of "soft paper whoosh"; was freesound)', rep["notes"][0])
        self.assertEqual([n["filled_by"] for n in rep["needs"]], ["reused"])
        self.assertEqual(rep["uses"][0]["sound_id"], "snd-paper")

    def test_without_names_every_cue_with_a_sound_and_a_code_made_cue_gets_its_level_back(self):
        rep, _ = self.redo()
        self.assertEqual([c["source"] for c in rep["cues"]], ["library", "reused", "reused"])
        self.assertEqual(rep["cues"][2]["gain_db"], 0.0)

    def test_a_sound_already_used_is_not_swapped_again(self):
        rep, _ = self.redo()
        again, fk = self.redo(old=sfx.mixer_cues(rep["cues"]))
        self.assertEqual(again["swaps"], [])
        self.assertEqual(fk.downloads, [])


class LongSounds(unittest.TestCase):
    def test_a_long_matching_elevenlabs_sound_is_chosen_and_others_never(self):
        long_one = snd("el-long", "long whoosh", sim=0.4, dur=6.0)
        self.assertEqual(sfx.choose_sfx([long_one], 0.2, 1.2)[0]["id"], "el-long")      # no upper limit
        self.assertIsNone(sfx.choose_sfx([dict(long_one, duration_s=0.05)], 0.2, 1.2)[0])   # the lower one stays
        self.assertIsNone(sfx.choose_sfx([dict(long_one, source="own"), dict(long_one, source="freesound")])[0])

    def test_the_kind_comes_from_the_cue_then_its_words_then_the_tags(self):
        self.assertEqual(sfx.sound_kind({"category": "riser", "name": "whoosh"}), "riser")
        self.assertEqual(sfx.sound_kind({"category": "other", "name": "reverse whoosh"}), "riser")
        self.assertEqual(sfx.sound_kind({"category": "foley", "name": "paper rustle"}, {"tags": ["swoosh"]}), "whoosh")
        self.assertEqual(sfx.cut_length({"length_s": 0.8, "max_s": 1.2}), 0.8)

    def test_shots_log_the_part_used_and_the_fades(self):
        rep = fill(Fakes())
        item = sfx.shots_sfx(rep["cues"])[0]
        self.assertEqual({k: item[k] for k in ("start_s", "end_s", "fade_in_ms", "fade_out_ms")},
                         {"start_s": 0.0, "end_s": 0.6, "fade_in_ms": 5.0, "fade_out_ms": 120.0})
        self.assertEqual(sfx.mixer_cues(rep["cues"])[0]["clip"]["end_s"], 0.6)


class Cli(unittest.TestCase):
    def test_a_failed_fill_exits_3_with_the_message(self):
        with tempfile.TemporaryDirectory() as d:
            ep, cues, out = (os.path.join(d, n) for n in ("ep.json", "cues.json", "fill.json"))
            for path, obj in ((ep, episode(needs=[], to_add=[])), (cues, [CUES[1]])):
                with open(path, "w") as f:
                    json.dump(obj, f)

            def boom(cue):
                raise el.explain(402, b"quota_exceeded")
            with mock.patch.object(sfx, "library_search", lambda: (lambda cue, min_similarity=0.08: (None, "none"))), \
                    mock.patch.object(sfx, "eleven_make", lambda w, f: boom), \
                    mock.patch("sys.stdout", new=io.StringIO()):
                code = sfx.main(["fill", cues, "--episode", ep, "--workdir", d, "--out", out,
                                 "--cues-out", os.path.join(d, "c.json")])
            self.assertEqual(code, 3)
            with open(out) as f:
                self.assertIn("not enough credits", json.load(f)["failed"])


@unittest.skipUnless(HAVE, "needs numpy, scipy, soundfile and ffmpeg")
class Audio(unittest.TestCase):
    SR = 44100

    def wav(self, d, name, x):
        p = os.path.join(d, name)
        sf.write(p, np.asarray(x, dtype=np.float32), self.SR, subtype="FLOAT")
        return p

    def voice(self, seconds):
        t = np.arange(int(seconds * self.SR)) / self.SR
        tone = sum(np.sin(2 * np.pi * 140 * h * t) / h for h in range(1, 10))
        return 0.1 * tone * np.sin(np.pi * ((t % 0.25) / 0.25)) ** 2 * ((t % 2.8) < 2.0)

    def test_the_check_finds_clipping_harsh_highs_and_silence(self):
        t = np.arange(int(1.0 * self.SR)) / self.SR
        clean = 0.3 * np.sin(2 * np.pi * 300 * t) * np.exp(-t * 4)
        with tempfile.TemporaryDirectory() as d:
            ok = el.check(self.wav(d, "ok.wav", clean), "x", clap_fn=lambda p, q: 0.2)
            clip = el.check(self.wav(d, "clip.wav", np.clip(clean * 8, -1, 1)), "x", clap_fn=lambda p, q: 0.2)
            harsh = el.check(self.wav(d, "harsh.wav", 0.3 * np.sin(2 * np.pi * 12000 * t) * np.exp(-t * 4)), "x",
                             clap_fn=lambda p, q: 0.2)
            vague = el.check(self.wav(d, "vague.wav", clean), "x", clap_fn=lambda p, q: 0.02)
        self.assertTrue(ok["ok"], ok)
        self.assertIn("clipping", clip["problems"])
        self.assertIn("harsh highs", harsh["problems"])
        self.assertIn("not a clear match", vague["problems"])
        self.assertGreater(ok["score"], vague["score"])

    def test_sfx_only_redo_keeps_the_picture(self):
        with tempfile.TemporaryDirectory() as d:
            video = os.path.join(d, "render.mp4")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=320x180:r=30:d=3",
                            "-f", "lavfi", "-i", "sine=f=220:d=3", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                            "-c:a", "aac", "-shortest", video], check=True)
            master = self.wav(d, "master.wav", np.stack([self.voice(3.0)] * 2, axis=1))
            out = sfx.mux(video, master, os.path.join(d, "new.mp4"))

            def md5(p, stream):
                return subprocess.run(["ffmpeg", "-v", "error", "-i", p, "-map", f"0:{stream}:0", "-c", "copy", "-f", "md5", "-"],
                                      capture_output=True, text=True, check=True).stdout.strip()
            self.assertEqual(md5(video, "v"), md5(out, "v"))                      # the same frames, not re-encoded
            self.assertNotEqual(md5(video, "a"), md5(out, "a"))                   # the new sound


if __name__ == "__main__":
    unittest.main()
