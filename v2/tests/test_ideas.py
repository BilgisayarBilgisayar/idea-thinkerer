"""The inbox: store\\ideas.py (G2 brief, step 04). Fixtures are built here, in temporary folders."""
import support  # noqa: F401

import hashlib
import json
import threading
import time
import unittest
from pathlib import Path

from thinkerer.context import Context
from thinkerer.store import files, ideas
from thinkerer.store.ideas import IdeaError

INBOX = """# Inbox

## Your ideas
- My own idea: do a thing
-
- Second idea
- Third idea (project `piano`)

## Gemini's suggestions
- FEA teaching sandbox: a GUI. (Gemini suggested pure MATLAB.)
- Second Gemini idea
"""


def make_ctx(root: Path, **projects) -> Context:
    return Context(data=root, code=support.CODE, config={}, settings={}, projects=dict(projects),
                   clock=support.fixed_clock())


def write_inbox(ctx: Context, text: str, newline: str = "\n", bom: bool = False) -> Path:
    path = ideas.inbox_path(ctx)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = text.replace("\n", newline).encode("utf-8")
    path.write_bytes((b"\xef\xbb\xbf" if bom else b"") + data)
    return path


class ParseInboxTests(unittest.TestCase):
    def test_inbox_sections_and_order(self):
        """I006: your ideas in order, empty bullets skipped, other sections ignored, Gemini's too."""
        self.assertEqual(ideas.parse_inbox(INBOX), ["My own idea: do a thing", "Second idea",
                                                    "Third idea (project `piano`)"])

    def test_a_gemini_bullet_is_not_returned(self):
        """I006: Gemini's suggestions live on the shelf in v2, not in the inbox."""
        lines = ideas.parse_inbox(INBOX)
        self.assertFalse([l for l in lines if "Gemini" in l or "FEA" in l])

    def test_crlf_and_bom_parse_the_same(self):
        """I006: CRLF text and a leading BOM change nothing."""
        want = ideas.parse_inbox(INBOX)
        self.assertEqual(ideas.parse_inbox(INBOX.replace("\n", "\r\n")), want)
        self.assertEqual(ideas.parse_inbox("﻿" + INBOX), want)
        self.assertEqual(ideas.parse_inbox("﻿" + INBOX.replace("\n", "\r\n")), want)

    def test_heading_case_and_missing_section(self):
        """I006: the heading is matched without case; no section means no ideas."""
        self.assertEqual(ideas.parse_inbox("## YOUR IDEAS\n- a\n"), ["a"])
        self.assertEqual(ideas.parse_inbox("## Other\n- a\n"), [])
        self.assertEqual(ideas.parse_inbox(""), [])

    def test_load_inbox_missing_file(self):
        """I006: a missing inbox.md is an empty list."""
        with support.temp_root() as root:
            ctx = make_ctx(root)
            self.assertEqual(ideas.load_inbox(ctx), [])
            write_inbox(ctx, INBOX, "\r\n", bom=True)
            self.assertEqual(len(ideas.load_inbox(ctx)), 3)


