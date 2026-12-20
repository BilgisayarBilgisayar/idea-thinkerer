"""Work items: store\\work.py (G2 brief, step 08). v1's ProgressTests, LabTests.test_append_note_and_load_items,
the tick and step_title cases and webui's EditTests.test_answer_question, rebuilt on temporary folders."""
import support  # noqa: F401

import os
import threading
import time
import unittest
from pathlib import Path

from thinkerer.context import Context
from thinkerer.store import files, work
from thinkerer.store.work import WorkError

PROGRESS = """# Progress: Test item
State: ACTIVE
Base: testrepo @ abc123

## Steps
- [x] 01 Add helper: utils.py (about 5% of a window) 2026-12-02
- [ ] 02 Add tests: tests/test_utils.py (about 7% of a window)
- [ ] 3. Update README

## Needs from you
- after step 02: run pytest

## Notes for the next run
- helper done

## Extra
text
"""

BLOCKED = """# Progress: Throwaway
State: BLOCKED
## Steps
- [x] 01 a done 2026-12-02
- [ ] 02 b (about 5% of a window)

## Needs from you
- after step 02: run it

## Notes for the next run
- earlier note

## Question for you
Which units?
"""


def make_ctx(base: Path) -> Context:
    data = base / "data"
    data.mkdir(exist_ok=True)
    return Context(data=data, code=base / "code" / "v2", config={}, settings={}, projects={},
                   clock=support.fixed_clock())


class Base(unittest.TestCase):
    def setUp(self) -> None:
        cm = support.temp_root()
        self.tmp = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        self.ctx = make_ctx(self.tmp)

    def make(self, app: str, wid: str, item: dict | None = None, progress: str | None = None) -> Path:
        folder = work.work_dir(self.ctx, app, wid)
        folder.mkdir(parents=True)
        work.save_item(folder, {"id": wid, "app": app, "kind": "app", **(item or {})})
        if progress is not None:
            files.write_text(folder / "PROGRESS.md", progress)
        return folder


class Parse(unittest.TestCase):
    def test_parse(self) -> None:
        """F010: steps, state and costs of v1's PROGRESS fixture."""
        p = work.parse_progress(PROGRESS)
        self.assertEqual(p.state, "ACTIVE")
        self.assertEqual([(s.n, s.done, s.cost) for s in p.steps],
                         [(1, True, 5.0), (2, False, 7.0), (3, False, None)])

    def test_tolerates_a_date_before_the_number(self) -> None:
        """F010, F011: a date or note before the number."""
        p = work.parse_progress("State: ACTIVE\n- [x] (2026-12-02) 01 Add x (about 3% of a window)\n"
                                "- [x] 2026-12-03: 02 Add y\n- [ ] 03 Add z\n")
        self.assertEqual([(s.n, s.done) for s in p.steps], [(1, True), (2, True), (3, False)])

    def test_blocked_question(self) -> None:
        """N007: a blocked item's question."""
        p = work.parse_progress(PROGRESS.replace("State: ACTIVE", "State: BLOCKED")
                                + "\n## Question for you\nWhich units?\n")
        self.assertEqual((p.state, p.question), ("BLOCKED", "Which units?"))

    def test_crlf_and_bom_parse_the_same(self) -> None:
        """F010, F011, N007: CRLF text and a BOM change nothing."""
        text = PROGRESS.replace("State: ACTIVE", "State: BLOCKED") + "\n## Question for you\nWhich units?\n"
        for variant in (text.replace("\n", "\r\n"), "﻿" + text, "﻿" + text.replace("\n", "\r\n")):
            self.assertEqual(work.parse_progress(variant), work.parse_progress(text))
        self.assertEqual(work.parse_progress("").state, "ACTIVE")

    def test_look_step(self) -> None:
        self.assertTrue(work.is_look_step("Look: the library screens"))
        self.assertTrue(work.is_look_step("look - the detail screen"))
        self.assertFalse(work.is_look_step("Looks fine"))

    def test_step_title(self) -> None:
        """F015: the name without its file list and cost, and cut with an ellipsis."""
        self.assertEqual(work.step_title("Metadata cache and TMDB: store.py (about 7% of a window)"),
                         "Metadata cache and TMDB")
        self.assertEqual(work.step_title("Plain name (about 5% of a window)"), "Plain name")
        self.assertEqual(work.step_title("x" * 100, 10), "x" * 9 + "…")
        self.assertEqual(work.step_title("x" * 10, 10), "x" * 10)


