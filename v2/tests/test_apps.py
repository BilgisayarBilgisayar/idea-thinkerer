"""Apps and projects.toml: store\\apps.py (G2 brief, step 06). Fixtures are built here, in temporary
folders, shaped after v1's test_rules and test_intake fixtures."""
import support  # noqa: F401

import difflib
import json
import tomllib
import unittest
from pathlib import Path
from typing import Any

from thinkerer.context import Context
from thinkerer.store import apps, files
from thinkerer.store.apps import AppError

TOML = (
    "# Projects the scheduler may work on.\r\n"
    "[projects.Building_Acc]\r\n"
    'path = "C:\\\\Projects\\\\Building_Acc"\r\n'
    'privacy = "strict"                 # sensor data must never be read\r\n'
    "extra_deny = []\r\n"
    "\r\n"
    "# The piano one.\r\n"
    "[projects.piano-practice]\r\n"
    'path = "C:\\\\Projects\\\\piano-practice"\r\n'
    "sites = [\r\n"
    '    "old.org",\r\n'
    '    "x.org",\r\n'
    "]\r\n"
    "extra_deny = []\r\n"
)


def make_ctx(base: Path, toml: bytes | str | None = None) -> Context:
    data = base / "data"
    data.mkdir()
    ctx = Context(data=data, code=base / "code", config={}, settings={}, projects={},
                  clock=support.fixed_clock())
    if toml is not None:
        raw = toml.encode("utf-8") if isinstance(toml, str) else toml
        (data / "projects.toml").write_bytes(raw)
        ctx.projects = apps.read_projects(ctx)
    return ctx


def toml_file(ctx: Context) -> Path:
    return ctx.data / "projects.toml"


def project(ctx: Context, name: str) -> Any:
    with open(toml_file(ctx), "rb") as f:
        text = f.read().decode("utf-8").removeprefix("\ufeff")
    return tomllib.loads(text)["projects"].get(name)


def make_app(ctx: Context, name: str, **extra: Any) -> None:
    folder = ctx.projects_dir / name
    folder.mkdir(parents=True, exist_ok=True)
    data = {"name": name, "title": name.title(), "kind": "built_here", "created": 1765000000.0,
            "from": ["a-stem"], "folder": None, "picture": "film", **extra}
    (folder / "app.json").write_text(json.dumps(data), encoding="utf-8")


