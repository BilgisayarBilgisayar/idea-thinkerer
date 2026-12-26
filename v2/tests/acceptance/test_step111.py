"""Acceptance tests of step 111 (G5 brief, recipe 1.4): learning from chats and use.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
The home folder is made up. Python's own audit events tell which files were really opened and which folders were listed.
"""
import support  # noqa: F401

import json
import sys
import time
import unittest

if not (support.CODE / "steps" / "111-report.md").exists():
    raise unittest.SkipTest("step 111 isn't built yet (no v2\\steps\\111-report.md)")

from thinkerer import config  # noqa: E402
from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import activity, phases, wsl  # noqa: E402
from thinkerer.flows import learn, wishes  # noqa: E402
from thinkerer.store import apps, files, journal  # noqa: E402

NOW = support.NOW
DAY = 86400
LOOKED: list[str] | None = None


def _watch(event, args):
    if LOOKED is not None and event in ("open", "os.listdir", "os.scandir") and args and isinstance(args[0], (str, bytes)):
        LOOKED.append(str(args[0]))


sys.addaudithook(_watch)


def note(kind, text, nested=False, body="the long part, never read into anything"):
    where = f"metadata:\n  type: {kind}" if nested else f"type: {kind}"
    return f"---\nname: a-note\ndescription: {text}\n{where}\n---\n\n{body}\n"


class Bed(unittest.TestCase):
    def setUp(self):
        hold = support.temp_root()
        self.root = hold.__enter__()
        self.addCleanup(hold.__exit__, None, None, None)
        self.now = NOW
        self.home = self.root / "home"
        self.data = self.root / "data"
        self.ctx = Context(data=self.data, code=support.CODE, config=config.load(None, support.CODE), settings={},
                           projects={}, clock=lambda: self.now)
        for folder in ("ideas/proposals", "projects", "state"):
            (self.data / folder).mkdir(parents=True)
        files.write_text(self.data / "ideas" / "inbox.md", "# Inbox\n\n## Your ideas\n\n- A piano practice app\n")

    def app(self, name, folder, privacy="normal"):
        apps.save_app(self.ctx, {"name": name, "title": name.title(), "kind": "your_folder", "folder": folder})
        old = files.read_text(self.data / "projects.toml", "") or ""
        files.write_text(self.data / "projects.toml", old + f"[projects.{name}]\npath = '{folder}'\nprivacy = \"{privacy}\"\n")
        self.ctx.projects = apps.read_projects(self.ctx)

    def memory(self, project, **notes):
        folder = self.home / ".claude" / "projects" / project / "memory"
        folder.mkdir(parents=True, exist_ok=True)
        for name, text in notes.items():
            (folder / f"{name}.md").write_text(text, encoding="utf-8")
        return folder

    def collect(self):
        """(how many are new, what was opened or listed under the home folder)."""
        global LOOKED
        LOOKED = []
        try:
            return learn.collect(self.ctx, self.now, home=self.home), [p.replace("\\", "/") for p in LOOKED if "home" in p]
        finally:
            LOOKED = None

    def texts(self):
        return sorted(p.text for p in learn.waiting(self.ctx))


