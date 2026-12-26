"""Acceptance tests of step 77 (S2 brief, recipe 1.4): the map's data and its stage.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
The maps are made up. The TypeScript checks run in Node with the small page of test_step72.
"""
import support

import json
import re
import unittest

if not (support.CODE / "steps" / "77-report.md").exists():
    raise unittest.SkipTest("step 77 isn't built yet (no v2\\steps\\77-report.md)")

from acceptance.test_step72 import EDGE, FIXTURES, SRC, STATIC, Checks, in_edge, serving  # noqa: E402

from thinkerer.store.work import parse_progress  # noqa: E402
from thinkerer.web import site  # noqa: E402
from thinkerer.web.views import map as mapview  # noqa: E402

MAP = ("# Map: Films\n\n## Parts\n- lib: Library | your films\n  code: app/lib/\n  note: keep it small\n"
       "- dl: Downloads | gets each file\n  - engine: Engine | resumes\n  - rules: Rules | quiet hours\n"
       "\n## Connections\n- lib -> engine: sends what to get | one at a time\n- rules <-> engine: allows\n")
STEPS = parse_progress("State: ACTIVE\n- [x] 01 Resume downloads (about 5% of a window) done 2026-12-02 (part: engine)\n"
                       "- [ ] 02 (Optional) Quiet hours: `rules.py` (part: rules)\n- [ ] 03 Polish everything\n").steps
DEEP = "# Map: Deep\n\n## Parts\n" + "".join(f"{'  ' * k}- p{k}: P{k}\n" for k in range(5)) + "- z: Z\n\n## Connections\n- p4 -> z: tells\n"


def film(**more):
    return mapview.map_data(MAP, STEPS, **{"target": "Films/20261201-films", "kind": "build", "subtitle": "Films, next version",
                                           "editable": True, **more})


