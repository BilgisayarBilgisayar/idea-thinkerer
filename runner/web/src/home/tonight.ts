// Tonight: Home as the hours around now. A strip of sky runs from a few hours ago to past the next reset:
// your night hours dark and starry, your day hours lit, with dawn and dusk where they meet, a few clouds
// and the sun on its arc (the moon at night). On it, the 5-hour window and the part of it when idle runs
// may start, the runs that ran, and a lamp-lit line at now. Under the strip, three columns follow it:
// what ran earlier, what needs you now, and what comes next.
//
// "Day" here is the app's own notion, the hours outside your night hours (Settings): sunrise is when your
// night ends, sunset when it begins. No real sun times, nothing fetched.
import { count, el, esc, HomeData, hm, Look, moon, plural, when } from "./common.js";

const H = 3600;
// How high the sun climbs at noon, in percent of the sky above the hours: under the window's labels at the
// top, lower on a phone, where the strip is shorter.
const PEAK = 52, PEAK_NARROW = 42;

function minutesOf(hhmm: string): number {
  const [h, m] = hhmm.split(":").map(Number);
  return (h || 0) * 60 + (m || 0);
}

// Your night hours between a and b, as [from, to] pairs of epoch seconds.
function nights(a: number, b: number, night: [string, string]): Array<[number, number]> {
  const out: Array<[number, number]> = [];
  const from = minutesOf(night[0]), to = minutesOf(night[1]);
  const d = new Date(a * 1000);
  d.setHours(0, 0, 0, 0);
  d.setDate(d.getDate() - 1);
  while (d.getTime() / 1000 < b) {
    const midnight = d.getTime() / 1000;
    const s = midnight + from * 60;
    const e = to > from ? midnight + to * 60 : midnight + 24 * H + to * 60;
    if (e > a && s < b) out.push([Math.max(s, a), Math.min(e, b)]);
    d.setDate(d.getDate() + 1);
  }
  return out;
}

interface Day { s: number; e: number; rise: number; set: number }

// Your day hours between a and b: the gaps between your nights, each with its sunrise and sunset (the
// whole day's, even where the strip cuts it off, so the sun's arc stays the same).
function days(a: number, b: number, night: [string, string]): Day[] {
  const ns = nights(a - 30 * H, b + 30 * H, night);
  const out: Day[] = [];
  for (let i = 0; i + 1 < ns.length; i++) {
    const rise = ns[i][1], set = ns[i + 1][0];
    if (set > a && rise < b && set > rise) out.push({ s: Math.max(rise, a), e: Math.min(set, b), rise, set });
  }
  return out;
}

// How high the sun stands at t, 0 on the horizon to 1 at noon.
function height(t: number, rise: number, set: number): number {
  return Math.max(0, Math.sin(Math.PI * (t - rise) / (set - rise)));
}

// A fixed fraction for t, so the sky looks the same each time it is drawn for the same hours.
function seed(t: number, k: number): number {
  const v = Math.sin(t / k) * 10000;
  return v - Math.floor(v);
}

// A few clouds in a day, always in the same places for the same hours, kept clear of dawn and dusk.
function clouds(dy: Day, x: (t: number) => number, drift: string): string {
  let out = "";
  const slot = 2.5 * H;
  for (let t = Math.ceil(dy.rise / slot) * slot; t < dy.set; t += slot) {
    const f = seed(t, 1531);
    const at = t + f * H;
    if (f < 0.28 || at < dy.rise + H || at > dy.set - 2 * H) continue;
    const top = 36 + seed(t, 733) * 16, w = 50 + f * 42;   // under the window's line at the top
    out += `<i class="cl" style="left:${x(at).toFixed(2)}%;top:${top.toFixed(1)}%;--w:${w.toFixed(0)}px;${drift}"></i>`;
  }
  return out;
}

