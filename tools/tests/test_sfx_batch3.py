"""Hub batch 3, phase 1: SFX that match the action, sound natural and sit under the voice.

From the QC of DIT "The Case of the Lost Hour" V1: a coffee spill sounded like
a train, a phone ring like two glasses clinking; sounds were harsh, cut off
mid-sound, with no ease in or out; the rain was too loud, sometimes louder
than the voice; the rain outside, the moth and the ticking clocks were
missing. These tests hold the system fixes (tools/sfx_semantics.py,
tools/sfx.py, tools/sfx_eleven.py, tools/mixdown.py, tools/measure.py audio).
The audio tests need numpy, scipy, soundfile and ffmpeg.
"""
import json
import os
import shutil
import sys
import tempfile
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import sfx  # noqa: E402
import sfx_eleven as el  # noqa: E402
import sfx_semantics as sem  # noqa: E402

try:
    import numpy as np
    import soundfile as sf
    from scipy.signal import butter, sosfilt
    import mixdown
    import measure
    HAVE = shutil.which("ffmpeg") is not None
except ImportError:
    HAVE = False

SR = 44100


class Matching(unittest.TestCase):
    """A stored sound is reused only when it is the same object and action — never by type."""

    def test_the_qc_mismatches_never_match(self):
        bad = [("the phone rings", "two glasses clinking"), ("the phone rings", "soft chime, a bright ding"),
               ("coffee spills across the desk", "train rumble passing"),
               ("coffee spills across the desk", "soft accent"),
               ("Mira opens the envelope", "door opens with a creak"),
               ("Gus opens the door", "door closes with a soft thud"),
               ("the light switch flicks on", "soft ui click"),
               ("rain outside the window", "rain falling outside on the street"),   # muffled vs outside
               ("rain outside the window", "a raindrop hit")]                         # a bed vs a one-shot
        for cue, sound in bad:
            ok, why = sem.matches(cue, sound)
            self.assertFalse(ok, (cue, sound, why))

    def test_the_same_thing_matches(self):
        good = [("the phone rings", "a real landline telephone ringing, two rings"),
                ("coffee spills across the desk", "coffee spill: liquid splash from a tipped mug"),
                ("Mira opens the envelope", "paper envelope torn open by hand"),
                ("Gus opens the door", "old wooden door opening with a creak"),
                ("rain outside the window", "rain behind window, muffled, steady"),
                ("the clock ticks on the wall", "mechanical wall clock ticking steadily"),
                ("the receipt flies off the desk", "soft paper whoosh")]
        for cue, sound in good:
            ok, why = sem.matches(cue, sound)
            self.assertTrue(ok, (cue, sound, why))

    def test_names_say_what_the_cue_is_never_a_catch_all(self):
        self.assertEqual(sem.name_for({"cue": "the phone rings"}), "telephone ring")
        self.assertEqual(sem.name_for({"cue": "coffee spills across the desk"}), "coffee spill")
        self.assertEqual(sem.name_for({"cue": "rain outside the window"}), "rain behind window")
        self.assertEqual(sem.name_for({"cue": "a moth flutters around the lamp"}), "moth flutter")
        name, _, _ = sfx.need_name({"cue": "the phone rings"}, [])
        self.assertEqual(name, "telephone ring")
        self.assertNotEqual(sfx.need_name({"cue": "coffee spills"}, [])[0], "soft accent")

    def test_the_library_never_hands_two_glasses_for_a_phone(self):
        results = [{"id": "g", "name": "glass clink", "description": "two glasses clinking", "kind": "sfx",
                    "source": "elevenlabs", "similarity": 0.62, "r2_url": "https://x/g.mp3"},
                   {"id": "p", "name": "telephone ring", "prompt": "a real landline telephone ringing", "kind": "sfx",
                    "source": "elevenlabs", "similarity": 0.21, "r2_url": "https://x/p.mp3"}]
        snd, _ = sfx.choose_sfx(results, cue={"cue": "the phone rings", "name": "telephone ring"})
        self.assertEqual(snd["id"], "p")                                # the lower CLAP score, but the right thing
        snd, why = sfx.choose_sfx(results[:1], cue={"cue": "the phone rings"})
        self.assertIsNone(snd)
        self.assertIn("same object and action", why)

    def test_a_need_with_a_wrong_sound_is_not_reused_by_its_name(self):
        items = [{"id": "it", "name": "soft accent", "description": "A short accent",
                  "sounds": [{"id": "s1", "name": "train rumble", "r2_url": "https://x/t.mp3", "source": "elevenlabs"}]}]
        snd, _ = sfx.own_sound("soft accent", items, cue={"cue": "coffee spills", "name": "soft accent"})
        self.assertIsNone(snd)

    def test_one_sound_per_distinct_thing_in_a_video(self):
        made = []

        def make(cue):
            made.append(cue["cue"])
            return {"file": "/tmp/x.wav", "prompt": el.prompt_for(cue), "model": el.MODEL, "duration_s": 2.0,
                    "credits": 80, "takes": [{}], "check": {"ok": True}, "tags": []}
        with tempfile.TemporaryDirectory() as d:
            f = sfx.Filler({"card": {"id": "e"}}, d, make_fn=make, download_fn=lambda u, p: p,
                           process_fn=lambda *a, **k: {})
            f.fill([{"scene_id": "S1", "at_s": 1, "cue": "the phone rings", "name": "soft accent"},
                    {"scene_id": "S2", "at_s": 9, "cue": "coffee spills across the desk", "name": "soft accent"},
                    {"scene_id": "S3", "at_s": 20, "cue": "the phone rings again", "name": "soft accent"}])
        self.assertEqual(made, ["the phone rings", "coffee spills across the desk"])   # never one "soft accent" for both