class SetProjectValue(unittest.TestCase):
    def test_keeps_the_rest_of_the_file(self):
        """F002: one key changes; comments, other lines and the CRLF stay; a multi-line array is replaced whole."""
        with support.temp_root() as base:
            ctx = make_ctx(base, TOML)
            apps.set_project_value(ctx, "Building_Acc", "tools", ["matlab"])
            apps.set_project_value(ctx, "Building_Acc", "privacy", "strict")
            apps.set_project_value(ctx, "piano-practice", "sites", ["a.org", "*.b.org"])
            apps.set_project_value(ctx, "piano-practice", "commands", False)
            raw = toml_file(ctx).read_bytes().decode("utf-8")
            self.assertNotIn("\n", raw.replace("\r\n", ""))
            self.assertIn('privacy = "strict"                 # sensor data must never be read\r\n', raw)
            self.assertIn("# The piano one.", raw)
            self.assertNotIn("old.org", raw)
            self.assertEqual(project(ctx, "Building_Acc")["tools"], ["matlab"])
            self.assertEqual(project(ctx, "piano-practice"),
                             {"path": "C:\\Projects\\piano-practice", "sites": ["a.org", "*.b.org"],
                              "extra_deny": [], "commands": False})
            self.assertEqual(ctx.projects["piano-practice"]["commands"], False)       # refreshed

    def test_a_missing_key_is_added_after_the_last_key(self):
        """F002: a new key goes after the section's last key line, not after its blank line or the next section."""
        with support.temp_root() as base:
            ctx = make_ctx(base, TOML)
            apps.set_project_value(ctx, "Building_Acc", "commands", True)
            lines = toml_file(ctx).read_bytes().decode("utf-8").split("\r\n")
            self.assertEqual(lines[lines.index("extra_deny = []") + 1], "commands = true")

    def test_only_that_line_changes(self):
        """F002: a diff of the file shows the one changed line and nothing else."""
        with support.temp_root() as base:
            ctx = make_ctx(base, TOML)
            before = toml_file(ctx).read_text(encoding="utf-8").splitlines()
            apps.set_project_value(ctx, "Building_Acc", "privacy", "normal")
            after = toml_file(ctx).read_text(encoding="utf-8").splitlines()
            changes = [x for x in difflib.unified_diff(before, after, lineterm="", n=0)
                       if x[:1] in "+-" and x[:3] not in ("+++", "---")]
            self.assertEqual(len(changes), 2)
            self.assertTrue(changes[0].startswith('-privacy = "strict"'))

    def test_lf_and_bom_are_kept(self):
        """F002: an LF file stays LF and a BOM stays in the written bytes (tomllib is given none)."""
        with support.temp_root() as base:
            ctx = make_ctx(base, b"\xef\xbb\xbf" + TOML.replace("\r\n", "\n").encode("utf-8"))
            apps.set_project_value(ctx, "piano-practice", "privacy", "strict")
            raw = toml_file(ctx).read_bytes()
            self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
            self.assertNotIn(b"\r", raw)
            self.assertEqual(project(ctx, "piano-practice")["privacy"], "strict")

    def test_an_unknown_project_or_missing_file_is_refused(self):
        """F002: an unknown project, or no projects.toml, raises AppError and writes nothing."""
        with support.temp_root() as base:
            ctx = make_ctx(base, TOML)
            before = toml_file(ctx).read_bytes()
            with self.assertRaisesRegex(AppError, "isn't in projects.toml"):
                apps.set_project_value(ctx, "nope", "commands", False)
            self.assertEqual(toml_file(ctx).read_bytes(), before)
        with support.temp_root() as base:
            ctx = make_ctx(base)
            with self.assertRaisesRegex(AppError, "isn't there"):
                apps.set_project_value(ctx, "x", "commands", False)
            self.assertFalse(toml_file(ctx).exists())

    def test_a_value_that_does_not_read_back_leaves_the_file(self):
        """F002: a result that doesn't read back as given (here a dotted-key section) refuses, byte for byte."""
        odd = '[projects.odd]\npath = "x"\ncolors.sky = "blue"\n'
        with support.temp_root() as base:
            ctx = make_ctx(base, odd)
            before = toml_file(ctx).read_bytes()
            with self.assertRaises(AppError):
                apps.set_project_value(ctx, "odd", "colors", "red")      # would define colors twice
            self.assertEqual(toml_file(ctx).read_bytes(), before)
            with self.assertRaises(AppError):
                apps.set_project_value(ctx, "odd", "bad key", "red")
            self.assertEqual(toml_file(ctx).read_bytes(), before)

    def test_a_comment_after_a_value_that_holds_a_hash_is_kept(self):
        """F002 (group check N1): the comment begins at the first `#` with a whole value before it."""
        with support.temp_root() as root:
            files.write_text(root / "projects.toml", "[projects.a]\npath = 'C:/c#/x'  # my C# work\n")
            ctx = Context(data=root, code=support.CODE, config={}, settings={}, projects={}, clock=support.fixed_clock())
            apps.set_project_value(ctx, "a", "path", "C:/new#/x")
            text = (root / "projects.toml").read_text(encoding="utf-8")
            self.assertIn("# my C# work", text)
            self.assertEqual(apps.read_projects(ctx)["a"], {"path": "C:/new#/x"})

    def test_a_comment_after_a_value_that_is_not_one_is_not_kept(self):
        """F002: a `#` inside a string isn't a comment: the line is replaced whole."""
        with support.temp_root() as base:
            ctx = make_ctx(base, '[projects.p]\npath = "a#b"\n')
            apps.set_project_value(ctx, "p", "path", "c")
            self.assertEqual(toml_file(ctx).read_text(encoding="utf-8"), '[projects.p]\npath = "c"\n')


