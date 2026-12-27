// The stage with made-up tools: looks that break, the pan's arithmetic, forms and words kept.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { register, type Key, type Look, type LookApi, type Make, type Pan } from "../src/map/looks.ts";
import { openMap, type Stage, type Tools } from "../src/map/stage.ts";
import type { MapView } from "../src/views.ts";
import { all, byTag, fire, newPage, settle, type FElement } from "./dom-fake.ts";

const folder = new URL("../fixtures/", import.meta.url);
const read = (name: string): MapView => JSON.parse(readFileSync(new URL(name, folder), "utf8")) as MapView;

interface World {
  map: Stage; host: FElement; url: string; pushed: string[]; acts: unknown[][]; ended: number;
  key(key: string, more?: Partial<Key>): Promise<void>; back(url: string): Promise<void>;
  one(cls: string): FElement; where(): string;
}

async function open(view: MapView, url = "/app/Demo?tab=map"): Promise<World> {
  const { host, dom, element } = newPage();
  let keys = (_e: Key): void => undefined;
  let back = (): void => undefined;
  const has = (n: FElement, cls: string): boolean => (n.getAttribute("class") ?? "").split(" ").includes(cls);
  const w: World = {
    map: undefined as unknown as Stage, host, url, pushed: [], acts: [], ended: 0,
    async key(key, more = {}) {
      keys({ key, target: null, preventDefault: () => undefined, ...more });
      await settle();
    },
    async back(to) {
      w.url = to;
      back();
      await settle();
    },
    one: (cls) => all(host).find((n) => has(n, cls)) as FElement,
    where: () => w.one("where").textContent,
  };
  const end = (): void => void w.ended++;
  const tools: Tools = {
    doc: dom, reduced: true, here: () => w.url, push: (u) => void (w.url = u, w.pushed.push(u)),
    onBack: (fn) => (back = fn, end), onKey: (fn) => (keys = fn, end), onSize: () => end,
    act: async (...args) => (w.acts.push(args), true), load: () => null, save: () => undefined,
    size: () => ({ w: 252, h: 120 }), area: () => ({ w: 1200, h: 800 }), frame: (fn) => (fn(0), 0), later: () => undefined,
  };
  w.map = openMap(element, view, tools);
  await settle();
  return w;
}

const names = (w: World): string => w.one("world").textContent;
const fake = (broken: "" | "show" | "update" | "home", seen: LookApi[] = []): Make => (api) => {
  seen.push(api);
  const fail = (at: string) => (): void => {
    if (broken === at) throw new Error(`broken ${at}`);
  };
  const look: Look = { hint: "", show: fail("show"), home: fail("home"), update: fail("update"), close: fail("") };
  return look;
};

test("map: a look that is not there is the plain one, with every part of every map", async () => {
  for (const name of readdirSync(folder).filter((n) => n.startsWith("map-"))) {
    const view = read(name);
    const w = await open(view);
    for (const p of view.parts) assert.ok(names(w).includes(p.name), `${name} ${p.id}`);
    assert.ok((w.one("mp-stage").getAttribute("class") ?? "").includes("plain"));
    w.map.close();
    assert.equal(w.ended, 3);
  }
});

test("map: a look that throws later makes way for the plain one", async () => {
  const view = read("map-build.json");
  for (const broken of ["show", "update", "home"] as const) {
    register("board", fake(broken));
    const w = await open(view);
    if (broken === "update") w.map.update(view);
    if (broken === "home") await fire(all(w.host).find((n) => n.getAttribute("data-zoom") === "home") as FElement, "click");
    assert.ok(names(w).includes("Recipe shelf"), broken);
    assert.equal(all(w.host).filter((n) => n.getAttribute("class") === "world").length, 1, "one view");
  }
});

test("map: the pan stays out from under the card, and zooms about the middle", async () => {
  const seen: LookApi[] = [];
  register("board", fake("", seen));
  const w = await open(read("map-build.json"));
  const api = seen[0] as LookApi;
  const pan: Pan = api.pan({ min: 0.3, max: 1.8 });
  assert.deepEqual(pan.area(), { x: 0, y: 132, w: 1200, h: 612 }, "under the title, which is 120 high here");
  api.go({ at: "", part: "shelf" });
  assert.equal(pan.area().w, 1200 - 396);
  pan.set({ x: 10, y: 20, k: 1 });
  const world = all(w.host).find((n) => n.getAttribute("class") === "world") as FElement;
  assert.equal(world.styles.get("transform"), "translate(10px, 20px) scale(1)");
  pan.zoom(100);
  assert.equal(pan.cam.k, 1.8);
});

