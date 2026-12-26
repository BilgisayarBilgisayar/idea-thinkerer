// The plain look: every part in a nested list with its moon, line and link. It stands in for a look that isn't
// there or breaks, so it asks the browser for nothing but the small page's few parts.

import { el, mount, type Tree } from "../dom.ts";
import { moon } from "../parts.ts";
import { placeLink } from "./card.ts";
import type { Look, LookApi } from "./looks.ts";
import type { Model, Place } from "./model.ts";

function item(m: Model, id: string, open: Place, here: string): Tree {
  const p = m.part(id);
  return el("li", { key: id },
    el("div", { class: "mp-entry", "data-hue": p.hue },
      moon(m.frac(id), 9),
      placeLink(here, { at: p.parent, part: id }, { dir: "auto", "aria-current": open.part === id || open.at === id ? "true" : null }, p.name),
      p.total > 0 ? el("span", { class: "mp-count" }, `${m.count(id)} step${p.total !== 1 ? "s" : ""}`) : null,
      p.line === "" ? null : el("p", { dir: "auto" }, p.line)),
    p.children.length === 0 ? null : el("ul", null, p.children.map((c) => item(m, c, open, here))));
}

export function plain(api: LookApi): Look {
  const draw = (): void => {
    const m = api.model;
    mount(api.world, el("div", { class: "mp-plain" },
      el("h2", { dir: "auto" }, m.view.title),
      m.view.subtitle === "" ? null : el("p", { class: "mp-sub", dir: "auto" }, m.view.subtitle),
      el("ul", null, m.kids("").map((id) => item(m, id, api.place(), api.tools.here())))), api.tools.doc);
  };
  return {
    hint: "Open a part to read about it. Esc goes back.",
    show: draw,
    home: () => api.go({ at: "", part: "" }),
    update: draw,
    close: () => undefined,
  };
}
