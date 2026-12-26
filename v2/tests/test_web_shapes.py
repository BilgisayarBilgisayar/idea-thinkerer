"""The contract between Python and TypeScript (S2 brief, step 72, rule 11): tests/webfixtures.py."""
import support  # noqa: F401

import json
import unittest
from collections.abc import Mapping
from typing import Literal, NotRequired, TypedDict

import webfixtures

Kind = Literal["a", "b"]


class Small(TypedDict):
    n: int


class Big(TypedDict):
    kinds: list[Kind]
    table: Mapping[str, int]
    maybe: NotRequired[Small | None]


class Loose(TypedDict, total=False):
    w: str


class Shapes(unittest.TestCase):
    def test_a_named_literal_and_a_mapping(self):
        """E07: a Literal with a name of its own is written out; a Mapping is a table; NotRequired with None."""
        shapes = webfixtures.shapes_of([Big, Loose])
        self.assertEqual(shapes["Big"], {"kinds": {"is": "string", "one_of": ["a", "b"], "list": True},
                                         "table": {"is": "number", "map": True},
                                         "maybe": {"is": "Small", "null": True, "optional": True}})
        self.assertEqual(shapes["Loose"], {"w": {"is": "string", "optional": True}})
        types = webfixtures.types_of(shapes)
        self.assertIn('  readonly kinds: readonly ("a" | "b")[];', types.splitlines())
        self.assertIn("  readonly maybe?: Small | null;", types.splitlines())
        self.assertEqual(webfixtures.problems({"kinds": ["c"], "table": {"x": True}, "maybe": None}, "Big", shapes),
                         ["kinds[0]: is none of a, b", "table.x: should be a number"])

    def test_what_has_no_shape(self):
        """E07: anything else is a TypeError."""
        for hint in (int | str, tuple[int], dict[int, str], list[str | None], Literal[1], bytes):
            class Odd(TypedDict):
                x: int
            Odd.__annotations__ = {"x": hint}
            with self.subTest(hint=hint), self.assertRaises(TypeError):
                webfixtures.shapes_of([Odd])

    def test_the_fixtures_cover_the_three_answers(self):
        """E07: there are fixtures of Answer, Live and Problem, and ROUTES.json is left alone."""
        names = [p.stem for p in (webfixtures.WEB / "fixtures").glob("*.json")]
        self.assertTrue({"answer", "live", "problem"} <= {n.partition("-")[0] for n in names})
        self.assertNotIn("ROUTES.json", webfixtures.stale())
        json.loads(webfixtures.SHAPES_FILE.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
