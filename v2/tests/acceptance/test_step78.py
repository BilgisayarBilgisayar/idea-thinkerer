"""Acceptance tests of step 78 (S2 brief, recipe 1.4): the map's look (E26, SPEC 8.5).

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
The boards are laid out and their arrows drawn in Node, for every map of `fixtures\\map-*.json` and for many made-up ones.
"""
import support

import json
import unittest

if not (support.CODE / "steps" / "78-report.md").exists():
    raise unittest.SkipTest("step 78 isn't built yet (no v2\\steps\\78-report.md)")

from acceptance.test_step72 import EDGE, FIXTURES, Checks, in_edge, serving  # noqa: E402

from thinkerer.web.views import map as mapview  # noqa: E402

FILES = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(FIXTURES.glob("map-*.json"))}
ODD = "# Map: Odd\n\n## Parts\n- a: <b>A</b> | </script>&\n  - in: Inner\n    - deep: Deep\n- b: B\n\n## Connections\n- a -> b: <i>x</i>\n- b -> a: back\n"

GEOMETRY = r"""
const clear = (a, b) => ({x: Math.max(a.x, b.x) - Math.min(a.x + a.w, b.x + b.w), y: Math.max(a.y, b.y) - Math.min(a.y + a.h, b.y + b.h)});
function rng(seed) { let s = seed >>> 0; return () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; }; }
function made(seed) {                                       // a made-up board: parts of many heights, lines with loops, some parts outside
  const r = rng(seed * 7919 + 13), n = 1 + Math.floor(r() * 16), sizes = [], flows = [], seen = new Set();
  for (let i = 0; i < n; i++) sizes.push({id: "p" + seed + "-" + i, w: 252, h: 90 + Math.floor(r() * (r() < .2 ? 700 : 260)), ghost: false});
  const outside = Math.floor(r() * 4);
  for (let i = 0; i < outside; i++) sizes.push({id: "g" + i, w: 200, h: 80, ghost: true});
  const lines = Math.floor(r() * n * 1.8);
  for (let i = 0; i < lines; i++) {
    const a = sizes[Math.floor(r() * n)].id, b = sizes[Math.floor(r() * sizes.length)].id;
    if (a !== b && !seen.has(a + b)) { seen.add(a + b); flows.push(r() < .8 ? {a, b} : {a: b, b: a}); }
  }
  for (let i = 0; i < outside; i++) if (!flows.some((f) => f.a === "g" + i || f.b === "g" + i)) flows.push({a: "g" + i, b: sizes[0].id});
  return {sizes, flows: flows.filter((f, i) => flows.findIndex((g) => g.a === f.a && g.b === f.b) === i)};
}
async function placed(sizes, flows, moved) {
  const { place } = await load("map/layout.ts");
  const spots = place(sizes, flows, moved);
  return new Map(sizes.map((s) => [s.id, {...s, ...spots.get(s.id)}]));
}
async function boards() {                                   // every board of every fixture, and the made-up ones
  const { model } = await load("map/model.ts");
  const out = [];
  for (const [name, view] of Object.entries(DATA.files)) {
    const m = model(view);
    for (const at of ["", ...view.parts.filter((p) => p.children.length).map((p) => p.id)]) {
      const b = m.board(at);
      if (!b.nodes.length) continue;
      const tall = (id) => 96 + 38 * m.part(id).children.length + 18 * Math.ceil((m.part(id).name.length + m.part(id).line.length) / 30);
      out.push({name: `${name} at ${at || "the top"}`, sizes: [...b.nodes.map((id) => ({id, w: 252, h: tall(id), ghost: false})), ...b.ghosts.map((id) => ({id, w: 200, h: 80, ghost: true}))],
                flows: [...b.inner, ...b.outer].map((l) => ({a: l.a, b: l.b}))});
    }
  }
  for (let i = 0; i < 80; i++) out.push({name: "made up " + i, ...made(i)});
  return out;
}
function samples(d) {                                       // points along a path of M and C only
  const n = d.replace(/[MC,]/g, " ").trim().split(/\s+/).map(Number);
  assert.ok(/^M[^MC]+(C[^MC]+)+$/.test(d.trim()), "a path of M and C: " + d.slice(0, 80));
  assert.ok(n.every(Number.isFinite) && n.length >= 8 && (n.length - 2) % 6 === 0, d);
  const out = [], turns = [];
  let [x, y] = n, last = null;
  for (let i = 2; i < n.length; i += 6) {
    const [ax, ay, bx, by, cx, cy] = n.slice(i, i + 6);
    if (last) turns.push([last, [ax - x, ay - y]]);
    for (let k = i === 2 ? 0 : 1; k <= 40; k++) {
      const t = k / 40, u = 1 - t;
      out.push({x: u * u * u * x + 3 * u * u * t * ax + 3 * u * t * t * bx + t * t * t * cx, y: u * u * u * y + 3 * u * u * t * ay + 3 * u * t * t * by + t * t * t * cy});
    }
    last = [cx - bx, cy - by]; x = cx; y = cy;
  }
  return {points: out, turns};
}
const within = (p, r, by) => p.x > r.x + by && p.x < r.x + r.w - by && p.y > r.y + by && p.y < r.y + r.h - by;
const onEdge = (p, r) => !within(p, r, 1) && p.x >= r.x - 1 && p.x <= r.x + r.w + 1 && p.y >= r.y - 1 && p.y <= r.y + r.h + 1;
function away(p, points) {                                  // how far a point is from the line through these points
  let best = Infinity;
  for (let i = 1; i < points.length; i++) {
    const a = points[i - 1], b = points[i], dx = b.x - a.x, dy = b.y - a.y, t = Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / (dx * dx + dy * dy || 1)));
    best = Math.min(best, Math.hypot(p.x - a.x - t * dx, p.y - a.y - t * dy));
  }
  return best;
}
const twin = (flows, f) => (flows.some((g) => g.a === f.b && g.b === f.a) ? (f.a < f.b ? -1 : 1) : 0);
"""


