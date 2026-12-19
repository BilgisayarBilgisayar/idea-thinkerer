"""Run records, tries and the runs in flight: store\\runs.py (G2 brief, step 10). v1's TaskKeyTests and
test_cost_keys, rebuilt on the new functions; the stops are v1's real texts."""
import support  # noqa: F401

import json
import threading
import time
import tomllib
import unittest
from pathlib import Path

from thinkerer.context import Context
from thinkerer.store import files, runs

NOW = support.NOW


def make_ctx(base: Path, clock=None) -> Context:
    data = base / "data"
    data.mkdir(exist_ok=True)
    return Context(data=data, code=base / "code" / "v2", config={}, settings={}, projects={},
                   clock=clock or support.fixed_clock())


def make(**more):
    fields = dict(id="20261218-101500-execute", kind="execute", title="X: step 02", cost_key="step", lane="main",
                  ok=True, stop="finished", started=NOW, ended=NOW + 60)
    fields.update(more)
    return runs.record(**fields)


class Base(unittest.TestCase):
    def setUp(self) -> None:
        cm = support.temp_root()
        self.base = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        self.ctx = make_ctx(self.base)


class RecordTests(Base):
    def test_a_missing_or_unknown_cost_key_is_refused(self):
        """E20, K019: the cost type comes from the task, and must be a known one."""
        with self.assertRaises(ValueError):
            runs.record(id="20261218-101500-execute", kind="execute", title="t", lane="main", ok=True,
                        stop="finished", started=1, ended=2)
        with self.assertRaises(ValueError):
            make(cost_key="outline")
        with self.assertRaises(ValueError):
            make(cost_key="")

    def test_a_bad_stop_lane_id_or_extra_is_refused(self):
        """E20, K019: one place checks every field."""
        for bad in (dict(stop="done"), dict(stop=""), dict(lane="side"), dict(id="x"), dict(id="20261218-1015-x"),
                    dict(id="20261218-101500-Execute"), dict(ok="yes"), dict(started="now")):
            with self.assertRaises(ValueError, msg=bad):
                make(**bad)
        with self.assertRaises(ValueError):
            make(extra={"stop": "finished"})
        with self.assertRaises(ValueError):
            make(extra={"cost_key": "step"})

    def test_every_stop_family_and_the_crash_id_are_accepted(self):
        """E20: finished, wrap-up, killed, error; the -crash id."""
        for stop in ("finished", "wrap-up: quota", runs.LOST, runs.RUNAWAY + " thought a lot",
                     runs.UNREACHED[0] + " (x)", "error: boom"):
            self.assertEqual(make(stop=stop).stop, stop)
        self.assertEqual(make(id="20261218-101500-execute-crash").id, "20261218-101500-execute-crash")

    def test_unstuck_final_fix_and_the_final_check_keep_their_cost_keys(self):
        """E20, K019: the key comes from the phase, never from the title."""
        for key in ("unstuck", "final_fix", "check"):
            self.assertEqual(make(cost_key=key, title="X: step 02").to_json()["cost_key"], key)

    def test_to_json_has_v1s_fields_and_the_new_ones(self):
        """E20, K019: flat; v1's names plus target, app, work, phase, cost_key and lane; extras flat."""
        r = make(target="a-work", app="app", work="w1", phase="step", usage_before=10.0, usage_after=12.5,
                 cost_usd=0.4, model="sonnet", effort="medium", log="logs/x.jsonl", sandbox_enabled=True,
                 denials=0, exit_code=0, reply="ok")
        out = r.to_json()
        for name in ("id", "kind", "title", "ok", "note", "stop", "started", "ended", "usage_before",
                     "usage_after", "cost_usd", "log", "model", "effort", "player",
                     "target", "app", "work", "phase", "cost_key", "lane"):
            self.assertIn(name, out)
        self.assertEqual((out["app"], out["work"], out["phase"], out["lane"]), ("app", "w1", "step", "main"))
        self.assertEqual((out["sandbox_enabled"], out["denials"], out["exit_code"], out["reply"]),
                         (True, 0, 0, "ok"))
        self.assertNotIn("extra", out)
        self.assertEqual(json.loads(json.dumps(out)), out)

    def test_cost_keys_are_the_config_s_costs_but_the_group_extra(self):
        """E20: COST_KEYS can't drift from config.default.toml's [costs]."""
        with open(support.CODE / "config.default.toml", "rb") as f:
            costs = set(tomllib.load(f)["costs"])
        self.assertEqual(runs.COST_KEYS, (costs - {"brief_per_extra_step"}) | set(runs.EXTRA_COST_KEYS))

    def test_a_crash_record(self):
        """E20: v1's crash record, with the task's own fields."""
        try:
            raise KeyError("slug")
        except KeyError as err:
            r = runs.crash_record(kind="execute", title="X: step 02", target="w1", app="a", work="w1",
                                  phase="step", cost_key="step", lane="main", error=err,
                                  trace_path=Path("logs") / "t.txt", now=NOW)
        self.assertTrue(r.id.endswith("-execute-crash"))
        self.assertFalse(r.ok)
        self.assertTrue(r.stop.startswith("error: KeyError"))
        self.assertTrue(r.note.startswith("crashed: KeyError"))
        self.assertEqual(r.log, str(Path("logs") / "t.txt"))