class Data(unittest.TestCase):
    def setUp(self):
        self.d = film()
        self.P = {p["id"]: p for p in self.d["parts"]}

    def test_step_titles(self):
        """M018: a step's name before its details; without cost, date and part tag; "(Optional)" is a flag."""
        self.assertEqual(mapview.step_title(STEPS[0].text), ("Resume downloads", False))
        self.assertEqual(mapview.step_title(STEPS[1].text), ("Quiet hours", True))
        self.assertEqual(mapview.step_title("a done 2026-12-02 (part: x)"), ("a", False))

    def test_the_data(self):
        """M019: v1's own case: the parts in map order, counts with the inner parts' steps, a family's hue and each part's own colour."""
        d, parts = self.d, self.P
        self.assertEqual((d["top"], [p["id"] for p in d["parts"]]), (["lib", "dl"], ["lib", "dl", "engine", "rules"]))
        self.assertEqual((d["title"], d["subtitle"], d["kind"], d["target"]), ("Films", "Films, next version", "build", "Films/20261201-films"))
        self.assertEqual((parts["dl"]["done"], parts["dl"]["total"], parts["dl"]["children"]), (1, 2, ["engine", "rules"]))
        self.assertEqual([s["n"] for s in parts["dl"]["steps"]], [1, 2])
        self.assertFalse(any(s["own"] for s in parts["dl"]["steps"]))
        self.assertEqual(parts["rules"]["steps"], [{"n": 2, "title": "Quiet hours", "optional": True, "done": False, "own": True, "part": "rules"}])
        self.assertEqual(d["whole"], {"done": 1, "total": 3})
        self.assertEqual([s["n"] for s in d["loose"]], [3])
        self.assertEqual((parts["engine"]["hue"], parts["engine"]["parent"], parts["engine"]["depth"]), (parts["dl"]["hue"], "dl", 1))
        self.assertNotEqual(parts["engine"]["own"], parts["rules"]["own"])
        self.assertTrue({p["own"] for p in d["parts"]} <= set(mapview.HUES))
        self.assertEqual(d["connections"], [{"a": "lib", "b": "engine", "label": "sends what to get", "note": "one at a time", "both": False},
                                            {"a": "rules", "b": "engine", "label": "allows", "note": "", "both": True}])
        self.assertEqual((parts["lib"]["code"], parts["lib"]["note"]), (["app/lib/"], "keep it small"))
        self.assertEqual((d["text"], d["h"], d["problems"], d["draft"]), (MAP, site.text_hash(MAP), [], None))

    def test_a_map_without_a_plan(self):
        """M019, M057: a project's own map has no steps to count."""
        plain = mapview.map_data(MAP, None, target="Films", kind="project")
        self.assertEqual((plain["whole"], {p["total"] for p in plain["parts"]}, plain["loose"]), ({"done": 0, "total": 0}, {0}, []))

    def test_any_words_read_back_the_same(self):
        """M020: what a map says travels as data, whatever it looks like."""
        odd = mapview.map_data(MAP.replace("your films", "</script><b>&"), None, target="Films", kind="project")
        self.assertEqual(json.loads(json.dumps(odd))["parts"][0]["line"], "</script><b>&")

    def test_a_draft(self):
        """M023: your edits not saved yet are said beside the map; the same text is no draft."""
        mine = MAP.replace("your films", "every film")
        d = film(current=MAP)
        self.assertIsNone(d["draft"])
        d = mapview.map_data(mine, STEPS, target="Films", kind="build", editable=True, current=MAP, busy=True)
        self.assertEqual((len(d["draft"]["changes"]), d["draft"]["busy"], d["h"]), (1, True, site.text_hash(mine)))
        self.assertIn("Library", d["draft"]["changes"][0])
        self.assertTrue(d["draft"]["after"])
        moved = MAP.replace("  - engine: Engine | resumes\n  - rules: Rules | quiet hours\n", "  - rules: Rules | quiet hours\n  - engine: Engine | resumes\n")
        self.assertEqual(film(current=moved)["draft"]["changes"], ["Only the order of parts changed: saving changes nothing else."])
        self.assertEqual(mapview.map_data(MAP.replace("\n", "\r\n"), STEPS, target="Films", kind="build", current=MAP)["draft"], None)

    def test_a_map_that_cannot_be_read(self):
        """M019: a broken map is its problems and its text, never a crash."""
        for text in ("", "x", "# Map: X\n\n## Parts\n- a: A\n- a: B\n", "# Map\n## Parts\nprose\n"):
            with self.subTest(text=text):
                d = mapview.map_data(text, None, target="Films", kind="project", title="Films", current=MAP)
                self.assertEqual((d["parts"], d["top"], d["connections"], d["text"], d["title"]), ([], [], [], text, "Films"))
                self.assertTrue(d["problems"])
                self.assertEqual(d["draft"]["changes"], [])
        d = mapview.map_data("x", STEPS, target="Films", kind="build")
        self.assertEqual((d["whole"], d["loose"], d["title"]), ({"done": 1, "total": 3}, [], "Map"))

    def test_looks(self):
        """M023: the look that was picked; one that went or was never there is the default."""
        self.assertEqual((mapview.DEFAULT_LOOK, list(mapview.LOOKS.items())),
                         ("board", [("board", "Board colours"), ("calm", "Rooms colours"), ("palace", "Mind palace")]))
        for saved, want in (("board", "board"), ("calm", "calm"), ("palace", "palace"), ("rooms", "board"), ("sky", "board"), (None, "board"),
                            (["palace"], "board"), ("", "board")):
            self.assertEqual(mapview.look_of({"map_look": saved}), want)
        self.assertEqual(mapview.look_of({}), "board")

    def test_the_shape(self):
        """E07, M019: MapView is in the contract, and the fixtures have the maps the pages are drawn from."""
        import webfixtures
        shapes = json.loads((FIXTURES / "SHAPES.json").read_text(encoding="utf-8"))
        for d in (self.d, mapview.map_data("x", None, target="F", kind="rough"), film(current=MAP + "- lib -> dl: x\n"),
                  film(extra={"engine": [{"title": "Calls made here", "text": "", "items": [
                      {"text": "Step 01: **x**", "button": {"label": "Reverse this", "action": "call.reverse", "target": "Films", "fields": {"call": "01-1"}}}]}]})):
            self.assertEqual(webfixtures.problems(d, "MapView", shapes), [])
        names = {p.stem for p in FIXTURES.glob("map-*.json")}
        self.assertTrue({"map-build", "map-project", "map-rough", "map-draft", "map-broken", "map-one", "map-deep", "map-wide", "map-loop",
                         "map-long-names", "map-odd-names"} <= names, names)
        sizes = {n: len(json.loads((FIXTURES / f"{n}.json").read_text(encoding="utf-8"))["parts"]) for n in names}
        self.assertEqual((sizes["map-one"], sizes["map-broken"]), (1, 0))
        self.assertGreaterEqual(sizes["map-wide"], 24)
        self.assertGreaterEqual(max(p["depth"] for p in json.loads((FIXTURES / "map-deep.json").read_text(encoding="utf-8"))["parts"]), 4)