class SlugTests(unittest.TestCase):
    def test_slugify(self):
        """I007: v1's cases: colon, six words, brackets, Turkish letters, 50 characters, "idea"."""
        s = ideas.slugify
        self.assertEqual(s("FEA teaching sandbox: a zero-dependency GUI"), "fea-teaching-sandbox")
        self.assertEqual(s("Raw-telemetry endurance analytics dashboard (Python): grade"),
                         "raw-telemetry-endurance-analytics-dashboard")
        self.assertEqual(s("bir fikir olmadan çok uzun bir satır yazmak gerekir mi"),
                         "bir-fikir-olmadan-cok-uzun-bir")
        self.assertEqual(s("Işık ölçer: güneş"), "isik-olcer")
        self.assertEqual(s("!!!"), "idea")
        self.assertEqual(s("!!!", default="app"), "app")
        self.assertLessEqual(len(s("x" * 80)), 50)
        self.assertFalse(s("a" * 49 + "-b: rest").endswith("-"))

    def test_unique_slug(self):
        """I007: -2, -3 ... until free, compared without case."""
        self.assertEqual(ideas.unique_slug("a", {"a.md", "a-2.md"}), "a-3")
        self.assertEqual(ideas.unique_slug("a", {"A.md"}), "a-2")
        self.assertEqual(ideas.unique_slug("a", set()), "a")

    def test_file_name_avoids_existing_proposal(self):
        """I007: a stem already used (here by another app's proposals\\) is never reused."""
        with support.temp_root() as root:
            ctx = make_ctx(root)
            (root / "ideas" / "proposals").mkdir(parents=True)
            (root / "ideas" / "proposals" / "mine.md").write_text("# x\n", encoding="utf-8")
            (root / "projects" / "a" / "proposals").mkdir(parents=True)
            (root / "projects" / "a" / "proposals" / "other.md").write_text("# x\n", encoding="utf-8")
            self.assertEqual(ideas.unique_slug("mine", ideas.taken_stems(ctx)), "mine-2")
            self.assertEqual(ideas.unique_slug("other", ideas.taken_stems(ctx)), "other-2")

    def test_taken_stems_sees_work_folders_but_not_requests(self):
        """I007: every work folder of an app counts as a used stem; the requests copy does not."""
        with support.temp_root() as root:
            ctx = make_ctx(root)
            for name in ("w-one", "requests"):
                (root / "projects" / "a" / "work" / name).mkdir(parents=True)
            (root / "projects" / "a" / "work" / "stray.txt").write_text("x", encoding="utf-8")
            self.assertEqual(ideas.taken_stems(ctx), {"w-one.md"})
            self.assertEqual(ideas.taken_stems(make_ctx(root / "nothing")), set())


