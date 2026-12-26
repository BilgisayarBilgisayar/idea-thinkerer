import test from "node:test";
import assert from "node:assert/strict";
import type { Tree } from "../src/dom.ts";
import { cover, messageBox, moon } from "../src/parts.ts";

const flat = (t: Tree): Tree[] => [t, ...t.children.flatMap((c) => (typeof c === "string" ? [] : flat(c)))];
const words = (t: Tree | string): string => (typeof t === "string" ? t : t.children.map(words).join(""));

test("moons: v1's shapes", () => {
  const lit = (f: number | null): Tree[] => flat(moon(f, 13)).filter((x) => x.attrs["class"] === "lit");
  assert.equal(lit(0).length + lit(null).length + lit(Number.NaN).length, 0);
  assert.equal(lit(1)[0]?.tag, "circle");
  assert.equal(lit(0.75)[0]?.attrs["d"], "M14.5 1.5A13 13 0 0 1 14.5 27.5A6.50 13 0 0 1 14.5 1.5z");
  assert.equal(moon(null, 13, "big").attrs["class"], "moon none big");
});

test("cover: letters by code point on a known colour", () => {
  const t = cover({ name: "x", title: "\u{1F3B9} - keys", hue: "nope" });
  assert.ok(words(t).startsWith("\u{1F3B9}K"));
  assert.equal(t.attrs["data-hue"], "cobalt");
});

test("message box: labelled, and another box only when more than the hash differs", () => {
  const box = (h: string, part: string): Tree => messageBox({ act: { action: "say", target: "A", fields: { h, part } }, label: "L", hint: "H", send: "S" });
  assert.equal(box("1", "p").key, box("2", "p").key);
  assert.ok(box("1", "p").key !== box("1", "q").key);
  const [area] = flat(box("1", "p")).filter((x) => x.tag === "textarea");
  assert.equal(area?.attrs["name"], "text");
});