class Model(Checks):
    DATA = {"film": film(), "deep": mapview.map_data(DEEP, None, target="Deep", kind="project"), "none": mapview.map_data("x", None, target="F", kind="rough")}
    SCRIPT = r"""
    const M = async (d) => (await load("map/model.ts")).model(d);
    const pairs = (links) => links.map((l) => `${l.a}>${l.b}:${l.items.length}`);
    await check("the parts", async () => {
      const m = await M(DATA.film);
      assert.deepEqual([[...m.kids("")], [...m.kids("dl")], [...m.path("engine")], [...m.path("")]], [["lib", "dl"], ["engine", "rules"], ["dl", "engine"], []]);
      assert.deepEqual([m.inside("engine", "dl"), m.inside("dl", "dl"), m.inside("lib", "dl"), m.inside("lib", ""), m.inside("dl", "engine")], [true, true, false, true, false]);
      assert.deepEqual([[...m.shown("")], [...m.shown("dl")]], [["lib", "dl"], ["lib", "dl", "engine", "rules"]]);
      assert.equal(m.levels, 2);
      assert.throws(() => m.part("nope"));
    });
    await check("the lines", async () => {
      const m = await M(DATA.film);
      assert.deepEqual(pairs(m.links(m.shown(""))), ["lib>dl:1"]);                  // a part stands for the parts inside it
      assert.deepEqual(pairs(m.links(m.shown("dl"))), ["lib>engine:1", "rules>engine:1"]);
      const top = m.board(""), dl = m.board("dl");
      assert.deepEqual([[...top.nodes], pairs(top.inner), pairs(top.outer), [...top.ghosts]], [["lib", "dl"], ["lib>dl:1"], [], []]);
      assert.deepEqual([[...dl.nodes], pairs(dl.inner), pairs(dl.outer), [...dl.ghosts]], [["engine", "rules"], ["rules>engine:1"], ["lib>engine:1"], ["lib"]]);
      const deep = await M(DATA.deep);
      assert.deepEqual(pairs(deep.board("").inner), ["p0>z:1"]);
      assert.deepEqual([...deep.board("p3").ghosts], ["z"]);
    });
    await check("how far", async () => {
      const m = await M(DATA.film);
      assert.deepEqual([m.frac(""), m.frac("dl"), m.frac("engine"), m.frac("rules"), m.frac("lib")], [1 / 3, .5, 1, 0, 1]);     // in the code: full
      assert.deepEqual([m.count(""), m.count("dl"), m.count("lib")], ["1 of 3", "1 of 2", ""]);
      const d = await M(DATA.deep);
      assert.deepEqual([d.frac("z"), d.frac("")], [null, 0]);
    });
    await check("how deep", async () => {
      const d = await M(DATA.deep);
      assert.equal(d.levels, 5);
      const open = (at, depth) => ["p0", "p1", "p2", "p3", "p4"].filter((id) => d.opens(id, at, depth));
      assert.deepEqual([open("", 1), open("", 2), open("", 3), open("p1", 1), open("p1", 2)], [[], ["p0"], ["p0", "p1"], ["p0", "p1"], ["p0", "p1", "p2"]]);
    });
    await check("the address", async () => {
      const m = await M(DATA.film), { placeUrl } = await load("map/model.ts");
      const at = (q) => ({...m.place(q)});
      assert.deepEqual([at({in: "dl", part: "engine"}), at({in: "lib"}), at({in: "engine", part: "nope"}), at({}), at({in: "nope", part: "lib"})],
        [{at: "dl", part: "engine"}, {at: "", part: ""}, {at: "dl", part: ""}, {at: "", part: ""}, {at: "", part: "lib"}]);    // you can only be in a part with parts
      for (const id of ["__proto__", "constructor", "toString"]) assert.deepEqual(at({in: id, part: id}), {at: "", part: ""});
      assert.equal(placeUrl("/app/Films?tab=map&in=x&part=y&z=1", {at: "dl", part: "a&b"}), "/app/Films?tab=map&z=1&in=dl&part=a%26b");
      assert.equal(placeUrl("/idea/x", {at: "", part: ""}), "/idea/x");
      assert.equal(placeUrl("/app/Films?tab=map&in=x", {at: "", part: ""}), "/app/Films?tab=map");
    });
    await check("no parts", async () => {
      const m = await M(DATA.none);
      assert.deepEqual([[...m.kids("")], [...m.board("").nodes], m.levels, m.frac("")], [[], [], 1, 0]);
    });
    """

    def test_the_parts(self):
        """M019, M023: which parts hold which, and which are seen from inside a part."""
        self.passes("the parts", "no parts")

    def test_the_lines(self):
        """M021: a line to a part you don't see goes to the part that holds it; what is outside this board stands at its edge."""
        self.passes("the lines")

    def test_how_far(self):
        """M022, M057: a part's share of built steps; in the code without steps is whole, and nothing at all is null."""
        self.passes("how far")

    def test_how_deep(self):
        """M023: the depth slider: one level more each time, and the part you are in is always open."""
        self.passes("how deep")

    def test_the_address(self):
        """M023: where you are is in the address, and an address that no longer fits leads to the nearest place."""
        self.passes("the address")


