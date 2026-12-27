// The card of one part, as v1's sheet has it: where it sits, what it is, how far it's built, what's inside it,
// what it works with, the steps that build it and its code; then what the page adds.

import { el, type Child, type Tree } from "../dom.ts";
import { markdown } from "../markdown.ts";
import { moon } from "../parts.ts";
import type { MapExtra, MapExtraItem, MapPart, MapView } from "../views.ts";
import { placeUrl, type Link, type Model, type Place } from "./model.ts";

// A part no step builds: [it has code, it has none], by the kind of map.
const PROGRESS: Readonly<Record<MapView["kind"], readonly [string, string]>> = {
  build: ["Already in your code; this work doesn't change it", "No step builds it yet"],
  project: ["In your code", "Not in the code yet"],
  rough: ["In your code", "Not planned yet: the planning run names the steps that build it"],
};

/** A link to a place on the map. The stage follows it without a reload; with a held key it is the browser's. */
export function placeLink(here: string, place: Place, attrs: Readonly<Record<string, unknown>>, ...children: Child[]): Tree {
  return el("a", { ...attrs, href: placeUrl(here, place), "data-in": place.at, "data-part": place.part }, ...children);
}

function path(m: Model, p: MapPart, here: string): Tree {
  const links = [placeLink(here, { at: "", part: "" }, { dir: "auto", key: "top" }, m.view.title)];
  for (const id of m.path(p.parent)) links.push(placeLink(here, { at: id, part: "" }, { dir: "auto", key: id }, m.part(id).name));
  return el("div", { class: "path" }, links.map((link, n) => (n === 0 ? link : [" / ", link])));
}

function progress(m: Model, p: MapPart): Tree {
  const words: Child = p.total > 0
    ? [el("b", null, `${p.done} of ${p.total}`), ` step${p.total !== 1 ? "s" : ""} built`,
      p.children.length > 0 ? ", with the parts inside it" : ""]
    : PROGRESS[m.view.kind][p.code.length > 0 ? 0 : 1];
  return el("div", { class: "prog" }, moon(m.frac(p.id), 13), el("span", null, words));
}

function works(m: Model, p: MapPart, here: string): Child {
  const mine = m.view.connections.filter((c) => c.a === p.id || c.b === p.id);
  if (mine.length === 0) return null;
  return [el("h3", null, "Works with"), el("ul", { class: "links" }, mine.map((c) => {
    const other = m.part(c.a === p.id ? c.b : c.a);
    const way = c.both ? "with" : c.a === p.id ? "to" : "from";
    return el("li", null, placeLink(here, { at: other.parent, part: other.id }, { "data-hue": other.hue },
      el("span", { class: "dir" }, way), el("span", { dir: "auto" }, other.name),
      el("small", { dir: "auto" }, c.label), c.note === "" ? null : el("small", { class: "how", dir: "auto" }, c.note)));
  }))];
}

function steps(m: Model, p: MapPart): Child {
  if (p.steps.length === 0) return null;
  return [el("h3", null, "Built in these steps"), el("ul", { class: "steps" }, p.steps.map((s) => {
    const by = !s.own && m.has(s.part) ? m.part(s.part).name : "";        // a step of a part inside it: which one
    return el("li", { class: s.done ? "done" : null }, el("span", { class: "ck" }, s.done ? "\u2713" : ""),
      el("span", { class: "n" }, String(s.n).padStart(2, "0")),
      el("span", { dir: "auto" }, s.title, by !== "" ? [" ", el("em", null, `(${by})`)] : null,
        s.optional ? [" ", el("em", null, "optional")] : null));
  }))];
}

function extraItem(item: MapExtraItem): Tree {
  const button = item.button;
  return el("li", null, el("div", { class: "md" }, markdown(item.text)),
    item.note !== undefined && item.note !== "" ? el("p", { class: "note" }, item.note) : null,
    button === undefined ? null : el("button", { type: "button", class: "btn sm", act: button }, button.label));
}

function extra(more: MapExtra): Child {
  return [el("h3", null, more.title), more.text === "" ? null : el("div", { class: "md" }, markdown(more.text)),
    more.items === undefined ? null : el("ul", { class: "extra" }, more.items.map(extraItem))];
}

export function card(m: Model, id: string, here: string): Tree {
  const p = m.part(id);
  return el("div", { class: "mp-about", key: id, "data-hue": p.hue },
    el("button", { type: "button", class: "close", "data-close": true, "aria-label": "Close" }, "\u00d7"),
    path(m, p, here),
    el("h2", { dir: "auto" }, el("span", { class: "sw" }), p.name),
    p.line === "" ? null : el("p", { class: "line", dir: "auto" }, p.line),
    progress(m, p),
    p.note === "" ? null : el("div", { class: "keep", dir: "auto" }, el("small", null, "Keep in mind"), p.note),
    p.children.length === 0 ? null : [el("h3", null, "Inside it"), el("div", { class: "chips" }, p.children.map((c) =>
      placeLink(here, { at: id, part: c }, { dir: "auto", "data-hue": m.part(c).hue, key: c }, m.part(c).name)))],
    works(m, p, here),
    steps(m, p),
    p.code.length === 0 ? null : [el("h3", null, "Its code"), el("div", { class: "chips" }, p.code.map((c) => [el("code", null, c), " "]))],
    p.extra.map(extra));
}

/** The card of an arrow: how the two parts work together. One arrow can stand for several connections, of parts inside. */
export function linkCard(m: Model, link: Link, at: string, here: string): Tree {
  const name = (id: string): string => m.part(id).name;
  const end = (id: string): Tree => {
    const p = m.part(id);
    return el("li", null, placeLink(here, { at: p.parent, part: id }, { "data-hue": p.hue }, el("span", { dir: "auto" }, p.name),
      p.line === "" ? null : el("small", { dir: "auto" }, p.line)));
  };
  return el("div", { class: "mp-about", key: `${link.a}>${link.b}`, "data-hue": m.part(link.a).hue },
    el("button", { type: "button", class: "close", "data-close": true, "aria-label": "Close" }, "\u00d7"),
    el("div", { class: "path" }, `A connection in ${at === "" ? m.view.title : name(at)}`),
    el("h2", { dir: "auto" }, name(link.a), el("span", { class: "way" }, link.items.some((c) => c.both) ? " \u2194 " : " \u2192 "), name(link.b)),
    link.items.map((c) => [
      c.a === link.a && c.b === link.b ? null : el("h3", { dir: "auto" }, `${name(c.a)} ${c.both ? "\u2194" : "\u2192"} ${name(c.b)}`),
      c.label === "" ? null : el("p", { class: "line", dir: "auto" }, c.label),
      el("p", { class: c.note === "" ? "note" : "how", dir: "auto" }, c.note === "" ? "How it works isn't written down yet." : c.note)]),
    el("h3", null, "The two parts"), el("ul", { class: "links" }, end(link.a), end(link.b)));
}
