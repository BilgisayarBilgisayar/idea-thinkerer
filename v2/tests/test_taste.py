"""flows\\taste.py (step 37): v1's cases for L009 to L014 and L038, with the section file."""
import support  # noqa: F401

import threading
import unittest
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import phases
from thinkerer.engine.phases import RunResult
from thinkerer.flows import about_me, learn, registry, taste
from thinkerer.store import files, history, journal, runs

NOW = support.NOW
ABOUT = "# About me\n\n## Work\n- piyano\n\n## Taste\n- old\n\n## How proposals use this profile\nShort.\n"
LOOKS = "# Looks\n\n## Look 1: Quiet\nSoft greys.\n\n## Look 2 - Loud\nBright.\n"


class Base(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.now = NOW
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=lambda: self.now)
        self.about = self.root / "ideas" / "about-me.md"
        files.write_text(self.about, ABOUT)
        self.design = self.root / "projects" / "demo" / "work" / "w" / "design"
        files.write_text(self.design / "looks.md", LOOKS)

    def pick(self, app="demo", note="the quiet one", opinions=None):
        taste.note_pick(self.ctx, app, self.design, [2, 1, 2], note, opinions or {})

    def tasks(self):
        return taste.FLOW.tasks(self.ctx, self.ctx.config, self.now)

    def run_with(self, body, stop="finished", task=None, meanwhile=None):
        if task is None:
            task, = self.tasks()
        phase = phases.REGISTRY.get(task.phase)
        spec = phases.build_spec(self.ctx, phase, task, failures=0)
        if body is not None:
            files.write_text(spec.wrap_up_writable[0], body)
        if meanwhile:
            meanwhile()
        return spec, phase.settle(self.ctx, task, RunResult("r", stop, self.now, self.now + 9))


class Notes(Base):
    def test_a_pick_leaves_a_note_until_it_is_learned(self):
        """L009, L010, L011, L038: app, picks, words (empty dropped), note and each look's name and description."""
        self.pick(opinions={1: "  çok   güzel ", 2: " ", "x": "no"})
        note, = taste.pending(self.ctx)
        self.assertEqual((note["app"], note["picks"], note["note"], note["opinions"]),
                         ("demo", [1, 2], "the quiet one", {"1": "çok güzel"}))
        self.assertEqual(note["looks"]["2"], {"name": "Loud", "about": "Bright."})
        said = taste.notes_text([note])
        for part in ("**Look 1: Quiet** (PICKED). Soft greys.", 'The user said: "çok güzel"',
                     "ticked looks 1, 2 to combine them", 'note with the pick: "the quiet one"', "### Pick 1: demo"):
            self.assertIn(part, said)
        taste.note_pick(self.ctx, "demo", self.design, [1], "", {})
        self.assertIn("(not picked)", taste.notes_text(taste.pending(self.ctx)))
        self.now += 100
        self.pick()
        taste.mark_learned(self.ctx, NOW)
        self.assertEqual([n["at"] for n in taste.pending(self.ctx)], [NOW + 100])

    def test_nothing_for_a_strict_app_or_a_test_item(self):
        """A strict app's picks and words never go into what is learned, and neither does a test item's."""
        rules = self.root / "projects" / "demo" / "rules.json"
        files.write_text(rules, '{"rules": {"privacy": "strict"}}')
        self.pick()
        self.assertFalse((self.root / "ideas" / "taste.json").exists())
        files.write_text(rules, "{")                                   # can't be known: taken as strict
        self.pick()
        self.assertEqual(taste.pending(self.ctx), [])
        rules.unlink()
        self.pick()
        files.write_text(rules, '{"rules": {"privacy": "strict"}}')               # strict afterwards: left out too
        self.assertEqual((taste.pending(self.ctx), self.tasks()), ([], []))
        rules.unlink()
        files.write_text(self.design.parent / "PROPOSAL.md", "# T\nStatus: APPROVED\nOrigin: test run\n")
        taste.note_pick(self.ctx, "demo", self.design, [1], "no", {})
        self.assertEqual(len(taste.pending(self.ctx)), 1)

    def test_broken_notes_are_kept_aside(self):
        queue = self.root / "ideas" / "taste.json"
        files.write_text(queue, "{")
        self.assertEqual(taste.pending(self.ctx), [])
        self.pick()
        self.assertEqual(len(taste.pending(self.ctx)), 1)
        self.assertTrue(list(queue.parent.glob("taste.json.broken-*")))

    def test_odd_notes_dont_break_the_text(self):
        self.assertIn("Pick 1", taste.notes_text([{"at": "x", "picks": ["a", 1], "looks": 3, "opinions": None}]))
        self.assertEqual(taste.clean_opinions({"\u00b2": "raised", "2": "two"}), {"2": "two"})
        self.assertIn("Look \u00b2", taste.notes_text([{"picks": [2], "looks": {"\u00b2": {}, "1": {}}}]))

    def test_picks_at_once(self):
        """Picks left at the same moment are all kept, under the taste lock."""
        threads = [threading.Thread(target=self.pick, kwargs={"note": str(n)}) for n in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(n["note"] for n in taste.pending(self.ctx)), [str(n) for n in range(8)])

    def test_the_look_runs_lean_on_it(self):
        """L013: the Taste section alone, quoted, one look may try something else; nothing before anything is learned."""
        files.write_text(self.about, "## Work\n- secret work\n")
        self.assertEqual(taste.looks_note(self.ctx), "")
        files.write_text(self.about, ABOUT)
        note = taste.looks_note(self.ctx)
        self.assertIn("> - old", note)
        self.assertIn("something else", note)
        self.assertNotIn("piyano", note)