class CostKeyTests(unittest.TestCase):
    def test_v1s_cost_keys(self):
        """K001, K017: v1's test_cost_keys, through legacy_cost_key."""
        key = runs.legacy_cost_key
        self.assertEqual(key({"kind": "execute", "title": "X: plan the steps"}), "plan")
        self.assertEqual(key({"kind": "execute", "title": "X: step 02"}), "step")
        self.assertEqual(key({"kind": "execute", "title": "X: final report"}), "report")
        self.assertEqual(key({"kind": "execute", "title": "X: shared start for steps 13-17"}), "base")
        self.assertEqual(key({"kind": "execute", "title": "X: brief for steps 13-17"}), "brief")
        self.assertEqual(key({"kind": "audit_propose"}), "propose")
        self.assertEqual(key({"kind": "audit"}), "audit")
        for name in ("plan", "step", "report", "propose", "audit", "audit_setup", "revise", "suggest"):
            self.assertIn(name, runs.COST_KEYS)

    def test_every_old_title_still_reads(self):
        """K001, K017: the old names too, and the kinds that map."""
        key = runs.legacy_cost_key
        for title, expected in (("X: outline the plan", "outline"), ("X: detail the plan", "outline"),
                                ("X: shared start for steps 3 warm", "warm"),
                                ("X: group the steps for their briefs", "group"),
                                ("X: revise the plan from Gemini's review", "council_revise"),
                                ("X: write the guide book", "guide"), ("X: say what it should become", "form"),
                                ("X: answer your change", "change"), ("X: answer your guide change", "change"),
                                ("X: design three looks", "looks"),
                                ("X: write the design from the look you picked", "design"),
                                ("X: write and update the audits", "audit"),
                                ("X: check the audits against the code", "audit_verify"),
                                ("X: draw the map", "map"), ("X: check the plan", "check"),
                                ("X: check the brief for steps from 4", "check")):
            self.assertEqual(key({"kind": "execute", "title": title}), expected, title)
        for kind, expected in (("project_change", "change"), ("requests", "step"), ("project_looks", "looks"),
                               ("taste", "taste"), ("manual", "manual")):
            self.assertEqual(key({"kind": kind}), expected)

    def test_a_stored_key_beats_the_title(self):
        """K017: cost_key() returns the stored key, and v1's reading only for a record without one."""
        self.assertEqual(runs.cost_key({"kind": "execute", "title": "X: step 02", "cost_key": "unstuck"}),
                         "unstuck")
        self.assertEqual(runs.cost_key({"kind": "execute", "title": "X: plan the steps"}), "plan")
        self.assertEqual(runs.cost_key({"kind": "requests", "cost_key": ""}), "step")


