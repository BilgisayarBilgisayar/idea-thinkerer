"""The base in a real browser (step 72): a made-up page types, sends, is refused and goes Back in Edge, and says what it
saw. The page tests run on a small page of their own; here are the things in which a real one could differ from it.
The map is used the same way (step 77): dragged, zoomed, gone into and back, typed into. The looks of step 78 are used
as they are: a part dragged, opened and gone into, and one look picked after the other."""
import support

import json
import re
import shutil
import threading
import unittest
from html import unescape

from acceptance.test_step72 import EDGE, in_edge
from thinkerer.context import Context
from thinkerer.web import choices, server, site
from thinkerer.web.views import map as mapview

STATIC = support.CODE / "web" / "static"

# In place of the table of pages. `drive` acts as a person would and writes what it saw into the document.
PAGES = r"""
import { el } from "./dom.js";
const button = (name, more) => el("button", { type: "submit", ...more }, name);
const far = (id) => el("section", { id, css: { "margin-top": "3000px", height: "2000px" } }, id);
export const pages = {
  app: {
    title: (v) => v.name,
    draw: (v) => [el("h1", null, v.name), el("p", { id: "count" }, String(v.count)), el("a", { id: "away", href: "/ideas" }, "Ideas"),
      el("form", { id: "f", act: { action: "say", target: v.name, fields: { fixed: 1 } } },
        el("input", { type: "hidden", name: "h", value: v.h }), el("textarea", { name: "text", rows: 2 }, v.text), el("input", { type: "text", name: "line", value: v.line }),
        el("input", { type: "checkbox", name: "tick", checked: v.tick }),
        ["a", "b", "c"].map((r) => el("input", { type: "radio", name: "pick", value: r, key: r, checked: v.pick === r })),
        el("select", { name: "one" }, ["x", "y", "z"].map((o) => el("option", { value: o, selected: v.one === o }, o + v.count))),
        el("input", { type: "text", name: "off", value: "no", disabled: true }),
        button("Save", { id: "save", name: "how", value: "save" }), button("Try", { id: "try", name: "how", value: "try" })),
      el("details", { id: "more" }, el("summary", null, "More"), "inside"),
      el("button", { id: "again", type: "button", act: { action: "again", target: v.name, fields: {} } }, "Again"),
      el("svg", { id: "s", viewBox: "0 0 10 10", width: 10, height: 10 }, el("circle", { cx: 5, cy: 5, r: 4 })), el("div", { island: "own" })],
    islands: { own: (host) => { let n = 0; host.append("made"); return { update: () => { host.textContent = "made " + ++n; }, close: () => {} }; } },
  },
  ideas: { styles: ["made-up.css"], title: () => "Ideas", draw: () => [el("h1", { id: "styled" }, "All ideas"), el("a", { id: "far-link", href: "/settings#there" }, "far")] },
  settings: { title: () => "Settings", draw: () => [el("h1", null, "Settings"), el("a", { id: "home", href: "/ideas" }, "Ideas"), far("here"), far("there")] },
};
export const side = null;

const $ = (id) => document.getElementById(id);
const saw = {};
const until = async (what, true_) => {
  for (let i = 0; i < 400; i++) { if (true_()) return; await new Promise((r) => setTimeout(r, 5)); }
  throw new Error("waited in vain for: " + what);
};
const box = (name) => $("f").elements.namedItem(name);
const type = (field, words) => { field.focus(); field.select(); document.execCommand("insertText", false, words); };
const boxes = () => ({ text: box("text").value, line: box("line").value, tick: box("tick").checked, pick: box("pick").value, one: box("one").value });
const counted = (n) => until("count " + n, () => $("count")?.textContent === String(n));

async function drive() {
  await counted(0);
  const entries = history.length;
  type(box("text"), "my words"); type(box("line"), "my line"); box("tick").click(); box("pick")[1].click(); box("one").value = "z"; $("more").open = true;
  $("again").click();                                            // the page is drawn again under what was typed
  await counted(1);
  saw.kept = { ...boxes(), open: $("more").open, focus: document.activeElement.name, words: box("one").selectedOptions[0].textContent };
  $("try").click();
  await until("a refusal", () => $("notice").textContent !== "");
  await until("a new hash", () => box("h").value !== "h1");
  saw.refused = { ...boxes(), notice: $("notice").textContent };
  $("save").click();
  await until("saved", () => $("notice").textContent === "Saved.");
  await counted(3);
  saw.sent = { ...boxes(), h: box("h").value };
  $("again").click();
  await counted(4);
  saw.follows = boxes();
  type(box("text"), "for Demo");
  saw.svg = typeof $("s").firstChild.getBBox === "function" && $("s").firstChild.getBBox().width === 8;
  saw.island = document.querySelector("[data-island]").textContent.startsWith("made ");
  $("away").focus(); $("away").click();
  await until("the ideas", () => $("styled") !== null);
  saw.away = { path: location.pathname, colour: getComputedStyle($("styled")).color, focus: document.activeElement.id, title: document.title };
  $("far-link").click();
  await until("the settings", () => $("there") !== null);
  saw.far = { address: location.pathname + location.hash, at: Math.abs($("there").getBoundingClientRect().top) < 2 };
  $("home").click();
  await until("the ideas again", () => $("styled") !== null);
  saw.top = scrollY;
  history.go(-3);
  await until("back", () => $("f") !== null);
  saw.back = { path: location.pathname, text: box("text").value, entries: history.length - entries };
}
drive().catch((e) => { saw.error = String(e); }).finally(() => {
  const out = document.createElement("pre");
  out.id = "saw";
  out.textContent = JSON.stringify(saw);
  document.body.appendChild(out);
});
"""