class Card(Checks):
    DATA = {"film": film(), "plain": mapview.map_data(MAP, None, target="Films", kind="project"), "rough": mapview.map_data(MAP, None, target="Films", kind="rough"),
            "extra": film(extra={"engine": [{"title": "In the guide book", "text": "It **resumes** <b>."},
                                            {"title": "Calls made here", "text": "", "items": [
                                                {"text": "Step 01: **chunked** instead of whole", "button": {"label": "Reverse this", "action": "call.reverse", "target": "Films/20261201-films", "fields": {"call": "01-1"}}},
                                                {"text": "Step 01: **retried**", "note": "You asked to reverse it on 16 Dec."}]}]}),
            "none": mapview.map_data(MAP.replace("  code: app/lib/\n", ""), STEPS, target="Films", kind="build"),
            "odd": mapview.map_data(MAP.replace("Engine | resumes", "<b>E</b> | </script>&").replace("allows", "<i>x</i>"), STEPS, target="Films", kind="build")}
    SCRIPT = r"""
    const sheet = async (d, id) => { const m = (await load("map/model.ts")).model(d); return (await load("map/card.ts")).card(m, id, "/app/Films?tab=map"); };
    const one = (t, name) => classed(t, name).map((x) => text(x).replace(/\s+/g, " ").trim());
    await check("a part", async () => {
      const c = await sheet(DATA.film, "engine");
      assert.deepEqual(one(c, "path"), ["Films / Downloads"]);
      assert.deepEqual(having(classed(c, "path"), "href").map((a) => [a.attrs.href, a.attrs["data-in"], a.attrs["data-part"]]), [["/app/Films?tab=map", "", ""], ["/app/Films?tab=map&in=dl", "dl", ""]]);
      assert.deepEqual(flat(c).filter((x) => x.tag === "h2").map((x) => text(x).trim()), ["Engine"]);
      assert.deepEqual(one(c, "prog"), ["1 of 1 step built"]);
      assert.deepEqual(one(c, "links").length, 1);
      const rows = flat(classed(c, "links")).filter((x) => x.tag === "li");
      assert.deepEqual(rows.map((r) => [one(r, "dir")[0], text(r).replace(/\s+/g, " ")]), [["from", "fromLibrarysends what to get (one at a time)"], ["with", "withRulesallows"]]);
      assert.deepEqual(having(rows, "href").map((a) => a.attrs.href), ["/app/Films?tab=map&part=lib", "/app/Films?tab=map&in=dl&part=rules"]);
      assert.ok(classed(c, "lit").length === 1);
    });
    await check("the other way", async () => {
      const c = await sheet(DATA.film, "lib");
      assert.deepEqual(one(classed(c, "links"), "dir"), ["to"]);
    });
    await check("a part that holds parts", async () => {
      const c = await sheet(DATA.film, "dl");
      assert.deepEqual(one(c, "prog"), ["1 of 2 steps built, with the parts inside it"]);
      const rows = flat(classed(c, "steps")).filter((x) => x.tag === "li").map((x) => text(x).replace(/\s+/g, " ").trim());
      assert.ok(rows[0].endsWith("01Resume downloads (Engine)") && rows[1].endsWith("02Quiet hours (Rules) optional"), JSON.stringify(rows));
      assert.ok(text(c).includes("Inside it") && text(c).includes("Built in these steps"));
      assert.deepEqual(flat(classed(c, "steps")).filter((x) => x.tag === "li").map((x) => String(x.attrs.class ?? "").includes("done")), [true, false]);
    });
    await check("a part in the code", async () => {
      const c = await sheet(DATA.film, "lib");
      assert.deepEqual(one(c, "keep"), ["Keep in mindkeep it small"]);
      assert.deepEqual(one(c, "prog"), ["Already in your code; this work doesn't change it"]);
      assert.equal(classed(c, "lit").length, 1);
      assert.ok(text(c).includes("Its code") && text(c).includes("app/lib/"));
      assert.deepEqual(one(await sheet(DATA.none, "lib"), "prog"), ["No step builds it yet"]);
    });
    await check("the other maps", async () => {
      assert.deepEqual([one(await sheet(DATA.plain, "lib"), "prog"), one(await sheet(DATA.plain, "dl"), "prog"), one(await sheet(DATA.rough, "lib"), "prog"), one(await sheet(DATA.rough, "dl"), "prog")],
        [["In your code"], ["Not in the code yet"], ["In your code"], ["Not planned yet: the planning run names the steps that build it"]]);
      const c = await sheet(DATA.plain, "dl");
      assert.ok(!text(c).includes("Built in these steps") && classed(c, "none").length === 1);
    });
    await check("what the page adds", async () => {
      const c = await sheet(DATA.extra, "engine");
      assert.ok(text(c).includes("In the guide bookIt resumes <b>."));
      assert.ok(flat(c).filter((x) => x.tag === "strong").map(text).includes("resumes"));
      assert.ok(text(c).includes("Calls made here") && text(c).includes("You asked to reverse it on 16 Dec."));
      const [btn] = flat(c).filter((x) => x.tag === "button" && x.attrs["data-act"] === "call.reverse");
      assert.ok(btn, "a Reverse this button");
      assert.deepEqual([text(btn), btn.attrs["data-target"], JSON.parse(btn.attrs["data-fields"])], ["Reverse this", "Films/20261201-films", {call: "01-1"}]);
    });
    await check("odd words", async () => {
      const c = await sheet(DATA.odd, "engine");
      assert.ok(text(c).includes("<b>E</b>") && text(c).includes("</script>&") && text(c).includes("<i>x</i>"));
      assert.ok(!flat(c).some((x) => ["b", "i", "script"].includes(x.tag) && text(x) !== "1 of 1"));
    });
    """

    def test_a_part(self):
        """M021, M043: where it sits, "1 of 1 step built", and what it works with, each with its way, label and note."""
        self.passes("a part", "the other way")

    def test_a_part_that_holds_parts(self):
        """M021, M043: the inner parts' steps with their part's name and "optional", and links into them."""
        self.passes("a part that holds parts")

    def test_a_part_in_the_code(self):
        """M021: a note is "Keep in mind", code without steps is a full moon, and neither is "No step builds it yet"."""
        self.passes("a part in the code")

    def test_the_other_maps(self):
        """M040, M057: a proposal's rough map says "Not planned yet", a project's own "Not in the code yet", and neither shows steps."""
        self.passes("the other maps")

    def test_what_the_page_adds(self):
        """M021: more about a part (its place in the guide book) comes last, as Markdown."""
        self.passes("what the page adds")

    def test_odd_words(self):
        """M020: a name that looks like HTML is a name."""
        self.passes("odd words")