class Notes(Base):
    def test_append_note_in_its_section(self) -> None:
        folder = self.make("a", "w", progress=PROGRESS)
        work.append_note(folder / "PROGRESS.md", "stopped early")
        text = (folder / "PROGRESS.md").read_text(encoding="utf-8")
        self.assertIn("- helper done\n- stopped early\n", text)
        self.assertTrue(text.rstrip().endswith("text"))

    def test_append_note_adds_the_section_and_keeps_crlf_and_bom(self) -> None:
        folder = self.make("a", "w")
        path = folder / "PROGRESS.md"
        raw = "﻿# P\r\nState: ACTIVE\r\n\r\n## Steps\r\n- [ ] 01 a\r\n"
        files.write_text(path, raw)
        work.append_note(path, "one")
        work.append_note(path, "two")
        out = path.read_bytes().decode("utf-8")
        self.assertEqual(out, raw + "\r\n## Notes for the next run\r\n- one\r\n- two\r\n")
        self.assertNotIn("\n", out.replace("\r\n", ""))
        work.append_note(folder / "none.md", "x")                       # no file: nothing happens
        self.assertFalse((folder / "none.md").exists())


class Tick(Base):
    TEXT = ("State: ACTIVE\n- [x] 10 a done 2026-12-05\n- [ ] 11 Ask box: ask.py (about 7% of a window) "
            "done 2026-12-05\n- [ ] 12 c\n")

    def test_ticks_only_a_fresh_report_with_the_done_mark_and_never_twice(self) -> None:
        folder = self.make("a", "w", progress=self.TEXT)
        (folder / "steps").mkdir()
        self.assertFalse(work.tick_finished_step(folder, 11, 0))              # no report: not finished
        report = folder / "steps" / "11-report.md"
        report.write_text("r", encoding="utf-8")
        self.assertFalse(work.tick_finished_step(folder, 11, time.time() + 600))   # an old report
        self.assertFalse(work.tick_finished_step(folder, 12, 0))              # not marked done
        self.assertTrue(work.tick_finished_step(folder, 11, 0))
        text = (folder / "PROGRESS.md").read_text(encoding="utf-8")
        steps = work.parse_progress(text).steps
        self.assertEqual([(s.n, s.done) for s in steps], [(10, True), (11, True), (12, False)])
        self.assertIn("- [x] 11 Ask box", text)
        self.assertFalse(work.tick_finished_step(folder, 11, 0))              # already ticked

    def test_a_report_dated_by_the_file_time(self) -> None:
        folder = self.make("a", "w", progress=self.TEXT)
        (folder / "steps").mkdir()
        report = folder / "steps" / "11-report.md"
        report.write_text("r", encoding="utf-8")
        now = time.time()
        os.utime(report, (now - 100, now - 100))
        self.assertFalse(work.tick_finished_step(folder, 11, now - 10))
        self.assertTrue(work.tick_finished_step(folder, 11, now - 200))

    def test_keeps_crlf(self) -> None:
        folder = self.make("a", "w")
        (folder / "steps").mkdir()
        (folder / "steps" / "11-report.md").write_text("r", encoding="utf-8")
        files.write_text(folder / "PROGRESS.md", self.TEXT.replace("\n", "\r\n"))
        self.assertTrue(work.tick_finished_step(folder, 11, 0))
        raw = (folder / "PROGRESS.md").read_bytes().decode("utf-8")
        self.assertEqual(raw, self.TEXT.replace("[ ] 11", "[x] 11").replace("\n", "\r\n"))


