// The map's model, addresses and camera, on the fixtures and on odd input.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { fit, glide, toWorld, zoomAt } from "../src/map/camera.ts";
import { model, placeUrl } from "../src/map/model.ts";
import type { MapView } from "../src/views.ts";

const folder = new URL("../fixtures/", import.meta.url);
const maps = readdirSync(folder).filter((n) => n.startsWith("map-"))
  .map((n) => JSON.parse(readFileSync(new URL(n, folder), "utf8")) as MapView);

test("map: every level of every map has its parts, and no line leads nowhere", () => {
  assert.ok(maps.length >= 11);
  for (const view of maps) {
    const m = model(view);
    for (const at of ["", ...view.parts.filter((p) => p.children.length > 0).map((p) => p.id)]) {
      const board = m.board(at);
      for (const link of [...board.inner, ...board.outer]) {
        assert.ok(m.has(link.a) && m.has(link.b) && link.items.length > 0, `${view.title} ${at}`);
        assert.ok(!m.inside(link.a, link.b) && !m.inside(link.b, link.a), "a part and what holds it have no line");
      }
      for (const ghost of board.ghosts) assert.ok(!board.nodes.includes(ghost), ghost);
    }
  }
});

test("map: an address keeps what else it says, and a place that isn't there is dropped", () => {
  assert.equal(placeUrl("/app/x?%69n=old&tab=map#top", { at: "a", part: "" }), "/app/x?tab=map&in=a#top");
  assert.equal(placeUrl("/app/x?in=a&in=b", { at: "", part: "c d" }), "/app/x?part=c%20d");
  for (const view of maps) {
    const m = model(view);
    assert.deepEqual(m.place({ in: "hasOwnProperty", part: "" }), { at: "", part: "" });
    assert.deepEqual(m.place({}), { at: "", part: "" });
  }
});

test("map: the camera's numbers stay finite", () => {
  const limits = { min: 0.3, max: 1.8, maxK: 5 };
  const none = { x: 0, y: 0, w: 0, h: 0 };
  for (const box of [none, { x: 1e300, y: -1e300, w: 1e300, h: 0 }]) {
    for (const area of [none, { x: 0, y: 56, w: 60, h: 60 }]) {
      const cam = fit(box, area, limits);
      assert.ok(Object.values(cam).every(Number.isFinite) && cam.k >= limits.min && cam.k <= limits.max, JSON.stringify(cam));
    }
  }
  const cam = { x: 1, y: 2, k: 1 };
  for (const factor of [NaN, Infinity, 0, -1]) assert.ok(Object.values(zoomAt(cam, { x: 5, y: 5 }, factor, limits)).every(Number.isFinite));
  assert.ok(Object.values(glide(cam, cam, none, NaN)).every(Number.isFinite));
  assert.deepEqual(toWorld({ x: 10, y: 20, k: 2 }, { x: 30, y: 60 }), { x: 10, y: 20 });
});
