// Changing the map (v1's forms): under a part's card, change it, move it, remove it and connect it; under the map,
// a new part, the map as text and your draft. Each is a form the app sends by its `data-act`; step 70 takes them.

import { el, type Act, type Child, type Tree } from "../dom.ts";
import type { MapConnection, MapPart } from "../views.ts";
import type { Model, Place } from "./model.ts";

const SHOWN_PROBLEMS = 8;

/** The action with the map it is meant for: its target, and the hash of the text you see. */
function act(m: Model, action: string, fields: Readonly<Record<string, unknown>> = {}): Act {
  return { action: `map.${action}`, target: m.view.target, fields: { h: m.view.h, ...fields } };
}

/** A labelled box. The id is the form's own, so that no two on a page are alike. */
function field(id: string, label: string, box: (id: string) => Tree): Child {
  return [el("label", { for: id }, label), box(id)];
}

const textBox = (name: string, value: string, more: Readonly<Record<string, unknown>> = {}) => (id: string): Tree =>
  el("input", { type: "text", id, name, value, dir: "auto", maxlength: 200, ...more });

function button(words: string, more: Readonly<Record<string, unknown>> = {}): Tree {
  return el("button", { type: "submit", class: "btn", ...more }, words);
}

function form(key: string, to: Act, ...children: Child[]): Tree {
  return el("form", { key, act: to }, ...children);
}

/** A choice of parts, in the map's order, each as far in as it lies; `skip` are left out. */
function choices(m: Model, skip: ReadonlySet<string>, selected: string, top: string): Tree[] {
  const options = top === "" ? [] : [el("option", { value: "", selected: selected === "" }, top)];
  for (const p of m.view.parts) {
    if (skip.has(p.id)) continue;
    options.push(el("option", { key: p.id, value: p.id, selected: selected === p.id }, "\u00a0\u00a0".repeat(p.depth), p.name));
  }
  return options;
}

const inner = (m: Model, p: MapPart): string[] => m.view.parts.filter((q) => m.inside(q.id, p.id)).map((q) => q.id);

function connection(m: Model, p: MapPart, c: MapConnection, k: number): Tree {
  const key = `${p.id}:${c.a}:${c.b}:${k}`;
  const way = c.both ? "\u2194" : "\u2192";
  return el("div", { key, class: "mp-line" },
    el("p", { dir: "auto" }, `${m.part(c.a).name} ${way} ${m.part(c.b).name}`),
    form(`change:${key}`, act(m, "edit_connection", { k }),
      el("input", { type: "text", name: "label", value: c.label, dir: "auto", maxlength: 80, "aria-label": "What the line says" }),
      el("input", { type: "text", name: "note", value: c.note, dir: "auto", maxlength: 400, "aria-label": "Note", placeholder: "Note" }),
      el("label", { class: "check" }, el("input", { type: "checkbox", name: "both", checked: c.both }), "Both ways"),
      el("div", { class: "buttons" }, button("Change it"))),
    form(`drop:${key}`, act(m, "disconnect", { k }), el("div", { class: "buttons" }, button("Remove it", { class: "btn warn" }))));
}

/** Under a part's card. */
export function partForms(m: Model, id: string): Tree {
  const p = m.part(id);
  const own = inner(m, p);
  const held = own.length - 1;
  const others = choices(m, new Set([id]), "", "");
  const uid = `mp-${id}`;
  return el("div", { key: `forms:${id}`, class: "mp-forms" },
    el("details", null, el("summary", null, "Change this part"),
      form(`edit:${id}`, act(m, "edit", { part: id }),
        field(`${uid}-name`, "Name", textBox("name", p.name, { maxlength: 80 })),
        field(`${uid}-line`, "One line", textBox("line", p.line)),
        field(`${uid}-note`, "Note", (at) => el("textarea", { id: at, name: "note", rows: 2, value: p.note, dir: "auto", maxlength: 400 })),
        el("div", { class: "buttons" }, button("Change it"))),
      form(`move:${id}`, act(m, "move", { part: id }),
        field(`${uid}-inside`, "Put it inside", (at) => el("select", { id: at, name: "inside", value: p.parent },
          choices(m, new Set(own), p.parent, "Nothing: at the top"))),
        el("div", { class: "buttons" }, button("Move it"))),
      form(`remove:${id}`, act(m, "remove", { part: id }), el("div", { class: "buttons" },
        button("Remove it" + (held > 0 ? `, with the ${held} part${held !== 1 ? "s" : ""} inside it` : ""), { class: "btn warn" })))),
    el("details", null, el("summary", null, "Connections"),
      m.view.connections.map((c, k) => (c.a === id || c.b === id ? connection(m, p, c, k) : null)),
      others.length === 0 ? null : form(`connect:${id}`, act(m, "connect", { part: id }),
        field(`${uid}-to`, "Connect it to", (at) => el("select", { id: at, name: "b" }, others)),
        field(`${uid}-label`, "What the line says", textBox("label", "", { maxlength: 80 })),
        field(`${uid}-cnote`, "Note (optional)", textBox("note", "", { maxlength: 400 })),
        el("label", { class: "check" }, el("input", { type: "checkbox", name: "both" }), "Both ways"),
        el("div", { class: "buttons" }, button("Connect")))));
}

