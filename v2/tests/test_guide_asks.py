"""Step 116: what the guide book asks (`flows\\guide_asks.py`, and what `guide` and `store\\plans` do with it)."""
import support  # noqa: F401

import json
import unittest

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import phases
from thinkerer.engine.phases import RunResult
from thinkerer.flows import checks, guide, guide_asks, work_runs
from thinkerer.store import files, ideas, plans, runs, timeline
from thinkerer.store import work as work_store

NOW = support.NOW
PROGRESS = ("# Progress\nState: ACTIVE\n\n## Steps\n- [ ] 01 store: store.py (about 5% of a window)\n"
            "- [ ] 02 page: page.py (about 6% of a window)\n- [ ] 03 more: more.py (about 3% of a window)\n"
            "- [ ] 04 Look: styles (about 4% of a window)\n")
PLAN = """# Plan: Tuner

## Language
Python: a small tool.

## Build facts
- Test command: `python3 -m pytest -q`
- Checker: `python3 -m mypy --strict src`
- Start (page): `python3 -m app` at http://127.0.0.1:8123/
- Packages: `flask` (the server)
- Internet: packages
- Reach: its own folder; no network
- Keys: none
- Use log: use.jsonl

## Promises
- P1: It shows the note you play.
- P2: It keeps a log of its own use.

## Brief groups
- Steps 01–02: one
- Step 03: two
- Step 04: the look
"""
SAID = "# Tuner\nStatus: APPROVED\n\n## Your notes\n- show me the note  I play\n\n## What it is\nx\n"
SOURCES = """## Where each promise comes from
- P1, you said: "Show me the note I play."
- P2, I decided: every app of yours keeps one.
"""


class Base(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=support.fixed_clock())
        self.records = self.root / "projects" / "tuner"
        self.folder = self.records / "work" / "a-tuner"
        (self.root / "ideas").mkdir()
        files.write_json(self.records / "app.json", {"name": "tuner", "title": "Tuner", "kind": "built_here"})
        files.write_text(self.records / "proposals" / "a-tuner.md", SAID)
        files.write_text(self.folder / "PROPOSAL.md", SAID)
        files.write_json(self.folder / "item.json",
                         {"id": "a-tuner", "app": "tuner", "kind": "app", "created": NOW, "last_run": None})
        files.write_json(self.folder / "form.json", {"chosen": ["page"]})
        files.write_text(self.folder / "PLAN.md", PLAN)
        files.write_text(self.folder / "PROGRESS.md", PROGRESS)

    def work(self):
        return work_store.load_work(self.ctx, "tuner", "a-tuner")

    def item(self):
        return self.work().item

    def set_item(self, **changes):
        work_store.update_item(self.ctx, "tuner", "a-tuner", changes)

    def plan(self, old, new):
        files.write_text(self.folder / "PLAN.md", PLAN.replace(old, new))

    def lines(self):
        return dict(guide.asks(self.ctx, self.ctx.config, self.work()))

    def whole(self, sources=SOURCES):
        asked = "\n".join(f"- {line}" for line in self.lines().values())
        return f"# Guide: Tuner\n\n## Before you approve\n- One.\n\n### What you agree to\n{asked}\n\n{sources}"

    def missing(self, text):
        return guide.missing(self.ctx, self.work(), text)

    def wishes(self, *points, broken=False):
        value = "{broken" if broken else json.dumps({
            "line": "a tuner", "guesses": [], "points": list(points), "suggestions": [], "skipped": False, "at": NOW})
        files.write_text(self.records / "wishes.json", value)

    def strict(self, **rules):
        files.write_json(self.records / "rules.json", {"rules": {"privacy": "strict", **rules}})


def point(ident="p1", kind="money", text="May it cost money?", state="later", source=None, answer=None, options=(),
          pretend=None):
    return {"id": ident, "kind": kind, "text": text, "state": state, "visual": False, "source": source,
            "answer": answer, "pretend": pretend,
            "options": [{"id": o, "text": t, "guesses": []} for o, t in options]}


