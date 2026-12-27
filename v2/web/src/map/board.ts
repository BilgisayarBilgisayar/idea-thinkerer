// The board (S2 brief, step 78, rules 7 to 11; v1's board.js): each level of the map as parts laid out in the order
// things flow, joined by labelled arrows. Registered twice, as `board` and as `calm`: the two colour sets are only
// styles. Of the document it uses what step 72's rule 4 allows, and setPointerCapture.

import { el, mount, type Tree } from "../dom.ts";
import { moon } from "../parts.ts";
import { arrow, length, pointsOf, spotOn, tailHead, type Arrow, type Rect } from "./arrows.ts";
import { fit, letGo, zoomAt, type Box, type Cam } from "./camera.ts";
import { place as layout, type Spot } from "./layout.ts";
import { register, type Look, type LookApi } from "./looks.ts";
import type { Link, Model, Place } from "./model.ts";

const LIMITS = { min: 0.3, max: 1.8 };
const READABLE = 0.62;                        // a board too big to read whole starts at its left edge at this size
const SHOWN = 12;                             // with more arrows than this, words show only when you point
const LONGEST = 30;                           // characters of an arrow's words
const DRAG = 5;                               // pixels before a press is a drag
const EDGE = 40;                              // a part held this near the edge of the view takes the map along
const SPEED = 14;                             // pixels a frame, at the very edge
const HINT = "Drag a part to put it where you like. Click one, or an arrow, to read about it. Go inside to open it.";

interface Card {
  readonly element: HTMLElement;
  readonly ghost: boolean;
  rect: Rect;
}

interface Line {
  readonly link: Link;
  readonly group: Element;
  readonly label: string;
  readonly size: { readonly w: number; readonly h: number };
  readonly lane: -1 | 0 | 1;
  readonly both: boolean;
  readonly out: boolean;                      // leads to a part outside the board
  shape: Arrow | null;
  points: readonly Spot[];
  box: Rect | null;                           // where its words stand
  over: boolean;                              // the pointer is on it
}

interface Held {
  readonly id: string;
  readonly pointer: number;
  readonly x: number;
  readonly y: number;
  from: Spot;
  now: Spot;                                  // where the pointer is
  moved: boolean;
}

/** Whether the node or one above it, below `top`, has the class or attribute. */
function within(from: EventTarget | null, top: Node, is: (element: Element) => boolean): boolean {
  for (let n = from as Node | null; n !== null && n !== top; n = n.parentNode) if (n.nodeType === 1 && is(n as Element)) return true;
  return false;
}
const classed = (element: Element, name: string): boolean => (element.getAttribute("class") ?? "").split(" ").includes(name);

/** About how wide the words are, from their number; wide scripts count double. */
function wide(words: string): number {
  let sum = 0;
  for (const c of words) sum += c.codePointAt(0)! >= 0x2e80 ? 12.5 : 6.6;
  return Math.ceil(sum) + 20;
}

function cut(words: string): string {
  const all = [...words];
  return all.length > LONGEST ? all.slice(0, LONGEST - 1).join("").trimEnd() + "\u2026" : words;
}

/** The blocks of the parts inside a part, each with its own moon, as deep as the slider says. */
function blocks(m: Model, id: string, at: string, depth: number): Tree {
  return el("div", { class: "mp-inner" }, m.part(id).children.map((c) => {
    const p = m.part(c);
    const open = m.opens(c, at, depth);
    const hidden = open ? 0 : p.children.length;
    return el("div", { key: c, class: "mp-block" }, moon(m.frac(c), 7), el("b", { dir: "auto" }, p.name),
      hidden > 0 ? el("span", { class: "mp-inside" }, `+${hidden} inside`) : null,
      open ? blocks(m, c, at, depth) : null);
  }));
}