test("map: one title, in the frame and not on the map: the way back, the name of what you look at, and its line", async () => {
  register("board", fake(""));
  const view = read("map-build.json");
  const w = await open(view);
  const title = (): string[] => w.one("head").childNodes.map((n) => n.textContent);
  assert.deepEqual(title(), [view.title, view.subtitle]);
  await w.back("/app/Demo?tab=map&in=kitchen");
  const kitchen = view.parts.find((p) => p.id === "kitchen")!;
  assert.deepEqual(title(), [`${view.title} / ${kitchen.name}`, kitchen.line]);
  assert.deepEqual(all(w.one("where")).filter((n) => n.tagName === "A").map((n) => n.textContent), [view.title], "only what is above it leads somewhere");
  assert.equal(all(w.host).filter((n) => n.tagName === "H2" && n.textContent === kitchen.name).length, 1);
});

test("map: keys go up one level at a time, and held keys are the browser's", async () => {
  register("board", fake(""));
  const w = await open(read("map-deep.json"), "/app/Demo?tab=map&in=floor&part=room");
  await w.key("Escape", { ctrlKey: true });
  assert.equal(w.pushed.length, 0);
  const seen: string[] = [];
  for (let i = 0; i < 6; i++) {
    await w.key("Escape");
    seen.push(w.url.replace("/app/Demo?tab=map", ""));
  }
  assert.deepEqual(seen, ["&in=floor", "&in=house", "&in=street", "&in=town", "", ""]);
});

test("map: what you haven't saved stands over the map, and Esc works on the slider", async () => {
  const w = await open(read("map-draft.json"), "/app/Demo?tab=map");
  assert.deepEqual(w.host.childNodes.map((n) => (n as FElement).getAttribute("class")?.split(" ")[0]), ["mp-under", "mp-stage", "mp-under"]);
  assert.ok(w.host.childNodes[0]?.textContent.startsWith("Your changes, not saved yet"));
  const view = read("map-build.json");
  const v = await open(view, "/app/Demo?tab=map&part=" + view.top[0]);
  assert.equal(v.host.childNodes[0]?.textContent, "");
  await v.key("Escape", { target: all(v.host).find((n) => n.getAttribute("type") === "range") as unknown as EventTarget });
  assert.equal(v.url, "/app/Demo?tab=map");
});

test("map: Back to another tab or page moves nothing", async () => {
  const w = await open(read("map-build.json"), "/app/Demo?tab=map&in=kitchen");
  assert.equal(w.where(), "Recipe box / Cooking view");
  await w.back("/app/Demo?tab=about");
  await w.back("/apps");
  assert.equal(w.where(), "Recipe box / Cooking view");
  await w.back("/app/Demo?tab=map&in=shopping");
  assert.equal(w.where(), "Recipe box / Shopping list");
  assert.equal(w.pushed.length, 0);
});

test("map: no two boxes of a page share an id, and every form says which map it changes", async () => {
  for (const name of ["map-build.json", "map-draft.json", "map-long-names.json", "map-odd-names.json", "map-one.json"]) {
    const view = read(name);
    const w = await open(view);
    for (const p of view.parts) {
      w.map.go({ at: p.parent, part: p.id });
      const ids = all(w.host).flatMap((n) => (n.getAttribute("id") === null ? [] : [n.getAttribute("id") as string]));
      assert.equal(new Set(ids).size, ids.length, `${name} ${p.id}: ${ids.join(" ")}`);
      for (const form of byTag(w.host, "form")) {
        assert.ok((form.getAttribute("data-act") ?? "").startsWith("map."));
        assert.equal((JSON.parse(form.getAttribute("data-fields") ?? "{}") as { h?: string }).h, view.h);
      }
    }
  }
});

test("map: a map that can't be read offers no Save, and what you typed in its text stays", async () => {
  const view = read("map-broken.json");
  const w = await open(view);
  const acts = (): string[] => byTag(w.host, "form").map((f) => f.getAttribute("data-act") as string);
  assert.deepEqual(acts(), ["map.discard", "map.text"]);
  assert.ok(w.one("draft").textContent.includes("can't be saved") && !w.one("draft").textContent.includes("Saving"));
  const box = byTag(w.host, "textarea")[0] as FElement;
  box.value = "my repair";
  box.focus();
  w.map.update({ ...view, h: "newer" });
  assert.ok(byTag(w.host, "textarea")[0] === box && box.value === "my repair");
  w.map.update(read("map-build.json"));
  assert.ok(!(w.one("mp-stage").getAttribute("class") ?? "").includes("broken"));
});