class Lines(Base):
    def test_language_checker_reach_keys_and_log(self):
        """E43, E81."""
        lines = self.lines()
        self.assertEqual(lines["language"], "The language is Python: a small tool.")
        self.assertIn("mypy", lines["checker"])
        self.assertIn("flask", lines["packages"])
        self.assertEqual(lines["reach"], "The finished app may reach: its own folder; no network.")
        self.assertEqual(lines["keys"], "It needs no keys or passwords.")
        self.assertIn("use.jsonl", lines["use_log"])
        for gone in ("install", "sample", "phone", "needs_ok_internet"):
            self.assertNotIn(gone, lines)

    def test_no_checker_no_log_keys_install(self):
        self.plan("- Checker: `python3 -m mypy --strict src`", "- Checker: none: nothing fits")
        self.assertIn("nothing fits", self.lines()["checker"])
        self.plan("- Use log: use.jsonl", "- Use log: none: a library")
        self.assertIn("a library", self.lines()["use_log"])
        self.plan("- Keys: none", "- Keys: a TMDB key, typed by you each time")
        self.assertIn("never put in the code", self.lines()["keys"])
        self.plan("- Keys: none", "- Keys: none\n- Install: ffmpeg, on this PC")
        self.assertIn("ffmpeg", self.lines()["install"])

    def test_a_host_and_the_internet_the_rules_dont_allow(self):
        """E43: asked before the build starts."""
        self.plan("- Internet: packages", "- Internet: open (covers from `api.example.org`)")
        self.assertIn("This needs your OK", self.lines()["needs_ok_internet"])
        self.plan("- Internet: packages", "- Internet: packages; also `api.example.org` and `pypi.org`")
        got = self.lines()
        self.assertIn("api.example.org", got["needs_ok_site_api.example.org"])
        self.assertNotIn("needs_ok_site_pypi.org", got)
        files.write_json(self.records / "rules.json", {"rules": {"internet": "none"}})
        self.assertIn("This needs your OK", self.lines()["needs_ok_internet"])

    def test_android_permissions_and_the_phone(self):
        """E43, E70."""
        files.write_json(self.folder / "form.json", {"chosen": ["android"]})
        self.plan("no network", "no network; permissions: android.permission.CAMERA, android.permission.FOO_BAR")
        lines = self.lines()
        self.assertEqual(lines["reach"], "The finished app may reach: its own folder; no network.")
        self.assertIn("use the camera", lines["permission_android.permission.CAMERA"])
        self.assertIn("foo bar", lines["permission_android.permission.FOO_BAR"])
        self.assertIn("PC off", lines["phone"])

    def test_a_phone_page(self):
        """E70: a page on this PC that the phone shows."""
        self.plan("its own folder; no network", "its own folder; your phone opens its page")
        self.assertEqual(self.lines()["phone"], "Your phone shows it only while the PC is on.")

    def test_a_page_that_is_one_file_on_the_phone(self):
        """E70: it is copied there, so the PC may be off."""
        self.plan("`python3 -m app` at http://127.0.0.1:8123/\n", "`node build.js` makes dist/tuner.html\n")
        files.write_text(self.folder / "PLAN.md", (files.read_text(self.folder / "PLAN.md") or "").replace(
            "its own folder; no network", "its own folder; your phone opens its page"))
        self.assertIn("doesn't need the PC", self.lines()["phone"])

    def test_data_the_runs_may_not_read(self):
        """E43."""
        self.strict()
        self.assertIn("built blind", self.lines()["sample"])
        self.plan("- Keys: none", "- Keys: none\n- Sample: a CSV with a time and a number column")
        self.assertIn("a CSV with a time", self.lines()["sample"])

    def test_who_checks_and_what_is_owed(self):
        """E43: the other family's check, an owed one, a new strict app's."""
        self.assertIn("Gemini checks it", self.lines()["checks"])
        self.set_item(written_by={"plan": "gemini"})
        self.assertIn("Claude checks", self.lines()["checks"])
        self.set_item(written_by={"plan": "claude"}, owed=[{"key": "plan", "at": NOW, "why": "Gemini's week is used up"}])
        self.assertEqual(self.lines()["owed"], "The plan hasn't been checked yet: Gemini's week is used up. It is "
                                               "checked as soon as it can.")
        self.set_item(owed=[], checks={"plan": {"at": NOW, "by": "skipped", "run": "strict"}})
        self.assertNotIn("owed", self.lines())                  # not strict: nothing to ask about
        self.strict()
        self.assertIn("unless you say yes", self.lines()["checks"])
        self.assertIn("you hadn't been asked", self.lines()["owed"])
        files.write_json(self.records / "rules.json", {"rules": {"privacy": "strict", "gemini_checks": "never"}})
        self.assertNotIn("owed", self.lines())
        self.assertIn("keeps it out", self.lines()["checks"])


