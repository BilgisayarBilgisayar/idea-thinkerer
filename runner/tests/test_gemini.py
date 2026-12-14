import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import gemini  # noqa: E402

# `agy usage --json` on 2026-12-07 (nothing used yet: the reset times only move with the clock)
OUT = json.dumps({"conversation_id": "", "status": "SUCCESS", "response": "...", "command": {"name": "usage", "data": {
    "groups": [
        {"name": "Gemini Models", "description": "Models within this group: Gemini 4 Neon, Gemini 4 Carbon",
         "buckets": [{"id": "gemini-weekly", "window": "weekly", "remaining_fraction": 0.62,
                      "reset_time": "2026-12-14T19:28:39Z"},
                     {"id": "gemini-5h", "window": "5h", "remaining_fraction": 1,
                      "reset_time": "2026-12-08T00:28:39Z"}]},
        {"name": "Claude and GPT models", "buckets": [{"id": "3p-weekly", "window": "weekly",
                                                       "remaining_fraction": 1, "reset_time": "1970-01-01T00:00:00Z"}]}]}}})


class QuotaTests(unittest.TestCase):
    def test_parse(self):
        q = gemini.parse_quota(OUT, 100.0)
        self.assertEqual(q["weekly"]["used"], 38.0)
        self.assertTrue(q["weekly"]["started"])
        self.assertEqual(q["weekly"]["resets_at"], gemini.epoch("2026-12-14T19:28:39Z"))
        self.assertEqual((q["five_hour"]["used"], q["five_hour"]["started"]), (0.0, False))
        self.assertEqual(q["models"], "Gemini 4 Neon, Gemini 4 Carbon")
        for bad in ("", "not json", json.dumps({"command": {"data": {"groups": []}}})):
            self.assertIsNone(gemini.parse_quota(bad, 1.0))

    def test_read_in_the_background(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "gemini_usage.json"
            done = threading.Event()

            def read():
                done.set()
                return gemini.parse_quota(OUT, time.time())

            quota = gemini.Quota(path, read)
            self.assertIsNone(quota.get())                    # nothing yet: the page doesn't wait
            self.assertTrue(done.wait(5))
            for _ in range(100):                              # until the refresh is over, file written
                if not quota.busy:
                    break
                time.sleep(0.05)
            self.assertFalse(quota.busy)
            self.assertEqual(quota.get()["weekly"]["used"], 38.0)


class CostTests(unittest.TestCase):
    def test_call_cost(self):
        usage = {"input_tokens": 1_000_000, "output_tokens": 100_000, "thinking_tokens": 100_000,
                 "cache_read_tokens": 0}
        self.assertAlmostEqual(gemini.call_cost(usage, "gemini-4-neon-high"), 3 + 0.2 * 15)

    def test_cache_reads_are_apart_from_input(self):
        # A real agy result (checks\t14, 2026-12-14): cache reads larger than input, and
        # total_tokens = input + output. Input must not shrink by the cache reads.
        usage = {"input_tokens": 47472, "output_tokens": 988, "thinking_tokens": 549,
                 "cache_read_tokens": 110166, "total_tokens": 48460}
        self.assertEqual(usage["input_tokens"] + usage["output_tokens"], usage["total_tokens"])
        expected = (47472 * 3.0 + (988 + 549) * 15.0 + 110166 * 0.15) / 1e6
        self.assertAlmostEqual(gemini.call_cost(usage, "gemini-4-neon-high"), expected)

    def test_review_costs_reads_only_the_lab(self):
        with tempfile.TemporaryDirectory() as tmp:
            lab = Path(tmp) / "lab"
            session = lab / "watch" / ".council" / "2026-12-07-plan-review"
            session.mkdir(parents=True)
            (session / "meta.json").write_text(json.dumps({"calls": [
                {"time": "2026-12-07T21:00:00+03:00", "model": "gemini-4-neon-high",
                 "usage": {"input_tokens": 200_000, "output_tokens": 20_000, "thinking_tokens": 0}},
                {"time": "2026-11-01T21:00:00+03:00", "model": "gemini-4-neon-high",
                 "usage": {"input_tokens": 1_000_000}}]}), encoding="utf-8")
            since = gemini.epoch("2026-12-07T00:00:00+03:00")
            out = gemini.review_costs(lab, since)
            self.assertEqual(out["calls"], 1)
            self.assertAlmostEqual(out["dollars"], 0.6 + 0.3)
            self.assertAlmostEqual(out["by_item"]["watch"], 0.9)
            self.assertEqual(gemini.review_costs(Path(tmp) / "none", 0)["calls"], 0)


if __name__ == "__main__":
    unittest.main()
