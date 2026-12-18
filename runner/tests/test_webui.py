"""The web UI: Markdown rendering, the edits it makes, and the HTTP layer. Temporary folders only."""
import http.client
import json
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.parse import urlencode

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from helpers import wipe  # noqa: E402

import webui                                                   # noqa: E402
from decide import pace_line                                   # noqa: E402
from tasks import parse_inbox, parse_progress, parse_proposal  # noqa: E402
from sample_tool import setUpModule, tearDownModule            # noqa: E402,F401

PROPOSAL = """# Throwaway test idea
Status: PROPOSED
Origin: test
Inbox line: "test idea"
Priority:
Cost estimate: about 1 window

## Your notes
(For the user: write your reason here when you reject this, or what to change when you set REVISE.)

## What it is
A <b>test</b> with `code <i>` and [the inbox](../inbox.md).

## Plan
1. **Step one**: files (about 5%)
2. Step two
"""

INBOX = """# Inbox

Intro line.

## Your ideas

- First idea

## Gemini's suggestions
- Gemini idea
"""

PROGRESS = """# Progress: Throwaway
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


class MarkdownTests(unittest.TestCase):
    def test_everything_is_escaped(self):
        out = webui.md("<script>alert(1)</script>\n\n- <img src=x onerror=y>\n\n`<b>`")
        self.assertNotIn("<script", out)
        self.assertNotIn("<img", out)
        self.assertIn("&lt;script&gt;", out)
        self.assertIn("<code>&lt;b&gt;</code>", out)

    def test_links_map_to_ui_pages(self):
        self.assertIn('href="/idea/a?tab=proposal"', webui.md("[a](ideas/proposals/a.md)"))
        self.assertIn('href="/idea/x?tab=progress"', webui.md("[p](lab/x/PROGRESS.md)"))
        self.assertIn('href="/idea/x"', webui.md("[p](lab/x)"))
        self.assertIn('href="/file/ideas/inbox.md"', webui.inline("[i](../inbox.md)", "ideas/proposals"))
        self.assertIn('target="_blank"', webui.md("[w](https://example.com)"))

    def test_unsafe_links_become_plain_text(self):
        for href in ("javascript:alert(1)", "file:///C:/x", "C:\\Projects\\x", "../../outside.md", "/abs"):
            out = webui.inline(f"[x]({href})")
            self.assertNotIn("href", out, href)

    def test_blocks(self):
        out = webui.md("# C# notes\nStatus: APPROVED\nOrigin: test\n\n"
                       "- [x] done\n- [ ] open\n  - nested\n\n3. third\n4. fourth\n\n"
                       "| A | B |\n|---|---|\n| 1 | **2** |\n\n```\n<raw>\n```\n\n> quoted _it_")
        self.assertIn("<h1>C# notes</h1>", out)
        self.assertIn('<dl class="fields">', out)
        self.assertIn("<dt>Status</dt>", out)
        self.assertIn('<input type="checkbox" disabled checked>', out)
        self.assertRegex(out, r"open<ul><li>nested</li></ul></li>")
        self.assertIn('<ol start="3">', out)
        self.assertIn("<td><strong>2</strong></td>", out)
        self.assertIn("<pre><code>&lt;raw&gt;</code></pre>", out)
        self.assertIn("<blockquote><p>quoted <em>it</em></p></blockquote>", out)

    def test_split_head(self):
        title, fields, body = webui.split_head(PROPOSAL)
        self.assertEqual(title, "Throwaway test idea")
        self.assertEqual(fields["Status"], "PROPOSED")
        self.assertEqual(fields["Cost estimate"], "about 1 window")
        self.assertTrue(body.startswith("## Your notes"))


class EditTests(unittest.TestCase):
    def test_approve_with_note_and_priority(self):
        out = webui.decide_proposal(PROPOSAL, "APPROVED", "2D only is fine\nSI units", "2", "2026-12-03")
        p = parse_proposal("x.md", out)
        self.assertEqual((p.status, p.priority), ("APPROVED", 2))
        notes = out.split("## Your notes")[1].split("## What it is")[0]
        self.assertIn("- 2026-12-03, approved: 2D only is fine\n  SI units\n", notes)
        self.assertIn("(For the user:", notes)
        self.assertEqual(out.count("Status:"), 1)

    def test_refusals(self):
        with self.assertRaises(webui.EditError):
            webui.decide_proposal(PROPOSAL, "REVISE", "  ", "", "2026-12-03")     # changes need a note
        with self.assertRaises(webui.EditError):
            webui.decide_proposal(PROPOSAL, "APPROVED", "", "first", "2026-12-03")
        with self.assertRaises(webui.EditError):
            webui.decide_proposal(PROPOSAL, "DELETE", "", "", "2026-12-03")

    def test_reject_without_note_only_changes_status(self):
        out = webui.decide_proposal(PROPOSAL, "REJECTED", "", "", "2026-12-03")
        self.assertEqual(out, PROPOSAL.replace("Status: PROPOSED", "Status: REJECTED"))

    def test_note_lines_cannot_fake_fields_or_headings(self):
        out = webui.decide_proposal(PROPOSAL, "REVISE", "ok\nStatus: APPROVED\n## Plan", "", "2026-12-03")
        self.assertEqual(parse_proposal("x.md", out).status, "REVISE")
        self.assertEqual(len(re.findall(r"^## Plan", out, re.MULTILINE)), 1)

    def test_set_field_adds_a_missing_line_under_the_title(self):
        self.assertEqual(webui.set_field("# T\nbody\n", "Priority", "1"), "# T\nPriority: 1\nbody\n")

    def test_add_idea(self):
        out = webui.add_idea(INBOX, "Plant reminder:\n waters plants", "piano-practice", ["piano-practice"])
        ideas = parse_inbox(out)
        self.assertEqual(ideas[1], ("your idea", "Plant reminder: waters plants (project `piano-practice`)"))
        self.assertEqual(ideas[2], ("Gemini's suggestion", "Gemini idea"))
        self.assertIn("- First idea\n- Plant reminder", out)
        self.assertIn("(project `piano-practice`)\n\n## Gemini's suggestions", out)
        for bad in (("First idea", ""), ("", ""), ("x", "unknown-project")):
            with self.assertRaises(webui.EditError):
                webui.add_idea(INBOX, *bad, projects=["piano-practice"])

    def test_add_idea_creates_the_section_before_geminis(self):
        out = webui.add_idea("# Inbox\n\n## Gemini's suggestions\n- g\n", "New one")
        self.assertEqual(parse_inbox(out)[0], ("your idea", "New one"))
        self.assertLess(out.index("## Your ideas"), out.index("## Gemini's"))

    def test_answer_question(self):
        out = webui.answer_question(PROGRESS, "SI units\nmetres", "2026-12-03")
        p = parse_progress(out)
        self.assertEqual(p.state, "ACTIVE")
        self.assertEqual(p.question, "")
        self.assertIn("## Answered question (2026-12-03)\nWhich units?\n\n**Your answer:**\n\n> SI units\n> metres", out)
        notes = out.split("## Notes for the next run")[1].split("## ")[0]
        self.assertIn("- earlier note\n- 2026-12-03: the user answered the blocked question: SI units metres", notes)
        self.assertEqual([s.done for s in p.steps], [True, False])
        with self.assertRaises(webui.EditError):
            webui.answer_question(out, "again", "2026-12-03")             # no longer blocked


class NextChanceTests(unittest.TestCase):
    """The user waited 20 minutes for a revision on 2026-12-03, not knowing runs also wait for the
    last hour before the reset; pages now say when the next chance is."""

    def test_sentences(self):
        from config import DEFAULTS
        from usage import Reading, Window
        now = 1_000_000.0
        reading = lambda reset: Reading(Window(40, now + reset), None, now)    # noqa: E731
        self.assertIn("The next chance is between", webui.next_chance(DEFAULTS, reading(3 * 3600), now))
        self.assertIn("can start now", webui.next_chance(DEFAULTS, reading(30 * 60), now))
        self.assertIn("too close", webui.next_chance(DEFAULTS, reading(5 * 60), now))
        self.assertIn("next 5-hour window", webui.next_chance(DEFAULTS, reading(-60), now))
        self.assertIn("next 5-hour window", webui.next_chance(DEFAULTS, None, now))


class ResumeEstimateTests(unittest.TestCase):
    def test_pace_line_and_window_reset(self):
        from config import DEFAULTS
        from usage import Reading, Window
        now, day = 1_800_000_000.0, 24 * 3600
        seven = Window(21.5, now + 5.5 * day)                       # pace now 21%: passes 21.5% in 0.86 h
        expected_pace = now + 5.5 * day - 7 * day * (1 - 21.5 / 98)
        r = Reading(Window(10, now + 2.5 * 3600), seven, now)
        self.assertAlmostEqual(webui.resume_estimate(DEFAULTS, r, now, 10, False), expected_pace, delta=1)
        full = Reading(Window(83, now + 2.5 * 3600), seven, now)    # step doesn't fit: the reset is later
        self.assertEqual(webui.resume_estimate(DEFAULTS, full, now, 10, False), now + 2.5 * 3600)
        self.assertEqual(webui.resume_estimate(DEFAULTS, Reading(Window(25, now + 2.5 * 3600), None, now), now,
                                               10, True), now + 2.5 * 3600)          # own window: 30% cap
        self.assertIsNone(webui.resume_estimate(DEFAULTS, Reading(Window(10, now + 3600), None, now), now, 10, False))


class WeekCardTests(unittest.TestCase):
    """The user's request of 2026-12-06: a tall bar of the week, saying when each percent opens."""
    now, day = 1_800_000_000.0, 24 * 3600

    def card(self, used, cfg=None):
        from config import DEFAULTS
        from usage import Reading, Window
        reading = Reading(Window(10, self.now + 3600), Window(used, self.now + 3 * self.day), self.now)
        return webui.week_card(cfg or DEFAULTS, reading, self.now)

    def test_above_the_pace_line(self):
        from config import DEFAULTS
        page = self.card(62)                                  # pace: 98% x 4/7 = 56%
        resets = self.now + 3 * self.day
        resume = webui.pace_reaches(DEFAULTS["quota"], resets, 62)
        self.assertAlmostEqual(resume, resets - 7 * self.day * (1 - 62 / 98))
        self.assertIn("you are here: 62% used", page)
        self.assertIn(f"63% opens {webui.local(webui.pace_reaches(DEFAULTS['quota'], resets, 63), '%a %H:%M')}",
                      page)
        self.assertIn(f"at <b>{webui.local(resume, '%a %H:%M')}</b>", page)
        self.assertIn("99–100%: idle runs never use this", page)
        self.assertIn("0–52%: used", page)                    # the bar starts below the pace line
        self.assertIn("pace line now (56.0%)", page)
        self.assertIn("reaches 98% at the reset", page)
        self.assertNotIn("open now", page)
        self.assertEqual(len(re.findall(r'class="[^"]*\bused\b', page)), 10 + 1)  # 53-62, and the block below

    def test_the_line_ends_as_the_night_begins_and_your_choice(self):
        """The user's request of 2026-12-07: up to 98%, reached as the night of the reset begins, and
        a choice of 90% on the card."""
        import time as _time
        from config import DEFAULTS, apply_settings
        from usage import Reading, Window
        reset = _time.mktime((2026, 12, 9, 1, 0, 0, 0, 0, -1))              # Wednesday 01:00
        now = reset - 13 * 3600                                              # Tuesday 12:00
        reading = Reading(Window(10, now + 3600), Window(80, reset), now)
        cfg = apply_settings(DEFAULTS, {}, now)                              # nights 23:00-08:00
        page = webui.week_card(cfg, reading, now)
        self.assertIn("reaches 98% at <b>Tue 23:00</b>, as your night begins", page)
        self.assertIn("98% opens Tue 23:00", page)
        self.assertIn(f"under the pace line ({98 * 155 / 166:.1f}%)", page)  # 155 of the line's 166 hours
        q = apply_settings(DEFAULTS, {"weekly_ceiling": 90}, now)["quota"]
        page = webui.week_card({**cfg, "quota": q}, reading, now)
        self.assertIn("91–100%: idle runs never use this", page)
        self.assertIn("90% opens Tue 23:00", page)

    def test_under_the_pace_line_and_right_now(self):
        from config import DEFAULTS, apply_settings
        page = self.card(40)
        self.assertIn("41% open now", page)
        self.assertIn("56% open now", page)
        self.assertIn("pace line now (56.0%)", page)
        self.assertNotIn("57% open now", page)
        week = apply_settings(DEFAULTS, {"right_now": {"own_window_cap": 100, "weekly_ceiling": 98, "weekly_pace": False,
                                                "until": self.now + 3 * self.day}}, self.now)
        page = self.card(40, week)
        self.assertIn("98% open now", page)
        self.assertIn("Right now is on", page)
        self.assertNotIn("pace line now", page)

    def test_no_reading(self):
        from config import DEFAULTS
        self.assertIn("No weekly reading yet", webui.week_card(DEFAULTS, None, self.now))

    def test_a_new_week(self):
        """The user asked what the bar does after the reset: all 98 rows, thinner, every fifth labelled."""
        from config import DEFAULTS
        from usage import Reading, Window
        reading = Reading(Window(3, self.now + 3600), Window(0.4, self.now + 7 * self.day - 3600), self.now)
        page = webui.week_card(DEFAULTS, reading, self.now)
        self.assertIn('class="wk compact"', page)
        self.assertEqual(page.count("<b></b>"), 1 + 98 + 1)               # yours above 98, 98 rows, the base
        self.assertIn("you are here: 0.4% used</strong>, the week has just begun", page)
        self.assertNotIn("0–0%", page)
        self.assertIn("pace line now (0.6%)", page)                       # an hour into the week
        self.assertIn("<span>50% opens ", page)
        self.assertNotIn("<span>51% opens ", page)                        # only on hover
        self.assertIn('title="51% opens ', page)
        self.assertNotIn('class="wk compact"', self.card(57))             # later in the week: full rows


class WeekMiniTests(unittest.TestCase):
    """The side panel's weekly bar (the user's request of 2026-12-07): used, open now, the next few
    percents with the time each opens, then the top."""
    now, day = 1_800_000_000.0, 24 * 3600

    def mini(self, used, cfg=None):
        from config import DEFAULTS
        from usage import Reading, Window
        reading = Reading(Window(10, self.now + 3600), Window(used, self.now + 3 * self.day), self.now)
        return webui.week_mini(cfg or DEFAULTS, reading, self.now)

    def opens(self, p):
        from config import DEFAULTS
        resets = self.now + 3 * self.day
        return webui.when_text(webui.pace_reaches(DEFAULTS["quota"], resets, p), self.now)

    @staticmethod
    def row(p, label=""):
        return f'<span class="p">{p}</span>' + (f'<span class="t">{label}</span>' if label else "")

    def test_under_the_line(self):
        page = self.mini(40)                                   # pace: 98% x 4/7 = 56%
        self.assertIn(self.row("40%", "used"), page)
        self.assertIn(self.row("41–56%", "open now"), page)
        self.assertIn(self.row("57%", f"{self.opens(57)}, the pace line"), page)
        self.assertIn(self.row("64%", self.opens(64)), page)   # eight percents with their times
        self.assertNotIn(self.row("65%"), page)
        self.assertIn('class="r gap"', page)
        self.assertIn(self.row("98%"), page)
        self.assertLess(page.index(self.row("98%")), page.index(self.row("57%")))     # the top first

    def test_above_the_line(self):
        page = self.mini(62)
        self.assertNotIn("open now", page)
        self.assertNotIn("the pace line</span>", page)
        self.assertIn(self.row("63%", self.opens(63)), page)
        self.assertIn(f"Above the pace line: idle runs wait until {self.opens(62)}", page)

    def test_near_the_top_and_right_now(self):
        from config import DEFAULTS, apply_settings
        page = self.mini(97.5)
        self.assertEqual(page.count(self.row("98%")), 1)
        self.assertNotIn('class="r gap"', page)
        week = apply_settings(DEFAULTS, {"right_now": {"own_window_cap": 100, "weekly_ceiling": 98, "weekly_pace": False,
                                                "until": self.now + 3 * self.day}}, self.now)
        page = self.mini(40, week)
        self.assertIn(self.row("41–98%", "open now, no pace line"), page)
        self.assertNotIn(self.row("99%"), page)
        self.assertIn("Right now: no pace line.", page)
        self.assertIn("No weekly reading yet", webui.week_mini(DEFAULTS, None, self.now))


class TargetTests(unittest.TestCase):
    def test_task_targets(self):
        import idle_runner
        from decide import Task
        task = Task("execute", "x", 10, {"slug": "a", "proposal": "a.md", "phase": "step", "step": 2})
        self.assertEqual(idle_runner.task_targets(task), {"a", "a.md"})
        self.assertEqual(idle_runner.task_targets(Task("propose", "l", 4, {"line": "Mine: x", "file": "m.md"})),
                         {"Mine: x"})
        # a project's tasks are named by the project (2026-12-11: the first audit run couldn't be started)
        self.assertEqual(idle_runner.task_targets(Task("audit_propose", "p", 4, {"project": "piano-practice",
                                                                                  "file": "audit-setup-p.md"})),
                         {"piano-practice"})


class FileAccessTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        for rel in ("ideas/inbox.md", "SPEC.md", "state/usage.json", "lab/x/repo/.git/config", "runner/a.py"):
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text("x", encoding="utf-8")
        self.site = webui.Site(root, problems=lambda st, runs: [], activity=lambda: None)

    def tearDown(self):
        self.tmp.cleanup()

    def test_only_ideas_lab_and_root_docs(self):
        self.assertIsNotNone(webui.resolve_file(self.site, "ideas/inbox.md"))
        self.assertIsNotNone(webui.resolve_file(self.site, "SPEC.md"))
        self.assertIsNotNone(webui.resolve_file(self.site, "lab/x"))
        for rel in ("state/usage.json", "ideas/../state/usage.json", "lab/x/repo/.git/config", "runner/a.py",
                    "../outside", "C:/Windows/win.ini", "", "ideas/missing.md"):
            self.assertIsNone(webui.resolve_file(self.site, rel), rel)

    def test_names(self):
        self.assertIsNone(webui.valid_proposal(self.site, "../inbox.md"))
        self.assertIsNone(webui.valid_proposal(self.site, "_template.md"))
        self.assertIsNone(webui.valid_item(self.site, ".."))
        self.assertIsNone(webui.valid_item(self.site, "x"))                     # no item.json


