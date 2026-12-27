// The map's stage (v1's map.js, its second part): the title with where you are, the bar, the card, the depth slider, the dock of
// looks, keys, and the pointer camera the looks use. The browser comes in through `Tools`, so that tests bring
// their own. It never reloads: moving pushes the address, and Back follows it.
import { address } from "../address.js";
import { el, mount } from "../dom.js";
import { entire, glide, keep, letGo, zoomAt } from "./camera.js";
import { card, linkCard, placeLink } from "./card.js";
import { overMap, partForms, underMap } from "./edit.js";
import { DEFAULT_LOOK, LOOKS, lookNamed } from "./looks.js";
import { model as modelOf, placeUrl } from "./model.js";
import { plain } from "./plain.js";
const HINT = "Drag to move around, scroll to zoom, click a part to open it. Esc goes back.";
const DEPTH = "map-depth";
const BAR = 12; // the bar's place from the top of the stage
const PAD = 30; // free beside a map with edges, as `fit` leaves it
const SHEET = 396; // what the open card covers on a wide window
const same = (a, b) => a.at === b.at && a.part === b.part && a.link === b.link;
const known = (name) => (LOOKS.some(([look]) => look === name) ? name : DEFAULT_LOOK);
const queryOf = (url) => address(url)?.query ?? {};
/** What tells this map's address from another page's or tab's. */
function spot(url) {
    const a = address(url);
    return a === null ? "" : JSON.stringify([a.page, a.query["name"], a.query["key"], a.query["tab"]]);
}
/** Whether the node or one above it, below `top`, is what `is` looks for. */
function within(from, top, is) {
    for (let n = from; n !== null && n !== top; n = n.parentNode) {
        if (n.nodeType === 1 && is(n))
            return n;
    }
    return null;
}
/** A box for words; the depth slider is none, so Esc works right after it. */
const typing = (e) => (["INPUT", "TEXTAREA", "SELECT"].includes(e.tagName.toUpperCase()) && e.getAttribute("type") !== "range")
    || e.hasAttribute("contenteditable");