# One form with every kind of box, most of them given a value that the browser cleans or that isn't there.
WORDS_PAGES = r"""
import { el } from "./dom.js";
const button = (id, fields) => el("button", { id, type: "button", act: { action: "theirs", target: "", fields } }, id);
export const pages = { app: { title: () => "", draw: (v) => [el("p", { id: "count" }, String(v.count)), button("again", {}),
  button("choice", { one: "y" }), button("radio", { pick: "c" }), button("empty", { number: "" }),
  button("all", { names: ["x", "y", "z"], radios: ["a", "b", "c"], gone: "none", pick: "" }), button("fewer", { names: ["x", "y"], radios: ["a", "b"] }),
  el("form", { id: "f", act: { action: "save", target: "", fields: {} } }, el("input", { type: "hidden", name: "h", value: v.h }),
    el("textarea", { name: "text", value: v.text }), el("input", { type: "text", name: "line", value: v.line }),
    el("input", { type: "number", name: "number", value: v.number }), el("input", { type: "date", name: "date", value: v.date }),
    el("select", { name: "one" }, ["x", "y", "z"].map((o) => el("option", { value: o, selected: v.one === o }, o))),
    el("select", { name: "gone", value: v.gone }, v.names.map((o) => el("option", { value: o }, o))),
    v.radios.map((r) => el("p", { key: r }, el("input", { type: "radio", name: "pick", value: r, checked: v.pick === r }))),
    el("button", { id: "save", type: "submit" }, "Save"))] } };
export const side = null;

const $ = (id) => document.getElementById(id);
const saw = {};
const until = async (what, true_) => {
  for (let i = 0; i < 400; i++) { if (true_()) return; await new Promise((r) => setTimeout(r, 5)); }
  throw new Error("waited in vain for: " + what);
};
const box = (name) => $("f").elements.namedItem(name);
const boxes = () => Object.fromEntries(["text", "line", "number", "date", "one", "gone", "pick"].map((n) => [n, box(n).value]));
let count = 0;
const press = async (id) => {
  $(id).click();
  count++;
  await until(`${id} ${count}`, () => $("count").textContent === String(count));
  await new Promise((r) => setTimeout(r, 20));
};
const refused = () => { $("save").click(); return $("notice").textContent; };

async function drive() {
  await until("the page", () => $("count") !== null);
  saw.first = boxes();
  box("text").focus();
  box("text").setSelectionRange(99, 99);
  document.execCommand("insertText", false, "line 3");
  box("line").value = "mine"; box("number").value = "7"; box("date").value = "2026-02-02"; box("one").value = "z"; box("gone").value = "y";
  $("f").querySelector("[value=b]").click();
  saw.mine = boxes();
  await press("again");
  saw.again = boxes();
  await press("save");
  saw.saved = boxes();
  saw.notice = $("notice").textContent;
  await press("save");
  saw.twice = boxes();

  box("one").value = "x";
  await press("choice");
  saw.choice = [box("one").value, refused()];
  box("one").value = "y";
  await press("again");
  $("f").querySelector("[value=a]").click();
  await press("radio");
  saw.radio = [box("pick").value, refused()];
  await press("empty");
  box("number").focus();
  document.execCommand("insertText", false, "-");
  saw.half = [box("number").validity.badInput];
  await press("again");
  saw.half.push(box("number").validity.badInput);

  box("number").value = "";
  await press("save");
  const choose = { gone: (o) => { box("gone").value = o; }, pick: (o) => $("f").querySelector(`[value=${o}]`).click() };
  saw.lost = [];
  for (const [name, one] of [["gone", "z"], ["pick", "c"]]) {
    await press("all");
    choose[name](one);
    await press("fewer");
    await press("again");
    saw.lost.push([box(name).value, refused()]);
    await press("again");
    saw.lost.at(-1).push(box(name).value);
  }
  await press("all");
  choose.gone("z");
  choose.pick("c");
  await press("fewer");
  choose.gone("x");
  choose.pick("a");
  await press("again");
  await press("save");
  saw.chosen = [boxes(), $("notice").textContent];
}
drive().catch((e) => { saw.error = String(e?.stack ?? e); }).finally(() => {
  const out = document.createElement("pre");
  out.id = "saw";
  out.textContent = JSON.stringify(saw);
  document.body.appendChild(out);
});
"""