class ProjectDrawingTests(unittest.TestCase):
    def test_each_project_gets_a_drawing_of_its_own(self):
        """The user's request of 2026-12-11: a drawing per project, not a folder for most of them."""
        import drawings
        names = {"Building_Acc": "building", "council": "council", "order66": "power", "piano-practice": "piano",
                 "gramirli": "text", "something-else": "mono:SE"}
        for name, motif in names.items():
            self.assertEqual(drawings.project_motif(name), motif, name)
        self.assertEqual(drawings.project_motif("watch-companion", built="film"), "film")    # its idea's drawing
        self.assertEqual(drawings.project_motif("plant-pal", built="bulb"), "leaf")          # the bulb is the app's
        self.assertEqual(drawings.project_motif("_claude", app=True), "bulb")
        self.assertEqual(drawings.project_motif("zz", picture="robot"), "robot")             # its audit setup's pick
        self.assertEqual(drawings.project_motif("zz", picture="bulb"), "mono:Zz")            # not offered: ignored
        self.assertEqual(drawings.subject("Building a gym tracker"), "bar")                  # ideas: unchanged
        for motif in drawings.MOTIF_HUE:
            self.assertIn(motif, drawings.MOTIFS)

    def test_every_new_idea_gets_a_picture(self):
        """The user's wish of 2026-12-11: new ideas get a picture of their own too. The proposal's run picks
        one ("Picture:"); before that its words do; when nothing fits, its initials, never the plain bulb."""
        import drawings
        self.assertEqual(drawings.idea_motif("`calendar`", "Habit Loop", "x"), "calendar")
        self.assertEqual(drawings.idea_motif("Camera.", "Snap", "x"), "camera")           # stray marks ignored
        self.assertEqual(drawings.idea_motif("unicorn", "Budget Buddy", "Budget Buddy: track money"), "coin")
        self.assertEqual(drawings.idea_motif("", "Parts Bench", "Parts Bench: something"), "mono:PB")
        self.assertIn(">PB</text>", drawings.svg("mono:PB"))
        self.assertIn("&lt;", drawings.svg("mono:<a"))                                      # escaped
        self.assertEqual(drawings.initials("gıramırli"), "mono:Gı")
        self.assertNotIn("bulb", drawings.PICTURES)                                         # the app's own
        for name in drawings.PICTURES:
            self.assertIn(name, drawings.MOTIFS)
            self.assertIn(f"- {name}: ", drawings.pictures_text())
        for name in drawings.MOTIFS:
            self.assertTrue(name == "bulb" or name in drawings.PICTURES, name)

    def test_ideas_written_before_keep_their_drawings(self):
        """The drawings added on 2026-12-11 don't take over an idea the older ones placed."""
        import drawings
        old = drawings.SUBJECTS[:15]                       # the word lists before that day

        def before(text):
            best, hits = "bulb", 0
            for name, pattern in old:
                n = len(re.findall(pattern, text.lower()))
                if n > hits:
                    best, hits = name, n
            return best
        for text in ("Ambient vibration and modal identification toolkit",
                     "CAD-to-FEA mesh and connectivity preprocessor (AutoLISP + Python)",
                     "Offline engineering code and paper RAG assistant (Ollama + Python)",
                     "Parametric 3D-printable structural model generator (Python to STL)",
                     "Raw-telemetry endurance analytics dashboard (Python)",
                     "Computer-vision calisthenics tracker (Python + OpenCV)",
                     "Real-time audio feedback for the piano visualizer (Python)",
                     "Minimalist feed-stripping social gateway (Android or browser extension)",
                     "Multi-sport fatigue and training-load simulator", "Training Coach", "Watch Companion: movies"):
            self.assertNotEqual(before(text), "bulb", text)
            self.assertEqual(drawings.subject(text), before(text), text)


class RunRulesTests(unittest.TestCase):
    def test_a_runs_row_says_what_it_could_do(self):
        row = {"kind": "execute", "title": "A: x: step 02", "ok": True, "started": 1, "ended": 61,
               "rules": {"commands": True, "internet": "packages", "sites": [], "tools": [], "privacy": "strict"}}
        self.assertIn("commands in Ubuntu; package downloads; strict privacy", webui.runs_table([row]))
        self.assertNotIn("commands", webui.runs_table([{**row, "rules": None}]))