// The sky behind everything: days, nights with their stars, dawn and dusk, clouds and the sun's arcs.
function air(a: number, b: number, d: HomeData, x: (t: number) => number, peak: number): string {
  const parts: string[] = [];
  const ds = days(a, b, d.night);
  for (const dy of ds) {
    parts.push(`<div class="dy" style="left:${x(dy.s).toFixed(2)}%;width:${(x(dy.e) - x(dy.s)).toFixed(2)}%"></div>`);
  }
  for (const [s, e] of nights(a, b, d.night)) {
    parts.push(`<div class="nt" style="left:${x(s).toFixed(2)}%;width:${(x(e) - x(s)).toFixed(2)}%">${stars(s, e, (t) => ((t - s) / (e - s)) * 100)}</div>`);
  }
  // the clouds drift a little; a redraw picks up where they were, by the clock
  const drift = `animation-delay:-${((Date.now() / 1000) % 84).toFixed(1)}s`;
  let arcs = "";
  for (const dy of ds) {
    if (dy.rise > a - 2 * H) {
      parts.push(`<div class="dawn" style="left:${x(dy.rise - 0.75 * H).toFixed(2)}%;width:${(x(dy.rise + 2 * H) - x(dy.rise - 0.75 * H)).toFixed(2)}%"></div>`);
    }
    if (dy.set < b + 2 * H) {
      parts.push(`<div class="dusk" style="left:${x(dy.set - 2 * H).toFixed(2)}%;width:${(x(dy.set + 0.75 * H) - x(dy.set - 2 * H)).toFixed(2)}%"></div>`);
    }
    parts.push(clouds(dy, x, drift));
    const pts: string[] = [];
    const step = (dy.e - dy.s) / 48;
    for (let t = dy.s; t <= dy.e + 1; t += step) {
      pts.push(`${x(t).toFixed(2)},${(100 - peak * height(t, dy.rise, dy.set)).toFixed(2)}`);
    }
    arcs += `<polyline points="${pts.join(" ")}"/>`;
  }
  if (arcs) parts.push(`<svg class="arc" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">${arcs}</svg>`);
  return `<div class="tn-air">${parts.join("")}</div>`;
}

// The sun on its arc at now, or by night the moon; it sits on the line at now.
function orb(d: HomeData, a: number, b: number, x: (t: number) => number, peak: number): string {
  const now = d.now;
  const dy = days(a, b, d.night).find((v) => v.rise <= now && now < v.set);
  if (dy) {
    const h = height(now, dy.rise, dy.set);
    const cls = h < 0.3 ? "sun low" : "sun";
    return `<div class="tn-orb"><i class="${cls}" style="left:${x(now).toFixed(2)}%;top:${(100 - peak * h).toFixed(1)}%"></i></div>`;
  }
  const n = nights(now - 30 * H, now + 30 * H, d.night).find(([s, e]) => s <= now && now < e);
  if (!n) return "";
  const h = 0.25 + 0.55 * height(now, n[0], n[1]);
  return `<div class="tn-orb"><span class="mn" style="left:${x(now).toFixed(2)}%;top:${(100 - peak * h).toFixed(1)}%">${moon(0.35, 11)}</span></div>`;
}

// A few stars in the night bands, always in the same places for the same hour.
function stars(a: number, b: number, x: (t: number) => number): string {
  let out = "";
  for (let t = Math.ceil(a / 1200) * 1200; t < b; t += 1200) {
    const f = seed(t, 977);
    const top = 8 + f * 52, size = f > 0.8 ? 2.4 : 1.4;
    out += `<i class="st" style="left:${x(t + f * 900).toFixed(2)}%;top:${top.toFixed(1)}%;width:${size}px;height:${size}px"></i>`;
  }
  return out;
}