class Camera(Checks):
    SCRIPT = r"""
    const near = (a, b, d = 1e-6) => assert.ok(Math.abs(a - b) < d, `${a} isn't ${b}`);
    const area = {x: 0, y: 56, w: 1000, h: 600}, lim = {min: .3, max: 1.8};
    await check("fit", async () => {
      const { fit } = await load("map/camera.ts");
      for (const box of [{x: 0, y: 0, w: 500, h: 100}, {x: -300, y: 900, w: 100, h: 2000}, {x: 5, y: 5, w: 1, h: 1}, {x: 0, y: 0, w: 2000, h: 1000}]) {
        const c = fit(box, area, lim);
        assert.ok(c.k >= lim.min && c.k <= lim.max);
        near(box.x * c.k + c.x + box.w * c.k / 2, area.x + area.w / 2); near(box.y * c.k + c.y + box.h * c.k / 2, area.y + area.h / 2);
        if (c.k > lim.min) assert.ok(box.w * c.k <= area.w && box.h * c.k <= area.h);
      }
      for (const box of [{x: 0, y: 0, w: 0, h: 0}, {x: 0, y: 0, w: 1e9, h: 1}]) for (const v of Object.values(fit(box, {x: 0, y: 0, w: 0, h: 0}, lim))) assert.ok(Number.isFinite(v));
    });
    await check("zoom", async () => {
      const { zoomAt, toWorld } = await load("map/camera.ts");
      const cam = {x: 40, y: -20, k: 1}, p = {x: 300, y: 200};
      for (const f of [1.35, 1 / 1.35, 100, 0.001]) {
        const next = zoomAt(cam, p, f, lim);
        assert.ok(next.k >= lim.min && next.k <= lim.max);
        near(toWorld(next, p).x, toWorld(cam, p).x); near(toWorld(next, p).y, toWorld(cam, p).y);        // the place under the pointer stays
      }
    });
    await check("glide", async () => {
      const { glide } = await load("map/camera.ts");
      const a = {x: 0, y: 0, k: .5}, b = {x: -400, y: 90, k: 1.5};
      for (const [u, want] of [[0, a], [1, b]]) { const got = glide(a, b, area, u); near(got.x, want.x); near(got.y, want.y); near(got.k, want.k); }
      let last = a.k;
      for (let u = .1; u <= 1; u += .1) { const k = glide(a, b, area, u).k; assert.ok(k >= last); last = k; }
    });
    """

    def test_the_camera(self):
        """M023: the whole map fits and stands in the middle, zooming keeps the place under the pointer, a flight goes from here to there."""
        self.passes("fit", "zoom", "glide")