class Answer(unittest.TestCase):
    def test_answer_question(self) -> None:
        out = work.answer_question(BLOCKED, "SI units\nmetres", "2026-12-03")
        p = work.parse_progress(out)
        self.assertEqual((p.state, p.question), ("ACTIVE", ""))
        self.assertIn("## Answered question (2026-12-03)\nWhich units?\n\n**Your answer:**\n\n> SI units\n> metres", out)
        notes = out.split("## Notes for the next run")[1].split("## ")[0]
        self.assertIn("- earlier note\n- 2026-12-03: the user answered the blocked question: SI units metres", notes)
        self.assertEqual([s.done for s in p.steps], [True, False])
        with self.assertRaises(WorkError):
            work.answer_question(out, "again", "2026-12-03")                  # no longer blocked

    def test_refusals_and_line_endings(self) -> None:
        with self.assertRaises(WorkError):
            work.answer_question(BLOCKED, "  \n ", "2026-12-03")
        with self.assertRaises(WorkError):
            work.answer_question(BLOCKED, "x" * 8001, "2026-12-03")
        crlf = work.answer_question("﻿" + BLOCKED.replace("\n", "\r\n"), "yes", "2026-12-03")
        self.assertEqual(work.parse_progress(crlf).state, "ACTIVE")
        self.assertTrue(crlf.startswith("﻿"))

    def test_set_state(self) -> None:
        out = work.set_state(PROGRESS, "BLOCKED")
        self.assertEqual(work.parse_progress(out).state, "BLOCKED")
        self.assertEqual(work.set_state(out, "BLOCKED"), out)
        with self.assertRaises(WorkError):
            work.set_state(PROGRESS, "WAITING")


class Where(Base):
    def test_work_dir_and_workdir(self) -> None:
        self.assertEqual(work.work_dir(self.ctx, "a", "w1"), self.ctx.projects_dir / "a" / "work" / "w1")
        d = Path("x")
        self.assertEqual(work.workdir(d, {"kind": "repo"}), d / "repo")
        self.assertEqual(work.workdir(d, {"kind": "app"}), d / "app")
        self.assertEqual(work.workdir(d, {}), d / "app")

    def test_refuses_traversal_and_reserved_names(self) -> None:
        for bad in ("..", "a/b", "a\\b", "con", "", "x:y", "NUL.txt"):
            with self.assertRaises(files.UnsafePath, msg=bad):
                work.work_dir(self.ctx, "a", bad)
            with self.assertRaises(files.UnsafePath, msg=bad):
                work.work_dir(self.ctx, bad, "w")


