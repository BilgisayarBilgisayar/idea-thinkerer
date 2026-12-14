// The loop: Home as the app's own loop (PRODUCT.md 1). You give an idea, Claude writes its proposal, you
// decide, Claude builds it, you take the result, and it can become the next idea. The five stages are moons
// on a ring, new to full, as the app draws stages; everything on Home sits at its stage, with problems and
// what's running in the middle. The stages where you are needed are lit.
import { count, el, esc, HomeData, Look, moon, plural, reducedMotion, Run, Stage, when } from "./common.js";

interface Station { key: Stage; name: string; short: string; who: string; phase: number; empty: string; }

const STATIONS: Station[] = [
  { key: "give", name: "Your ideas", short: "ideas", who: "you give", phase: 0, empty: "" },
  { key: "write", name: "Proposals", short: "proposals", who: "Claude writes", phase: 0.25, empty: "No proposal to write next." },
  { key: "decide", name: "Your decision", short: "your decision", who: "you decide", phase: 0.5, empty: "Nothing waits for your decision." },
  { key: "build", name: "Building", short: "building", who: "Claude builds", phase: 0.75, empty: "Nothing to build next." },
  { key: "take", name: "Ready for you", short: "ready", who: "you take", phase: 1, empty: "Nothing finished to take yet." },
];

const R = 128, C = 200;                      // the ring in a 400 x 400 drawing

function at(i: number): [number, number] {     // a station's place: the first at the top, then clockwise
  const a = (-90 + i * 72) * Math.PI / 180;
  return [C + R * Math.cos(a), C + R * Math.sin(a)];
}

function arc(i: number, gap = 30): string {     // the ring from station i to the next, short of both moons
  const a0 = (-90 + i * 72) * Math.PI / 180 + gap / R, a1 = (-90 + (i + 1) * 72) * Math.PI / 180 - gap / R;
  const p = (a: number) => `${(C + R * Math.cos(a)).toFixed(1)} ${(C + R * Math.sin(a)).toFixed(1)}`;
  return `M${p(a0)}A${R} ${R} 0 0 1 ${p(a1)}`;
}

function ring(d: HomeData, n: Record<string, number>, lit: Record<string, boolean>): string {
  const parts: string[] = [];
  STATIONS.forEach((_, i) => parts.push(`<path class="arc" d="${arc(i)}" marker-end="url(#lp-head)"/>`));
  // while a run works, a spark travels the arc into its stage
  if (d.running && !reducedMotion()) {
    const into = d.running.stage === "write" ? 1 : 3;
    parts.push(`<circle class="spark" r="4"><animateMotion dur="2.4s" repeatCount="indefinite" path="${arc(into - 1, 26)}"/></circle>`);
  }
  STATIONS.forEach((s, i) => {
    const [x, y] = at(i);
    parts.push(`<g class="st${lit[s.key] ? " lit" : ""}" transform="translate(${(x - 23.5).toFixed(1)} ${(y - 23.5).toFixed(1)})">` +
      moon(s.phase, 22).replace("<svg", '<svg x="0" y="0"') + `</g>`);
    // its name beside it, outward from the ring, with how many things sit there
    const side = i === 0 ? "middle" : x < C ? "end" : "start";
    const lx = i === 0 ? x : x < C ? x - 32 : x + 32, ly = i === 0 ? y - 34 : y + 5;
    const num = n[s.key] ? `<tspan class="n${lit[s.key] ? " lit" : ""}">${n[s.key]}</tspan>` : "";
    const words = `<tspan>${s.short}</tspan>`;
    parts.push(`<text class="lb${lit[s.key] ? " lit" : ""}" x="${lx.toFixed(1)}" y="${ly.toFixed(1)}" text-anchor="${side}">` +
      (num ? (side === "end" ? `${words} ${num}` : `${num} ${words}`) : words) + `</text>`);
  });
  const need = d.needs.length;
  const middle = d.paused ? ["Paused", "nothing starts"] :
    d.running ? ["Working", "right now"] :
      need ? [String(need), plural(need, "thing needs you", "things need you")] : ["All quiet", d.time];
  parts.push(`<text class="hub-a" x="${C}" y="${C + 4}" text-anchor="middle">${esc(middle[0])}</text>`);
  parts.push(`<text class="hub-b" x="${C}" y="${C + 30}" text-anchor="middle">${esc(middle[1])}</text>`);
  const label = STATIONS.map((s) => `${s.name}: ${n[s.key] || 0}`).join(", ");
  return `<svg class="lp-ring" viewBox="0 0 400 400" role="img" aria-label="The loop. ${esc(label)}.">` +
    `<defs><marker id="lp-head" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">` +
    `<path d="M1 1L8 5L1 9" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></marker></defs>` +
    parts.join("") + `</svg>`;
}

