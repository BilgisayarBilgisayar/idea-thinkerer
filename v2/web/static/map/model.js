// The map as the page asks about it: what holds what, which lines are seen from where, how far a part is, and
// where you are in the address. v1's map.js (its first part) and board.js's `level`, as pure functions.
export function model(view) {
    // A Map, not an object: a part may be called "constructor".
    const parts = new Map(view.parts.map((p) => [p.id, p]));
    const part = (id) => {
        const found = parts.get(id);
        if (found === undefined)
            throw new Error(`there is no part ${JSON.stringify(id)}`);
        return found;
    };
    const kids = (id) => (id === "" ? view.top : part(id).children);
    const path = (id) => {
        const out = [];
        for (let at = id; at !== ""; at = part(at).parent)
            out.unshift(at);
        return out;
    };
    const inside = (id, around) => around === "" || path(id).includes(around);
    function shown(at) {
        const seen = new Set(view.top);
        for (const above of path(at))
            for (const child of part(above).children)
                seen.add(child);
        return seen;
    }
    function links(seen) {
        const lift = (id) => {
            let at = id;
            while (at !== "" && !seen.has(at))
                at = part(at).parent;
            return at;
        };
        const out = new Map();
        for (const c of view.connections) {
            const a = lift(c.a);
            const b = lift(c.b);
            if (a === "" || b === "" || a === b || inside(a, b) || inside(b, a))
                continue;
            const key = `${a}>${b}`;
            const link = out.get(key) ?? { a, b, items: [] };
            out.set(key, link);
            link.items.push(c);
        }
        return [...out.values()];
    }
    function frac(id) {
        if (id === "")
            return view.whole.total > 0 ? view.whole.done / view.whole.total : 0;
        const p = part(id);
        return p.total > 0 ? p.done / p.total : p.code.length > 0 ? 1 : null;
    }
    function count(id) {
        const { done, total } = id === "" ? view.whole : part(id);
        return id === "" || total > 0 ? `${done} of ${total}` : "";
    }
    /** It has parts, and lies fewer than `depth` levels below where you are. */
    function opens(id, at, depth) {
        const on = new Set(path(at));
        const below = path(id).filter((above) => !on.has(above)).length;
        return part(id).children.length > 0 && below < depth;
    }
    function board(at) {
        const nodes = kids(at);
        const here = new Set(nodes);
        const above = new Set(["", ...path(at)]);
        const inner = [];
        const outer = [];
        const ghosts = [];
        for (const link of links(shown(at))) {
            const a = here.has(link.a);
            const b = here.has(link.b);
            if (a && b)
                inner.push(link);
            else if ((a && !above.has(link.b)) || (b && !above.has(link.a))) {
                outer.push(link);
                const other = a ? link.b : link.a;
                if (!ghosts.includes(other))
                    ghosts.push(other);
            }
        }
        return { nodes, inner, outer, ghosts };
    }
    const link = (key) => {
        const [a = "", b = ""] = key.split(">");
        if (!parts.has(a) || !parts.has(b) || inside(a, b) || inside(b, a))
            return undefined;
        const items = view.connections.filter((c) => inside(c.a, a) && inside(c.b, b));
        return items.length > 0 ? { a, b, items } : undefined;
    };
    /** The place an address names, without what isn't there. You can only be inside a part that has parts. */
    function place(query) {
        const there = (id) => (id !== undefined && parts.has(id) ? id : "");
        let at = there(query["in"]);
        if (at !== "" && part(at).children.length === 0)
            at = part(at).parent;
        const open = there(query["part"]);
        const key = query["link"] ?? "";
        return { at, part: open, ...(open === "" && key !== "" && link(key) !== undefined ? { link: key } : {}) };
    }
    const levels = 1 + view.parts.reduce((deepest, p) => Math.max(deepest, p.depth), 0);
    return { view, levels, has: (id) => parts.has(id), part, kids, path, inside, shown, links, frac, count, opens, board, link, place };
}
/** The address `here` with the place in it: the rest of it stays, and `in`, `part` and `link` come last. */
export function placeUrl(here, place) {
    const mark = here.indexOf("#");
    const whole = mark < 0 ? here : here.slice(0, mark);
    const start = whole.indexOf("?");
    const path = start < 0 ? whole : whole.slice(0, start);
    const query = (start < 0 ? "" : whole.slice(start + 1)).split("&").filter((piece) => {
        const name = new URLSearchParams(piece).keys().next().value;
        return piece !== "" && name !== "in" && name !== "part" && name !== "link";
    });
    if (place.at !== "")
        query.push("in=" + encodeURIComponent(place.at));
    if (place.part !== "")
        query.push("part=" + encodeURIComponent(place.part));
    if (place.link !== undefined)
        query.push("link=" + encodeURIComponent(place.link));
    return path + (query.length > 0 ? "?" + query.join("&") : "") + (mark < 0 ? "" : here.slice(mark));
}
