"""The map of v2 itself (checks\\v2_map.py): it holds every step of the plan, and a report makes a step done."""
import support

import json
import sys
import threading
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "checks"))

import v2_map  # noqa: E402
from thinkerer.flows import maps  # noqa: E402
from thinkerer.web import server  # noqa: E402


class V2Map(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / "MAP.md").read_text(encoding="utf-8")

    def test_it_holds_every_step_of_the_plan(self):
        """A step that joins the plan gets its plain words in MAP.md, and one that goes leaves it."""
        self.assertEqual(sorted(v2_map.planned()), sorted(v2_map.titles(self.text)))
        self.assertEqual(maps.problems(self.text), [])
        self.assertEqual(maps.tag_problems(maps.parse(self.text), v2_map.steps(self.text)), [])

    def test_a_report_makes_a_step_done(self):
        with support.temp_root() as root:
            (root / "steps").mkdir()
            (root / "PLAN.md").write_bytes((ROOT / "PLAN.md").read_bytes())
            (root / "steps" / "45-report.md").write_text("# Step 45\n", encoding="utf-8")
            self.assertEqual([step.n for step in v2_map.steps(self.text, root) if step.done], [45])

    def test_the_page_gets_it(self):
        with support.temp_root() as root:
            running = server.make_server(lambda: v2_map.context(root / "data"), port=0, site=v2_map.SITE)
            thread = threading.Thread(target=running.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
            thread.start()
            try:
                at = f"http://127.0.0.1:{running.server_address[1]}/api/view/app?name={v2_map.APP}&tab=map"
                with urllib.request.urlopen(at, timeout=10) as answer:
                    shown = json.load(answer)["view"]["map"]
            finally:
                running.shutdown()
                running.server_close()
                thread.join(5)
        self.assertEqual((shown["title"], shown["problems"], shown["loose"]), ("Idea thinkerer v2", [], []))
        self.assertIn(f"{shown['whole']['done']} of {len(v2_map.planned())} steps built.", shown["subtitle"])


if __name__ == "__main__":
    unittest.main()