function strip(d: HomeData, narrow: boolean): string {
  const now = d.now;
  let a = now - (narrow ? 3 : 6) * H;
  let b = now + (narrow ? 6 : 8) * H;
  const w = d.window;
  if (w) b = Math.min(now + 14 * H, Math.max(b, w.reset + H));
  const x = (t: number) => ((t - a) / (b - a)) * 100;
  const clampX = (t: number) => Math.max(0, Math.min(100, x(t)));
  const peak = narrow ? PEAK_NARROW : PEAK;
  const parts: string[] = [air(a, b, d, x, peak)];
  // the hours: a tick each hour, a number every second (third on a phone), the day's name at midnight
  const step = narrow ? 3 : 2;
  for (let t = Math.ceil(a / H) * H; t < b; t += H) {
    const hour = new Date(t * 1000).getHours();
    const label = hour === 0 ? new Date(t * 1000).toLocaleDateString("en-GB", { weekday: "short" }) :
      hour % step === 0 ? String(hour).padStart(2, "0") : "";
    parts.push(`<span class="hr${hour === 0 ? " mid" : ""}" style="left:${x(t).toFixed(2)}%">${label ? `<b>${label}</b>` : ""}</span>`);
  }
  if (w) {
    const s = clampX(w.start), e = clampX(w.reset);
    parts.push(`<div class="win" style="left:${s.toFixed(2)}%;width:${(e - s).toFixed(2)}%">` +
      `<span>Your 5-hour window, ${esc(w.util)}% used</span></div>`);
    const zs = clampX(w.zoneStart), ze = clampX(w.zoneEnd);
    if (ze > zs) {
      parts.push(`<div class="zone" style="left:${zs.toFixed(2)}%;width:${(ze - zs).toFixed(2)}%" ` +
        `title="Idle runs may start from ${hm(w.zoneStart)} to ${hm(w.zoneEnd)}, up to ${esc(w.stop)}%"></div>`);
      parts.push(`<span class="zl${zs < 22 ? " r" : ""}" style="left:${zs.toFixed(2)}%">idle runs may start ${hm(w.zoneStart)}</span>`);
    }
    if (w.reset < b) parts.push(`<span class="rs" style="left:${x(w.reset).toFixed(2)}%"><b>resets ${hm(w.reset)}</b></span>`);
  }
  let earlier = 0;
  for (const r of d.recent) {
    if (r.end < a) { earlier++; continue; }
    const s = clampX(r.at), e = Math.max(s + 0.5, clampX(Math.min(r.end, now)));
    parts.push(`<i class="run${r.ok ? "" : " bad"}" style="left:${s.toFixed(2)}%;width:${(e - s).toFixed(2)}%" ` +
      `title="${esc(r.when)}: ${esc(r.name)}, ${esc(r.title)}${r.ok ? "" : " (failed)"}"></i>`);
  }
  if (earlier) parts.push(`<span class="ear">${count(earlier)} ${plural(earlier, "run")} before ${hm(a)}</span>`);
  if (d.running) parts.push(`<i class="run live" style="left:${x(now - 600).toFixed(2)}%;width:${(x(now) - x(now - 600)).toFixed(2)}%"></i>`);
  parts.push(`<div class="now" style="left:${x(now).toFixed(2)}%"><span>now ${esc(d.time)}</span></div>`);
  parts.push(orb(d, a, b, x, peak));
  const label = w ? `The hours from ${hm(a)} to ${hm(b)}: your 5-hour window resets at ${hm(w.reset)}, and idle runs may start from ${hm(w.zoneStart)}.`
    : `The hours from ${hm(a)} to ${hm(b)}. No 5-hour window is running.`;
  return `<div class="tn-sky" role="img" aria-label="${esc(label)}">${parts.join("")}</div>`;
}

function earlierCol(d: HomeData): string {
  const rows = d.recent.slice(0, 3).map((r) =>
    `<li class="${r.ok ? "" : "bad"}"><time>${esc(when(r.at, d.now))}</time>` +
    `<span><b>${esc(r.name)}</b> ${esc(r.title)}${r.ok ? "" : ' <span class="badge s-failed">failed</span>'}</span></li>`).join("");
  return `<section class="tn-col tn-earlier"><h2>Earlier</h2>` +
    (rows ? `<ol class="tn-runs">${rows}</ol>` : `<p class="muted">No runs yet.</p>`) +
    `<p class="small"><a href="/activity">All activity ›</a></p></section>`;
}

function nowCol(d: HomeData): string {
  const n = d.needs.length;
  const head = n ? `${count(n)} ${plural(n, "thing needs", "things need")} you` : "Nothing needs you";
  const items = d.needs.map((x) => `<li class="${esc(x.cls)}">${x.html}</li>`).join("");
  return `<section class="tn-col tn-now"><h2>${head}</h2>` +
    (d.paused ? `<p class="tn-paused"><b>Paused.</b> No idle runs start until you press “Paused: resume” in the side panel.</p>` : "") +
    (d.running ? `<div class="tn-running">${d.running.html}</div>` : "") +
    (items ? `<ul class="tn-needs">${items}</ul>` : `<p class="muted">Add an idea below, or come back later.</p>`) +
    `<div class="tn-slot"></div></section>`;
}

function nextCol(d: HomeData): string {
  const rows = d.tasks.map((t, i) =>
    `<li><span class="c" title="About ${esc(t.cost)}% of a 5-hour window">${esc(t.cost)}%</span>` +
    `<span><b>${esc(t.name)}</b> <span title="${esc(t.full)}">${esc(t.title)}</span></span>` +
    (i === 0 && d.run ? `<div class="go">${d.run}</div>` : "") + `</li>`).join("");
  const note = d.working ? "A run is working right now; “Do it now” comes back when it has finished." : d.doNote;
  return `<section class="tn-col tn-next"><h2>Next</h2><p class="tn-chance">${esc(d.chance)}</p>` +
    (rows ? `<ol class="tn-queue">${rows}</ol><p class="muted small">${esc(note)}</p>`
      : `<p class="muted">Nothing waiting. Add an idea, or approve a proposal.</p>`) + `</section>`;
}

export const tonight: Look = {
  render(d, view, compose) {
    const narrow = view.clientWidth < 640;
    const page = el(`<div class="tn">${strip(d, narrow)}<div class="tn-cols">${earlierCol(d)}${nowCol(d)}${nextCol(d)}</div></div>`);
    page.querySelector(".tn-slot")!.appendChild(compose);
    view.appendChild(page);
  },
};