class Prompts(unittest.TestCase):
    def test_rich_realistic_prompts(self):
        p = el.prompt_for({"cue": "the phone rings"})
        self.assertIn("real landline telephone ringing", p)
        self.assertTrue(p.endswith("Realistic recorded foley, natural, soft, no music, no voice."))
        p = el.prompt_for({"cue": "coffee spills across the desk"})
        self.assertIn("coffee spilling from a tipped ceramic mug", p)
        for words in ("in a quiet room", "close, a few feet away", "soft", "natural tail"):
            self.assertIn(words, p)
        p = el.prompt_for({"cue": "rain outside the window", "kind": "ambience"})
        for words in ("behind a closed window", "distant, muffled, soft", "Seamless loop", "no music"):
            self.assertIn(words, p)
        p = el.prompt_for({"cue": "rain falling on Gus outside on the street", "kind": "ambience"})
        self.assertNotIn("behind a closed window", p)
        self.assertIn("outside", p)
        p = el.prompt_for({"cue": "the receipt slides", "material": "thin receipt paper", "space": "a small diner",
                           "distance": "close", "intensity": "very soft"})
        for words in ("thin receipt paper", "a small diner", "very soft"):
            self.assertIn(words, p)

    def test_a_bed_is_asked_for_as_a_loop_and_a_one_shot_gets_its_tail(self):
        sent = []

        def post(q, body):
            sent.append(body)
            return 200, b"RIFF"
        with tempfile.TemporaryDirectory() as d:
            el.make({"cue": "rain outside the window", "kind": "ambience", "at_s": 0, "until_s": 30}, d, post_fn=post,
                    check_fn=lambda p: {"ok": True, "score": 1, "problems": []})
            el.make({"cue": "the phone rings"}, d, post_fn=post, check_fn=lambda p: {"ok": True, "score": 1, "problems": []})
        self.assertTrue(sent[0]["loop"])
        self.assertEqual(sent[0]["duration_seconds"], 22.0)
        self.assertNotIn("loop", sent[1])
        self.assertEqual(sent[1]["duration_seconds"], 5.0)                   # two full rings with the pause

    def test_a_bed_take_is_not_refused_for_being_steady(self):
        if not HAVE:
            self.skipTest("needs numpy")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "rain.wav")
            rng = np.random.default_rng(1)
            x = 0.1 * sosfilt(butter(2, [300, 3000], "band", fs=SR, output="sos"), rng.standard_normal(SR * 3))
            sf.write(p, np.stack([x, x], 1).astype(np.float32), SR)
            self.assertIn("background noise", el.check(p, "rain", clap_fn=lambda *a: 0.3)["problems"])
            self.assertNotIn("background noise", el.check(p, "rain", clap_fn=lambda *a: 0.3, bed=True)["problems"])