class AddChangeTests(unittest.TestCase):
    def test_add_idea(self):
        """I006: v1's case: joined line breaks, the app marker, appended at the end of Your ideas."""
        out = ideas.add_idea(INBOX, "Plant reminder:\n waters plants", "piano", ["piano"])
        lines = ideas.parse_inbox(out)
        self.assertEqual(lines[3], "Plant reminder: waters plants (project `piano`)")
        self.assertIn("- Third idea (project `piano`)\n- Plant reminder", out)
        self.assertIn("(project `piano`)\n\n## Gemini's suggestions", out)
        self.assertIn("- Second Gemini idea", out)

    def test_the_marker_is_not_doubled(self):
        """I006: an idea that already names the app in backticks gets no second marker."""
        out = ideas.add_idea("## Your ideas\n", "Fix `piano` tuner", "piano", ["piano"])
        self.assertEqual(ideas.parse_inbox(out), ["Fix `piano` tuner"])

    def test_refusals(self):
        """I006: empty, repeated, too long, and unknown-app ideas are refused."""
        for args in (("  ", ""), ("My own idea: do a thing", ""), ("x" * 8001, ""), ("x", "nope")):
            with self.assertRaises(IdeaError):
                ideas.add_idea(INBOX, *args, apps=["piano"])
        ideas.add_idea(INBOX, "x" * 8000)

    def test_creates_the_section_before_another(self):
        """I006: a missing Your ideas section is made before the first other section."""
        out = ideas.add_idea("# Inbox\n\n## Gemini's suggestions\n- g\n", "New one")
        self.assertEqual(ideas.parse_inbox(out), ["New one"])
        self.assertLess(out.index("## Your ideas"), out.index("## Gemini's"))
        self.assertEqual(ideas.parse_inbox(ideas.add_idea("", "Only")), ["Only"])

    def test_add_keeps_a_bom(self):
        """I006: a BOM before the first heading stays and the section is still found."""
        out = ideas.add_idea("﻿## Your ideas\n- a\n", "b")
        self.assertTrue(out.startswith("﻿## Your ideas"))
        self.assertEqual(ideas.parse_inbox(out), ["a", "b"])

    def test_change_idea(self):
        """I006: the first bullet equal to old changes in place; new "" removes it."""
        out = ideas.change_idea(INBOX, "Second idea", "Second  idea,\nsharper")
        self.assertEqual(ideas.parse_inbox(out)[1], "Second idea, sharper")
        self.assertEqual(ideas.parse_inbox(ideas.change_idea(INBOX, "Second idea", "")),
                         ["My own idea: do a thing", "Third idea (project `piano`)"])
        same = ideas.change_idea(INBOX, "Second idea", "Second idea")
        self.assertEqual(same, INBOX)

    def test_change_idea_refusals(self):
        """I006: a line that is not there, one in Gemini's section, and a repeat are refused."""
        for old, new in (("nope", "x"), ("Second Gemini idea", "x"), ("Second idea", "Third idea (project `piano`)"),
                         ("Second idea", "y" * 8001)):
            with self.assertRaises(IdeaError):
                ideas.change_idea(INBOX, old, new, apps=["piano"])

    def test_change_idea_app_marker(self):
        """I006: the app marker is added on a change too, and an unknown app is refused."""
        out = ideas.change_idea(INBOX, "Second idea", "Second idea", "piano", ["piano"])
        self.assertIn("- Second idea (project `piano`)\n", out)
        with self.assertRaises(IdeaError):
            ideas.change_idea(INBOX, "Second idea", "Second idea", "x", ["piano"])

    def test_change_with_crlf_and_bom(self):
        """I006: CRLF line ends and a BOM survive a change made on the text."""
        text = "﻿" + INBOX.replace("\n", "\r\n")
        out = ideas.change_idea(text, "Second idea", "Changed")
        self.assertTrue(out.startswith("﻿"))
        self.assertIn("- Changed\r\n", out)
        self.assertEqual(out.count("\r\n"), text.count("\r\n"))
        self.assertEqual(ideas.parse_inbox(out)[1], "Changed")