MAP = ("# Map: Films\n\n## Parts\n- lib: Library | your films\n- dl: Downloads | gets each file\n  - engine: Engine | resumes\n"
       "  - rules: Rules | quiet hours\n\n## Connections\n- lib -> engine: sends what to get\n")

# The real app page and its map. A made-up look that uses the stage's pointer camera is registered over two of the real
# ones once the map is there, so that the stage's camera is measured on links at known places.
MAP_PAGES = r"""
import { el, mount } from "./dom.js";
import { register } from "./map/looks.js";
import { appPage } from "./pages/app.js";
export const pages = { app: appPage };
export const side = null;

const loads = Number(sessionStorage.getItem("loads") ?? 0) + 1;
sessionStorage.setItem("loads", String(loads));
const saw = {};
let pan = null;
const boxes = (api) => {
  pan = api.pan({ min: 0.3, max: 1.8 });
  const link = (id, at, part, y) => el("a", { id, href: "#", "data-in": at, "data-part": part,
    css: { position: "absolute", left: "200px", top: y + "px", width: "200px" } }, id);
  const draw = () => mount(api.world, [link("to-engine", "", "engine", 100), link("into-dl", "dl", "", 160)], api.tools.doc);
  return { hint: "made up", show: draw, home: () => {}, update: draw, close: () => {} };
};

const $ = (sel) => document.querySelector(sel);
const until = async (what, true_) => {
  for (let i = 0; i < 400; i++) { if (true_()) return; await new Promise((r) => setTimeout(r, 5)); }
  throw new Error("waited in vain for: " + what);
};
const query = () => location.search;
const where = () => $(".where").textContent.replace(/\s+/g, " ").trim();
const open = () => $(".panel").classList.contains("open");
const mouse = (on, type, x, y, more = {}) => on.dispatchEvent(new (type.startsWith("pointer") ? PointerEvent : MouseEvent)(type,
  { bubbles: true, cancelable: true, clientX: x, clientY: y, button: 0, pointerId: 7, detail: 1, ...more }));
const click = (on) => { mouse(on, "pointerdown", 5, 5); mouse(on, "pointerup", 5, 5); mouse(on, "click", 5, 5); };

async function drive() {
  await until("the map", () => $(".mp-stage .mp-card") !== null);
  register("palace", boxes);
  register("board", boxes);
  click($('[data-look-pick="palace"]'));
  await until("the look", () => $("#to-engine") !== null);

  const link = $("#to-engine");
  const before = { ...pan.cam };
  mouse(link, "pointerdown", 300, 200);
  mouse(link, "pointermove", 330, 220);
  mouse(link, "pointermove", 360, 240);
  mouse(link, "pointerup", 360, 240);
  mouse(link, "click", 360, 240);
  saw.drag = { moved: [pan.cam.x - before.x, pan.cam.y - before.y], url: query(), card: open() };

  const world = () => $(".world").getBoundingClientRect();
  const under = () => ({ x: (400 - world().left) / pan.cam.k, y: (300 - world().top) / pan.cam.k });
  const was = under(), k = pan.cam.k;
  const passed = $(".view").dispatchEvent(new WheelEvent("wheel", { bubbles: true, cancelable: true, clientX: 400, clientY: 300, deltaY: -300 }));
  saw.wheel = { closer: pan.cam.k > k, stays: Math.abs(under().x - was.x) < 1 && Math.abs(under().y - was.y) < 1, page: passed };

  const k2 = pan.cam.k, finger = (type, id, x) => mouse($(".view"), type, x, 300, { pointerId: id, pointerType: "touch" });
  finger("pointerdown", 1, 300); finger("pointerdown", 2, 500); finger("pointermove", 1, 350); finger("pointermove", 2, 450);
  const half = pan.cam.k / k2;
  finger("pointerup", 1, 350);
  const x = pan.cam.x;
  finger("pointermove", 2, 460); finger("pointerup", 2, 460);
  saw.pinch = { half: Math.abs(half - 0.5) < 0.001, jump: pan.cam.x - x };
  const slider = $("#mp-depth");
  slider.value = "1"; slider.dispatchEvent(new Event("input", { bubbles: true }));
  saw.slider = [$(".depth output").textContent, localStorage.getItem("map-depth")];

  click($("#into-dl"));
  await until("inside", () => where() !== "Films");
  saw.inside = { url: query(), where: where(), loads };
  history.back();
  await until("back", () => where() === "Films");
  saw.back = { url: query(), where: where(), loads: Number(sessionStorage.getItem("loads")) };

  click($("#to-engine"));
  await until("the card", open);
  const shown = open();
  document.body.dispatchEvent(new KeyboardEvent("keydown", { bubbles: true, key: "Escape" }));
  saw.escape = { open: shown, url: query(), closed: !open() };

  click($("#to-engine"));
  await until("the card again", open);
  $(".mp-forms details").open = true;
  const box = () => $(".panel input[name=line]");
  const mine = box();
  mine.focus();
  mine.select();
  document.execCommand("insertText", false, "my words");
  const hash = () => JSON.parse(box().form.getAttribute("data-fields")).h;
  const old = hash();
  click($('[data-look-pick="board"]'));                      // posts; the answer brings the page's data again
  await until("the new data", () => hash() !== old);
  saw.typed = { value: box().value, same: box() === mine, focus: document.activeElement === mine,
    renamed: $(".mp-under:not(.over)").textContent.includes("Manners"), newHash: hash() !== old, open: open() };

  [...box().form.elements].find((b) => b.tagName === "BUTTON").click();
  await until("kept", () => $("#notice").textContent === "Kept.");
  click($('[data-zoom="big"]'));
  saw.big = getComputedStyle($(".mp-stage")).position;
}
drive().catch((e) => { saw.error = String(e?.stack ?? e); }).finally(() => {
  const out = document.createElement("pre");
  out.id = "saw";
  out.textContent = JSON.stringify(saw);
  document.body.appendChild(out);
});
"""

