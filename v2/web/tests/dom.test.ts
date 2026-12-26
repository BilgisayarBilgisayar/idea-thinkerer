import test from "node:test";
import assert from "node:assert/strict";
import { changed, crossed, el, forget, mount, typed, uncross, type Child, type Tree } from "../src/dom.ts";
import { byName, byTag, newPage, type FElement } from "./dom-fake.ts";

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

/** A form on a page of its own, drawn again and again. */
function drawnForm(): { draw(...boxes: Child[]): void; box(name: string): FElement; form(): Element } {
  const { dom, element, host } = newPage();
  return { draw: (...boxes) => mount(element, el("form", null, ...boxes), dom), box: (name) => byName(host, name),
    form: () => host.childNodes[0] as unknown as Element };
}

test("your words: a box is held against what it shows, not against what it was given", () => {
  const options = ["x", "y"].map((o) => el("option", { value: o }, o));
  const kinds: [string, (value: string) => Tree, string, string, string][] = [
    ["textarea, Windows lines", (value) => el("textarea", { name: "b", value }), "a\r\nb\r\n", "a\nb\nmine", "a\r\nb\r\ntheirs"],
    ["textarea, words inside, a lone return", (value) => el("textarea", { name: "b" }, value), "a\rb", "mine", "a\rc"],
    ["one line", (value) => el("input", { type: "text", name: "b", value }), "a\r\nb", "mine", "a\nc"],
    ["a number", (value) => el("input", { type: "number", name: "b", value }), "about 5", "7", "8"],
    ["a date", (value) => el("input", { type: "date", name: "b", value }), "2026-1-5", "2026-02-02", "2026-03-03"],
    ["a choice that isn't there", (value) => el("select", { name: "b", value }, options), "gone", "x", "y"],
  ];
  for (const [what, make, given, mine, next] of kinds) {
    const f = drawnForm();
    f.draw(make(given));
    const shown = f.box("b").value;
    f.box("b").value = mine;
    f.draw(make(given));                                        // the same page again, under your words
    f.draw(make(given));
    assert.deepEqual([f.box("b").value, crossed(f.form())], [mine, false], what);
    const before = typed(f.form());
    f.box("b").value = shown;
    assert.equal(changed(f.form(), before), false, `${what}: back to what the page shows`);
    f.box("b").value = mine;
    f.draw(make(next));
    assert.deepEqual([f.box("b").value, crossed(f.form())], [mine, true], `${what}: the page changed`);
    f.draw(make(given));
    forget(f.form());
    assert.deepEqual([f.box("b").value, crossed(f.form())], [shown, false], `${what}: sent`);
    f.draw(make(next));
    const fresh = drawnForm();
    fresh.draw(make(next));
    assert.deepEqual([f.box("b").value, crossed(f.form())], [fresh.box("b").value, false], `${what}: it follows again`);
  }
});

test("your words: half a number or date stays, and is told of like any other", () => {
  const f = drawnForm();
  const draw = (value: string): void => f.draw(el("input", { type: "number", name: "n", value }));
  draw("");
  f.box("n").validity.badInput = true;                          // "-" so far: the value is still ""
  draw("");
  assert.deepEqual([f.box("n").validity.badInput, crossed(f.form())], [true, false]);
  draw("4");
  assert.deepEqual([f.box("n").validity.badInput, crossed(f.form())], [true, true]);
});

test("your words: a select whose options say what is chosen", () => {
  const f = drawnForm();
  const draw = (chosen: string, names = ["x", "y", "z"]): void => f.draw(el("select", { name: "s" },
    names.map((o) => el("option", { value: o, selected: o === chosen }, o))));
  const now = (): unknown[] => [f.box("s").value, crossed(f.form())];
  draw("x");
  draw("y");
  assert.deepEqual(now(), ["y", false]);
  f.box("s").value = "z";
  draw("y");
  assert.deepEqual(now(), ["z", false]);
  draw("x");
  assert.deepEqual(now(), ["z", true]);
  draw("x");
  assert.deepEqual(now(), ["z", true], "still not told");
  draw("z");
  draw("y");
  assert.deepEqual(now(), ["y", false], "you agreed with it");
  f.box("s").value = "z";
  draw("y", ["x", "y"]);
  assert.deepEqual(now(), ["", true], "your choice is no more: nobody chooses for you");
});

test("your words: a choice that is no more is told of until you chose again or were told", () => {
  const f = drawnForm();
  const draw = (chosen: string, names = ["x", "y"]): void => f.draw(el("select", { name: "s", value: chosen }, names.map((o) => el("option", { value: o }, o))));
  const now = (): unknown[] => [f.box("s").value, crossed(f.form())];
  const gone = (): void => {
    f.draw();
    draw("gone", ["x", "y", "z"]);                              // the page's own choice isn't among them: it shows none
    f.box("s").value = "z";
    draw("gone");
  };
  gone();
  for (const _ of [1, 2, 3]) {
    assert.deepEqual(now(), ["", true]);
    draw("gone");
  }
  draw("y");
  assert.deepEqual(now(), ["", true], "nobody chooses for you");
  f.box("s").value = "x";
  draw("y");
  assert.deepEqual(now(), ["x", true], "you chose again, but the page's own choice is a new one");
  gone();
  f.box("s").value = "x";
  assert.deepEqual(now(), ["x", false], "you chose again");
  draw("gone");
  assert.deepEqual(now(), ["x", false]);
  draw("x");
  draw("y");
  assert.deepEqual(now(), ["y", false], "and it follows once you agree with it");
  gone();
  draw("gone");
  uncross(f.form());
  draw("gone");
  assert.deepEqual(now(), ["", false], "you were told");
  gone();
  forget(f.form());
  draw("gone");
  assert.deepEqual(now(), ["", false], "it was sent");
});