class Layout(Checks):
    DATA = {"files": FILES}
    SCRIPT = GEOMETRY + r"""
    await check("room", async () => {
      for (const b of await boards()) {
        const at = [...(await placed(b.sizes, b.flows)).values()];
        for (const s of at) assert.ok(Number.isFinite(s.x) && Number.isFinite(s.y), b.name);
        for (let i = 0; i < at.length; i++) for (let j = i + 1; j < at.length; j++) {
          const p = at[i], q = at[j], c = clear(p, q), said = `${b.name}: ${p.id} and ${q.id}: ${JSON.stringify([p, q])}`;
          if (p.ghost !== q.ghost) assert.ok(c.x >= 180, said);                         // outside the board: room for an arrow and its words
          else if (p.ghost) assert.ok(c.x >= 24 || c.y >= 24, said);
          else assert.ok(c.x >= 252 || c.y >= Math.max(p.h, q.h) / 2 - .5, said);       // a part's width across, or half its height up and down
        }
      }
    });
    await check("left to right", async () => {
      for (const b of await boards()) {
        const next = new Map(b.sizes.map((s) => [s.id, b.flows.filter((f) => f.a === s.id).map((f) => f.b)]));
        const reach = (from, to, seen = new Set()) => from === to || (!seen.has(from) && (seen.add(from), next.get(from).some((n) => reach(n, to, seen))));
        const at = await placed(b.sizes, b.flows);
        for (const f of b.flows) {
          if (reach(f.b, f.a)) continue;                    // a loop has to go back somewhere
          const p = at.get(f.a), q = at.get(f.b);
          if (p.ghost && b.flows.some((g) => g.b === f.a)) continue;                    // outside, and it gets things too: it stands on the right
          assert.ok(p.x + p.w <= q.x, `${b.name}: ${f.a} isn't left of ${f.b}`);
        }
      }
    });
    await check("the same again", async () => {
      for (const b of (await boards()).slice(0, 60)) {
        const one = await placed(b.sizes, b.flows), two = await placed(b.sizes.map((s) => ({...s})), b.flows.map((f) => ({...f})));
        assert.deepEqual([...one], [...two], b.name);
      }
    });
    await check("not a grid", async () => {
      for (const n of [4, 9, 20]) {
        const sizes = Array.from({length: n}, (_, i) => ({id: "part-" + i, w: 252, h: 150, ghost: false}));
        const chain = sizes.slice(1).map((s, i) => ({a: sizes[i].id, b: s.id}));
        for (const flows of [[], chain.slice(0, 3)]) {
          const at = [...(await placed(sizes, flows)).values()];
          assert.equal(new Set(at.map((s) => Math.round(s.y))).size, n, "each at its own height");
          const w = Math.max(...at.map((s) => s.x + s.w)) - Math.min(...at.map((s) => s.x)), h = Math.max(...at.map((s) => s.y + s.h)) - Math.min(...at.map((s) => s.y));
          assert.ok(w / h > .4 && w / h < 8, `${n} parts: ${w} by ${h}`);              // neither one long row nor one long column
        }
        const other = await placed(sizes.map((s) => ({...s, id: "x" + s.id})), []);
        assert.notDeepEqual([...other.values()].map((s) => s.y), [...(await placed(sizes, [])).values()].map((s) => s.y));     // the scatter comes from the ids
      }
    });
    await check("where you put it", async () => {
      for (const b of (await boards()).slice(0, 40)) {
        const id = b.sizes[0].id, before = await placed(b.sizes, b.flows), after = await placed(b.sizes, b.flows, {[id]: {x: 5000.5, y: -321}, gone: {x: 1, y: 1}});
        assert.deepEqual([after.get(id).x, after.get(id).y], [5000.5, -321]);
        for (const s of b.sizes.slice(1)) assert.deepEqual(after.get(s.id), before.get(s.id), b.name);        // the others don't move for it
        assert.equal(after.size, b.sizes.length);
      }
    });
    await check("big boards", async () => {
      const sizes = Array.from({length: 120}, (_, i) => ({id: "n" + i, w: 252, h: 100 + (i * 37) % 300, ghost: false}));
      const flows = sizes.slice(1).map((s, i) => ({a: sizes[Math.floor(i / 3)].id, b: s.id}));
      const began = performance.now();
      await placed(sizes, flows); await placed([], []);
      assert.ok(performance.now() - began < 1500, "slow: " + (performance.now() - began));
    });
    """

    def test_room_between_parts(self):
        """E26: on every board no two parts overlap, with a part's width across or half its height up and down between them."""
        self.passes("room")

    def test_it_reads_left_to_right(self):
        """E26: what flows from one part to another goes from left to right, but where a loop closes."""
        self.passes("left to right")

    def test_the_same_map_the_same_board(self):
        """E26: the same map is laid out the same on every visit; the scatter comes from the parts' ids, and no two stand at one height."""
        self.passes("the same again", "not a grid", "big boards")

    def test_a_part_you_dragged(self):
        """E26: a part you put somewhere stays there, and the others stay where they were."""
        self.passes("where you put it")


