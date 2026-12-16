"""Your taste, learned from the looks you pick (taste.py; the user's request of 2026-12-16)."""
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import claude_run  # noqa: E402
import idle_runner  # noqa: E402
import taste  # noqa: E402
from config import DEFAULTS  # noqa: E402
from tasks import plan_tasks  # noqa: E402

ABOUT = ("# About me\n\n## Added 2026-12-14\n12. **Phone:** a test phone.\n\n## How proposals use this profile\n"
         "- Every proposal states a definition of done.\n\n---\n\n## Gemini's profile (verbatim)\n- stuff\n")
TASTE = ("## Taste (learned from the looks you picked; Claude keeps it)\nWhat the looks show.\n\n### Design\n"
         "- Warm, dark screens (a hint; from p, 2026-12-16)\n\n")


class TasteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="tastetest-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.design = self.tmp / "design"
        self.design.mkdir()
        (self.design / "looks.md").write_text("# Looks\n\n## Look 1: Late show\nA cinema after dark.\n\n"
                                              "## Look 2: Listings\nA printed TV guide.\n", encoding="utf-8")
        self.queue = self.tmp / "ideas" / taste.QUEUE

    def test_a_pick_leaves_a_note_until_it_is_learned(self):
        taste.note_pick(self.queue, "p", self.design, [1], "real posters", {1: "warm", "2": "  ", 3: "bold"})
        [note] = taste.pending(self.queue)
        self.assertEqual((note["picks"], note["opinions"]), ([1], {"1": "warm", "3": "bold"}))   # empty ones dropped
        self.assertEqual(note["looks"]["2"], {"name": "Listings", "about": "A printed TV guide."})
        text = taste.notes_text([note])
        for line in ("**Look 1: Late show** (PICKED)", "**Look 2: Listings** (not picked)", 'The user said: "warm"',
                     "note with the pick: \"real posters\""):
            self.assertIn(line, text)
        time.sleep(0.02)
        taste.note_pick(self.queue, "q", self.design, [1, 2], "", {})   # left during the run: waits for the next
        taste.mark_learned(self.queue, note["at"])
        self.assertEqual([n["app"] for n in taste.pending(self.queue)], ["q"])
        self.assertIn("ticked looks 1, 2 to combine", taste.notes_text(taste.pending(self.queue)))

    def test_only_the_taste_section_counts_as_its_own(self):
        with_section = ABOUT.replace("## How proposals", TASTE + "## How proposals")
        self.assertEqual(taste.without_section(with_section), taste.without_section(ABOUT))
        self.assertNotEqual(taste.without_section(with_section.replace("test phone", "phone")),
                            taste.without_section(ABOUT))

    def test_the_look_runs_lean_on_it(self):
        about = self.tmp / "about-me.md"
        about.write_text(ABOUT, encoding="utf-8")
        self.assertEqual(taste.looks_note(about), "")                  # nothing learned yet: no note
        about.write_text(ABOUT.replace("## How proposals", TASTE + "## How proposals"), encoding="utf-8")
        note = taste.looks_note(about)
        self.assertIn("> - Warm, dark screens", note)
        self.assertNotIn("Every proposal states", note)                # only the Taste section
        self.assertIn("one may try something else", note)

    def test_the_planner_learns_when_there_are_notes(self):
        tasks = plan_tasks([], [], {}, {}, time.time(), DEFAULTS, time.time(), taste_due=True)
        self.assertIn("taste", [t.kind for t in tasks])
        tasks = plan_tasks([], [], {}, {"taste:": DEFAULTS["runs"]["max_attempts"]}, time.time(), DEFAULTS,
                           time.time(), taste_due=True)
        self.assertNotIn("taste", [t.kind for t in tasks])


class TasteRunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="tasterun-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        ideas = self.tmp / "ideas"
        ideas.mkdir()
        self.about = ideas / "about-me.md"
        self.about.write_text(ABOUT, encoding="utf-8")
        design = self.tmp / "design"
        design.mkdir()
        (design / "looks.md").write_text("## Look 1: Late show\nx\n", encoding="utf-8")
        taste.note_pick(ideas / taste.QUEUE, "p", design, [1], "", {1: "warm"})
        self.queue = ideas / taste.QUEUE
        for name, value in (("IDEAS", ideas),):
            orig = getattr(idle_runner, name)
            setattr(idle_runner, name, value)
            self.addCleanup(setattr, idle_runner, name, orig)
        orig_run = claude_run.run
        self.addCleanup(setattr, claude_run, "run", orig_run)
        self.opts = SimpleNamespace(model=None, effort=None, force=True)
        from decide import Task
        self.task = Task("taste", "learn your taste from the looks you picked", 2, {})

    def run_with(self, write):
        def fake(spec, cfg, reading, **kw):
            self.spec = spec
            write()
            return claude_run.RunResult("r1", "finished", time.time() - 5, time.time(), exit_code=0)
        claude_run.run = fake
        st = {"attempts": {}, "meta": {}}
        return idle_runner.run_taste_task(self.task, DEFAULTS, st, None, self.opts), st

    def test_the_run_adds_the_section_and_the_notes_are_learned(self):
        rec, st = self.run_with(lambda: self.about.write_text(
            ABOUT.replace("## How proposals", TASTE + "## How proposals"), encoding="utf-8"))
        self.assertTrue(rec["ok"], rec["note"])
        self.assertEqual(self.spec.writable, [str(self.about)])
        self.assertIn("**Look 1: Late show** (PICKED)", self.spec.prompt)
        self.assertEqual(taste.pending(self.queue), [])
        self.assertEqual(idle_runner.cost_key(rec), "taste")

    def test_a_change_outside_the_section_is_undone(self):
        rec, st = self.run_with(lambda: self.about.write_text(
            ABOUT.replace("test phone", "new phone").replace("## How proposals", TASTE + "## How proposals"),
            encoding="utf-8"))
        self.assertFalse(rec["ok"])
        self.assertEqual(self.about.read_text(encoding="utf-8"), ABOUT)   # the profile is the user's
        self.assertEqual(len(taste.pending(self.queue)), 1)               # tried again later
        self.assertEqual(st["attempts"]["taste:"], 1)


if __name__ == "__main__":
    unittest.main()
