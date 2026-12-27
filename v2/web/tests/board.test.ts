// The board on the small page: words, dots, memory, a drag that the data interrupts, clicks.
import test from "node:test";
import assert from "node:assert/strict";
import "../src/map/board.ts";
import { openMap, type Stage, type Tools } from "../src/map/stage.ts";
import type { MapConnection, MapPart, MapView } from "../src/views.ts";
import { all, newPage, settle, type FElement, type FNode } from "./dom-fake.ts";

const part = (id: string, more: Partial<MapPart> = {}): MapPart => ({
  id, name: `Part ${id}`, line: "", note: "", code: [], parent: "", children: [], depth: 0, hue: "cobalt", own: "cobalt",
  done: 0, total: 0, steps: [], extra: [], ...more,
});
const to = (a: string, b: string, label: string, both = false): MapConnection => ({ a, b, label, note: "", both });
const map = (parts: MapPart[], connections: MapConnection[]): MapView => ({
  kind: "project", target: "Made", title: "Made", subtitle: "", top: parts.filter((p) => p.parent === "").map((p) => p.id), parts,
  connections, whole: { done: 0, total: 0 }, loose: [], look: "board", editable: false, draft: null, text: "", h: "1", problems: [],
});

/** An event from the target up, with what a real one has and the small page's own lacks. */
async function send(target: FElement, type: string, more: Record<string, unknown> = {}): Promise<void> {
  let stopped = false;
  const e: Record<string, unknown> = { type, target, currentTarget: target, button: 0, pointerId: 1, clientX: 0, clientY: 0, detail: 1,
    preventDefault: () => undefined, stopPropagation: () => void (stopped = true), ...more };
  for (let n: FNode | null = target; n !== null && !stopped; n = n.parentNode) {
    const element = n as FElement;
    e["currentTarget"] = element;
    for (const fn of [...(element.listeners?.get(type) ?? [])]) fn(e as never);
  }
  await settle();
}

async function open(view: MapView, more: { url?: string; reduced?: boolean; stored?: Map<string, string> } = {}) {
  const { host, dom, element } = newPage();
  const w = { url: more.url ?? "/app/Made?tab=map", stored: more.stored ?? new Map<string, string>(), pushed: [] as string[] };
  let clock = 0;
  const tools: Tools = {
    doc: dom, reduced: more.reduced ?? true, here: () => w.url, push: (u) => void (w.url = u, w.pushed.push(u)),
    onBack: () => () => undefined, onKey: () => () => undefined, onSize: () => () => undefined, act: async () => true,
    load: (k) => w.stored.get(k) ?? null, save: (k, v) => void w.stored.set(k, v),
    size: () => ({ w: 252, h: 120 }), area: () => ({ w: 1200, h: 800 }), frame: (fn) => (fn(clock += 1000), 0), later: (_ms, fn) => fn(),
  };
  const stage: Stage = openMap(element, view, tools);
  await settle();
  const having = (cls: string): FElement[] => all(host).filter((n) => (n.getAttribute("class") ?? "").split(" ").includes(cls));
  Object.assign(having("view")[0]!, { getBoundingClientRect: () => ({ left: 0, top: 0 }) });
  const card = (id: string): FElement => having("mp-card").find((n) => n.getAttribute("data-id") === id)!;
  return { w, stage, host, having, card, left: (id: string): string => card(id).styles.get("left") ?? "" };
}

test("board: words show only when you point once there are more than twelve arrows", async () => {
  const parts = Array.from({ length: 15 }, (_, i) => part(`p${i}`));
  const few = await open(map(parts, parts.slice(1, 13).map((p) => to("p0", p.id, "w"))));
  assert.equal(few.having("mp-arrow").length, 12);
  assert.equal(few.having("many").length, 0);
  const lots = await open(map(parts, parts.slice(1, 14).map((p) => to("p0", p.id, "w"))));
  assert.equal(lots.having("many").length, 13);
  await send(lots.card("p3"), "pointerenter");
  assert.equal(lots.having("hot").length, 1);
  await send(lots.card("p3"), "pointerleave");
  assert.equal(lots.having("hot").length, 0);
  lots.stage.update(map(parts, parts.slice(1, 14).map((p) => to("p0", p.id, "w"))));      // the arrows are drawn again
  await settle();
  const first = lots.having("mp-arrow")[0]!;
  assert.equal(first.listeners.get("pointerenter")!.size, 1);
  await send(first, "pointerenter");
  assert.equal(lots.having("hover").length, 1);
});

test("board: long words are cut at thirty characters, the whole of them in a title", async () => {
  const words = "a label that goes on far longer than any arrow has room for";
  const b = await open(map([part("a"), part("b")], [{ a: "a", b: "b", label: words, note: "and why", both: false }]));
  const arrowed = b.having("mp-arrow")[0]!;
  const text = all(arrowed).find((n) => n.tagName === "text")!.textContent;
  assert.ok([...text].length <= 30 && text.endsWith("\u2026"), text);
  assert.equal(all(arrowed).find((n) => n.tagName === "title")!.textContent, `${words} (and why)`);
});

