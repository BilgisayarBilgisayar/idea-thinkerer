"""The gate on acceptance tests (RECIPE 6): every one is listed in MANIFEST.json with its step; once the
manifest is sealed after the brief check, a file that differs from its hash fails.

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

    def test_the_manifest_names_its_recipe(self):
        """The recipe version the tests were written under, and whether they are sealed yet."""
        self.assertRegex(self.data["recipe"], r"^\d+\.\d+$")
        self.assertIsInstance(self.data["sealed"], bool)

    def test_sealed_files_keep_their_hash(self):
        """After the brief check the conductor seals the manifest; from then on no file may change."""
        if not self.data["sealed"]:
            self.skipTest("the manifest isn't sealed yet (before the brief check)")
        for name, entry in self.data["files"].items():
            self.assertEqual(digest(ACCEPTANCE / name), entry["sha256"], name)


if __name__ == "__main__":
    unittest.main()
