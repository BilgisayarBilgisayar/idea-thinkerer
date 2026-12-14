// What Home's looks share: the data the server writes (webui.home_data), and small helpers to build the page.

export type Stage = "give" | "write" | "decide" | "build" | "take" | "problem";

export interface Need {
  cls: string;          // "bad" a problem, "warn" a question or a decision, "ok" a finished result, "" a proposal
  html: string;         // the line as the cards show it, links included (written and escaped by the server)
  stage: Stage;
}

export interface Task {
  kind: string;
  name: string;         // "Next build step"
  title: string;        // in a few words
  full: string;
  cost: number;         // percent of a 5-hour window, about
  stage: Stage;
}

export interface Run {
  at: number;           // epoch seconds
  end: number;
  when: string;         // "Mon 22:10"
  kind: string;
  name: string;         // "Build"
  title: string;
  ok: boolean;
  stage: Stage;
}

export interface Window {
  util: number; start: number; reset: number; zoneStart: number; zoneEnd: number; stop: number; own: boolean;
}

export interface Week {
  used: number; pace: number; ceiling: number; whole: boolean; reset: number;
}

export interface HomeData {
  now: number;
  date: string;         // "Monday 14 December"
  time: string;         // "21:40"
  hour: number;
  paused: boolean;
  chance: string;       // when idle runs can next start, in one sentence
  needs: Need[];
  tasks: Task[];
  run: string;          // the "Do it now" form for the first task, or "" while a run works
  working: boolean;
  doNote: string;
  recent: Run[];
  running: { html: string; stage: Stage } | null;   // what runs now, as the side panel says it
  window: Window | null;
  week: Week | null;
  night: [string, string];
}

export interface Look {
  // Draws the look into view. compose is the new idea box: the look puts it where it belongs (moving it,
  // so what you typed stays).
  render(d: HomeData, view: HTMLElement, compose: HTMLElement): void;
}

export function esc(s: unknown): string {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);
}

// An element from HTML the looks write themselves; anything from the data is passed through esc(), except
// the lines and forms the server wrote as HTML (needs, the run button, what's running).
export function el<T extends HTMLElement = HTMLElement>(html: string): T {
  const t = document.createElement("template");
  t.innerHTML = html.trim();
  return t.content.firstElementChild as T;
}

export function hm(ts: number): string {
  const d = new Date(ts * 1000);
  return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
}

export function day(ts: number): string {
  return new Date(ts * 1000).toLocaleDateString("en-GB", { weekday: "short" });
}

// "18:40" today, "Wed 09:10" on another day.
export function when(ts: number, now: number): string {
  const a = new Date(ts * 1000), b = new Date(now * 1000);
  return a.toDateString() === b.toDateString() ? hm(ts) : day(ts) + " " + hm(ts);
}

export function plural(n: number, one: string, many: string = one + "s"): string {
  return n === 1 ? one : many;
}

export const NUMBERS = ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten"];

export function count(n: number): string {
  return n < NUMBERS.length ? NUMBERS[n] : String(n);
}

// A moon lit as far as f (0 to 1), as the app draws its stages: new for an idea, full when done.
export function moon(f: number, r: number, cls = ""): string {
  const c = r + 1.5, w = 2 * r + 3;
  let lit = "";
  if (f >= 1) {
    lit = `<circle cx="${c}" cy="${c}" r="${r}" class="lit"/>`;
  } else if (f > 0) {
    const rx = r * Math.abs(1 - 2 * f), s = f > 0.5 ? 1 : 0;
    lit = `<path class="lit" d="M${c} ${c - r}A${r} ${r} 0 0 1 ${c} ${c + r}A${rx.toFixed(2)} ${r} 0 0 ${s} ${c} ${c - r}z"/>`;
  }
  return `<svg class="moon ${cls}" viewBox="0 0 ${w} ${w}" width="${w}" height="${w}" aria-hidden="true">` +
    `<circle cx="${c}" cy="${c}" r="${r}" class="disc"/>${lit}</svg>`;
}

export function reducedMotion(): boolean {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}