class AddProject(unittest.TestCase):
    def test_appends_one_section_and_nothing_else(self):
        """add_project: the diff is only added lines, the CRLF is kept, the table is refreshed."""
        with support.temp_root() as base:
            ctx = make_ctx(base, TOML)
            before = toml_file(ctx).read_text(encoding="utf-8").splitlines()
            apps.add_project(ctx, "new-app", {"path": "C:\\Projects\\new-app", "extra_deny": [],
                                              "from_app": True}, "Added from the app.")
            raw = toml_file(ctx).read_bytes().decode("utf-8")
            self.assertNotIn("\n", raw.replace("\r\n", ""))
            after = raw.splitlines()
            diff = [x for x in difflib.ndiff(before, after) if x[:1] in "+-"]
            self.assertTrue(diff and all(x[0] == "+" for x in diff), diff)
            self.assertEqual(project(ctx, "new-app"),
                             {"path": "C:\\Projects\\new-app", "extra_deny": [], "from_app": True})
            self.assertIn("new-app", ctx.projects)
            self.assertIn("# Added from the app.", after)

    def test_a_path_with_a_quote_reads_back(self):
        """add_project writes strings with JSON quoting, so a path holding ' is kept."""
        with support.temp_root() as base:
            ctx = make_ctx(base, TOML)
            apps.add_project(ctx, "quoted", {"path": "C:\\Projects\\Ali's app"}, "x")
            self.assertEqual(project(ctx, "quoted")["path"], "C:\\Projects\\Ali's app")

    def test_a_missing_file_is_made_and_a_bom_is_kept(self):
        """add_project makes projects.toml when there is none, and keeps a BOM when there is one."""
        with support.temp_root() as base:
            ctx = make_ctx(base)
            apps.add_project(ctx, "first", {"path": "C:\\a"}, "c")
            self.assertEqual(project(ctx, "first")["path"], "C:\\a")
        with support.temp_root() as base:
            ctx = make_ctx(base, b"\xef\xbb\xbf" + TOML.encode("utf-8"))
            apps.add_project(ctx, "second", {"path": "C:\\b"}, "c")
            self.assertTrue(toml_file(ctx).read_bytes().startswith(b"\xef\xbb\xbf"))
            self.assertEqual(project(ctx, "second")["path"], "C:\\b")

    def test_a_taken_name_in_another_case_is_refused(self):
        """add_project refuses a name already registered, in any case, and a bad name."""
        with support.temp_root() as base:
            ctx = make_ctx(base, TOML)
            before = toml_file(ctx).read_bytes()
            for name in ("building_acc", "Building_Acc", "con", "..", "a b", "x" * 65, ""):
                with self.assertRaises(AppError, msg=name):
                    apps.add_project(ctx, name, {"path": "C:\\z"}, "c")
            self.assertEqual(toml_file(ctx).read_bytes(), before)

    def test_another_spelling_of_a_folder_name_is_refused_but_its_own_is_allowed(self):
        """An app folder spelled Foo can be registered as Foo (the approval flow) but not as foo."""
        with support.temp_root() as base:
            ctx = make_ctx(base, TOML)
            make_app(ctx, "Foo")
            with self.assertRaises(AppError):
                apps.add_project(ctx, "foo", {"path": "C:\\foo"}, "c")
            apps.add_project(ctx, "Foo", {"path": "C:\\foo"}, "c")
            self.assertIn("Foo", apps.read_projects(ctx))

    def test_a_sibling_path_is_not_already_registered(self):
        """Finding 15: C:\\x\\app-old doesn't make C:\\x\\app registered; the same path in another case does."""
        with support.temp_root() as base:
            ctx = make_ctx(base, TOML)
            apps.add_project(ctx, "one", {"path": str(base / "x" / "app-old")}, "c")
            apps.add_project(ctx, "two", {"path": str(base / "x" / "app")}, "c")
            with self.assertRaisesRegex(AppError, "already registered as two"):
                apps.add_project(ctx, "three", {"path": str(base / "x" / "app") + "\\"}, "c")
            with self.assertRaisesRegex(AppError, "already registered"):
                apps.add_project(ctx, "four", {"path": str(base / "x" / "APP")}, "c")

    def test_no_injection_through_comment_path_or_key(self):
        """A comment's line breaks can't start a new line; a path with \\r, \\n or NUL, or a bad key, is refused."""
        with support.temp_root() as base:
            ctx = make_ctx(base, TOML)
            apps.add_project(ctx, "safe", {"path": "C:\\s"}, "hi\r\n[projects.evil]\npath = 'x'")
            self.assertNotIn("evil", apps.read_projects(ctx))
            before = toml_file(ctx).read_bytes()
            for fields in ({"path": "C:\\a\nb"}, {"path": "C:\\a\rb"}, {"path": "C:\\a\x00b"},
                           {"path": "C:\\q", "bad key": "1"}, {"path": "C:\\q", "k=v\n[x]": "1"}):
                with self.assertRaises(AppError, msg=str(fields)):
                    apps.add_project(ctx, "other", fields, "c")
            self.assertEqual(toml_file(ctx).read_bytes(), before)

    def test_a_broken_file_is_not_added_to(self):
        """add_project on a projects.toml that doesn't parse refuses and leaves it."""
        with support.temp_root() as base:
            ctx = make_ctx(base, "[projects\n")
            with self.assertRaises(AppError):
                apps.add_project(ctx, "x", {"path": "C:\\a"}, "c")
            self.assertEqual(toml_file(ctx).read_bytes(), b"[projects\n")


