"""The data root and the Context (SPEC 3.1; G1 brief, step 01)."""
import support  # noqa: F401

import json
import os
import unittest
from pathlib import Path

from thinkerer import context
from thinkerer.context import BadDataRoot, Context, NoDataRoot, check_data_root, data_root

NO_ROOT = "No data folder: give --data, set THINKERER_DATA, or put data_root in v2\\local.toml"


def make_dirs(base: Path, *names: str) -> list[Path]:
    out = []
    for name in names:
        path = base / name
        path.mkdir(parents=True, exist_ok=True)
        out.append(path.resolve())
    return out


def fake_v1_root(base: Path) -> Path:
    root = base / "v1"
    (root / "runner").mkdir(parents=True)
    (root / "runner" / "idle_runner.py").write_text("# fake\n", encoding="utf-8")
    for name in ("ideas", "state", "lab"):
        (root / name).mkdir()
    return root.resolve()


class OrderTests(unittest.TestCase):
    def test_arg_then_env_then_local_toml(self):
        """The order is --data, THINKERER_DATA, then data_root in local.toml; nothing else is tried."""
        with support.temp_root() as base:
            code, a, b, c = make_dirs(base, "code", "a", "b", "c")
            (code / "local.toml").write_text(f"data_root = '{c}'\n", encoding="utf-8")
            env = {"THINKERER_DATA": str(b)}
            self.assertEqual(data_root(str(a), env, code), a)
            self.assertEqual(data_root(None, env, code), b)
            self.assertEqual(data_root(None, {}, code), c)
            self.assertEqual(data_root("", {"THINKERER_DATA": ""}, code), c)

    def test_no_root_at_all(self):
        """With nothing set there is no default: NoDataRoot, with the message of the brief."""
        with support.temp_root() as base:
            (code,) = make_dirs(base, "code")
            with self.assertRaises(NoDataRoot) as caught:
                data_root(None, {}, code)
            self.assertEqual(str(caught.exception), NO_ROOT)

    def test_a_missing_key_or_broken_local_toml_means_not_set(self):
        """A local.toml without data_root, or a broken one, is "not set"; a broken one is named in the message."""
        with support.temp_root() as base:
            (code,) = make_dirs(base, "code")
            (code / "local.toml").write_text("[privacy]\ndeny = []\n", encoding="utf-8")
            with self.assertRaises(NoDataRoot) as caught:
                data_root(None, {}, code)
            self.assertEqual(str(caught.exception), NO_ROOT)
            (code / "local.toml").write_text("data_root = [\n", encoding="utf-8")
            with self.assertRaises(NoDataRoot) as caught:
                data_root(None, {}, code)
            self.assertTrue(str(caught.exception).startswith(NO_ROOT))
            self.assertIn("broken", str(caught.exception))
            (a,) = make_dirs(base, "a")
            self.assertEqual(data_root(str(a), {}, code), a)        # another root given: no complaint

    def test_the_result_is_resolved(self):
        """The root is resolved: a path with .. comes back clean."""
        with support.temp_root() as base:
            code, a = make_dirs(base, "code", "a")
            self.assertEqual(data_root(str(a / ".." / "a"), {}, code), a)