class TriesKeyTests(unittest.TestCase):
    def test_every_task_kind(self):
        """S024: v1's attempts keys, for every kind of task."""
        key = runs.tries_key
        self.assertEqual(key("propose", line="your idea"), "propose:your idea")
        self.assertEqual(key("revise", proposal="r.md"), "revise:r.md")
        self.assertEqual(key("suggest"), "suggest:")
        self.assertEqual(key("execute", work="a", phase="plan", step=0), "execute:a:plan:0")
        self.assertEqual(key("execute", work="a", phase="step", step=3), "execute:a:step:3")
        for kind in ("project_change", "requests", "project_looks"):
            self.assertEqual(key(kind, app="p", key="k1"), f"{kind}:p:k1")
        for kind in ("audit", "audit_propose", "audit_setup", "map", "taste", "manual"):
            self.assertEqual(key(kind, app="p"), f"{kind}:p")
        self.assertEqual(key("taste"), "taste:")


class VerdictTests(Base):
    def test_every_row_of_the_table(self):
        """E21: SPEC 5.4's table, with v1's real stop texts."""
        v = runs.try_verdict
        self.assertEqual(v(True, "finished"), "clear")
        self.assertEqual(v(True, "wrap-up: quota"), "clear")
        self.assertEqual(v(False, "error: ValueError: x", crashed=True), "count")
        self.assertEqual(v(False, "finished"), "count")
        self.assertEqual(v(False, "killed: runaway: thought about 61,000 tokens in one go without doing "
                                  "anything"), "count")
        for stop in ("error: agy refused an action: write", "error: agy returned an empty response",
                     "error: agy ended with failed: x", "error: agy changed files outside its list",
                     "killed: agy's sandbox, mode or rules didn't start (checked in its log)"):
            self.assertEqual(v(False, stop), "count", stop)
        for stop in ("wrap-up: the 5-hour usage reached 85%",
                     "killed: the 5-hour window resets in 3 minutes",
                     "killed: the 5-hour window reset while the PC slept",
                     "killed: PAUSE", "killed: you started using Claude Code",
                     "killed: wrap-up took too long", "killed: test kill", runs.LOST,
                     "error: the run never reached Claude (no internet, or the CLI couldn't start)",
                     "error: the connection to Gemini was lost: x", "error: no claude.exe under .vscode\\extensions",
                     "error: API Error 500"):
            self.assertEqual(v(False, stop), "keep", stop)

    def test_agy_failures_that_say_quota_do_not_count(self):
        """E21: QUOTA_WORDS turns agy's own failure into a keep."""
        self.assertEqual(runs.try_verdict(False, "error: agy ended with quota exhausted"), "keep")
        self.assertEqual(runs.try_verdict(False, "error: agy refused an action: 429 rate limit"), "keep")

    def test_precedence(self):
        """E21: ok, then did_not_start, then crashed, then the stop."""
        v = runs.try_verdict
        self.assertEqual(v(True, "killed: x", crashed=True, did_not_start=True), "clear")
        self.assertEqual(v(False, "finished", crashed=True, did_not_start=True), "keep")
        self.assertEqual(v(False, "killed: PAUSE", crashed=True), "count")
        self.assertEqual(v(False, "finished", did_not_start=True), "keep")

    def test_note_try_counts_keeps_and_clears(self):
        """E21: count adds one, keep leaves it, clear removes the key; a bad verdict is refused."""
        self.assertEqual(runs.note_try(self.ctx, "execute:a:step:1", "keep"), 0)
        self.assertEqual(runs.note_try(self.ctx, "execute:a:step:1", "count"), 1)
        self.assertEqual(runs.note_try(self.ctx, "execute:a:step:1", "keep"), 1)
        self.assertEqual(runs.note_try(self.ctx, "execute:a:step:1", "count"), 2)
        self.assertEqual(runs.attempts(self.ctx), {"execute:a:step:1": 2})
        self.assertEqual(json.loads((self.ctx.state / "attempts.json").read_text(encoding="utf-8")),
                         {"execute:a:step:1": 2})
        self.assertEqual(runs.note_try(self.ctx, "execute:a:step:1", "clear"), 0)
        self.assertEqual(runs.attempts(self.ctx), {})
        self.assertEqual(runs.note_try(self.ctx, "never", "clear"), 0)
        with self.assertRaises(ValueError):
            runs.note_try(self.ctx, "k", "maybe")

    def test_exhausted_at_max_attempts_and_set_tries(self):
        """E21: exhausted is count >= max_attempts; set_tries is for the flows' own rules."""
        self.assertFalse(runs.exhausted(self.ctx, "k", 2))
        runs.note_try(self.ctx, "k", "count")
        self.assertFalse(runs.exhausted(self.ctx, "k", 2))
        runs.note_try(self.ctx, "k", "count")
        self.assertTrue(runs.exhausted(self.ctx, "k", 2))
        runs.set_tries(self.ctx, "k", 1)
        self.assertFalse(runs.exhausted(self.ctx, "k", 2))
        runs.set_tries(self.ctx, "k", 0)
        self.assertEqual(runs.attempts(self.ctx), {})

    def test_two_threads_count_every_try(self):
        """E21: note_try takes the attempts lock (the real clock for the lock files)."""
        ctx = make_ctx(self.base, clock=time.time)
        threads = [threading.Thread(target=lambda: [runs.note_try(ctx, "k", "count") for _ in range(20)])
                   for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(runs.attempts(ctx), {"k": 40})


class RunsFileTests(Base):
    def test_records_are_kept_in_order(self):
        """E20: append adds to the list; load reads it back, v1-shaped."""
        runs.append(self.ctx, make(id="20261218-101500-execute"), make(id="20261218-111500-execute", ok=False,
                                                                        stop="error: boom"))
        runs.append(self.ctx, make(id="20261218-121500-propose", kind="propose", cost_key="propose"))
        got = runs.load(self.ctx)
        self.assertEqual([r["id"] for r in got], ["20261218-101500-execute", "20261218-111500-execute",
                                                  "20261218-121500-propose"])
        self.assertEqual(got[0]["cost_key"], "step")

    def test_two_threads_keep_every_record(self):
        """E20, S030: two lanes write runs.json (the real clock for the lock files)."""
        ctx = make_ctx(self.base, clock=time.time)
        errors: list[BaseException] = []

        def work(lane: str) -> None:
            try:
                for n in range(15):
                    runs.append(ctx, make(id=f"20261218-10{n:02d}00-{'reply' if lane == 'reply' else 'execute'}",
                                          lane=lane))
            except BaseException as err:        # noqa: BLE001 - reported below
                errors.append(err)

        threads = [threading.Thread(target=work, args=(lane,)) for lane in ("main", "reply")]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(runs.load(ctx)), 30)

    def test_a_broken_file_is_set_aside_not_lost(self):
        """E20: a runs.json that isn't a list is renamed first; the new list starts empty."""
        path = self.ctx.state / "runs.json"
        files.write_text(path, '[{"id": "x"}, ')
        with self.assertLogs("thinkerer", level="WARNING"):
            runs.append(self.ctx, make())
        kept = sorted(p.name for p in self.ctx.state.glob("runs.json.broken-*"))
        self.assertEqual(kept, [f"runs.json.broken-{int(NOW)}"])
        self.assertEqual((self.ctx.state / kept[0]).read_text(encoding="utf-8"), '[{"id": "x"}, ')
        self.assertEqual(len(runs.load(self.ctx)), 1)
        files.write_text(path, '{"a": 1}')                  # valid JSON, but not a list
        with self.assertLogs("thinkerer", level="WARNING"):
            runs.append(self.ctx, make())
        self.assertEqual(len(list(self.ctx.state.glob("runs.json.broken-*"))), 2)

    def test_a_missing_or_blank_file_starts_a_list(self):
        """E20: nothing to set aside."""
        self.assertEqual(runs.load(self.ctx), [])
        files.write_text(self.ctx.state / "runs.json", "  \n")
        runs.append(self.ctx, make())
        self.assertEqual(list(self.ctx.state.glob("runs.json.broken-*")), [])
        self.assertEqual(len(runs.load(self.ctx)), 1)