BOARD = ("# Map: Films\n\n## Parts\n- lib: Library | your films\n- dl: Downloads | gets each file\n  - engine: Engine | resumes\n"
         "  - rules: Rules | quiet hours\n- web: Web | where they come from\n- log: Log | what was got\n\n"
         "## Connections\n- lib -> engine: sends what to get | Each evening it sends the new titles.\n- web -> log: writes down\n")

# The real app page with the looks as they are. It reloads once, to see that a part stays where it was put.
BOARD_PAGES = r"""
import { appPage } from "./pages/app.js";
export const pages = { app: appPage };
export const side = null;

const saw = JSON.parse(sessionStorage.getItem("saw") ?? "{}");
const $ = (sel) => document.querySelector(sel);
const until = async (what, true_) => {
  for (let i = 0; i < 400; i++) { if (true_()) return; await new Promise((r) => setTimeout(r, 5)); }
  throw new Error("waited in vain for: " + what);
};
const card = (id) => $(`.mp-card[data-id="${id}"]`);
const spot = (id) => [card(id).style.left, card(id).style.top];
const arrows = () => Object.fromEntries([...document.querySelectorAll("g.mp-arrow")].map((g) =>
  [`${g.dataset.a}>${g.dataset.b}`, g.querySelector("path.mp-line").getAttribute("d")]));
const open = () => $(".panel").classList.contains("open");
const mouse = (on, type, x, y) => on.dispatchEvent(new (type.startsWith("pointer") ? PointerEvent : MouseEvent)(type,
  { bubbles: true, cancelable: true, clientX: x, clientY: y, button: 0, pointerId: 7, detail: 1 }));
const click = (on) => { mouse(on, "pointerdown", 5, 5); mouse(on, "pointerup", 5, 5); mouse(on, "click", 5, 5); };
const press = (on, key) => on.dispatchEvent(new KeyboardEvent("keydown", { bubbles: true, cancelable: true, key }));
const done = () => {
  const out = document.createElement("pre");
  out.id = "saw";
  out.textContent = JSON.stringify(saw);
  document.body.appendChild(out);
};

async function drive() {
  await until("the board", () => card("log") !== null && arrows()["web>log"] !== undefined);
  if (saw.before === undefined) {
    const before = { lib: spot("lib"), web: spot("web"), arrows: arrows() };
    mouse(card("lib"), "pointerdown", 300, 300);
    mouse(card("lib"), "pointermove", 330, 270);
    mouse(card("lib"), "pointermove", 360, 220);
    const during = arrows();
    mouse(card("lib"), "pointerup", 360, 220);
    mouse(card("lib"), "click", 360, 220);
    saw.before = before;
    saw.drag = { moved: spot("lib").join() !== before.lib.join(), others: spot("web").join() === before.web.join(),
      follows: during["lib>dl"] !== before.arrows["lib>dl"], still: during["web>log"] === before.arrows["web>log"],
      card: open(), url: location.search };
    saw.after = { lib: spot("lib"), arrows: arrows() };
    sessionStorage.setItem("saw", JSON.stringify(saw));
    location.reload();
    return new Promise(() => {});
  }
  saw.reloaded = { spot: spot("lib").join() === saw.after.lib.join(), arrows: JSON.stringify(arrows()) === JSON.stringify(saw.after.arrows) };
  card("lib").focus();
  press(card("lib"), "Enter");
  await until("the card", open);
  saw.enter = { url: location.search, sel: card("lib").classList.contains("sel") };
  press(document.body, "Escape");
  click(card("dl").querySelector("button"));
  await until("inside", () => card("engine") !== null);
  saw.inside = { url: location.search, ghost: card("lib").textContent };
  history.back();
  await until("back", () => card("web") !== null);
  // Edge without a window draws no frames of its own, and the map glides by them
  const frames = globalThis.requestAnimationFrame;
  globalThis.requestAnimationFrame = (fn) => setTimeout(() => fn(performance.now()), 16);
  const arrow = () => $('.mp-arrow[data-a="lib"][data-b="dl"]');
  click(arrow().querySelector(".mp-hit"));
  await until("the connection", open);
  saw.link = { url: location.search, words: $(".panel h2").textContent, how: $(".panel").textContent.includes("Each evening it sends"),
    hot: arrow().classList.contains("hot") };
  await until("its words beside the card", () => arrow().querySelector(".mp-tag").getBoundingClientRect().right < innerWidth - 396);
  press(document.body, "Escape");
  const day = () => document.documentElement.classList.contains("day");
  const was = day();
  click($('[data-zoom="theme"]'));
  await until("the other colours", () => day() !== was);
  // your hand stops at the edge of the map; a part held at the edge of the view takes the map along
  const left = () => new DOMMatrix($(".world").style.transform).e;
  const pan = (by) => { for (const [type, x] of [["down", 500], ["move", 500 + by / 2], ["move", 500 + by], ["up", 500 + by]]) mouse($(".view"), `pointer${type}`, x, 700); };
  const title = () => { const r = $(".where h2").getBoundingClientRect(); return [r.left, r.top]; };
  const stood = String(title());
  pan(-5000); pan(-5000);
  const end = left();
  saw.title = { stays: String(title()) === stood, once: document.querySelectorAll(".mp-stage h2").length };
  const box = $(".view").getBoundingClientRect();
  mouse(card("web"), "pointerdown", 300, 300);
  mouse(card("web"), "pointermove", box.right - 5, 300);
  await until("the map to come along", () => left() < end - 200);
  mouse(card("web"), "pointerup", box.right - 5, 300);
  saw.edge = { near: card("web").getBoundingClientRect().left < box.right };
  mouse(card("web"), "click", box.right - 5, 300);
  // the whole of the bigger map: after the button, in the full window, and back in the page
  const whole = () => {
    const room = $(".view").getBoundingClientRect(), under = $(".head").getBoundingClientRect().bottom;
    const all = [...document.querySelectorAll(".mp-card")].map((c) => c.getBoundingClientRect());
    const free = [Math.min(...all.map((r) => r.left)) - room.left, room.right - Math.max(...all.map((r) => r.right)),
      Math.min(...all.map((r) => r.top)) - under, room.bottom - 56 - Math.max(...all.map((r) => r.bottom))];
    // all of it, in the middle, and as big as the width or the height lets it be
    return free.every((f) => f > 25) && Math.abs(free[0] - free[1]) < 30 && Math.min(...free) < 45;
  };
  saw.whole = [whole()];
  for (const how of ["home", "big", "big"]) {
    click($(`[data-zoom="${how}"]`));
    await until(`the whole map after ${how}`, whole);
    saw.whole.push($(".mp-stage").classList.contains("big"));
  }
  globalThis.requestAnimationFrame = frames;
  saw.looks = [];
  for (const [look, part] of [["calm", ".mp-card"], ["palace", ".mcard"], ["board", ".mp-card"]]) {
    click($(`[data-look-pick="${look}"]`));
    await until(look, () => $(`.mp-stage.look-${look} ${part}`) !== null);
    saw.looks.push([look, document.querySelectorAll(`.mp-stage ${part}`).length, $(".mp-stage").classList.contains("plain")]);
    if (look !== "palace") continue;
    // and a part comes while a card is in your hand; Edge without a window draws no frames of its own
    const real = globalThis.requestAnimationFrame;
    globalThis.requestAnimationFrame = (fn) => setTimeout(() => fn(performance.now()), 16);
    const held = () => $('.mcard[data-id="lib"]');
    mouse(held(), "pointerdown", 300, 300);
    mouse(held(), "pointermove", 340, 330);
    // its middle: a card in the hand grows a little, whenever Edge draws a frame, and its edges move with that
    const at = () => { const r = held().getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; };
    mouse(held(), "pointermove", 500, 380);
    const early = $('.mcard[data-id="late"]') === null;
    await until("the new part", () => $('.mcard[data-id="late"]') !== null);
    saw.held = [early];
    for (let i = 1; i < 6; i++) {
      const was = at();
      mouse(held(), "pointermove", 500 + 20 * i, 380);
      await new Promise((r) => setTimeout(r, 40));
      saw.held.push(i === 1 || Math.abs(at()[0] - was[0] - 20) < 2);       // it goes where your hand goes
    }
    mouse(held(), "pointerup", 700, 480);
    globalThis.requestAnimationFrame = real;
  }
  done();
}
drive().catch((e) => { saw.error = String(e?.stack ?? e); done(); });
"""