class Chats(Bed):
    def test_only_the_line_of_notes_about_the_user(self):
        """E83: `user` and `feedback`, in either place; no other kind, no index, no chat."""
        folder = self.memory("C--Work-app", a=note("user", "plays the piano"), b=note("feedback", "\"wants short answers\"", True),
                             c=note("project", "the demo is in May"), d=note("reference", "a link"), e="no front matter\n",
                             f="---\ntype: user\n---\nno line\n", MEMORY=note("user", "the index"))
        (folder.parent / "chat.jsonl").write_text('{"secret": 1}\n', encoding="utf-8")
        (folder / "chat.jsonl").write_text('{"secret": 1}\n', encoding="utf-8")
        new, looked = self.collect()
        self.assertEqual((new, self.texts()), (2, ["plays the piano", "wants short answers"]))
        self.assertEqual({p.source for p in learn.waiting(self.ctx)}, {"Claude"})
        self.assertEqual([p for p in looked if p.endswith(".jsonl")], [])
        for path in (self.data / "state").rglob("*"):
            if path.is_file():
                self.assertNotIn("the long part", path.read_text(encoding="utf-8", errors="replace"))

    def test_a_strict_apps_folder_is_never_opened(self):
        """In the Windows, the WSL and the small-letter spelling, inside it, beside it, in its copy, and in an old place."""
        self.app("hush", "C:\\Work\\Quiet Lab", "strict")
        self.app("quiet_lab", "C:\\Work\\Other", "strict")
        strict = [activity.transcript_folder("C:\\Work\\Quiet Lab"), activity.transcript_folder("C:\\Work\\Quiet Lab\\src"),
                  activity.transcript_folder(wsl.to_linux("C:\\Work\\Quiet Lab")), activity.transcript_folder("c:\\work\\quiet lab"),
                  activity.transcript_folder(self.ctx.copies / "hush"), activity.transcript_folder(self.ctx.projects_dir / "hush" / "work"),
                  "D--Old-hush", "D--Old-hush-worktree", "D--Old-quiet-lab", "C--Never-this"]
        for n, name in enumerate(strict):
            self.memory(name, a=note("user", f"private {n}"))
        self.memory("C--Work-app", a=note("user", "plays the piano"))
        self.ctx.config["learn"]["never"] = ["C:\\Never\\this"]
        _new, looked = self.collect()
        self.assertEqual(self.texts(), ["plays the piano"])
        self.assertEqual([p for p in looked if any(f"/projects/{s}".lower() in p.lower() for s in strict)], [])

    def test_when_nothing_at_all_is_collected(self):
        """Notes of all projects in one folder, settings or projects.toml that can't be read: none, and the page says why."""
        self.memory("C--Work-app", a=note("user", "plays the piano"))
        self.ctx.config["learn"]["chats"] = False
        self.assertEqual(self.collect()[0], 0)
        self.ctx.config["learn"]["chats"] = True
        settings = self.home / ".claude" / "settings.json"
        for text in ('{"autoMemoryDirectory": "D:/notes"}', "{"):
            settings.write_text(text, encoding="utf-8")
            with self.subTest(text):
                self.now += 2 * DAY
                self.assertEqual(self.collect()[0], 0)
                found, why = learn.folders(self.ctx, home=self.home)
                self.assertEqual(found, [])
                self.assertTrue(why)
        settings.unlink()
        files.write_text(self.data / "projects.toml", "[projects")
        self.now += 2 * DAY
        self.assertEqual((self.collect()[0], learn.folders(self.ctx, home=self.home)[0]), (0, []))
        (self.data / "projects.toml").unlink()
        self.now += 2 * DAY
        self.assertEqual(self.collect()[0], 1)

    def test_once_a_day_and_each_point_once(self):
        folder = self.memory("C--Work-app", a=note("user", "plays the piano"))
        self.assertEqual(self.collect()[0], 1)
        self.memory("C--Work-other", a=note("user", "Plays the piano."), b=note("user", "climbs"))
        self.assertEqual(self.collect(), (0, []))
        self.now += DAY + 60
        self.assertEqual((self.collect()[0], self.texts()), (1, ["climbs", "plays the piano"]))
        (folder / "a.md").write_text(note("user", "plays the piano and the organ"), encoding="utf-8")
        self.now += DAY + 60
        self.assertEqual(self.collect()[0], 1)

    def test_an_app_that_became_strict_takes_its_points_with_it(self):
        self.app("hush", "C:\\Work\\Quiet Lab")
        self.memory(activity.transcript_folder("C:\\Work\\Quiet Lab"), a=note("user", "likes maps"))
        self.assertEqual(self.collect()[0], 1)
        apps.set_project_value(self.ctx, "hush", "privacy", "strict")
        self.ctx.projects = apps.read_projects(self.ctx)
        self.now += DAY + 60
        self.collect()
        self.assertEqual(self.texts(), [])

    def test_no_run_gets_a_point_before_keep(self):
        """And after Delete the same one isn't offered again; both can be taken back."""
        self.memory("C--Work-app", a=note("user", "plays the piano"), b=note("user", "climbs"))
        self.collect()

        def prompt():
            task, = wishes.FLOW.tasks(self.ctx, self.ctx.config, self.now)
            return phases.build_spec(self.ctx, phases.REGISTRY.get(task.phase), task, failures=0).prompt

        self.assertNotIn("climbs", prompt())
        ids = {p.text: p.id for p in learn.waiting(self.ctx)}
        learn.keep(self.ctx, ids["climbs"])
        self.assertIn("climbs", prompt())
        self.assertIn(learn.SECTION, files.read_text(self.data / "ideas" / "about-me.md"))
        learn.delete(self.ctx, ids["plays the piano"])
        self.assertEqual(self.texts(), [])
        self.now += DAY + 60
        self.assertEqual((self.collect()[0], self.texts()), (0, []))
        self.assertNotIn("plays the piano", prompt())
        for _ in range(2):
            journal.take_back(self.ctx, journal.actions(self.ctx)[0].id)
        self.assertEqual(self.texts(), ["climbs", "plays the piano"])
        self.assertNotIn("climbs", prompt())

    def test_pasted_notes(self):
        """From Gemini or another chat: what isn't a point about the user is left out and only counted."""
        self.app("hush", "C:\\Work\\Quiet Lab", "strict")
        given = ["Note about me: likes one thing on a screen", "* decides fast when shown pictures", "", "## Notes",
                 "works on hush at night", "keeps files in C:\\" + "Users\\someone\\x", "write to someone@example.org",
                 "key is sk-abcdefghijklmnop1234567890", "- " + "long " * 60]
        added, left = learn.paste(self.ctx, "\n".join(given), "Gemini")
        self.assertEqual((added, left), (3, 4))
        self.assertEqual({p.source for p in learn.waiting(self.ctx)}, {"Gemini"})
        self.assertIn("likes one thing on a screen", self.texts())
        self.assertIn("decides fast when shown pictures", self.texts())
        self.assertEqual(max(len(t) for t in self.texts()), 200)
        self.assertEqual(learn.paste(self.ctx, "\n".join(f"point {n}" for n in range(30)), "Gemini")[0], 20)

    def test_change(self):
        """The user's own words go in; an address or a key still doesn't."""
        learn.paste(self.ctx, "likes blue", "Gemini")
        point, = learn.waiting(self.ctx)
        with self.assertRaises(ValueError):
            learn.keep(self.ctx, point.id, "write to someone@example.org")
        learn.keep(self.ctx, point.id, "likes dark blue")
        text = files.read_text(self.data / "ideas" / "about-me.md")
        self.assertIn("- likes dark blue (from Gemini", text)
        self.assertEqual(learn.waiting(self.ctx), [])

    def test_the_text_for_gemini(self):
        text = (support.CODE / "prompts" / "gemini_notes.md").read_text(encoding="utf-8")
        for part in ("Note about me:", "notes about me", "health, money"):
            self.assertIn(part, text)