function body(m: Model, id: string, at: string, depth: number): Tree[] {
  const p = m.part(id);
  const f = m.frac(id);
  const count = m.count(id);
  const many = p.children.length;
  const words = f === null ? "Not built yet" : count === "" ? "In your code" : `${count} step${p.total !== 1 ? "s" : ""}`;
  return [
    el("div", { class: "mp-crow" }, moon(f, 8), el("span", null, words)),
    ...(f === null ? [] : [moon(f, 70, "mp-art")]),
    el("h3", { dir: "auto" }, p.name),
    ...(p.line === "" ? [] : [el("p", { dir: "auto" }, p.line)]),
    ...(many === 0 ? [] : [
      m.opens(id, at, depth) ? blocks(m, id, at, depth) : el("p", { class: "mp-more" }, `${many} part${many === 1 ? "" : "s"} inside`),
      el("button", { type: "button", class: "mp-open", "data-open": true }, "Go inside"),
    ]),
  ];
}

export function board(api: LookApi): Look {
  const tools = api.tools;
  const view = api.view;
  const pan = api.pan(LIMITS, () => whole());
  api.camera = { zoom: (factor) => pan.zoom(factor) };

  let at = "";                                 // the board that is drawn
  let depth = 0;
  let built = false;
  let cards = new Map<string, Card>();
  let lines: Line[] = [];
  let title: HTMLElement | null = null;
  let heading: Spot = { x: 0, y: 0 };          // where the title stands
  let held: Held | null = null;
  let dragged = false;                         // the click that follows a drag is none
  let stale = false;                           // the data came again while a part was in your hand
  let selected = "";
  let pointed = "";
  let moves = 0;                               // the latest move between boards wins
  let closed = false;
  let pulling = false;                         // the map goes along with the part you hold at its edge

  // ---- what you put where -------------------------------------------------------------------------

  const memory = (): string => `map-board:${api.model.view.target}:${at}`;

  /** The places you dragged parts to; anything that isn't two finite numbers is none. */
  function remembered(): Record<string, Spot> {
    let kept: unknown;
    try {
      kept = JSON.parse(tools.load(memory()) ?? "{}");
    } catch {
      return {};
    }
    if (typeof kept !== "object" || kept === null) return {};
    return Object.fromEntries(Object.entries(kept as Record<string, unknown>).flatMap(([id, v]) => {
      const spot = v as { x?: unknown; y?: unknown } | null;
      return Number.isFinite(spot?.x) && Number.isFinite(spot?.y) ? [[id, { x: spot!.x as number, y: spot!.y as number }]] : [];
    }));
  }

  // ---- drawing ------------------------------------------------------------------------------------

  function card(m: Model, id: string, ghost: boolean): Tree {
    const p = m.part(id);
    const where = p.parent === "" ? m.view.title : m.part(p.parent).name;
    const act = (): void => {
      if (ghost) api.go({ at: p.parent, part: id });
      else api.go({ at, part: id });
    };
    return el("div", {
      key: id, class: ghost ? "mp-card ghost" : "mp-card", "data-id": id, "data-hue": p.own, "data-nopan": true, role: "button", tabindex: 0,
      "aria-label": p.line === "" ? p.name : `${p.name}: ${p.line}`,
      on: {
        click: (e) => {
          e.stopPropagation();                  // going to another board takes this card away before the view hears of it
          if (dragged) {
            dragged = false;
            return;
          }
          if (within(e.target, e.currentTarget as Node, (x) => x.hasAttribute("data-open"))) api.go({ at: id, part: "" });
          else act();
        },
        dblclick: () => {
          if (!ghost && p.children.length > 0) api.go({ at: id, part: "" });
        },
        keydown: (e) => {
          const key = (e as KeyboardEvent).key;
          if (e.target !== e.currentTarget || (key !== "Enter" && key !== " ")) return;
          e.preventDefault();
          act();
        },
        pointerdown: (e) => grab(e as PointerEvent, id, ghost),
        pointerenter: () => point(id),
        pointerleave: () => point(""),
      },
    }, ghost ? [el("h3", { dir: "auto" }, p.name), el("p", { dir: "auto" }, `Outside this board, in ${where}`)] : body(m, id, at, depth));
  }

  function line(link: Link, label: string, full: string, size: Line["size"], both: boolean): Tree {
    const key = `${link.a}>${link.b}`;
    return el("g", { key, class: "mp-arrow", "data-a": link.a, "data-b": link.b,
      on: { pointerenter: () => over(key, true), pointerleave: () => over(key, false), click: () => api.go({ at, part: "", link: key }) } },
      full === "" ? null : el("title", null, full),
      el("path", { class: "mp-line" }),
      el("path", { class: "mp-hit" }),
      el("path", { class: "mp-head" }),
      tools.reduced ? null : (both ? [false, true] : [false]).map((back) => el("circle", { key: back ? "back" : "on", class: "mp-dot", r: 3.5 },
        el("animateMotion", { repeatCount: "indefinite", ...(back ? { keyPoints: "1;0", keyTimes: "0;1", calcMode: "linear" } : {}) }))),
      label === "" ? null : el("g", { class: "mp-tag" },
        el("rect", { x: -size.w / 2, y: -size.h / 2, width: size.w, height: size.h, rx: size.h / 2 }),
        el("text", { "text-anchor": "middle", "dominant-baseline": "central" }, label)));
  }

  function build(enter: boolean): void {
    const m = api.model;
    built = true;
    depth = api.depth();
    held = null;
    stale = false;
    pointed = "";
    if (at !== "" && !m.has(at)) at = "";
    const level = m.board(at);
    const links = [...level.inner, ...level.outer];
    const keys = new Set(links.map((l) => `${l.a}>${l.b}`));
    const drawnLines = links.map((link) => {
      const words = link.items.map((c) => c.label).filter((w) => w !== "").join("; ");
      const label = cut(words);
      const full = link.items.map((c) => c.label + (c.note !== "" ? ` (${c.note})` : "")).filter((w) => w !== "").join("\n");
      const size = label === "" ? { w: 0, h: 0 } : { w: wide(label), h: 24 };
      const lane: -1 | 0 | 1 = keys.has(`${link.b}>${link.a}`) ? (link.a < link.b ? -1 : 1) : 0;
      return { link, label, full, size, lane, both: link.items.some((c) => c.both), out: level.outer.includes(link) };
    });
    const top = at === "" ? null : m.part(at);
    const all = [...level.nodes.map((id) => ({ id, ghost: false })), ...level.ghosts.map((id) => ({ id, ghost: true }))];
    mount(api.world, el("div", { key: `board ${at}`, class: enter ? "mp-board mp-in" : "mp-board" },
      el("div", { key: "title", class: "mp-title" },
        el("h2", { dir: "auto" }, top === null ? m.view.title : top.name),
        el("p", { dir: "auto" }, top === null ? m.view.subtitle : top.line)),
      el("svg", { key: "arrows", class: "mp-arrows" }, drawnLines.map((l) => line(l.link, l.label, l.full, l.size, l.both))),
      all.map(({ id, ghost }) => card(m, id, ghost))), tools.doc);

    const [head, svg, ...elements] = [...(api.world.firstChild as Node).childNodes] as HTMLElement[];
    title = head ?? null;
    const sizes = all.map(({ id, ghost }, n) => ({ id, ghost, ...tools.size(elements[n]!) }));
    const spots = layout(sizes, links, remembered());
    cards = new Map(all.map(({ id, ghost }, n) => [id, { element: elements[n]!, ghost, rect: { ...spots.get(id)!, w: sizes[n]!.w, h: sizes[n]!.h } }]));
    lines = drawnLines.map((l, n) => ({ link: l.link, group: svg!.childNodes[n] as Element, label: l.label, size: l.size, lane: l.lane,
      both: l.both, out: l.out, shape: null, points: [], box: null, over: false }));
    for (const c of cards.values()) put(c);
    route(lines);
    const parts = bounds(false);
    heading = { x: parts.x, y: parts.y - (title === null ? 0 : tools.size(title).h) - 40 };
    title?.style.setProperty("left", `${heading.x}px`);
    title?.style.setProperty("top", `${heading.y}px`);
    mark();
  }

  function put(c: Card): void {
    c.element.style.setProperty("left", `${c.rect.x}px`);
    c.element.style.setProperty("top", `${c.rect.y}px`);
  }

  /** Draw these arrows: the curves first, then their words off the parts, each other and the other curves. */
  function route(which: readonly Line[]): void {
    const rects = [...cards.values()].map((c) => c.rect);
    for (const l of which) {
      const from = cards.get(l.link.a)!.rect;
      const to = cards.get(l.link.b)!.rect;
      l.shape = arrow(from, to, rects.filter((r) => r !== from && r !== to), l.lane, l.size);
      l.points = pointsOf(l.shape.d);
      l.box = null;
    }
    for (const l of which) {
      const shape = l.shape!;
      let mid = shape.mid;
      if (l.label !== "") {
        const taken = lines.flatMap((o) => (o !== l && o.box !== null ? [o.box] : []));
        const others = lines.flatMap((o) => (o !== l ? o.points : []));
        mid = spotOn(shape.d, l.size, rects, taken, others);
        l.box = { x: mid.x - l.size.w / 2, y: mid.y - l.size.h / 2, w: l.size.w, h: l.size.h };
      }
      paint(l, shape, mid);
    }
  }

  function paint(l: Line, shape: Arrow, mid: Spot): void {
    const seconds = Math.max(2, Math.min(9, length(shape.d) / 90));
    let back = false;
    for (const n of Array.from(l.group.childNodes) as Element[]) {
      const tag = n.tagName;
      if (tag === "path") {
        n.setAttribute("d", classed(n, "mp-head") ? shape.head + (l.both ? tailHead(shape.d) : "") : shape.d);
      } else if (tag === "circle") {
        const motion = n.firstChild as Element;
        motion.setAttribute("path", shape.d);
        motion.setAttribute("dur", `${(back ? seconds * 1.15 : seconds).toFixed(1)}s`);
        back = true;
      } else if (tag === "g") {
        n.setAttribute("transform", `translate(${mid.x.toFixed(1)} ${mid.y.toFixed(1)})`);
      }
    }
  }

  /** The box around the parts, and around the arrows too. */
  function bounds(withArrows: boolean): Box {
    const xs: number[] = [];
    const ys: number[] = [];
    for (const c of cards.values()) {
      xs.push(c.rect.x, c.rect.x + c.rect.w);
      ys.push(c.rect.y, c.rect.y + c.rect.h);
    }
    if (withArrows) {
      for (const l of lines) {
        for (const p of l.points) {
          xs.push(p.x);
          ys.push(p.y);
        }
        if (l.box !== null) {
          xs.push(l.box.x, l.box.x + l.box.w);
          ys.push(l.box.y, l.box.y + l.box.h);
        }
      }
    }
    if (xs.length === 0) return { x: 0, y: 0, w: 0, h: 0 };
    const x = Math.min(...xs);
    const y = Math.min(...ys);
    return { x, y, w: Math.max(...xs) - x, h: Math.max(...ys) - y };
  }

  // ---- what stands out ----------------------------------------------------------------------------

  /** The card that shows a part: its own, or the one it is a block in. */
  function holding(id: string): string {
    if (id === "" || !api.model.has(id)) return "";
    return cards.has(id) ? id : api.model.path(id).find((above) => cards.has(above) && !cards.get(above)!.ghost) ?? "";
  }

  function mark(): void {
    const on = pointed || selected;
    const chosen = api.place().link;
    for (const [id, c] of cards) {
      const names = ["mp-card", c.ghost ? "ghost" : "", id === selected ? "sel" : "", held?.moved === true && held.id === id ? "lift" : ""];
      c.element.setAttribute("class", names.filter((n) => n !== "").join(" "));
    }
    for (const l of lines) {
      const hot = on !== "" && (l.link.a === on || l.link.b === on || l.link.items.some((i) => i.a === on || i.b === on));
      const names = ["mp-arrow", lines.length > SHOWN ? "many" : "", l.out ? "out" : "", hot || `${l.link.a}>${l.link.b}` === chosen ? "hot" : "", l.over ? "hover" : ""];
      l.group.setAttribute("class", names.filter((n) => n !== "").join(" "));
    }
  }

  function over(key: string, on: boolean): void {
    for (const l of lines) if (`${l.link.a}>${l.link.b}` === key) l.over = on;
    mark();
  }

  function point(id: string): void {
    if (held?.moved === true || api.place().part !== "" || api.place().link !== undefined) return;
    pointed = id;
    mark();
  }

  // ---- the camera ---------------------------------------------------------------------------------

  /** The board with its title: this is all there is of the map, and it grows with the part you drag out of it. */
  function whole(): Box {
    const all = bounds(true);
    const size = title === null ? { w: 0, h: 0 } : tools.size(title);
    const left = title === null ? all.x : heading.x;
    const x = Math.min(all.x, left);
    const y = Math.min(all.y, title === null ? all.y : heading.y);
    return { x, y, w: Math.max(all.x + all.w, left + size.w) - x, h: all.y + all.h - y };
  }

  /** The whole board when it stays readable, else its left edge. */
  function fitted(): Cam {
    const box = whole();
    const area = pan.area();
    const all = fit(box, area, { ...LIMITS, pad: 30, maxK: 1.1 });
    if (all.k >= READABLE) return all;
    return { k: READABLE, x: area.x + 30 - box.x * READABLE, y: area.y + Math.max(30, (area.h - box.h * READABLE) / 2) - box.y * READABLE };
  }

  const near = (r: Rect): Cam => fit(r, pan.area(), { ...LIMITS, maxK: LIMITS.max });
  const middle = (): { x: number; y: number } => {
    const area = pan.area();
    return { x: area.x + area.w / 2, y: area.y + area.h / 2 };
  };

  /** What you opened, a part or an arrow's words, isn't left under the card. */
  function reveal(id: string): void {
    const chosen = api.place().link;
    const rect = chosen === undefined ? cards.get(id)?.rect : lines.find((l) => `${l.link.a}>${l.link.b}` === chosen)?.box;
    if (rect === undefined || rect === null) return;
    const area = pan.area();
    const cam = pan.cam;
    const x = rect.x * cam.k + cam.x;
    const y = rect.y * cam.k + cam.y;
    const right = area.x + area.w - 20;
    let dx = Math.min(0, right - (x + rect.w * cam.k));
    if (x + dx < area.x + 20) dx = area.x + 20 - x;
    let dy = Math.min(0, area.y + area.h - (y + rect.h * cam.k));
    if (y + dy < area.y) dy = area.y - y;
    if (Math.abs(dx) > 0.5 || Math.abs(dy) > 0.5) pan.fly({ x: cam.x + dx, y: cam.y + dy, k: cam.k }, 420);
  }

  function select(part: string): void {
    selected = holding(part);
    pointed = "";
    mark();
  }

  // ---- moving between boards ----------------------------------------------------------------------

  /** Into a part: towards it, then its board grows. Out of one: from close to it back to the whole. */
  function travel(to: Place): void {
    const m = api.model;
    const from = at;
    const mine = ++moves;
    const deeper = to.at !== "" && m.inside(to.at, from);
    const via = deeper ? cards.get(m.path(to.at)[from === "" ? 0 : m.path(from).length] ?? "") : undefined;
    const left = !deeper && from !== "" && m.has(from) && m.inside(from, to.at) ? m.path(from)[to.at === "" ? 0 : m.path(to.at).length] ?? "" : "";
    const swap = (): void => {
      at = to.at;
      build(true);
      const target = fitted();
      const came = cards.get(left);
      pan.set(came !== undefined ? near(came.rect) : zoomAt(target, middle(), deeper ? 0.7 : 1.25, LIMITS));
      pan.fly(target, 480);
      select(to.part);
      tools.later(500, () => {
        if (!closed && mine === moves) reveal(selected);
      });
    };
    if (via === undefined || tools.reduced) {
      swap();
      if (tools.reduced) reveal(selected);
      return;
    }
    pan.fly(near(via.rect), 300);
    tools.later(280, () => {
      if (!closed && mine === moves) swap();
    });
  }

  function show(place: Place, animate: boolean): void {
    const level = api.depth();
    if (!built || !animate) {
      moves++;
      at = place.at;
      build(false);
      pan.set(fitted());
    } else if (place.at !== at) {
      travel(place);
      return;
    } else if (level !== depth) {
      moves++;
      build(true);
      pan.fly(fitted(), 500);
    }
    select(place.part);
    reveal(selected);
  }

  // ---- dragging -----------------------------------------------------------------------------------

  function grab(e: PointerEvent, id: string, ghost: boolean): void {
    if (held !== null) return;                 // one hand drags
    dragged = false;
    const c = cards.get(id);
    if (ghost || c === undefined || e.button !== 0 || within(e.target, c.element, (x) => x.hasAttribute("data-open"))) return;
    held = { id, pointer: e.pointerId, x: e.clientX, y: e.clientY, from: { x: c.rect.x, y: c.rect.y },
      now: { x: e.clientX, y: e.clientY }, moved: false };
  }

  /** The part you hold, under the pointer. */
  function carry(h: Held): void {
    const c = cards.get(h.id)!;
    const k = pan.cam.k || 1;
    c.rect = { ...c.rect, x: h.from.x + (h.now.x - h.x) / k, y: h.from.y + (h.now.y - h.y) / k };
    put(c);
    route(touching(h.id));
  }

  /** Held at the edge of the view, a part takes the map along: this is how the map grows. */
  function pull(): void {
    pulling = false;
    if (closed || held === null || !held.moved) return;
    const r = view.getBoundingClientRect();
    const area = pan.area();
    const push = (at: number, room: number): number =>
      (at < EDGE ? Math.min(1, (EDGE - at) / EDGE) : at > room - EDGE ? -Math.min(1, (at - room + EDGE) / EDGE) : 0) * SPEED;
    const dx = push(held.now.x - r.left - area.x, area.w);
    const dy = push(held.now.y - r.top - area.y, area.h);
    if (dx === 0 && dy === 0) return;
    const cam = pan.cam;
    pan.set({ ...cam, x: cam.x + dx, y: cam.y + dy });
    held.from = { x: held.from.x - dx / cam.k, y: held.from.y - dy / cam.k };
    carry(held);
    pulling = true;
    tools.frame(pull);
  }

  const touching = (id: string): Line[] => lines.filter((l) => l.link.a === id || l.link.b === id);

  view.addEventListener("pointermove", (e: PointerEvent) => {
    if (held === null || e.pointerId !== held.pointer) return;
    if (letGo(e)) return drop(e);
    const c = cards.get(held.id)!;
    if (!held.moved) {
      if (Math.hypot(e.clientX - held.x, e.clientY - held.y) < DRAG) return;
      held.moved = true;
      try {
        c.element.setPointerCapture(e.pointerId);
      } catch { /* the pointer is gone already */ }
      mark();
      api.hint();
    }
    held.now = { x: e.clientX, y: e.clientY };
    carry(held);
    if (!pulling) pull();
  });

  function drop(e: PointerEvent): void {
    if (held === null || e.pointerId !== held.pointer) return;
    const { id, moved } = held;
    held = null;
    if (moved) {
      dragged = true;
      const rect = cards.get(id)!.rect;
      tools.save(memory(), JSON.stringify({ ...remembered(), [id]: { x: rect.x, y: rect.y } }));
    }
    if (stale) build(false);
    else if (moved) route(lines);              // all of them: what you see now is what the next visit finds
    select(api.place().part);
  }
  view.addEventListener("pointerup", drop);
  view.addEventListener("pointercancel", drop);
  view.addEventListener("click", (e) => {      // a click on the wall closes the card
    const place = api.place();
    if ((place.part !== "" || place.link !== undefined) && !within(e.target, view, (x) => classed(x, "mp-card") || classed(x, "mp-arrow"))) api.go({ at: place.at, part: "" });
  });

  return {
    hint: HINT,
    show,
    home: () => {
      const place = api.place();
      if (place.at === "" && place.part === "") pan.fly(fitted(), 500);
      else api.go({ at: "", part: "" });
    },
    update: () => {
      if (held?.moved === true) {              // what you hold stays in your hand
        stale = true;
        return;
      }
      if (!built || (at !== "" && !api.model.has(at))) return;      // the stage shows another place next
      build(false);
      select(api.place().part);
    },
    close: () => {
      closed = true;
    },
  };
}

register("board", board);
register("calm", board);