class Names(unittest.TestCase):
    def test_valid_name(self):
        """v1's intake rules: letters, digits, - and _ up to 64, no reserved device name, no dots."""
        for good in ("my-app", "A", "a_b", "9lives", "x" * 64, "Building_Acc"):
            self.assertTrue(apps.valid_name(good), good)
        for bad in ("..", ".", "", "-a", "_a", "_claude", "a b", "a.b", "a/b", "x" * 65, "con", "CON",
                    "Nul", "com1", "LPT9", "com0", "lpt0", "é"):
            self.assertFalse(apps.valid_name(bad), bad)

    def test_taken_names_come_from_folders_toml_and_copies(self):
        """taken_names: projects\\*\\, projects.toml and copies\\*\\, keyed without case."""
        with support.temp_root() as base:
            ctx = make_ctx(base, TOML)
            (ctx.projects_dir / "Alpha").mkdir(parents=True)
            (ctx.copies / "Beta").mkdir(parents=True)
            (ctx.projects_dir / "file.txt").write_text("x", encoding="utf-8")
            self.assertEqual(apps.taken_names(ctx),
                             {"alpha": "Alpha", "beta": "Beta", "building_acc": "Building_Acc",
                              "piano-practice": "piano-practice"})

    def test_name_from_title(self):
        """name_from_title: the slug, "app" when empty, -app after a reserved name, -2, -3 until free."""
        with support.temp_root() as base:
            ctx = make_ctx(base, TOML)
            self.assertEqual(apps.name_from_title("Watch Companion: movies", ctx), "watch-companion")
            for title in ("", "   ", "!!!", "???: ???", "çğ"):
                self.assertEqual(apps.name_from_title(title, ctx), "app" if title != "çğ" else "cg", title)
            self.assertEqual(apps.name_from_title("Con", ctx), "con-app")
            self.assertEqual(apps.name_from_title("COM1", ctx), "com1-app")
            self.assertEqual(apps.name_from_title("Piano Practice", ctx), "piano-practice-2")
            self.assertEqual(apps.name_from_title("Building Acc", ctx), "building-acc")
            (ctx.projects_dir / "Alpha").mkdir(parents=True)
            (ctx.copies / "alpha-2").mkdir(parents=True)
            self.assertEqual(apps.name_from_title("alpha", ctx), "alpha-3")
            long = apps.name_from_title("word " * 40 + ": x", ctx)
            self.assertTrue(apps.valid_name(long))

    def test_app_dir_refuses_names_that_leave_projects(self):
        """app_dir: a name with a separator, .. or a drive is an AppError; _claude is fine."""
        with support.temp_root() as base:
            ctx = make_ctx(base)
            for bad in ("..", ".", "", "a/b", "a\\b", "C:x", " a"):
                with self.assertRaises(AppError, msg=bad):
                    apps.app_dir(ctx, bad)
            self.assertEqual(apps.app_dir(ctx, "_claude"), ctx.projects_dir / "_claude")


class ReadProjects(unittest.TestCase):
    def test_missing_broken_or_bom(self):
        """read_projects gives {} for a missing, broken or non-table file, and reads a BOM file;
        projects_problem says why."""
        with support.temp_root() as base:
            ctx = make_ctx(base)
            self.assertEqual((apps.read_projects(ctx), apps.projects_problem(ctx)), ({}, None))
            for raw in (b"[projects\n", b"projects = 5\n", b"\xff\xfe\x00"):
                toml_file(ctx).write_bytes(raw)
                self.assertEqual(apps.read_projects(ctx), {})
                self.assertIsInstance(apps.projects_problem(ctx), str)
            toml_file(ctx).write_bytes(b"\xef\xbb\xbf" + TOML.encode("utf-8"))
            self.assertEqual(sorted(apps.read_projects(ctx)), ["Building_Acc", "piano-practice"])
            self.assertEqual(sorted(apps.read_projects(toml_file(ctx))), ["Building_Acc", "piano-practice"])
            self.assertIsNone(apps.projects_problem(ctx))