class CurrentTests(Base):
    def test_each_lane_has_its_own_file(self):
        """S030: main writes current_run.json, reply current_reply.json; a bad lane is refused."""
        runs.write_current(self.ctx, "main", {"run_id": "r1", "pid": 1})
        runs.write_current(self.ctx, "reply", {"run_id": "r2", "pid": 2})
        self.assertTrue((self.ctx.state / "current_run.json").is_file())
        self.assertTrue((self.ctx.state / "current_reply.json").is_file())
        self.assertEqual(runs.read_current(self.ctx, "main"), {"run_id": "r1", "pid": 1})
        self.assertEqual(runs.read_current(self.ctx, "reply"), {"run_id": "r2", "pid": 2})
        for call in (runs.current_path, runs.read_current):
            with self.assertRaises(ValueError):
                call(self.ctx, "side")
        with self.assertRaises(ValueError):
            runs.write_current(self.ctx, "side", {})

    def test_clear_current_leaves_a_file_that_names_another_run(self):
        """S030: only the run that wrote it removes it."""
        runs.write_current(self.ctx, "main", {"run_id": "r1"})
        runs.clear_current(self.ctx, "main", "other")
        self.assertEqual(runs.read_current(self.ctx, "main"), {"run_id": "r1"})
        runs.clear_current(self.ctx, "main", "r1")
        self.assertIsNone(runs.read_current(self.ctx, "main"))
        runs.clear_current(self.ctx, "main", "r1")           # nothing there: no error

    def test_a_missing_or_broken_current_file_reads_as_none(self):
        """S030: a half-written file is no run."""
        self.assertIsNone(runs.read_current(self.ctx, "reply"))
        files.write_text(self.ctx.state / "current_reply.json", "[1]")
        self.assertIsNone(runs.read_current(self.ctx, "reply"))