test("your words: a radio you ticked that is no more is told of the same way", () => {
  const f = drawnForm();
  const draw = (chosen: string, names = ["a", "b"], key: (r: string) => string | null = (r) => r): void => f.draw(names.map((r) =>
    el("label", { key: key(r) }, el("input", { type: "radio", name: "r", value: r, checked: r === chosen }), r)));
  const radios = (): FElement[] => byTag(f.form() as unknown as FElement, "input");
  const now = (): unknown[] => [radios().filter((r) => r.checked).map((r) => r.getAttribute("value")).join(), crossed(f.form())];
  const tick = (value: string): void => void ((radios().find((r) => r.getAttribute("value") === value) as FElement).checked = true);
  const all = ["a", "b", "c"];
  // before: what was drawn ticked; after: what is, once "c" is gone
  for (const [before, after] of [["a", ""], ["", ""], ["a", "a"], ["a", "b"], ["", "b"]] as const) {
    const what = `${before} then ${after}`;
    const gone = (): void => {
      f.draw();
      draw(before, all);
      tick("c");
      draw(after);
    };
    gone();
    draw(after);
    draw(after);
    assert.deepEqual(now(), ["", true], what);
    draw(after, ["b", "d"]);
    assert.deepEqual(now(), ["", true], `${what}: also when the others change`);
    draw("b");
    assert.deepEqual(now(), ["", true], `${what}: nobody chooses for you`);
    gone();
    uncross(f.form());
    draw(after);
    assert.deepEqual(now(), ["", false], `${what}: you were told`);
    gone();
    draw(after);
    forget(f.form());
    draw(after);
    assert.deepEqual(now(), [after, false], `${what}: it was sent`);
  }
  f.draw();
  draw("a", all);
  tick("c");
  draw("");
  tick("a");
  assert.deepEqual(now(), ["a", true], "you chose again, but the page's own choice is a new one");
  f.draw();
  draw("", all);
  tick("c");
  draw("");
  tick("a");
  assert.deepEqual(now(), ["a", false], "you chose again");
  draw("");
  assert.deepEqual(now(), ["a", false]);
  draw("a");
  draw("");
  assert.deepEqual(now(), ["", false], "and it follows once you agree with it");
});

test("your words: a tick goes with its value, not with its place", () => {
  const f = drawnForm();
  const wrap = (inner: Tree, bare: boolean): Tree => (bare ? inner : el("label", null, inner));
  const radios = (): FElement[] => byTag(f.form() as unknown as FElement, "input");
  const now = (): unknown[] => [radios().filter((r) => r.checked).map((r) => r.getAttribute("value")).join(), crossed(f.form())];
  for (const bare of [true, false]) {
    const draw = (names: string[]): void => f.draw(names.map((r) => wrap(el("input", { type: "radio", name: "r", value: r, checked: r === "a" }), bare)));
    f.draw();
    draw(["a", "b", "c"]);
    (radios()[1] as FElement).checked = true;
    draw(["b", "a", "c"]);
    assert.deepEqual(now(), ["b", false], "another order");
    draw(["a", "c", "b"]);
    draw(["a", "b"]);
    assert.deepEqual(now(), ["b", false], "one before it is gone");
    draw(["a", "c"]);
    assert.deepEqual(now(), ["", true], "it is gone, and none takes its tick over");
  }
});

test("your words: a radio you ticked stays when the page ticks another one", () => {
  const f = drawnForm();
  const one = (r: string, chosen: string): Tree => el("input", { key: r, type: "radio", name: "r", value: r, checked: r === chosen });
  const draw = (chosen: string, names = ["a", "b", "c"], beside = ""): void => f.draw(names.map((r) =>
    el("p", { key: r }, one(r, chosen), r === "a" && beside !== "" ? one(beside, chosen) : null)));
  const radios = (): FElement[] => byTag(f.form() as unknown as FElement, "input");
  const now = (): unknown[] => [radios().filter((r) => r.checked).map((r) => r.getAttribute("value")).join(), crossed(f.form())];
  const tick = (value: string): void => void ((radios().find((r) => r.getAttribute("value") === value) as FElement).checked = true);
  draw("a");
  draw("b");
  assert.deepEqual(now(), ["b", false]);
  tick("a");
  draw("b");
  assert.deepEqual(now(), ["a", false]);
  draw("c");
  assert.deepEqual(now(), ["a", true]);
  draw("c", ["a", "b", "c", "d"]);
  assert.deepEqual(now(), ["a", true]);
  draw("a");
  draw("b");
  assert.deepEqual(now(), ["b", false]);
  tick("c");
  draw("d", ["a", "b", "c", "d"]);
  assert.deepEqual(now(), ["c", true], "the page's choice is a new one");
  draw("c");
  draw("b");
  tick("c");
  draw("new", ["a", "b", "c"], "new");
  assert.deepEqual(now(), ["c", true], "a new one, that comes in before yours is looked at");
  draw("b");
  tick("c");
  draw("b", ["a", "b"]);
  assert.deepEqual(now(), ["", true], "your choice is no more");
});