class Estimate(Base):
    def test_counted_by_hand(self):
        """RECIPE 19.3: steps 18, briefs 6.5 + 5 + 5, two trials, checks (plan, 2 briefs, 1 group, final), a third of
        the 14 that aren't Look."""
        work = self.work()
        groups = work_store.parse_groups(PLAN)
        cost = self.ctx.config["costs"]
        want = 18 + 6.5 + 5 + 5 + 2 * cost["trial"] + 5 * cost["check"] + 14 / 3
        self.assertAlmostEqual(guide.estimate(self.ctx.config, work.progress, groups, forms=["page"]), want)

    def test_without_groups_and_without_a_cost(self):
        """A v1 plan: one step a group, and a step without "(about N%)" costs `costs.step`."""
        progress = work_store.parse_progress("State: ACTIVE\n- [x] 01 done\n- [ ] 02 one\n")
        cost = self.ctx.config["costs"]
        want = cost["step"] * 4 / 3 + cost["brief"] + cost["trial"] + 3 * cost["check"]
        self.assertAlmostEqual(guide.estimate(self.ctx.config, progress, None, forms=()), want)

    def test_over_three_windows_is_said_in_windows(self):
        steps = "".join(f"- [ ] {n:02d} s (about 10% of a window)\n" for n in range(1, 31))
        files.write_text(self.folder / "PROGRESS.md", "State: ACTIVE\n" + steps)
        self.assertIn("windows of 5 hours", self.lines()["estimate"])


class Sources(Base):
    def test_each_kind(self):
        got = guide.sources("## Where each promise comes from\n- P1, you said: \"a b\"\n- P2, I knew from your page "
                            "about you: calm\n  pages.\n- **P3**, I decided: x\n## Next\n- P4, you said: no\n")
        self.assertEqual([(s.promise, s.how, s.what) for s in got],
                         [("P1", "said", "a b"), ("P2", "knew", "from your page about you: calm pages."),
                          ("P3", "decided", "x")])

    def test_a_good_guide_and_each_fault(self):
        """E79."""
        self.assertEqual(self.missing(self.whole()), [])
        for broken in (SOURCES.replace("- P2, I decided: every app of yours keeps one.\n", ""),
                       SOURCES.replace("Show me the note I play.", "make it purple"),
                       SOURCES.replace('"Show me the note I play."', '""')):
            self.assertEqual(len(self.missing(self.whole(broken))), 1, broken)

    def test_said_in_the_conversation_or_a_said_point(self):
        said = SOURCES.replace("Show me the note I play.", "Make it loud")
        self.assertEqual(len(self.missing(self.whole(said))), 1)
        timeline.append(self.ctx, {"who": "app", "kind": "message", "text": "make it  loud"}, app="tuner")
        self.assertEqual(len(self.missing(self.whole(said))), 1)          # not the user's words
        timeline.append(self.ctx, {"who": "you", "kind": "message", "text": "make it  loud"}, app="tuner")
        self.assertEqual(self.missing(self.whole(said)), [])

    def test_several_quotes_in_one_line(self):
        """E79: a promise that rests on two answers quotes both; each has to be theirs."""
        timeline.append(self.ctx, {"who": "you", "kind": "message", "text": "make it loud, please"}, app="tuner")
        for said, lacks in (('"Show me the note I play", and "Make it loud."', 0), ('“Show me the note I play” and “make it purple”', 1),
                            ('"Show me the note I play", ""', 1)):
            self.assertEqual(len(self.missing(self.whole(SOURCES.replace('"Show me the note I play."', said)))), lacks, said)

    def test_only_what_is_the_users_in_wishes(self):
        said = self.whole(SOURCES.replace("Show me the note I play.", "In tune"))
        self.wishes(point(state="settled", source="decided", answer={"text": "in tune"}))
        self.assertEqual(len(self.missing(said)), 1)
        self.wishes(point(state="settled", source="said", options=(("a", "In tune"),), answer={"option": "a"}))
        self.assertEqual(self.missing(said), [])

    def test_a_broken_wishes_file(self):
        """It adds nothing, is left as it is and is noted."""
        self.wishes(broken=True)
        self.assertEqual(self.missing(self.whole()), [])
        self.assertTrue(guide_asks.broken_wishes(self.ctx, self.work()))
        self.assertEqual(files.read_text(self.records / "wishes.json"), "{broken")

    def test_the_prompt_gets_the_points(self):
        self.wishes(point("p1", "flow", "How does it start?", "settled", "said", {"text": "at once"}),
                    point("p2", "looks", "Big numbers?", "settled", "knew", {"text": "yes"},
                          pretend={"from": "your page about you"}),
                    point("p3", "flow", "A sound?", "settled", "decided", {"text": "no"}))
        got = guide_asks.prompt_values(self.ctx, self.ctx.config, self.work())
        for want in ("P1: It shows the note you play.", "at once", "your page about you", "A sound?", "- P1, you said"):
            self.assertIn(want, got["promises"])
        self.assertIn(f"- {self.lines()['language']}", got["asks"])
        self.assertEqual(got["problems"], "")
        self.set_item(problems={"guide": ["a thing"]})
        self.assertIn("- a thing", guide_asks.prompt_values(self.ctx, self.ctx.config, self.work())["problems"])