class TheRun(Base):
    def test_the_planner(self):
        """Q046: a taste run while notes wait, until its tries run out."""
        self.assertEqual(self.tasks(), [])
        self.pick()
        task, = self.tasks()
        self.assertEqual((task.kind, task.cost, task.band, task.phase), ("taste", 2.0, 6, "taste"))
        runs.set_tries(self.ctx, phases.REGISTRY.get("taste").tries_key(task), 2)
        self.assertEqual(self.tasks(), [])

    def test_what_it_may(self):
        """L014: its own file only, never about-me.md; the prompt carries the notes; Claude only."""
        self.pick()
        spec, _done = self.run_with("- a\n")
        self.assertIsNone(phases.REGISTRY.get("taste").job)
        self.assertEqual(spec.writable, spec.wrap_up_writable)
        self.assertEqual(sorted(spec.tools), ["Read", "Write"])
        self.assertIn("the quiet one", spec.prompt)
        self.assertIn(spec.writable[0], spec.prompt)
        self.assertEqual(phases.REGISTRY.get("taste").cost_key, "taste")
        for name in ("inbox.md", "about-me.md"):
            self.assertTrue([d for d in spec.deny if d.startswith("Edit(") and d.endswith(f"/ideas/{name})")], name)

    def test_a_section_written_while_an_action_ends(self):
        """E33: Take it back on Keep never takes the new Taste section away, whose picks count as learned."""
        self.pick()
        learn.paste(self.ctx, "climbs", "Gemini")
        point, = learn.waiting(self.ctx)
        done = support.as_an_action_ends(lambda: learn.keep(self.ctx, point.id), lambda: self.run_with("- likes quiet\n")[1])
        self.assertTrue(done.ok, done.note)
        with self.assertRaises(journal.JournalError):
            journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
        self.assertEqual(about_me.section(files.read_text(self.about), "Taste"), "- likes quiet")

    def test_a_settle_that_cannot_have_the_lock(self):
        """The record says so, and the picks wait for the next run."""
        self.pick()
        with support.journal_held(self.ctx):
            _spec, done = self.run_with("- a\n")
        self.assertEqual((done.ok, done.note), (False, registry.BUSY))
        self.assertEqual((files.read_text(self.about), len(self.tasks())), (ABOUT, 1))

    def test_the_notes_are_learned(self):
        """L011, L014."""
        self.pick()
        _spec, done = self.run_with("\ufeff- likes quiet\r\n\r\n### Design\r\n- soft (sure; demo)\r\n")
        self.assertTrue(done.ok, done.note)
        self.assertEqual(about_me.section(files.read_text(self.about), "Taste"),
                         "- likes quiet\n\n### Design\n- soft (sure; demo)")
        self.assertEqual(taste.pending(self.ctx), [])

    def test_a_crash_before_the_notes_are_marked(self):
        """The section is in place first, so a crash leaves the notes to be read again, never lost."""
        self.pick()
        with mock.patch.object(taste, "mark_learned", side_effect=OSError("disk")), self.assertRaises(OSError):
            self.run_with("- a\n")
        self.assertEqual(about_me.section(files.read_text(self.about), "Taste"), "- a")
        self.assertEqual(len(taste.pending(self.ctx)), 1)

    def test_a_pick_left_during_the_run_waits(self):
        """L011."""
        self.pick()
        def later():
            self.now += 5
            self.pick(note="late")
        _spec, done = self.run_with("- a\n", meanwhile=later)
        self.assertTrue(done.ok)
        self.assertEqual([n["note"] for n in taste.pending(self.ctx)], ["late"])

    def test_the_users_own_edit_of_the_section_is_not_lost(self):
        self.pick()
        edited = ABOUT.replace("- old", "- old\n- mine")
        _spec, done = self.run_with("- a\n", meanwhile=lambda: files.write_text(self.about, edited))
        self.assertFalse(done.ok)
        self.assertEqual((files.read_text(self.about), len(taste.pending(self.ctx))), (edited, 1))

    def test_cut_short_is_not_a_section(self):
        self.pick()
        for stop in ("wrap-up: quota", "killed: quota"):
            _spec, done = self.run_with("- a\n", stop=stop)
            self.assertFalse(done.ok)
            self.assertEqual(files.read_text(self.about), ABOUT)

    def test_a_rule_line_in_the_body_fails(self):
        self.pick()
        _spec, done = self.run_with("- a\n---\n- b\n")
        self.assertFalse(done.ok)
        self.assertEqual(files.read_text(self.about), ABOUT)

    def test_an_unreadable_profile_is_left_alone(self):
        self.pick()
        self.about.write_bytes(b"\xff")
        self.assertEqual(self.tasks(), [])

    def test_the_earlier_section_is_in_the_history(self):
        """The section as it was is committed before the new one replaces it."""
        support.git("init", "-q", cwd=self.root / "ideas")
        history.commit(self.ctx, "ideas", "start", [self.about])
        files.write_text(self.about, ABOUT.replace("- old", "- edited by hand"))
        self.pick()
        _spec, done = self.run_with("- a\n")
        self.assertTrue(done.ok)
        got = support.git("log", "-p", "--", "about-me.md", cwd=self.root / "ideas")
        self.assertIn("+- edited by hand", got.stdout)


if __name__ == "__main__":
    unittest.main()