class Items(Base):
    def test_load_and_save(self) -> None:
        folder = self.make("a", "w", {"extra": [1, 2]})
        self.assertEqual(work.load_item(folder), {"id": "w", "app": "a", "kind": "app", "extra": [1, 2]})
        self.assertIsNone(work.load_item(folder / "nowhere"))
        files.write_text(folder / "item.json", "[1]")
        self.assertIsNone(work.load_item(folder))
        files.write_text(folder / "item.json", "{broken")
        self.assertIsNone(work.load_item(folder))

    def test_update_item(self) -> None:
        folder = self.make("a", "w", {"n": 0})
        out = work.update_item(self.ctx, "a", "w", {"n": 1, "new": True})
        self.assertEqual((out["n"], out["new"], out["kind"]), (1, True, "app"))
        self.assertEqual(work.load_item(folder), out)
        with self.assertRaises(FileNotFoundError):
            work.update_item(self.ctx, "a", "missing", {"n": 1})
        with self.assertRaises(ValueError):
            work.update_item(self.ctx, "a", "w", {"app": "b"})

    def test_update_item_can_drop_keys(self) -> None:
        """Step 26 (R041, R049): a key is removed under the same lock; a missing one is fine; id and app stay."""
        folder = self.make("a", "w", {"gone": 1, "kept": 2})
        out = work.update_item(self.ctx, "a", "w", {"new": 3}, drop=["gone", "never-there"])
        self.assertEqual((out.get("gone", "-"), out["kept"], out["new"]), ("-", 2, 3))
        self.assertEqual(work.load_item(folder), out)
        with self.assertRaises(ValueError):
            work.update_item(self.ctx, "a", "w", {}, drop=["id"])

    def test_updates_from_threads_are_not_lost(self) -> None:
        self.ctx.clock = time.time  # a real clock: locks read file times (G2 check S13)
        self.make("a", "w", {"n": 0})

        def bump(key: str) -> None:
            for _ in range(5):
                with self.ctx.lock(work.lock_key("a", "w")):
                    pass                                            # the lock is free between updates
                work.update_item(self.ctx, "a", "w", {key: True})

        threads = [threading.Thread(target=bump, args=(f"k{i}",)) for i in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        item = work.load_item(work.work_dir(self.ctx, "a", "w"))
        assert item is not None
        self.assertEqual({f"k{i}" for i in range(6)} - item.keys(), set())


class Loading(Base):
    def test_interrupted(self) -> None:
        """B046: a run cut short is interrupted with its stop; finished or ok ones aren't."""
        self.make("a", "n", {"last_run": {"stop": "killed: test", "ok": False}}, PROGRESS)
        self.make("a", "f", {"last_run": {"stop": "finished: step 2", "ok": False}}, PROGRESS)
        self.make("a", "k", {"last_run": {"stop": "killed", "ok": True}}, PROGRESS)
        self.make("a", "z", {}, PROGRESS)
        got = {w.id: w for w in work.all_work(self.ctx)}
        self.assertEqual({k: v.interrupted for k, v in got.items()},
                         {"n": "killed: test", "f": "", "k": "", "z": ""})
        progress = got["n"].progress
        assert progress is not None
        self.assertEqual(progress.steps[1].n, 2)

    def test_last_player_and_time(self) -> None:
        self.make("a", "p", {"last_run": {"player": "gemini", "at": 123.5, "ok": True}})
        self.make("a", "q", {"last_run": {"at": "soon"}})
        self.make("a", "r", {})
        got = {w.id: w for w in work.all_work(self.ctx)}
        self.assertEqual((got["p"].last_player, got["p"].last_at), ("gemini", 123.5))
        self.assertEqual((got["q"].last_player, got["q"].last_at), ("claude", 0.0))
        self.assertEqual((got["r"].last_player, got["r"].last_at), ("claude", 0.0))

    def test_no_progress_yet(self) -> None:
        self.make("a", "w", {})
        loaded = work.load_work(self.ctx, "a", "w")
        assert loaded is not None
        self.assertIsNone(loaded.progress)
        self.assertEqual((loaded.app, loaded.id, loaded.dir), ("a", "w", work.work_dir(self.ctx, "a", "w")))
        self.assertIsNone(work.load_work(self.ctx, "a", "none"))

    def test_the_requests_copy_is_not_listed(self) -> None:
        """B046: a project's requests copy never shows among the work."""
        self.make("a", "requests", {"requests": True}, PROGRESS)
        self.make("a", "other", {"requests": True})
        self.make("a", "w", {}, PROGRESS)
        self.assertEqual([(w.app, w.id) for w in work.all_work(self.ctx)], [("a", "w")])
        self.assertIsNone(work.load_work(self.ctx, "a", "requests"))
        self.assertIsNone(work.load_work(self.ctx, "a", "other"))

    def test_sorted_and_tolerant(self) -> None:
        self.make("b", "2", {})
        self.make("a", "9", {})
        self.make("a", "10", {})
        folder = work.work_dir(self.ctx, "a", "broken")
        folder.mkdir()
        files.write_text(folder / "item.json", "{no")
        (self.ctx.projects_dir / "c" / "work" / "empty").mkdir(parents=True)
        (self.ctx.projects_dir / ".hidden" / "work" / "w").mkdir(parents=True)
        files.write_text(self.ctx.projects_dir / "c" / "app.json", "{}")
        self.assertEqual([(w.app, w.id) for w in work.all_work(self.ctx)], [("a", "10"), ("a", "9"), ("b", "2")])

    def test_no_projects_folder(self) -> None:
        self.assertEqual(work.all_work(self.ctx), [])


if __name__ == "__main__":
    unittest.main()
