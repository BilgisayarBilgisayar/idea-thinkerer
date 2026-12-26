// Pages are plain trees; only this file touches the document. `el` makes a tree and can't make anything unsafe,
// `mount` draws one and, the next time, changes only what is different (S2 brief, step 72, rules 3 to 5).
import { segment } from "./address.js";
const made = new WeakSet(); // only el adds to it: data shaped like a tree never becomes an element
const BANNED_TAGS = new Set(["script", "style", "object", "embed", "base", "meta", "link", "animate", "set"]);
const BANNED_ATTRS = new Set(["style", "srcdoc", "innerhtml", "outerhtml"]);
const DROPPED_ATTRS = new Set(["action", "formaction", "srcset", "poster", "ping"]);
const SPECIAL = new Set(["key", "on", "css", "act", "island"]);
const CONTROL = /\p{Cc}/u;
const SANDBOX = "allow-popups allow-popups-to-escape-sandbox";
const SVG = "http://www.w3.org/2000/svg";
function localPath(url) {
    return url.startsWith("/") && !url.startsWith("//") && !url.includes("\\");
}
function webLink(url) {
    return /^https?:\/\//i.test(url);
}
function manual(url) {
    const name = /^\/manual\/([^/\\?#]+)$/.exec(url)?.[1];
    const plain = name === undefined ? null : segment(name);
    return plain !== null && !/[?#]/.test(plain);
}
function allowed(tag, name, value) {
    if (name !== "href" && name !== "src")
        return true;
    if (CONTROL.test(value))
        return false;
    if (name === "href")
        return localPath(value) || value.startsWith("#") || webLink(value);
    if (tag === "iframe")
        return manual(value);
    return localPath(value) || /^data:image\/(png|jpeg|gif|webp)[;,]/i.test(value);
}
function setAttr(attrs, tag, name, value) {
    const lower = name.toLowerCase();
    if (!/^[A-Za-z0-9-]+$/.test(name) || lower.startsWith("on") || BANNED_ATTRS.has(lower)) {
        throw new Error(`no attribute may be called ${JSON.stringify(name)}`);
    }
    if (value === null || value === undefined || value === false)
        return;
    if (typeof value !== "string" && typeof value !== "number" && value !== true) {
        throw new Error(`the attribute ${name} is no word, number or yes`);
    }
    if (DROPPED_ATTRS.has(lower) || !allowed(tag, lower, value === true ? "" : String(value)))
        return;
    attrs[name] = value;
}
function force(attrs, name, value) {
    for (const have of Object.keys(attrs))
        if (have.toLowerCase() === name)
            delete attrs[have];
    attrs[name] = value;
}
function flatten(children, into) {
    for (const child of children) {
        if (child === null || child === undefined || child === false || child === "")
            continue;
        if (Array.isArray(child))
            flatten(child, into);
        else if (typeof child === "string")
            into.push(child);
        else if (typeof child === "number")
            into.push(String(child));
        else if (typeof child === "object" && made.has(child))
            into.push(child);
        else
            throw new Error("only el makes trees");
    }
}
export function el(tag, attrs, ...children) {
    const lower = tag.toLowerCase();
    if (!/^[A-Za-z][A-Za-z0-9]*$/.test(tag) || BANNED_TAGS.has(lower))
        throw new Error(`no element may be a ${JSON.stringify(tag)}`);
    const plain = {};
    for (const [name, value] of Object.entries(attrs ?? {})) {
        if (!SPECIAL.has(name))
            setAttr(plain, lower, name, value);
    }
    if (attrs?.act !== undefined) {
        force(plain, "data-act", attrs.act.action);
        force(plain, "data-target", attrs.act.target);
        force(plain, "data-fields", JSON.stringify(attrs.act.fields));
    }
    if (attrs?.island !== undefined)
        force(plain, "data-island", attrs.island);
    if (lower === "a" && Object.entries(plain).some(([k, v]) => k.toLowerCase() === "href" && webLink(String(v)))) {
        force(plain, "target", "_blank");
        force(plain, "rel", "noopener noreferrer");
    }
    if (lower === "iframe")
        force(plain, "sandbox", SANDBOX);
    const inside = [];
    flatten(children, inside);
    const key = attrs?.key;
    const tree = Object.freeze({
        tag,
        key: key === null || key === undefined ? null : String(key),
        attrs: Object.freeze(plain),
        css: Object.freeze({ ...attrs?.css }),
        on: Object.freeze({ ...attrs?.on }),
        children: Object.freeze(inside),
    });
    made.add(tree);
    return tree;
}
const half = (node) => node.validity?.badInput === true;
const drawn = new WeakMap();
function attrOf(tree, name) {
    for (const [k, v] of Object.entries(tree.attrs))
        if (k.toLowerCase() === name)
            return v;
    return undefined;
}
function textOf(value) {
    return value === true ? "" : String(value);
}
/** What must be alike for an element to be used again: words typed in one box never end up in another, and a tick
 *  never goes over to another choice. */
function signature(tree) {
    const same = ["type", "name", "data-act", "data-target", "data-island"].map((n) => attrOf(tree, n) ?? null);
    return JSON.stringify([tree.tag, tree.key, ...same, typeOf(tree) === "radio" ? attrOf(tree, "value") ?? null : null]);
}
const INPUT_WITHOUT_WORDS = new Set(["checkbox", "radio", "file", "button", "submit", "reset", "image"]);
/** The value the tree gives a box, or null when it gives none: what a select then shows, its options decide. */
function wantedValue(tree) {
    const tag = tree.tag.toLowerCase();
    const value = attrOf(tree, "value");
    if (tag === "select")
        return value === undefined ? null : textOf(value);
    if (tag === "textarea")
        return value === undefined ? tree.children.filter((c) => typeof c === "string").join("") : textOf(value);
    if (tag !== "input")
        return null;
    if (INPUT_WITHOUT_WORDS.has(String(attrOf(tree, "type") ?? "").toLowerCase()))
        return null;
    return value === undefined ? "" : textOf(value);
}
const typeOf = (tree) => (tree.tag.toLowerCase() === "input" ? String(attrOf(tree, "type") ?? "").toLowerCase() : "");
/** A box whose one value is watched: words, a number, a date, a choice. */
function isBox(tree) {
    const tag = tree.tag.toLowerCase();
    if (tag === "select")
        return attrOf(tree, "multiple") === undefined; // several choices are no one value
    return tag === "textarea" || (tag === "input" && !INPUT_WITHOUT_WORDS.has(typeOf(tree)));
}
function children(tree) {
    if (tree.tag.toLowerCase() !== "textarea")
        return tree.children;
    const value = wantedValue(tree) ?? "";
    return value === "" ? [] : [value];
}
/** What a new box of this tree shows. An element cleans what it is given (line ends, a number, a date, a choice that
 *  isn't there), so only an element can say it; the one in the page holds your words, so another one is asked. */
function shownBy(tree, doc) {
    const aside = doc.createElement(tree.tag);
    update(aside, tree, true, doc, []);
    return aside.value;
}
function drawBox(node, record, tree, before, doc) {
    const want = wantedValue(tree);
    if (before === null) {
        if (want !== null)
            node.value = want;
        record.value = node.value;
        record.given = want ?? record.value;
        return;
    }
    if (before.value !== record.lost)
        record.lost = null; // you chose again
    const yours = typeOf(tree) !== "hidden" && (before.value !== record.value || before.half || record.lost !== null);
    const shown = yours || want === null ? shownBy(tree, doc) : "";
    const given = want ?? shown;
    if (!yours || (before.value === shown && !before.half)) {
        node.value = given;
        record.value = node.value;
        record.crossed = false;
    }
    else {
        // a changed `selected` of an option may have moved your choice; one whose option is gone can't be kept
        if (tree.tag.toLowerCase() === "select" && node.value !== before.value)
            node.value = before.value;
        if (node.value !== before.value)
            record.lost = node.value;
        record.crossed ||= given !== record.given;
        record.value = shown;
    }
    record.given = given;
}
/** Value, tick and open: set as properties, and only while they still are what was drawn last. */
function properties(node, record, tree, before, doc, radios) {
    const want = attrOf(tree, "checked") !== undefined;
    if (typeOf(tree) === "radio") {
        if (before === null)
            node.checked = false; // or it would untick yours as it comes into the page
        radios.push({ node, record, want, was: before === null ? null : before.checked, from: null });
    }
    else if (typeOf(tree) === "checkbox") {
        const follows = before === null || before.checked === record.checked || before.checked === want;
        if (follows)
            node.checked = want;
        record.crossed = !follows && (record.crossed || want !== record.checked);
        record.checked = want;
    }
    if (isBox(tree))
        drawBox(node, record, tree, before, doc);
    if (tree.tag.toLowerCase() === "details" || record.open !== null || attrOf(tree, "open") !== undefined) {
        const open = attrOf(tree, "open") !== undefined;
        if (before === null || before.open === record.open || before.open === open)
            node.open = open;
        record.open = open;
    }
}
function formOf(node) {
    let form = node;
    while (form.parentNode !== null && form.tagName !== "FORM")
        form = form.parentNode;
    return form;
}
/** The radios in what the page takes out: one that you ticked doesn't go without a word. */
function takeOut(node, radios) {
    const record = drawn.get(node);
    if (record !== undefined && typeOf(record.tree) === "radio") {
        radios.push({ node: node, record, want: false, was: node.checked, from: formOf(node) });
    }
    for (const child of Array.from(node.childNodes))
        takeOut(child, radios);
}
/** Set the radios of one drawing, group by group: your choice stays, and is crossed when the page chose anew. When it
 *  is no more, none is ticked until you choose again: nobody chooses for you. */
function choose(radios) {
    const groups = new Map();
    for (const radio of radios) {
        const form = radio.from ?? formOf(radio.node);
        const names = groups.get(form) ?? new Map();
        const name = radio.node.getAttribute("name") ?? "";
        groups.set(form, names.set(name, [...names.get(name) ?? [], radio]));
    }
    for (const all of [...groups.values()].flatMap((names) => [...names.values()])) {
        const group = all.filter((r) => r.from === null);
        const ticked = all.find((r) => r.was === true);
        const drawnBefore = all.find((r) => r.record.checked === true);
        const wanted = group.find((r) => r.want);
        const still = all.some((r) => r.record.lost !== null && r.record.lost === (ticked?.node.value ?? "")); // and not chosen again
        const yours = ticked === undefined ? still || drawnBefore !== undefined : ticked.record.checked === false;
        const mine = yours && ticked !== undefined ? group.find((r) => r.node.value === ticked.node.value) : undefined;
        const lost = still || (yours && ticked !== undefined && mine === undefined);
        const follows = !yours || (mine !== undefined && mine === wanted);
        const crossed = !follows && (wanted?.node.value !== drawnBefore?.node.value || all.some((r) => r.record.crossed));
        for (const r of group) {
            if (follows)
                r.node.checked = r.want;
            r.record.checked = r.want;
            r.record.crossed = crossed;
            r.record.lost = lost ? "" : null;
        }
        if (!follows && mine !== undefined)
            mine.node.checked = true;
    }
}
const AS_PROPERTY = new Set(["open"]);
function update(node, tree, fresh, doc, radios) {
    const record = drawn.get(node)
        ?? { tree, value: null, given: null, crossed: false, lost: null, checked: null, open: null, listeners: new Map() };
    drawn.set(node, record);
    const old = fresh ? null : record.tree;
    const control = node;
    const before = old === null ? null : { value: control.value, half: half(control), checked: control.checked, open: control.open };
    for (const name of Object.keys(old?.attrs ?? {}))
        if (!(name in tree.attrs) && !AS_PROPERTY.has(name))
            node.removeAttribute(name);
    for (const [name, value] of Object.entries(tree.attrs)) {
        if (AS_PROPERTY.has(name))
            continue;
        if (old === null || old.attrs[name] !== value)
            node.setAttribute(name, textOf(value));
    }
    const style = node.style;
    for (const name of Object.keys(old?.css ?? {}))
        if (!(name in tree.css))
            style.removeProperty(name);
    for (const [name, value] of Object.entries(tree.css))
        if (old?.css[name] !== value)
            style.setProperty(name, value);
    for (const [type, listener] of record.listeners) {
        if (!(type in tree.on)) {
            node.removeEventListener(type, listener);
            record.listeners.delete(type);
        }
    }
    for (const type of Object.keys(tree.on)) {
        if (record.listeners.has(type))
            continue;
        const listener = (e) => record.tree.on[type]?.(e);
        record.listeners.set(type, listener);
        node.addEventListener(type, listener);
    }
    record.tree = tree;
    if (attrOf(tree, "data-island") === undefined)
        reconcile(node, children(tree), doc, radios); // an island's children are its own
    properties(control, record, tree, before, doc, radios);
}
function create(tree, parent, doc) {
    const above = parent;
    const inSvg = tree.tag === "svg" || (above.namespaceURI === SVG && above.tagName !== "foreignObject");
    return inSvg ? doc.createElementNS(SVG, tree.tag) : doc.createElement(tree.tag);
}
/** Move and add until `parent` holds `wanted`; the one that holds the focus is never taken out. */
function arrange(parent, wanted, doc) {
    let held = doc.activeElement;
    while (held !== null && held.parentNode !== parent)
        held = held.parentNode;
    const at = held === null ? -1 : wanted.indexOf(held);
    const place = (nodes, from) => {
        let ref = from;
        for (const node of nodes) {
            if (node === ref)
                ref = ref.nextSibling;
            else
                parent.insertBefore(node, ref);
        }
    };
    if (at < 0 || held === null) {
        place(wanted, parent.firstChild);
        return;
    }
    place(wanted.slice(0, at), parent.firstChild);
    place(wanted.slice(at + 1), held.nextSibling);
}
function reconcile(parent, wanted, doc, radios) {
    const elements = new Map();
    const texts = [];
    const old = Array.from(parent.childNodes);
    for (const node of old) {
        const record = drawn.get(node);
        if (node.nodeType === 3)
            texts.push(node);
        else if (record !== undefined) {
            const key = signature(record.tree);
            const queue = elements.get(key);
            if (queue === undefined)
                elements.set(key, [node]);
            else
                queue.push(node);
        }
    }
    const used = new Set();
    let nextText = 0;
    const plan = wanted.map((child) => {
        const found = typeof child === "string" ? texts[nextText++] : elements.get(signature(child))?.shift();
        if (found !== undefined)
            used.add(found);
        return { child, found };
    });
    for (const node of old) {
        if (used.has(node))
            continue;
        takeOut(node, radios);
        parent.removeChild(node);
    }
    const nodes = plan.map(({ child, found }) => {
        if (typeof child === "string") {
            if (found === undefined)
                return doc.createTextNode(child);
            if (found.textContent !== child)
                found.textContent = child;
            return found;
        }
        const node = found ?? create(child, parent, doc);
        update(node, child, found === undefined, doc, radios);
        return node;
    });
    arrange(parent, nodes, doc);
}
/** The first time draws, later changes what is different. */
export function mount(host, tree, doc) {
    const wanted = [];
    flatten([tree], wanted); // throws before anything is touched
    const radios = [];
    reconcile(host, wanted, doc, radios);
    choose(radios);
}
function boxes(form) {
    return Array.from(form.elements);
}
/** The boxes of a form as they are now, hidden ones left out. */
export function typed(form) {
    return boxes(form).filter((b) => b.type !== "hidden")
        .map((b) => ({ box: b, value: b.value, half: half(b), checked: b.checked }));
}
/** You changed a box since `before` was taken, and not only back to what the page itself shows. */
export function changed(form, before) {
    const then = new Map(before.map((t) => [t.box, t]));
    return typed(form).some((now) => {
        const was = then.get(now.box);
        const record = drawn.get(now.box);
        if (was === undefined)
            return false;
        return (now.value !== was.value && now.value !== record?.value) || (now.half && !was.half) || (now.checked !== was.checked && now.checked !== record?.checked);
    });
}
/** What a box holds; for a radio: the choice of its group, "" for none. */
function holds(box, all) {
    return box.type !== "radio" ? box.value : all.find((r) => r.type === "radio" && r.name === box.name && r.checked)?.value ?? "";
}
/** The page has other words now for a box you changed: yours were written on the old ones. Or it took your choice
 *  away, and you haven't chosen again. */
export function crossed(form) {
    const all = boxes(form);
    return all.some((box) => {
        const record = drawn.get(box);
        return record !== undefined && (record.crossed || (record.lost !== null && record.lost === holds(box, all)));
    });
}
/** You have been told, or did it yourself. */
export function uncross(form) {
    for (const box of boxes(form)) {
        const record = drawn.get(box);
        if (record === undefined)
            continue;
        record.crossed = false;
        record.lost = null;
    }
}
/** What was typed is done with: every box is as it was drawn, so that it follows the next drawing again. */
export function forget(form) {
    form.reset();
    const all = boxes(form).map((box) => ({ box, record: drawn.get(box) }));
    for (const { box, record } of all) {
        if (record === undefined)
            continue;
        record.crossed = false;
        record.lost = null;
        if (record.value === null)
            continue;
        box.value = record.value;
        record.value = box.value;
    }
    for (const on of [false, true]) { // every tick off before the drawn ones go on: radios untick each other
        for (const { box, record } of all)
            if (record?.checked === on)
                box.checked = on;
    }
}
