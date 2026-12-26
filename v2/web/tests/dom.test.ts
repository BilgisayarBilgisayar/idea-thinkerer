import test from "node:test";
import assert from "node:assert/strict";
import { el, mount, type Tree } from "../src/dom.ts";
import { byName, byTag, newPage } from "./dom-fake.ts";

test("trees: words stay words and lists are flattened", () => {
  const tree = el("p", { class: "a", hidden: true, title: null, draggable: false, "data-n": 3 }, "x", ["<b>", [4]], null, false, "");
  assert.deepEqual(tree.children, ["x", "<b>", "4"]);
  assert.deepEqual(tree.attrs, { class: "a", hidden: true, "data-n": 3 });
  assert.deepEqual(el("button", { act: { action: "a", target: "t", fields: { h: 1 } } }).attrs,
    { "data-act": "a", "data-target": "t", "data-fields": "{\"h\":1}" });
});

test("trees: nothing unsafe, whatever the capitals", () => {
  for (const tag of ["SCRIPT", "Style", "AnImAtE", "Set", "a b", ""]) assert.throws(() => el(tag), tag);
  for (const name of ["ONCLICK", "STYLE", "SrcDoc", "innerHTML", "xlink:href"]) assert.throws(() => el("p", { [name]: "x" }), name);
  for (const href of ["JavaScript:x", "//e.example", "/\t/e.example", "data:x", "x.html"]) assert.deepEqual(el("a", { HREF: href }).attrs, {}, href);
  assert.deepEqual(el("form", { ACTION: "/x", FormAction: "/x" }).attrs, {});
  assert.deepEqual(el("img", { srcset: "https://e.example/a.png 2x", Poster: "/x", PING: "https://e.example" }).attrs, {});
  assert.equal(el("IFRAME", { SRC: "/manual/a%2fb", SandBox: "allow-scripts" }).attrs["sandbox"], "allow-popups allow-popups-to-escape-sandbox");
  assert.equal(el("iframe", { src: "/manual/Piano" }).attrs["src"], "/manual/Piano");
  assert.equal(el("A", { href: "https://example.com", TARGET: "_self" }).attrs["target"], "_blank");
});

test("trees: only el makes one, and a made one can't be changed", () => {
  const { dom, element, host } = newPage();
  const copy = { ...el("p"), tag: "script" } as Tree;
  assert.throws(() => mount(element, copy, dom));
  assert.throws(() => mount(element, [el("p"), copy], dom));
  assert.throws(() => el("p", null, copy));
  assert.throws(() => {
    (el("p") as { tag: string }).tag = "script";
  });
  assert.equal(host.childNodes.length, 0);
});

test("drawing again: what you type stays, the box in hand is not moved, another box starts empty", () => {
  const { dom, element, host, doc } = newPage();
  const draw = (rows: string[], target: string): void => mount(element, el("form", { act: { action: "say", target, fields: {} } },
    rows.map((r) => el("li", { key: r }, el("input", { name: r })))), dom);
  draw(["a", "b", "c"], "one");
  const b = byName(host, "b");
  b.value = "typed";
  b.focus();
  const item = b.parentNode;
  doc.moves = 0;
  draw(["c", "b", "a"], "one");
  assert.ok(byName(host, "b") === b && b.parentNode === item && b.value === "typed" && doc.activeElement === b);
  assert.equal(doc.moves, 2);
  draw(["c", "b", "a"], "two");
  assert.equal(byName(host, "b").value, "");
});

test("drawing again: a box follows the page until you type, and again once you agree with it", () => {
  const { dom, element, host } = newPage();
  const draw = (value: string, ticked: boolean, open: boolean): void => mount(element, [el("textarea", { name: "note", value }),
    el("input", { type: "checkbox", name: "on", checked: ticked }), el("details", { open })], dom);
  draw("one", false, false);
  const note = byName(host, "note");
  draw("two", true, true);
  assert.deepEqual([note.value, byName(host, "on").checked, byTag(host, "details")[0]?.open], ["two", true, true]);
  note.value = "mine";
  draw("three", true, true);
  assert.equal(note.value, "mine");
  draw("mine", true, true);
  draw("four", true, true);
  assert.equal(note.value, "four");
});

test("drawing again: an island's children are its own", () => {
  const { dom, element, host, doc } = newPage();
  mount(element, el("div", { island: "map" }), dom);
  host.childNodes[0]?.appendChild(doc.createElement("canvas"));
  mount(element, el("div", { island: "map", class: "x" }), dom);
  assert.equal(host.childNodes[0]?.childNodes.length, 1);
});
