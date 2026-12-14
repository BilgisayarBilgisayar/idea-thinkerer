// What Home's looks share: the data the server writes (webui.home_data), and small helpers to build the page.
export function esc(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}
// An element from HTML the looks write themselves; anything from the data is passed through esc(), except
// the lines and forms the server wrote as HTML (needs, the run button, what's running).
export function el(html) {
    const t = document.createElement("template");
    t.innerHTML = html.trim();
    return t.content.firstElementChild;
}
export function hm(ts) {
    const d = new Date(ts * 1000);
    return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
}
export function day(ts) {
    return new Date(ts * 1000).toLocaleDateString("en-GB", { weekday: "short" });
}
// "18:40" today, "Wed 09:10" on another day.
export function when(ts, now) {
    const a = new Date(ts * 1000), b = new Date(now * 1000);
    return a.toDateString() === b.toDateString() ? hm(ts) : day(ts) + " " + hm(ts);
}
export function plural(n, one, many = one + "s") {
    return n === 1 ? one : many;
}
export const NUMBERS = ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten"];
export function count(n) {
    return n < NUMBERS.length ? NUMBERS[n] : String(n);
}
// A moon lit as far as f (0 to 1), as the app draws its stages: new for an idea, full when done.
export function moon(f, r, cls = "") {
    const c = r + 1.5, w = 2 * r + 3;
    let lit = "";
    if (f >= 1) {
        lit = `<circle cx="${c}" cy="${c}" r="${r}" class="lit"/>`;
    }
    else if (f > 0) {
        const rx = r * Math.abs(1 - 2 * f), s = f > 0.5 ? 1 : 0;
        lit = `<path class="lit" d="M${c} ${c - r}A${r} ${r} 0 0 1 ${c} ${c + r}A${rx.toFixed(2)} ${r} 0 0 ${s} ${c} ${c - r}z"/>`;
    }
    return `<svg class="moon ${cls}" viewBox="0 0 ${w} ${w}" width="${w}" height="${w}" aria-hidden="true">` +
        `<circle cx="${c}" cy="${c}" r="${r}" class="disc"/>${lit}</svg>`;
}
export function reducedMotion() {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}