class LostRecordTests(Base):
    def test_a_lost_run_from_a_full_current_file(self):
        """S030: the record of a run whose runner vanished."""
        cur = {"run_id": "20261218-101500-execute", "kind": "execute", "title": "X: step 02", "work": "w1",
               "app": "a", "target": "w1", "phase": "step", "step": 2, "log": "logs/x.jsonl", "started": NOW,
               "model": "sonnet", "cost_key": "unstuck", "lane": "main", "pid": 9}
        r = runs.lost_record(cur, NOW + 30)
        self.assertEqual((r.id, r.stop, r.ok, r.cost_key, r.lane), ("20261218-101500-execute", runs.LOST,
                                                                     False, "unstuck", "main"))
        self.assertEqual((r.app, r.work, r.phase, r.model, r.log), ("a", "w1", "step", "sonnet", "logs/x.jsonl"))
        self.assertEqual((r.started, r.ended), (NOW, NOW + 30))

    def test_a_v1_current_file_falls_back_to_the_old_names(self):
        """S030: slug is the work, the cost key is read from the title, a reply is the reply lane."""
        r = runs.lost_record({"run_id": "20261218-101500-execute", "kind": "execute",
                              "title": "X: plan the steps", "slug": "w1", "started": NOW}, NOW + 5)
        self.assertEqual((r.work, r.cost_key, r.lane), ("w1", "plan", "main"))
        r = runs.lost_record({"run_id": "20261218-101500-reply", "kind": "reply", "started": NOW}, NOW + 5)
        self.assertEqual((r.lane, r.cost_key), ("reply", "reply"))

    def test_a_bad_or_missing_field_never_raises(self):
        """S030: crash recovery can't fail on an odd file: a made-up id, `step` for an unknown cost type."""
        r = runs.lost_record({"run_id": "garbage", "kind": "Weird Kind!", "started": NOW}, NOW + 1)
        self.assertRegex(r.id, runs.ID_RE.pattern)
        self.assertEqual(r.cost_key, "step")
        r = runs.lost_record({}, NOW)
        self.assertRegex(r.id, runs.ID_RE.pattern)
        self.assertEqual((r.kind, r.started, r.ended), ("run", NOW, NOW))
        r = runs.lost_record({"kind": "execute", "title": "X: group the steps for their briefs",
                              "started": "yesterday", "cost_key": 5}, NOW)
        self.assertEqual(r.cost_key, "step")                 # "group" isn't a cost type any more
        self.assertEqual(r.started, NOW)