/** Drag, wheel and two fingers over `view`, moving `world` (v1's). A drag is never also a click. */
function pointerCamera(tools, view, world, limits, covered, top, hint, edge) {
    let cam = { x: 0, y: 0, k: 1 };
    let flight = 0; // the latest movement wins
    let alive = true;
    let moved = false;
    let last = { x: 0, y: 0 };
    let start = last;
    let pinch = 0;
    const points = new Map();
    const apply = (next) => {
        cam = next;
        world.style.setProperty("transform", `translate(${cam.x}px, ${cam.y}px) scale(${cam.k})`);
        for (const [name, value] of [["--x", `${cam.x}px`], ["--y", `${cam.y}px`], ["--k", `${cam.k}`]])
            view.style.setProperty(name, value);
    };
    /** What your hand asks for, held to the edges of the map. */
    const held = (next, from) => (edge === undefined ? next : keep(next, edge(), area(), PAD, from));
    /** Closer or further; no further than the whole map. */
    const closer = (point, factor) => {
        const min = edge === undefined ? limits.min : Math.min(1, cam.k, entire(edge(), area(), limits.max).k);
        return held(zoomAt(cam, point, factor, { min, max: limits.max }));
    };
    const set = (next) => {
        flight++;
        apply(next);
    };
    function area() {
        const { w, h } = tools.area();
        const side = covered() && w > 760 ? SHEET : 0;
        const low = covered() && w <= 760 ? h * 0.58 : 0;
        return { x: 0, y: top(), w: Math.max(0, w - side), h: Math.max(0, h - top() - 56 - low) };
    }
    function fly(to, ms) {
        const mine = ++flight;
        if (tools.reduced || !(ms > 0)) {
            apply(to);
            return;
        }
        const from = cam;
        const free = area();
        let began = null;
        const step = (now) => {
            if (!alive || mine !== flight)
                return;
            began ??= now;
            const u = Math.min(1, (now - began) / ms);
            apply(glide(from, to, free, u));
            if (u < 1)
                tools.frame(step);
        };
        tools.frame(step);
    }
    function zoom(factor) {
        const free = area();
        fly(closer({ x: free.x + free.w / 2, y: free.y + free.h / 2 }, factor), 260);
        hint();
    }
    const inView = (p) => {
        const r = view.getBoundingClientRect();
        return { x: p.x - r.left, y: p.y - r.top };
    };
    const apart = () => {
        const [a, b] = [...points.values()];
        return { far: Math.hypot(a.x - b.x, a.y - b.y), middle: { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 } };
    };
    view.addEventListener("pointerdown", (e) => {
        if (points.size === 0)
            moved = false;
        if (e.button !== 0 || within(e.target, view, (x) => x.hasAttribute("data-nopan")) !== null)
            return;
        points.set(e.pointerId, { x: e.clientX, y: e.clientY });
        if (points.size === 1)
            last = start = { x: e.clientX, y: e.clientY };
        if (points.size === 2)
            pinch = apart().far;
        flight++;
    });
    view.addEventListener("pointermove", (e) => {
        if (!points.has(e.pointerId))
            return;
        if (letGo(e))
            return up(e);
        points.set(e.pointerId, { x: e.clientX, y: e.clientY });
        if (points.size === 2) {
            const { far, middle } = apart();
            if (pinch > 0)
                set(closer(inView(middle), far / pinch));
            pinch = far;
            moved = true;
            return;
        }
        if (!moved) {
            if (Math.hypot(e.clientX - start.x, e.clientY - start.y) < 5)
                return;
            moved = true;
            try {
                view.setPointerCapture(e.pointerId);
            }
            catch { /* the pointer is gone already */ }
            view.setAttribute("class", "view panning");
            hint();
        }
        set(held({ x: cam.x + e.clientX - last.x, y: cam.y + e.clientY - last.y, k: cam.k }, cam));
        last = { x: e.clientX, y: e.clientY };
    });
    const up = (e) => {
        points.delete(e.pointerId);
        if (points.size < 2)
            pinch = 0;
        const left = [...points.values()][0];
        if (left !== undefined)
            last = start = left; // one finger of two lifted: the other goes on
        else
            view.setAttribute("class", "view");
    };
    view.addEventListener("pointerup", up);
    view.addEventListener("pointercancel", up);
    view.addEventListener("click", (e) => {
        if (moved && e.detail !== 0) { // detail 0: the keyboard, which never drags
            e.stopPropagation();
            e.preventDefault();
        }
        moved = false;
    }, true);
    view.addEventListener("dragstart", (e) => e.preventDefault()); // a link must not be carried off
    view.addEventListener("wheel", (e) => {
        e.preventDefault();
        set(closer(inView({ x: e.clientX, y: e.clientY }), Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.0016))));
        hint();
    }, { passive: false });
    return {
        pan: { get cam() { return cam; }, get moved() { return moved; }, area, set, fly, zoom },
        stop: () => {
            alive = false;
        },
    };
}
/** The frame the looks draw in, built once; only its parts are drawn again. */
function frame() {
    const zoom = (how, name, words, more = {}) => el("button", { type: "button", "data-zoom": how, "aria-label": name, ...more }, words);
    const corners = el("svg", { viewBox: "0 0 16 16", width: 14, height: 14, fill: "none", stroke: "currentColor", "stroke-width": 1.6,
        "stroke-linecap": "round", "aria-hidden": "true" }, el("path", { d: "M2 6V2h4M10 2h4v4M14 10v4h-4M6 14H2v-4" }));
    const half = el("svg", { viewBox: "0 0 16 16", width: 14, height: 14, fill: "none", stroke: "currentColor", "stroke-width": 1.6, "aria-hidden": "true" }, el("circle", { cx: 8, cy: 8, r: 6 }), el("path", { d: "M8 2a6 6 0 0 1 0 12z", fill: "currentColor" }));
    return [el("div", { key: "over", class: "mp-under over" }), el("section", { class: "mp-stage" }, el("div", { class: "bar" }, el("div", { class: "head" }, el("nav", { class: "where", "aria-label": "Where you are" }), el("p", { class: "about", dir: "auto" })), el("div", { class: "depth-slot" }), el("div", { class: "zoom" }, zoom("out", "Zoom out", "\u2212"), zoom("in", "Zoom in", "+"), el("button", { type: "button", "data-zoom": "home" }, "Whole map"), el("button", { type: "button", "data-zoom": "big", "aria-pressed": "false", "aria-label": "Fill the window", title: "Fill the window" }, corners), el("button", { type: "button", "data-zoom": "theme", "aria-label": "Day or night colours", title: "Day or night colours" }, half))), el("aside", { class: "panel", "aria-live": "polite" }), el("p", { class: "hint" }), el("div", { class: "dock", role: "group", "aria-label": "Look of the map" }), el("div", { class: "toast", role: "status" })),
        el("div", { key: "under", class: "mp-under" })];
}
export function openMap(host, first, tools) {
    const doc = tools.doc;
    mount(host, frame(), doc);
    const [over, stage, under] = [...host.childNodes];
    const [bar, panel, hintLine, dock] = [...stage.childNodes];
    const [head, slot] = [...bar.childNodes];
    const [where, about] = [...head.childNodes];
    const big = bar.childNodes[2].childNodes[3];
    let model = modelOf(first);
    let look = known(first.look);
    const home = spot(tools.here());
    let seen = tools.here(); // the address the stage last saw
    let place = model.place(queryOf(seen));
    let isBig = false;
    let hinted = false;
    let top = 56; // where the map begins, under the bar
    const remembered = tools.load(DEPTH) ?? "";
    let wanted = /^[1-9]\d*$/.test(remembered) ? Number(remembered) : 2;
    let shown = null;
    const depth = () => Math.min(model.levels, wanted);
    const broken = () => model.view.problems.length > 0;
    const open = () => (place.part !== "" && model.has(place.part)) || linked() !== undefined;
    const linked = () => (place.link === undefined ? undefined : model.link(place.link));
    function hint() {
        hinted = true;
        hintLine.setAttribute("class", "hint gone");
    }
    // ---- the parts around the look -----------------------------------------------------------------
    function classes() {
        const names = ["mp-stage", `look-${look}`, shown?.plain === true ? "plain" : "", open() ? "has-sheet" : "", isBig ? "big" : "", broken() ? "broken" : ""];
        stage.setAttribute("class", names.filter((n) => n !== "").join(" "));
        stage.setAttribute("aria-label", `The map of ${model.view.title}`);
    }
    /** The map's one title, which stays in its corner: the way back, then the name of what you look at and its line. */
    function drawWhere(here) {
        const name = (id) => (id === "" ? model.view.title : model.part(id).name);
        mount(where, [...["", ...model.path(place.at)].filter((id) => id !== place.at).map((id) => [
                placeLink(here, { at: id, part: "" }, { key: id, dir: "auto" }, name(id)), el("span", { key: `after ${id}`, class: "sep", "aria-hidden": "true" }, " / ")
            ]),
            el("h2", { key: "here", dir: "auto", "aria-current": "location" }, name(place.at))], doc);
        mount(about, place.at === "" ? model.view.subtitle : model.part(place.at).line, doc);
    }
    /** The title is as high as its words are, and the map stays under it. */
    function measure() {
        top = Math.max(56, BAR + tools.size(bar).h);
        stage.style.setProperty("--top", `${top}px`);
    }
    function drawSlider() {
        const levels = model.levels;
        mount(slot, levels < 2 ? null : el("div", { class: "depth" }, el("label", { for: "mp-depth", title: "How many levels each block opens" }, "Depth"), el("input", { type: "range", id: "mp-depth", min: 1, max: levels, step: 1, value: depth(), on: { input: slide } }), el("output", { for: "mp-depth" }, depth())), doc);
    }
    function drawDock() {
        mount(dock, [el("span", null, "Look"), LOOKS.map(([name, words]) => el("button", { key: name, type: "button", "data-look-pick": name,
                class: name === look ? "on" : null, "aria-pressed": name === look ? "true" : "false" }, words))], doc);
    }
    function draw() {
        const here = tools.here();
        classes();
        drawWhere(here);
        drawSlider();
        // The card's own box scrolls: another part gets another box, which starts at its top.
        const link = linked();
        mount(panel, link !== undefined ? el("div", { key: `${link.a}>${link.b}`, class: "mp-scroll", "data-hue": model.part(link.a).hue }, linkCard(model, link, place.at, here))
            : open() ? el("div", { key: place.part, class: "mp-scroll", "data-hue": model.part(place.part).hue }, card(model, place.part, here), model.view.editable ? partForms(model, place.part) : null) : [], doc);
        panel.setAttribute("class", open() ? "panel open" : "panel");
        mount(over, overMap(model), doc);
        mount(under, underMap(model, place), doc);
        measure();
    }
    // ---- the look ----------------------------------------------------------------------------------
    function drop() {
        const old = shown;
        shown = null;
        if (old === null)
            return;
        for (const stop of old.stops)
            stop();
        try {
            old.look.close();
        }
        catch { /* a look's own code */ }
        stage.removeChild(old.view);
    }
    /** A look in a view of its own, so that nothing the last one hung on it stays. */
    function start(make, isPlain) {
        const view = doc.createElement("div");
        view.setAttribute("class", "view");
        view.setAttribute("tabindex", "-1");
        const world = doc.createElement("div");
        world.setAttribute("class", "world");
        view.appendChild(world);
        stage.insertBefore(view, stage.firstChild);
        const stops = [];
        const api = {
            get model() { return model; },
            view, world, tools, camera: null, go, depth, hint,
            place: () => place,
            pan(limits, edge) {
                const made = pointerCamera(tools, view, world, limits, open, () => top, hint, edge);
                stops.push(made.stop);
                return made.pan;
            },
        };
        const none = { hint: "", show: () => undefined, home: () => undefined, update: () => undefined, close: () => undefined };
        shown = { look: none, api, view, plain: isPlain, stops }; // so that drop() takes the view away if make throws
        classes();
        shown.look = make(api);
        shown.look.show(place, false);
        mount(hintLine, shown.look.hint || HINT, doc);
        hintLine.setAttribute("class", hinted ? "hint gone" : "hint");
    }
    function usePlain() {
        drop();
        start(plain, true);
    }
    function use() {
        drop();
        const make = lookNamed(look);
        if (make === undefined) {
            usePlain();
            return;
        }
        try {
            start(make, false);
        }
        catch {
            usePlain();
        }
    }
    /** Ask the look for something; one that throws makes way for the plain one. */
    function ask(what) {
        if (shown === null)
            return;
        try {
            what(shown.look);
        }
        catch {
            if (!shown.plain)
                usePlain();
        }
    }
    const redraw = (animate) => {
        measure();
        ask((of) => of.show(place, animate));
    };
    // ---- moving ------------------------------------------------------------------------------------
    function move(next) {
        place = next;
        draw();
        redraw(true);
    }
    function go(next) {
        const to = model.place({ in: next.at, part: next.part, link: next.link });
        if (same(to, place))
            return;
        seen = placeUrl(tools.here(), to);
        tools.push(seen);
        move(to);
    }
    function slide(e) {
        wanted = Math.max(1, Math.min(model.levels, Number(e.target.value) || 1));
        tools.save(DEPTH, String(wanted));
        drawSlider();
        redraw(true);
    }
    function pick(name) {
        if (name === look || known(name) !== name)
            return;
        look = name;
        use();
        drawDock();
        void tools.act("map.look", "", { look: name });
    }
    function toggleBig() {
        isBig = !isBig;
        classes();
        const words = isBig ? "Back into the page" : "Fill the window";
        big.setAttribute("aria-pressed", isBig ? "true" : "false");
        big.setAttribute("title", words);
        tools.frame(() => redraw(false));
    }
    const zoomBy = (factor) => shown?.api.camera?.zoom(factor);
    function click(e) {
        const found = within(e.target, stage, (x) => ["data-in", "data-close", "data-look-pick", "data-zoom"].some((a) => x.hasAttribute(a)));
        if (found === null)
            return;
        const to = found.getAttribute("data-in");
        if (to !== null) {
            if (e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey)
                return; // a new tab is the browser's
            e.preventDefault();
            go({ at: to, part: found.getAttribute("data-part") ?? "" });
            return;
        }
        e.preventDefault();
        const picked = found.getAttribute("data-look-pick");
        const zoom = found.getAttribute("data-zoom");
        if (found.hasAttribute("data-close"))
            go({ at: place.at, part: "" });
        else if (picked !== null)
            pick(picked);
        else if (zoom === "home")
            ask((of) => of.home());
        else if (zoom === "big")
            toggleBig();
        else if (zoom === "theme")
            void tools.act("appearance", "", {});
        else
            zoomBy(zoom === "in" ? 1.35 : 1 / 1.35);
    }
    function key(e) {
        if (e.ctrlKey === true || e.metaKey === true || e.altKey === true || within(e.target, null, typing) !== null)
            return;
        if (e.key === "+" || e.key === "=")
            zoomBy(1.3);
        else if (e.key === "-")
            zoomBy(1 / 1.3);
        else if (e.key === "Escape") {
            if (place.part !== "" || place.link !== undefined)
                go({ at: place.at, part: "" });
            else if (place.at !== "")
                go({ at: model.part(place.at).parent, part: "" });
            else if (isBig)
                toggleBig();
            else
                return;
            e.preventDefault();
        }
    }
    function back() {
        const url = tools.here();
        if (spot(url) !== home)
            return; // Back leaves the map: the app sees to that
        seen = url;
        const to = model.place(queryOf(url));
        if (!same(to, place))
            move(to);
    }
    /** Where you are on a map that changed: a part that is gone closes, and leads to the nearest one around it. */
    function survive(old) {
        const above = place.at !== "" && old.has(place.at) ? [...old.path(place.at)].reverse() : [];
        const at = above.find((id) => model.has(id) && model.kids(id).length > 0) ?? "";
        return model.place({ in: at, part: place.part, link: place.link });
    }
    function update(view) {
        const old = model;
        const before = place;
        const unread = broken();
        model = modelOf(view);
        const url = tools.here();
        if (spot(url) === home && url !== seen) { // a link elsewhere on the page led to another place
            seen = url;
            place = model.place(queryOf(url));
        }
        else {
            place = survive(old);
        }
        draw();
        ask((of) => of.update(model));
        if (!same(before, place) || (unread && !broken()))
            redraw(!unread);
    }
    stage.addEventListener("click", (e) => click(e));
    const ends = [tools.onBack(back), tools.onKey(key), tools.onSize(() => redraw(false))];
    drawDock();
    draw();
    use();
    return {
        go,
        update,
        close() {
            for (const end of ends)
                end();
            drop();
        },
    };
}