class HttpTests(unittest.TestCase):
    """A real server on a free port, serving a temporary project folder."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "ideas" / "proposals").mkdir(parents=True)
        (root / "ideas" / "inbox.md").write_text(INBOX, encoding="utf-8")
        self.proposal = root / "ideas" / "proposals" / "throwaway-test-idea.md"
        self.proposal.write_bytes(PROPOSAL.replace("\n", "\r\n").encode("utf-8"))      # CRLF, like Windows tools
        item = root / "lab" / "throwaway-test-idea"
        item.mkdir(parents=True)
        (item / "item.json").write_text(json.dumps({"slug": "throwaway-test-idea", "proposal": self.proposal.name,
                                                    "kind": "app"}), encoding="utf-8")
        (item / "PROGRESS.md").write_text(PROGRESS, encoding="utf-8")
        (item / "PLAN.md").write_text("# Plan: Throwaway\n\n## Step 02: b\n", encoding="utf-8")
        self.root, self.item = root, item
        self.launches = []
        self.site = webui.Site(root, problems=lambda st, runs: ["**Alert:** test alert"], activity=lambda: None,
                               launch=lambda args: self.launches.append(args))
        self.server = webui.Server(self.site, 0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01},   # quick shutdown
                         daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def request(self, method, path, form=None, headers=None):
        """Like a browser: form posts carry the page's own Origin unless headers say otherwise."""
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        body = urlencode(form) if form is not None else None
        hdrs = {"Content-Type": "application/x-www-form-urlencoded",
                "Origin": f"http://127.0.0.1:{self.port}"} if body is not None else {}
        conn.request(method, path, body=body, headers={**hdrs, **(headers or {})})
        r = conn.getresponse()
        self.referrer_policy = r.getheader("Referrer-Policy")
        out = (r.status, r.getheader("Location"), r.getheader("Content-Security-Policy"),
               r.read().decode("utf-8"))
        conn.close()
        return out

    def get(self, path):
        """A page, following redirects like a browser (an idea built on a project is that project's page)."""
        for _ in range(4):
            status, location, _, page = self.request("GET", path)
            if status not in (301, 302, 303) or not location:
                return page
            path = location
        self.fail(f"too many redirects from {path}")

    def test_the_banana_stays_on_every_page_until_restart(self):
        """Issue #2: no banana, then one lucky second, then a banana on every page (SPEC.md 5.12)."""
        self.assertNotIn("\U0001F34C", self.get("/"))
        try:
            webui.banana.roll(lambda: 0.0)
            for path in ("/", "/idea/throwaway-test-idea"):
                page = self.get(path)
                self.assertEqual(page.count("\U0001F34C"), 1, path)
                self.assertTrue(page.endswith("</body></html>"), path)
        finally:
            webui.banana._here.clear()

    def test_pages_let_the_browser_send_their_origin(self):
        """With "no-referrer", browsers post forms with "Origin: null", which is refused (this broke
        the Approve button on 2026-12-03)."""
        self.request("GET", "/idea/throwaway-test-idea")
        self.assertEqual(self.referrer_policy, "same-origin")
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        form = {"t": self.site.token, "h": self.form_hash(page), "action": "APPROVED", "note": ""}
        self.assertEqual(self.request("POST", "/proposals/throwaway-test-idea.md", form,
                                      headers={"Origin": "null"})[0], 403)
        self.assertEqual(self.request("POST", "/proposals/throwaway-test-idea.md", form,
                                      headers={"Origin": "http://localhost:%d" % self.port})[0], 303)

    def form_hash(self, page):
        return re.search(r'name="h" value="([0-9a-f]+)"', page).group(1)

    def stage_of(self, page):
        """The map's stage on a page (SPEC.md 5.8, part 7): its data, its parts by id, and each part's card."""
        found = re.search(r'<script type="application/json" class="mp-data">(.*?)</script>', page, re.S)
        self.assertIsNotNone(found, "no map on the page")
        data = json.loads(found.group(1))
        cards = dict(re.findall(r'<template data-part="([^"]*)">(.*?)</template>', page, re.S))
        return data, {p["id"]: p for p in data["parts"]}, cards

    def test_pages(self):
        status, _, csp, page = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("default-src 'none'", csp)
        self.assertIn("Throwaway test idea", page)
        self.assertIn("<strong>Alert:</strong> test alert", page)
        self.assertIn("needs your answer", page)
        for path in ("/ideas", "/work", "/projects", "/activity", "/settings", "/file/ideas",
                     "/file/ideas/inbox.md", "/idea/throwaway-test-idea", *(f"/idea/throwaway-test-idea?tab={t}" for t, _ in webui.TABS)):
            self.assertEqual(self.request("GET", path)[0], 200, path)
        self.assertEqual(self.request("GET", "/profile")[:2], (303, "/settings#you"))   # the old Profile tab
        page = self.request("GET", "/idea/throwaway-test-idea?tab=proposal")[3]
        self.assertIn("A &lt;b&gt;test&lt;/b&gt;", page)
        self.assertIn('href="/file/ideas/inbox.md"', page)
        for old, new in (("/proposals", "/ideas"), ("/proposals/throwaway-test-idea.md", "/idea/throwaway-test-idea"),
                         ("/work/throwaway-test-idea?done=answer", "/idea/throwaway-test-idea?done=answer")):
            self.assertEqual(self.request("GET", old)[:2], (303, new), old)      # the old addresses
        for path in ("/idea/nope", "/file/state", "/file/../SPEC.md", "/nope"):
            self.assertEqual(self.request("GET", path)[0], 404, path)

    def test_foreign_host_and_origin_are_refused(self):
        self.assertEqual(self.request("GET", "/", headers={"Host": "evil.example:80"})[0], 400)
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        form = {"t": self.site.token, "h": self.form_hash(page), "action": "APPROVED", "note": ""}
        status = self.request("POST", "/proposals/throwaway-test-idea.md", form,
                              headers={"Origin": "http://evil.example"})[0]
        self.assertEqual(status, 403)
        self.assertIn("Status: PROPOSED", self.proposal.read_text(encoding="utf-8"))

    def test_decide(self):
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        form = {"t": "old-token", "h": self.form_hash(page), "action": "APPROVED", "note": "kept text"}
        status, _, _, out = self.request("POST", "/proposals/throwaway-test-idea.md", form)
        self.assertEqual(status, 403)
        self.assertIn("kept text", out)                                    # the note survives
        self.assertIn("Status: PROPOSED", self.proposal.read_text(encoding="utf-8"))

        form["t"] = self.site.token
        status, location, _, _ = self.request("POST", "/proposals/throwaway-test-idea.md", form)
        self.assertEqual((status, location), (303, "/idea/throwaway-test-idea?done=APPROVED"))
        raw = self.proposal.read_bytes().decode("utf-8")
        self.assertIn("Status: APPROVED\r\n", raw)                         # line ends kept
        self.assertNotIn("\n", raw.replace("\r\n", ""))                    # no stray bare \n
        self.assertIn(", approved: kept text", raw)

        status = self.request("POST", "/proposals/throwaway-test-idea.md", form)[0]
        self.assertEqual(status, 409)                                      # page was stale: refused
        self.assertEqual(raw, self.proposal.read_bytes().decode("utf-8"))

    def test_add_idea(self):
        status, location, _, _ = self.request("POST", "/ideas", {"t": self.site.token, "idea": "Added: one",
                                                                 "project": ""})
        self.assertEqual((status, location), (303, "/ideas?done=idea"))
        inbox = parse_inbox((self.root / "ideas" / "inbox.md").read_text(encoding="utf-8"))
        self.assertIn(("your idea", "Added: one"), inbox)
        self.assertEqual(self.request("POST", "/ideas", {"t": self.site.token, "idea": "Added: one"})[0], 400)

    def test_finished_work_says_how_to_take_it(self):
        (self.item / "PROGRESS.md").write_text(PROGRESS.replace("State: BLOCKED", "State: DONE"), encoding="utf-8")
        meta = json.loads((self.item / "item.json").read_text(encoding="utf-8"))
        (self.item / "item.json").write_text(json.dumps({**meta, "home": "C:\\Projects\\plant pal"}), encoding="utf-8")
        self.set_status("APPROVED")
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn('href="vscode://file/C:/Projects/plant%20pal"', page)
        self.assertIn("Read CLAUDE.md and follow its first steps.", page)
        (self.item / "item.json").write_text(json.dumps({**meta, "kind": "repo", "project": "piano-practice",
                                                         "project_path": "C:\\Projects\\piano-practice",
                                                         "base_commit": "abcdef1234567"}), encoding="utf-8")
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn('href="vscode://file/C:/Projects/piano-practice"', page)
        self.assertIn("patches\\all.patch on a new branch (it is based on commit abcdef1234)", page)

    # --- attachments (the user's request of 2026-12-07) ---

    PNG = b"\x89PNG\r\n\x1a\n\0\0\r\n--x\r\n\xff"

    def upload(self, path, fields, files=()):
        """A multipart form post, as a browser sends one."""
        b = "----WebKitFormBoundaryTest42"
        body = b"".join(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
                        for k, v in {"t": self.site.token, **fields}.items())
        for name, data in files:
            body += (f'--{b}\r\nContent-Disposition: form-data; name="files"; filename="{name}"\r\n'
                     "Content-Type: application/octet-stream\r\n\r\n").encode() + data + b"\r\n"
        body += f"--{b}--\r\n".encode()
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("POST", path, body=body, headers={"Content-Type": f"multipart/form-data; boundary={b}",
                                                       "Origin": f"http://127.0.0.1:{self.port}"})
        r = conn.getresponse()
        r.read()
        conn.close()
        return r.status, r.getheader("Location")

    def raw(self, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("GET", path)
        r = conn.getresponse()
        out = (r.status, r.getheader("Content-Type"), r.getheader("Content-Disposition"), r.read())
        conn.close()
        return out

    def test_attach_files_to_an_idea(self):
        from attachments import idea_key
        key = idea_key("First idea")
        here = f"/attach/idea/{key}"
        self.assertIn(f'href="/idea/{key}"', self.request("GET", "/ideas")[3])
        self.assertIn(f'href="{here}">Attach files', self.request("GET", f"/idea/{key}?tab=files")[3])
        self.assertEqual(self.request("GET", here)[0], 200)
        self.assertEqual(self.upload(here, {"action": "upload", "note": "the screen"}, [("shot.png", self.PNG)]),
                         (303, f"{here}?done=attached_idea"))
        folder = self.root / "ideas" / "attachments" / key
        self.assertEqual((folder / "shot.png").read_bytes(), self.PNG)
        page = self.request("GET", here)[3]
        self.assertIn(f'src="/raw/ideas/attachments/{key}/shot.png"', page)
        self.assertIn("the screen", page)
        self.assertIn("1 attached", self.request("GET", f"/idea/{key}")[3])
        self.assertEqual(self.raw(f"/raw/ideas/attachments/{key}/shot.png")[:2], (200, "image/png"))
        self.assertEqual(self.raw(f"/raw/ideas/attachments/{key}/shot.png")[3], self.PNG)
        # refused: no comment, no file, an old page, an unknown idea
        self.assertEqual(self.upload(here, {"action": "upload", "note": " "}, [("a.txt", b"a")])[1],
                         f"{here}?err=attach_note")
        self.assertEqual(self.upload(here, {"action": "upload", "note": "n"}, [("", b"")])[1], f"{here}?err=attach_none")
        self.assertEqual(self.upload(here, {"action": "upload", "note": "n", "t": "old"}, [("a.txt", b"a")])[1],
                         f"{here}?err=stale")
        self.assertEqual(self.upload("/attach/idea/idea-0000000000", {"action": "upload", "note": "n"},
                                     [("a.txt", b"a")])[0], 404)
        # change the comment, then remove it
        form = {"t": self.site.token, "name": "shot.png", "note": "darker"}
        self.assertEqual(self.request("POST", here, {**form, "action": "note"})[1], f"{here}?done=attach_noted")
        self.assertIn("darker", (folder / "NOTES.md").read_text(encoding="utf-8"))
        self.assertEqual(self.request("POST", here, {**form, "action": "remove"})[1], f"{here}?done=attach_removed")
        self.assertFalse(folder.exists())

    def test_you_pick_what_you_get_before_the_plan(self):
        """NEXT-PLAN 4b: Claude's opinion with its pick ticked; your pick is saved; the plan comes after."""
        import lab
        self.proposal.write_text(PROPOSAL.replace("Status: PROPOSED", "Status: APPROVED"), encoding="utf-8")
        for f in ("PROGRESS.md", "PLAN.md"):                                     # approved, not planned yet
            (self.item / f).unlink()
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn("Before the plan, Claude says what this should become", page)
        (self.item / lab.FORM).write_text("# What you get: Plant pal\n\nPick: android\n\nOn the phone, because "
                                          "you water plants away from the desk.\n", encoding="utf-8")
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn("you water plants away from the desk", page)
        self.assertIn('name="form_android" value="1" checked', page)
        self.assertIn('name="form_page" value="1">', page)                       # not Claude's pick: unticked
        self.assertNotIn("Pick: android", page)                                    # the line itself isn't shown
        self.assertIn("Pick what you get", page)
        form = {"t": self.site.token, "h": self.form_hash(page), "action": "choose"}
        status, where, _, body = self.request("POST", "/work/throwaway-test-idea/form", {**form, "h": "old"})
        self.assertEqual(status, 409)
        self.assertIn("changed after you opened this page", body)
        status, _, _, body = self.request("POST", "/work/throwaway-test-idea/form", form)
        self.assertEqual(status, 409)
        self.assertIn("Tick at least one", body)
        status, where, _, _ = self.request("POST", "/work/throwaway-test-idea/form",
                                           {**form, "form_android": "1", "form_page": "1"})
        self.assertEqual((status, where), (303, "/idea/throwaway-test-idea?done=form_chosen"))
        self.assertEqual(lab.form_choice(self.item), ["page", "android"])
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn("A page on this PC, An Android app (.apk). The plan is written for it next.", page)
        self.assertEqual(self.request("POST", "/work/throwaway-test-idea/form", {**form, "form_page": "1"})[0], 409)

    def test_the_manual_of_work_in_development(self):
        """NEXT-PLAN 4: ask for the manual, start it now, open it under a policy that runs nothing."""
        import manual
        self.proposal.write_text(PROPOSAL.replace("Status: PROPOSED", "Status: APPROVED"), encoding="utf-8")
        self.assertNotIn("The manual", self.request("GET", "/idea/throwaway-test-idea")[3])   # no code yet
        (self.item / "app").mkdir()
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn("Write the manual", page)
        self.assertIn("about 8% of a 5-hour window", page)
        form = {"t": self.site.token, "action": "ask", "back": "/idea/throwaway-test-idea"}
        status, where, _, _ = self.request("POST", "/manual/idea/throwaway-test-idea", form)
        self.assertEqual((status, where), (303, "/idea/throwaway-test-idea?done=manual_asked"))
        self.assertTrue(manual.asked(self.item))
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn("<b>Asked.</b>", page)
        self.assertIn("Write it now", page)
        self.request("POST", "/run", {"t": self.site.token, "kind": "manual", "target": "throwaway-test-idea",
                                      "back": "/idea/throwaway-test-idea"})
        self.assertEqual(self.launches, [["--force", "--only", "manual", "--target", "throwaway-test-idea"]])
        self.request("POST", "/manual/idea/throwaway-test-idea", {**form, "action": "cancel"})
        self.assertFalse(manual.asked(self.item))
        self.assertEqual(self.request("GET", "/manual/idea/throwaway-test-idea")[0], 404)
        (self.item / manual.MANUAL).write_text("<!doctype html><html><body><h1>M</h1></body></html>",
                                               encoding="utf-8")
        status, _, csp, body = self.request("GET", "/manual/idea/throwaway-test-idea")
        self.assertEqual((status, body[-7:]), (200, "</html>"))
        self.assertEqual(csp, webui.MANUAL_CSP)
        self.assertIn("sandbox", csp)
        self.assertNotIn("script-src", csp)
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn('href="/manual/idea/throwaway-test-idea"', page)
        self.assertIn("Refresh it", page)
        self.assertEqual(self.request("POST", "/manual/idea/nothing-here", form)[0], 404)
        page = self.request("GET", "/idea/throwaway-test-idea?tab=guide")[3]    # above the guide book
        self.assertIn('aria-current="page">Manual', page)
        self.assertIn('<iframe src="/manual/idea/throwaway-test-idea"', page)
        self.assertIn('sandbox="allow-popups allow-popups-to-escape-sandbox"', page)
        self.assertLess(page.index("<iframe"), page.index("<h2>Guide book</h2>"))

    def test_change_or_remove_an_idea(self):
        """The user's request of 2026-12-14: ideas not written up yet can be changed or removed in the app,
        and their attached files follow the changed line."""
        from attachments import idea_key
        key = idea_key("First idea")
        self.upload(f"/attach/idea/{key}", {"action": "upload", "note": "n"}, [("a.txt", b"a")])
        page = self.request("GET", f"/idea/{key}")[3]
        self.assertIn("Change this idea", page)
        form = {"t": self.site.token, "key": key, "idea": "First idea,  sharper", "action": "save"}
        new = idea_key("First idea, sharper")
        self.assertEqual(self.request("POST", "/ideas/edit", form)[1], f"/idea/{new}?done=idea_changed")
        inbox = parse_inbox((self.root / "ideas" / "inbox.md").read_text(encoding="utf-8"))
        self.assertIn(("your idea", "First idea, sharper"), inbox)
        self.assertNotIn(("your idea", "First idea"), inbox)
        self.assertTrue((self.root / "ideas" / "attachments" / new / "a.txt").exists())
        self.assertEqual(self.request("POST", "/ideas/edit", {**form, "t": "old"})[1], f"/idea/{key}?err=stale")
        self.assertEqual(self.request("POST", "/ideas/edit", form)[0], 404)          # the old line is gone
        self.assertEqual(self.request("POST", "/ideas/edit", {**form, "key": new, "action": "remove"})[1],
                         "/ideas?done=idea_removed")
        inbox = parse_inbox((self.root / "ideas" / "inbox.md").read_text(encoding="utf-8"))
        self.assertNotIn("First idea, sharper", [line for _, line in inbox])

    def test_only_attachments_are_served_raw(self):
        from attachments import idea_key
        here = f"/attach/idea/{idea_key('First idea')}"
        self.upload(here, {"action": "upload", "note": "n"}, [("page.html", b"<script>alert(1)</script>")])
        status, ctype, disposition, data = self.raw(f"/raw/ideas/attachments/{idea_key('First idea')}/page.html")
        self.assertEqual((status, ctype), (200, "application/octet-stream"))   # a download, never a page
        self.assertTrue(disposition.startswith("attachment;"))
        for path in ("/raw/ideas/inbox.md", "/raw/lab/throwaway-test-idea/PROGRESS.md", "/raw/SPEC.md",
                     "/raw/ideas/attachments/../inbox.md"):
            self.assertEqual(self.raw(path)[0], 404, path)

    def test_copying_a_folder_from_this_pc(self):
        from attachments import idea_key
        here = f"/attach/idea/{idea_key('First idea')}"
        app = self.root.parent / (self.root.name + "-app")
        (app / "node_modules").mkdir(parents=True)
        (app / "main.py").write_text("print(1)", encoding="utf-8")
        (app / "node_modules" / "x.js").write_text("x", encoding="utf-8")
        project = self.root.parent / (self.root.name + "-proj")
        project.mkdir()
        (self.root / "projects.toml").write_text(f"[projects.Private]\npath = '{project}'\nprivacy = 'strict'\n",
                                                 encoding="utf-8")
        try:
            post = lambda path: self.request("POST", here, {"t": self.site.token, "action": "folder",  # noqa: E731
                                                            "path": str(path), "note": "my app"})[1]
            self.assertEqual(post(f'"{app}"'), f"{here}?done=attached_idea")
            folder = self.root / "ideas" / "attachments" / idea_key("First idea")
            self.assertTrue((folder / app.name / "main.py").exists())
            self.assertFalse((folder / app.name / "node_modules").exists())
            self.assertEqual(post(project), f"{here}?err=attach_project")
            self.assertEqual(post(self.root / "lab"), f"{here}?err=attach_scheduler")
            self.assertEqual(post("main.py"), f"{here}?err=attach_path")
            self.assertEqual(post(app / "nope"), f"{here}?err=attach_path")
        finally:
            wipe(app)
            wipe(project)

    def test_too_large_an_upload(self):
        from attachments import idea_key
        here = f"/attach/idea/{idea_key('First idea')}"
        saved = webui.MAX_BODY
        webui.MAX_BODY = 1000
        try:
            self.assertEqual(self.upload(here, {"action": "upload", "note": "n"}, [("big.bin", b"x" * 5000)]),
                             (303, f"{here}?err=attach_big"))
        finally:
            webui.MAX_BODY = saved
        self.assertFalse((self.root / "ideas" / "attachments").exists())

    def test_files_for_planned_work_are_a_change(self):
        import lab
        self.set_status("APPROVED")
        (self.item / "GUIDE.md").write_text("# Guide\n\nWhat you get.\n", encoding="utf-8")
        lab.guide_agreed(self.item, approved=True)
        here = "/attach/work/throwaway-test-idea"
        self.assertIn(f'href="{here}"', self.request("GET", "/idea/throwaway-test-idea?tab=files")[3])
        self.assertEqual(self.upload(here, {"action": "upload", "note": "use my parser"}, [("parser.py", b"x")]),
                         (303, f"{here}?done=attached_review"))
        self.assertEqual((lab.change_state(self.item), lab.pending_attachments(self.item)), ("review", ["parser.py"]))
        self.assertIn("waiting for Claude's answer", self.request("GET", "/idea/throwaway-test-idea?tab=files")[3])
        rec = lab.change_record(self.item)                               # Claude answered: it's in the plan
        rec["change"] = None
        rec.pop("attached")
        lab.save_change_record(self.item, rec)
        (self.item / "CHANGE.md").unlink()
        form = {"t": self.site.token, "name": "parser.py", "note": "other"}
        self.assertEqual(self.request("POST", here, {**form, "action": "remove"})[1], f"{here}?err=attach_locked")
        self.assertEqual(self.request("POST", here, {**form, "action": "note"})[1], f"{here}?err=attach_locked")
        self.assertIn("in the agreed plan", self.request("GET", here)[3])
        # a file attached for a change goes when you drop the change
        self.upload(here, {"action": "upload", "note": "and this"}, [("extra.txt", b"y")])
        self.assertEqual(self.request("POST", "/work/throwaway-test-idea/chat",
                                      {"t": self.site.token, "action": "drop"})[1],
                         "/idea/throwaway-test-idea?done=change_dropped#chat")
        self.assertFalse((self.item / "attachments" / "extra.txt").exists())
        self.assertTrue((self.item / "attachments" / "parser.py").exists())
        self.assertEqual(lab.change_state(self.item), "")
        # finished work is closed
        (self.item / "PROGRESS.md").write_text(PROGRESS.replace("State: BLOCKED", "State: DONE"), encoding="utf-8")
        self.assertEqual(self.upload(here, {"action": "upload", "note": "n"}, [("z.txt", b"z")])[1],
                         f"{here}?err=attach_done")

    def test_answer(self):
        self.set_status("APPROVED")
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        form = {"t": self.site.token, "h": self.form_hash(page), "answer": "SI units"}
        self.assertEqual(self.request("POST", "/work/throwaway-test-idea", form)[0], 303)
        self.assertEqual(parse_progress((self.item / "PROGRESS.md").read_text(encoding="utf-8")).state, "ACTIVE")

    def test_the_guide_book(self):
        """The user's request of 2026-12-06: approve the guide before anything more is built. Its text
        isn't edited on the page any more: changes go through the change run (PRODUCT.md 3C)."""
        import lab
        self.set_status("APPROVED")
        work, action = "/idea/throwaway-test-idea?tab=guide", "/work/throwaway-test-idea/guide"
        self.assertIn("The guide book is written by the next run", self.request("GET", work)[3])
        self.assertEqual(self.request("GET", action)[:2], (303, "/idea/throwaway-test-idea?tab=guide"))  # no editor
        (self.item / "GUIDE.md").write_text("# Guide: T\n\n## In short\nA thing.\n", encoding="utf-8")
        lab.guide_agreed(self.item, approved=False)
        page = self.request("GET", work)[3]
        self.assertIn("Nothing more is built until you approve it", page)
        self.assertIn("A thing.", page)
        self.assertIn("Ask for a change", page)
        self.assertNotIn("Edit the guide book", page)
        form = {"t": self.site.token, "h": self.form_hash(page), "action": "approve"}
        self.assertEqual(self.request("POST", action, {**form, "h": "0"})[0], 409)   # a stale page
        status, location, _, _ = self.request("POST", action, form)
        self.assertEqual((status, location), (303, "/idea/throwaway-test-idea?tab=guide&done=guide_approved"))
        self.assertEqual(lab.guide_state(self.item), "ok")
        self.assertIn("Guide book approved", self.request("GET", location)[3])
        self.assertEqual(self.request("POST", action, {**form, "action": "save", "text": "x"})[0], 409)

    def test_the_guide_book_around_the_map(self):
        """SPEC.md 5.8, part 4: the general page and then part by part on the Guide book tab, each part's
        section in its panel on the Map tab, and approving the guide book approves the map."""
        import lab
        self.set_status("APPROVED")
        (self.item / "PROGRESS.md").write_text("State: ACTIVE\n- [x] 01 a (part: lib)\n- [ ] 02 b (part: engine)\n",
                                               encoding="utf-8")
        (self.item / "MAP.md").write_text("# Map: T\n\n## Parts\n- lib: Library | your films\n"
                                          "- dl: Downloads | gets each file\n  - engine: Engine | resumes\n",
                                          encoding="utf-8")
        lab.keep_answered(self.item)
        (self.item / "GUIDE.md").write_text(
            "# Guide: T\n\n## Before you approve\n- There is no phone app.\n\n## In short\nA thing.\n\n"
            "## Part: engine\nPick a film and press Get. Step 02.\n\n## Part: gone\nAn old part.\n", encoding="utf-8")
        lab.guide_agreed(self.item, approved=False)
        guide, url = "/idea/throwaway-test-idea?tab=guide", "/work/throwaway-test-idea/guide"
        page = self.request("GET", guide)[3]
        self.assertLess(page.index("There is no phone app"), page.index("Part by part"))
        self.assertIn("<b>Engine</b> <span class=\"muted\">· resumes</span>", page)
        self.assertIn('href="?tab=map&amp;in=dl&amp;part=engine">See it on the map', page)
        self.assertIn("<b>gone</b>", page)                                # a section naming no part: kept
        self.assertIn("Approving it approves", page)
        panel = self.request("GET", "/idea/throwaway-test-idea?tab=map&in=dl&part=engine")[3]
        cards = self.stage_of(panel)[2]
        self.assertIn("In the guide book", cards["engine"])                  # each part's card holds its section
        self.assertIn("Pick a film and press Get", cards["engine"])
        self.assertNotIn("In the guide book", cards["lib"])
        self.assertIn("This map waits for your OK with the guide book", panel)

        seen = re.search(r'name="m" value="([0-9a-f]*)"', page).group(1)
        form = {"t": self.site.token, "h": self.form_hash(page), "m": seen, "action": "approve"}
        self.assertEqual(self.request("POST", url, {**form, "m": "0"})[0], 409)          # the map changed since
        lab.save_draft(self.item, (self.item / "MAP.md").read_text(encoding="utf-8") + "- subs: Subtitles\n")
        self.assertIn("Save them on the Map tab", self.request("GET", guide)[3])
        self.assertEqual(self.request("POST", url, form)[0], 409)                         # your edits come first
        lab.discard_draft(self.item)
        lab.wish(self.item, "add subtitles", [], "2026-12-11")
        self.assertIn("it may change this guide book", self.request("GET", guide)[3])
        self.assertEqual(self.request("POST", url, form)[0], 409)
        lab.drop_change(self.item)
        status, location, _, _ = self.request("POST", url, form)
        self.assertEqual((status, location), (303, f"{guide}&done=guide_approved"))
        self.assertEqual(lab.guide_record(self.item)["map"], lab.map_hash(self.item))
        page = self.request("GET", location)[3]
        self.assertIn("and the map with it", page)
        self.assertIn(", with the map.", page)
        self.assertNotIn("This map waits for your OK", self.request("GET", "/idea/throwaway-test-idea?tab=map")[3])

    def test_a_proposals_page_opens_on_the_proposal(self):
        """SPEC.md 5.8, part 4: its rough map, what it is and "Before you decide" first, the whole text one
        click away, and the decision; the Map tab shows the rough map until planning draws the full one."""
        rough = PROPOSAL.replace("## Plan", "## Map\nThe parts:\n- lib: Library | your films\n- dl: Downloads | gets "
                                            "them\n- lib -> dl: asks for one\n\n## Before you decide\n- No phone "
                                            "app.\n\n## Plan")
        self.proposal.write_text(rough, encoding="utf-8")
        page = self.request("GET", "/idea/throwaway-test-idea")[3]                # no tab: the proposal
        self.assertIn('aria-current="page">Proposal', page)
        self.assertIn('<text class="n"', page)                                    # the boxes
        self.assertIn(">Downloads</text>", page)
        self.assertIn('href="?tab=map&amp;part=dl"', page)
        self.assertLess(page.index("A &lt;b&gt;test&lt;/b&gt;"), page.index("Before you decide"))
        self.assertLess(page.index("Before you decide"), page.index("The whole proposal"))
        self.assertIn("No phone app.", page)
        self.assertIn('id="reply"><h2>Your decision</h2>', page)
        self.assertIn('href="?tab=proposal#reply">Decide</a>', page)
        page = self.request("GET", "/idea/throwaway-test-idea?tab=map&part=dl")[3]
        self.assertIn("A rough map from the proposal", page)
        self.assertIn("Once you approve it, the planning run", page)
        _, parts, cards = self.stage_of(page)
        self.assertEqual(list(parts), ["lib", "dl"])
        self.assertIn('<span class="sw"></span>Downloads</h2>', cards["dl"])      # its card
        self.assertIn("Not planned yet", cards["dl"])
        # a rough map that can't be read shows as written; an old proposal shows whole, as before
        self.proposal.write_text(rough.replace("- dl: Downloads", "- DL: Downloads"), encoding="utf-8")
        page = self.request("GET", "/idea/throwaway-test-idea?tab=proposal")[3]
        self.assertNotIn('<text class="n"', page)
        self.assertIn("DL: Downloads", page)
        self.assertNotIn("A rough map", self.request("GET", "/idea/throwaway-test-idea?tab=map")[3])
        self.proposal.write_text(PROPOSAL, encoding="utf-8")
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertNotIn("The whole proposal", page)
        self.assertIn("Step one", page)
        self.set_status("APPROVED")                                               # work opens on the conversation
        self.assertIn('aria-current="page">Conversation', self.request("GET", "/idea/throwaway-test-idea")[3])

    def test_picking_a_look(self):
        """The user's choices of 2026-12-07 and 2026-12-09: once every function is built, you try the
        app, then pick one of three looks (with a note), then approve the design or ask for changes."""
        import lab
        self.set_status("APPROVED")
        (self.item / "GUIDE.md").write_text("# Guide: T\n", encoding="utf-8")
        lab.guide_agreed(self.item, approved=True)
        work, action = "/idea/throwaway-test-idea?tab=guide", "/work/throwaway-test-idea/guide"
        (self.item / "PROGRESS.md").write_text("State: ACTIVE\n- [ ] 01 a\n- [ ] 02 Look: the shared styles\n",
                                               encoding="utf-8")
        self.assertIn("The look comes last", self.request("GET", work)[3])
        tried = {"t": self.site.token, "action": "tried"}
        self.assertEqual(self.request("POST", action, tried)[0], 409)               # not built yet
        (self.item / "PROGRESS.md").write_text("State: ACTIVE\n- [x] 01 a\n- [ ] 02 Look: the shared styles\n",
                                               encoding="utf-8")
        self.assertIn("It has everything: design the look", self.request("GET", work)[3])
        self.assertIn("Try it and say if it has everything", self.request("GET", "/")[3])
        self.assertEqual(self.request("POST", action, tried)[1], "/idea/throwaway-test-idea?tab=guide&done=design_tried")
        self.assertIn("Claude designs three looks for its real screens", self.request("GET", work)[3])
        design = self.item / "design"
        design.mkdir()
        (design / "looks.md").write_text("# Looks: T\n\n## Look 1: Stopwatch\nBold numbers.\n\n## Look 2: Notebook\n"
                                         "Calm.\n\n## Look 3: Chalk\nHeavy.\n", encoding="utf-8")
        for n in (1, 2, 3):
            (design / f"look-{n}.html").write_text("<p>x</p>", encoding="utf-8")
            (design / f"look-{n}-desktop.png").write_bytes(b"\x89PNG")
        lab.save_design_record(self.item, {"offered": 1})
        page = self.request("GET", work)[3]
        self.assertIn("Look 2: Notebook", page)
        self.assertIn('src="/raw/lab/throwaway-test-idea/design/look-2-desktop.png', page)
        self.assertIsNotNone(webui.raw_file(self.site, "lab/throwaway-test-idea/design/look-2-desktop.png"))
        self.assertIsNone(webui.raw_file(self.site, "lab/throwaway-test-idea/design/look-2.html"))   # not the page
        self.assertIn("Pick one of the three looks", self.request("GET", "/")[3])
        pick = {"t": self.site.token, "action": "pick", "note": "With look 3's colours"}
        self.assertEqual(self.request("POST", action, pick)[0], 409)                 # no look chosen
        self.assertEqual(self.request("POST", action, {**pick, "look": "4"})[0], 409)  # not offered
        location = self.request("POST", action, {**pick, "look": "2"})[1]
        self.assertEqual(location, "/idea/throwaway-test-idea?tab=guide&done=design_picked")
        self.assertEqual((lab.design_state(self.item), lab.design_record(self.item)["note"]),
                         ("design", "With look 3's colours"))
        ok = {"t": self.site.token, "action": "design_ok"}
        self.assertEqual(self.request("POST", action, ok)[0], 409)                   # nothing written yet
        d = lab.design_record(self.item)
        d["written"] = 2
        lab.save_design_record(self.item, d)
        self.assertIn("Approve: build it in this look", self.request("GET", work)[3])
        change = {"t": self.site.token, "action": "design_change", "note": ""}
        self.assertEqual(self.request("POST", action, change)[0], 409)               # say what first
        self.request("POST", action, {**change, "note": "Bigger numbers"})
        self.assertEqual(lab.design_state(self.item), "design")
        d = lab.design_record(self.item)
        d["written"] = 3
        lab.save_design_record(self.item, d)
        self.assertEqual(self.request("POST", action, ok)[1], "/idea/throwaway-test-idea?tab=guide&done=design_approved")
        self.assertEqual(lab.design_state(self.item), "ok")

    def test_writing_to_claude_from_the_conversation(self):
        """The user's requests of 2026-12-07 and 2026-12-09 (PRODUCT.md 3C): write a wish on the page,
        with files. Claude says what it understood and changes the plan, or asks first with options as
        buttons, next to Reply and "Drop my change"."""
        import lab
        self.set_status("APPROVED")
        (self.item / "PROGRESS.md").write_text("State: ACTIVE\n- [x] 01 a\n- [ ] 02 b\n", encoding="utf-8")
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn("Write to Claude", page)
        self.assertIn("Ask for a change in your own words", page)
        h = self.form_hash(page.split('id="chat"')[1])
        status, location = self.upload("/work/throwaway-test-idea/chat", {"h": h, "action": "send", "text": ""},
                                       [("bug.png", b"\x89PNG")])
        self.assertEqual(status, 409)                                         # say what the files are for
        status, location = self.upload("/work/throwaway-test-idea/chat",
                                       {"h": h, "action": "send", "text": "The list should sort by date."},
                                       [("bug.png", b"\x89PNG")])
        self.assertEqual(location, "/idea/throwaway-test-idea?done=chat_sent#chat")
        self.assertEqual((lab.change_state(self.item), lab.pending_attachments(self.item)), ("review", ["bug.png"]))
        change = (self.item / "CHANGE.md").read_text(encoding="utf-8")
        self.assertIn("The list should sort by date.", change)
        self.assertIn("`attachments\\bug.png`", change)
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn("The list should sort by date.", page)
        self.assertIn("Drop my change", page)
        self.assertIn("Claude answers it in the next run on it", page)

        # Claude asks first: its options are buttons
        with open(self.item / "CHANGE.md", "a", encoding="utf-8") as f:
            f.write("\n## My answer (2026-12-11)\nWhat I understood: sort the list by date.\n\n### Options\n"
                    "- Newest first\n- Oldest first\n\nOutcome: asks\n")
        rec = lab.change_record(self.item)
        rec["change"]["state"] = "asks"
        lab.save_change_record(self.item, rec)
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn("<dt>What I understood</dt><dd>sort the list by date.</dd>", page)
        self.assertNotIn("<dt>Outcome</dt>", page)                                  # that's for the runner
        self.assertIn('value="option-2">Oldest first</button>', page)
        self.assertIn("Claude asks you first about your change", page)
        h = self.form_hash(page.split('id="chat"')[1])
        form = {"t": self.site.token, "h": h, "text": ""}
        self.assertEqual(self.request("POST", "/work/throwaway-test-idea/chat",
                                      {**form, "h": "0", "action": "option-2"})[0], 409)     # a stale page
        self.assertEqual(self.request("POST", "/work/throwaway-test-idea/chat", {**form, "action": "option-2"})[1],
                         "/idea/throwaway-test-idea?done=change_chosen#chat")
        self.assertEqual(lab.change_state(self.item), "review")
        self.assertIn("I choose option 2: Oldest first", (self.item / "CHANGE.md").read_text(encoding="utf-8"))
        location = self.request("POST", "/work/throwaway-test-idea/chat", {"t": self.site.token, "action": "drop"})[1]
        self.assertEqual(location, "/idea/throwaway-test-idea?done=change_dropped#chat")
        self.assertEqual((lab.change_state(self.item), lab.pending_attachments(self.item)), ("", []))
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn("Dropped my change", page)
        self.assertIn("I choose option 2", page)                                     # the discussion stays

    def test_undoing_a_change(self):
        import lab
        self.set_status("APPROVED")
        (self.item / "PROGRESS.md").write_text("State: ACTIVE\n- [x] 01 a\n- [ ] 02 b\n", encoding="utf-8")
        snap = lab.snapshot(self.item)                                   # what the change run leaves
        (self.item / "PROGRESS.md").write_text("State: ACTIVE\n- [x] 01 a\n- [ ] 02 b\n- [ ] 03 c\n",
                                               encoding="utf-8")
        (self.item / "CHANGE.md").write_text("# Your change\n\n## Your wish (2026-12-11)\n\nAdd c.\n\n"
                                             "## My answer (2026-12-11)\nWhat I understood: a step for c.\n\n"
                                             "Outcome: applied\n", encoding="utf-8")
        name = lab.archive_change(self.item, "applied", parts=[], steps=["03 c"])
        rec = lab.change_record(self.item)
        rec["undo"] = {"snapshot": snap, "record": name, "done": 1, "look": ""}
        lab.save_change_record(self.item, rec)
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn("Undo reverses Claude's last change (a step for c.)", page)
        self.assertIn("Add c.", page)                                                # from What changed
        location = self.request("POST", "/work/throwaway-test-idea/chat", {"t": self.site.token, "action": "undo"})[1]
        self.assertEqual(location, "/idea/throwaway-test-idea?done=change_undone#chat")
        self.assertNotIn("03 c", (self.item / "PROGRESS.md").read_text(encoding="utf-8"))
        self.assertEqual(self.request("POST", "/work/throwaway-test-idea/chat",
                                      {"t": self.site.token, "action": "undo"})[0], 409)    # once
        self.assertIn("Undid that change", self.request("GET", "/idea/throwaway-test-idea")[3])

    def test_changing_an_ideas_rules(self):
        """SPEC.md section 6: each idea's rules on its own tab, changed there; the fixed limits shown."""
        import council
        import rules
        tab = "/idea/throwaway-test-idea?tab=rules"
        page = self.request("GET", tab)[3]
        self.assertIn("once it's approved", page)                              # not approved: read only
        self.assertNotIn('action="/work/throwaway-test-idea/rules"', page)
        self.assertIn("Limits that always hold", page)
        self.set_status("APPROVED")
        council.set_wanted(self.site.lab, "throwaway-test-idea", True)
        page = self.request("GET", tab)[3]
        self.assertIn('action="/work/throwaway-test-idea/rules"', page)
        self.assertIn("Open: any site.", page)
        h = self.form_hash(page.split('id="rule-internet"')[1])

        def post(**form):
            return self.request("POST", "/work/throwaway-test-idea/rules", {"t": self.site.token, "h": h, **form})

        status, location, _, _ = post(rule="internet", action="change", value="packages")
        self.assertEqual((status, location), (303, f"{tab}&done=rules_saved#rule-internet"))
        self.assertEqual(rules.load(self.item)["rules"], {"internet": "packages"})
        self.assertEqual(post(rule="sites", action="change", value="a.org")[0], 409)   # opened before that change
        page = self.request("GET", tab)[3]
        self.assertIn("changed by you", page)
        self.assertIn("Back to the default", page)
        h = self.form_hash(page.split('id="rule-sites"')[1])
        status, _, _, out = post(rule="sites", action="change", value="http://bad.example")
        self.assertEqual(status, 400)
        self.assertIn("Not a site name", out)
        self.assertIn("http://bad.example</textarea>", out)                     # what you wrote is kept
        self.assertEqual(post(rule="tools", action="change", tool_matlab="1")[1], f"{tab}&done=rules_saved#rule-tools")
        h = self.form_hash(self.request("GET", tab)[3].split('id="rule-tools"')[1])
        self.assertEqual(post(rule="tools", action="change", tool_matlab="1")[1], f"{tab}&done=rules_same#rule-tools")
        self.assertEqual(post(rule="internet", action="reset")[1], f"{tab}&done=rules_reset#rule-internet")
        self.assertEqual(rules.load(self.item)["rules"], {"tools": ["matlab"]})
        # strict privacy: no open internet, and the plan is never sent to Gemini
        h = self.form_hash(self.request("GET", tab)[3].split('id="rule-privacy"')[1])
        post(rule="privacy", action="change", value="strict")
        self.assertNotIn("throwaway-test-idea", council.wanted(self.site.lab))
        self.assertEqual(webui.privacy_of(self.site, "throwaway-test-idea.md"), "strict")
        page = self.request("GET", tab)[3]
        self.assertIn('value="open" disabled', page)
        self.assertIn("Package downloads only", page)
        h = self.form_hash(page.split('id="rule-internet"')[1])
        status, _, _, out = post(rule="internet", action="change", value="open")
        self.assertEqual(status, 400)
        self.assertIn("can&#x27;t have the open internet", out)
        self.assertIn("Not available: this works on a strict-privacy", self.request("GET", "/idea/throwaway-test-idea")[3])
        self.assertIn("Privacy from normal to strict", page)                    # the history
        self.assertEqual(post(rule="color", action="change", value="x")[0], 409)
        self.assertEqual(self.request("POST", "/work/nope/rules", {"t": self.site.token, "rule": "commands"})[0], 404)

    def test_a_guide_being_written_says_so(self):
        """2026-12-09: during Piano Practice's guide run, the page read as if the guide were ready (the
        plan's date on the "Guide book" stage) while its tab said a later run would write it."""
        import os
        import time
        self.set_status("APPROVED")
        (self.item / "PROGRESS.md").write_text("State: ACTIVE\n- [ ] 01 a\n", encoding="utf-8")
        state = self.root / "state"
        state.mkdir(exist_ok=True)
        (state / "lock.json").write_text(json.dumps({"pid": os.getpid(), "started": time.time()}), encoding="utf-8")
        (state / "current_run.json").write_text(json.dumps({"slug": "throwaway-test-idea", "phase": "guide"}),
                                                encoding="utf-8")
        page = self.request("GET", "/idea/throwaway-test-idea?tab=guide")[3]
        self.assertIn("being written right now", page)
        (state / "current_run.json").write_text(json.dumps({"slug": "other", "phase": "guide"}), encoding="utf-8")
        page = self.request("GET", "/idea/throwaway-test-idea?tab=guide")[3]
        self.assertNotIn("being written right now", page)
        self.assertIn("written by the next run", page)

    def test_a_strict_projects_rules(self):
        (self.root / "projects.toml").write_text("[projects.Private]\npath = 'C:/nowhere'\nprivacy = 'strict'\n"
                                                 "extra_deny = ['Read(**/*.mat)']\n", encoding="utf-8")
        meta = json.loads((self.item / "item.json").read_text(encoding="utf-8"))
        (self.item / "item.json").write_text(json.dumps({**meta, "kind": "repo", "project": "Private"}),
                                             encoding="utf-8")
        self.set_status("APPROVED")
        self.assertEqual(self.request("GET", "/idea/throwaway-test-idea?tab=rules")[1], "/project/Private?tab=rules")
        page = self.get("/idea/throwaway-test-idea?tab=rules")          # one page: the project's (PRODUCT.md 11.2)
        self.assertIn("Its project is strict, so this idea stays strict.", page)
        self.assertIn("from Private&#x27;s settings", page)
        self.assertIn("The project's own deny rules (1)", page)
        self.assertIn("<code>Read(**/*.mat)</code>", page)
        self.assertIn("set by its strict privacy", page)
        self.assertNotIn('<input type="hidden" name="rule" value="privacy">', page)     # no form to loosen it
        h = self.form_hash(page.split('id="rule-commands"')[1])
        status = self.request("POST", "/work/throwaway-test-idea/rules", {"t": self.site.token, "h": h,
                                                                          "rule": "privacy", "value": "normal"})[0]
        self.assertEqual(status, 400)

    def claude_suggests(self, section, project=None):
        """An approved item where Claude asks you first about your change, its answer holding a rule change."""
        import lab
        if project:
            meta = json.loads((self.item / "item.json").read_text(encoding="utf-8"))
            (self.item / "item.json").write_text(json.dumps({**meta, "kind": "repo", "project": project}),
                                                 encoding="utf-8")
        self.set_status("APPROVED")
        (self.item / "PROGRESS.md").write_text("State: ACTIVE\n- [x] 01 a\n- [ ] 02 b\n", encoding="utf-8")
        (self.item / "GUIDE.md").write_text("# Guide: T\n", encoding="utf-8")
        lab.guide_agreed(self.item, approved=True)
        lab.wish(self.item, "Let it check the MATLAB license.", [], "2026-12-10")
        with open(self.item / "CHANGE.md", "a", encoding="utf-8") as f:
            f.write(f"\n## My answer (2026-12-10)\nWhat I understood: MATLAB.\n\n### Rule change\n{section}"
                    "\nOutcome: asks\n")
        rec = lab.change_record(self.item)
        rec["change"]["state"] = "asks"
        lab.save_change_record(self.item, rec)

    def rule_form(self, page):
        part = page.split('action="/work/throwaway-test-idea/rule-change"')[1]
        return {k: re.search(rf'name="{k}" value="([0-9a-f]*)"', part).group(1) for k in ("k", "r")}

    def test_a_rule_change_from_the_conversation(self):
        """SPEC.md section 6: Claude suggests a rule change in its answer; the page shows what it
        does, checked by the runner, and only your click applies it."""
        import lab
        import rules
        self.claude_suggests("- internet: packages\n- sites: add mathworks.com\n- keys: add GITHUB_TOKEN\n"
                             "Why: the license check\nRisk: little\n")
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn("Claude suggests changing this idea's rules", page)
        self.assertIn("Internet from open to package downloads only", page)
        self.assertIn("Extra sites from none to mathworks.com", page)
        self.assertIn("Commands could reach mathworks.com", page)                # the runner's own words
        self.assertIn("Can't change from here: <code>keys: add GITHUB_TOKEN</code>", page)
        self.assertIn("Claude's reason: the license check", page)
        self.assertNotIn("Apply to all work on", page)                          # a new app: no project
        self.assertIn("Claude suggests a rule change", self.request("GET", "/idea/throwaway-test-idea?tab=rules")[3])
        self.assertEqual(rules.load(self.item), {})                              # nothing until you click
        form = {"t": self.site.token, **self.rule_form(page)}
        url = "/work/throwaway-test-idea/rule-change"
        self.assertEqual(self.request("POST", url, {**form, "k": "0" * 16, "action": "apply"})[0], 409)
        self.assertEqual(self.request("POST", url, {**form, "action": "grant"})[0], 409)
        status, location, _, _ = self.request("POST", url, {**form, "action": "apply"})
        self.assertEqual((status, location), (303, "/idea/throwaway-test-idea?done=rule_change_applied#rule-change"))
        self.assertEqual(rules.load(self.item)["rules"], {"internet": "packages", "sites": ["mathworks.com"]})
        self.assertEqual({h["by"] for h in rules.load(self.item)["history"]}, {"conversation"})
        self.assertEqual(self.request("POST", url, {**form, "action": "apply"})[0], 409)   # answered already
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn("You applied it to this idea", page)
        self.assertNotIn('action="/work/throwaway-test-idea/rule-change"', page)
        change = (self.item / "CHANGE.md").read_text(encoding="utf-8")
        self.assertIn("## Your answer to the rule change", change)
        self.assertIn("Applied to this idea: Internet from open to package downloads only", change)
        self.assertEqual(lab.change_state(self.item), "asks")                    # the discussion goes on
        self.assertNotIn("Claude suggests a rule change", self.request("GET", "/idea/throwaway-test-idea?tab=rules")[3])

    def test_saying_no_to_a_rule_change(self):
        import lab
        import rules
        self.claude_suggests("- commands: off\n")
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertNotIn("more than they have now", page)                        # it takes something away
        form = {"t": self.site.token, **self.rule_form(page), "action": "no"}
        location = self.request("POST", "/work/throwaway-test-idea/rule-change", form)[1]
        self.assertEqual(location, "/idea/throwaway-test-idea?done=rule_change_declined#rule-change")
        self.assertEqual(rules.load(self.item), {})
        self.assertIn("You said no", self.request("GET", "/idea/throwaway-test-idea")[3])
        self.assertIn("No: keep the rules as they are.", (self.item / "CHANGE.md").read_text(encoding="utf-8"))
        lab.wish(self.item, "Actually, yes.", [], "2026-12-10")                 # you reply: the card goes
        self.assertNotIn('id="rule-change"', self.request("GET", "/idea/throwaway-test-idea")[3])

    def test_a_rule_change_for_all_work_on_a_project(self):
        import rules
        (self.root / "projects.toml").write_text("[projects.Private]\npath = 'C:/nowhere'\nprivacy = 'strict'\n"
                                                 "extra_deny = []\n", encoding="utf-8")
        self.claude_suggests("- tools: add matlab\n- internet: open\n", project="Private")
        page = self.get("/idea/throwaway-test-idea")
        self.assertIn("A strict-privacy idea can&#x27;t have the open internet", page)
        self.assertIn("Apply to all work on Private", page)
        self.assertIn("more than they have now", page)
        form = {"t": self.site.token, **self.rule_form(page), "action": "project"}
        location = self.request("POST", "/work/throwaway-test-idea/rule-change", form)[1]
        self.assertEqual(location, "/idea/throwaway-test-idea?done=rule_change_project#rule-change")
        self.assertEqual(rules.read_project(self.root / "projects.toml", "Private"),
                         {"path": "C:/nowhere", "privacy": "strict", "extra_deny": [], "tools": ["matlab"]})
        self.assertEqual(rules.load(self.item), {})                              # it follows the project
        self.assertIn("You applied it to all work on Private", self.get("/idea/throwaway-test-idea"))

    def set_status(self, status):
        raw = self.proposal.read_bytes().decode("utf-8")
        self.proposal.write_bytes(re.sub(r"Status: \w+", f"Status: {status}", raw).encode("utf-8"))

    def test_do_it_now_revision(self):
        self.set_status("REVISE")
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn("Revise it now", page)
        form = {"t": self.site.token, "kind": "revise", "target": "throwaway-test-idea.md",
                "back": "/idea/throwaway-test-idea"}
        location = self.request("POST", "/run", form)[1]
        self.assertEqual(location, "/idea/throwaway-test-idea?done=started")
        self.assertEqual(self.launches, [["--force", "--only", "revise", "--target", "throwaway-test-idea.md"]])
        self.assertTrue(self.request("POST", "/run", form)[1].endswith("err=busy"))       # one at a time
        self.assertNotIn("Revise it now", self.request("GET", "/idea/throwaway-test-idea")[3])
        self.site.launched = 0
        self.assertTrue(self.request("POST", "/run", {**form, "t": "old"})[1].endswith("err=stale"))
        self.assertEqual(len(self.launches), 1)

    def test_do_it_now_only_starts_the_next_task(self):
        """Nothing outside the planner's own next tasks can be started, whatever the form says."""
        for kind, target in (("revise", "throwaway-test-idea.md"),      # not REVISE
                             ("audit", "x"), ("execute", "throwaway-test-idea"),    # not offered / item blocked
                             ("propose", "Gemini idea"),                  # your idea comes first
                             ("propose", "--model=x")):
            location = self.request("POST", "/run", {"t": self.site.token, "kind": kind, "target": target})[1]
            self.assertEqual(location, "/?err=gone", (kind, target))
        self.assertEqual(self.launches, [])
        page = self.request("GET", "/")[3]
        self.assertIn("Write this proposal now", page)                    # "First idea" is next
        self.request("POST", "/run", {"t": self.site.token, "kind": "propose", "target": "First idea"})
        self.assertEqual(self.launches, [webui.one_run("propose", "First idea")])

    def test_the_map_tab(self):
        """SPEC.md 5.8, parts 2 and 7: the map's data for the looks to draw, progress per part counted
        from the plan, each part's card as the server writes it, and the look you pick, remembered."""
        page = self.request("GET", "/idea/throwaway-test-idea?tab=map")[3]
        self.assertIn("No map yet. Once you approve it", page)               # still a proposal here
        self.set_status("APPROVED")
        self.assertIn("planned before maps", self.request("GET", "/idea/throwaway-test-idea?tab=map")[3])
        (self.item / "PROGRESS.md").write_text(
            PROGRESS.replace("- [x] 01 a done 2026-12-02", "- [x] 01 a done 2026-12-02 (part: engine)")
                    .replace("- [ ] 02 b (about 5% of a window)", "- [ ] 02 b (about 5% of a window) (part: lib)"),
            encoding="utf-8")
        (self.item / "MAP.md").write_text(
            "# Map: Throwaway\n\n## Parts\n- lib: Library | your films <and> series\n  code: app/lib/\n"
            "- dl: Downloads | gets each file\n  - engine: Engine | resume and caps\n  - rules: Rules | quiet hours\n"
            "\n## Connections\n- lib -> engine: sends what to get | one at a time\n- rules -> engine: allows\n",
            encoding="utf-8")
        page = self.request("GET", "/idea/throwaway-test-idea?tab=map")[3]
        data, parts, cards = self.stage_of(page)
        self.assertEqual((data["title"], data["top"]), ("Throwaway", ["lib", "dl"]))
        self.assertEqual(parts["lib"]["line"], "your films <and> series")
        self.assertNotIn("<and>", page)                                      # escaped, in the data and the card
        self.assertIn("your films &lt;and&gt; series", cards["lib"])
        self.assertEqual((parts["lib"]["done"], parts["lib"]["total"]), (0, 1))     # lib: step 02
        self.assertEqual((parts["dl"]["done"], parts["dl"]["total"]), (1, 1))       # dl counts engine's step
        self.assertEqual((parts["engine"]["parent"], parts["engine"]["depth"]), ("dl", 1))
        self.assertEqual(parts["dl"]["children"], ["engine", "rules"])
        self.assertEqual(data["connections"][0], {"a": "lib", "b": "engine", "label": "sends what to get",
                                                  "note": "one at a time", "both": False})
        self.assertEqual(data["whole"], {"done": 1, "total": 2})
        self.assertIn('<span class="n">02</span><span>b</span>', cards["lib"])
        self.assertIn("<code>app/lib/</code>", cards["lib"])
        self.assertIn('<span class="dir">to</span>Engine<small>sends what to get (one at a time)</small>', cards["lib"])
        self.assertIn('<span class="dir">from</span>Library', cards["engine"])
        self.assertIn('<b>1 of 1</b> step built, with the parts inside it', cards["dl"])
        self.assertIn("<span>a <em>(Engine)</em></span>", cards["dl"])      # a step of a part inside it
        self.assertIn('<a data-go="dl" data-part="engine" href="/idea/throwaway-test-idea?tab=map&amp;in=dl&amp;'
                      'part=engine">Engine</a>', cards["dl"])
        # the page: the app's own script draws it, nothing runs in the page (the Content-Security-Policy)
        self.assertIn('<script src="/static/map.js" defer></script>', page)
        self.assertEqual(re.findall(r"<script(?![^>]*(?:src=\"/static/|type=\"application/json\"))", page), [])
        status, _, _, script = self.request("GET", "/static/map.js")
        self.assertEqual(status, 200)
        self.assertTrue(script.rstrip().endswith("MapLooks.boot();"))
        for look in ("rooms", "board", "sky", "palace"):
            self.assertIn(f'MapLooks.look("{look}"', script)
        self.assertNotIn("/static/map.js", self.request("GET", "/idea/throwaway-test-idea")[3])   # only with a map
        # the look: Mind palace until you pick another on the dock
        self.assertIn('data-look="palace"', page)
        self.assertIn('<button type="submit" name="value" value="palace" data-look-pick="palace" class="on" '
                      'aria-pressed="true">Mind palace</button>', page)
        form = {"t": self.site.token, "key": "map_look", "value": "sky", "back": "/idea/throwaway-test-idea"}
        self.assertEqual(self.request("POST", "/settings", form)[:2], (303, "/idea/throwaway-test-idea?tab=map"))
        self.assertIn('data-look="sky"', self.request("GET", "/idea/throwaway-test-idea?tab=map")[3])
        self.assertEqual(self.request("POST", "/settings", {**form, "value": "huge"})[0], 404)
        self.assertEqual(self.request("POST", "/settings", {**form, "t": "stale"})[1],
                         "/idea/throwaway-test-idea?err=stale")
        self.assertIn('data-look="sky"', self.request("GET", "/idea/throwaway-test-idea?tab=map")[3])
        (self.item / "MAP.md").write_text("# Map: T\n\n## Parts\nprose\n", encoding="utf-8")
        page = self.request("GET", "/idea/throwaway-test-idea?tab=map")[3]
        self.assertIn("This map can't be read", page)
        self.assertNotIn('class="mp-stage', page)

    def test_changing_the_map(self):
        """SPEC.md 5.8, part 3: edits go into a draft; Save has Claude answer what changed."""
        import lab
        self.set_status("APPROVED")
        (self.item / "PROGRESS.md").write_text("State: ACTIVE\n- [x] 01 a (part: lib)\n- [ ] 02 b (part: dl)\n",
                                               encoding="utf-8")
        (self.item / "MAP.md").write_text("# Map: T\n\n## Parts\n- lib: Library | your films\n"
                                          "- dl: Downloads | gets each file\n\n## Connections\n- lib -> dl: sends\n",
                                          encoding="utf-8")
        lab.keep_answered(self.item)
        tab, url = "/idea/throwaway-test-idea?tab=map", "/work/throwaway-test-idea/map"
        page = self.request("GET", tab)[3]
        self.assertIn("+ Part", page)
        self.assertIn("Edit the map as text", page)

        def post(page, **form):
            h = self.form_hash(page.split(f'action="{url}"')[1])
            return self.request("POST", url, {"t": self.site.token, "h": h, **form})

        status, location, _, _ = post(page, action="add", name="Subtitles", line="finds them", inside="", at="", part="")
        self.assertEqual((status, location), (303, f"{tab}&part=subtitles&done=map_edited"))
        self.assertTrue((self.item / ".map" / "draft.md").exists())
        self.assertNotIn("Subtitles", (self.item / "MAP.md").read_text(encoding="utf-8"))   # not saved yet
        self.assertEqual(post(page, action="add", name="Again", at="", part="")[0], 409)     # a stale page
        page = self.request("GET", f"{tab}&part=subtitles")[3]
        self.assertIn("Your changes, not saved yet", page)
        self.assertIn("added the part &quot;Subtitles&quot; (subtitles) at the top: finds them", page)
        self.assertIn("Change this part", page)
        self.assertEqual(post(page, action="connect", b="dl", label="finds for", at="", part="subtitles")[1],
                         f"{tab}&part=subtitles&done=map_edited")
        page = self.request("GET", f"{tab}&part=subtitles")[3]
        self.assertEqual(post(page, action="move", inside="subtitles", at="", part="subtitles")[0], 409)  # into itself
        self.assertEqual(post(page, action="save", at="", part="")[1], f"{tab}&done=map_saved")
        self.assertIn("- subtitles: Subtitles | finds them", (self.item / "MAP.md").read_text(encoding="utf-8"))
        self.assertEqual(lab.change_state(self.item), "review")
        self.assertEqual([c["text"] for c in lab.map_changes(self.item)],
                         ['added the part "Subtitles" (subtitles) at the top: finds them',
                          'connected "Subtitles" -> "Downloads": finds for'])       # from the part clicked
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn("<strong>Changed the map.</strong>", page)                     # in the conversation
        # as text: a map that can't be read isn't kept, and your text stays
        page = self.request("GET", f"{tab}&edit=text")[3]
        status, _, _, out = post(page, action="text", text="# Map\n\n## Parts\nprose\n", at="", part="")
        self.assertEqual(status, 409)
        self.assertIn("can&#x27;t be read", out)
        self.assertIn("## Parts\nprose\n</textarea>", out)
        page = self.request("GET", f"{tab}&edit=text")[3]
        text = (self.item / "MAP.md").read_text(encoding="utf-8").replace("finds them", "finds subtitles")
        self.assertEqual(post(page, action="text", text=text, at="", part="")[1], f"{tab}&done=map_edited")
        page = self.request("GET", tab)[3]
        self.assertEqual(post(page, action="discard", at="", part="")[1], f"{tab}&done=map_discarded")
        self.assertFalse((self.item / ".map" / "draft.md").exists())
        # What changed, and the part's last change
        (self.item / "CHANGE.md").write_text("# Your change\n\n## My answer (2026-12-11)\nWhat I understood: "
                                             "subtitles too.\n\nOutcome: applied\n", encoding="utf-8")
        lab.archive_change(self.item, "applied", parts=["subtitles"], steps=["03 Subtitles"])
        page = self.request("GET", f"{tab}&part=subtitles")[3]
        self.assertIn("What changed", page)
        self.assertIn("subtitles too.", page)
        self.assertIn("Last changed", page)

    def test_the_projects_page_shows_covers_rows_or_tiles(self):
        """The user's wish of 2026-12-11: with many projects big covers get hard to take in, so a switch at
        the top shows them as covers, rows (as before, now with the drawings) or small tiles. It switches
        in place and remembers the choice."""
        (self.root / "projects.toml").write_text("[projects.p]\npath = 'C:/nowhere'\n", encoding="utf-8")
        (self.root / "state").mkdir(exist_ok=True)
        page = self.request("GET", "/projects")[3]
        self.assertIn('<div class="pviews" id="pviews" data-view="covers">', page)
        for view in ("covers", "rows", "tiles"):
            self.assertIn(f"pv-{view}", page)
            self.assertIn(f'value="{view}"', page)
        self.assertIn('href="/project/p">Open its page</a>', page)                  # rows keep their buttons
        self.assertNotIn("<h2", page.split('id="pviews"')[0].split("<main")[-1])      # no "Your code" heading
        form = {"t": self.site.token, "key": "projects_view", "value": "tiles", "back": "/projects"}
        self.assertEqual(self.request("POST", "/settings", form)[:2], (303, "/projects"))
        self.assertIn('data-view="tiles"', self.request("GET", "/projects")[3])
        self.assertEqual(self.request("POST", "/settings", {**form, "value": "huge"})[0], 404)
        self.assertIn('data-view="tiles"', self.request("GET", "/projects")[3])
        self.assertIn("form[data-views] button", webui.LIVE_JS)                    # in place, no reload
        # the picture its audit setup picked
        (self.root / "ideas" / "proposals" / "audit-setup-p.md").write_text(
            "# Audit setup: p\nStatus: PROPOSED\nKind: audit setup\nProject: p\nPicture: robot\n\n## What it is\nx\n",
            encoding="utf-8")
        self.assertIn('<circle cx="24" cy="8" r="2"/>', self.request("GET", "/projects")[3])

    def test_a_projects_map_page(self):
        (self.root / "projects.toml").write_text("[projects.p]\npath = 'C:/nowhere'\n", encoding="utf-8")
        self.assertIn('<a class="cover" href="/project/p"', self.request("GET", "/projects")[3])
        self.assertIn("No map yet", self.request("GET", "/project/p?tab=map")[3])
        (self.root / "projects" / "p").mkdir(parents=True)
        (self.root / "projects" / "p" / "MAP.md").write_text("# Map: P\n\n## Parts\n- core: Core | the heart\n",
                                                             encoding="utf-8")
        page = self.request("GET", "/project/p?tab=map&part=core")[3]
        data, _, cards = self.stage_of(page)
        self.assertEqual(data["title"], "P")
        self.assertIn('<span class="sw"></span>Core</h2>', cards["core"])
        self.assertIn("Not in the code yet", cards["core"])                  # a project's map has no plan
        self.assertNotIn("Built in these steps", cards["core"])
        self.assertNotIn('http-equiv="refresh"', page)                       # the map never reloads by itself
        self.assertLess(page.index('class="seg2"'), page.index('class="mp-stage'))   # across the page, under the tabs
        self.assertLess(page.index('class="mp-stage'), page.index('class="cols"'))
        self.assertEqual(self.request("GET", "/project/nope")[0], 404)

    # --- calls runs made on their own, and a stuck run (SPEC.md 5.8, part 6) ---

    def test_reverse_a_call_a_step_made(self):
        import lab
        self.set_status("APPROVED")
        (self.item / "PROGRESS.md").write_text(PROGRESS.replace("State: BLOCKED", "State: ACTIVE").replace(
            "- [x] 01 a done", "- [x] 01 a (part: a) done"), encoding="utf-8")
        (self.item / "MAP.md").write_text("# Map: T\n\n## Parts\n- a: A | one\n", encoding="utf-8")
        (self.item / "steps").mkdir()
        (self.item / "steps" / "01-report.md").write_text(
            "# Step 01\n\n## Calls I made\n- Used SQLite instead of a JSON file: it grows.\n", encoding="utf-8")
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn("Step 01 made 1 call on its own:", page)
        self.assertIn("<b>Used SQLite</b> instead of a JSON file: it grows.", page)
        self.assertIn('name="call" value="01.1"', page)
        panel = self.request("GET", "/idea/throwaway-test-idea?tab=map&part=a")[3]
        self.assertIn("Calls made here", panel)
        self.assertIn("Step 01: <b>Used SQLite</b>", panel)
        form = {"t": self.site.token, "action": "reverse", "call": "01.1"}
        self.assertEqual(self.request("POST", "/work/throwaway-test-idea/chat", form)[1],
                         "/idea/throwaway-test-idea?done=call_reversed#chat")
        self.assertIn("Reverse a call step 01 made on its own: it chose Used SQLite instead of a JSON file",
                      (self.item / "CHANGE.md").read_text(encoding="utf-8"))
        self.assertEqual(lab.change_state(self.item), "review")
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn("You asked to reverse it on", page)
        self.assertNotIn('name="call" value="01.1"', page)
        self.assertEqual(self.request("POST", "/work/throwaway-test-idea/chat", form)[0], 409)        # asked already
        self.assertEqual(self.request("POST", "/work/throwaway-test-idea/chat", {**form, "call": "09.1"})[0], 409)

    def test_investigate_a_stuck_run(self):
        import investigate
        self.set_status("APPROVED")
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn("Which units?", page)
        self.assertNotIn("Investigate this with Claude", page)                 # no note: nothing to offer
        (self.item / "INVESTIGATE.md").write_text("# Investigate: Throwaway\n", encoding="utf-8")
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn("Investigate this with Claude", page)
        self.assertIn(str(self.item / "INVESTIGATE.md"), page)
        self.assertIn('href="vscode://file/', page)
        (self.item / "INVESTIGATE-ANSWER.md").write_text("Use the units in core/.\n", encoding="utf-8")
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn("Your chat in VS Code wrote this answer", page)
        self.assertIn(">Use the units in core/.</textarea>", page)
        form = {"t": self.site.token, "h": self.form_hash(page), "answer": "Use the units in core/."}
        self.assertTrue(self.request("POST", "/work/throwaway-test-idea", form)[1].startswith(
            "/idea/throwaway-test-idea?done=answer"))
        self.assertIn("Use the units in core/.", (self.item / "PROGRESS.md").read_text(encoding="utf-8"))
        self.assertFalse((self.item / investigate.NOTE).exists())
        kept = list((self.item / investigate.OLD).iterdir())
        self.assertEqual(sorted(p.name for p in kept[0].iterdir()), sorted([investigate.NOTE, investigate.ANSWER]))

    # --- every project (SPEC.md 5.8, part 5; 5.9): its page, requests, the hand-over, Register ---

    def project_repo(self, name="p", copy=True):
        """A registered project that is a real, throwaway git repository (core/ and ui/), with the app's
        copy of it made (copies.make, as the idle pass does)."""
        import copies
        from test_projectwork import make_repo
        tmp = Path(tempfile.mkdtemp(prefix="projpage-"))
        self.addCleanup(wipe, tmp)
        make_repo(tmp / name)
        (self.root / "projects.toml").write_text(f"[projects.{name}]\npath = '{tmp / name}'\n", encoding="utf-8")
        if copy:
            copies.make(name, self.site.project(name), self.site.copies)
        return tmp / name, self.root / "projects" / name

    def test_a_finished_app_taken_home_leaves_needs_you(self):
        """The user's report of 2026-12-16: Home still said Watch Companion "is finished. Read its report",
        while it had long been taken home, registered, and was getting new work."""
        repo, _ = self.project_repo(copy=False)
        st, cfg = self.site.state(), self.site.config()
        work = [{"slug": "w", "title": "W", "state": "DONE", "question": "", "home": str(repo)},
                {"slug": "v", "title": "V", "state": "DONE", "question": "", "home": ""}]
        shown = " ".join(h for _, h in webui.needs_list(self.site, cfg, st, [], work))
        self.assertNotIn("/idea/w", shown)                         # lives on as the project p
        self.assertIn("/idea/v", shown)                            # not taken home yet: try it out
        # A question on a registered app's request shows here too (the user's report of 2026-12-17).
        import lab
        folder = self.root / "projects" / "p"
        lab.wish(folder, "A phone app, please.", [], "2026-12-17")
        rec = lab.change_record(folder)
        rec["change"] = {**rec["change"], "state": "asks"}
        lab.save_change_record(folder, rec)
        shown = " ".join(h for _, h in webui.needs_list(self.site, cfg, st, [], []))
        self.assertIn("Claude asks you first about your request on", shown)
        self.assertIn("/project/p?tab=conversation#chat", shown)

    def test_a_projects_page_and_its_message_box(self):
        import lab
        repo, folder = self.project_repo()
        page = self.request("GET", "/project/p")[3]
        for k, label in webui.PROJECT_TABS:
            self.assertIn(f'href="?tab={k}"', page)
            self.assertEqual(self.request("GET", f"/project/p?tab={k}")[0], 200, k)
        self.assertIn('action="/project/p/chat"', page)
        self.assertIn("The app works on its own copy and never changes your folder.", page)
        self.assertIn(f"<p>{repo}</p>", page)                                   # your folder, under its name
        status, location = self.upload("/project/p/chat", {"h": self.form_hash(page), "action": "send",
                                                           "text": "The totals are wrong."}, [("shot.png", self.PNG)])
        self.assertEqual((status, location), (303, "/project/p?tab=conversation&done=request_sent#chat"))
        self.assertEqual(lab.change_state(folder), "review")
        self.assertEqual((folder / "attachments" / "shot.png").read_bytes(), self.PNG)
        self.assertIn("The totals are wrong.", (folder / "CHANGE.md").read_text(encoding="utf-8"))
        page = self.request("GET", "/project/p")[3]
        self.assertIn("Claude answers your message in the next idle run", page)
        self.assertIn("Drop my request", page)
        self.assertEqual(self.request("POST", "/project/p/chat", {"t": self.site.token, "action": "drop"})[1],
                         "/project/p?tab=conversation&done=request_dropped#chat")
        self.assertEqual(lab.change_state(folder), "")
        self.assertFalse((folder / "attachments" / "shot.png").exists())          # its files went with it
        # refused: an old page, an unknown project, a project that isn't a git repository
        self.assertEqual(self.request("POST", "/project/p/chat", {"t": "old", "action": "send", "text": "x"})[0], 403)
        self.assertEqual(self.request("POST", "/project/nope/chat",
                                      {"t": self.site.token, "action": "send", "text": "x"})[0], 404)
        (self.root / "projects.toml").write_text("[projects.p]\npath = 'C:/nowhere'\n", encoding="utf-8")
        self.assertNotIn('action="/project/p/chat"', self.request("GET", "/project/p")[3])
        self.assertEqual(self.request("POST", "/project/p/chat",
                                      {"t": self.site.token, "action": "send", "text": "x"})[0], 409)

    def test_a_bigger_request_is_offered_as_a_proposal(self):
        import lab
        import projectwork
        from test_projectwork import BIGGER
        repo, folder = self.project_repo()

        def offered():
            """Claude found it bigger than a small request (idle_runner.settle_project_change)."""
            lab.wish(folder, "A report screen, please.", [], "2026-12-11")
            with open(folder / "CHANGE.md", "a", encoding="utf-8") as f:
                f.write(f"\n## My answer (2026-12-11)\n{BIGGER}\n")
            rec = lab.change_record(folder)
            rec["offer"] = projectwork.offer(BIGGER)
            rec["change"] = {**rec["change"], "state": "asks"}
            lab.save_change_record(folder, rec)
            return self.request("GET", "/project/p")[3]

        page = offered()
        self.assertIn("<strong>A report screen</strong>", page)
        self.assertIn('value="approve">Approve', page)
        self.assertIn("Claude asks you first", page)
        form = {"t": self.site.token, "h": self.form_hash(page)}
        self.assertEqual(self.request("POST", "/project/p/chat", {**form, "h": "0", "action": "approve"})[0], 409)
        self.assertEqual(self.upload("/project/p/chat", {**form, "action": "approve"}, [("a.txt", b"a")])[0], 409)
        self.assertEqual(self.request("POST", "/project/p/chat", {**form, "action": "notnow"})[1],
                         "/project/p?tab=conversation&done=request_not_now#chat")
        self.assertEqual((lab.change_state(folder), projectwork.pending_offer(folder)), ("", None))
        self.assertEqual(sorted(p.name for p in (self.root / "ideas" / "proposals").glob("*.md")),
                         ["throwaway-test-idea.md"])
        page = offered()
        self.assertEqual(self.request("POST", "/project/p/chat", {**form, "h": self.form_hash(page),
                                                                  "action": "approve"})[1],
                         "/project/p?tab=conversation&done=request_approved#chat")
        made = self.root / "ideas" / "proposals" / "a-report-screen.md"
        text = made.read_text(encoding="utf-8")
        for line in ("Status: APPROVED", "Origin: your request on p", "Project: p", "A report screen, please."):
            self.assertIn(line, text)
        self.assertEqual(lab.change_state(folder), "")

    def test_a_new_look_is_drawn_and_your_pick_approves_it(self):
        """The user's request of 2026-12-16: no proposal in words for a new look; three are drawn, every
        screen with a UI of its own on its own page, and the pick on the page approves the work."""
        import lab
        import projectwork
        from test_projectwork import LOOKS
        repo, folder = self.project_repo()
        lab.wish(folder, "A new look, please.", [], "2026-12-16")
        with open(folder / "CHANGE.md", "a", encoding="utf-8") as f:
            f.write(f"\n## My answer (2026-12-16)\n{LOOKS}\n")
        rec = lab.change_record(folder)
        rec["looks"] = {"state": "draw", "offer": projectwork.offer(LOOKS)}
        rec["change"] = {**rec["change"], "state": "asks"}
        lab.save_change_record(folder, rec)
        page = self.request("GET", "/project/p")[3]
        self.assertIn("Three looks are drawn next", page)
        self.assertNotIn('value="approve"', page)                  # no proposal to approve in words
        design = folder / "design"
        design.mkdir()
        (design / "looks.md").write_text("# Looks: P\n\n## Screens\n- map: The map, and why\n\n## Look 1: Ink\nx\n"
                                         "\n## Look 2: Chalk\ny\n\n## Look 3: Neon\nz\n", encoding="utf-8")
        for n in (1, 2, 3):
            for stem in (f"look-{n}", f"look-{n}-map"):
                (design / f"{stem}.html").write_text("<p>x</p>", encoding="utf-8")
                for size in ("desktop", "phone"):
                    (design / f"{stem}-{size}.png").write_bytes(b"PNG fake")   # text: request() decodes
        rec = lab.change_record(folder)
        rec["looks"]["state"] = "pick"
        lab.save_change_record(folder, rec)
        page = self.request("GET", "/project/p")[3]
        self.assertIn("Look 2: Chalk", page)
        self.assertIn("/raw/projects/p/design/look-2-map-phone.png", page)   # every screen of each look
        self.assertIn("<b>The map</b>", page)
        self.assertEqual(self.request("GET", "/raw/projects/p/design/look-2-map-phone.png")[0], 200)
        self.assertEqual(self.request("GET", "/raw/projects/p/design/look-2.html")[0], 404)   # pictures only
        self.assertEqual(self.request("GET", "/raw/projects/p/CHANGE.md")[0], 404)
        form = {"t": self.site.token, "h": self.form_hash(page)}
        self.assertEqual(self.request("POST", "/project/p/chat", {**form, "action": "look"})[0], 409)   # none picked
        self.assertIn('name="why_3"', page)                        # a box per look: what you like or don't
        # Two looks ticked to combine them (2026-12-16), with what you said about each, the third one too.
        self.assertEqual(self.request("POST", "/project/p/chat", {**form, "action": "look", "look_2": "1", "look_3": "1",
                                                                  "why_1": "too dark", "why_3": "love the colours",
                                                                  "text": "Chalk's layout, Neon's colours"})[1],
                         "/project/p?tab=conversation&done=look_picked#chat")
        made = self.root / "ideas" / "proposals" / "a-new-look-for-p.md"
        text = made.read_text(encoding="utf-8")
        for line in ("Status: APPROVED", "Project: p", "Looks 2 (Chalk) and 3 (Neon)", "Chalk's layout, Neon's colours",
                     "About look 1 (Ink): too dark", "Cost estimate: about 15% of a 5-hour window over 3 steps"):
            self.assertIn(line, text)
        picked = folder / "looks" / "a-new-look-for-p"             # in the project's own folder, not a shared one
        self.assertFalse((self.root / "ideas" / "looks").exists())
        self.assertEqual(sorted(x.name for x in picked.iterdir()),
                         ["look-2-desktop.png", "look-2-map-desktop.png", "look-2-map-phone.png", "look-2-map.html",
                          "look-2-phone.png", "look-2.html", "look-3-desktop.png", "look-3-map-desktop.png",
                          "look-3-map-phone.png", "look-3-map.html", "look-3-phone.png", "look-3.html", "looks.md",
                          "pick.json"])
        self.assertEqual((lab.change_state(folder), projectwork.looks_state(folder)), ("", ""))
        self.assertFalse(any(design.iterdir()))                    # the looks went aside
        import taste                                               # a note for the taste run
        [note] = taste.pending(self.root / "ideas" / taste.QUEUE)
        self.assertEqual((note["app"], note["picks"], note["opinions"]),
                         ("p", [2, 3], {"1": "too dark", "3": "love the colours"}))
        self.assertEqual(note["looks"]["2"]["name"], "Chalk")
        item = self.root / "lab" / "x"
        item.mkdir(parents=True)
        self.assertTrue(lab.take_picked_look(picked, item))        # the idea starts from your pick
        d = lab.design_record(item)
        self.assertEqual((d["pick"], lab.picked_looks(d), d["opinions"]["1"]), (2, [2, 3], "too dark"))
        self.assertEqual(lab.design_state(item), "design")
        self.assertTrue((item / "design" / "look-3-map.html").is_file())

    def finished_request(self, folder, x="2"):
        """A request done by a run: its fix is one commit in the app's copy, waiting for your folder
        (idle_runner.settle_requests)."""
        import projectwork
        from test_projectwork import SMALL, git
        copy = self.site.copies / "p"
        base = git(copy, "rev-parse", "HEAD")
        (copy / "core" / "x.py").write_text(f"x = {x}\n", encoding="utf-8")
        git(copy, "commit", "-q", "-am", "the fix")
        folder.mkdir(parents=True, exist_ok=True)
        r = projectwork.add_request(folder, SMALL, ["core"], "", 3.0, None)
        b = projectwork.add_result(folder, commit=git(copy, "rev-parse", "HEAD"), base=base, requests=[r["id"]],
                                   files=["core/x.py"], title="the totals add the wrong column", **{"from": "requests"})
        projectwork.update(folder, r["id"], state="ready", result=b["id"], tested=True)
        return r, b

    def test_finished_work_waits_for_your_folder(self):
        """PRODUCT.md 11.2: the first time it goes to a new folder, which is the project's folder from
        then on; later work updates that folder. Your old folder is never changed."""
        import tomllib
        import projectwork
        from test_projectwork import SMALL, git
        repo, folder = self.project_repo()
        mine = git(repo, "rev-parse", "HEAD"), git(repo, "for-each-ref")
        r, b = self.finished_request(folder)
        (folder / "reports").mkdir()
        (folder / "reports" / f"{r['id']}.md").write_text("# Request 1\n\nFixed the sum.\n\nTested: yes\nDone: yes\n",
                                                          encoding="utf-8")
        failed = projectwork.add_request(folder, SMALL.replace("totals", "dates"), ["ui"], "", 2.0, None)
        projectwork.update(folder, failed["id"], state="failed", note="the run changed no file")
        page = self.request("GET", "/project/p?tab=requests")[3]
        self.assertIn("the totals add the wrong column.", page)
        self.assertIn("Fixed the sum.", page)                                    # its report
        self.assertIn('class="badge s-ok">tested', page)
        self.assertIn("Requests<small>1</small>", page)
        self.assertIn("Couldn't be done", page)
        self.assertIn("the run changed no file", page)
        self.assertIn("Put it in a new folder", page)
        self.assertIn(f'name="dest" value="{repo}-2"', page)                     # suggested, and you can change it
        self.assertIn("Finished work waits for your folder", self.request("GET", "/project/p")[3])
        go = lambda **f: self.request("POST", "/project/p/requests", {"t": self.site.token, **f})  # noqa: E731
        self.assertEqual(go(action="again", request=failed["id"])[1], "/project/p?tab=requests&done=request_again")
        self.assertEqual(projectwork.find(projectwork.load(folder), failed["id"])["state"], "waiting")
        self.assertEqual(go(action="discard", request=r["id"])[0], 409)        # done: left out with its work
        self.assertEqual(go(action="discard", request=failed["id"])[1], "/project/p?tab=requests&done=request_discarded")
        # Put it in a new folder: refused for your own folder, and for a relative path
        put = lambda **f: self.request("POST", "/project/p/deliver", {"t": self.site.token, **f})  # noqa: E731
        self.assertEqual(put(action="new", dest=str(repo))[0], 409)
        self.assertEqual(put(action="new", dest="p-2")[0], 409)
        new = repo.parent / "p-new"
        self.assertEqual(put(action="new", dest=str(new))[1], "/project/p?tab=requests&done=delivered_new")
        self.assertEqual((new / "core" / "x.py").read_text(encoding="utf-8").strip(), "x = 2")
        self.assertEqual((git(repo, "rev-parse", "HEAD"), git(repo, "for-each-ref")), mine)   # the old one, as it was
        p = tomllib.loads((self.root / "projects.toml").read_text(encoding="utf-8"))["projects"]["p"]
        self.assertEqual((p["path"], p["from_app"], p["original"]), (str(new), True, str(repo)))
        self.assertEqual(projectwork.find(projectwork.load(folder), r["id"])["state"], "delivered")
        page = self.request("GET", "/project/p?tab=requests")[3]
        self.assertIn("in your folder", page)
        self.assertNotIn("Put it in a new folder", page)
        # later work: Update my folder, a commit there
        self.finished_request(folder, "3")
        page = self.request("GET", "/project/p?tab=requests")[3]
        self.assertIn("Update my folder", page)
        (new / "core" / "x.py").write_text("x = 99\n", encoding="utf-8")            # yours, not committed
        self.assertEqual(put(action="update")[0], 409)
        git(new, "checkout", "--", "core/x.py")
        self.assertEqual(put(action="update")[1], "/project/p?tab=requests&done=delivered_update")
        self.assertEqual((new / "core" / "x.py").read_text(encoding="utf-8").strip(), "x = 3")
        self.assertEqual(put(action="update")[0], 409)                            # nothing waits now

    def test_an_idea_built_on_a_project_is_the_projects_page(self):
        """PRODUCT.md 11.2: a project and the work on it are one page. While an idea is built on it, the
        project's page carries the idea's tabs; In development and the idea's address lead there."""
        repo, folder = self.project_repo()
        meta = json.loads((self.item / "item.json").read_text(encoding="utf-8"))
        (self.item / "item.json").write_text(json.dumps({**meta, "kind": "repo", "project": "p"}), encoding="utf-8")
        self.set_status("APPROVED")
        self.assertEqual(self.request("GET", "/idea/throwaway-test-idea")[1], "/project/p")
        self.assertEqual(self.request("GET", "/idea/throwaway-test-idea?tab=guide&done=x")[1],
                         "/project/p?tab=guide&done=x")
        page = self.request("GET", "/project/p")[3]
        for k in ("conversation", "map", "requests", "audits", "proposal", "guide", "progress", "files", "rules"):
            self.assertIn(f'href="?tab={k}"', page)
            self.assertEqual(self.request("GET", f"/project/p?tab={k}")[0], 200, k)
        self.assertIn("Being built now: <b>Throwaway test idea</b>", page)
        self.assertIn(f"<p>{repo}</p>", page)
        self.assertIn('<a href="/work">In development</a>', page)
        self.assertIn("The app works on its own copy", page)                     # the project's own card
        self.assertIn("<title>p ·", page)
        self.assertIn('action="/work/throwaway-test-idea', page)                 # its forms are the idea's
        self.assertIn("No requests yet", self.request("GET", "/project/p?tab=requests")[3])
        projects = self.request("GET", "/projects")[3]
        self.assertIn("Being built: Throwaway test idea", projects)
        self.assertNotIn("Your code</h2>", projects)                            # no heading over everything
        # finished: the project's page again, with how it was built; its own tabs stay at its address
        (self.item / "PROGRESS.md").write_text(PROGRESS.replace("State: BLOCKED", "State: DONE"), encoding="utf-8")
        (self.item / "REPORT.md").write_text("# Report\n", encoding="utf-8")
        self.assertEqual(self.request("GET", "/idea/throwaway-test-idea")[1], "/project/p")
        self.assertEqual(self.request("GET", "/idea/throwaway-test-idea?tab=progress")[0], 200)
        page = self.request("GET", "/project/p")[3]
        self.assertNotIn('href="?tab=guide"', page)
        self.assertIn('Built here as <a href="/idea/throwaway-test-idea?tab=progress">Throwaway test idea</a>', page)
        self.assertNotIn("throwaway-test-idea", self.request("GET", "/projects")[3])   # not a second project

    def test_leave_it_out(self):
        import projectwork
        repo, folder = self.project_repo()
        r, b = self.finished_request(folder)
        location = self.request("POST", "/project/p/requests", {"t": self.site.token, "action": "leave-out",
                                                                "result": b["id"]})[1]
        self.assertEqual(location, "/project/p?tab=requests&done=result_left_out")
        self.assertEqual((self.site.copies / "p" / "core" / "x.py").read_text(encoding="utf-8").strip(), "x = 1")
        self.assertEqual(projectwork.load_results(folder)[0]["state"], "left_out")
        self.assertEqual(projectwork.find(projectwork.load(folder), r["id"])["state"], "discarded")
        self.assertEqual(self.request("POST", "/project/p/requests", {"t": self.site.token, "action": "leave-out",
                                                                      "result": b["id"]})[0], 409)

    def test_register_a_finished_app(self):
        import tomllib
        import lab
        from test_projectwork import make_repo
        tmp = Path(tempfile.mkdtemp(prefix="register-"))
        self.addCleanup(wipe, tmp)
        home = tmp / "plant-pal"
        make_repo(home)
        (self.item / "PROGRESS.md").write_text(PROGRESS.replace("State: BLOCKED", "State: DONE"), encoding="utf-8")
        meta = json.loads((self.item / "item.json").read_text(encoding="utf-8"))
        (self.item / "item.json").write_text(json.dumps({**meta, "home": str(home)}), encoding="utf-8")
        (self.item / "REPORT.md").write_text("# Report\n", encoding="utf-8")
        (self.item / "MAP.md").write_text("# Map: T\n\n## Parts\n- a: A | one\n", encoding="utf-8")
        self.set_status("APPROVED")
        (self.root / "projects.toml").write_text("# mine\n[projects.other]\npath = 'C:/nowhere'\n", encoding="utf-8")
        self.assertIn("Register it", self.request("GET", "/idea/throwaway-test-idea")[3])
        self.assertEqual(self.request("POST", "/work/throwaway-test-idea/register", {"t": self.site.token})[1],
                         "/project/plant-pal?done=registered")
        text = (self.root / "projects.toml").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# mine\n[projects.other]\n"))           # what was there stays
        self.assertEqual(tomllib.loads(text)["projects"]["plant-pal"]["path"], str(home))
        folder = self.root / "projects" / "plant-pal"
        self.assertEqual((folder / "MAP.md").read_text(encoding="utf-8"), "# Map: T\n\n## Parts\n- a: A | one\n")
        self.assertEqual(lab.change_state(folder), "")                           # the map it was built with
        # the idea and the project are one page now
        self.assertEqual(self.request("GET", "/idea/throwaway-test-idea")[1], "/project/plant-pal")
        self.assertEqual(self.request("GET", "/idea/throwaway-test-idea?tab=progress")[0], 200)
        page = self.request("GET", "/project/plant-pal")[3]
        self.assertIn("Built here as", page)
        self.assertIn("<span>Built here</span>", page)
        projects = self.request("GET", "/projects")[3]
        self.assertIn("<span>Built here</span>", projects)                      # one cover, under its project's name
        self.assertNotIn('href="/idea/throwaway-test-idea"', projects)
        self.assertNotIn("Register it", self.request("GET", "/idea/throwaway-test-idea?tab=conversation")[3])
        self.assertEqual(self.request("POST", "/work/throwaway-test-idea/register", {"t": self.site.token})[0], 409)

    def test_a_folder_that_grew_into_a_unit(self):
        import projectwork
        from test_projectwork import git
        import copies
        repo, folder = self.project_repo()
        copy = self.site.copies / "p"                                            # the audits live on the app's copy
        head = git(repo, "rev-parse", "HEAD")
        for scope in ("core", "ui"):
            (copy / ".claude_audits" / scope).mkdir(parents=True)
            (copy / ".claude_audits" / scope / "AUDIT.md").write_text(
                f"---\nscope: {scope}\nlast_audited_commit: {head}\n---\n# {scope}\n", encoding="utf-8")
        page = self.request("GET", "/project/p?tab=audits")[3]
        self.assertIn("2 audits", page)
        self.assertNotIn("Grown into units", page)
        self.assertFalse((repo / ".claude_audits").exists())                     # nothing in your folder
        (repo / "core" / "engine").mkdir()
        for n in ("a", "b"):
            (repo / "core" / "engine" / f"{n}.py").write_text("x = 1\n" * 160, encoding="utf-8")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "an engine")
        self.assertIn("took 1 new commit", copies.refresh("p", self.site.project("p"), self.site.copies))
        page = self.request("GET", "/project/p?tab=audits")[3]
        self.assertIn("Grown into units", page)
        self.assertIn("<code>core/engine</code>", page)
        self.assertIn("out of date", page)                                       # core changed
        form = {"t": self.site.token, "unit": "core/engine"}
        self.assertEqual(self.request("POST", "/project/p/audits", form)[1], "/project/p?tab=audits&done=unit_added")
        self.assertEqual(projectwork.added_units(folder), ["core/engine"])
        self.assertIn("its audit is written by the next refresh", self.request("GET", "/project/p?tab=audits")[3])
        self.assertEqual(self.request("POST", "/project/p/audits", {**form, "unit": "ui"})[0], 409)
        # "Check the audits now" (the user's request of 2026-12-14)
        self.assertIn("Check the audits now", page)
        self.assertEqual(self.request("POST", "/project/p/audits", {"t": self.site.token, "action": "check"})[1],
                         "/project/p?tab=audits&done=audits_check")
        self.assertTrue(projectwork.check_asked(folder))
        self.assertNotIn("Check the audits now</button>", self.request("GET", "/project/p?tab=audits")[3])

    def test_an_audit_setup_is_decided_on_the_projects_audits_tab(self):
        """The user's request of 2026-12-11: a project's audit units wait on its Audits tab, not among
        the ideas."""
        self.project_repo()
        setup = self.root / "ideas" / "proposals" / "audit-setup-p.md"
        setup.write_text("# Audit setup: p\nStatus: PROPOSED\nOrigin: Claude's suggestion\nKind: audit setup\n"
                         "Project: p\nPriority:\n\n## Your notes\n(For the user: approve as is, or set REVISE.)\n\n"
                         "Suggestions to check:\n- Is ui a helper of core?\n\n## What it is\nAudits for p.\n\n"
                         "## Audit units\n- `core`: the engine\n- `ui`: the screens\n\n## Left out\n- `data/`\n",
                         encoding="utf-8")
        self.assertNotIn("audit-setup-p", self.request("GET", "/ideas")[3])
        self.assertNotIn("audit-setup-p", self.request("GET", "/work")[3])
        self.assertIn('href="/project/p?tab=audits"', self.request("GET", "/")[3])
        self.assertIn("audit units wait for your OK", self.request("GET", "/projects")[3])
        self.assertEqual(self.request("GET", "/idea/audit-setup-p")[:2], (303, "/project/p?tab=audits"))
        self.assertIn("Audit units wait for your OK", self.request("GET", "/project/p")[3])
        page = self.request("GET", "/project/p?tab=audits")[3]
        for text in ("Audits for p.", "the engine", "<code>data/</code>", "Is ui a helper of core?",
                     'action="/proposals/audit-setup-p.md"'):
            self.assertIn(text, page)
        self.assertNotIn("For the user", page.split("<details>")[0])
        self.assertNotIn('name="priority"', page)
        form = {"t": self.site.token, "h": "stale", "action": "APPROVED", "note": "merge them"}
        status, _, _, out = self.request("POST", "/proposals/audit-setup-p.md", form)
        self.assertEqual(status, 409)                                      # drawn on the project's page
        self.assertIn("merge them", out)
        self.assertIn("Audit units for this project", out)
        form["h"] = self.form_hash(page)
        self.assertEqual(self.request("POST", "/proposals/audit-setup-p.md", form)[:2],
                         (303, "/project/p?tab=audits&done=audits_APPROVED"))
        self.assertIn("Status: APPROVED", setup.read_text(encoding="utf-8"))
        page = self.request("GET", "/project/p?tab=audits&done=audits_APPROVED")[3]
        self.assertIn("The next idle run writes the first audits", page)
        self.assertNotIn('action="/proposals/audit-setup-p.md"', page)      # decided

    def test_do_it_now_build_step(self):
        self.set_status("APPROVED")
        (self.item / "PROGRESS.md").write_text(PROGRESS.replace("State: BLOCKED", "State: ACTIVE"), encoding="utf-8")
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn("Write the guide book now", page)                      # the guide comes first
        import lab
        (self.item / "GUIDE.md").write_text("# Guide: T\n", encoding="utf-8")
        lab.guide_agreed(self.item, approved=False)
        self.assertNotIn("Do just", self.request("GET", "/idea/throwaway-test-idea")[3])   # waits for your OK
        lab.guide_agreed(self.item, approved=True)
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn("Draw the map now", page)                              # planned before maps
        (self.item / "MAP.md").write_text("# Map: T\n\n## Parts\n- a: A | one\n", encoding="utf-8")
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn("Write the brief for step 02 now", page)               # then the brief
        self.assertIn("Build the rest", page)
        (self.item / "steps").mkdir(exist_ok=True)
        (self.item / "steps" / "02-brief.md").write_text("# Brief: step 02\n", encoding="utf-8")
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn("Do just step 02", page)
        self.request("POST", "/run", {"t": self.site.token, "kind": "execute", "target": "throwaway-test-idea"})
        self.assertEqual(self.launches, [webui.one_run("execute", "throwaway-test-idea")])
        self.assertIn("/PLAN.md", self.request("GET", "/idea/throwaway-test-idea?tab=files")[3])   # the outline is linked
        (self.item / "PLAN.md").unlink()                                    # planned the old way:
        self.site.launched = 0
        self.assertIn("Outline the plan now", self.request("GET", "/idea/throwaway-test-idea")[3])

    def keep_going_file(self):
        path = self.root / "state" / "keep_going.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def test_build_the_whole_project_and_stop(self):
        self.set_status("APPROVED")
        (self.item / "PROGRESS.md").write_text(PROGRESS.replace("State: BLOCKED", "State: ACTIVE"), encoding="utf-8")
        form = {"t": self.site.token, "slug": "throwaway-test-idea", "on": "1", "back": "/idea/throwaway-test-idea"}
        self.assertEqual(self.request("POST", "/keep-going", form)[1], "/idea/throwaway-test-idea?done=building")
        self.assertEqual(self.launches, [webui.PASS])                               # a plain scheduler pass
        self.assertIn("throwaway-test-idea", self.keep_going_file())
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn("Stop after the current step", page)
        self.assertNotIn("Do just step", page)
        self.assertIn("building the whole project", self.request("GET", "/work")[3])
        self.request("POST", "/keep-going", {**form, "on": "0"})
        self.assertEqual(self.keep_going_file(), {})
        self.assertIn("Build the rest", self.request("GET", "/idea/throwaway-test-idea")[3])

    def building(self, five, seven, start_windows=False):
        """An approved, active item in "build the whole project" mode, with a given usage reading."""
        import time as _time
        now = _time.time()
        self.set_status("APPROVED")
        (self.item / "PROGRESS.md").write_text(PROGRESS.replace("State: BLOCKED", "State: ACTIVE"), encoding="utf-8")
        state = self.root / "state"
        state.mkdir(exist_ok=True)
        (state / "keep_going.json").write_text('{"throwaway-test-idea": {}}', encoding="utf-8")
        (state / "settings.json").write_text(json.dumps({"start_windows": start_windows}), encoding="utf-8")
        (state / "usage.json").write_text(json.dumps({
            "five_hour": {"util": five, "resets_at": now + 2.5 * 3600, "status": "allowed"},
            "seven_day": {"util": seven, "resets_at": now + 5.5 * 24 * 3600, "status": "allowed"},
            "at": now - 3600, "source": "test"}), encoding="utf-8")
        return now

    def test_waiting_reason_on_the_work_pages(self):
        """The user asked why a build stopped (2026-12-03): the pages now say, with a time."""
        now = self.building(five=83, seven=0)
        # just above the pace line (~21% a day and a half into the week; where it ends depends on
        # whether the reset falls in the night hours, so it's measured rather than assumed)
        seven = round(pace_line(self.site.config()["quota"], now + 5.5 * 24 * 3600, now) + 0.5, 1)
        now = self.building(five=83, seven=seven)
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn(f"<b>Now:</b> Waiting: 7-day usage is {seven:g}%, above the pace line", page)
        reset = webui.local(now + 2.5 * 3600, "%H:%M")
        self.assertIn(f"It continues after {reset}, the next time you use Claude (starting new windows is "
                      "switched off)", page)
        self.assertIn("Waiting: 7-day usage", self.request("GET", "/work")[3])
        now = self.building(five=83, seven=seven, start_windows=True)          # a new clock: a new reset time
        reset = webui.local(now + 2.5 * 3600, "%H:%M")
        self.assertIn(f"It should continue at about {reset}", self.request("GET", "/idea/throwaway-test-idea")[3])
        self.building(five=10, seven=5)
        self.assertIn("Ready: the scheduler&#x27;s next check", self.request("GET", "/idea/throwaway-test-idea")[3])
        (self.root / "PAUSE").write_text("x", encoding="utf-8")
        self.assertIn("Waiting: you paused idle runs", self.request("GET", "/idea/throwaway-test-idea")[3])

    def test_gemini_review_checkbox_and_card(self):
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn('name="council"', page)
        form = {"t": self.site.token, "h": self.form_hash(page), "action": "APPROVED", "note": "", "council": "1"}
        self.assertEqual(self.request("POST", "/proposals/throwaway-test-idea.md", form)[0], 303)
        wanted = self.root / "state" / "council.json"
        self.assertIn("throwaway-test-idea", json.loads(wanted.read_text(encoding="utf-8")))
        self.assertIn("<b>On.</b> Gemini reviews the plan", self.request("GET", "/idea/throwaway-test-idea")[3])
        item = json.loads((self.item / "item.json").read_text(encoding="utf-8"))
        item["council"] = {"state": "warn", "findings": [{"line": 2, "category": "place", "excerpt": "Ankara",
                                                          "reason": "may name a real site"}]}
        (self.item / "item.json").write_text(json.dumps(item), encoding="utf-8")
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn("Send anyway: I checked these", page)
        self.assertIn("Ankara", page)
        self.assertIn("waiting for your OK", self.request("GET", "/")[3])
        go = {"t": self.site.token, "slug": "throwaway-test-idea", "back": "/idea/throwaway-test-idea"}
        location = self.request("POST", "/council", {**go, "action": "accept"})[1]
        self.assertEqual(location, "/idea/throwaway-test-idea?done=council_accept")
        item = json.loads((self.item / "item.json").read_text(encoding="utf-8"))
        self.assertEqual(item["council"]["state"], "accepted")
        self.request("POST", "/council", {**go, "action": "off"})
        self.assertEqual(json.loads(wanted.read_text(encoding="utf-8")), {})

    def test_no_gemini_review_for_strict_projects(self):
        (self.root / "projects.toml").write_text("[projects.secret]\npath = 'C:/nowhere'\nprivacy = 'strict'\n",
                                                 encoding="utf-8")
        raw = self.proposal.read_bytes().decode("utf-8")
        self.proposal.write_bytes((raw + "\r\n## Where it lives\r\nA copy of `secret`.\r\n").encode("utf-8"))
        self.assertNotIn('name="council"', self.request("GET", "/idea/throwaway-test-idea")[3])
        self.set_status("APPROVED")
        form = {"t": self.site.token, "slug": "throwaway-test-idea", "action": "on"}
        self.assertEqual(self.request("POST", "/council", form)[1], "/?err=strict")
        self.assertIn("never sent anywhere", self.request("GET", "/idea/throwaway-test-idea")[3])

    def test_answers_and_the_window_switch_restart_a_waiting_build_at_once(self):
        """The user's request of 2026-12-03: no waiting for the next 15-minute check."""
        self.set_status("APPROVED")
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        form = {"t": self.site.token, "h": self.form_hash(page), "answer": "SI units"}
        location = self.request("POST", "/work/throwaway-test-idea", form)[1]
        self.assertTrue(location.endswith("done=answer"))                  # not building whole: waits
        self.assertEqual(self.launches, [])
        (self.item / "PROGRESS.md").write_text(PROGRESS, encoding="utf-8")   # blocked again
        (self.root / "state").mkdir(exist_ok=True)
        (self.root / "state" / "keep_going.json").write_text('{"throwaway-test-idea": {}}', encoding="utf-8")
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        form["h"] = self.form_hash(page)
        location = self.request("POST", "/work/throwaway-test-idea", form)[1]
        self.assertTrue(location.endswith("done=answer_now"))
        self.assertEqual(self.launches, [webui.PASS])
        self.site.launched = 0
        location = self.request("POST", "/settings", {"t": self.site.token, "key": "start_windows", "on": "1"})[1]
        self.assertEqual(location, "/?done=windows_on_now")
        self.assertEqual(self.launches, [webui.PASS, webui.PASS])

    def test_start_windows_switch(self):
        path = self.root / "state" / "settings.json"
        self.assertIn("Turn on", self.request("GET", "/settings")[3])
        self.assertIn("Builds wait for your window", self.request("GET", "/")[3])   # side panel
        form = {"t": self.site.token, "key": "start_windows", "on": "1", "back": "/work"}
        self.assertEqual(self.request("POST", "/settings", form)[1], "/work?done=windows_on")
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"start_windows": True})
        self.assertIn("Turn off", self.request("GET", "/settings")[3])
        self.assertIn("Builds may start a window", self.request("GET", "/")[3])
        self.request("POST", "/settings", {**form, "on": "0"})
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"start_windows": False})
        self.assertEqual(self.request("POST", "/settings", {**form, "key": "other"})[0], 404)
        self.assertEqual(self.request("POST", "/settings", {**form, "t": "old"})[1], "/work?err=stale")

    def test_turbo_choice_for_windows_a_build_started(self):
        """The user's requests of 2026-12-04 and 2026-12-14: any share of a window a build started, with
        30, 80 and 100% as suggestions."""
        path = self.root / "state" / "settings.json"
        page = self.request("GET", "/settings")[3]
        self.assertIn("30%: leaves 70% for you ✓", page)
        self.assertIn('<span class="chip">Day: 30%</span><span class="chip">Night: 30%</span>', page)   # the side panel
        form = {"t": self.site.token, "key": "own_window_cap", "value": "80", "back": "/work"}
        self.assertEqual(self.request("POST", "/settings", form)[1], "/work?done=cap")
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"own_window_cap": 80})
        self.assertEqual(self.site.config()["quota"]["own_window_cap"], 80)
        self.assertIn("80%: leaves 20% ✓", self.request("GET", "/settings")[3])
        self.request("POST", "/settings", {**form, "value": "100"})
        self.assertEqual(self.site.config()["quota"]["own_window_cap"], 97)     # ends cleanly before the limit
        self.request("POST", "/settings", {**form, "value": "55"})              # any number
        self.assertEqual(self.site.config()["quota"]["own_window_cap"], 55)
        self.assertIn('<span class="chip">Day: 55%</span>', self.request("GET", "/")[3])
        for wrong in ("5", "101", "lots", "55.5"):
            self.assertEqual(self.request("POST", "/settings", {**form, "value": wrong})[1], "/work?err=budget")
        self.assertEqual(self.site.config()["quota"]["own_window_cap"], 55)
        self.assertEqual(self.launches, [])                                    # no build waiting: no pass
        self.request("POST", "/settings", {**form, "value": "30"})
        (self.root / "state" / "keep_going.json").write_text('{"throwaway-test-idea": {}}', encoding="utf-8")
        self.assertEqual(self.request("POST", "/settings", form)[1], "/work?done=cap_now")
        self.assertEqual(self.launches, [webui.PASS])                          # raised: a waiting build goes on
        self.site.launched = 0
        self.assertEqual(self.request("POST", "/settings", {**form, "value": "30"})[1], "/work?done=cap")
        self.assertEqual(self.launches, [webui.PASS])                          # lowered: nothing to start

    def test_right_now_over_the_defaults(self):
        """The user's request of 2026-12-14 (in place of "Max + the whole week"): limits that apply now,
        over the defaults, until you go back to them or, if you tick it, the weekly reset."""
        import time as _time
        path = self.root / "state" / "settings.json"
        form = {"t": self.site.token, "key": "right_now", "cap": "100", "week": "98", "nopace": "1", "reset": "1",
                "back": "/work"}
        self.assertEqual(self.request("POST", "/settings", form)[1], "/work?err=no_week")   # reset unknown
        self.assertFalse(path.exists())
        resets = _time.time() + 2 * 24 * 3600
        (self.root / "state").mkdir(exist_ok=True)
        (self.root / "state" / "usage.json").write_text(json.dumps({
            "five_hour": None, "seven_day": {"util": 60, "resets_at": resets, "status": "allowed"},
            "at": _time.time(), "source": "test"}), encoding="utf-8")
        path.write_text(json.dumps({"own_window_cap": 80, "weekly_ceiling": 90}), encoding="utf-8")
        self.assertIn("Use the whole week", self.request("GET", "/settings")[3])
        self.assertEqual(self.request("POST", "/settings", form)[1], "/work?done=right_now_on")
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["right_now"],
                         {"own_window_cap": 100, "weekly_ceiling": 98, "weekly_pace": False, "until": resets})
        q = self.site.config()["quota"]
        self.assertEqual((q["own_window_cap"], q["weekly_pace"], q["weekly_ceiling"]), (97, False, 98))
        page = self.request("GET", "/settings")[3]
        self.assertIn("Back to my defaults", page)
        self.assertIn("until the weekly reset", page)
        page = self.request("GET", "/")[3]                                    # the side panel
        self.assertIn("Right now: Max, week 98%, no pace line", page)
        self.assertIn("open now, no pace line", page)
        self.request("POST", "/settings", {"t": self.site.token, "key": "right_now_off", "back": "/work"})
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"own_window_cap": 80, "weekly_ceiling": 90})
        self.assertEqual(self.site.config()["quota"]["weekly_pace"], True)
        # until you go back, with any numbers
        self.request("POST", "/settings", {**form, "cap": "45", "week": "70", "nopace": "", "reset": ""})
        q = self.site.config()["quota"]
        self.assertEqual((q["own_window_cap"], q["weekly_ceiling"], q["weekly_pace"]), (45, 70, True))
        self.assertIn("until you go back to your defaults", self.request("GET", "/settings")[3])
        self.assertEqual(self.request("POST", "/settings", {**form, "week": "99"})[1], "/work?err=budget")

    def test_gemini_limits_on_settings(self):
        """NEXT-PLAN 6.4: Gemini's quota and agy's Claude group get the same controls as Claude's."""
        import time as _time
        path = self.root / "state" / "settings.json"
        (self.root / "state").mkdir(exist_ok=True)
        resets = _time.time() + 2 * 24 * 3600
        (self.root / "state" / "gemini_usage.json").write_text(json.dumps({
            "at": _time.time(), "weekly": {"used": 20.0, "resets_at": resets, "started": True},
            "five_hour": {"used": 0.0, "resets_at": 0, "started": False},
            "claude_group": {"weekly": {"used": 0.0, "resets_at": 0, "started": False}}}), encoding="utf-8")
        page = self.request("GET", "/settings")[3]
        self.assertIn("Gemini: its limits", page)
        self.assertIn("Claude in Antigravity: its limits", page)
        self.assertIn("Jobs on it now:</b> may start", page)
        base = {"t": self.site.token, "back": "/settings"}
        self.assertEqual(self.request("POST", "/settings", {**base, "key": "player_limit", "player": "gemini",
                                                            "field": "weekly_ceiling", "value": "15"})[1],
                         "/settings?done=player_limit")
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["players"]["gemini"], {"weekly_ceiling": 15})
        self.assertIn("at or above its ceiling (15%)", self.request("GET", "/settings")[3])
        for bad in ({"player": "gpt", "field": "weekly_ceiling", "value": "50"},
                    {"player": "gemini", "field": "five_hour_cap", "value": "5"},
                    {"player": "gemini", "field": "other", "value": "50"}):
            self.assertEqual(self.request("POST", "/settings", {**base, "key": "player_limit", **bad})[1],
                             "/settings?err=budget")
        self.assertEqual(self.request("POST", "/settings", {**base, "key": "player_right_now", "player": "gemini"})[1],
                         "/settings?done=player_right_now_on")
        rn = json.loads(path.read_text(encoding="utf-8"))["players"]["gemini"]["right_now"]
        self.assertEqual(rn, {"five_hour_cap": 100, "weekly_ceiling": 98, "weekly_pace": False, "until": resets})
        self.assertIn("Jobs on it now:</b> may start", self.request("GET", "/settings")[3])
        self.assertEqual(self.request("POST", "/settings", {**base, "key": "player_right_now", "player": "agy_claude"})[1],
                         "/settings?err=no_player_week")                     # its week hasn't started
        self.request("POST", "/settings", {**base, "key": "player_right_now_off", "player": "gemini"})
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["players"]["gemini"], {"weekly_ceiling": 15})

    def test_where_the_weekly_line_ends(self):
        """The user's requests of 2026-12-07 and 2026-12-14: the pace line ends at 98% by default, or at any
        number from 10 to 98."""
        import time as _time
        path = self.root / "state" / "settings.json"
        (self.root / "state").mkdir(exist_ok=True)
        (self.root / "state" / "usage.json").write_text(json.dumps({
            "five_hour": None, "seven_day": {"util": 30, "resets_at": _time.time() + 2 * 24 * 3600,
                                             "status": "allowed"},
            "at": _time.time(), "source": "test"}), encoding="utf-8")
        page = self.request("GET", "/settings")[3]
        self.assertIn("98%: nearly all of it ✓", page)
        self.assertIn("99–100%: idle runs never use this", page)
        form = {"t": self.site.token, "key": "weekly_ceiling", "value": "90", "back": "/"}
        self.assertEqual(self.request("POST", "/settings", form)[1], "/?done=top")
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"weekly_ceiling": 90})
        self.assertEqual(self.site.config()["quota"]["weekly_ceiling"], 90)
        page = self.request("GET", "/settings?done=top")[3]
        self.assertIn("90%: keeps the last 10% for you ✓", page)
        self.assertIn("91–100%: idle runs never use this", page)
        self.request("POST", "/settings", {**form, "value": "75"})                 # any number
        self.assertEqual(self.site.config()["quota"]["weekly_ceiling"], 75)
        self.assertEqual(self.request("POST", "/settings", {**form, "value": "99"})[1], "/?err=budget")
        self.assertEqual(self.site.config()["quota"]["weekly_ceiling"], 75)
        (self.root / "state" / "keep_going.json").write_text('{"throwaway-test-idea": {}}', encoding="utf-8")
        self.assertEqual(self.request("POST", "/settings", {**form, "value": "98"})[1], "/?done=top_now")
        self.assertEqual(self.launches, [webui.PASS])                          # raised: a waiting build goes on

    def test_separate_choices_for_the_day_and_the_night(self):
        """The user's request of 2026-12-05: a choice by day and one at night."""
        path = self.root / "state" / "settings.json"
        (self.root / "state").mkdir(exist_ok=True)
        path.write_text(json.dumps({"start_windows": True, "own_window_cap": 100}), encoding="utf-8")
        page = self.request("GET", "/settings")[3]
        self.assertIn("<b>By day (08:00–23:00)", page)
        self.assertIn("<b>At night (23:00–08:00)", page)
        self.assertIn("the same as by day until you pick one for the night", page)
        form = {"t": self.site.token, "key": "own_window_cap", "value": "30", "back": "/work"}
        self.assertEqual(self.request("POST", "/settings", form)[1], "/work?done=cap")
        self.assertEqual(self.request("POST", "/settings", {**form, "value": "100", "period": "night"})[1],
                         "/work?done=night_cap")
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")),
                         {"start_windows": True, "own_window_cap": 30, "night_own_window_cap": 100})
        page = self.request("GET", "/settings?done=night_cap")[3]
        self.assertIn("Saved: at night, idle runs now use this much", page)
        self.assertNotIn("the same as by day", page)
        self.assertEqual(page.count("All of it ✓"), 1)
        self.assertEqual(page.count("30%: leaves 70% for you ✓"), 1)
        # the night hours
        hours = {"t": self.site.token, "key": "night_hours", "start": "00:30", "end": "07:00", "back": "/work"}
        self.assertEqual(self.request("POST", "/settings", hours)[1], "/work?done=night_hours")
        self.assertIn("<b>At night (00:30–07:00)", self.request("GET", "/settings")[3])
        self.assertEqual(self.request("POST", "/settings", {**hours, "end": "00:30"})[1], "/work?err=night_hours")
        self.assertEqual(self.request("POST", "/settings", {**hours, "start": "7pm"})[1], "/work?err=night_hours")
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["night_start"], "00:30")

    def test_last_and_next_check_times(self):
        """The user's request of 2026-12-04: say when the 15-minute check last ran and when it runs next."""
        import time as _time
        now = self.building(five=10, seven=5)
        checks = self.root / "state" / "checks.json"
        checks.write_text(json.dumps({"scheduled": now - 7 * 60, "last": now - 60}), encoding="utf-8")
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn(f"the last check was at {webui.hm(now - 7 * 60)} (7 min ago)", page)
        self.assertIn(f"the next is due at about {webui.hm(now + 8 * 60)} (in 8 min)", page)
        self.assertIn("Every 15 minutes:", self.request("GET", "/activity")[3])
        self.assertIn(f"Next check at {webui.hm(now + 8 * 60)}.", self.request("GET", "/")[3])   # side panel
        checks.write_text(json.dumps({"scheduled": now - 40 * 60}), encoding="utf-8")
        self.assertIn("the next one is overdue", self.request("GET", "/idea/throwaway-test-idea")[3])
        # the PC slept; unlocking it ran a wake check, so the 15-minute grid is simply going on
        checks.write_text(json.dumps({"scheduled": now - 40 * 60, "last": now - 2 * 60, "last_by": "wake"}),
                          encoding="utf-8")
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn(f"an extra check ran at {webui.hm(now - 2 * 60)} (2 min ago) when you logged on, unlocked "
                      "or woke the PC", page)
        self.assertIn(f"the next is due at about {webui.hm(now + 5 * 60)} (in 5 min)", page)
        self.assertNotIn("overdue", page)
        # while a run works, the scheduled task skips its triggers: the next check is the next grid point
        last, due = webui.next_check(self.site, _time.time(), running=True)
        self.assertAlmostEqual(due - last, 45 * 60, delta=1)
        # 2026-12-07: a long build pass (10:21-10:54) made the task skip 10:36 and 10:51; after it ends
        # the next check is the first grid point after its end, not "overdue"
        checks.write_text(json.dumps({"scheduled": now - 33 * 60, "busy_until": now - 2 * 60,
                                      "last": now - 2 * 60, "last_by": "ui"}), encoding="utf-8")
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn(f"the next is due at about {webui.hm(now + 12 * 60)} (in 12 min)", page)
        self.assertNotIn("overdue", page)
        # ...but if that grid point passed too, it is overdue after all
        checks.write_text(json.dumps({"scheduled": now - 60 * 60, "busy_until": now - 35 * 60}), encoding="utf-8")
        self.assertIn("the next one is overdue", self.request("GET", "/idea/throwaway-test-idea")[3])

    def test_what_it_is_doing_now(self):
        """The user's request of 2026-12-04: see whether a run is really working, without asking Claude."""
        import os
        import time as _time
        state = self.root / "state"
        state.mkdir(exist_ok=True)
        self.assertIn("Nothing is running.", self.request("GET", "/activity")[3])
        self.assertIn("All quiet<small>", self.request("GET", "/activity")[3])        # side panel
        started = _time.time() - 300
        (state / "lock.json").write_text(json.dumps({"pid": os.getpid(), "started": started - 5,
                                                     "task": "Throwaway: brief for step 02"}), encoding="utf-8")
        self.assertIn("deciding what to do next", self.request("GET", "/activity")[3])
        log = self.root / "logs" / "run.jsonl"
        log.parent.mkdir()
        cwd = str(self.item)
        events = [
            {"t": 0.5, "msg": {"type": "system", "subtype": "init"}},
            {"t": 2, "msg": {"type": "rate_limit_event", "rate_limit_info": {
                "unifiedWindows": {"five_hour": {"utilization": 0.12}}}}},
            {"t": 3, "msg": {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "Read", "input": {"file_path": cwd + "\\PLAN.md"}}]}}},
            {"t": 4, "msg": {"type": "assistant", "message": {"content": [
                {"type": "text", "text": "Reading the plan before writing the brief."}]}}},
            {"t": 5, "msg": {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "Write", "input": {"file_path": cwd + "/steps/02-brief.md",
                                                                "content": "SECRET CONTENT"}}]}}},
            {"t": 290, "msg": {"type": "system", "subtype": "thinking_tokens", "estimated_tokens": 35000}},
        ]
        log.write_text("\n".join(json.dumps(e) for e in events) + "\n{\"t\": 291, \"msg\"", encoding="utf-8")
        (state / "current_run.json").write_text(json.dumps({
            "log": str(log), "started": started, "cwd": cwd, "model": "opus", "effort": "high",
            "max_thinking_tokens": 60000}), encoding="utf-8")
        page = self.request("GET", "/activity")[3]
        self.assertIn("Throwaway: brief for step 02", page)
        self.assertIn("<b>Thinking:</b> about 35,000 tokens", page)
        self.assertIn("stopped automatically at 60,000", page)               # past half the limit
        self.assertIn("Reading the plan before writing the brief.", page)
        self.assertIn("<code>steps/02-brief.md</code>", page)                 # shortened to the item folder
        self.assertIn("<code>PLAN.md</code>", page)
        self.assertIn("5-hour usage at its last reading: 12%", page)
        self.assertNotIn("SECRET CONTENT", page)                              # never file contents
        side = self.request("GET", "/work")[3]                              # the side panel, on every page
        self.assertIn("thinking (35,000 tokens)", side)
        self.assertIn("<b>Throwaway</b>", side)          # the item; real titles add the step
        live = self.request("GET", "/live/side?here=/work")[3]               # what the script fetches
        self.assertIn("thinking (35,000 tokens)", live)
        self.assertIn('name="back" value="/work"', live)
        self.assertIn("A run is working right now", self.request("GET", "/idea/throwaway-test-idea")[3])
        (state / "current_run.json").write_text(json.dumps({
            "log": str(log), "started": _time.time() - 900, "cwd": cwd}), encoding="utf-8")
        self.assertIn("deciding what to do next", self.request("GET", "/activity")[3])   # left over from an old run
        (state / "current_run.json").write_text(json.dumps({
            "log": str(log), "started": started - 400, "cwd": cwd}), encoding="utf-8")
        (state / "lock.json").write_text(json.dumps({"pid": os.getpid(), "started": started - 405}),
                                         encoding="utf-8")
        self.assertIn("No sign of life for", self.request("GET", "/activity")[3])      # last event long ago

    def test_only_approved_proposals_can_be_built_whole(self):
        form = {"t": self.site.token, "slug": "throwaway-test-idea", "on": "1"}
        self.assertEqual(self.request("POST", "/keep-going", form)[1], "/?err=notapproved")
        self.assertEqual(self.request("POST", "/keep-going", {**form, "slug": "../x"})[1], "/?err=notapproved")
        self.assertEqual((self.launches, self.keep_going_file()), ([], {}))

    def test_approve_then_plan_or_build_whole(self):
        import shutil
        shutil.rmtree(self.item)                                            # not started yet
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        form = {"t": self.site.token, "h": self.form_hash(page), "action": "APPROVED", "note": "",
                "then": "plan"}
        location = self.request("POST", "/proposals/throwaway-test-idea.md", form)[1]
        self.assertTrue(location.endswith("done=APPROVED_plan"))
        self.assertEqual(self.launches, [webui.one_run("execute", "throwaway-test-idea")])
        self.site.launched = 0
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        self.assertIn("Say what it should become now", page)              # what you get comes before the plan
        self.assertIn("Build the whole project", page)
        self.set_status("PROPOSED")
        page = self.request("GET", "/idea/throwaway-test-idea")[3]
        form = {**form, "h": self.form_hash(page), "then": "all"}
        self.assertTrue(self.request("POST", "/proposals/throwaway-test-idea.md", form)[1].endswith("done=APPROVED_all"))
        self.assertEqual(self.launches[-1], webui.PASS)
        self.assertIn("throwaway-test-idea", self.keep_going_file())

    def test_pause_and_resume(self):
        status, location, _, _ = self.request("POST", "/pause", {"t": self.site.token, "on": "1", "back": "/ideas"})
        self.assertEqual((status, location), (303, "/ideas?done=paused"))
        self.assertTrue((self.root / "PAUSE").exists())
        self.assertIn("Paused: resume", self.request("GET", "/")[3])
        self.assertEqual(self.launches, [])                                # pausing starts nothing
        location = self.request("POST", "/pause", {"t": self.site.token, "on": "0", "back": "//evil.example"})[1]
        self.assertFalse((self.root / "PAUSE").exists())
        self.assertEqual(location, "/?done=resumed_now")                   # resuming acts at once:
        self.assertEqual(self.launches, [webui.PASS])                               # a scheduler pass started
        self.site.launched = 0
        self.assertEqual(self.request("POST", "/pause", {"t": "x", "on": "1"})[1], "/?err=stale")
        self.assertFalse((self.root / "PAUSE").exists())

    def test_live_parts(self):
        """The side panel and the changing parts of a page update through the app's own small script
        (agreed 2026-12-07); nothing else may run or be fetched."""
        status, _, csp, page = self.request("GET", "/")
        self.assertIn('<script src="/static/live.js" defer></script>', page)
        self.assertIn("script-src 'self'", csp)
        self.assertIn("connect-src 'self'", csp)
        self.assertNotIn("<script>", page)                                   # no inline script
        self.assertNotIn('http-equiv="refresh"', page)                       # nothing wipes what you type
        for part in ('data-live="side"', 'data-live="home"'):
            self.assertIn(part, page)
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request("GET", "/static/live.js")
        r = conn.getresponse()
        self.assertEqual((r.status, r.getheader("Content-Type")), (200, "text/javascript; charset=utf-8"))
        self.assertIn('fetch("/live/"', r.read().decode("utf-8"))
        conn.close()
        for name in ("side", "home", "activity", "work"):
            self.assertEqual(self.request("GET", f"/live/{name}?here=/x")[0], 200, name)
        self.assertEqual(self.request("GET", "/live/nope")[0], 404)
        side = self.request("GET", "/live/side?here=//evil.example")[3]
        self.assertIn('name="back" value="/"', side)                         # only this app's pages
        self.assertIn("Needs you", self.request("GET", "/live/home")[3])
        self.assertNotIn("<html", self.request("GET", "/live/home")[3])      # a part, not a page

    def test_pictures_of_the_look_beside_the_guide_book(self):
        """The user's request of 2026-12-07: approve how an app will look, from pictures, with its guide."""
        import lab
        self.set_status("APPROVED")
        (self.item / "GUIDE.md").write_text("# Guide: T\n", encoding="utf-8")
        lab.guide_agreed(self.item, approved=False)
        self.assertNotIn('class="mock"', self.request("GET", "/idea/throwaway-test-idea?tab=guide")[3])
        design = self.item / "design"
        design.mkdir()
        png = b"\x89PNG\r\n\x1a\nfake"
        for name in ("mock-desktop.png", "mock-phone.png"):
            (design / name).write_bytes(png)
        (design / "mock.html").write_text("<script>x</script>", encoding="utf-8")
        (self.item / "DESIGN.md").write_text("# Design: T\n", encoding="utf-8")
        page = self.request("GET", "/idea/throwaway-test-idea?tab=guide")[3]
        self.assertIn('src="/raw/lab/throwaway-test-idea/design/mock-desktop.png?v=', page)
        self.assertIn("On a phone", page)
        self.assertIn('href="/file/lab/throwaway-test-idea/DESIGN.md"', page)
        self.assertEqual(self.raw("/raw/lab/throwaway-test-idea/design/mock-phone.png")[:2], (200, "image/png"))
        for path in ("/raw/lab/throwaway-test-idea/design/mock.html", "/raw/lab/throwaway-test-idea/DESIGN.md"):
            self.assertEqual(self.raw(path)[0], 404, path)                 # only the runner's pictures

    def test_appearance(self):
        """Light or dark pages (2026-12-07): by default they follow the night hours."""
        path = self.root / "state" / "settings.json"
        (self.root / "state").mkdir(exist_ok=True)
        page = self.request("GET", "/settings")[3]
        self.assertIn("Follow my night hours ✓", page)
        form = {"t": self.site.token, "key": "appearance", "value": "night", "back": "/settings"}
        self.assertEqual(self.request("POST", "/settings", form)[1], "/settings?done=look_night")
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"appearance": "night"})
        page = self.request("GET", "/")[3]
        self.assertIn('<html lang="en">', page)
        self.assertIn('data-theme="night"', page)                            # for the script's refresh
        self.request("POST", "/settings", {**form, "value": "day"})
        self.assertIn('<html lang="en" class="day">', self.request("GET", "/")[3])
        self.assertEqual(self.request("POST", "/settings", {**form, "value": "pink"})[0], 404)
        self.assertEqual(self.request("POST", "/settings", {**form, "t": "old"})[1], "/settings?err=stale")
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"appearance": "day"})

    def test_cost_at_api_prices(self):
        """The user's request of 2026-12-07: roughly what the work costs, next to the weekly usage."""
        import time as _time
        (self.root / "state").mkdir(exist_ok=True)
        now = _time.time()
        runs = [{"id": "a", "kind": "execute", "title": "Throwaway: step 02", "file": "lab/throwaway-test-idea",
                 "started": now - 3600, "cost_usd": 2.5},
                {"id": "b", "kind": "propose", "title": "x", "file": "throwaway-test-idea.md",
                 "started": now - 7200, "cost_usd": 0.75}]
        (self.root / "state" / "runs.json").write_text(json.dumps(runs), encoding="utf-8")
        page = self.request("GET", "/")[3]
        self.assertIn("Cost this week <b>$3.25</b>", page)                   # the side panel
        self.assertIn('href="/activity#cost"', page)
        page = self.request("GET", "/activity")[3]
        self.assertIn('id="cost"', page)
        self.assertIn("Building steps and reports", page)
        self.assertIn("Writing and revising proposals", page)
        self.assertIn("Building_Acc folder is never opened", page)
        self.assertIn('<a href="/idea/throwaway-test-idea">Throwaway test idea</a> $3.25', page)
        self.set_status("APPROVED")
        self.assertIn("$3.25", self.request("GET", "/idea/throwaway-test-idea")[3])   # its own cost card

    def test_gemini_quota_in_the_side_panel(self):
        import time as _time
        (self.root / "state").mkdir(exist_ok=True)
        now = _time.time()
        self.assertNotIn("Gemini this week", self.request("GET", "/")[3])      # no reading: nothing shown
        (self.root / "state" / "gemini_usage.json").write_text(json.dumps({
            "at": now - 60, "models": "Gemini 4 Neon",
            "weekly": {"used": 38.0, "resets_at": now + 3 * 86400, "started": True},
            "five_hour": {"used": 0.0, "resets_at": now + 5 * 3600, "started": False}}), encoding="utf-8")
        page = self.request("GET", "/")[3]
        self.assertIn("Gemini this week <b>38%</b>", page)
        self.assertIn("No 5-hour window running.", page)
        self.assertIn('<div class="wk"', page)
        page = self.request("GET", "/activity")[3]
        self.assertIn('id="gemini"', page)
        self.assertIn('<div class="week">', page)
        self.assertIn("← pace line now", page)
        self.assertIn("Gemini app", page)
        settings_page = self.request("GET", "/settings")[3]
        self.assertIn('<div class="week">', settings_page)
        self.assertIn("← pace line now", settings_page)

    def test_home_has_the_new_idea_box(self):
        page = self.request("GET", "/")[3]
        self.assertIn('<form class="compose" method="post" action="/ideas">', page)
        self.assertIn("things need you.", page)

    def test_next_up_has_one_do_it_now(self):
        page = self.request("GET", "/")[3]
        self.assertIn("Next up", page)
        self.assertEqual(page.count('action="/run"'), 1)                     # on the first task only
        self.assertIn("Write this proposal now", page)

    def test_about_you(self):
        """About you moved from the Profile tab into Settings, and can be edited there."""
        about = self.root / "ideas" / "about-me.md"
        page = self.request("GET", "/settings")[3]
        h = re.search(r'name="key" value="about"><input type="hidden" name="h" value="([0-9a-f]+)"', page).group(1)
        form = {"t": self.site.token, "key": "about", "h": h, "text": "I study engineering.\r\nI like Python."}
        self.assertEqual(self.request("POST", "/settings", form)[1], "/settings?done=about#you")
        self.assertEqual(about.read_text(encoding="utf-8"), "I study engineering.\nI like Python.\n")
        status, _, _, page = self.request("POST", "/settings", {**form, "text": "Newer text"})
        self.assertEqual(status, 409)                                         # changed since: refused
        self.assertIn("Newer text", page)                                     # and the text is kept
        self.assertEqual(self.request("POST", "/settings", {**form, "t": "old", "text": "Kept"})[0], 403)
        self.assertEqual(about.read_text(encoding="utf-8"), "I study engineering.\nI like Python.\n")

    def test_job_players_settings_and_idea(self):
        """Settings and an approved idea's Rules tab can pick Claude / Gemini / low per job."""
        page = self.request("GET", "/settings")[3]
        self.assertIn("Who does each job", page)
        self.assertIn("Gemini 4 Neon", page)
        self.assertIn("Gemini 4 Hydrogen", page)
        base = {"t": self.site.token, "back": "/settings", "key": "job_players"}
        self.assertEqual(self.request("POST", "/settings", {**base, "job_plan": "gemini", "job_step": "low"})[1],
                         "/settings?done=players_saved")
        saved = json.loads((self.root / "state" / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["job_players"], {"plan": "gemini", "step": "low"})

        self.set_status("APPROVED")
        item_dir = self.root / "lab" / "throwaway-test-idea"
        item_dir.mkdir(parents=True, exist_ok=True)
        (item_dir / "item.json").write_text(json.dumps({"slug": "throwaway-test-idea", "kind": "app"}), encoding="utf-8")
        (item_dir / "PROGRESS.md").write_text("# Progress\n\nState: ACTIVE\n\n## Steps\n- [ ] 01. Do it\n",
                                              encoding="utf-8")
        rules_page = self.request("GET", "/idea/throwaway-test-idea?tab=rules")[3]
        self.assertIn("Who does each job", rules_page)
        self.assertIn("/work/throwaway-test-idea/players", rules_page)
        self.assertEqual(self.request("POST", "/work/throwaway-test-idea/players",
                                      {"t": self.site.token, "job_step": "gemini", "job_plan": ""})[1],
                         "/idea/throwaway-test-idea?tab=rules&done=idea_players_saved")
        idea_saved = json.loads((item_dir / "players.json").read_text(encoding="utf-8"))
        self.assertEqual(idea_saved, {"step": "gemini"})


if __name__ == "__main__":
    unittest.main()
