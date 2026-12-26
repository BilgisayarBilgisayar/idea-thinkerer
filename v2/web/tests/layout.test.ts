// Where the parts of a board stand, beyond the sealed boards: columns, the parts outside, odd ids.
import test from "node:test";
import assert from "node:assert/strict";
import { ACROSS, hash, place, type Size, type Spot } from "../src/map/layout.ts";

const parts = (n: number, h = 150): Size[] => Array.from({ length: n }, (_, i) => ({ id: `p${i}`, w: 252, h, ghost: false }));
const xs = (spots: ReadonlyMap<string, Spot>): number[] => [...new Set([...spots.values()].map((s) => s.x))].sort((a, b) => a - b);

test("layout: a column that would get too long goes on beside it", () => {
  const many = parts(12, 500);                                // two of these already fill a column's height
  const spots = place(many, []);
  const tallest = Math.max(...xs(spots).map((x) => many.filter((s) => spots.get(s.id)!.x === x).length));
  assert.ok(tallest <= 2, `${tallest} parts of 500 in one column`);
  for (let i = 1; i < xs(spots).length; i++) assert.equal(xs(spots)[i]! - xs(spots)[i - 1]!, 252 + ACROSS);
});

test("layout: parts nothing is tied to fill the columns there are before new ones start", () => {
  const flows = [{ a: "p0", b: "p1" }, { a: "p1", b: "p2" }];
  const spots = place(parts(9), flows);
  assert.ok(xs(spots).length <= 4, String(xs(spots).length));
  assert.ok(spots.get("p0")!.x < spots.get("p1")!.x && spots.get("p1")!.x < spots.get("p2")!.x);
});

test("layout: outside the board, what only sends in is on the left and the rest on the right", () => {
  const sizes: Size[] = [...parts(2), { id: "in", w: 200, h: 80, ghost: true }, { id: "out", w: 200, h: 80, ghost: true },
    { id: "both", w: 200, h: 80, ghost: true }];
  const spots = place(sizes, [{ a: "p0", b: "p1" }, { a: "in", b: "p0" }, { a: "p1", b: "out" }, { a: "both", b: "p0" }, { a: "p1", b: "both" }]);
  assert.ok(spots.get("in")!.x + 200 <= spots.get("p0")!.x - 180);
  for (const id of ["out", "both"]) assert.ok(spots.get(id)!.x >= spots.get("p1")!.x + 252 + 180, id);
  assert.ok(Math.abs(spots.get("out")!.y - spots.get("both")!.y) >= 80 + 24);
});

test("layout: an id that is a word of JavaScript is only an id", () => {
  const sizes = [{ id: "constructor", w: 252, h: 100, ghost: false }, { id: "toString", w: 252, h: 100, ghost: false }];
  const spots = place(sizes, [], {});
  assert.ok([...spots.values()].every((s) => Number.isFinite(s.x) && Number.isFinite(s.y)));
  assert.equal(hash("constructor"), hash("constructor"));
});