function draft(m: Model): Child {
  const d = m.view.draft;
  if (d === null) return null;
  const readable = m.view.problems.length === 0;              // a map that can't be read can't be saved
  return el("div", { key: "draft", class: "card draft" },
    el("h2", null, "Your changes, not saved yet"),
    d.changes.length === 0 ? null : el("ul", null, d.changes.map((words) => el("li", { dir: "auto" }, words))),
    el("p", { class: "small" }, readable ? d.after : "They can't be saved while the map can't be read: put its text right below, or discard them."),
    d.busy ? el("p", { class: "banner" }, "A run is working on it right now. Save once it has finished; your changes stay here meanwhile.") : null,
    el("div", { class: "buttons" },
      readable ? form("save", act(m, "save"), button("Save: Claude answers it", { class: "btn ok", disabled: d.busy })) : null,
      form("discard", act(m, "discard"), button("Discard my changes", { class: "btn warn" }))));
}

function problems(m: Model): Child {
  const all = m.view.problems;
  if (all.length === 0) return null;
  return el("div", { key: "problems", class: "card mp-problems" },
    el("h2", null, "This map can't be read"),
    el("ul", null, all.slice(0, SHOWN_PROBLEMS).map((words) => el("li", { dir: "auto" }, words))),
    all.length > SHOWN_PROBLEMS ? el("p", { class: "small" }, `and ${all.length - SHOWN_PROBLEMS} more`) : null,
    m.view.editable ? null : el("pre", null, m.view.text));
}

function asText(m: Model): Child {
  if (!m.view.editable) return null;
  const body = [
    el("p", { class: "small" }, "Each part is ", el("code", null, "- id: Name | one line"), ", two spaces deeper inside the part that holds it. ",
      "Keep the ids: they tie the steps to their parts. A new part needs a new id."),
    form("text", act(m, "text"),
      el("textarea", { name: "text", rows: 24, spellcheck: "false", "aria-label": "The map as text", value: m.view.text }),
      el("div", { class: "buttons" }, button("Keep as my draft"))),
  ];
  // A map that can't be read is put right here, so its text is open.
  if (m.view.problems.length > 0) return el("div", { key: "text", class: "card" }, el("h2", null, "The map as text"), body);
  return el("details", { key: "text-closed", class: "card" }, el("summary", null, "The map as text"), body);
}

function adding(m: Model, place: Place): Child {
  if (!m.view.editable || m.view.problems.length > 0) return null;
  const at = place.at;
  return el("details", { key: `add:${at}`, class: "card" },
    el("summary", null, "+ Part", at === "" ? "" : ` inside ${m.part(at).name}`),
    form(`add:${at}`, act(m, "add", { inside: at }),
      field("mp-new-name", "Name", textBox("name", "", { maxlength: 80, required: true })),
      field("mp-new-line", "One line: what it is", textBox("line", "")),
      el("div", { class: "buttons" }, button("Add it"))));
}

function loose(m: Model): Child {
  const steps = m.view.loose;
  if (steps.length === 0) return null;
  return el("div", { key: "loose", class: "card mp-loose" },
    el("h2", null, `For the whole work \u00b7 ${steps.filter((s) => s.done).length} of ${steps.length} built`),
    el("ul", null, steps.map((s) => el("li", { dir: "auto" }, s.done ? "\u2713 " : "", `${String(s.n).padStart(2, "0")} ${s.title}`,
      s.optional ? [" ", el("em", null, "optional")] : null))));
}

/** Over the map, so that you see it: what you changed and didn't save. */
export function overMap(m: Model): Child {
  return m.view.editable ? draft(m) : null;
}

/** Everything under the map. */
export function underMap(m: Model, place: Place): Child {
  return [problems(m), adding(m, place), asText(m), loose(m)];
}