class PlannerPass(unittest.TestCase):
    PLAN = {"scenes": [
        {"id": "S1", "start_s": 0, "end_s": 12, "set": "Mira's office at night, rain on the window",
         "props": ["wall clock", "desk lamp"], "characters": [{"name": "Mira", "acting": "reads the file"}],
         "sfx": [{"cue": "file lands on the desk", "at_s": 3.0}], "script_line_ids": ["L1"]},
        {"id": "S2", "start_s": 12, "end_s": 20, "set": "Mira's office", "props": ["telephone"],
         "characters": [{"name": "Mira", "acting": "the phone rings and she answers"}], "sfx": [],
         "script_line_ids": ["L2"]},
        {"id": "S3", "start_s": 20, "end_s": 30, "set": "the street outside in the rain",
         "characters": [{"name": "Gus", "acting": "walks with a box"}], "sfx": [], "script_line_ids": ["L3"]},
        {"id": "S4", "start_s": 30, "end_s": 40, "set": "the archive", "props": ["lamp"],
         "story_reason": "a moth flutters around the lamp", "sfx": [], "script_line_ids": ["L4"]}]}

    def test_beds_clocks_phones_and_insects_are_added(self):
        miss = sem.plan_pass(json.loads(json.dumps(self.PLAN)))
        by = {}
        for m in miss:
            by.setdefault(m["scene_id"], []).append(m)
        s1 = {m["cue"]: m for m in by["S1"]}
        self.assertIn("rain outside the window, muffled", s1)
        self.assertEqual((s1["rain outside the window, muffled"]["kind"], s1["rain outside the window, muffled"]["until_s"],
                          s1["rain outside the window, muffled"]["outdoor"]), ("ambience", 12.0, False))
        self.assertIn("a wall clock ticking", s1)
        self.assertIn("the telephone rings", [m["cue"] for m in by["S2"]])
        rain3 = [m for m in by["S3"] if m["kind"] == "ambience"][0]
        self.assertTrue(rain3["outdoor"])                                       # outside in the rain: not muffled
        self.assertIn("a moth fluttering around", [m["cue"] for m in by["S4"]])

    def test_a_cue_the_scene_has_is_not_added_twice_and_write_adds_them(self):
        plan = json.loads(json.dumps(self.PLAN))
        plan["scenes"][0]["sfx"].append({"cue": "wall clock ticking", "at_s": 0.0, "kind": "ambience", "until_s": 12})
        miss = sem.plan_pass(plan)
        self.assertNotIn("a wall clock ticking", [m["cue"] for m in miss if m["scene_id"] == "S1"])
        sem.apply_pass(plan, miss)
        self.assertTrue(any(s.get("kind") == "ambience" for s in plan["scenes"][2]["sfx"]))
        self.assertEqual(sem.plan_pass(plan), [])                               # nothing missing any more


def speechlike(seconds, seed=1, talk=2.0, pause=1.0):
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    t = np.arange(n) / SR
    x = sosfilt(butter(2, [200, 3000], "band", fs=SR, output="sos"), rng.standard_normal(n))
    syll = 0.5 + 0.5 * np.abs(np.sin(2 * np.pi * 2.0 * t))
    on = ((t % (talk + pause)) < talk).astype(float)
    on = np.convolve(on, np.ones(441) / 441, mode="same")
    return 0.2 * x * syll * on


