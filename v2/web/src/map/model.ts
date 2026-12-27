// The map as the page asks about it: what holds what, which lines are seen from where, how far a part is, and
// where you are in the address. v1's map.js (its first part) and board.js's `level`, as pure functions.

import type { MapConnection, MapPart, MapView } from "../views.ts";

/** Where you are: the part you are inside, and the part whose card is open ("" for none), or the connection's. */
export interface Place {
  readonly at: string;
  readonly part: string;
  readonly link?: string;                                       // "a>b", as its arrow is drawn; never beside a part
}

/** The connections from one part to another, as they are seen from where you are. */
export interface Link {
  readonly a: string;
  readonly b: string;
  readonly items: readonly MapConnection[];
}

/** One level of the map: its parts, the lines between them, the lines that leave it, and the parts they lead to. */
export interface Board {
  readonly nodes: readonly string[];
  readonly inner: readonly Link[];
  readonly outer: readonly Link[];
  readonly ghosts: readonly string[];
}

export interface Model {
  readonly view: MapView;
  readonly levels: number;                                      // how deep the parts go, 1 at least
  has(id: string): boolean;
  part(id: string): MapPart;                                    // throws on an id that isn't there
  kids(id: string): readonly string[];                          // "": the top parts
  path(id: string): readonly string[];                          // from the top down to id
  inside(id: string, around: string): boolean;                  // id is `around`, or inside it
  shown(at: string): ReadonlySet<string>;                       // the parts you see from inside `at`
  links(seen: ReadonlySet<string>): readonly Link[];            // a part not seen is stood for by the one that holds it
  frac(id: string): number | null;                              // for its moon; "": the whole map; null: nothing builds it
  count(id: string): string;                                    // "1 of 2", or "" for a part without steps
  opens(id: string, at: string, depth: number): boolean;        // its parts are shown when you are at `at`
  board(at: string): Board;
  link(key: string): Link | undefined;                          // the connections of the arrow "a>b", those of parts inside too
  place(query: Readonly<Record<string, string | undefined>>): Place;
}

export function model(view: MapView): Model {
  // A Map, not an object: a part may be called "constructor".
  const parts = new Map<string, MapPart>(view.parts.map((p) => [p.id, p]));

  const part = (id: string): MapPart => {
    const found = parts.get(id);
    if (found === undefined) throw new Error(`there is no part ${JSON.stringify(id)}`);
    return found;
  };
  const kids = (id: string): readonly string[] => (id === "" ? view.top : part(id).children);
  const path = (id: string): string[] => {
    const out: string[] = [];
    for (let at = id; at !== ""; at = part(at).parent) out.unshift(at);
    return out;
  };
  const inside = (id: string, around: string): boolean => around === "" || path(id).includes(around);

  function shown(at: string): Set<string> {
    const seen = new Set(view.top);
    for (const above of path(at)) for (const child of part(above).children) seen.add(child);
    return seen;
  }

  function links(seen: ReadonlySet<string>): Link[] {
    const lift = (id: string): string => {
      let at = id;
      while (at !== "" && !seen.has(at)) at = part(at).parent;
      return at;
    };
    const out = new Map<string, { a: string; b: string; items: MapConnection[] }>();
    for (const c of view.connections) {
      const a = lift(c.a);
      const b = lift(c.b);
      if (a === "" || b === "" || a === b || inside(a, b) || inside(b, a)) continue;
      const key = `${a}>${b}`;
      const link = out.get(key) ?? { a, b, items: [] };
      out.set(key, link);
      link.items.push(c);
    }
    return [...out.values()];
  }

  function frac(id: string): number | null {
    if (id === "") return view.whole.total > 0 ? view.whole.done / view.whole.total : 0;
    const p = part(id);
    return p.total > 0 ? p.done / p.total : p.code.length > 0 ? 1 : null;
  }

  function count(id: string): string {
    const { done, total } = id === "" ? view.whole : part(id);
    return id === "" || total > 0 ? `${done} of ${total}` : "";
  }

  /** It has parts, and lies fewer than `depth` levels below where you are. */
  function opens(id: string, at: string, depth: number): boolean {
    const on = new Set(path(at));
    const below = path(id).filter((above) => !on.has(above)).length;
    return part(id).children.length > 0 && below < depth;
  }

  function board(at: string): Board {
    const nodes = kids(at);
    const here = new Set(nodes);
    const above = new Set(["", ...path(at)]);
    const inner: Link[] = [];
    const outer: Link[] = [];
    const ghosts: string[] = [];
    for (const link of links(shown(at))) {
      const a = here.has(link.a);
      const b = here.has(link.b);
      if (a && b) inner.push(link);
      else if ((a && !above.has(link.b)) || (b && !above.has(link.a))) {
        outer.push(link);
        const other = a ? link.b : link.a;
        if (!ghosts.includes(other)) ghosts.push(other);
      }
    }
    return { nodes, inner, outer, ghosts };
  }

  const link = (key: string): Link | undefined => {
    const [a = "", b = ""] = key.split(">");
    if (!parts.has(a) || !parts.has(b) || inside(a, b) || inside(b, a)) return undefined;
    const items = view.connections.filter((c) => inside(c.a, a) && inside(c.b, b));
    return items.length > 0 ? { a, b, items } : undefined;
  };

  /** The place an address names, without what isn't there. You can only be inside a part that has parts. */
  function place(query: Readonly<Record<string, string | undefined>>): Place {
    const there = (id: string | undefined): string => (id !== undefined && parts.has(id) ? id : "");
    let at = there(query["in"]);
    if (at !== "" && part(at).children.length === 0) at = part(at).parent;
    const open = there(query["part"]);
    const key = query["link"] ?? "";
    return { at, part: open, ...(open === "" && key !== "" && link(key) !== undefined ? { link: key } : {}) };
  }

  const levels = 1 + view.parts.reduce((deepest, p) => Math.max(deepest, p.depth), 0);
  return { view, levels, has: (id) => parts.has(id), part, kids, path, inside, shown, links, frac, count, opens, board, link, place };
}

/** The address `here` with the place in it: the rest of it stays, and `in`, `part` and `link` come last. */
export function placeUrl(here: string, place: Place): string {
  const mark = here.indexOf("#");
  const whole = mark < 0 ? here : here.slice(0, mark);
  const start = whole.indexOf("?");
  const path = start < 0 ? whole : whole.slice(0, start);
  const query = (start < 0 ? "" : whole.slice(start + 1)).split("&").filter((piece) => {
    const name = new URLSearchParams(piece).keys().next().value;
    return piece !== "" && name !== "in" && name !== "part" && name !== "link";
  });
  if (place.at !== "") query.push("in=" + encodeURIComponent(place.at));
  if (place.part !== "") query.push("part=" + encodeURIComponent(place.part));
  if (place.link !== undefined) query.push("link=" + encodeURIComponent(place.link));
  return path + (query.length > 0 ? "?" + query.join("&") : "") + (mark < 0 ? "" : here.slice(mark));
}
