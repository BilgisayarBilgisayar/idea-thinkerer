"""The map's data as the page gets it (step 77): web\\views\\map.py, beyond the sealed cases."""
import support  # noqa: F401

import json
import re
import unittest

import webfixtures
from thinkerer.store.work import parse_progress
from thinkerer.web.views import map as mapview

MAP = ("# Map: Garden\n\n## Parts\n- beds: Beds\n  - north: North | by the wall\n    - pots: Pots\n- shed: Shed\n  code: app/shed.py\n"
       "\n## Connections\n- shed -> pots: fills\n")
PLAN = ("State: ACTIVE\n- [x] 01 Dig (part: pots)\n- [ ] 02 (Optional) Paint: the shed (part: shed)\n"
        "- [x] 03 Sweep (part: nowhere)\n- [ ] 04 Rest\n")


def garden(**more):
    return mapview.map_data(MAP, parse_progress(PLAN).steps, **{"target": "Garden", "kind": "build", **more})


class Data(unittest.TestCase):
    def test_steps_and_their_parts(self):
        """M018, M019, M043: a step is its part's and every part's around it; one that names no part of the map is loose."""
        d = garden()
        parts = {p["id"]: p for p in d["parts"]}
        self.assertEqual([(s["n"], s["own"], s["part"]) for s in parts["beds"]["steps"]], [(1, False, "pots")])
        self.assertEqual([(s["n"], s["own"]) for s in parts["pots"]["steps"]], [(1, True)])
        self.assertEqual([(s["n"], s["part"]) for s in d["loose"]], [(3, ""), (4, "")])
        self.assertEqual((parts["beds"]["done"], parts["beds"]["total"], d["whole"]), (1, 1, {"done": 2, "total": 4}))
        self.assertEqual((parts["shed"]["steps"][0]["title"], parts["shed"]["steps"][0]["optional"]), ("Paint: the shed", True))

    def test_colours_and_depth(self):
        """M019: a family has its top part's colour; inside it, neighbours differ; more parts than colours start over."""
        d = garden()
        self.assertEqual([(p["id"], p["depth"], p["hue"], p["own"]) for p in d["parts"]],
                         [("beds", 0, "cobalt", "cobalt"), ("north", 1, "cobalt", "pink"), ("pots", 2, "cobalt", "sun"),
                          ("shed", 0, "pink", "pink")])
        many = "## Parts\n" + "".join(f"- p{k}: P\n" for k in range(10))
        hues = [p["hue"] for p in mapview.map_data(many, None, target="M", kind="project")["parts"]]
        self.assertEqual(hues[8:], ["cobalt", "pink"])

    def test_what_the_page_adds(self):
        """M019, M040, M057: extra goes to its part only, one for a part that isn't there is left out; kinds pass through."""
        more = [{"title": "In the guide book", "text": "x"}]
        d = garden(kind="rough", extra={"pots": more, "gone": more}, subtitle="Next")
        self.assertEqual(({p["id"]: len(p["extra"]) for p in d["parts"]}, d["kind"], d["subtitle"], d["editable"]),
                         ({"beds": 0, "north": 0, "pots": 1, "shed": 0}, "rough", "Next", False))

    def test_drafts(self):
        """M023: a draft of a project says what Save does for a project; a saved map that can't be read has no lines."""
        changed = MAP.replace("Shed\n", "Barn\n")
        d = mapview.map_data(changed, None, target="G", kind="project", current=MAP)
        self.assertEqual((d["draft"]["after"], d["draft"]["busy"]), (mapview.AFTER_PROJECT, False))
        self.assertEqual(mapview.map_data(changed, None, target="G", kind="build", current="prose")["draft"]["changes"], [])
        self.assertIsNone(mapview.map_data(MAP, None, target="G", kind="build", current=MAP.replace("\n", "\r"))["draft"])
        named = mapview.map_data(MAP.replace("Map: Garden", "Map: Yard"), None, target="G", kind="build", current=MAP)
        self.assertEqual(named["draft"]["changes"], ['renamed the map "Garden" to "Yard"'])

    def test_too_deep_or_too_long(self):
        """M019: a map deeper than 20 levels or longer than a million characters is its problem, not a crash."""
        deep = "## Parts\n" + "".join(f"{'  ' * k}- p{k}: P\n" for k in range(30))
        for text in (deep, "x" * 1_000_001):
            d = mapview.map_data(text, None, target="G", kind="project")
            self.assertTrue(d["problems"])
            self.assertEqual(d["parts"], [])

    def test_a_look_that_is_not_one(self):
        """M023, M024: map_data takes only the three looks; a settings value of any kind is safe."""
        self.assertEqual(garden(look="sky")["look"], "board")
        self.assertEqual(garden(look="calm")["look"], "calm")
        for saved in ({"a": 1}, 3, True):
            self.assertEqual(mapview.look_of({"map_look": saved}), "board")


