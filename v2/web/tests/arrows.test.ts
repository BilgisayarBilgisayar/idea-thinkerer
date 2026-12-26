// One arrow, beyond the sealed boards: the way round, the words off other words, no little steps.
import test from "node:test";
import assert from "node:assert/strict";
import { arrow, pointsOf, spotOn, tailHead, type Rect } from "../src/map/arrows.ts";

const LABEL = { w: 150, h: 24 };
const inside = (p: { x: number; y: number }, r: Rect): boolean => p.x > r.x + 2 && p.x < r.x + r.w - 2 && p.y > r.y + 2 && p.y < r.y + r.h - 2;
const curves = (d: string): number => d.split("C").length - 1;

test("arrows: one curve when nothing is in the way, a way round when a part is", () => {
  const a = { x: 0, y: 0, w: 252, h: 150 };
  const b = { x: 1100, y: 0, w: 252, h: 150 };
  assert.equal(curves(arrow(a, b, [], 0, LABEL).d), 1);
  const between = { x: 560, y: -40, w: 252, h: 250 };
  const around = arrow(a, b, [between], 0, LABEL);
  assert.ok(curves(around.d) > 1);
  assert.ok(pointsOf(around.d).every((p) => [a, b, between].every((r) => !inside(p, r))));
});

test("arrows: a small step next to an end is straightened", () => {
  const a = { x: 0, y: 0, w: 252, h: 150 };
  const b = { x: 1100, y: 0, w: 252, h: 150 };
  // Its bottom is a little below the port's line once the lane beside it is kept free.
  const between = { x: 560, y: -200, w: 252, h: 260 };
  const d = arrow(a, b, [between], 0, LABEL).d;
  const ends = d.split("C").map((piece) => piece.trim().split(/[ M]+/).filter((w) => w !== "").at(-1)!.split(",").map(Number));
  for (let i = 1; i < ends.length; i++) {
    const [px, py] = ends[i - 1]!;
    const [x, y] = ends[i]!;
    assert.ok(Math.hypot(x! - px!, y! - py!) > 12, `a stub of ${d}`);
  }
});

test("arrows: the words move off other words and stay off the parts", () => {
  const a = { x: 0, y: 0, w: 252, h: 150 };
  const b = { x: 700, y: 0, w: 252, h: 150 };
  const one = arrow(a, b, [], 0, LABEL);
  const taken = { x: one.mid.x - 75, y: one.mid.y - 12, w: 150, h: 24 };
  const other = spotOn(one.d, LABEL, [a, b], [taken], []);
  assert.ok(Math.abs(other.x - one.mid.x) >= 140 || Math.abs(other.y - one.mid.y) >= 24);
  for (const r of [a, b]) assert.ok(other.x - 75 >= r.x + r.w || other.x + 75 <= r.x);
});

test("arrows: the head for the way back stands at the start, and a pile of parts still gives numbers", () => {
  const a = { x: 0, y: 0, w: 252, h: 150 };
  const got = arrow(a, { x: 600, y: 0, w: 252, h: 150 }, [], 0, LABEL);
  assert.ok(tailHead(got.d).startsWith("M252,75L"), tailHead(got.d));
  const pile = arrow(a, a, [a, a], 0, LABEL);
  assert.ok(!/NaN|Infinity/.test(pile.d + pile.head + tailHead(pile.d)) && Number.isFinite(pile.mid.x) && Number.isFinite(pile.mid.y));
});