class Use(Bed):
    def log(self, name, *lines, privacy="normal"):
        yours = self.root / "yours" / name
        yours.mkdir(parents=True)
        self.app(name, str(yours), privacy)
        data = files.read_json(self.data / "projects" / name / "app.json", {})
        files.write_json(self.data / "projects" / name / "app.json", {**data, "use_log": "use.jsonl"})
        (yours / "use.jsonl").write_text("".join((x if isinstance(x, str) else json.dumps(x)) + "\n" for x in lines), encoding="utf-8")
        return yours

    def week(self, name, at=NOW - 3600):
        data = files.read_json(self.data / "projects" / name / "use.json", {})
        return data.get("weeks", {}).get(time.strftime("%G-W%V", time.localtime(at)), {})

    def test_the_sum_of_a_log(self):
        """E81: counts and minutes a week; what isn't one of its lines is dropped, and never quoted."""
        at = NOW - 3600
        self.log("demo", {"time": at, "screen": "list", "control": "open"}, {"time": at + 120, "screen": "list", "control": "add", "typed": True},
                 {"time": at + 180, "screen": "detail", "control": "open"}, {"time": at + 180 + 3600, "screen": "list", "control": "open"},
                 {"time": at + 200, "screen": "C:/" + "Users/someone", "control": "open"}, {"time": at + 200, "screen": "list", "control": "add", "text": "canary"},
                 {"time": at + 200, "screen": "list", "control": "add", "typed": "canary"}, {"time": NOW + 9 * DAY, "screen": "future", "control": "x"},
                 {"time": "soon", "screen": "list", "control": "x"}, "not json", "")
        self.assertTrue(learn.sum_use(self.ctx, "demo", NOW + 7200))
        week = self.week("demo")
        self.assertEqual(week["controls"], {"open": 3, "add": 1})
        self.assertEqual(week["screens"]["list"]["opened"], 2)
        self.assertEqual((week["screens"]["list"]["minutes"], week["screens"]["detail"]["minutes"]), (3, 10))
        kept = files.read_text(self.data / "projects" / "demo" / "use.json")
        for word in ("canary", "someone", "future"):
            self.assertNotIn(word, kept)
        self.assertIn("demo", learn.use_text(self.ctx))

    def test_a_strict_apps_use_stays_with_it(self):
        line = {"time": NOW - 3600, "screen": "quietscreen", "control": "open"}
        self.log("hush", line, privacy="strict")
        self.log("demo", {**line, "screen": "loudscreen"})
        for name in ("hush", "demo"):
            learn.sum_use(self.ctx, name, NOW)
        self.assertNotIn("quietscreen", learn.use_text(self.ctx))
        self.assertNotIn("hush", learn.use_text(self.ctx))
        self.assertIn("loudscreen", learn.use_text(self.ctx))
        self.assertIn("quietscreen", learn.use_text(self.ctx, app="hush"))
        self.assertIn("loudscreen", wishes.known(self.ctx))
        self.assertNotIn("quietscreen", wishes.known(self.ctx))

    def test_a_log_outside_the_app_is_not_read(self):
        yours = self.log("demo", {"time": NOW - 3600, "screen": "list", "control": "open"})
        (yours.parent / "other.jsonl").write_text(json.dumps({"time": NOW - 3600, "screen": "other", "control": "open"}) + "\n", encoding="utf-8")
        data = files.read_json(self.data / "projects" / "demo" / "app.json", {})
        for bad in ("../other.jsonl", str(yours.parent / "other.jsonl"), 7):
            files.write_json(self.data / "projects" / "demo" / "app.json", {**data, "use_log": bad})
            self.assertFalse(learn.sum_use(self.ctx, "demo", NOW))
        self.assertEqual(self.week("demo"), {})


if __name__ == "__main__":
    unittest.main()