class Waited(Base):
    def test_a_point_that_waited_is_asked(self):
        """Step 109's `later` points: a line, and a question that holds the approval; answered, neither comes again."""
        self.wishes(point(options=(("a", "Yes"), ("b", "No")), pretend={"option": "b"}),
                    point("p2", "looks", "Red?", "later"), point("p3", "privacy", "Open?", "open"))
        lines = self.lines()
        self.assertEqual([k for k in lines if k.startswith("waited")], ["waited_p1"])
        self.assertEqual(lines["waited_p1"], "You weren't asked yet: May it cost money? (Yes / No)")
        with self.ctx.lock("journal"):                      # as a settle holds it
            guide_asks.ask_waited(self.ctx, self.work())
            guide_asks.ask_waited(self.ctx, self.work())
        [question] = self.item()["questions"]
        self.assertEqual((question["id"], question["kind"], question["advice"]), ("guide-1", "money", "No"))
        self.assertEqual(guide.waits(self.ctx, "tuner", "a-tuner"), guide.ASKED)
        checks.answer(self.ctx, "tuner", "a-tuner", "guide-1", "No")
        self.assertNotIn("waited_p1", self.lines())

    def test_only_the_work_that_made_the_app(self):
        self.wishes(point())
        self.set_item(kind="repo")
        self.assertNotIn("waited_p1", self.lines())