class Arrows(Checks):
    DATA = {"files": FILES}
    SCRIPT = GEOMETRY + r"""
    const label = {w: 150, h: 26};
    await check("around the parts", async () => {
      const { arrow } = await load("map/arrows.ts");
      let drawn = 0;
      for (const b of await boards()) {
        const at = await placed(b.sizes, b.flows), all = [...at.values()];
        for (const f of b.flows) {
          const from = at.get(f.a), to = at.get(f.b), others = all.filter((r) => r !== from && r !== to);
          const got = arrow(from, to, others, twin(b.flows, f), label), { points, turns } = samples(got.d);
          const said = `${b.name}: ${f.a} to ${f.b}`;
          assert.ok(onEdge(points[0], from) && onEdge(points.at(-1), to), said + ": from edge to edge");
          for (const r of all) for (const p of points) assert.ok(!within(p, r, 2), `${said} goes through ${r.id}`);
          for (const [p, q] of turns) assert.ok((p[0] * q[0] + p[1] * q[1]) / ((Math.hypot(...p) || 1) * (Math.hypot(...q) || 1)) > .9, said + ": a corner");
          assert.ok(away(got.mid, points) < 6, said + ": the label isn't on the curve");
          const box = {x: got.mid.x - label.w / 2, y: got.mid.y - label.h / 2, ...label};
          for (const r of all) { const c = clear(box, r); assert.ok(c.x >= 0 || c.y >= 0, `${said}: the label covers ${r.id}`); }
          assert.ok(/^M[-\d. ,LMZz]+$/.test(got.head), "an arrowhead: " + got.head);
          drawn++;
        }
      }
      assert.ok(drawn > 200, String(drawn));
    });
    await check("the sides that face", async () => {
      const { arrow } = await load("map/arrows.ts");
      const a = {x: 0, y: 0, w: 252, h: 150}, b = {x: 600, y: 60, w: 252, h: 200};
      let p = samples(arrow(a, b, [], 0, label).d).points;
      assert.ok(Math.abs(p[0].x - 252) < 1 && Math.abs(p.at(-1).x - 600) < 1);
      p = samples(arrow(b, a, [], 0, label).d).points;
      assert.ok(Math.abs(p[0].x - 600) < 1 && Math.abs(p.at(-1).x - 252) < 1);
      const below = {x: 10, y: 500, w: 252, h: 150};
      p = samples(arrow(a, below, [], 0, label).d).points;
      assert.ok(Math.abs(p[0].y - 150) < 1 && Math.abs(p.at(-1).y - 500) < 1);
      const one = arrow(a, b, [], -1, label), two = arrow(b, a, [], 1, label);          // there and back are two curves
      assert.ok(Math.hypot(one.mid.x - two.mid.x, one.mid.y - two.mid.y) >= label.h);
    });
    await check("parts on parts", async () => {
      const { arrow } = await load("map/arrows.ts");
      const a = {x: 0, y: 0, w: 252, h: 150};
      for (const b of [a, {...a, x: 100, y: 20}, {...a, x: 252}, {x: 40, y: 40, w: 20, h: 20}, {x: 0, y: 1e6, w: 252, h: 150}])         // you may drag a part onto another
        for (const others of [[], [{...a, x: 50}], [{x: -5000, y: -5000, w: 10000, h: 10000}]]) samples(arrow(a, b, others, 0, label).d);
    });
    await check("quick", async () => {
      const { arrow } = await load("map/arrows.ts");
      const sizes = Array.from({length: 40}, (_, i) => ({id: "n" + i, w: 252, h: 100 + (i * 53) % 260, ghost: false}));
      const flows = sizes.slice(1).map((s, i) => ({a: sizes[Math.floor(i / 2)].id, b: s.id})), at = await placed(sizes, flows), all = [...at.values()];
      const draw = () => { for (const f of flows.slice(0, 6)) arrow(at.get(f.a), at.get(f.b), all.filter((r) => r.id !== f.a && r.id !== f.b), 0, label); };
      for (let i = 0; i < 20; i++) draw();
      const began = performance.now();
      for (let i = 0; i < 20; i++) draw();
      const ms = (performance.now() - began) / 20;
      assert.ok(ms < 16, `a part's six arrows take ${ms.toFixed(1)} ms: too slow to follow a drag`);
    });
    """

    def test_arrows_go_around(self):
        """E26: every arrow is a smooth curve from edge to edge that goes through no part, with its label on it and clear of the parts."""
        self.passes("around the parts")

    def test_facing_sides(self):
        """E26: an arrow leaves and enters on the sides that face each other, and there and back are two curves."""
        self.passes("the sides that face")

    def test_dragged_anywhere(self):
        """E26: wherever you drag a part there is an arrow, and it follows your hand."""
        self.passes("parts on parts", "quick")