class RefusedRootTests(unittest.TestCase):
    def setUp(self):
        self._temp = support.temp_root()
        self.base = self._temp.__enter__()
        self.addCleanup(self._temp.__exit__, None, None, None)
        (self.code,) = make_dirs(self.base, "v1/v2")
        self.v1 = fake_v1_root(self.base)

    def refused(self, path):
        with self.assertRaises(BadDataRoot) as caught:
            check_data_root(Path(path), self.code)
        self.assertTrue(str(caught.exception))

    def test_the_code_root_inside_it_and_containing_it(self):
        """A root that is the code folder, inside it, or contains it is refused."""
        self.refused(self.code)
        (inside,) = make_dirs(self.base, "v1/v2/data")
        self.refused(inside)
        self.refused(self.base)

    def test_a_v1_root_and_its_data_and_code_folders(self):
        """A folder holding runner\\idle_runner.py, its state, runner and ideas folders, and what is inside them."""
        self.refused(self.v1)
        for name in ("state", "runner", "ideas", "lab"):
            self.refused(self.v1 / name)
        (inside,) = make_dirs(self.base, "v1/ideas/deeper/still")
        self.refused(inside)
        if os.name == "nt":                                      # case is ignored on Windows
            self.refused(self.v1 / "STATE")

    def test_a_v2_data_folder_under_a_v1_root_is_accepted(self):
        """<v1 root>\\v2-data is not one of v1's folders: it passes."""
        target = self.v1 / "v2-data"
        self.assertEqual(check_data_root(target, self.code), target)
        target.mkdir()
        self.assertEqual(check_data_root(target, self.code), target)

    def test_a_sibling_with_the_same_start_is_not_inside(self):
        """Containment is by whole path parts: a folder named like the code folder plus more is fine."""
        (sibling,) = make_dirs(self.base, "v1/v2-data-old")
        self.assertEqual(check_data_root(sibling, self.code), sibling)


class ContextTests(unittest.TestCase):
    def test_load_reads_settings_projects_and_config(self):
        """Context.load gives the paths, the settings, the [projects] table, the config and the clock."""
        with support.temp_root() as base:
            (data,) = make_dirs(base, "data")
            (data / "state").mkdir()
            (data / "state" / "settings.json").write_text(json.dumps({"own_window_cap": 50}), encoding="utf-8")
            (data / "projects.toml").write_text('[projects.demo]\npath = "x"\n', encoding="utf-8")
            clock = support.fixed_clock()
            ctx = Context.load(str(data), env={}, clock=clock)
            self.assertEqual(ctx.data, data)
            self.assertEqual(ctx.code, support.CODE.resolve())
            self.assertEqual(ctx.settings, {"own_window_cap": 50})
            self.assertEqual(ctx.projects, {"demo": {"path": "x"}})
            self.assertEqual(ctx.clock(), support.NOW)
            self.assertEqual(ctx.config["quota"]["wrap_up_at"], 85)
            self.assertEqual((ctx.ideas, ctx.projects_dir, ctx.state, ctx.logs, ctx.copies),
                             tuple(data / n for n in ("ideas", "projects", "state", "logs", "copies")))

    def test_missing_and_broken_files_give_empty(self):
        """A missing or broken settings.json or projects.toml gives {} and never raises."""
        with support.temp_root() as base:
            (data,) = make_dirs(base, "data")
            ctx = Context.load(str(data), env={})
            self.assertEqual((ctx.settings, ctx.projects), ({}, {}))
            (data / "state").mkdir()
            (data / "state" / "settings.json").write_text("{not json", encoding="utf-8")
            (data / "projects.toml").write_text("[projects\n", encoding="utf-8")
            ctx = Context.load(str(data), env={})
            self.assertEqual((ctx.settings, ctx.projects), ({}, {}))
            (data / "state" / "settings.json").write_text("[1, 2]", encoding="utf-8")
            (data / "projects.toml").write_text("projects = 5\n", encoding="utf-8")
            ctx = Context.load(str(data), env={})
            self.assertEqual((ctx.settings, ctx.projects), ({}, {}))

    def test_env_is_read_at_call_time(self):
        """With env=None, Context.load reads os.environ when called, and the module reads none at import."""
        with support.temp_root() as base:
            (data,) = make_dirs(base, "data")
            old = os.environ.get("THINKERER_DATA")
            os.environ["THINKERER_DATA"] = str(data)
            try:
                self.assertEqual(Context.load().data, data)
            finally:
                if old is None:
                    del os.environ["THINKERER_DATA"]
                else:
                    os.environ["THINKERER_DATA"] = old
        self.assertFalse(hasattr(context, "DATA"))

    def test_no_root_raises(self):
        """Context.load with no root anywhere raises NoDataRoot."""
        with support.temp_root() as base:
            (code,) = make_dirs(base, "code")
            with self.assertRaises(NoDataRoot):
                Context.load(env={}, code=code)


if __name__ == "__main__":
    unittest.main()