@unittest.skipUnless(EDGE, "Edge isn't on this PC")
class InEdge(unittest.TestCase):
    def test_a_page_in_use(self):
        """S047, S048, U030: in a real browser what you type outlives a redrawing and a refusal, and a sent form follows the page again."""
        now = {"count": 0, "h": "h1", "text": "", "line": "", "tick": False, "pick": "a", "one": "x"}
        posted = []

        def app(ctx, query):
            return {"name": query["name"], **now}

        def again(ctx, target, fields):
            now["count"] += 1
            return site.Done("")

        def say(ctx, target, fields):
            posted.append(dict(fields))
            now["count"] += 1
            now["h"] = f"h{now['count']}"
            if fields["how"] == "try":
                raise site.Refused(409, "It changed.", "stale")
            now.update(line=fields["line"], tick=fields["tick"], pick=fields["pick"], one=fields["one"])
            return site.Done("Saved.")

        made = site.Site(views={"app": app, "ideas": lambda ctx, query: {}, "settings": lambda ctx, query: {}},
                         actions={"again": again, "say": say}, attach={}, live=lambda ctx: "1")
        with support.temp_root() as root:
            for name in ("ideas", "projects/Demo", "state"):
                (root / "data" / name).mkdir(parents=True)
            (root / "data" / "projects" / "Demo" / "app.json").write_text(
                json.dumps({"name": "Demo", "title": "Demo", "kind": "built_here"}), encoding="utf-8")
            shutil.copytree(STATIC, root / "static")
            (root / "static" / "pages.js").write_text(PAGES, encoding="utf-8")
            (root / "static" / "made-up.css").write_text("#styled{color:rgb(1,2,3)}", encoding="utf-8")
            running = server.make_server(lambda: Context.load(str(root / "data"), env={}), port=0, site=made, static=root / "static")
            thread = threading.Thread(target=running.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
            thread.start()
            try:
                page, said = in_edge(f"http://127.0.0.1:{running.server_address[1]}/app/Demo")
            finally:
                running.shutdown()
                running.server_close()
                thread.join(5)
        found = re.search(r'<pre id="saw">(.*?)</pre>', page, re.S)
        self.assertIsNotNone(found, page[-1500:] + said[-1500:])
        saw = json.loads(unescape(found[1]))
        self.assertNotIn("error", saw)
        mine = {"text": "my words", "line": "my line", "tick": True, "pick": "b", "one": "z"}
        self.assertEqual(saw["kept"], {**mine, "open": True, "focus": "line", "words": "z1"})
        self.assertEqual(saw["refused"], {**mine, "notice": "It changed."})
        self.assertEqual(posted, [{"fixed": 1, "h": "h1", **mine, "how": "try"}, {"fixed": 1, "h": "h2", **mine, "how": "save"}])
        self.assertEqual(saw["sent"], {**mine, "text": "", "h": "h3"})
        self.assertEqual(saw["follows"], {**mine, "text": ""})
        self.assertTrue(saw["svg"] and saw["island"], saw)
        self.assertEqual(saw["away"], {"path": "/ideas", "colour": "rgb(1, 2, 3)", "focus": "page", "title": "Ideas · Idea thinkerer"})
        self.assertEqual(saw["far"], {"address": "/settings#there", "at": True})
        self.assertEqual(saw["top"], 0)
        self.assertEqual(saw["back"], {"path": "/app/Demo", "text": "", "entries": 3})
        self.assertNotIn("Content Security Policy", said)
        self.assertNotRegex(said, r"CONSOLE.*(Uncaught|SyntaxError|TypeError)")

    def test_words_on_a_page_drawn_again(self):
        """S047, U028: in a real browser, what you typed over a text with Windows' line ends (or any value the browser cleans)
        is saved and stays, and a choice made on an older one is said, not sent."""
        now = {"count": 0, "text": "line 1\r\nline 2\r\n", "line": "a\r\nb", "number": "about 5", "date": "2026-1-5", "one": "x", "gone": "none",
               "pick": "a", "names": ["x", "y", "z"], "radios": ["a", "b", "c"]}
        posted = []

        def theirs(ctx, target, fields):
            now.update(fields, count=now["count"] + 1)
            return site.Done("")

        def save(ctx, target, fields):
            posted.append({k: v for k, v in fields.items() if k != "h"})
            now.update(posted[-1], text=fields["text"].replace("\n", "\r\n"), count=now["count"] + 1)
            return site.Done("Saved.")

        made = site.Site(views={"app": lambda ctx, query: {**now, "h": f"h{now['count']}"}}, actions={"theirs": theirs, "save": save},
                         attach={}, live=lambda ctx: "1")
        with support.temp_root() as root:
            for name in ("ideas", "projects/Demo", "state"):
                (root / "data" / name).mkdir(parents=True)
            (root / "data" / "projects" / "Demo" / "app.json").write_text(
                json.dumps({"name": "Demo", "title": "Demo", "kind": "built_here"}), encoding="utf-8")
            shutil.copytree(STATIC, root / "static")
            (root / "static" / "pages.js").write_text(WORDS_PAGES, encoding="utf-8")
            running = server.make_server(lambda: Context.load(str(root / "data"), env={}), port=0, site=made, static=root / "static")
            thread = threading.Thread(target=running.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
            thread.start()
            try:
                page, said = in_edge(f"http://127.0.0.1:{running.server_address[1]}/app/Demo")
            finally:
                running.shutdown()
                running.server_close()
                thread.join(5)
        found = re.search(r'<pre id="saw">(.*?)</pre>', page, re.S)
        self.assertIsNotNone(found, page[-1500:] + said[-1500:])
        saw = json.loads(unescape(found[1]))
        self.assertNotIn("error", saw)
        self.assertEqual(saw["first"], {"text": "line 1\nline 2\n", "line": "ab", "number": "", "date": "", "one": "x", "gone": "", "pick": "a"})
        mine = {"text": "line 1\nline 2\nline 3", "line": "mine", "number": "7", "date": "2026-02-02", "one": "z", "gone": "y", "pick": "b"}
        self.assertEqual([saw[k] for k in ("mine", "again", "saved", "twice")], [mine] * 4)
        self.assertEqual((saw["notice"], posted[:2]), ("Saved.", [mine, mine]))
        for what, choice in (("choice", "x"), ("radio", "a")):
            self.assertEqual(saw[what][0], choice)
            self.assertTrue(saw[what][1].startswith("This changed while you were writing"), saw[what])
        self.assertEqual(saw["half"], [True, True])
        for before, words, after in saw["lost"]:                  # what you chose is no more: said once, however often it is drawn
            self.assertEqual((before, after), ("", ""), saw["lost"])
            self.assertTrue(words.startswith("This changed while you were writing"), saw["lost"])
        chosen = {**mine, "number": "", "one": "y", "gone": "x", "pick": "a"}
        self.assertEqual((saw["chosen"], len(posted), posted[-1]), ([chosen, "Saved."], 4, chosen))
        self.assertNotIn("Content Security Policy", said)
        self.assertNotRegex(said, r"CONSOLE.*(Uncaught|SyntaxError|TypeError)")

    def test_a_map_in_use(self):
        """M023, M024, U028: in a real browser the map is dragged and zoomed, goes into a part and back without a reload,
        closes its card with Escape, and keeps what you type while its data comes again."""
        version = [0]
        posted = []
        asked = []

        def app(ctx, query):
            asked.append(dict(query))
            return {"map": data()}

        def data():
            text = MAP.replace("Rules |", f"Manners {version[0]} |" if version[0] else "Rules |")
            return mapview.map_data(text, None, target="Demo", kind="build", editable=True, look="board")

        def look(ctx, target, fields):
            posted.append(("look", dict(fields)))
            version[0] += 1
            return site.Done("")

        def edit(ctx, target, fields):
            posted.append(("edit", dict(fields)))
            return site.Done("Kept.")

        made = site.Site(views={"app": app}, actions={"map.look": look, "map.edit": edit}, attach={},
                         live=lambda ctx: "1")
        first = data()["h"]
        with support.temp_root() as root:
            for name in ("ideas", "projects/Demo", "state"):
                (root / "data" / name).mkdir(parents=True)
            (root / "data" / "projects" / "Demo" / "app.json").write_text(
                json.dumps({"name": "Demo", "title": "Demo", "kind": "built_here"}), encoding="utf-8")
            shutil.copytree(STATIC, root / "static")
            (root / "static" / "pages.js").write_text(MAP_PAGES, encoding="utf-8")
            running = server.make_server(lambda: Context.load(str(root / "data"), env={}), port=0, site=made, static=root / "static")
            thread = threading.Thread(target=running.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
            thread.start()
            try:
                page, said = in_edge(f"http://127.0.0.1:{running.server_address[1]}/app/Demo?tab=map")
            finally:
                running.shutdown()
                running.server_close()
                thread.join(5)
        found = re.search(r'<pre id="saw">(.*?)</pre>', page, re.S)
        self.assertIsNotNone(found, page[-1500:] + said[-1500:])
        saw = json.loads(unescape(found[1]))
        self.assertNotIn("error", saw)
        self.assertEqual(saw["drag"], {"moved": [60, 40], "url": "?tab=map", "card": False})
        self.assertEqual(saw["wheel"], {"closer": True, "stays": True, "page": False})
        self.assertEqual(saw["pinch"], {"half": True, "jump": 10})              # the finger that stays goes on from where it is
        self.assertEqual(saw["slider"], ["1", "1"])
        self.assertEqual(saw["inside"], {"url": "?tab=map&in=dl", "where": "Films / Downloads", "loads": 1})
        self.assertEqual(saw["back"], {"url": "?tab=map", "where": "Films", "loads": 1})
        self.assertEqual(saw["escape"], {"open": True, "url": "?tab=map", "closed": True})
        self.assertEqual(saw["typed"], {"value": "my words", "same": True, "focus": True, "renamed": True, "newHash": True, "open": True})
        self.assertEqual(saw["big"], "fixed")
        self.assertEqual([name for name, _ in posted], ["look", "look", "edit"])
        # Each action is sent from where you are on the map. (Two on their way at once are followed by one more look.)
        self.assertEqual({(q["name"], q["tab"]) for q in asked}, {("Demo", "map")})
        parts = [q.get("part") for q in asked]
        self.assertEqual(parts, sorted(parts, key=bool))
        self.assertEqual((parts[0], parts[-2:]), (None, ["engine", "engine"]))
        self.assertEqual({k: posted[2][1][k] for k in ("part", "line")}, {"part": "engine", "line": "my words"})
        self.assertNotEqual(posted[2][1]["h"], first)
        self.assertNotIn("Content Security Policy", said)
        self.assertNotRegex(said, r"CONSOLE.*(Uncaught|SyntaxError|TypeError)")

    def test_the_board_in_use(self):
        """E26, M024: in a real browser a part is dragged, its arrows follow and it stays there after a reload; Enter opens
        it, Go inside opens a board, and each look is picked in turn without a word from the policy."""
        text = [BOARD]

        def app(ctx, query):
            return {"map": mapview.map_data(text[0], None, target="Demo", kind="project", look="board")}

        def look(ctx, target, fields):
            if fields["look"] == "palace":
                text[0] = BOARD.replace("- log:", "- late: Late | came while you held one\n- log:")
            return site.Done("")

        made = site.Site(views={"app": app}, actions={**choices.ACTIONS, "map.look": look}, attach={},
                         live=lambda ctx: "1")
        with support.temp_root() as root:
            for name in ("ideas", "projects/Demo", "state"):
                (root / "data" / name).mkdir(parents=True)
            (root / "data" / "projects" / "Demo" / "app.json").write_text(
                json.dumps({"name": "Demo", "title": "Demo", "kind": "built_here"}), encoding="utf-8")
            shutil.copytree(STATIC, root / "static")
            (root / "static" / "pages.js").write_text(BOARD_PAGES, encoding="utf-8")
            running = server.make_server(lambda: Context.load(str(root / "data"), env={}), port=0, site=made, static=root / "static")
            thread = threading.Thread(target=running.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
            thread.start()
            try:
                page, said = in_edge(f"http://127.0.0.1:{running.server_address[1]}/app/Demo?tab=map")
            finally:
                running.shutdown()
                running.server_close()
                thread.join(5)
        found = re.search(r'<pre id="saw">(.*?)</pre>', page, re.S)
        self.assertIsNotNone(found, page[-1500:] + said[-1500:])
        saw = json.loads(unescape(found[1]))
        self.assertNotIn("error", saw)
        self.assertEqual(saw["drag"], {"moved": True, "others": True, "follows": True, "still": True, "card": False, "url": "?tab=map"})
        self.assertEqual(saw["reloaded"], {"spot": True, "arrows": True})
        self.assertEqual(saw["enter"], {"url": "?tab=map&part=lib", "sel": True})
        self.assertEqual(saw["inside"]["url"], "?tab=map&in=dl")
        self.assertIn("Outside this board, in Films", saw["inside"]["ghost"])
        self.assertEqual(saw["link"], {"url": "?tab=map&link=lib%3Edl", "words": "Library \u2192 Downloads", "how": True, "hot": True})
        self.assertEqual(saw["title"], {"stays": True, "once": 1})
        self.assertEqual(saw["edge"], {"near": True})
        self.assertEqual(saw["whole"], [False, False, True, False])
        self.assertEqual([(look, plain) for look, _, plain in saw["looks"]], [("calm", False), ("palace", False), ("board", False)])
        self.assertEqual(saw["held"], [True] * 6)
        self.assertTrue(all(count >= 4 for _, count, _ in saw["looks"]), saw["looks"])
        self.assertNotIn("Content Security Policy", said)
        self.assertNotRegex(said, r"CONSOLE.*(Uncaught|SyntaxError|TypeError)")


if __name__ == "__main__":
    unittest.main()
