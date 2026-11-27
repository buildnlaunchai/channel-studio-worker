"""Hub batch 5, phase 3: the lip-sync cache writes that got HTTP 409 (DIT "The Lost Hour" V2's render).

The Hub answered 409 {in_progress} to asset_cache_put retries when a first try had died before it stored its answer
(ytch-worker requests.ts now takes such a claim over). On the worker side: asset_cache_put sends no request_id (it is
an upsert by hash, repeat-safe by itself), a failed put re-reads the cache before it gives up (it may have happened),
and two lines that share a lip-sync key are stored once."""
import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
import asset_cache  # noqa: E402
import eleven_tts  # noqa: E402


def load_bin_hub():
    loader = importlib.machinery.SourceFileLoader("bin_hub", os.path.join(REPO, "bin", "hub"))
    spec = importlib.util.spec_from_loader("bin_hub", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class Hub409(Exception):
    pass


class FakeHub:
    """upload_url, asset_cache_put (fails like Lost Hour V2's 409, or works) and asset_cache_get."""

    def __init__(self, put_fails=0, stored_anyway=False):
        self.put_fails, self.stored_anyway = put_fails, stored_anyway
        self.cache, self.calls = {}, []

    def __call__(self, tool, args):
        self.calls.append((tool, args))
        if tool == "upload_url":
            key = f"ytch/cache/2026-11/x-{len(self.calls)}-{args['file_name']}"
            return {"signedUrl": "https://r2.example/put", "contentType": "application/json", "key": key, "publicUrl": "https://pub.example/" + key}
        if tool == "asset_cache_put":
            if self.put_fails:
                self.put_fails -= 1
                if self.stored_anyway:          # the write happened, only the answer was lost
                    self.cache.setdefault(args["hash"], {"r2_key": args["r2_key"], "url": "https://pub.example/" + args["r2_key"], "meta": args["meta"]})
                raise Hub409("The Hub did not answer after 7 tries (HTTP 409). This write may or may not have happened.")
            first = self.cache.setdefault(args["hash"], {"r2_key": args["r2_key"], "url": "https://pub.example/" + args["r2_key"], "meta": args["meta"]})
            return {"hash": args["hash"], "stored": first["r2_key"] == args["r2_key"], "r2_key": first["r2_key"]}
        if tool == "asset_cache_get":
            return {"hits": {h: self.cache[h] for h in args["hashes"] if h in self.cache}}
        raise AssertionError(tool)


class CachePut(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, "L1.mouth.json")
        with open(self.path, "w") as f:
            json.dump({"mouth": [{"start": 0, "end": 0.2, "value": "X"}]}, f)
        self.puts = []

    def put_fn(self, url, path, ct):
        self.puts.append(path)

    def test_bin_hub_sends_no_request_id_for_the_cache_upsert(self):
        hub = load_bin_hub()
        self.assertNotIn("asset_cache_put", hub.WRITE_TOOLS)
        self.assertIn("asset_cache_put", hub.TOOLS)
        self.assertIn("log_asset", hub.WRITE_TOOLS)          # other writes keep their stored answer

    def test_a_409_whose_write_happened_is_recovered_by_a_re_read(self):
        h = FakeHub(put_fails=1, stored_anyway=True)
        got = asset_cache.put("tts", "a" * 64, self.path, {"mouth": []}, h, self.put_fn)
        self.assertTrue(got and got.get("recovered"))
        self.assertEqual([t for t, _ in h.calls], ["upload_url", "asset_cache_put", "asset_cache_get"])

    def test_a_409_whose_write_did_not_happen_is_a_warning_never_a_failure(self):
        h = FakeHub(put_fails=1, stored_anyway=False)
        self.assertIsNone(asset_cache.put("tts", "b" * 64, self.path, {}, h, self.put_fn))

    def test_the_same_write_twice_is_one_entry(self):
        h = FakeHub()
        a = asset_cache.put("tts", "c" * 64, self.path, {}, h, self.put_fn)
        b = asset_cache.put("tts", "c" * 64, self.path, {}, h, self.put_fn)
        self.assertTrue(a["stored"])
        self.assertEqual(b["r2_key"], a["r2_key"])          # the first entry stays; no error
        self.assertEqual(len(h.cache), 1)

    def test_lines_that_share_a_lip_sync_key_are_stored_once(self):
        h = FakeHub()
        clips = [{"line_id": "L1", "mouth": [{"start": 0, "end": 0.2, "value": "X"}]},
                 {"line_id": "L4", "mouth": [{"start": 0, "end": 0.2, "value": "X"}]},      # "Yes." again, same voice
                 {"line_id": "L5", "mouth": [{"start": 0, "end": 0.3, "value": "B"}]}]
        keys = {"L1": "d" * 64, "L4": "d" * 64, "L5": "e" * 64}
        n = eleven_tts.mouths_store(clips, keys, {}, self.tmp, h, self.put_fn)
        self.assertEqual(n, 2)
        self.assertEqual(sum(1 for t, _ in h.calls if t == "asset_cache_put"), 2)
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "L4.mouth.json")))   # each line still keeps its own file


if __name__ == "__main__":
    unittest.main()
