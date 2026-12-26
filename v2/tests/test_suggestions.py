"""flows\\suggestions.py (step 112): an app's list of suggestions, their yes and no. Every app and idea is made up."""
import support  # noqa: F401

import json
import threading
import unittest
from unittest import mock

from thinkerer import config
from thinkerer.context import Context
from thinkerer.engine import lanes
from thinkerer.flows import learn, registry, suggestions
from thinkerer.store import apps, files, journal, timeline

NOW = support.NOW
LIST = "projects/demo/suggestions.json"


def found(text, source="use", **more):
    return {"text": text, "source": source, "rests_on": "opened often", **more}


class Bed(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.now = NOW
        self.ctx = Context(data=self.root, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=lambda: self.now)
        (self.root / "ideas" / "proposals").mkdir(parents=True)
        self.app("demo")

    def app(self, name, privacy="normal", title=None):
        apps.save_app(self.ctx, {"name": name, "title": title or name.title(), "kind": "built_here"})
        old = files.read_text(self.root / "projects.toml", "") or ""
        files.write_text(self.root / "projects.toml", old + f"[projects.{name}]\nprivacy = \"{privacy}\"\n")
        self.ctx.projects = apps.read_projects(self.ctx)

    def add(self, *rows, app="demo"):
        return suggestions.add(self.ctx, app, list(rows))

    def load(self, app="demo"):
        return suggestions.load(self.ctx, app)

    def bytes_of(self):
        return (self.root / LIST).read_bytes()

    def yes(self, id, **more):
        more.setdefault("spawn", lambda cmd: None)
        return suggestions.yes(self.ctx, "demo", id, **more)

    def messages(self):
        return [e["text"] for e in timeline.read(self.ctx, app="demo") if e.get("who") == "you"]


class Adding(Bed):
    def test_the_row_is_the_programs(self):
        """E84: the id, the state, the reason and the time are set here, never taken from what was found."""
        self.add(found("Show the week", id="s1", state="yes", reason="x", at=5, now="about 1%", later="about 2%"))
        s, = self.load()
        self.assertEqual((s.state, s.reason, s.at, s.now, s.later, s.dearer), ("open", None, NOW, "about 1%", "about 2%", False))
        self.assertNotEqual(s.id, "s1")

    def test_what_is_not_a_suggestion_is_left_out(self):
        """E84: no text, an unknown source and a list for a text are dropped; text is one line and cut."""
        self.assertEqual(self.add(found(""), found("x", "me"), {"text": ["a"], "source": "use"}, {"source": "use"},
                                  found("a\n  b " + "c" * 900)), 1)
        s, = self.load()
        self.assertTrue(s.text.startswith("a b c") and len(s.text) <= 500)

    def test_the_same_from_two_sources(self):
        """E84: the first stays, and what the second rests on is added to it."""
        self.add(found("Show the week"))
        self.assertEqual(self.add(found("show the week.", "pretend", rests_on="the pretend user asked")), 0)
        s, = self.load()
        self.assertEqual((s.source, s.rests_on), ("use", "opened often; the pretend user asked"))
        kept = self.bytes_of()
        self.add(found("Show the week", "pretend", rests_on="the pretend user asked"))
        self.assertEqual(self.bytes_of(), kept)

    def test_an_app_that_is_gone(self):
        """E84: the list goes with the app's folder; nothing is made for an app that isn't there."""
        self.assertEqual(self.add(found("x"), app="nobody"), 0)
        self.assertEqual(self.add(found("x"), app="../x"), 0)
        self.assertFalse((self.root / "projects" / "nobody").exists())
        self.assertEqual(self.load("../x"), [])

    def test_at_most_forty_open(self):
        """E84: over 40, the oldest from use go first; answered ones don't count."""
        self.add(found("first use"), found("second use"))
        self.add(*(found(f"guess {n}", "guess") for n in range(38)))
        self.now += 5
        suggestions.no(self.ctx, "demo", self.load()[2].id)
        self.assertEqual(self.add(found("a", "report"), found("b", "report")), 2)
        texts = [s.text for s in self.load() if s.state == "open"]
        self.assertEqual(len(texts), 40)
        self.assertNotIn("first use", texts)
        self.assertIn("second use", texts)

    def test_a_list_that_cannot_be_read_is_not_overwritten(self):
        """A no stays a no: with the list broken nothing is added, so it can't be offered again."""
        path = self.root / LIST
        for text in ("{", "{}", '[{"id": "s1"}]'):
            path.write_text(text, encoding="utf-8")
            self.assertEqual(self.load(), [])
            with self.assertRaises(suggestions.Unreadable):
                self.add(found("x"))
            with self.assertRaises(ValueError):
                suggestions.no(self.ctx, "demo", "s1")
            with self.assertRaises(ValueError):
                self.yes("s1")
            self.assertEqual(path.read_text(encoding="utf-8"), text)
        self.assertEqual(self.messages(), [])

    def test_the_guesses_of_an_approval_are_read(self):
        """E84: the rows approval writes (step 36) are read as they are."""
        files.write_json(self.root / LIST, [{"id": "s1", "text": "Sound", "source": "guess", "now": None,
                                             "later": None, "dearer": False, "rests_on": "one of the five guesses",
                                             "state": "open", "reason": None, "at": NOW}])
        self.assertEqual([s.id for s in self.load()], ["s1"])

    def test_two_adds_at_once(self):
        """Read-modify-write under the locks: nothing is lost."""
        threads = [threading.Thread(target=self.add, args=(found(f"idea {n}"),)) for n in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(self.load()), 6)


class Private(Bed):
    def setUp(self):
        super().setUp()
        self.app("quiet_lab", "strict", title="Night Watch")

    def test_nothing_that_names_a_strict_app(self):
        """A strict app's name or title, in any form and any field, never enters another app's list."""
        self.assertEqual(self.add(found("Like Quiet-Lab does"), found("x", rests_on="used in NIGHT WATCH"),
                                  found("y", now="as quiet lab"), found("z", later="night watch")), 0)

    def test_a_strict_apps_own_list(self):
        """E82: its own report and pretend user fill it; a sum of use from the weekly run never does."""
        self.assertEqual(self.add(found("a"), found("b", "report"), found("Night Watch at dawn", "pretend"), app="quiet_lab"), 2)
        self.assertEqual({s.source for s in self.load("quiet_lab")}, {"report", "pretend"})

    def test_when_the_strict_apps_are_unknown(self):
        """With projects.toml broken nothing is added."""
        files.write_text(self.root / "projects.toml", "[projects")
        with self.assertRaises(suggestions.Unreadable):
            self.add(found("x"))


class TurnedStrict(Bed):
    """A suggestion that names an app which is strict now is not offered any more (E82, E84)."""

    def setUp(self):
        super().setUp()
        self.app("other")
        self.add(found("Like Other does"), found("Plain one"), found("From it", rests_on="used a lot in OTHER"),
                 found("Said no to Other"), found("Said yes to Other"))
        ids = {s.text: s.id for s in self.load()}
        self.named = ids["Like Other does"]
        suggestions.no(self.ctx, "demo", ids["Said no to Other"])
        self.yes(ids["Said yes to Other"])
        files.write_json(self.root / "projects" / "other" / "rules.json", {"rules": {"privacy": "strict"}})

    def texts(self):
        return [s.text for s in self.load()]

    KEPT = ["Plain one", "Said no to Other", "Said yes to Other"]

    def test_not_shown(self):
        """E84: `shown` leaves them out; the file is as it was."""
        kept = self.bytes_of()
        self.assertEqual([s.text for s in suggestions.shown(self.ctx, "demo", "try")], ["Plain one"])
        self.assertEqual(self.bytes_of(), kept)

    def test_a_yes_is_refused(self):
        """E84: no message goes, and the file is as it was."""
        kept, sent = self.bytes_of(), self.messages()
        with self.assertRaisesRegex(ValueError, suggestions.NOT_OPEN):
            self.yes(self.named)
        self.assertEqual((self.bytes_of(), self.messages()), (kept, sent))

    def test_a_yes_while_the_app_turns_strict(self):
        """E84: it is looked at again inside the action: no message goes and the suggestion isn't marked."""
        rules_file = self.root / "projects" / "other" / "rules.json"
        kept_rules = rules_file.read_bytes()
        rules_file.unlink()
        kept, sent = self.bytes_of(), self.messages()
        real = suggestions.reply.send

        def send(*args, **kwargs):                          # the first look is over, the action hasn't begun
            files.write_bytes(rules_file, kept_rules)
            return real(*args, **kwargs)

        with mock.patch.object(suggestions.reply, "send", send), self.assertRaisesRegex(ValueError, suggestions.NOT_OPEN):
            self.yes(self.named)
        self.assertEqual((self.bytes_of(), self.messages()), (kept, sent))

    def test_the_next_add_drops_the_open_ones(self):
        """E82: a yes and a no stay, so a no is still never offered again."""
        self.add(found("A new one"))
        self.assertEqual(self.texts(), [*self.KEPT, "A new one"])
        self.assertEqual(self.add(found("Said no to Other")), 0)

    def test_the_daily_upkeep_drops_them_too(self):
        """E82: with nothing added, and with the use sums switched off, once a day."""
        self.ctx.config["learn"]["use"] = False
        with mock.patch.object(learn, "collect"):
            learn.upkeep(self.ctx)
            self.assertEqual(self.texts(), self.KEPT)
            kept = self.bytes_of()
            files.write_json(self.root / LIST, json.loads(kept) + [
                {**json.loads(kept)[0], "id": "s9", "text": "More of Other", "state": "open"}])
            learn.upkeep(self.ctx)
            self.assertIn("More of Other", self.texts())
            self.now += 86400 + 1
            learn.upkeep(self.ctx)
        self.assertEqual(self.texts(), self.KEPT)

    def test_while_the_strict_apps_are_unknown(self):
        """Nothing is shown or accepted, and nothing is dropped from a file."""
        kept = self.bytes_of()
        files.write_text(self.root / "projects.toml", "[projects")
        self.assertEqual(suggestions.shown(self.ctx, "demo", "try"), [])
        with self.assertRaises(ValueError):
            self.yes(self.named)
        self.assertFalse(suggestions.drop_private(self.ctx))
        with mock.patch.object(learn, "collect"):
            learn.upkeep(self.ctx)
        with mock.patch.object(learn, "strict_names", side_effect=ValueError("unknown")):
            self.assertFalse(suggestions.drop_private(self.ctx))
            self.assertEqual(suggestions.shown(self.ctx, "demo", "try"), [])
        self.assertEqual(self.bytes_of(), kept)


class YesAndNo(Bed):
    def setUp(self):
        super().setUp()
        self.add(found("Show the week"), found("Print it"))
        self.first, self.second = (s.id for s in self.load())

    def test_yes_is_the_users_message(self):
        """E84: the text goes as a message; the list is in the action, so Take it back opens it again."""
        support.git("init", "-q", cwd=self.root / "projects")
        seq = self.yes(self.first)
        self.assertEqual(self.messages(), ["Show the week"])
        self.assertIn(LIST, journal.action_of(self.ctx, seq, app="demo").paths)
        log = support.git("log", "--format=%s", cwd=self.root / "projects")
        self.assertIn("Yes to a suggestion for demo", log.stdout)
        self.assertEqual([s.state for s in self.load()], ["yes", "open"])
        with self.assertRaises(ValueError):
            self.yes(self.first)
        with self.assertRaises(ValueError):
            suggestions.no(self.ctx, "demo", self.first)
        self.assertEqual(len(self.messages()), 1)

    def test_two_yes_at_once(self):
        """E84: the second finds it isn't open; one message."""
        results = []

        def press():
            try:
                results.append(self.yes(self.first))
            except ValueError as err:
                results.append(err)

        threads = [threading.Thread(target=press) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual((sum(isinstance(r, int) for r in results), len(self.messages())), (1, 1))

    def test_a_yes_that_fails_leaves_it_open(self):
        """A crash between the writes: the page's wish fails, so the message goes and the suggestion stays open."""
        def broken(act):
            raise OSError("the disk")

        with self.assertRaises(OSError):
            self.yes(self.first, wish=broken)
        self.assertEqual((self.messages(), [s.state for s in self.load()]), ([], ["open", "open"]))
        with self.assertRaises(ValueError):
            self.yes(self.first, task={"kind": "nothing", "target": "demo"})
        self.assertEqual(self.load()[0].state, "open")

    def test_the_wish_sees_it_marked(self):
        """A crash in the page's wish can't leave a message and an open suggestion: it is marked first."""
        seen = []
        self.yes(self.first, wish=lambda act: seen.append(self.load()[0].state))
        self.assertEqual(seen, ["yes"])

    def test_no_keeps_the_reason_and_can_be_taken_back(self):
        """E84: the reason is kept; Take it back opens it again."""
        kept = self.bytes_of()
        self.now += 60
        suggestions.no(self.ctx, "demo", self.first, "  I only look at today ")
        s = self.load()[0]
        self.assertEqual((s.state, s.reason, s.at), ("no", "I only look at today", NOW + 60))
        journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
        self.assertEqual(self.bytes_of(), kept)

    def test_a_reason_too_long_and_a_made_up_id(self):
        """Nothing is written for either."""
        kept = self.bytes_of()
        with self.assertRaises(ValueError):
            suggestions.no(self.ctx, "demo", self.first, "a" * 3000)
        with self.assertRaises(ValueError):
            suggestions.no(self.ctx, "demo", "s99")
        with self.assertRaises(ValueError):
            suggestions.no(self.ctx, "nobody", self.first)
        self.assertEqual(self.bytes_of(), kept)

    def test_shown_knows_its_moments(self):
        """E84: answered ones are never shown, and a made-up moment is an error."""
        self.yes(self.first)
        self.assertEqual([s.id for s in suggestions.shown(self.ctx, "demo", "try")], [self.second])
        with self.assertRaises(ValueError):
            suggestions.shown(self.ctx, "demo", "sometime")


class Report(unittest.TestCase):
    def test_the_forms_of_a_line(self):
        """E84: the costs are read from the parentheses; without them the whole line is the idea."""
        got = suggestions.from_report(
            "\ufeff## Ideas this opened\r\n- One (now: 1 line; later: the same)\r\n  more of it\r\n"
            "- Two (now: about 1%; much dearer later)\r\n- Three, much dearer later\r\n")
        self.assertEqual([(g["text"], g["now"], g["later"], g["dearer"]) for g in got], [
            ("One more of it", "1 line", "the same", False), ("Two", "about 1%", None, True),
            ("Three, much dearer later", None, None, True)])

    def test_none_and_nothing(self):
        """RECIPE 20.8: `none` is nothing."""
        for text in ("", "## Ideas this opened\n- none\n", "## Ideas this opened\nNone.\n", "## Ideas this opened\n"):
            self.assertEqual(suggestions.from_report(text), [], text)


class Lists(unittest.TestCase):
    def test_it_is_no_flow(self):
        """E84: a list the other flows fill, never a stage."""
        self.assertEqual(registry.NOT_FLOWS["suggestions"], "a list the other flows fill; shown on pages, never a stage")
        self.assertNotIn("learn", registry.NOT_FLOWS)
        self.assertEqual(sum(f is learn.upkeep for f in registry.hooks().upkeep), 1)
        self.assertEqual(sum(f.name == "learn" for f in registry.flows()), 1)


if __name__ == "__main__":
    unittest.main()