class Settling(Base):
    def setUp(self):
        super().setUp()
        ideas.add_decisions(self.ctx, [{"proposal": "a-tuner.md", "title": "Tuner", "from": "PROPOSED",
                                        "to": "APPROVED", "at": NOW, "learned": False}])      # so that it is built

    def run_it(self, text):
        task = guide.guide_part(self.ctx, self.ctx.config, self.work())
        phase = phases.REGISTRY.get("guide")
        phase.setup(self.ctx, task)
        prompt = phase.prompt(self.ctx, task)
        files.write_text(self.folder / "GUIDE.md", text)
        return prompt, phase.settle(self.ctx, task, RunResult(run_id="r1", stop="finished", started=NOW, ended=NOW + 9))

    def used_one_try(self):
        key = runs.tries_key("execute", work="a-tuner", phase="guide", step=0)
        files.write_json(self.ctx.state / "attempts.json", {key: 1})
        self.assertEqual(runs.attempts(self.ctx).get(key), 1)

    def test_sent_back_with_what_it_lacks_then_whole(self):
        """E43: the draft, the list in the next prompt, and nothing left once it is whole."""
        lacking = self.whole().replace(f"- {self.lines()['language']}\n", "")
        first, got = self.run_it(lacking)
        self.assertIn(f"- {self.lines()['keys']}", first)
        self.assertFalse(got.ok)
        self.assertIn("The language is Python", got.note)
        self.assertFalse((self.folder / "GUIDE.md").exists())
        self.assertEqual(files.read_text(self.folder / ".guide" / "draft.md"), lacking)
        self.assertEqual(len(self.item()["problems"]["guide"]), 1)
        second, got = self.run_it(self.whole())
        self.assertIn("The language is Python", second)
        self.assertTrue(got.ok, got.note)
        self.assertNotIn("problems", self.item())
        self.assertEqual(guide.guide_part(self.ctx, self.ctx.config, self.work()).stage, "guide_unapproved")

    def test_after_the_last_try_it_is_shown_with_what_it_lacks(self):
        self.set_item(problems={"guide": ["old"]})
        self.used_one_try()
        _prompt, got = self.run_it("# Guide: Tuner\n\n## In short\nx\n")
        self.assertTrue(got.ok, got.note)
        text = files.read_text(self.folder / "GUIDE.md")
        self.assertTrue(text.startswith("**What this guide book lacks**"), text[:80])
        self.assertIn("P1", text.split("# Guide")[0])
        self.assertNotIn("problems", self.item())
        self.assertEqual(guide.guide_part(self.ctx, self.ctx.config, self.work()).stage, "guide_unapproved")
        guide.approve(self.ctx, "tuner", "a-tuner", shown=guide.text_hash(text))

    def test_a_taken_guide_asks_what_waited_and_notes_a_broken_file(self):
        self.wishes(point())
        _prompt, got = self.run_it(self.whole())
        self.assertTrue(got.ok, got.note)
        self.assertEqual([q["check"] for q in self.item()["questions"]], ["guide"])
        self.assertEqual(build_stage(self), "asks")

    def test_a_broken_wishes_file_is_noted(self):
        self.wishes(broken=True)
        _prompt, got = self.run_it(self.whole())
        self.assertIn("wishes.json", got.note)

    def test_approving_saves_the_estimate(self):
        """E50's figure: twice it is where the build stops."""
        self.run_it(self.whole())
        text = files.read_text(self.folder / "GUIDE.md")
        guide.approve(self.ctx, "tuner", "a-tuner", shown=guide.text_hash(text))
        item = self.item()
        self.assertEqual(item["estimate"]["now"], item["estimate"]["approved"])
        self.assertEqual(item["stop_at"], 2 * item["estimate"]["approved"])


def build_stage(case):
    from thinkerer.flows import build
    thing = next(iter(build.FLOW.things(case.ctx)))
    return build.FLOW.stage(case.ctx, thing).name


class Plans(unittest.TestCase):
    def test_install_and_sample(self):
        said = plans.facts("## Build facts\n- Install: none\n- Sample: two columns\n")
        self.assertEqual((said.install, said.sample), ("", "two columns"))

    def test_an_android_app_works_with_the_pc_off(self):
        """E70."""
        progress = work_store.parse_progress(PROGRESS)
        phone = PLAN.replace("- P1: It shows the note you play.", "- P1: It works with the PC off.")

        def found(text, forms=("android",)):
            return [x for x in plans.problems(text, progress, forms=forms, strict=False, exists=lambda n: False)
                    if "PC off" in x]

        self.assertEqual(len(found(PLAN)), 1)
        self.assertEqual(len(found(phone)), 1)                      # no step makes it
        made = phone + "\n## Step 01: x\n- **Promises:** P1\n"
        self.assertEqual(found(made), [])
        self.assertEqual(found(PLAN, ("page",)), [])


if __name__ == "__main__":
    unittest.main()
