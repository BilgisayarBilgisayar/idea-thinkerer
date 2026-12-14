import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import costs  # noqa: E402

T0 = 1796700000.0                    # a Monday in December 2026


def reply(mid: str, at: float, model: str = "claude-opus-5-5", **usage) -> str:
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(at))
    u = {"input_tokens": 0, "output_tokens": 0, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0, **usage}
    return json.dumps({"type": "assistant", "timestamp": stamp, "requestId": "r" + mid,
                       "message": {"id": mid, "model": model, "usage": u, "content": []}}) + "\n"


class PriceTest(unittest.TestCase):
    def test_every_kind_of_token(self):
        usage = {"input_tokens": 1_000_000, "output_tokens": 1_000_000, "cache_read_input_tokens": 1_000_000,
                 "cache_creation_input_tokens": 3_000_000,
                 "cache_creation": {"ephemeral_5m_input_tokens": 1_000_000, "ephemeral_1h_input_tokens": 2_000_000}}
        self.assertAlmostEqual(costs.reply_cost(usage, "claude-opus-5-5"), 4 + 20 + 0.2 + 5 + 2 * 8)
        self.assertAlmostEqual(costs.reply_cost({**usage, "speed": "fast"}, "claude-opus-5-5"), 2 * (45.2))

    def test_without_the_split_writes_count_as_five_minute(self):
        self.assertAlmostEqual(costs.reply_cost({"cache_creation_input_tokens": 1_000_000}, "claude-sonnet-5-5"), 2.5)

    def test_model_names(self):
        self.assertEqual(costs.price_of("claude-opus-5-5[1m]"), costs.PRICES["claude-opus-5-5"])
        self.assertEqual(costs.price_of("claude-opus-5-20260301"), costs.PRICES["claude-opus-5"])
        self.assertEqual(costs.price_of("claude-opus-5-5"), costs.PRICES["claude-opus-5-5"])   # not Opus 5's
        self.assertIsNone(costs.price_of("<synthetic>"))
        self.assertIsNone(costs.reply_cost({"output_tokens": 5}, "<synthetic>"))


class ChatsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.chats = costs.Chats(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel: str, text: str, mode: str = "w") -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, mode, encoding="utf-8") as f:
            f.write(text)
        return path

    def test_counts_each_reply_once_and_skips_private_folders(self):
        one = reply("a", T0, output_tokens=1_000_000)                      # $20
        self.write("C--Users-me/s1.jsonl", one + one + json.dumps({"type": "user"}) + "\n")
        self.write("C--Users-me/s1/subagents/x.jsonl", reply("b", T0, input_tokens=1_000_000))    # $4
        self.write("C--Users-me/s2.jsonl", one + reply("c", T0, "<synthetic>"))    # a resumed copy
        self.write("c--Projects-Building-Acc/s3.jsonl", reply("d", T0, output_tokens=9_000_000))
        self.write("C--Projects--claude-lab-thing/s4.jsonl", reply("e", T0, output_tokens=9_000_000))
        t = self.chats.totals(T0 - 1)
        self.assertAlmostEqual(t["dollars"], 24)
        self.assertEqual((t["replies"], t["unpriced"]), (3, 1))
        self.assertEqual(set(t["by_place"]), {"your home folder"})
        self.assertNotIn("c--Projects-Building-Acc/s3.jsonl", str(list(self.chats.files)))

    def test_reads_only_what_was_added(self):
        path = self.write("c--Projects-app/s.jsonl", reply("a", T0, output_tokens=1_000_000))
        self.assertAlmostEqual(self.chats.totals(T0 - 1)["dollars"], 20)
        self.write("c--Projects-app/s.jsonl", reply("b", T0 + 10, output_tokens=1_000_000) + '{"type": "assist', "a")
        self.chats.scan(force=True)
        self.assertAlmostEqual(self.chats.totals(T0 - 1)["dollars"], 40)           # the half line waits
        self.assertEqual(self.chats.files[str(path)]["offset"], path.stat().st_size - len('{"type": "assist'))
        self.assertAlmostEqual(self.chats.totals(T0 + 5)["dollars"], 20)           # by time
        self.assertEqual(self.chats.totals(T0 - 1)["by_place"], {"app": 40})

    def test_no_folder_at_all(self):
        self.assertEqual(costs.Chats(self.root / "nope").totals(0)["dollars"], 0)