@unittest.skipUnless(HAVE, "needs numpy, scipy, soundfile and ffmpeg")
class Mix(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def wav(self, name, x):
        p = os.path.join(self.d, name)
        sf.write(p, np.stack([x, x], 1).astype(np.float32), SR, subtype="FLOAT")
        return p

    def build(self):
        rng = np.random.default_rng(3)
        vo = np.concatenate([speechlike(20.0), np.zeros(int(3.0 * SR))])     # the voice ends 3 s before the end
        t = np.arange(int(1.2 * SR)) / SR
        thump = 0.9 * np.sin(2 * np.pi * 60 * t) * np.exp(-t * 6)             # a loud low thump
        crack = 0.9 * sosfilt(butter(2, [2000, 9000], "band", fs=SR, output="sos"), rng.standard_normal(len(t))) * np.exp(-t * 8)
        rain = 0.5 * sosfilt(butter(2, [400, 8000], "band", fs=SR, output="sos"), rng.standard_normal(int(4 * SR)))
        cues = []
        for name, x, at, cue in (("thump", thump, 1.0, {"cue": "a heavy box lands on the floor"}),
                                 ("crack", crack, 2.5, {"cue": "the door slams"}),
                                 ("crack2", crack, 8.4, {"cue": "the door slams again"}),        # between lines
                                 ("thump2", thump, 14.0, {"cue": "the box lands"})):
            raw = self.wav(name + ".wav", x)
            out = os.path.join(self.d, name + "-p.wav")
            sfx.process(raw, out, "elevenlabs", cue=dict(cue, at_s=at))
            cues.append({"file": out, "at_s": at, "cue": cue["cue"]})
        raw = self.wav("rain.wav", rain)
        bed = {"cue": "rain outside the window", "kind": "ambience", "at_s": 0.0, "until_s": 23.0}
        out = os.path.join(self.d, "rain-p.wav")
        sfx.process(raw, out, "elevenlabs", cue=bed)
        cues.append(dict(file=out, **bed))
        cp = os.path.join(self.d, "cues.json")
        with open(cp, "w") as f:
            json.dump(cues, f)
        rep = mixdown.mix(self.wav("vo.wav", vo), None, cp, os.path.join(self.d, "mix.wav"), os.path.join(self.d, "stems"))
        return rep, cp

    def test_no_sfx_louder_than_the_voice_in_any_window_and_beds_lower(self):
        rep, cp = self.build()
        st = os.path.join(self.d, "stems")
        vo = sf.read(os.path.join(st, "vo.wav"))[0].mean(axis=1)
        sx = sf.read(os.path.join(st, "sfx.wav"))[0].mean(axis=1)
        vdb, _ = measure.short_db(vo, SR)
        sdb, _ = measure.short_db(sx, SR)
        ldb, _ = measure.short_db(measure._low_band(sx, SR), SR)
        speech = float(np.median(vdb[vdb > -40]))
        speaking = vdb > speech - 15
        allowed = np.where(speaking, vdb - 8, speech - 6)
        live = sdb > -50
        self.assertTrue(np.all(sdb[live] <= allowed[live] + 0.3), float((sdb - allowed)[live].max()))
        llive = ldb > -50
        self.assertTrue(np.all(ldb[llive] + 6 <= allowed[llive] + 0.3), float((ldb + 6 - allowed)[llive].max()))
        beds = [s for s in rep["sfx"] if s["bed"]]
        shots = [s for s in rep["sfx"] if not s["bed"]]
        self.assertLess(beds[0]["level_dbfs"], min(s["level_dbfs"] for s in shots))   # the rain sits lowest
        self.assertGreater(rep["sidechain"]["sum_max_duck_db"] + rep["sidechain"]["one_shots_max_duck_db"], 0)

    def test_the_qc_gates_pass_on_the_mastered_mix(self):
        rep, cp = self.build()
        st = os.path.join(self.d, "stems")
        master = os.path.join(self.d, "master.wav")
        mixdown.master(os.path.join(self.d, "mix.wav"), master)
        args = types.SimpleNamespace(lufs=-14.0, vo=os.path.join(st, "vo.wav"), sfx=os.path.join(st, "sfx.wav"),
                                     sfx_cues=cp)
        r = measure.measure_audio(master, args)
        gates = {g["name"]: g for g in r.gates} if hasattr(r, "gates") else None
        if gates is None:
            gates = {g["name"]: g for g in r.to_dict()["gates"]}
        for name in ("sfx_under_voice", "sfx_margin", "sfx_low_under_voice", "sfx_fades", "beds_cover_scene", "end_fade"):
            self.assertTrue(gates[name]["ok"], (name, gates[name]))

    def test_every_sound_eases_in_and_out_and_the_bed_covers_its_scene(self):
        rep, cp = self.build()
        with open(cp) as f:
            cues = json.load(f)
        for c in cues:
            x = sf.read(c["file"])[0].mean(axis=1)
            pk = np.abs(x).max()
            self.assertLess(np.sqrt(np.mean(x[:44] ** 2)) / pk, 0.05, c["cue"])
            self.assertLess(np.sqrt(np.mean(x[-220:] ** 2)) / pk, 0.02, c["cue"])
        bed = sf.read(cues[-1]["file"])[0]
        self.assertGreaterEqual(len(bed) / SR, 23.0 - 0.05)                     # 4 s of rain loops for 23 s

    def test_the_last_2_s_fade_everything_to_silence(self):
        rep, _ = self.build()
        x = sf.read(os.path.join(self.d, "mix.wav"))[0].mean(axis=1)
        self.assertLess(np.abs(x[-int(0.02 * SR):]).max(), 1e-3)
        self.assertFalse(rep["end_fade"]["voice_in_fade"])
        a, b = np.sqrt(np.mean(x[-int(2.0 * SR):-int(1.5 * SR)] ** 2)), np.sqrt(np.mean(x[-int(0.5 * SR):] ** 2))
        self.assertLess(b, a)

    def test_an_unfaded_sound_fails_the_gate(self):
        p = self.wav("raw.wav", 0.5 * np.ones(SR))
        r = measure.Report("audio")
        measure._sfx_file_gates(r, [{"file": p, "at_s": 1.0, "cue": "a cut sound"}], os.path.join(self.d, "c.json"))
        d = r.to_dict() if hasattr(r, "to_dict") else {"gates": r.gates}
        g = {x["name"]: x for x in d["gates"]}
        self.assertFalse(g["sfx_fades"]["ok"])


if __name__ == "__main__":
    unittest.main()
