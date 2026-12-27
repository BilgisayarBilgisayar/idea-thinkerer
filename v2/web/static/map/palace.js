// Mind palace (S2 brief, step 78, rule 12): the whole map on one dark wall, every part at once. Parts are index cards
// pinned up, the parts inside a part hang around it on pencil lines, and what works with what is red string from pin
// to pin. Click a card: a lamp falls on it, the cards it's tied to pull in close and the rest fade into the dark, and
// its case notes are written out beside it. Grab a card and the web follows. v1's palace.js, its looks and movement
// unchanged; it may use the browser's whole DOM.
import { el, mount } from "../dom.js";
import { entire, fit, letGo, toWorld } from "./camera.js";
import { hash } from "./layout.js";
import { register } from "./looks.js";
const WIDTH = [248, 200, 176]; // a card's width by how deep it sits
const REP = 140000;
const G = 0.0035;
const PRE = 900; // steps of the physics before the wall is first shown
const LIMITS = { min: 0.2, max: 2 };
const SVG = "http://www.w3.org/2000/svg";
export function palace(api) {
    const tools = api.tools;
    const doc = tools.doc;
    const view = api.view;
    const world = api.world;
    const pan = api.pan(LIMITS, () => bounds(notes.keys(), new Map()));
    api.camera = { zoom: (factor) => pan.zoom(factor) };
    const cards = new Map();
    const notes = new Map();
    let threads = [];
    let ties = [];
    let spot = null;
    let svg = null;
    let cur = { at: "", part: "" };
    let built = false;
    let live = false;
    let closed = false;
    let drag = null;
    let dragged = false;
    let tween = 0; // the latest glide wins
    let hover = "";
    let squash = 1.8;
    const note = (id) => notes.get(id);
    const part = (id) => api.model.part(id);
    const opens = (id) => api.model.opens(id, cur.at, api.depth());
    // ---- the cards ------------------------------------------------------------------------------------
    /** Each card hangs a little crooked, always the same way. */
    const tilt = (id) => ((hash(id) % 1000) / 1000) * 5 - 2.5;
    /** Steps as pencil tallies: built ones inked, the rest faint. */
    function tally(done, total) {
        const strokes = [];
        let x = 3;
        for (let g = 0; g * 5 < total; g++) {
            const n = Math.min(5, total - g * 5);
            for (let i = 0; i < Math.min(n, 4); i++)
                strokes.push(el("path", { d: `M${x + i * 6} 3l-.7 13`, class: g * 5 + i < done ? "on" : "off" }));
            if (n === 5)
                strokes.push(el("path", { d: `M${x - 3} 14L${x + 21} 4`, class: g * 5 + 4 < done ? "on" : "off" }));
            x += Math.min(n, 4) * 6 + 10;
        }
        return el("svg", { class: "tally", viewBox: `0 0 ${x} 18`, width: x, height: 18, "aria-hidden": "true" }, strokes);
    }
    function make(id) {
        const p = part(id);
        const card = doc.createElement("div");
        card.setAttribute("data-id", id);
        card.setAttribute("data-hue", p.own);
        card.setAttribute("data-nopan", "");
        card.setAttribute("tabindex", "0");
        card.setAttribute("role", "button");
        card.style.setProperty("width", `${WIDTH[Math.min(p.depth, 2)]}px`);
        card.style.setProperty("--tilt", `${tilt(id).toFixed(2)}deg`);
        return card;
    }
    /** What a card says; its parts still in the drawer make a pile behind it. */
    function fill(id) {
        const p = part(id);
        const card = cards.get(id);
        const hidden = opens(id) ? 0 : p.children.length;
        const foot = p.total > 0
            ? [tally(p.done, p.total), el("span", { class: "hand" }, `${p.done} of ${p.total} built`),
                p.done === p.total ? el("span", { class: "stamp" }, "Built") : null]
            : p.code.length > 0 ? el("span", { class: "stamp" }, "In your code") : el("span", { class: "hand faint" }, "not started");
        const kept = ["sel", "near", "far", "lift"].filter((c) => card.classList.contains(c));
        card.setAttribute("class", ["mcard", `d${Math.min(p.depth, 2)}`, hidden > 0 ? "pile" : "", ...kept].filter((c) => c !== "").join(" "));
        card.setAttribute("aria-label", p.line === "" ? p.name : `${p.name}: ${p.line}`);
        mount(card, [el("i", { class: "tape" }), el("i", { class: "pin" }), el("h3", { dir: "auto" }, p.name),
            p.line === "" ? null : el("p", { dir: "auto" }, p.line), el("div", { class: "cfoot" }, foot),
            hidden > 0 ? el("span", { class: "hand inside" }, `${hidden} more card${hidden === 1 ? "" : "s"} under it`) : null], doc);
        note(id).h = card.offsetHeight;
    }
    // ---- the web: a small physics of pushing cards, pencil ties and string -----------------------------
    /** A first guess: top parts round the middle, the rest round their part. */
    function seed() {
        const sy = 1 / Math.sqrt(squash);
        const top = api.model.view.top;
        const set = (id, x, y, a) => {
            const n = note(id);
            n.x = x;
            n.y = y;
            const kids = part(id).children.filter((c) => notes.has(c));
            kids.forEach((c, j) => {
                const b = a + (j - (kids.length - 1) / 2) * 0.7;
                set(c, x + Math.cos(b) * 300, y + Math.sin(b) * 240, b);
            });
        };
        top.forEach((id, i) => {
            const a = -Math.PI / 2 + (i * 2 * Math.PI) / top.length;
            set(id, Math.cos(a) * 560, Math.sin(a) * 560 * sy, a);
        });
    }
    /** The cards a card is tied to: its part, its strings, and the cards under it. */
    function near(id) {
        const s = new Set([id]);
        const p = part(id);
        if (p.parent !== "" && notes.has(p.parent))
            s.add(p.parent);
        for (const t of threads) {
            if (t.a === id)
                s.add(t.b);
            if (t.b === id)
                s.add(t.a);
        }
        for (const q of notes.keys())
            if (api.model.inside(q, id))
                s.add(q);
        return s;
    }
    function tick(focus) {
        const all = [...notes];
        const close = focus !== "" ? near(focus) : null;
        for (const [, n] of all) {
            n.fx = -n.x * G;
            n.fy = -n.y * G * squash;
        }
        for (let a = 0; a < all.length; a++) {
            for (let b = a + 1; b < all.length; b++) {
                const p = all[a][1];
                const q = all[b][1];
                const dx = q.x - p.x;
                const dy = q.y - p.y;
                const d = Math.hypot(dx, dy) || 0.1;
                const ux = dx / d;
                const uy = dy / d;
                let force = REP / (d * d);
                const ox = (p.w + q.w) / 2 + 34 - Math.abs(dx);
                const oy = (p.h + q.h) / 2 + 30 - Math.abs(dy);
                if (ox > 0 && oy > 0)
                    force += Math.min(ox, oy) * 1.1;
                p.fx -= ux * force;
                p.fy -= uy * force;
                q.fx += ux * force;
                q.fy += uy * force;
            }
        }
        const spring = (a, b, rest, k) => {
            const p = note(a);
            const q = note(b);
            const dx = q.x - p.x;
            const dy = q.y - p.y;
            const d = Math.hypot(dx, dy) || 0.1;
            const force = (d - rest) * k;
            const ux = dx / d;
            const uy = dy / d;
            p.fx += ux * force;
            p.fy += uy * force;
            q.fx -= ux * force;
            q.fy -= uy * force;
        };
        for (const t of ties)
            spring(t.a, t.b, (note(t.a).w + note(t.b).w) / 2 + 70, 0.045);
        for (const t of threads) {
            const hot = focus !== "" && (t.a === focus || t.b === focus);
            spring(t.a, t.b, hot ? 400 : 380, hot ? 0.025 : 0.006);
        }
        if (close !== null) { // the web pulls in round the thought you picked; the rest steps back
            const f = note(focus);
            for (const [id, n] of all) {
                if (close.has(id))
                    continue;
                const dx = n.x - f.x;
                const dy = n.y - f.y;
                const d = Math.hypot(dx, dy) || 0.1;
                if (d < 620) {
                    n.fx += (dx / d) * (620 - d) * 0.02;
                    n.fy += (dy / d) * (620 - d) * 0.02;
                }
            }
        }
        let energy = 0;
        for (const [, n] of all) {
            if (n.held) {
                n.vx = n.vy = 0;
                continue;
            }
            n.vx = Math.max(-40, Math.min(40, (n.vx + n.fx) * 0.78));
            n.vy = Math.max(-40, Math.min(40, (n.vy + n.fy) * 0.78));
            n.x += n.vx;
            n.y += n.vy;
            energy += Math.abs(n.vx) + Math.abs(n.vy);
        }
        return energy;
    }
    /** Where the cards come to rest, worked out ahead. */
    function settle(focus, steps) {
        for (let k = 0; k < steps; k++)
            tick(focus);
        for (const n of notes.values())
            n.vx = n.vy = 0;
    }
    // ---- drawing --------------------------------------------------------------------------------------
    function shape(tag, cls) {
        const made = doc.createElementNS(SVG, tag);
        made.setAttribute("class", cls);
        return made;
    }
    /** A fresh wall. */
    function build() {
        const area = pan.area();
        const aspect = area.w / Math.max(1, area.h);
        squash = Math.max(0.45, Math.min(4, aspect * aspect)); // the web takes the screen's shape: wide here, tall on a phone
        world.textContent = "";
        spot = doc.createElement("div");
        spot.setAttribute("class", "spot");
        world.appendChild(spot);
        svg = shape("svg", "web");
        world.appendChild(svg);
        notes.clear();
        cards.clear();
        threads = [];
        ties = [];
        sync();
        seed();
        settle("", PRE);
        built = true;
    }
    /** The cards on the wall: what the slider and where you are let you see. */
    function sync() {
        const m = api.model;
        const want = m.view.parts.filter((p) => p.parent === "" || opens(p.parent)).map((p) => p.id);
        const wanted = new Set(want);
        let other = false;
        for (const [id, card] of cards) {
            if (wanted.has(id))
                continue;
            world.removeChild(card);
            cards.delete(id);
            notes.delete(id);
            other = true;
        }
        want.forEach((id, k) => {
            if (cards.has(id))
                return;
            const card = make(id);
            const above = notes.get(part(id).parent);
            world.appendChild(card);
            cards.set(id, card);
            card.setAttribute("class", `mcard d${Math.min(part(id).depth, 2)}`);
            const a = k * 2.4; // a new card comes out from under the card that held it
            notes.set(id, { x: above ? above.x + Math.cos(a) * 40 : 0, y: above ? above.y + Math.sin(a) * 30 : 0,
                vx: 0, vy: 0, fx: 0, fy: 0, w: card.offsetWidth, h: 0, held: false });
            other = true;
        });
        for (const id of want)
            fill(id);
        const wall = svg;
        wall.textContent = "";
        for (const t of threads)
            world.removeChild(t.tag);
        ties = want.filter((id) => notes.has(part(id).parent)).map((id) => {
            const tie = { a: part(id).parent, b: id, path: shape("path", "tie") };
            wall.appendChild(tie.path);
            return tie;
        });
        threads = m.links(wanted).map((link) => {
            const label = link.items.map((c) => c.label).filter((w) => w !== "").join("; ");
            const group = shape("g", "thread");
            const t = { a: link.a, b: link.b, group, shade: shape("path", "shade"), yarn: shape("path", "yarn"), hit: shape("path", "hit"),
                tick: shape("path", "dir"), tag: doc.createElement("div"), over: false };
            for (const e of [t.shade, t.yarn, t.tick, t.hit])
                group.appendChild(e);
            wall.appendChild(group); // strings are added after the ties, so they lie over them
            t.tag.setAttribute("class", "tag");
            t.tag.setAttribute("dir", "auto");
            t.tag.textContent = label.length > 30 ? label.slice(0, 28).replace(/\s+\S*$/, "") + "\u2026" : label;
            t.tag.setAttribute("title", label);
            t.tag.hidden = label === "";
            world.appendChild(t.tag);
            group.addEventListener("click", () => {
                if (!dragged)
                    api.go({ at: cur.at, part: "", link: `${t.a}>${t.b}` });
            });
            group.addEventListener("mouseenter", () => {
                t.over = true;
                mark();
            });
            group.addEventListener("mouseleave", () => {
                t.over = false;
                mark();
            });
            return t;
        });
        return other;
    }
    const pin = (id) => {
        const n = note(id);
        return { x: n.x, y: n.y - n.h / 2 + 7 };
    };
    /** A spot along the string where its tag covers the least of any card. */
    function free(t, p0, c, p1) {
        const w = (t.tag.classList.contains("on") ? t.tag.offsetWidth : (t.tag.textContent ?? "").length * 8) / 2 + 6;
        const h = 16;
        const seen = [...notes].filter(([id]) => !cards.get(id).classList.contains("far"));
        let best = p0;
        let least = Infinity;
        for (const u of [0.5, 0.4, 0.6, 0.3, 0.7, 0.2, 0.8, 0.1, 0.9]) {
            const x = (1 - u) * (1 - u) * p0.x + 2 * (1 - u) * u * c.x + u * u * p1.x;
            const y = (1 - u) * (1 - u) * p0.y + 2 * (1 - u) * u * c.y + u * u * p1.y;
            let cover = 0;
            for (const [, n] of seen)
                cover += Math.max(0, w + n.w / 2 - Math.abs(x - n.x)) * Math.max(0, h + n.h / 2 - Math.abs(y - n.y));
            if (cover < least) {
                least = cover;
                best = { x, y };
            }
            if (cover === 0)
                break;
        }
        return best;
    }
    function focus() {
        let f = cur.part || cur.at;
        while (f !== "" && !notes.has(f))
            f = api.model.has(f) ? part(f).parent : "";
        return f;
    }
    const place = (element, x, y) => {
        element.style.setProperty("left", `${x}px`);
        element.style.setProperty("top", `${y}px`);
    };
    function draw() {
        for (const [id, n] of notes)
            place(cards.get(id), n.x - n.w / 2, n.y - n.h / 2);
        for (const t of ties) {
            const a = note(t.a);
            const b = note(t.b);
            t.path.setAttribute("d", `M${a.x} ${a.y}L${b.x} ${b.y}`);
        }
        for (const t of threads) {
            const p0 = pin(t.a);
            const p1 = pin(t.b);
            const dx = p1.x - p0.x;
            const dy = p1.y - p0.y;
            const long = Math.hypot(dx, dy) || 1;
            const sag = Math.min(70, long * 0.12); // string hangs a little between its pins
            const c = { x: (p0.x + p1.x) / 2, y: (p0.y + p1.y) / 2 + sag };
            const d = `M${p0.x} ${p0.y}Q${c.x} ${c.y} ${p1.x} ${p1.y}`;
            t.yarn.setAttribute("d", d);
            t.hit.setAttribute("d", d);
            t.shade.setAttribute("d", `M${p0.x + 2} ${p0.y + 5}Q${c.x + 2} ${c.y + 7} ${p1.x + 2} ${p1.y + 5}`);
            const u = 0.62; // which way it runs
            const mx = (1 - u) * (1 - u) * p0.x + 2 * (1 - u) * u * c.x + u * u * p1.x;
            const my = (1 - u) * (1 - u) * p0.y + 2 * (1 - u) * u * c.y + u * u * p1.y;
            const tx = 2 * (1 - u) * (c.x - p0.x) + 2 * u * (p1.x - c.x);
            const ty = 2 * (1 - u) * (c.y - p0.y) + 2 * u * (p1.y - c.y);
            const tn = Math.hypot(tx, ty) || 1;
            const hx = tx / tn;
            const hy = ty / tn;
            const s = 7;
            t.tick.setAttribute("d", `M${mx - hx * s - hy * s * 0.6} ${my - hy * s + hx * s * 0.6}L${mx} ${my}`
                + `L${mx - hx * s + hy * s * 0.6} ${my - hy * s - hx * s * 0.6}`);
            const at = free(t, p0, c, p1);
            let angle = (Math.atan2(dy, dx) * 180) / Math.PI;
            if (angle > 90)
                angle -= 180;
            else if (angle < -90)
                angle += 180;
            angle = Math.max(-14, Math.min(14, angle * 0.35)); // a slight lean along the string, still easy to read
            place(t.tag, at.x, at.y);
            t.tag.style.setProperty("--a", `${angle.toFixed(1)}deg`);
        }
        const f = notes.get(focus());
        if (f !== undefined && spot !== null)
            place(spot, f.x, f.y);
    }
    /** What stands out: the card you picked and what it's tied to. */
    function mark() {
        const f = focus();
        const close = f !== "" ? near(f) : null;
        world.classList.toggle("focused", f !== "");
        for (const [id, card] of cards) {
            card.classList.toggle("sel", id === f);
            card.classList.toggle("near", close !== null && close.has(id) && id !== f);
            card.classList.toggle("far", close !== null && !close.has(id));
        }
        for (const t of threads) {
            const hot = f !== "" && (t.a === f || t.b === f);
            const lit = hot || t.over || cur.link === `${t.a}>${t.b}` || (hover !== "" && (t.a === hover || t.b === hover));
            t.group.classList.toggle("hot", hot);
            t.group.classList.toggle("lit", lit);
            t.tag.classList.toggle("on", lit);
        }
        for (const t of ties)
            t.path.classList.toggle("hot", f !== "" && (t.a === f || t.b === f));
        spot?.classList.toggle("on", f !== "");
        if (built)
            draw(); // tags that just came on find their spot
    }
    // ---- moving: glide to where the web comes to rest, or follow your hand ------------------------------
    /** Run `step` with the time since the first frame until it says it is done. */
    function animate(step) {
        let began = null;
        const next = (now) => {
            if (closed)
                return;
            began ??= now;
            if (step(now - began))
                tools.frame(next);
        };
        tools.frame(next);
    }
    function positions() {
        return new Map([...notes].map(([id, n]) => [id, { x: n.x, y: n.y }]));
    }
    /** Work out the resting place for the current focus, then glide there. */
    function glide(ms) {
        const from = positions();
        settle(focus(), 420);
        const to = positions();
        const mine = ++tween;
        if (tools.reduced || ms === 0) {
            draw();
            return to;
        }
        const between = (u) => {
            for (const [id, n] of notes) {
                const a = from.get(id);
                const b = to.get(id);
                if (a === undefined || b === undefined)
                    continue;
                n.x = a.x + (b.x - a.x) * u;
                n.y = a.y + (b.y - a.y) * u;
            }
            draw();
        };
        between(0);
        animate((t) => {
            if (mine !== tween)
                return false;
            const u = Math.max(0, Math.min(1, t / ms));
            between(1 - Math.pow(1 - u, 3));
            return u < 1;
        });
        return to;
    }
    /** The web live, while you hold a card and until it settles after. */
    function run() {
        if (live)
            return;
        live = true;
        animate(() => {
            const energy = tick(focus());
            draw();
            live = drag !== null || energy > 0.25 * notes.size;
            return live;
        });
    }
    function bounds(ids, at) {
        let x0 = Infinity;
        let y0 = Infinity;
        let x1 = -Infinity;
        let y1 = -Infinity;
        for (const id of ids) {
            const n = note(id);
            const p = at.get(id) ?? n;
            x0 = Math.min(x0, p.x - n.w / 2);
            y0 = Math.min(y0, p.y - n.h / 2 - 14);
            x1 = Math.max(x1, p.x + n.w / 2);
            y1 = Math.max(y1, p.y + n.h / 2 + 10);
        }
        return Number.isFinite(x0) ? { x: x0, y: y0, w: x1 - x0, h: y1 - y0 } : { x: 0, y: 0, w: 0, h: 0 };
    }
    /** The one flourish: the pile of cards fans out into the web. */
    function burst() {
        const to = positions();
        const mine = tween;
        animate((t) => {
            if (mine !== tween)
                return false;
            let busy = false;
            let k = 0;
            for (const [id, n] of notes) {
                const u = Math.max(0, Math.min(1, (t - k++ * 28) / 900));
                const e = 1 - Math.pow(1 - u, 4);
                if (u < 1)
                    busy = true;
                const end = to.get(id);
                if (end === undefined)
                    continue;
                n.x = end.x * e;
                n.y = end.y * e;
            }
            draw();
            return busy;
        });
    }
    function show(to, moving) {
        const first = !built;
        cur = to;
        if (first || !moving)
            build();
        else
            sync();
        mark();
        const rest = glide(moving ? 820 : 0);
        const f = focus();
        const ids = f !== "" ? near(f) : notes.keys(); // look at the thought and what it's tied to
        const box = bounds(ids, rest);
        const cam = f !== "" ? fit(box, pan.area(), { ...LIMITS, pad: 36, maxK: 1.2 }) : entire(box, pan.area(), 1.05);
        pan.fly(cam, moving ? 820 : 0);
        if (first && !tools.reduced)
            burst();
    }
    // ---- the hand --------------------------------------------------------------------------------------
    const cardOf = (target) => target?.closest(".mcard") ?? null;
    const inWorld = (e) => {
        const r = view.getBoundingClientRect();
        return toWorld(pan.cam, { x: e.clientX - r.left, y: e.clientY - r.top });
    };
    world.addEventListener("pointerdown", (e) => {
        const card = cardOf(e.target);
        if (card === null || e.button !== 0 || drag !== null)
            return;
        const id = card.getAttribute("data-id");
        const w = inWorld(e);
        drag = { id, pointer: e.pointerId, dx: note(id).x - w.x, dy: note(id).y - w.y, x: e.clientX, y: e.clientY };
        dragged = false;
    });
    // On the view: a quick hand leaves the card before the press has become a drag.
    view.addEventListener("pointermove", (e) => {
        if (drag === null || e.pointerId !== drag.pointer)
            return;
        if (letGo(e) || !notes.has(drag.id))
            return drop(e);
        if (!dragged && Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < 5)
            return;
        if (!dragged) {
            dragged = true;
            try {
                world.setPointerCapture(e.pointerId);
            }
            catch { /* the pointer is gone already */ }
            cards.get(drag.id).classList.add("lift");
            note(drag.id).held = true;
            tween++;
            api.hint();
        }
        const w = inWorld(e);
        note(drag.id).x = w.x + drag.dx;
        note(drag.id).y = w.y + drag.dy;
        run();
    });
    const drop = (e) => {
        if (drag === null || e.pointerId !== drag.pointer)
            return;
        if (dragged && notes.has(drag.id)) {
            note(drag.id).held = false;
            cards.get(drag.id).classList.remove("lift");
        }
        drag = null;
    };
    view.addEventListener("pointerup", drop);
    view.addEventListener("pointercancel", drop);
    world.addEventListener("click", (e) => {
        e.stopPropagation(); // a click on the wall closes the notes; one on a card doesn't
        if (dragged) {
            dragged = false;
            return;
        }
        const card = cardOf(e.target);
        if (card === null)
            return;
        const id = card.getAttribute("data-id");
        api.go({ at: part(id).children.length > 0 ? id : part(id).parent, part: id });
    });
    world.addEventListener("pointerover", (e) => {
        const card = cardOf(e.target);
        if (card === null)
            return;
        hover = card.getAttribute("data-id");
        mark();
    });
    world.addEventListener("pointerout", (e) => {
        const card = cardOf(e.target);
        if (card === null || card.contains(e.relatedTarget))
            return;
        hover = "";
        mark();
    });
    world.addEventListener("keydown", (e) => {
        const target = e.target;
        if ((e.key !== "Enter" && e.key !== " ") || !target.classList.contains("mcard"))
            return;
        e.preventDefault();
        target.click();
    });
    view.addEventListener("click", (e) => {
        if (cardOf(e.target) === null && (cur.part !== "" || cur.link !== undefined))
            api.go({ at: cur.at, part: "" });
    });
    // The tags keep a readable size and the wall's specks move along, whoever moved the camera.
    let zoomed = "";
    const follow = new MutationObserver(() => {
        const { x, y, k } = pan.cam;
        const now = `${x} ${y} ${k}`;
        if (now === zoomed)
            return;
        zoomed = now;
        world.style.setProperty("--inv", String(1 / k));
        view.style.setProperty("background-position", `${x}px ${y}px`);
        view.style.setProperty("background-size", `${220 * k}px ${220 * k}px`);
    });
    follow.observe(world, { attributes: true, attributeFilter: ["style"] });
    return {
        hint: "Grab a card and the web follows. Click one to see what it's tied to, or a string to read how. Esc goes back.",
        show,
        home: () => {
            api.go({ at: "", part: "" });
            if (cur.at === "" && cur.part === "")
                show(cur, true);
        },
        update: () => {
            if (!built || (cur.part !== "" && !api.model.has(cur.part)) || (cur.at !== "" && !api.model.has(cur.at)))
                return;
            const other = sync();
            mark();
            if (!other)
                return;
            if (drag !== null && dragged)
                run(); // what you hold stays in your hand; the web settles around it
            else
                glide(400);
        },
        close: () => {
            closed = true;
            follow.disconnect();
        },
    };
}
register("palace", palace);