class RunsTest(unittest.TestCase):
    RUNS = [{"kind": "execute", "file": "lab/watch", "started": T0, "cost_usd": 2.5},
            {"kind": "propose", "file": "watch.md", "started": T0 - 9 * 86400, "cost_usd": 0.5},
            {"kind": "revise", "file": "C:/x/ideas/proposals/watch.md", "started": T0, "cost_usd": 0.25},
            {"kind": "audit", "file": "C:/p/.claude_audits", "started": T0, "cost_usd": 0.1},
            {"kind": "probe", "file": "", "started": T0, "cost_usd": None}]

    def test_week_and_items(self):
        t = costs.run_totals(self.RUNS, T0 - 86400)
        self.assertAlmostEqual(t["dollars"], 2.85)
        self.assertEqual(t["runs"], 3)
        self.assertEqual(costs.item_cost(self.RUNS, "watch"), (3.25, 3))
        self.assertEqual(costs.item_of(self.RUNS[3]), "")

    def test_week_bounds(self):
        reading = SimpleNamespace(seven_day=SimpleNamespace(resets_at=T0 + 3600))
        self.assertEqual(costs.week_bounds(reading, T0), (T0 + 3600 - 7 * 86400, T0 + 3600))
        self.assertEqual(costs.week_bounds(None, T0), (T0 - 7 * 86400, T0))

    def test_dollars(self):
        self.assertEqual((costs.dollars(3.456), costs.dollars(1234.5)), ("$3.46", "$1,234"))


class ProjectCostTest(unittest.TestCase):
    RUNS = [{"kind": "execute", "file": "lab/watch", "cost_usd": 2.0},
            {"kind": "propose", "file": "watch.md", "cost_usd": 0.5},
            {"kind": "execute", "file": "lab/other", "cost_usd": 9.0},
            {"kind": "audit_propose", "file": "proposals/audit-setup-app.md", "cost_usd": 0.25},
            {"kind": "audit_setup", "file": "C:\\Projects\\_claude\\copies\\app", "cost_usd": 0.125},
            {"kind": "audit", "file": "C:/Projects/app", "cost_usd": 0.125},
            {"kind": "audit", "file": "C:/Projects/app-2", "cost_usd": 7.0},
            {"kind": "map", "file": "projects/app/MAP.md", "cost_usd": 0.5},
            {"kind": "requests", "file": "projects/app/requests.json", "cost_usd": None}]
    FOLDERS = ["C:\\Projects\\_claude\\copies\\app", "C:\\Projects\\app"]

    def test_shares(self):
        share = [costs.project_share(r, "app", self.FOLDERS, {"watch"}) for r in self.RUNS]
        self.assertEqual(share, ["built", "built", "", "kept", "kept", "kept", "", "kept", "kept"])

    def test_total_with_reviews_and_chats(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for folder, mid in (("C--Projects-app", "a"), ("C--Projects-app-2", "b"), ("C--Users-me", "c")):
                (root / folder).mkdir()
                (root / folder / "s.jsonl").write_text(reply(mid, T0, output_tokens=1_000_000), encoding="utf-8")
            c = costs.project_cost(self.RUNS, "app", self.FOLDERS, {"watch"}, {"watch": 1.0, "other": 5.0},
                                   costs.Chats(root))
        self.assertEqual((c["built"], c["kept"], c["reviews"], c["chats"], c["runs"]), (2.5, 1.0, 1.0, 20.0, 6))
        self.assertAlmostEqual(c["total"], 24.5)

    def test_chat_folder(self):
        self.assertEqual(costs.chat_folder("C:\\Projects\\_claude"), "c--projects--claude")
        self.assertEqual(costs.chat_folder("C:\\Projects\\_claude\\"), "c--projects--claude")

    def test_audit_setup_file_is_slugged(self):
        run = {"kind": "audit_propose", "file": "proposals/audit-setup-building-acc.md", "cost_usd": 1.0}
        self.assertEqual(costs.project_share(run, "Building_Acc", [], set()), "kept")

    def test_closed_folders_and_the_ones_inside(self):
        self.assertTrue(costs.shut("c--projects-x", ["c--projects-x"]))
        self.assertTrue(costs.shut("C--Projects-x-app", ["c--projects-x"]))
        self.assertFalse(costs.shut("c--projects-xy", ["c--projects-x"]))


if __name__ == "__main__":
    unittest.main()
