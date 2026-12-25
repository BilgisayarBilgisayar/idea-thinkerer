"""The gate on acceptance tests (RECIPE 6): every one is listed in MANIFEST.json with its step; once the
manifest is sealed after the brief check, a file that differs from its hash fails.

A new group's files carry `"sealed": false` until the other family has checked their brief, so the groups before them
stay sealed meanwhile. The conductor takes the mark away when it seals them, and a step can't be reported before that.

Hashes are of the file's bytes with "\\r\\n" read as "\\n", so git's line-ending setting on Windows
doesn't change them.
"""
import support  # noqa: F401

import hashlib
import json
import re
import unittest

ACCEPTANCE = support.TESTS / "acceptance"
MANIFEST = ACCEPTANCE / "MANIFEST.json"
NAME = re.compile(r"^test_step(\d+)\.py$")


def digest(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


class Manifest(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(MANIFEST.read_text(encoding="utf-8"))

    def test_every_acceptance_test_is_listed_with_its_step(self):
        """Each test_stepNN.py is in the manifest under step NN, and the manifest lists no missing file."""
        on_disk = {p.name for p in ACCEPTANCE.glob("test_step*.py")}
        listed = set(self.data["files"])
        self.assertEqual(on_disk, listed)
        for name, entry in self.data["files"].items():
            m = NAME.match(name)
            self.assertIsNotNone(m, name)
            self.assertEqual(entry["step"], m.group(1), name)
            self.assertRegex(entry["sha256"], r"^[0-9a-f]{64}$")
            if "sealed" in entry:
                self.assertIs(entry["sealed"], False, f"{name}: only `false` is written, until it is sealed")

    def test_the_manifest_names_its_recipe(self):
        """The recipe version the tests were written under, and whether they are sealed yet."""
        self.assertRegex(self.data["recipe"], r"^\d+\.\d+$")
        self.assertIsInstance(self.data["sealed"], bool)

    def test_sealed_files_keep_their_hash(self):
        """After the brief check the conductor seals the manifest; every listed file keeps its hash."""
        if not self.data["sealed"]:
            self.fail("the manifest itself must stay sealed (use per-file `\"sealed\": false` for a new group)")
        for name, entry in self.data["files"].items():
            self.assertEqual(digest(ACCEPTANCE / name), entry["sha256"], name)

    def test_no_step_is_built_on_an_unsealed_test(self):
        """RECIPE 4.2e: the manifest is sealed before the group's first step, so a report beside an unsealed file fails."""
        built = [name for name, entry in self.data["files"].items()
                 if (not self.data["sealed"] or "sealed" in entry)
                 and (support.CODE / "steps" / f"{entry['step']}-report.md").exists()]
        self.assertEqual(built, [])


if __name__ == "__main__":
    unittest.main()