class LinkTests(unittest.TestCase):
    def test_link_and_links(self):
        """I006: a link keeps proposal and at; a later call with only app keeps both."""
        with support.temp_root() as root:
            ctx = make_ctx(root)
            self.assertEqual(ideas.links(ctx), {})
            ideas.link(ctx, "Idea A", proposal="a.md")
            self.assertEqual(ideas.links(ctx), {"Idea A": {"proposal": "a.md", "at": support.NOW, "app": None}})
            later = make_ctx(root)
            later.clock = support.fixed_clock(support.NOW + 50)
            ideas.link(later, "Idea A", app="piano")
            self.assertEqual(ideas.links(later)["Idea A"],
                             {"proposal": "a.md", "at": support.NOW, "app": "piano"})
            ideas.link(later, "Idea A", proposal="b.md")
            self.assertEqual(ideas.links(later)["Idea A"]["at"], support.NOW + 50)
            self.assertEqual(ideas.links(later)["Idea A"]["proposal"], "b.md")
            self.assertEqual(ideas.links(later)["Idea A"]["app"], "piano")

    def test_v1_links_read_as_they_are(self):
        """I006: v1's {line: {proposal, at}} entries read as they are and take an app later."""
        with support.temp_root() as root:
            ctx = make_ctx(root)
            files.write_json(ideas.inbox_path(ctx).with_name("inbox.json"),
                             {"Old": {"proposal": "old.md", "at": 5}})
            ideas.link(ctx, "Old", app="piano")
            self.assertEqual(ideas.links(ctx)["Old"], {"proposal": "old.md", "at": 5, "app": "piano"})

    def test_a_new_entry_needs_a_proposal(self):
        """I006: an entry made with only an app has no proposal to keep, so it is refused."""
        with support.temp_root() as root:
            with self.assertRaises(ValueError):
                ideas.link(make_ctx(root), "Idea A", app="piano")

    def test_broken_inbox_json_is_empty(self):
        """I006: a broken inbox.json reads as no links."""
        with support.temp_root() as root:
            ctx = make_ctx(root)
            (root / "ideas").mkdir()
            (root / "ideas" / "inbox.json").write_text("{nope", encoding="utf-8")
            self.assertEqual(ideas.links(ctx), {})

    def test_two_threads_keep_both_links(self):
        """I006: link takes the inbox lock, so two writers lose nothing."""
        with support.temp_root() as root:
            ctx = make_ctx(root)
            ctx.clock = time.time  # a real clock: locks read file times (G2 check S13)
            threads = [threading.Thread(target=ideas.link, args=(ctx, f"L{i}"), kwargs={"proposal": f"p{i}.md"})
                       for i in range(8)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(len(ideas.links(ctx)), 8)


class EditIdeaTests(unittest.TestCase):
    def setUp(self):
        self._cm = support.temp_root()
        self.root = self._cm.__enter__()
        self.addCleanup(self._cm.__exit__, None, None, None)
        self.ctx = make_ctx(self.root, piano={})

    def attach(self, line: str, text: str = "a") -> Path:
        folder = self.root / "ideas" / "attachments" / ideas.idea_key(line)
        folder.mkdir(parents=True)
        (folder / "a.txt").write_text(text, encoding="utf-8")
        timeline = self.root / "ideas" / "timelines" / f"{ideas.idea_key(line)}.jsonl"
        timeline.parent.mkdir(parents=True, exist_ok=True)
        timeline.write_text('{"seq":1}\n', encoding="utf-8")
        return folder

    def test_idea_key_is_v1s(self):
        """I006: the key is "idea-" and ten hex digits of the stripped line's sha256, as v1."""
        self.assertEqual(ideas.idea_key("  First idea "),
                         "idea-" + hashlib.sha256(b"First idea").hexdigest()[:10])

    def test_a_crlf_inbox_stays_crlf(self):
        """I006: an edit keeps the file's own line endings and its BOM."""
        path = write_inbox(self.ctx, INBOX, "\r\n", bom=True)
        new = ideas.edit_idea(self.ctx, ideas.idea_key("Second idea"), "Second idea,  sharper")
        self.assertEqual(new, "Second idea, sharper")
        raw = path.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))
        self.assertEqual(raw.count(b"\r\n"), INBOX.count("\n"))
        self.assertEqual(ideas.load_inbox(self.ctx)[1], "Second idea, sharper")

    def test_attachments_and_timeline_follow_the_new_key(self):
        """I006: attachments and the timeline move to the changed line's key."""
        write_inbox(self.ctx, INBOX)
        self.attach("Second idea")
        new = ideas.edit_idea(self.ctx, ideas.idea_key("Second idea"), "Second idea, sharper")
        key = ideas.idea_key(new)
        self.assertTrue((self.root / "ideas" / "attachments" / key / "a.txt").is_file())
        self.assertTrue((self.root / "ideas" / "timelines" / f"{key}.jsonl").is_file())
        self.assertFalse((self.root / "ideas" / "attachments" / ideas.idea_key("Second idea")).exists())
        self.assertFalse((self.root / "ideas" / "timelines" / f"{ideas.idea_key('Second idea')}.jsonl").exists())

    def test_an_existing_target_is_not_overwritten(self):
        """I006: if the new key already has attachments, the old ones stay where they were."""
        write_inbox(self.ctx, INBOX)
        old = self.attach("Second idea", "old")
        other = self.attach("Second idea, sharper", "other")
        ideas.edit_idea(self.ctx, ideas.idea_key("Second idea"), "Second idea, sharper")
        self.assertEqual((other / "a.txt").read_text(encoding="utf-8"), "other")
        self.assertTrue((old / "a.txt").is_file())

    def test_an_unchanged_line_returns_itself(self):
        """I006: saving the same text returns the line and changes nothing."""
        path = write_inbox(self.ctx, INBOX)
        before = path.read_bytes()
        self.assertEqual(ideas.edit_idea(self.ctx, ideas.idea_key("Second idea"), "Second idea"), "Second idea")
        self.assertEqual(path.read_bytes(), before)

    def test_a_linked_line_is_refused(self):
        """I006: a line with a proposal can't be changed; nothing is touched."""
        path = write_inbox(self.ctx, INBOX)
        folder = self.attach("Second idea")
        ideas.link(self.ctx, "Second idea", proposal="second.md")
        before = path.read_bytes()
        with self.assertRaises(IdeaError) as raised:
            ideas.edit_idea(self.ctx, ideas.idea_key("Second idea"), "Changed")
        self.assertIn("Only an idea not written up yet", str(raised.exception))
        with self.assertRaises(IdeaError):
            ideas.edit_idea(self.ctx, ideas.idea_key("Second idea"), "")
        self.assertEqual(path.read_bytes(), before)
        self.assertTrue((folder / "a.txt").is_file())

    def test_a_missing_line_is_refused(self):
        """I006: a key that matches no line is refused the same way."""
        write_inbox(self.ctx, INBOX)
        with self.assertRaises(IdeaError):
            ideas.edit_idea(self.ctx, "idea-0000000000", "x")
        with self.assertRaises(IdeaError):          # a Gemini bullet is not an inbox idea
            ideas.edit_idea(self.ctx, ideas.idea_key("Second Gemini idea"), "x")

    def test_removing_leaves_the_attachments(self):
        """I006: a removal returns None and deletes nothing else."""
        path = write_inbox(self.ctx, INBOX)
        folder = self.attach("Second idea")
        self.assertIsNone(ideas.edit_idea(self.ctx, ideas.idea_key("Second idea"), ""))
        self.assertNotIn("Second idea", ideas.load_inbox(self.ctx))
        self.assertTrue((folder / "a.txt").is_file())
        self.assertIn(b"Gemini's suggestions", path.read_bytes())

    def test_a_bad_change_writes_nothing(self):
        """I006: an empty-after-strip duplicate or too long text is refused and the file is untouched."""
        path = write_inbox(self.ctx, INBOX)
        before = path.read_bytes()
        with self.assertRaises(IdeaError):
            ideas.edit_idea(self.ctx, ideas.idea_key("Second idea"), "My own idea: do a thing")
        self.assertEqual(path.read_bytes(), before)

    def test_apps_default_to_the_contexts(self):
        """I006: the app marker is checked against ctx.projects unless apps is given."""
        write_inbox(self.ctx, INBOX)
        key = ideas.idea_key("Second idea")
        with self.assertRaises(IdeaError):
            ideas.edit_idea(self.ctx, key, "Second idea", app="ghost")
        self.assertEqual(ideas.edit_idea(self.ctx, key, "Second idea", app="piano"),
                         "Second idea (project `piano`)")
        self.assertEqual(ideas.edit_idea(self.ctx, ideas.idea_key("Second idea (project `piano`)"), "Second idea",
                                         app="ghost", apps=["ghost"]), "Second idea (project `ghost`)")


