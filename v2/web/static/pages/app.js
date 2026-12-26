// The app's page. So far only its map (the Map tab); step 75 builds the rest around it. The map's code and styles
// are loaded here, when there is a map to show, and the browser's side of `Tools` is made here.
import { address } from "../address.js";
import { el, mount } from "../dom.js";
const STILL = 120; // ms without another size before the map is drawn again
function listen(on, type, fn) {
    const listener = (e) => fn(e);
    on.addEventListener(type, listener);
    return () => on.removeEventListener(type, listener);
}
function browser(app, host) {
    const view = () => (host.querySelector(".mp-stage .view") ?? host).getBoundingClientRect();
    return {
        doc: app.env.doc,
        reduced: matchMedia("(prefers-reduced-motion: reduce)").matches,
        here: app.env.here,
        push: app.env.push,
        onBack: (fn) => listen(window, "popstate", fn),
        onKey: (fn) => listen(document, "keydown", fn),
        onSize: (fn) => {
            let waiting;
            const end = listen(window, "resize", () => {
                clearTimeout(waiting);
                waiting = setTimeout(fn, STILL);
            });
            return () => {
                clearTimeout(waiting);
                end();
            };
        },
        act: app.act,
        load: (name) => {
            try {
                return localStorage.getItem(name);
            }
            catch {
                return null; // a private window
            }
        },
        save: (name, value) => {
            try {
                localStorage.setItem(name, value);
            }
            catch { /* a private window */ }
        },
        size: (element) => ({ w: element.offsetWidth, h: element.offsetHeight }),
        area: () => ({ w: view().width, h: view().height }),
        frame: (fn) => requestAnimationFrame(fn),
        later: (ms, fn) => void setTimeout(fn, ms),
    };
}
function mapIsland(host, first, app) {
    let data = first.map;
    let stage = null;
    let closed = false;
    // The looks register themselves as they load. The styles come first: a look measures its cards.
    void Promise.all([import("../map/stage.js"), import("../map/board.js"), import("../map/palace.js"),
        app.env.style("map.css"), app.env.style("board.css"), app.env.style("palace.css")]).then(([{ openMap }]) => {
        if (!closed && data !== undefined)
            stage = openMap(host, data, browser(app, host));
    }).catch(() => {
        if (!closed)
            mount(host, el("p", null, "The map couldn't be drawn."), app.env.doc);
    });
    return {
        update(view) {
            data = view.map;
            if (data !== undefined)
                stage?.update(data);
        },
        close() {
            closed = true;
            stage?.close();
        },
    };
}
export const appPage = {
    title: (v) => v.map?.title ?? "",
    draw: (v, app) => (v.map !== undefined && address(app.env.here())?.query["tab"] === "map"
        ? el("div", { island: "map" }) : el("p", null, "This page isn't built yet.")),
    islands: { map: mapIsland },
};