class AppFiles(unittest.TestCase):
    def test_save_and_load(self):
        """save_app writes app.json; load_app reads it back with toml's path. An App says nothing about privacy: an app
        can be strict by its rules files too (rules.strict_app)."""
        with support.temp_root() as base:
            ctx = make_ctx(base, TOML)
            data = {"name": "piano-practice", "title": "Piano", "kind": "your_folder", "created": 5,
                    "from": ["s"], "folder": "C:\\old", "picture": "keys",
                    "approving": {"proposal": "p", "idea_key": "k"}}
            apps.save_app(ctx, data)
            app = apps.load_app(ctx, "piano-practice")
            assert app is not None
            self.assertEqual((app.title, app.kind, app.picture, app.created, app.from_, app.registered),
                             ("Piano", "your_folder", "keys", 5.0, ("s",), True))
            self.assertEqual(app.folder, "C:\\Projects\\piano-practice")        # the toml's
            self.assertFalse(hasattr(app, "privacy"))
            self.assertNotIn("privacy", apps.settings_of(ctx, "piano-practice"))
            self.assertEqual(app.approving, {"proposal": "p", "idea_key": "k"})
            building = {"name": "Building_Acc", "kind": "built_here"}
            apps.save_app(ctx, building)
            loaded = apps.load_app(ctx, "Building_Acc")
            assert loaded is not None
            self.assertEqual((apps.settings_of(ctx, "Building_Acc")["privacy"], loaded.title), ("strict", "Building_Acc"))

    def test_save_refuses_a_bad_name_or_kind(self):
        """save_app refuses an invalid name or kind and writes nothing; _claude is allowed."""
        with support.temp_root() as base:
            ctx = make_ctx(base)
            for data in ({"name": "con", "kind": "built_here"}, {"name": "a b", "kind": "built_here"},
                         {"name": "ok", "kind": "weird"}, {"kind": "built_here"},
                         {"name": "ok", "kind": "built_here", "folder": "a\nb"}):
                with self.assertRaises(AppError, msg=str(data)):
                    apps.save_app(ctx, data)
            self.assertFalse(ctx.projects_dir.exists() and any(ctx.projects_dir.iterdir()))
            apps.save_app(ctx, {"name": "_claude", "kind": "itself", "title": "Idea thinkerer"})
            self.assertEqual(getattr(apps.load_app(ctx, "_claude"), "kind", None), "itself")

    def test_missing_or_broken_app_json_is_none(self):
        """load_app: no app.json, broken JSON, a list, or an unknown kind all give None."""
        with support.temp_root() as base:
            ctx = make_ctx(base)
            self.assertIsNone(apps.load_app(ctx, "nothing"))
            (ctx.projects_dir / "bad").mkdir(parents=True)
            for text in ("{", "[]", '{"kind": "nope"}'):
                (ctx.projects_dir / "bad" / "app.json").write_text(text, encoding="utf-8")
                self.assertIsNone(apps.load_app(ctx, "bad"))
            self.assertIsNone(apps.load_app(ctx, ".."))