class LockTests(unittest.TestCase):
    def test_the_lock_file_is_under_state_locks(self):
        """Context.lock: ctx.lock keeps its file in state\\locks\\ while held and removes it after."""
        with support.temp_root() as root:
            ctx = make_ctx(root)
            with ctx.lock("inbox"):
                self.assertTrue((root / "state" / "locks" / "inbox.lock").is_file())
            self.assertFalse((root / "state" / "locks" / "inbox.lock").exists())

    def test_the_keys_of_g2_are_accepted(self):
        """Context.lock: every key the brief lists, and a long work key, passes."""
        with support.temp_root() as root:
            ctx = make_ctx(root)
            keys = ["inbox", "proposal-x", "projects-toml", "app-x", "attachments-" + "a" * 12,
                    "work-" + "a" * 64 + "-" + "b" * 55, "timeline-app-x", "timeline-idea-idea-0123456789",
                    "runs", "attempts", "checks", "run-now", "settings", "meta", "keep-going", "git-ideas",
                    "git-projects", "journal"]
            for key in keys:
                with ctx.lock(key):
                    pass

    def test_a_bad_key_is_refused(self):
        """Context.lock: separators, dots first, reserved names, empty and long keys raise ValueError."""
        with support.temp_root() as root:
            ctx = make_ctx(root)
            for key in ("", ".hidden", "a/b", "a\\b", "..", "a b", "a:b", "con", "nul", "x" * 161, "é", "a\x00"):
                with self.assertRaises(ValueError, msg=repr(key)):
                    ctx.lock(key).__enter__()

    def test_a_second_holder_waits_and_then_fails(self):
        """Context.lock: the same key is held by one at a time; a short timeout gives files.Locked."""
        with support.temp_root() as root:
            ctx = make_ctx(root)
            with ctx.lock("inbox"):
                with self.assertRaises(files.Locked):
                    with ctx.lock("inbox", timeout=0):
                        pass
                with ctx.lock("meta", timeout=0):         # another key is free
                    pass

    def test_a_stale_lock_is_taken_over(self):
        """Context.lock: a lock older than stale_after is taken over."""
        with support.temp_root() as root:
            ctx = make_ctx(root)
            locks = root / "state" / "locks"
            locks.mkdir(parents=True)
            (locks / "inbox.lock").write_text(json.dumps({"pid": 1, "started": support.NOW - 1000}), encoding="utf-8")
            with ctx.lock("inbox", timeout=0, stale_after=600):
                pass