class Look(Checks):
    DATA = {"files": FILES, "odd": mapview.map_data(ODD, None, target="Odd", kind="project")}
    SCRIPT = r"""
    async function open(view, look, more = {}) {
      const { openMap } = await load("map/stage.ts"); await load("map/board.ts");
      const { doc, host } = newPage();
      const w = {doc, host, url: more.url ?? "/app/Films?tab=map", urls: [], stored: more.stored ?? new Map()};
      const tools = {doc, reduced: more.reduced ?? true, here: () => w.url, push: (u) => { w.url = u; w.urls.push(u); }, onBack: () => () => {}, onKey: () => () => {}, act: async () => true,
        load: (k) => w.stored.get(k) ?? null, save: (k, v) => { w.stored.set(k, v); }, size: (e) => ({w: (e.getAttribute("class") ?? "").includes("ghost") ? 200 : 252, h: 100 + e.textContent.length % 120}),
        area: () => ({w: 1200, h: 800}), frame: (fn) => { setImmediate(() => fn(performance.now())); return 0; }, later: () => {}, onSize: () => () => {}};
      w.map = openMap(host, {...view, look}, tools); await settle();
      const cls = (n) => (n.getAttribute("class") ?? "").split(" ");
      w.at = (name) => [...walk(host)].filter((n) => cls(n).includes(name));
      w.world = () => w.at("world")[0];
      w.cards = () => [...walk(w.world())].filter((n) => cls(n).includes("mp-card"));
      w.card = (id) => w.cards().find((n) => n.getAttribute("data-id") === id);
      w.lines = () => [...walk(w.world())].filter((n) => cls(n).includes("mp-arrow"));
      return w;
    }
    const shape = (n) => n.nodeType === 3 ? n.data : `<${n.tagName} ${JSON.stringify([...n.attributes].sort())} ${JSON.stringify([...n.style.props].sort())}>` + n.childNodes.map(shape).join("") + "</>";
    await check("two colour sets", async () => {
      for (const [name, view] of Object.entries(DATA.files)) {
        const a = await open(view, "board"), b = await open(view, "calm");
        assert.equal(shape(a.world()), shape(b.world()), name);                    // one way of working: only the stage's class differs
        assert.ok(a.at("look-board").length === 1 && b.at("look-calm").length === 1);
        for (const id of view.top) assert.ok(a.card(id), `${name}: ${id}`);
      }
    });
    await check("a moon on every block", async () => {
      for (const [name, view] of Object.entries(DATA.files)) {
        const w = await open(view, "board");
        for (const c of w.cards()) {
          const blocks = [...walk(c)].filter((n) => (n.getAttribute("class") ?? "").split(" ").includes("mp-block"));
          if ((c.getAttribute("class") ?? "").includes("ghost")) continue;
          const own = [...walk(c)].filter((n) => (n.getAttribute("class") ?? "").split(" ").includes("moon"));
          assert.ok(own.length >= 1 + blocks.length, `${name}: ${c.getAttribute("data-id")} has ${own.length} moons for ${1 + blocks.length} blocks`);
          for (const b of blocks) assert.ok([...walk(b)].some((n) => (n.getAttribute("class") ?? "").split(" ").includes("moon")), name);
        }
      }
      const w = await open(DATA.odd, "board");
      assert.ok(w.card("a").textContent.includes("+1 inside") && w.card("a").textContent.includes("Go inside"));
      assert.ok(!w.card("b").textContent.includes("Go inside"));
    });
    await check("arrows", async () => {
      const w = await open(DATA.odd, "board");
      assert.equal(w.lines().length, 2);
      assert.equal([...walk(w.world())].filter((n) => /animatemotion/i.test(n.tagName)).length, 0);                 // still for reduced motion
      const m = await open(DATA.odd, "board", {reduced: false});
      assert.equal([...walk(m.world())].filter((n) => /animatemotion/i.test(n.tagName)).length, 2);
      assert.ok(w.world().textContent.includes("<i>x</i>") && w.world().textContent.includes("<b>A</b>"));
    });
    const paths = (w) => w.lines().map((g) => [g.getAttribute("data-a"), g.getAttribute("data-b"), [...walk(g)].find((n) => n.tagName === "path").getAttribute("d")]);
    async function drag(w, id, dx, dy) {
      const c = w.card(id), e = (x, y) => ({clientX: x, clientY: y, pointerId: 1, isPrimary: true});
      await fire(c, "pointerdown", e(300, 300)); await fire(c, "pointermove", e(300 + dx / 2, 300 + dy / 2)); await fire(c, "pointermove", e(300 + dx, 300 + dy));
      const during = paths(w);
      await fire(c, "pointerup", e(300 + dx, 300 + dy)); await fire(c, "click");
      return during;
    }
    await check("dragging", async () => {
      const view = DATA.files["map-loop"], w = await open(view, "board"), id = view.top[0];
      const spot = (x, i) => [x.card(i).style.getPropertyValue("left"), x.card(i).style.getPropertyValue("top")];
      const before = paths(w), was = view.top.map((i) => spot(w, i));
      const during = await drag(w, id, 160, -90);
      for (const [k, [a, b, d]] of before.entries()) assert.equal(during[k][2] !== d, a === id || b === id, `${a} to ${b}`);     // redrawn while you drag
      assert.notDeepEqual(spot(w, id), was[0]);
      assert.deepEqual(view.top.slice(1).map((i) => spot(w, i)), was.slice(1));
      assert.deepEqual(w.urls, []);                                                                                              // a drag is not a click
      const again = await open(view, "calm", {stored: w.stored});
      assert.deepEqual(spot(again, id), spot(w, id));
      assert.deepEqual(paths(w), paths(again));                                                                                  // dropped: what you see is what you find next time
      w.map.update({...view, h: "new"}); await settle();
      assert.deepEqual(spot(w, id), spot(again, id));
      const held = await open(view, "board"), c = held.card(id), e = (x) => ({clientX: x, clientY: 300, pointerId: 1, isPrimary: true});
      const left = () => parseFloat(spot(held, id)[0]), from = left();
      await fire(c, "pointerdown", e(300)); await fire(c, "pointermove", e(400)); const half = left();
      held.map.update({...view, h: "newer"}); await settle();                                                                    // the page's data comes while you hold it
      assert.equal(left(), half);
      await fire(c, "pointermove", e(500)); assert.ok(Math.abs((left() - from) - 2 * (half - from)) < .01, "it slipped out of your hand");
      await fire(c, "pointerup", e(500)); const there = left();
      await settle(); assert.equal(left(), there);
      const odd = await open(view, "board", {stored: new Map([...w.stored.keys()].map((k) => [k, '{"' + id + '": {"x": "far"}, "y": 3']))});
      assert.deepEqual(view.top.map((i) => spot(odd, i)), was);                                                                  // a broken memory is no memory
    });
    await check("going inside", async () => {
      const w = await open(DATA.odd, "board");
      await fire(w.card("b"), "click");
      assert.deepEqual(w.urls, ["/app/Films?tab=map&part=b"]);
      const go = [...walk(w.card("a"))].find((n) => n.tagName === "BUTTON");
      await fire(go, "click");
      assert.equal(w.urls.at(-1), "/app/Films?tab=map&in=a");
      assert.ok(w.card("in"));
      const e = await open(DATA.odd, "board");
      await fire(e.card("b"), "keydown", {key: "Enter"});
      assert.deepEqual(e.urls, ["/app/Films?tab=map&part=b"]);
      assert.deepEqual([e.card("b").getAttribute("tabindex"), e.card("b").getAttribute("role")], ["0", "button"]);
    });
    await check("outside parts", async () => {
      const view = DATA.files["map-build"], outer = view.parts.filter((p) => p.children.length).map((p) => p.id);
      let ghosts = 0;
      for (const at of outer) {
        const w = await open(view, "board", {url: "/app/Films?tab=map&in=" + at});
        for (const g of w.cards().filter((c) => c.getAttribute("class").includes("ghost"))) {
          ghosts++;
          assert.match(g.textContent, /Outside this board, in /);
          await fire(g, "click");
          assert.ok(w.urls.at(-1).includes("part=" + g.getAttribute("data-id")));
          break;
        }
      }
      assert.ok(ghosts > 0);
    });
    """

    def test_two_colour_sets(self):
        """E26: Board's and Rooms' colours draw every map alike but for colours; a saved look that went shows Board's."""
        self.passes("two colour sets")
        for saved in ("rooms", "sky"):
            self.assertEqual(mapview.look_of({"map_look": saved}), "board")

    def test_a_moon_on_every_block(self):
        """E26, M022: inner blocks too; one that holds more says "+N inside"."""
        self.passes("a moon on every block")

    def test_arrows_on_the_board(self):
        """E26: a line for each connection with its words, and a dot that travels along it, but for reduced motion."""
        self.passes("arrows")

    def test_dragging(self):
        """E26: while you drag a part its own arrows are redrawn; it stays where you put it, in both colour sets and on the next visit."""
        self.passes("dragging")

    def test_going_around(self):
        """E26: click a part to read about it, Go inside to open its board; parts outside it stand at its edges."""
        self.passes("going inside", "outside parts")


@unittest.skipUnless(EDGE, "Edge isn't on this PC")
class InTheBrowser(unittest.TestCase):
    def test_every_look(self):
        """E26, M024, S046: in a real browser each look draws every part of the board under the page's policy, without an error."""
        view = FILES["map-build"]
        names = {p["id"]: p["name"] for p in view["parts"]}
        for look, card in (("board", "mp-card"), ("calm", "mp-card"), ("palace", "mcard")):
            with self.subTest(look=look), serving(views={"app": lambda ctx, query, look=look: {"map": {**view, "look": look}}}) as get:
                page, said = in_edge(get.base + "/app/Demo?tab=map")
                self.assertRegex(page, rf'class="[^"]*\blook-{look}\b')
                for top in view["top"]:
                    self.assertRegex(page, rf'<div[^>]*class="[^"]*\b{card}\b[^"]*"[^>]*data-id="{top}"|<div[^>]*data-id="{top}"[^>]*class="[^"]*\b{card}\b')
                    self.assertIn(names[top], page)
                self.assertNotIn("Content Security Policy", said)
                self.assertNotRegex(said, r"CONSOLE.*(Uncaught|SyntaxError|TypeError)")


if __name__ == "__main__":
    unittest.main()