class ListApps(unittest.TestCase):
    def test_toml_wins_over_a_stale_folder_and_corrects_it(self):
        """apps(): projects.toml's path wins; sync rewrites only "folder" and keeps extra keys; sync=False writes nothing."""
        with support.temp_root() as base:
            ctx = make_ctx(base, TOML)
            make_app(ctx, "piano-practice", folder="C:\\stale", attachments_from="x",
                     approving={"proposal": "p", "idea_key": "k"})
            path = ctx.projects_dir / "piano-practice" / "app.json"
            before = path.read_bytes()
            listed = apps.apps(ctx, sync=False)
            self.assertEqual([a.folder for a in listed], ["C:\\Projects\\Building_Acc", "C:\\Projects\\piano-practice"])
            self.assertEqual(path.read_bytes(), before)
            apps.apps(ctx)
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["folder"], "C:\\Projects\\piano-practice")
            self.assertEqual((data["attachments_from"], data["approving"]["proposal"], data["title"]),
                             ("x", "p", "Piano-Practice"))

    def test_a_toml_only_project_is_listed_and_a_stray_folder_is_not(self):
        """apps(): a toml entry with no app.json is a your_folder app titled by its name; a bare folder isn't an app."""
        with support.temp_root() as base:
            ctx = make_ctx(base, TOML)
            (ctx.projects_dir / "stray").mkdir(parents=True)
            make_app(ctx, "zed")
            (ctx.projects_dir / "Building_Acc").mkdir()
            listed = apps.apps(ctx)
            self.assertEqual([a.name for a in listed], ["Building_Acc", "piano-practice", "zed"])
            first = listed[0]
            self.assertEqual((first.kind, first.title, first.registered), ("your_folder", "Building_Acc", True))
            self.assertEqual(apps.settings_of(ctx, first.name)["privacy"], "strict")
            self.assertFalse(listed[2].registered)
            self.assertIsNone(listed[2].folder)
            self.assertFalse((ctx.projects_dir / "Building_Acc" / "app.json").exists())   # nothing written

    def test_a_broken_toml_gives_no_projects_and_a_problem(self):
        """A broken projects.toml: apps() lists only the app.json ones and projects_problem says why."""
        with support.temp_root() as base:
            ctx = make_ctx(base, "[projects.x\n")
            make_app(ctx, "solo")
            self.assertEqual([a.name for a in apps.apps(ctx)], ["solo"])
            self.assertIn("mistake", apps.projects_problem(ctx) or "")

    def test_set_folder_updates_toml_then_app_json(self):
        """set_folder changes projects.toml's path and app.json's folder (other keys kept), and checks other projects."""
        with support.temp_root() as base:
            ctx = make_ctx(base, TOML)
            make_app(ctx, "piano-practice", attachments_from="x")
            new = str(base / "moved")
            apps.set_folder(ctx, "piano-practice", new)
            self.assertEqual(project(ctx, "piano-practice")["path"], new)
            data = json.loads((ctx.projects_dir / "piano-practice" / "app.json").read_text(encoding="utf-8"))
            self.assertEqual((data["folder"], data["attachments_from"]), (new, "x"))
            with self.assertRaisesRegex(AppError, "already registered as piano-practice"):
                apps.set_folder(ctx, "Building_Acc", new)
            with self.assertRaises(AppError):
                apps.set_folder(ctx, "Building_Acc", "a\nb")
            with self.assertRaises(AppError):
                apps.set_folder(ctx, "ghost", str(base / "g"))
            apps.set_folder(ctx, "piano-practice", new)                # its own path again is fine

    def test_context_load_uses_it(self):
        """Context.load reads [projects] through store.apps.read_projects (and context has no reader of its own)."""
        from thinkerer import context
        self.assertFalse(hasattr(context, "_read_projects"))
        with support.temp_root() as base:
            data = base / "data"
            data.mkdir()
            (data / "projects.toml").write_bytes(b"\xef\xbb\xbf" + TOML.encode("utf-8"))
            ctx = Context.load(str(data), env={}, code=support.CODE)
            self.assertEqual(sorted(ctx.projects), ["Building_Acc", "piano-practice"])
            self.assertTrue(files.read_text(data / "projects.toml"))


STRICT = (
    "[projects.strict_app]\n"
    'path = "C:\\\\Projects\\\\StrictApp"\n'
    'privacy = "strict"\n'
    "extra_deny = [\n"
    '  "Read(**/*.mat)",\n'
    '  "Read(/raw_data/**)"\n'
    "]\n"
)