class G2Fixes(unittest.TestCase):
    """The G2 group check's findings on store\\ideas.py (v2\\steps\\G2-check.md)."""

    def setUp(self):
        self._cm = support.temp_root()
        self.root = self._cm.__enter__()
        self.addCleanup(self._cm.__exit__, None, None, None)
        self.ctx = make_ctx(self.root, piano={})

    def attach(self, line: str) -> Path:
        key = ideas.idea_key(line)
        folder = self.root / "ideas" / "attachments" / key
        folder.mkdir(parents=True)
        (folder / "a.txt").write_text("a", encoding="utf-8")
        tl = self.root / "ideas" / "timelines" / f"{key}.jsonl"
        tl.parent.mkdir(parents=True, exist_ok=True)
        tl.write_text('{"seq":1}\n', encoding="utf-8")
        return folder

    def test_m11_a_move_that_fails_leaves_the_inbox_and_the_folders_as_they_were(self):
        """M11, I006: if the timeline can't be moved (Windows holds it), nothing is changed: not the inbox,
        and the attachments folder that had already moved goes back."""
        from unittest import mock
        path = write_inbox(self.ctx, INBOX)
        old_folder = self.attach("Second idea")
        before = path.read_bytes()
        real = files.rename

        def refuse(src, dst):
            if str(src).endswith(".jsonl"):
                raise PermissionError("a reply has it open")
            real(src, dst)

        with mock.patch.object(files, "rename", refuse):
            with self.assertRaises(PermissionError):
                ideas.edit_idea(self.ctx, ideas.idea_key("Second idea"), "Second idea, sharper")
        self.assertEqual(path.read_bytes(), before)
        self.assertTrue((old_folder / "a.txt").is_file())
        self.assertFalse((self.root / "ideas" / "attachments" / ideas.idea_key("Second idea, sharper")).exists())

    def test_m11_the_move_waits_for_the_timeline_and_attachment_locks(self):
        """M11, I006: an edit holds both keys' locks while it moves, so it waits for a reply in the middle of an
        append and moves the file with that entry in it."""
        import time
        ctx = Context(data=self.root, code=support.CODE, config={}, settings={}, projects={"piano": {}})
        write_inbox(ctx, INBOX)
        old = ideas.idea_key("Second idea")
        self.attach("Second idea")
        tl = self.root / "ideas" / "timelines" / f"{old}.jsonl"
        done: list[str | None] = []
        with ctx.lock(f"timeline-idea-{old}"):
            t = threading.Thread(target=lambda: done.append(ideas.edit_idea(ctx, old, "Second idea, sharper")))
            t.start()
            time.sleep(0.3)
            self.assertEqual(done, [])                               # still waiting
            files.append_line(tl, '{"seq":2}')
        t.join(30)
        self.assertEqual(done, ["Second idea, sharper"])
        moved = self.root / "ideas" / "timelines" / f"{ideas.idea_key('Second idea, sharper')}.jsonl"
        self.assertEqual(moved.read_text(encoding="utf-8"), '{"seq":1}\n{"seq":2}\n')
        self.assertFalse(tl.exists())

    def test_s2_a_broken_inbox_json_is_set_aside_not_overwritten_by_link(self):
        """S2, I006: link keeps the unreadable file as inbox.json.broken-<epoch> and starts a new list."""
        ideas_dir = self.root / "ideas"
        ideas_dir.mkdir(parents=True)
        (ideas_dir / "inbox.json").write_text("{not json", encoding="utf-8")
        ideas.link(self.ctx, "Second idea", proposal="second.md")
        self.assertEqual(ideas.links(self.ctx)["Second idea"]["proposal"], "second.md")
        kept = [p for p in ideas_dir.iterdir() if p.name.startswith("inbox.json.broken-")]
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0].read_text(encoding="utf-8"), "{not json")
        (ideas_dir / "inbox.json").write_text("[1, 2]", encoding="utf-8")          # valid JSON, not a dict
        ideas.link(self.ctx, "Third idea", proposal="third.md")
        self.assertEqual(len([p for p in ideas_dir.iterdir() if p.name.startswith("inbox.json.broken-")]), 2)

    def test_s2_an_idea_is_not_editable_while_inbox_json_cannot_be_read(self):
        """S2, I006: a broken inbox.json would make every written-up idea look free, so edit_idea refuses."""
        path = write_inbox(self.ctx, INBOX)
        (self.root / "ideas" / "inbox.json").write_text("{not json", encoding="utf-8")
        before = path.read_bytes()
        with self.assertRaises(IdeaError) as cm:
            ideas.edit_idea(self.ctx, ideas.idea_key("Second idea"), "Changed")
        self.assertIn("inbox.json", str(cm.exception))
        self.assertEqual(path.read_bytes(), before)
        (self.root / "ideas" / "inbox.json").write_text("", encoding="utf-8")        # empty is just no links
        self.assertEqual(ideas.edit_idea(self.ctx, ideas.idea_key("Second idea"), "Changed"), "Changed")

    def test_s3_a_field_on_the_first_line_of_a_file_with_a_bom_is_set_in_place(self):
        """S3, I006: set_field finds "State:" on line one after the BOM and keeps the BOM first, once."""
        text = "\ufeffState: BLOCKED\nbody\n"
        self.assertEqual(ideas.set_field(text, "State", "ACTIVE"), "\ufeffState: ACTIVE\nbody\n")
        self.assertEqual(ideas.set_field(text, "State", "BLOCKED"), text)
        self.assertEqual(ideas.set_field("\ufeffbody\n", "State", "ACTIVE"), "\ufeffState: ACTIVE\nbody\n")
        self.assertEqual(ideas.set_field("\ufeff# T\r\nbody\r\n", "State", "ACTIVE"),
                         "\ufeff# T\r\nState: ACTIVE\r\nbody\r\n")


if __name__ == "__main__":
    unittest.main()
