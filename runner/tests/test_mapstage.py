"""The map's stage (SPEC.md 5.8, part 7): the data the looks draw, each part's card, and the stage."""
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import maps  # noqa: E402
import mapstage  # noqa: E402
from tasks import parse_progress  # noqa: E402

MAP = ("# Map: Films\n\n## Parts\n- lib: Library | your films\n  code: app/lib/\n  note: keep it small\n"
       "- dl: Downloads | gets each file\n  - engine: Engine | resumes\n  - rules: Rules | quiet hours\n"
       "\n## Connections\n- lib -> engine: sends what to get | one at a time\n- rules <-> engine: allows\n")
STEPS = parse_progress("State: ACTIVE\n- [x] 01 Resume downloads (about 5% of a window) done 2026-12-02 (part: engine)\n"
                       "- [ ] 02 (Optional) Quiet hours: `rules.py` (part: rules)\n- [ ] 03 Polish everything\n").steps
LINK = lambda at, part: f"/m?in={at}&part={part}"  # noqa: E731


class StageTests(unittest.TestCase):
    def setUp(self):
        self.m = maps.parse(MAP)
        self.d = mapstage.data(self.m, STEPS, "Films", "Films, next version")
        self.P = {p["id"]: p for p in self.d["parts"]}

    def test_step_titles(self):
        self.assertEqual(mapstage.step_title(STEPS[0].text), ("Resume downloads", False))
        self.assertEqual(mapstage.step_title(STEPS[1].text), ("Quiet hours", True))
        self.assertEqual(mapstage.step_title("a done 2026-12-02 (part: x)"), ("a", False))

    def test_the_data(self):
        self.assertEqual(self.d["top"], ["lib", "dl"])
        self.assertEqual([p["id"] for p in self.d["parts"]], ["lib", "dl", "engine", "rules"])
        self.assertEqual((self.P["dl"]["done"], self.P["dl"]["total"]), (1, 2))      # its parts' steps count
        self.assertEqual([s["n"] for s in self.P["dl"]["steps"]], [1, 2])
        self.assertFalse(any(s["own"] for s in self.P["dl"]["steps"]))
        self.assertEqual(self.P["rules"]["steps"][0]["optional"], True)
        self.assertEqual(self.d["whole"], {"done": 1, "total": 3})
        self.assertEqual(self.P["engine"]["hue"], self.P["dl"]["hue"])            # a family's colour
        self.assertNotEqual(self.P["engine"]["own"], self.P["rules"]["own"])        # but each its own too
        self.assertEqual(self.d["connections"][1]["both"], True)
        plain = mapstage.data(self.m, None, "Films")                               # a project's map: no plan
        self.assertEqual(plain["whole"], {"done": 0, "total": 0})
        self.assertEqual({p["total"] for p in plain["parts"]}, {0})

    def test_the_data_fits_in_a_script_element(self):
        d = mapstage.data(maps.parse(MAP.replace("your films", "</script><b>&")), None, "Films")
        text = mapstage.payload(d)
        self.assertNotIn("<", text)
        self.assertNotIn("&", text)
        self.assertEqual(json.loads(text)["parts"][0]["line"], "</script><b>&")

    def test_a_parts_card(self):
        card = mapstage.sheet(self.d, "engine", LINK, "build", "<p>more</p>")
        self.assertIn('<a data-go="" href="/m?in=&amp;part=">Films</a> / <a data-go="dl"', card)   # where it sits
        self.assertIn("<b>1 of 1</b> step built</span>", card)
        self.assertIn('<span class="dir">from</span>Library<small>sends what to get (one at a time)</small>', card)
        self.assertIn('<span class="dir">with</span>Rules<small>allows</small>', card)
        self.assertTrue(card.endswith("<p>more</p>"))
        dl = mapstage.sheet(self.d, "dl", LINK, "build")
        self.assertIn("with the parts inside it", dl)
        self.assertIn("<span>Resume downloads <em>(Engine)</em></span>", dl)
        self.assertIn("<em>(Rules)</em> <em>optional</em>", dl)
        lib = mapstage.sheet(self.d, "lib", LINK, "build")
        self.assertIn("<small>Keep in mind</small>keep it small", lib)
        self.assertIn("Already in your code", lib)
        self.assertIn('<svg class="moon" viewBox="0 0 29 29"', lib)                 # in the code: a full moon
        plain = mapstage.data(self.m, None, "Films")
        self.assertIn("In your code", mapstage.sheet(plain, "lib", LINK, "project"))
        self.assertIn("Not in the code yet", mapstage.sheet(plain, "dl", LINK, "project"))
        self.assertIn("Not planned yet", mapstage.sheet(plain, "dl", LINK, "rough"))
        self.assertIn('class="moon none"', mapstage.sheet(plain, "dl", LINK, "rough"))

    def test_moons(self):
        self.assertNotIn("lit", mapstage.moon(0, 13))
        self.assertIn('<circle cx="14.5" cy="14.5" r="13" class="lit"/>', mapstage.moon(1, 13))
        self.assertIn('<path class="lit" d="M14.5 1.5A13 13 0 0 1 14.5 27.5A13.00 13 0 0 0 14.5 1.5z"/>',
                      mapstage.moon(1e-9, 13))

    def test_the_stage(self):
        sheets = {p["id"]: mapstage.sheet(self.d, p["id"], LINK) for p in self.d["parts"]}
        html = mapstage.stage(self.d, sheets, "nope", mapstage.dock("sky", '<input type="hidden" name="t" value="x">'),
                              key="/idea/f")
        self.assertIn('<section class="mp-stage look-palace" data-look="palace" data-route="query" data-key="/idea/f"',
                      html)                                                       # a look it doesn't know: the default
        for need in ('class="mp-data"', '<div class="view" tabindex="-1"><div class="world"></div></div>',
                     '<nav class="where"', 'data-zoom="out"', 'data-zoom="in"', 'data-zoom="home"', 'data-zoom="big"',
                     '<aside class="panel" aria-live="polite" data-mp-level>', '<p class="hint">', 'class="toast"',
                     '<form class="dock" method="post" action="/settings"', "<noscript>"):
            self.assertIn(need, html)
        self.assertEqual(re.findall(r'<template data-part="([^"]+)">', html), ["lib", "dl", "engine", "rules"])
        self.assertIn('value="sky" data-look-pick="sky" class="on" aria-pressed="true"', html)
        design = mapstage.dock("rooms")                                           # the design pages' dock
        self.assertIn('<button type="button" name="value" value="rooms" data-look-pick="rooms" class="on"', design)
        self.assertIn("data-theme-toggle", design)
        self.assertNotIn("<form", design)

    def test_the_script(self):
        script = mapstage.script()
        self.assertTrue(script.startswith("/*"))
        self.assertTrue(script.rstrip().endswith("MapLooks.boot();"))
        for look in mapstage.LOOKS:
            self.assertIn(f'MapLooks.look("{look}", function () {{', script)
        self.assertIn(".mp-stage .panel", mapstage.css())
        self.assertNotRegex(mapstage.css(), r"(?m)^(body|\.card|\.row|\.stack|\.sheet)\b")   # nothing outside the stage


if __name__ == "__main__":
    unittest.main()