class Stage(Checks):
    DATA = {"film": film(), "look": film(look="palace"), "locked": mapview.map_data(MAP, None, target="Films", kind="project"),
            "changed": mapview.map_data(MAP.replace("Engine |", "Motor |").replace("  - rules: Rules | quiet hours\n", "").replace("- rules <-> engine: allows\n", ""), STEPS,
                                        target="Films/20261201-films", kind="build", editable=True, current=MAP),
            "broken": mapview.map_data("# Map: X\n## Parts\n<b>prose</b>\n", None, target="Films", kind="build", editable=True, title="Films", current=MAP),
            "one": mapview.map_data("# Map: X\n\n## Parts\n- a: A\n", None, target="Films", kind="build", editable=True),
            "nest": mapview.map_data(DEEP, None, target="Films", kind="project"),
            "cut": mapview.map_data("# Map: Deep\n\n## Parts\n- p0: P0\n  - p1: P1\n    - q: Q\n- z: Z\n", None, target="Films", kind="project")}
    SCRIPT = r"""
    async function open(d = DATA.film, url = "/app/Films?tab=map", more = {}) {
      const { openMap } = await load("map/stage.ts");
      const { doc, host } = newPage();
      const w = {doc, host, url, urls: [], acts: [], looks: [], stored: new Map(), keys: [], ...more};
      const tools = {doc, reduced: true, here: () => w.url, push: (u) => { w.url = u; w.urls.push(u); }, onBack: (fn) => { w.back = fn; return () => { w.back = null; }; },
        onKey: (fn) => { w.keys.push(fn); return () => { w.keys.splice(w.keys.indexOf(fn), 1); }; }, act: async (action, target, fields) => { w.acts.push([action, target, fields]); return true; },
        load: (k) => w.stored.get(k) ?? null, save: (k, v) => { w.stored.set(k, v); }, size: (e) => ({w: 252, h: 120 + 10 * e.textContent.length % 200}), area: () => ({w: 1200, h: 800}),
        frame: (fn) => { setImmediate(() => fn(performance.now())); return 0; }, later: (ms, fn) => { w.later = fn; },
        onSize: (fn) => { w.sized = fn; return () => { w.sized = null; }; }};
      w.map = openMap(host, d, tools); await settle();
      w.at = (cls) => [...walk(host)].filter((n) => (n.getAttribute("class") ?? "").split(" ").includes(cls));
      w.by = (k, v) => [...walk(host)].filter((n) => n.getAttribute(k) === v);
      w.key = async (key, target = host) => { for (const fn of [...w.keys]) fn({key, target, preventDefault() {}}); await settle(); };
      w.words = () => w.at("where")[0].textContent.replace(/\s+/g, " ").trim();
      return w;
    }
    const host1 = (w) => w.at("mp-stage")[0];
    await check("the stage", async () => {
      const w = await open();
      const stage = host1(w);
      assert.equal(stage.tagName, "SECTION");
      for (const cls of ["view", "world", "bar", "where", "zoom", "panel", "hint", "dock", "toast"]) assert.equal(w.at(cls).length, 1, cls);
      for (const z of ["out", "in", "home", "big"]) assert.equal(w.by("data-zoom", z).length, 1, z);
      assert.deepEqual([...walk(w.at("dock")[0])].filter((n) => n.hasAttribute("data-look-pick")).map((n) => [n.getAttribute("data-look-pick"), n.textContent, n.getAttribute("aria-pressed")]),
        [["board", "Board colours", "true"], ["calm", "Rooms colours", "false"], ["palace", "Mind palace", "false"]]);
      assert.equal(stage.getAttribute("aria-label"), "The map of Films");
      for (const b of byTag(w.host, "button")) assert.ok(b.textContent.trim() || b.getAttribute("aria-label"), "a button without a name");
      assert.equal(w.words(), "Films");
    });
    await check("around the map", async () => {
      const w = await open();
      const link = () => w.host.childNodes.length && [...walk(w.host)].find((n) => n.getAttribute("data-part") === "lib" && n.tagName === "A");
      w.map.go({at: "dl", part: "engine"}); await settle();
      assert.deepEqual(w.urls, ["/app/Films?tab=map&in=dl&part=engine"]);
      assert.equal(w.words(), "Films / Downloads");
      assert.ok(w.at("panel")[0].textContent.includes("Engine") && w.at("panel")[0].getAttribute("class").includes("open"));
      const e = await fire(link(), "click");
      assert.ok(e.defaultPrevented);
      assert.equal(w.urls.at(-1), "/app/Films?tab=map&part=lib");
      assert.ok(!(await fire(link() ?? w.at("where")[0], "click", {ctrlKey: true})).defaultPrevented);
      w.url = "/app/Films?tab=map&in=dl"; w.back(); await settle();
      assert.equal(w.words(), "Films / Downloads");
      assert.equal(w.urls.length, 2);                                            // Back adds no place of its own
      const v = await open(DATA.film, "/app/Films?tab=map&in=nope&part=rules");
      assert.ok(v.at("panel")[0].textContent.includes("Rules"));
    });
    await check("keys", async () => {
      const w = await open(DATA.film, "/app/Films?tab=map&in=dl&part=engine");
      await w.key("Escape"); assert.equal(w.url, "/app/Films?tab=map&in=dl");
      await w.key("Escape"); assert.equal(w.url, "/app/Films?tab=map");
      await w.key("Escape"); assert.equal(w.urls.length, 2);
      const typing = w.doc.createElement("textarea");
      w.map.go({at: "", part: "lib"}); await settle();
      await w.key("Escape", typing); assert.equal(w.url, "/app/Films?tab=map&part=lib");       // Escape in a box is the box's
      w.map.close();
      assert.deepEqual([w.keys.length, w.back, w.sized], [0, null, null]);
    });
    await check("the slider", async () => {
      const w = await open();
      const slider = () => [...walk(w.host)].find((n) => n.getAttribute("type") === "range");
      assert.deepEqual([slider().getAttribute("min"), slider().getAttribute("max"), slider().value], ["1", "2", "2"]);
      slider().value = "1"; await fire(slider(), "input");
      const again = await open(DATA.film, undefined, {stored: w.stored});
      assert.equal(slider.call(null) && [...walk(again.host)].find((n) => n.getAttribute("type") === "range").value, "1");
      const odd = await open(DATA.film, undefined, {stored: new Map([...w.stored.keys()].map((k) => [k, "many"]))});
      assert.equal([...walk(odd.host)].find((n) => n.getAttribute("type") === "range").value, "2");
      assert.equal([...walk((await open(DATA.one)).host)].filter((n) => n.getAttribute("type") === "range").length, 0);      // one level: no slider
    });
    await check("looks", async () => {
      const { register } = await load("map/looks.ts");
      const calls = [];
      const fake = (name) => (api) => { calls.push(name); return {hint: "about " + name, show: (p) => { calls.push(`${name} ${p.at}/${p.part}`); }, home() { calls.push(name + " home"); }, update() { calls.push(name + " update"); }, close() { calls.push(name + " close"); }}; };
      register("board", fake("board")); register("palace", fake("palace"));
      register("calm", () => { throw new Error("broken look"); });
      const w = await open();
      assert.deepEqual(calls, ["board", "board /"]);
      assert.equal(w.at("hint")[0].textContent, "about board");
      await fire(w.by("data-look-pick", "palace")[0], "click");
      assert.deepEqual(calls.slice(2), ["board close", "palace", "palace /"]);
      assert.deepEqual(w.acts, [["map.look", "", {look: "palace"}]]);
      assert.ok(host1(w).getAttribute("class").includes("look-palace") && !host1(w).getAttribute("class").includes("look-board"));
      await fire(w.by("data-look-pick", "palace")[0], "click");
      assert.equal(w.acts.length, 1);
      await fire(w.by("data-zoom", "home")[0], "click");
      assert.equal(calls.at(-1), "palace home");
      w.sized(); await settle();                                                 // another window size: the look shows its place again
      assert.equal(calls.at(-1), "palace /");
      await fire(w.by("data-look-pick", "calm")[0], "click");                    // a look that breaks: the plain one, with every part
      for (const name of ["Library", "Downloads"]) assert.ok(w.at("world")[0].textContent.includes(name), name);
      w.map.update(DATA.look); await settle();                                   // the page's data comes again: your look stays
      assert.ok(host1(w).getAttribute("class").includes("look-calm"));
      const v = await open(DATA.look);
      assert.ok(host1(v).getAttribute("class").includes("look-palace"));
      const odd = await open({...DATA.film, look: "sky"});
      assert.ok(host1(odd).getAttribute("class").includes("look-board"));
    });
    const forms = (w) => byTag(w.host, "form").map((f) => ({act: f.getAttribute("data-act"), target: f.getAttribute("data-target"), f,
      fields: {...JSON.parse(f.getAttribute("data-fields") ?? "{}"), ...Object.fromEntries(f.elements.filter((e) => e.name).map((e) => [e.name, e.type === "checkbox" ? e.checked : e.value]))}}));
    await check("changing a part", async () => {
      const w = await open(DATA.film, "/app/Films?tab=map&in=dl&part=engine"), h = DATA.film.h;
      const of = (act) => forms(w).filter((x) => x.act === act);
      for (const x of forms(w)) assert.deepEqual([x.target, x.fields.h], ["Films/20261201-films", h], x.act);
      assert.deepEqual(of("map.edit").map((x) => x.fields), [{h, part: "engine", name: "Engine", line: "resumes", note: ""}]);
      assert.deepEqual(of("map.move").map((x) => [x.fields.part, x.fields.inside]), [["engine", "dl"]]);
      const places = (x) => [...walk(x.f)].filter((n) => n.tagName === "OPTION").map((n) => n.getAttribute("value"));
      assert.deepEqual(places(of("map.move")[0]), ["", "lib", "dl", "rules"]);       // never into itself
      assert.deepEqual(of("map.remove").map((x) => x.fields), [{h, part: "engine"}]);
      assert.deepEqual(of("map.edit_connection").map((x) => x.fields), [{h, k: 0, label: "sends what to get", note: "one at a time", both: false}, {h, k: 1, label: "allows", note: "", both: true}]);
      assert.deepEqual(of("map.disconnect").map((x) => x.fields), [{h, k: 0}, {h, k: 1}]);
      const [c] = of("map.connect");
      assert.deepEqual([c.fields.part, c.fields.label, c.fields.note, c.fields.both, places(c)], ["engine", "", "", false, ["lib", "dl", "rules"]]);
      const [a] = of("map.add");
      assert.deepEqual([a.fields.inside, a.fields.name, a.fields.line], ["dl", "", ""]);                                         // where you are
      assert.deepEqual(of("map.text").map((x) => x.fields.text), [DATA.film.text]);
      w.map.go({at: "", part: "dl"}); await settle();
      assert.match(of("map.remove")[0].f.textContent, /2 parts inside it/);
      assert.deepEqual([of("map.add")[0].fields.inside, places(of("map.move")[0])], ["", ["", "lib"]]);
      assert.equal(of("map.save").length + of("map.discard").length, 0);
      const only = await open(DATA.locked, "/app/Films?tab=map&part=lib");
      assert.equal(forms(only).length, 0);
    });
    await check("a draft", async () => {
      const w = await open(DATA.changed);
      const [draft] = w.at("draft");
      for (const c of DATA.changed.draft.changes) assert.ok(draft.textContent.includes(c), c);
      assert.deepEqual(forms(w).filter((x) => /save|discard/.test(x.act)).map((x) => [x.act, x.fields.h]), [["map.save", DATA.changed.h], ["map.discard", DATA.changed.h]]);
      const save = () => [...walk(w.at("draft")[0])].find((n) => n.tagName === "BUTTON" && n.parentNode.getAttribute("data-act") === "map.save" || n.getAttribute("data-act") === "map.save" && n.tagName === "BUTTON" || (n.tagName === "BUTTON" && /^Save/.test(n.textContent)));
      assert.ok(!save().hasAttribute("disabled"));
      w.map.update({...DATA.changed, draft: {...DATA.changed.draft, busy: true}}); await settle();
      assert.ok(save().hasAttribute("disabled"));
      w.map.update(DATA.film); await settle();
      assert.equal(w.at("draft").length, 0);
    });
    await check("new data", async () => {
      const w = await open(DATA.film, "/app/Films?tab=map&in=dl&part=engine");
      const line = () => forms(w).find((x) => x.act === "map.edit").f.elements.find((e) => e.name === "line");
      const box = line(); box.value = "half a thought"; box.focus();
      w.map.update({...DATA.film, h: "new"}); await settle();
      assert.ok(line() === box && box.value === "half a thought" && w.doc.activeElement === box);
      assert.equal(forms(w).find((x) => x.act === "map.edit").fields.h, "new");
      assert.equal(w.words(), "Films / Downloads");
      w.map.go({at: "dl", part: "rules"}); await settle();
      assert.equal(line().value, "quiet hours");                                  // another part's form is another form
      w.map.update(DATA.changed); await settle();                                 // the part you had open is gone
      assert.ok(!w.at("panel")[0].getAttribute("class").includes("open"));
      assert.equal(w.words(), "Films / Downloads");
      w.url = "/app/Films?tab=map&part=lib"; w.map.update(DATA.changed); await settle();      // a link elsewhere on the page led to another place
      assert.equal(w.words(), "Films");
      assert.ok(w.at("panel")[0].textContent.includes("Library"));
      const v = await open(DATA.nest, "/app/Films?tab=map&in=p2");
      assert.equal(v.words(), "Deep / P0 / P1 / P2");
      v.map.update(DATA.cut); await settle();                                                   // where you were is gone: the nearest part around it
      assert.equal(v.words(), "Deep / P0 / P1");
      v.map.update(DATA.cut); await settle();
      assert.equal(v.words(), "Deep / P0 / P1");
    });
    await check("a broken map", async () => {
      const w = await open(DATA.broken);
      for (const p of DATA.broken.problems) assert.ok(w.host.textContent.includes(p), p);
      assert.equal(byTag(w.host, "b").filter((n) => n.textContent === "prose").length, 0);
      assert.deepEqual(forms(w).filter((x) => x.act === "map.text").map((x) => x.fields.text), [DATA.broken.text]);
      w.map.update(DATA.film); await settle();
      assert.equal(w.words(), "Films");
    });
    """

    def test_the_stage(self):
        """M023: the view and world, where you are, the zoom buttons, the panel, hint, toast and the dock of looks."""
        self.passes("the stage")

    def test_around_the_map(self):
        """M023: going into a part and opening one change the address, Back works, and Ctrl-click is the browser's."""
        self.passes("around the map", "keys", "the slider")

    def test_looks(self):
        """M023, M024: each look registers itself; one that isn't known is the default, one that breaks is the plain one; your pick is saved once."""
        self.passes("looks")

    def test_changing_a_part(self):
        """M021, M023: every change is a form with the part and the hash of the map you see; a map that isn't yours to change has none."""
        self.passes("changing a part")

    def test_a_draft(self):
        """M023: your draft says what it changes, with Save and Discard; Save waits while a run is working on the map."""
        self.passes("a draft")

    def test_new_data(self):
        """U028, M023: when the page's data comes again you stay where you are, with what you were typing."""
        self.passes("new data", "a broken map")