test("board: a line that goes both ways has two heads and two dots, one of them running back", async () => {
  const b = await open(map([part("a"), part("b")], [to("a", "b", "shares", true)]), { reduced: false });
  const inside = all(b.having("mp-arrow")[0]!);
  const motions = inside.filter((n) => n.tagName === "animateMotion");
  assert.deepEqual(motions.map((n) => n.getAttribute("keyPoints")), [null, "1;0"]);
  assert.ok(motions.every((n) => (n.getAttribute("path") ?? "").startsWith("M")));
  assert.equal(inside.find((n) => n.getAttribute("class") === "mp-head")!.getAttribute("d")!.split("Z").length, 3);
});

async function dragBy(b: Awaited<ReturnType<typeof open>>, id: string, dx: number, up = true): Promise<void> {
  await send(b.card(id), "pointerdown", { clientX: 100, clientY: 100 });
  await send(b.card(id), "pointermove", { clientX: 100 + dx, clientY: 100 });
  if (up) await send(b.card(id), "pointerup", { clientX: 100 + dx, clientY: 100 });
}

test("board: only what you dragged is remembered, and a part outside is not dragged", async () => {
  const view = map([part("a"), part("b", { children: ["c"] }), part("c", { parent: "b", depth: 1 })], [to("a", "c", "x")]);
  const b = await open(view);
  await dragBy(b, "a", 50);
  assert.deepEqual(Object.keys(JSON.parse(b.w.stored.get("map-board:Made:")!) as object), ["a"]);
  const inner = await open(view, { url: "/app/Made?tab=map&in=b" });
  const was = inner.left("a");
  await dragBy(inner, "a", 50);
  assert.equal(inner.left("a"), was);
  assert.equal(inner.w.stored.size, 0);
});

test("board: the data that came while you held a part is drawn when you let go", async () => {
  const view = map([part("a"), part("b")], []);
  const b = await open(view);
  await dragBy(b, "a", 80, false);
  const held = b.left("a");
  b.stage.update(map([part("a"), part("b"), part("new")], []));
  await settle();
  assert.equal(b.having("mp-card").length, 2);
  await send(b.card("a"), "pointerup", { clientX: 180, clientY: 100 });
  assert.equal(b.having("mp-card").length, 3);
  assert.equal(b.left("a"), held);
});

test("board: a mouse let go outside the map before the drag began holds nothing when it comes back", async () => {
  const b = await open(map([part("a"), part("b")], []));
  const world = b.having("world")[0]!;
  const spots = (): string[] => [b.left("a"), world.styles.get("transform") ?? ""];
  const mouse = (x: number, buttons: number) => ({ pointerType: "mouse", clientX: x, clientY: 100, buttons });
  const was = spots();
  for (const on of [b.card("a"), world]) {
    await send(on, "pointerdown", mouse(100, 1));
    await send(on, "pointermove", mouse(160, 0));
    await send(on, "pointermove", mouse(190, 0));
    assert.deepEqual(spots(), was);
  }
  await send(b.card("a"), "pointerdown", mouse(100, 1));
  await send(b.card("a"), "pointermove", mouse(160, 1));
  assert.ok(b.left("a") !== was[0]);
});

test("board: a click on the wall closes the card, and the click after a drag opens none", async () => {
  const view = map([part("a"), part("b")], []);
  const b = await open(view);
  await dragBy(b, "a", 40);
  await send(b.card("a"), "click");
  assert.deepEqual(b.w.pushed, []);
  await send(b.card("a"), "click");
  assert.deepEqual(b.w.pushed, ["/app/Made?tab=map&part=a"]);
  assert.ok((b.card("a").getAttribute("class") ?? "").includes("sel"));
  await send(b.having("world")[0]!, "click");
  assert.equal(b.w.url, "/app/Made?tab=map");
});

test("board: going inside and out again with motion ends on the board asked for", async () => {
  const view = map([part("b", { children: ["c"] }), part("c", { parent: "b", depth: 1 })], []);
  const b = await open(view, { reduced: false });
  b.stage.go({ at: "b", part: "" });
  await settle();
  assert.ok(b.card("c") !== undefined && b.card("b") === undefined);
  b.stage.go({ at: "", part: "" });
  await settle();
  assert.ok(b.card("b") !== undefined && b.card("c") === undefined);
});

test("board: a remembered place that is no finite number is none", async () => {
  const view = map([part("a"), part("b")], []);
  const plain = await open(view);
  for (const kept of ['{"a": {"x": 1e999, "y": 0}}', '{"a": {"x": 0, "y": -1e999}}', '{"a": {"x": null, "y": 0}}', '{"a": null}']) {
    const b = await open(view, { stored: new Map([["map-board:Made:", kept]]) });
    assert.equal(b.left("a"), plain.left("a"), kept);
  }
});