function lately(runs: Run[], now: number): string {
  if (!runs.length) return "";
  return `<p class="lp-sub">Lately</p><ul class="lp-runs">` + runs.map((r) =>
    `<li class="${r.ok ? "" : "bad"}"><time>${esc(when(r.at, now))}</time> ${esc(r.name)}: ${esc(r.title)}` +
    `${r.ok ? "" : ' <span class="badge s-failed">failed</span>'}</li>`).join("") + `</ul>`;
}

function station(s: Station, d: HomeData, recent: Run[]): string {
  const needs = d.needs.filter((x) => x.stage === s.key);
  const tasks = d.tasks.map((t, i) => ({ t, i })).filter(({ t }) => t.stage === s.key);
  const runs = recent.filter((r) => r.stage === s.key);
  let body = "";
  if (needs.length) body += `<ul class="lp-needs">` + needs.map((x) => `<li class="${esc(x.cls)}">${x.html}</li>`).join("") + `</ul>`;
  if (s.key === "build" && d.running) body += `<div class="lp-running">${d.running.html}</div>`;
  if (tasks.length) {
    body += `<p class="lp-sub">Next, in this order</p><ol class="lp-queue">` + tasks.map(({ t, i }) =>
      `<li value="${i + 1}"><span><b>${esc(t.name)}</b> <span title="${esc(t.full)}">${esc(t.title)}</span></span>` +
      `<small>about ${esc(t.cost)}% of a window</small>${i === 0 && d.run ? `<div class="go">${d.run}</div>` : ""}</li>`).join("") + `</ol>`;
  }
  body += lately(runs, d.now);
  if (s.key === "give") body += `<div class="lp-slot"></div>`;
  else if (!needs.length && !tasks.length && !(s.key === "build" && d.running)) body = `<p class="muted lp-empty">${s.empty}</p>` + body;
  const lit = s.key === "give" || (s.key === "decide" || s.key === "take") && needs.length > 0;
  return `<section class="lp-st lp-${s.key}${lit ? " lit" : ""}"><header>${moon(s.phase, 11)}<h2>${s.name}</h2>` +
    `<small>${s.who}</small></header>${body}</section>`;
}

export const loop: Look = {
  render(d, view, compose) {
    const recent = d.recent.slice(0, 3);
    const n: Record<string, number> = {}, lit: Record<string, boolean> = {};
    for (const x of d.needs) n[x.stage] = (n[x.stage] || 0) + 1;
    for (const t of d.tasks) n[t.stage] = (n[t.stage] || 0) + 1;
    lit.give = true;
    lit.decide = d.needs.some((x) => x.stage === "decide");
    lit.take = d.needs.some((x) => x.stage === "take");
    const problems = d.needs.filter((x) => x.stage === "problem");
    const anyTask = d.tasks.length > 0;
    const hub = `<section class="lp-hub">` +
      (d.paused ? `<p class="lp-paused"><b>Paused.</b> No idle runs start until you press “Paused: resume” in the side panel.</p>` : "") +
      (problems.length ? `<h2>${count(problems.length)} ${plural(problems.length, "problem")}</h2><ul class="lp-needs">` +
        problems.map((x) => `<li class="bad">${x.html}</li>`).join("") + `</ul>` : "") +
      `<p class="lp-chance">${esc(d.chance)}</p>` +
      (anyTask ? `<p class="muted small">${esc(d.working ? "A run is working right now; “Do it now” comes back when it has finished." : d.doNote)}</p>` : "") +
      `<p class="small"><a href="/activity">All activity ›</a></p></section>`;
    const page = el(`<div class="lp"><div class="lp-center">${ring(d, n, lit)}</div>` +
      STATIONS.map((s) => station(s, d, recent)).join("") + hub + `</div>`);
    page.querySelector(".lp-slot")!.appendChild(compose);
    view.appendChild(page);
  },
};