class Looks(unittest.TestCase):
    """The looks as they are built: what `static\\` holds is what the browser loads."""
    def read(self, name):
        return (webfixtures.WEB / "static" / name).read_text(encoding="utf-8")

    def test_every_look_is_registered_and_loaded_with_the_map(self):
        """E26, M024, M044: each look on the dock has its code and its styles, loaded by the app page only for a map;
        Night sky and the old Rooms are gone."""
        looks = self.read("map/board.js") + self.read("map/palace.js")
        self.assertEqual(sorted(re.findall(r'^register\("(\w+)"', looks, re.M)), sorted(mapview.LOOKS))
        app = self.read("pages/app.js")
        for name in ("map/board.js", "map/palace.js"):
            self.assertIn(f'import("../{name}")', app)
        for name in ("board.css", "palace.css"):
            self.assertIn(f'style("{name}")', app)
            self.assertIn(".mp-stage", self.read(name))
        self.assertFalse(list((webfixtures.WEB / "static" / "map").glob("*sky*")))

    def test_every_moon_can_be_seen(self):
        """E26, M022: the fixtures hold parts not started, partly built, built and built by nothing, so that a picture of
        them shows every kind of moon."""
        view = json.loads((webfixtures.WEB / "fixtures" / "map-build.json").read_text(encoding="utf-8"))
        states = {(p["done"] > 0, p["done"] == p["total"]) for p in view["parts"] if p["total"]}
        self.assertEqual(states, {(False, False), (True, False), (True, True)})
        empty = json.loads((webfixtures.WEB / "fixtures" / "map-loop.json").read_text(encoding="utf-8"))
        self.assertTrue(all(p["total"] == 0 and not p["code"] for p in empty["parts"]))


class Fixtures(unittest.TestCase):
    def test_what_each_shows(self):
        """M020, M021, M022: the fixtures hold what their names promise, so that a picture of each shows it."""
        def read(name):
            return json.loads((webfixtures.WEB / "fixtures" / f"map-{name}.json").read_text(encoding="utf-8"))
        build = read("build")
        parts = {p["id"]: p for p in build["parts"]}
        inside = {p: {q["id"] for q in build["parts"] if q["parent"] == p} for p in ("kitchen", "shopping")}
        for name, kids in inside.items():                                 # a part outside each inner board
            self.assertTrue(any((c["a"] in kids) != (c["b"] in kids) for c in build["connections"]), name)
        self.assertEqual((parts["reader"]["parent"], build["whole"]["total"] > build["whole"]["done"] > 0), ("kitchen", True))
        pairs = {(c["a"], c["b"]) for c in read("loop")["connections"]}
        self.assertEqual(pairs, {("read", "quiz"), ("quiz", "review"), ("review", "read")})
        odd = read("odd-names")
        self.assertIn("constructor", [p["id"] for p in odd["parts"]])
        self.assertTrue(any("<script>" in p["name"] for p in odd["parts"]))
        self.assertTrue(any("\u05d0" <= ch <= "\u05ea" for p in odd["parts"] for ch in p["name"]))


if __name__ == "__main__":
    unittest.main()
