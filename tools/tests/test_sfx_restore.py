"""Tests for processed SFX across Animation runs (tools/sfx.py keep and restore, tools/handoff.py finish).

Animation runs one chapter per run on a fresh machine, so a processed SFX an
earlier run made is not on disk in the final run. `keep` uploads each one as
soon as it is made; `finish` restores it from the Hub (size and sha256
checked), else rebuilds it from its source sound with the same cut and fades;
it fails only when a cue truly cannot be rebuilt, naming the cue. No new
ElevenLabs sound is ever made for it.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import handoff  # noqa: E402
import sfx  # noqa: E402
import sfx_eleven  # noqa: E402
from test_handoff import EPISODE, FakeHub, write  # noqa: E402

try:
    import numpy as np
    import soundfile as sf
    import scipy  # noqa: F401
    HAVE = shutil.which("ffmpeg") is not None
except ImportError:
    HAVE = False


def read(path):
    with open(path, "rb") as f:
        return f.read()


class Machine:
    """One cloud machine's work/ folder: the composition, the shots, the cue list, the processed SFX."""

    def __init__(self, d):
        self.d = d
        self.src = os.path.join(d, "ep")
        os.makedirs(os.path.join(self.src, "src"), exist_ok=True)
        write(os.path.join(self.src, "src", "Video.tsx"), "export const V = 1;")
        with open(os.path.join(self.src, "shots-C1.json"), "w") as f:
            json.dump({"schema": "ytch.shots/1", "chapter_id": "C1", "shots": []}, f)
        self.sfx_dir = os.path.join(d, "sfx")
        self.processed = os.path.join(self.sfx_dir, "processed")
        os.makedirs(self.processed, exist_ok=True)
        with open(os.path.join(self.sfx_dir, "fill.json"), "w") as f:
            json.dump({"needs": []}, f)
        self.cues_path = os.path.join(d, "sfx_cues.json")

    def cues(self):
        with open(self.cues_path) as f:
            return json.load(f)

    def save(self, cues):
        with open(self.cues_path, "w") as f:
            json.dump(cues, f)

    def finish(self, fake, restore_fn=None):
        return handoff.finish(EPISODE, "run-2", "Animation: chapter 3 of 3 and the SFX.", self.src,
                              [os.path.join(self.src, "shots-*.json")], self.cues_path, self.sfx_dir, None,
                              hub_fn=fake.hub, put_fn=fake.put, head_fn=fake.head, restore_fn=restore_fn,
                              craft=False)   # these tests are about the SFX; the craft gate has its own tests


class Store:
    """The Hub's R2 as the restore sees it: public URLs with bytes."""

    def __init__(self, fake):
        self.fake, self.downloads = fake, []

    def put(self, url, path, content_type):
        with open(path, "rb") as f:
            self.fake.put(url, f.read(), content_type)

    def download(self, url, path):
        self.downloads.append(url)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if url not in self.fake.stored:
            raise OSError("HTTP 404")
        with open(path, "wb") as f:
            f.write(self.fake.stored[url])
        return path

    def restore_fn(self, process_fn=None):
        return lambda cues, ep, d: sfx.restore(cues, ep, d, download_fn=self.download, head_fn=self.fake.head,
                                               process_fn=process_fn)


def cue(m, n, source="reused", **kw):
    c = {"file": os.path.join(m.processed, f"s{n}-{n * 10}-00-{source}.wav"), "at_s": n * 10.0,
         "cue": f"cue {n}", "name": f"sound {n}", "source": source, "sound_id": f"snd-{n}", "gain_db": 0.0,
         "pan": 0, "cut_length_s": 0.8, "reverb": 0.1, "clip": {"cut": "onset", "kind": "whoosh", "start_s": 0.1,
                                                                 "end_s": 0.9}}
    c.update(kw)
    return c


def no_elevenlabs(*a, **k):
    raise AssertionError("a missing local file must never make a new ElevenLabs sound")


