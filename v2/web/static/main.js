// The browser's side of `Env`, and the start.
import { createApp } from "./app.js";
import { pages, side } from "./pages.js";
const STYLE_WAIT = 5000; // a style that neither comes nor fails holds a page up no longer than this
const styled = new Map();
function style(name) {
    let done = styled.get(name);
    if (done === undefined) {
        done = new Promise((there) => {
            const link = document.createElement("link");
            link.rel = "stylesheet";
            link.href = `/static/${name}`;
            link.addEventListener("load", () => there());
            link.addEventListener("error", () => there());
            setTimeout(there, STYLE_WAIT);
            document.head.appendChild(link);
        });
        styled.set(name, done);
    }
    return done;
}
function byId(id) {
    const found = document.getElementById(id);
    if (found === null)
        throw new Error(`the shell has no #${id}`);
    return found;
}
const env = {
    doc: document,
    body: document.body,
    page: byId("page"),
    side: byId("side"),
    notice: byId("notice"),
    offline: byId("offline"),
    token: document.querySelector('meta[name="token"]')?.getAttribute("content") ?? "",
    here: () => location.pathname + location.search + location.hash,
    push: (url) => history.pushState(null, "", url),
    replace: (url) => history.replaceState(null, "", url),
    style,
    onBack: (fn) => addEventListener("popstate", () => fn()),
    every: (ms, fn) => void setInterval(fn, ms),
    theme: (t) => document.documentElement.classList.toggle("day", t === "day"),
    title: (t) => {
        document.title = t === "" ? "Idea thinkerer" : `${t} · Idea thinkerer`;
    },
    arrived: (id) => {
        const at = id === "" ? null : document.getElementById(id);
        if (at === null)
            scrollTo(0, 0);
        else
            at.scrollIntoView();
        // the link you pressed went with its page: the keyboard goes on from the new one, not from the top of the window
        if (document.activeElement === null || document.activeElement === document.body)
            byId("page").focus({ preventScroll: true });
    },
    fetch: (url, init) => fetch(url, { cache: "no-store", ...init }),
};
void createApp(env, pages, side).start();
