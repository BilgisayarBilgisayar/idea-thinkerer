// Letter: Home as a note the app leaves you, in sentences. What needs you comes first, then when it can
// work next and what it will do, then what it did lately, and a postscript asking for your next idea.
import { count, el, esc, when } from "./common.js";
function greeting(hour) {
    if (hour >= 5 && hour < 12)
        return "Good morning.";
    if (hour >= 12 && hour < 18)
        return "Good afternoon.";
    if (hour >= 18 && hour < 23)
        return "Good evening.";
    return "Still up?";
}
function needs(d) {
    const n = d.needs.length;
    if (!n)
        return `<p>Nothing needs you right now, so there's nothing to decide or answer.</p>`;
    const items = d.needs.map((x) => `<li class="${esc(x.cls)}">${x.html}</li>`).join("");
    return `<p>${n === 1 ? "One thing needs you:" : `${count(n)} things need you:`}</p><ul class="lt-needs">${items}</ul>`;
}
function next(d) {
    const out = [];
    if (d.paused)
        out.push(`<p class="lt-paused">I'm paused, so no idle run starts until you press “Paused: resume” in the side panel.</p>`);
    if (d.running)
        out.push(`<div class="lt-running"><p>At the moment I'm working on this:</p>${d.running.html}</div>`);
    let p = esc(d.chance);
    if (d.week) {
        const w = d.week;
        p += w.whole ? ` This week you've used ${esc(w.used)}%, and Right now lets me use it up to ${esc(w.ceiling)}%.`
            : w.used > w.pace ? ` This week you've used ${esc(w.used)}%, above the pace line (${esc(w.pace)}%), so I wait for the line to catch up.`
                : ` This week you've used ${esc(w.used)}%, under the pace line (${esc(w.pace)}%).`;
    }
    out.push(`<p>${p}</p>`);
    if (!d.tasks.length) {
        out.push(`<p>I have nothing waiting to do. Add an idea, or approve a proposal, and I'll start on it.</p>`);
        return out.join("");
    }
    const rows = d.tasks.map((t) => `<li><b>${esc(t.name)}:</b> <span title="${esc(t.full)}">${esc(t.title)}</span> ` +
        `<small>(about ${esc(t.cost)}% of a window)</small></li>`).join("");
    if (d.tasks.length === 1) {
        const t = d.tasks[0];
        out.push(`<p>When the time comes, I'll do the ${esc(t.name.toLowerCase())}: <span title="${esc(t.full)}">${esc(t.title)}</span> ` +
            `<small class="lt-cost">(about ${esc(t.cost)}% of a window)</small>.</p>`);
    }
    else {
        out.push(`<p>When the time comes, I'll take these, in this order:</p><ol class="lt-queue">${rows}</ol>`);
    }
    if (d.run)
        out.push(`<div class="lt-go"><p>If you'd rather not wait, I can start ${d.tasks.length === 1 ? "it" : "the first one"} now.</p>${d.run}<p class="small muted">${esc(d.doNote)}</p></div>`);
    else if (d.working)
        out.push(`<p class="small muted">A run is working right now; “Do it now” comes back when it has finished.</p>`);
    return out.join("");
}
function lately(runs, now) {
    if (!runs.length)
        return `<p>I haven't run anything yet.</p>`;
    const said = runs.map((r) => `${esc(when(r.at, now))}, ${esc(r.name.toLowerCase())}: <i>${esc(r.title)}</i>` +
        (r.ok ? "" : ` <span class="badge s-failed">failed</span>`));
    return `<p>What I did lately: ${said.join("; ")}. <a href="/activity">All activity</a></p>`;
}
export const letter = {
    render(d, view, compose) {
        const page = el(`<article class="lt">` +
            `<p class="lt-date">${esc(d.date)}, ${esc(d.time)}</p>` +
            `<h2 class="lt-hi">${greeting(d.hour)}</h2>` +
            needs(d) + next(d) + lately(d.recent.slice(0, 3), d.now) +
            `<p class="lt-sign">The thinkerer</p>` +
            `<div class="lt-ps"><p><b>P.S.</b> Any new idea? A rough line is enough, and I'll write its proposal.</p><div class="lt-slot"></div></div>` +
            `</article>`);
        page.querySelector(".lt-slot").appendChild(compose);
        view.appendChild(page);
    },
};