@mock.patch.object(sfx_eleven, "generate", no_elevenlabs)
@mock.patch.object(sfx_eleven, "make", no_elevenlabs)
class AcrossRuns(unittest.TestCase):
    def test_run_2_with_an_empty_processed_folder_passes_finish(self):
        with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
            fake = FakeHub()
            store = Store(fake)
            # run 1 (chapter 1): two cues processed, kept on the Hub at once
            m1 = Machine(d1)
            cues = [cue(m1, 2), cue(m1, 5, source="elevenlabs", sound_id=None)]
            for c in cues:
                write(c["file"], b"RIFF" + bytes([int(c["at_s"]) % 256]) * 300)
            originals = {os.path.basename(c["file"]): read(c["file"]) for c in cues}
            cues, n = sfx.keep(cues, "ep-sam", hub_fn=fake.hub, put_fn=store.put)
            self.assertEqual(n, 2)
            self.assertTrue(all(c["processed_url"] and c["processed_sha256"] for c in cues))
            self.assertEqual(sfx.keep(cues, "ep-sam", hub_fn=fake.hub, put_fn=store.put)[1], 0)   # nothing twice
            uploads = [a for t, a in fake.calls if t == "upload_url"]
            self.assertTrue(all(a["episode_id"] == "ep-sam" for a in uploads))
            # run 2 (the last chapter) on a fresh machine: the same cue list, an EMPTY work/sfx/processed
            m2 = Machine(d2)
            moved = [dict(c, file=c["file"].replace(d1, d2)) for c in cues]
            m2.save(moved)
            self.assertEqual(os.listdir(m2.processed), [])
            res = m2.finish(fake, store.restore_fn())
            self.assertTrue(res["ok"], res)
            for c in moved:
                self.assertEqual(read(c["file"]), originals[os.path.basename(c["file"])])   # the same bytes
            self.assertIn("2 restored from the Hub, 0 rebuilt", fake.finishes()[0]["note"])

    def test_a_reused_cue_with_no_stored_copy_is_rebuilt_from_its_library_sound(self):
        with tempfile.TemporaryDirectory() as d:
            fake = FakeHub()
            store = Store(fake)
            fake.stored["https://pub.r2.dev/lib/whoosh.mp3"] = b"ID3 a library whoosh"
            m = Machine(d)
            m.save([cue(m, 2, source_url="https://pub.r2.dev/lib/whoosh.mp3")])
            made = []

            def process(raw, out, length, kind, reverb):
                made.append((os.path.basename(raw), length, kind, reverb))
                write(out, b"RIFF rebuilt")
            res = m.finish(fake, store.restore_fn(process))
        self.assertTrue(res["ok"], res)
        self.assertEqual(made, [("s2-20-00-reused.mp3", 0.8, "whoosh", 0.1)])      # the cue's own cut and fades
        self.assertIn("0 restored from the Hub, 1 rebuilt", fake.finishes()[0]["note"])

    def test_the_source_comes_from_the_episode_when_the_cue_list_is_older(self):
        with tempfile.TemporaryDirectory() as d:
            fake = FakeHub()
            store = Store(fake)
            fake.stored["https://pub.r2.dev/lib/coin.mp3"] = b"ID3 a coin"
            m = Machine(d)
            old = cue(m, 3, sound_id="snd-coin")
            old.pop("cut_length_s")                                          # an older cue list
            m.save([old])
            ep = dict(EPISODE, sound_needs=[{"name": "coin drop on wood", "sounds": [
                {"id": "snd-coin", "source": "elevenlabs", "r2_url": "https://pub.r2.dev/lib/coin.mp3"}]}])
            got = []
            res = sfx.restore(m.cues(), ep, m.sfx_dir, download_fn=store.download, head_fn=fake.head,
                              process_fn=lambda raw, out, length, kind, rv: got.append(length) or write(out, b"x"))
        self.assertEqual(res["rebuilt"], ["cue 3"])
        self.assertAlmostEqual(got[0], 0.8)                                  # from the clip: end_s - start_s

    def test_an_older_reused_cue_finds_the_same_library_sound_again(self):
        with tempfile.TemporaryDirectory() as d:
            fake = FakeHub()
            store = Store(fake)
            fake.stored["https://pub.r2.dev/lib/thud.mp3"] = b"ID3 thud"
            m = Machine(d)
            old = cue(m, 7, sound_id="snd-thud", name="soft thud")
            m.save([old])
            searched = []

            def search(tool, args):
                searched.append(args)
                return [{"id": "snd-other", "r2_url": "https://pub.r2.dev/lib/other.mp3"},
                        {"id": "snd-thud", "r2_url": "https://pub.r2.dev/lib/thud.mp3"}]
            with mock.patch.dict(sys.modules, {"sound_index": mock.Mock(embed_text=lambda q: [[0.0] * 512])}):
                res = sfx.restore(m.cues(), EPISODE, m.sfx_dir, download_fn=store.download, head_fn=fake.head,
                                  process_fn=lambda raw, out, *a: write(out, b"x"),
                                  lookup_fn=lambda c: sfx.find_source(c, hub_fn=search))
        self.assertEqual(res["rebuilt"], ["cue 7"])
        self.assertEqual(store.downloads, ["https://pub.r2.dev/lib/thud.mp3"])     # the same sound, not another
        self.assertEqual(searched[0]["source"], "elevenlabs")
        self.assertIsNone(sfx.find_source({"name": "x"}))                        # no sound id: nothing to find

    def test_a_cue_whose_source_is_missing_fails_with_a_plain_message(self):
        with tempfile.TemporaryDirectory() as d:
            fake = FakeHub()
            store = Store(fake)
            m = Machine(d)
            m.save([cue(m, 4, source="elevenlabs", sound_id=None, cue="The receipt flies off")])
            res = m.finish(fake, store.restore_fn())
        self.assertFalse(res["ok"])
        self.assertTrue(res["fix_first"])                                 # 4 Dec 2026: made first, the stage not failed
        self.assertEqual(fake.finishes(), [])
        self.assertIn('the processed SFX for "The receipt flies off" at 0:40', res["message"])
        self.assertIn("cannot be rebuilt: no source sound is recorded for it", res["message"])
        self.assertIn("tools/sfx.py fill", res["do"])
        self.assertNotIn("upload_url", [t for t, _ in fake.calls])          # nothing uploaded

    def test_a_stored_copy_that_does_not_match_is_not_used(self):
        with tempfile.TemporaryDirectory() as d:
            fake = FakeHub()
            store = Store(fake)
            fake.stored["https://pub.r2.dev/x.wav"] = b"RIFF something else"
            m = Machine(d)
            m.save([cue(m, 6, source="elevenlabs", sound_id=None, processed_url="https://pub.r2.dev/x.wav",
                        processed_bytes=len(b"RIFF something else"), processed_sha256="0" * 64)])
            res = m.finish(fake, store.restore_fn())
        self.assertFalse(res["ok"])
        self.assertIn("the stored copy on the Hub does not match", res["message"])
        self.assertEqual(fake.finishes(), [])

    def test_the_cue_list_says_how_to_rebuild_each_cue(self):
        entries = [{"file": "work/sfx/processed/a.wav", "at_s": 1.0, "source": "reused", "length_s": 0.6, "max_s": 1.2,
                    "sound": {"sound_id": "snd-1", "r2_url": "https://pub.r2.dev/lib/a.mp3"},
                    "clip": {"cut": "onset", "kind": "hit"}},
                   {"file": "work/sfx/processed/b.wav", "at_s": 2.0, "source": "elevenlabs", "new_key": "softwhoosh",
                    "sound": {"sound_id": None}, "clip": {"cut": None, "kind": "whoosh"}}]
        a, b = sfx.mixer_cues(entries)
        self.assertEqual((a["source_url"], a["cut_length_s"], a["reverb"]), ("https://pub.r2.dev/lib/a.mp3", 0.6, 0.1))
        self.assertEqual((b["new_key"], b.get("source_url")), ("softwhoosh", None))   # set by `log --cues`


