// The card of every part of every fixture.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import type { Tree } from "../src/dom.ts";
import { card } from "../src/map/card.ts";
import { model } from "../src/map/model.ts";
import type { MapView } from "../src/views.ts";

const folder = new URL("../fixtures/", import.meta.url);
const read = (name: string): MapView => JSON.parse(readFileSync(new URL(name, folder), "utf8")) as MapView;
const flat = (t: Tree | string): Tree[] => (typeof t === "string" ? [] : [t, ...t.children.flatMap(flat)]);
const words = (t: Tree | string): string => (typeof t === "string" ? t : t.children.map(words).join(""));

test("map: every card has its name, its moon and links that stay on the map", () => {
  for (const name of readdirSync(folder).filter((n) => n.startsWith("map-"))) {
    const view = read(name);
    const m = model(view);
    for (const p of view.parts) {
      const tree = card(m, p.id, "/app/Demo?tab=map");
      const all = flat(tree);
      assert.ok(words(all.find((t) => t.tag === "h2") as Tree).includes(p.name), p.id);
      assert.ok(all.some((t) => t.tag === "svg"), "a moon");
      for (const link of all.filter((t) => t.tag === "a" && "data-in" in t.attrs)) {
        assert.ok(String(link.attrs["href"]).startsWith("/app/Demo?tab=map"), String(link.attrs["href"]));
        assert.ok(link.attrs["data-part"] === "" || m.has(String(link.attrs["data-part"])), "a part that is there");
      }
    }
  }
});

test("map: what the page adds comes last, its button with its action", () => {
  const view = read("map-build.json");
  const tree = card(model(view), "reader", "/app/Demo?tab=map");
  const all = flat(tree);
  const headings = all.filter((t) => t.tag === "h3").map(words);
  assert.deepEqual(headings.slice(-2), ["In the guide book", "Calls made here"]);
  const button = all.find((t) => t.attrs["data-act"] === "call.reverse") as Tree;
  assert.deepEqual([button.tag, button.attrs["type"], button.attrs["data-target"]], ["button", "button", "Demo"]);
});