class Files(unittest.TestCase):
    def test_the_styles_stay_on_the_stage(self):
        """M024: the map's styles change nothing outside its stage and what stands under it."""
        for path in sorted(SRC.rglob("*.css")):
            if not (path.name in ("map.css", "board.css", "palace.css") or path.name.startswith("map-")
                    or "map" in path.relative_to(SRC).parts[:-1]):
                continue
            css = re.sub(r"/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S)
            css = re.sub(r"@keyframes\s+([\w-]+)\s*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", lambda m: self.assertTrue(m[1].startswith("mp-"), m[1]) or "", css)
            for heads in re.findall(r"([^{};]+)\{", re.sub(r"@(?:media|supports)[^{]*\{", "", css)):
                for head in re.split(r",(?![^(]*\))", heads.replace("}", "")):
                    with self.subTest(file=path.name, rule=head.strip()):
                        self.assertRegex(head, r"\.mp-(stage|under)\b")
        self.assertTrue((STATIC / "map.css").exists())

    def test_the_map_is_loaded_only_where_it_is(self):
        """S051: a page without a map doesn't load its script."""
        for path in SRC.rglob("*.ts"):
            if "map" in path.relative_to(SRC).parts[:-1]:
                continue
            self.assertNotRegex(path.read_text(encoding="utf-8"), r'(?m)^\s*import\s+(?!type\b)[^;]*["\']\./(\.\./)*map/', path.name)


@unittest.skipUnless(EDGE, "Edge isn't on this PC")
class InTheBrowser(unittest.TestCase):
    def test_a_map_is_drawn(self):
        """M023, M024, S051: in a real browser, under the page's policy, the Map tab draws its map and opens the part in the address."""
        with serving(views={"app": lambda ctx, query: {"map": film()}}) as get:
            page, said = in_edge(get.base + "/app/Demo?tab=map&in=dl&part=engine")
        for words in ("Films", "Downloads", "Engine", "Rules", "1 of 1", "sends what to get"):
            self.assertIn(words, page)
        self.assertRegex(page, r'class="[^"]*\bmp-stage\b')
        self.assertNotIn("Content Security Policy", said)
        self.assertNotRegex(said, r"CONSOLE.*(Uncaught|SyntaxError|TypeError)")


if __name__ == "__main__":
    unittest.main()