class G2Fixes(unittest.TestCase):
    """The G2 group check's findings on store\\apps.py (v2\\steps\\G2-check.md)."""

    def test_m1_a_key_is_added_after_a_last_key_that_is_a_multi_line_array(self):
        """M1, F002: add_key after a section whose last key is a multi-line array, not inside the array."""
        with support.temp_root() as base:
            ctx = make_ctx(base, STRICT)
            apps.set_project_value(ctx, "strict_app", "allow_gemini", True)
            apps.set_project_value(ctx, "strict_app", "tools", ["matlab"])
            section = project(ctx, "strict_app")
            self.assertIs(section["allow_gemini"], True)
            self.assertEqual(section["tools"], ["matlab"])
            self.assertEqual(section["extra_deny"], ["Read(**/*.mat)", "Read(/raw_data/**)"])

    def test_m1_the_next_section_is_not_swallowed_when_the_array_is_last_in_the_file(self):
        """M1: with another section after it, the new key still lands in its own section."""
        with support.temp_root() as base:
            ctx = make_ctx(base, STRICT + "\n[projects.other]\npath = \"C:\\\\o\"\n")
            apps.set_project_value(ctx, "strict_app", "allow_gemini", True)
            self.assertIs(project(ctx, "strict_app")["allow_gemini"], True)
            self.assertEqual(project(ctx, "other"), {"path": "C:\\o"})

    def test_m2_one_app_in_two_spellings_is_one_app_and_stays_strict(self):
        """M2: projects\\strict_app\\ and [projects.Strict_App] are one app, with projects.toml's spelling and privacy."""
        with support.temp_root() as base:
            ctx = make_ctx(base, STRICT.replace("strict_app", "Strict_App"))
            make_app(ctx, "strict_app")
            listed = apps.apps(ctx, sync=False)
            self.assertEqual([(a.name, a.registered) for a in listed], [("Strict_App", True)])
            for spelling in ("strict_app", "Strict_App", "STRICT_APP"):
                loaded = apps.load_app(ctx, spelling)
                self.assertIsNotNone(loaded, spelling)
                assert loaded is not None
                self.assertEqual((loaded.name, apps.settings_of(ctx, spelling)["privacy"]), ("Strict_App", "strict"),
                                 spelling)

    def test_m3_saving_an_app_whose_name_differs_only_in_case_is_refused(self):
        """M3: save_app never overwrites another app's app.json through a case-only difference."""
        with support.temp_root() as base:
            ctx = make_ctx(base)
            make_app(ctx, "Foo", title="Original")
            with self.assertRaises(AppError):
                apps.save_app(ctx, {"name": "foo", "title": "Overwritten", "kind": "built_here"})
            self.assertEqual(json.loads((ctx.projects_dir / "Foo" / "app.json").read_text("utf-8"))["title"],
                             "Original")
            apps.save_app(ctx, {"name": "Foo", "title": "Same spelling is fine", "kind": "built_here"})
            self.assertEqual(apps.load_app(ctx, "Foo").title, "Same spelling is fine")   # type: ignore[union-attr]

    def test_s1_two_adds_of_one_folder_under_two_names_register_it_once(self):
        """S1: the folder check and the write are under one lock, so only one of two racing adds gets in."""
        import threading
        with support.temp_root() as base:
            ctx = make_ctx(base, TOML)
            ctx.clock = lambda: __import__("time").time()          # real time: the threads really race
            results: list[str] = []
            barrier = threading.Barrier(2)

            def add(name: str) -> None:
                barrier.wait()
                try:
                    apps.add_project(ctx, name, {"path": str(base / "same")}, "c")
                    results.append("ok")
                except AppError:
                    results.append("refused")

            threads = [threading.Thread(target=add, args=(n,)) for n in ("one", "two")]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(sorted(results), ["ok", "refused"])

    def test_s1_an_unresolvable_registered_path_does_not_crash_the_check(self):
        """S1: a registered path that Path.resolve fails on (a symlink loop: OSError or RuntimeError) is
        compared as written, not a crash."""
        from unittest import mock
        real = Path.resolve

        def resolve(self: Path, *a: Any, **k: Any) -> Path:
            if "loopy" in str(self):
                raise RuntimeError("Symlink loop")
            return real(self, *a, **k)

        with support.temp_root() as base:
            ctx = make_ctx(base, TOML + '\n[projects.weird]\npath = "C:\\\\loopy"\n')
            with mock.patch.object(Path, "resolve", resolve):
                apps.add_project(ctx, "fresh", {"path": str(base / "fresh")}, "c")
                with self.assertRaises(AppError):
                    apps.add_project(ctx, "again", {"path": "C:\\loopy"}, "c")      # the same text: found
            self.assertIn("fresh", apps.read_projects(ctx))


if __name__ == "__main__":
    unittest.main()