class G2Fixes(Base):
    """The G2 group check's findings on store\\runs.py (v2\\steps\\G2-check.md)."""

    def test_m5_a_time_that_is_not_a_finite_number_is_refused(self):
        """M5, E21: NaN, infinity and times past the year 3000 can't be stored as a run's time."""
        for bad in (float("nan"), float("inf"), float("-inf")):
            with self.assertRaises(ValueError):
                make(started=bad)
            with self.assertRaises(ValueError):
                make(ended=bad)
        runs.append(self.ctx, make())
        text = (self.ctx.state / "runs.json").read_text(encoding="utf-8")
        self.assertNotIn("NaN", text)

    def test_m5_crash_recovery_never_raises_on_odd_times(self):
        """M5, S030: a leftover current file with NaN, Infinity or 1e20 still becomes a record."""
        for odd in (float("nan"), float("inf"), 1e20, -5, True, "soon", None):
            with self.subTest(repr(odd)):
                rec = runs.lost_record({"kind": "execute", "started": odd}, NOW)
                self.assertEqual(rec.stop, runs.LOST)
                self.assertEqual(rec.started, NOW)
                self.assertEqual(rec.ended, NOW)
        rec = runs.lost_record({"kind": "execute", "started": NOW}, float("nan"))      # a bad caller clock too
        self.assertTrue(rec.ended >= rec.started)
        json.dumps(rec.to_json(), allow_nan=False)

    def test_s5_a_lost_run_keeps_the_lane_its_file_names(self):
        """S5, S030: current_reply.json's own lane wins; without one, the kind decides as before."""
        self.assertEqual(runs.lost_record({"kind": "execute", "lane": "reply"}, NOW).lane, "reply")
        self.assertEqual(runs.lost_record({"kind": "reply"}, NOW).lane, "reply")
        self.assertEqual(runs.lost_record({"kind": "execute"}, NOW).lane, "main")
        self.assertEqual(runs.lost_record({"kind": "execute", "lane": "side"}, NOW).lane, "main")

    def test_s6_a_title_that_is_not_text_does_not_crash_the_cost_key(self):
        """S6, E20: a v1 record with title None, a number or a list reads as a step."""
        for odd in (None, 5, ["x"], {}):
            self.assertEqual(runs.legacy_cost_key({"kind": "execute", "title": odd}), "step")
        self.assertEqual(runs.cost_key({"kind": "execute"}), "step")

    def test_s7_a_key_is_never_made_of_missing_fields(self):
        """S7, S024: a kind's own fields are needed; "None" never ends up in a key."""
        for kind, args in (("propose", {}), ("revise", {}), ("execute", {}), ("execute", {"work": "a"}),
                           ("execute", {"phase": "plan"}), ("project_change", {"app": "p"}),
                           ("requests", {"key": "k"}), ("project_looks", {}), ("propose", {"line": ""})):
            with self.assertRaises(ValueError, msg=f"{kind} {args}"):
                runs.tries_key(kind, **args)

    def test_s8_clearing_the_current_file_retries_what_windows_refuses_for_an_instant(self):
        """S8, S034: a PermissionError on the delete is retried; the file ends up gone."""
        from unittest import mock
        runs.write_current(self.ctx, "main", {"run_id": "r1", "kind": "execute"})
        path = runs.current_path(self.ctx, "main")
        real = Path.unlink
        calls: list[int] = []

        def flaky(self: Path, missing_ok: bool = False) -> None:
            if self == path and len(calls) < 2:
                calls.append(1)
                raise PermissionError("a reader has it")
            real(self, missing_ok=missing_ok)

        with mock.patch.object(Path, "unlink", flaky):
            runs.clear_current(self.ctx, "main", "r1")
        self.assertEqual(len(calls), 2)
        self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