@unittest.skipUnless(HAVE, "needs numpy, scipy, soundfile and ffmpeg")
class RebuildIsExact(unittest.TestCase):
    def test_a_rebuilt_sfx_is_the_same_file_the_chapter_made(self):
        sr = 44100
        t = np.arange(int(4 * sr)) / sr
        x = 0.4 * np.sin(2 * np.pi * 300 * t) * np.exp(-((t - 1.5) / 0.6) ** 2)
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "library-whoosh.wav")
            sf.write(src, np.stack([x, x], axis=1).astype(np.float32), sr, subtype="FLOAT")
            entry = {"file": os.path.join(d, "processed", "s2.wav"), "at_s": 10.0, "cue": "the receipt flies off",
                     "name": "soft whoosh", "category": "whoosh", "length_s": 0.8, "source": "reused",
                     "sound": {"sound_id": "snd-w", "r2_url": "https://pub.r2.dev/lib/whoosh.wav"}}
            os.makedirs(os.path.dirname(entry["file"]))
            res = sfx.process(src, entry["file"], "reused", cue=entry, sound=entry["sound"])
            entry["clip"] = sfx.clip_info(res)
            first = read(entry["file"])
            (c,) = sfx.mixer_cues([entry])
            os.remove(c["file"])

            def dl(url, path):
                os.makedirs(os.path.dirname(path), exist_ok=True)
                shutil.copy(src, path)
                return path
            out = sfx.restore([c], None, d, download_fn=dl, head_fn=lambda u: None)
            self.assertEqual(out["rebuilt"], ["the receipt flies off"])
            self.assertEqual(read(c["file"]), first)           # the same trim, cut and curved fades


if __name__ == "__main__":
    unittest.main()