test("board: a click on an arrow opens the card of the connection, and Esc or the wall closes it", async () => {
  const view = map([part("a", { children: ["c"] }), part("b"), part("c", { parent: "a", depth: 1 })],
    [{ a: "a", b: "b", label: "gives", note: "Every evening, and you see it on the page.", both: false }, to("c", "b", "asks")]);
  const b = await open(view);
  await send(b.having("mp-arrow")[0]!, "click");
  assert.equal(b.w.url, "/app/Made?tab=map&link=a%3Eb");
  const panel = b.having("panel")[0]!;
  assert.ok((panel.getAttribute("class") ?? "").includes("open"));
  for (const words of ["Part a \u2192 Part b", "gives", "Every evening, and you see it on the page.", "Part c \u2192 Part b", "asks", "isn't written down yet"]) {
    assert.ok(panel.textContent.includes(words), words);
  }
  assert.equal(b.having("hot").length, 1);
  await send(b.having("world")[0]!, "click");
  assert.equal(b.w.url, "/app/Made?tab=map");
  assert.equal(b.having("hot").length, 0);
  const gone = await open(map([part("a"), part("b")], []), { url: "/app/Made?tab=map&link=a%3Eb" });      // it is no more
  assert.ok(!(gone.having("panel")[0]!.getAttribute("class") ?? "").includes("open"));
});

test("board: your hand can't leave the map, and it grows with a part you drag out", async () => {
  const b = await open(map([part("a"), part("b")], [to("a", "b", "x")]));
  const world = b.having("world")[0]!;
  const at = (): number[] => (world.styles.get("transform") ?? "").match(/-?[\d.]+(?:e-?\d+)?/g)!.map(Number);
  const drag = async (dx: number): Promise<void> => {
    await send(world, "pointerdown", { clientX: 600, clientY: 400 });
    for (const x of [600 + dx / 2, 600 + dx]) await send(world, "pointermove", { clientX: x, clientY: 400 });
    await send(world, "pointerup", { clientX: 600 + dx, clientY: 400 });
  };
  await drag(9000);
  const right = at()[0]!;
  await drag(9000);
  assert.equal(at()[0], right);
  await drag(-9000);
  const left = at()[0]!;
  assert.ok(left < right && right - left < 1200, `${left} ${right}`);
  const was = at()[2]!;
  for (let i = 0; i < 40; i++) await send(world, "wheel", { deltaY: 400 });
  assert.ok(at()[2]! <= was && at()[2]! > 0.5, "no further out than the whole map");
  await dragBy(b, "b", 700);
  await drag(-9000);
  assert.ok(at()[0]! < left, "it goes further now");
});

test("board: Whole map shows every part and leaves no empty strip, also after you spread the parts and brought them back", async () => {
  const view = map([part("a"), part("b"), part("c", { children: ["d"] }), part("d", { parent: "c", depth: 1 })], [to("a", "b", "x")]);
  /** Where the parts stand on the screen: how far in from the left, the top, the right and the bottom of the free area. */
  const margins = async (b: Awaited<ReturnType<typeof open>>): Promise<number[]> => {
    await send(all(b.host).find((n) => n.getAttribute("data-zoom") === "home")!, "click");
    const [x, y, k] = (b.having("world")[0]!.styles.get("transform") ?? "").match(/-?[\d.]+(?:e-?\d+)?/g)!.map(Number) as [number, number, number];
    const at = b.having("mp-card").map((n) => [Number.parseFloat(n.styles.get("left")!) * k + x, Number.parseFloat(n.styles.get("top")!) * k + y] as const);
    return [Math.min(...at.map((p) => p[0])), Math.min(...at.map((p) => p[1])) - 132, 1200 - Math.max(...at.map((p) => p[0] + 252 * k)),
      612 - Math.max(...at.map((p) => p[1] + 120 * k - 132))];
  };
  const places = (far: number): Map<string, string> => new Map([["map-board:Made:", JSON.stringify({ a: { x: 0, y: 0 }, b: { x: far, y: 0 }, c: { x: 0, y: 200 } })]]);
  for (const url of ["", "&part=a", "&link=a%3Eb", "&in=c"]) {                  // with a card open and from inside a part too
    for (const far of [400, 1500, 6000]) {
      const got = await margins(await open(view, { url: `/app/Made?tab=map${url}`, stored: places(far) }));
      assert.ok(got.every((m) => m >= 29.9), `all of it: ${url} ${far} ${got}`);
      assert.ok(Math.abs(got[0]! - got[2]!) < 1, `in the middle: ${url} ${far} ${got}`);
      if (far > 400) assert.ok(got[0]! < 31, `no strip beside it: ${url} ${far} ${got}`);
    }
  }
  const b = await open(view, { stored: places(400) });
  const before = await margins(b);
  await dragBy(b, "b", 900);
  await margins(b);
  const k = Number((b.having("world")[0]!.styles.get("transform") ?? "").match(/scale\(([\d.]+)/)![1]);
  const back = 1100 - (Number.parseFloat(b.left("b")) - 400) * k;              // to where it was
  for (const [type, clientX] of [["down", 1100], ["move", back], ["up", back]] as const) await send(b.card("b"), `pointer${type}`, { clientX, clientY: 100 });
  (await margins(b)).forEach((m, n) => assert.ok(Math.abs(m - before[n]!) < 0.5, `${m} ${before[n]}`));
});
