// One arrow of the board (S2 brief, step 78, rule 6): a smooth curve from the edge of one part to the edge of the
// other that goes through no part, with a place on it for its words. Pure arithmetic.
//
// First the simple S-curve. Only if a part is in its way, or its words would cover one, it is routed: a shortest
// way with few turns along the free lanes beside and between the parts, with its corners rounded.

import type { Box } from "./camera.ts";
import type { Spot } from "./layout.ts";

export type Rect = Box;

export interface Arrow {
  readonly d: string;                        // one M and one or more C, absolute
  readonly head: string;
  readonly mid: Spot;                        // on the curve, where the words stand
}

export interface Words {
  readonly w: number;
  readonly h: number;
}

type Curve = readonly [Spot, Spot, Spot, Spot];

const ROOM = 36;                             // this much between two parts, and the arrow leaves from the facing sides
const NEAR = 10;                             // a simple curve keeps this far from other parts
const LANES = [18, 5];                       // how far a routed arrow keeps from parts; the second when the first finds no way
const TURN = 60;                             // a turn costs as much as this many pixels
const APART = 20;                            // each arrow of a pair moves this far from the middle
const BACKWARD = 30;                         // an arrow that runs back doesn't meet the ones that run forward
const STEP = 24;                             // a shorter step next to an end is straightened

/** The four ways: right, down, left, up. */
const WAYS = [[1, 0], [0, 1], [-1, 0], [0, -1]] as const;
type Way = 0 | 1 | 2 | 3;

interface Port {
  readonly p: Spot;
  readonly way: Way;                          // out of the part
}

const clamp = (v: number, low: number, high: number): number => Math.max(low, Math.min(high, v));
const along = (p: Spot, way: Way, far: number): Spot => ({ x: p.x + WAYS[way][0] * far, y: p.y + WAYS[way][1] * far });

function port(r: Rect, way: Way, off: number): Port {
  const level = way === 0 || way === 2;
  const most = Math.max(0, (level ? r.h : r.w) / 2 - 12);
  const by = clamp(off, -most, most);
  const p = level ? { x: way === 0 ? r.x + r.w : r.x, y: r.y + r.h / 2 + by } : { x: r.x + r.w / 2 + by, y: way === 1 ? r.y + r.h : r.y };
  return { p, way };
}

/** The sides that face each other: left and right when there is room between them across, else top and bottom. */
function ports(from: Rect, to: Rect, lane: number): [Port, Port] {
  const right = to.x - (from.x + from.w);
  const left = from.x - (to.x + to.w);
  const down = to.y - (from.y + from.h);
  const up = from.y - (to.y + to.h);
  let way: Way;
  if (right >= ROOM) way = 0;
  else if (left >= ROOM) way = 2;
  else if (down >= 12) way = 1;
  else if (up >= 12) way = 3;
  else {
    const dx = to.x + to.w / 2 - from.x - from.w / 2;
    const dy = to.y + to.h / 2 - from.y - from.h / 2;
    way = Math.abs(dx) >= Math.abs(dy) ? (dx >= 0 ? 0 : 2) : (dy >= 0 ? 1 : 3);
  }
  const off = lane !== 0 ? lane * APART : way >= 2 ? BACKWARD : 0;
  return [port(from, way, off), port(to, ((way + 2) % 4) as Way, off)];
}

// ---- curves ----------------------------------------------------------------------------------------

function at([a, b, c, d]: Curve, t: number): Spot {
  const u = 1 - t;
  return { x: u * u * u * a.x + 3 * u * u * t * b.x + 3 * u * t * t * c.x + t * t * t * d.x,
    y: u * u * u * a.y + 3 * u * u * t * b.y + 3 * u * t * t * c.y + t * t * t * d.y };
}

const far = (a: Spot, b: Spot): number => Math.hypot(a.x - b.x, a.y - b.y);

/** Points all along the curves, about `step` apart. */
function points(curves: readonly Curve[], step: number): Spot[] {
  const out: Spot[] = [];
  curves.forEach((curve, k) => {
    const long = far(curve[0], curve[1]) + far(curve[1], curve[2]) + far(curve[2], curve[3]);
    const n = clamp(Math.ceil(long / step) || 1, 16, 400);
    for (let i = k === 0 ? 0 : 1; i <= n; i++) out.push(at(curve, i / n));
  });
  return out;
}

const num = (v: number): string => (Number.isFinite(v) ? String(Math.round(v * 100) / 100) : "0");
const pair = (p: Spot): string => `${num(p.x)},${num(p.y)}`;

function path(curves: readonly Curve[]): string {
  return `M${pair(curves[0]![0])}` + curves.map(([, b, c, d]) => `C${pair(b)} ${pair(c)} ${pair(d)}`).join("");
}

/** The curves of a path this module wrote. */
function parse(d: string): Curve[] {
  const n = d.split(/[MC, ]+/).filter((piece) => piece !== "").map(Number);
  const out: Curve[] = [];
  let from = { x: n[0]!, y: n[1]! };
  for (let i = 2; i + 5 < n.length; i += 6) {
    const to = { x: n[i + 4]!, y: n[i + 5]! };
    out.push([from, { x: n[i]!, y: n[i + 1]! }, { x: n[i + 2]!, y: n[i + 3]! }, to]);
    from = to;
  }
  return out;
}

/** The head of an arrow that arrives at `tip` going `dx, dy`. */
function headAt(tip: Spot, dx: number, dy: number): string {
  const long = Math.hypot(dx, dy) || 1;
  const ux = dx / long;
  const uy = dy / long;
  const back = { x: tip.x - ux * 10, y: tip.y - uy * 10 };
  return `M${pair(tip)}L${pair({ x: back.x - uy * 5.5, y: back.y + ux * 5.5 })}L${pair({ x: back.x + uy * 5.5, y: back.y - ux * 5.5 })}Z`;
}

/** The head at the start of an arrow's path, for one that goes both ways. */
export function tailHead(d: string): string {
  const [first] = parse(d);
  if (first === undefined) return "";
  const [a, b] = first;
  return headAt(a, a.x - b.x, a.y - b.y);
}

/** How long the path is, about. */
export function length(d: string): number {
  const all = points(parse(d), 20);
  return all.reduce((sum, p, n) => (n === 0 ? 0 : sum + far(p, all[n - 1]!)), 0);
}

/** Points along the path, for whoever keeps words off it. */
export function pointsOf(d: string): readonly Spot[] {
  return points(parse(d), 12);
}

// ---- the words -------------------------------------------------------------------------------------

const overlap = (a: Rect, b: Rect, more: number): number =>
  Math.max(0, Math.min(a.x + a.w, b.x + b.w + more) - Math.max(a.x, b.x - more))
  * Math.max(0, Math.min(a.y + a.h, b.y + b.h + more) - Math.max(a.y, b.y - more));

interface Found {
  readonly spot: Spot;
  readonly clear: boolean;                    // covers no part
}

/** The place on the points for a box of words: on no part, then off other words and lines, then near the middle. */
function words(all: readonly Spot[], size: Words, parts: readonly Rect[], taken: readonly Rect[], lines: readonly Spot[]): Found {
  const run = [0];
  for (let i = 1; i < all.length; i++) run.push(run[i - 1]! + far(all[i]!, all[i - 1]!));
  const half = run[run.length - 1]! / 2;
  const boxAt = (p: Spot): Rect => ({ x: p.x - size.w / 2, y: p.y - size.h / 2, w: size.w, h: size.h });
  let best: Spot = all[0]!;
  let cost = Infinity;
  let clear = false;
  for (let i = 0; i < all.length; i++) {
    // Rounded as the answer is written, so that the box that was tried is the box that is drawn.
    const p = { x: Math.round(all[i]!.x * 100) / 100, y: Math.round(all[i]!.y * 100) / 100 };
    const box = boxAt(p);
    let covered = 0;
    let close = 0;
    for (const r of parts) {
      covered += overlap(box, r, 0);
      close += overlap(box, r, 4);
    }
    let here = covered * 1e6 + close * 10 + Math.abs(run[i]! - half);
    if (here >= cost) continue;
    for (const r of taken) here += overlap(box, r, 3) * 20;
    for (const q of lines) if (q.x > box.x && q.x < box.x + box.w && q.y > box.y && q.y < box.y + box.h) here += 30;
    if (here < cost) {
      cost = here;
      best = p;
      clear = covered === 0;
    }
  }
  return { spot: best, clear };
}

/** Another place for an arrow's words: off the parts, the other words and the other arrows. */
export function spotOn(d: string, size: Words, parts: readonly Rect[], taken: readonly Rect[], lines: readonly Spot[]): Spot {
  return words(points(parse(d), 6), size, parts, taken, lines).spot;
}

// ---- the way around --------------------------------------------------------------------------------

/** The lines of the grid: the lanes beside every part, the middle of every gap, and the two ends. */
function lanes(spans: readonly (readonly [number, number])[], keep: number, ends: readonly number[]): { at: number[]; hugs: boolean[] } {
  const found: { v: number; rank: number }[] = ends.map((v) => ({ v, rank: 0 }));
  const sorted = [...spans].sort((a, b) => a[0] - b[0]);
  let reach = sorted[0]![1];
  for (const [low, high] of sorted) {
    if (low > reach) found.push({ v: (reach + low) / 2, rank: 1 });
    reach = Math.max(reach, high);
    found.push({ v: low - keep, rank: 2 }, { v: high + keep, rank: 2 });
  }
  found.sort((a, b) => a.rank - b.rank);
  const used: { v: number; rank: number }[] = [];
  for (const line of found) if (used.every((u) => Math.abs(u.v - line.v) >= (line.rank === 0 ? 0.01 : 2))) used.push(line);
  used.sort((a, b) => a.v - b.v);
  return { at: used.map((u) => u.v), hugs: used.map((u) => u.rank === 2) };
}

/** A heap of states by their cost. */
class Queue {
  private readonly items: [number, number][] = [];
  get size(): number {
    return this.items.length;
  }
  push(cost: number, state: number): void {
    const items = this.items;
    let i = items.length;
    items.push([cost, state]);
    while (i > 0) {
      const up = (i - 1) >> 1;
      if (items[up]![0] <= cost) break;
      items[i] = items[up]!;
      i = up;
    }
    items[i] = [cost, state];
  }
  pop(): number {
    const items = this.items;
    const top = items[0]![1];
    const last = items.pop()!;
    if (items.length > 0) {
      let i = 0;
      for (;;) {
        let low = 2 * i + 1;
        if (low >= items.length) break;
        if (low + 1 < items.length && items[low + 1]![0] < items[low]![0]) low++;
        if (items[low]![0] >= last[0]) break;
        items[i] = items[low]!;
        i = low;
      }
      items[i] = last;
    }
    return top;
  }
}

/** The corners of the cheapest way from one port to the other that stays `keep` away from every part, or null. */
function route(a: Port, b: Port, parts: readonly Rect[], keep: number): Spot[] | null {
  const s = along(a.p, a.way, keep);
  const e = along(b.p, b.way, keep);
  const arrive = (b.way + 2) % 4;
  const xl = lanes(parts.map((r) => [r.x, r.x + r.w] as const), keep, [s.x, e.x]);
  const yl = lanes(parts.map((r) => [r.y, r.y + r.h] as const), keep, [s.y, e.y]);
  const xs = xl.at;
  const ys = yl.at;
  const nx = xs.length;
  const ny = ys.length;
  // Which pieces of the grid run through a part: `level` to the right of a crossing, `upright` below it.
  const level = new Uint8Array(nx * ny);
  const upright = new Uint8Array(nx * ny);
  const first = (list: readonly number[], v: number): number => {
    let low = 0;
    let high = list.length;
    while (low < high) {
      const middle = (low + high) >> 1;
      if (list[middle]! > v) high = middle;
      else low = middle + 1;
    }
    return low;
  };
  const E = 0.01;
  for (const r of parts) {
    const left = r.x - keep + E;
    const right = r.x + r.w + keep - E;
    const top = r.y - keep + E;
    const bottom = r.y + r.h + keep - E;
    for (let j = first(ys, top); j < ny && ys[j]! < bottom; j++) {
      for (let i = Math.max(0, first(xs, left) - 1); i < nx - 1 && xs[i]! < right; i++) if (xs[i + 1]! > left) level[j * nx + i] = 1;
    }
    for (let i = first(xs, left); i < nx && xs[i]! < right; i++) {
      for (let j = Math.max(0, first(ys, top) - 1); j < ny - 1 && ys[j]! < bottom; j++) if (ys[j + 1]! > top) upright[j * nx + i] = 1;
    }
  }
  const index = (list: readonly number[], v: number): number => {
    let best = 0;
    for (let i = 1; i < list.length; i++) if (Math.abs(list[i]! - v) < Math.abs(list[best]! - v)) best = i;
    return best;
  };
  const si = index(xs, s.x);
  const sj = index(ys, s.y);
  const ei = index(xs, e.x);
  const ej = index(ys, e.y);

  const cost = new Float64Array(nx * ny * 4).fill(Infinity);
  const came = new Int32Array(nx * ny * 4).fill(-1);
  const queue = new Queue();
  const begin = (sj * nx + si) * 4 + a.way;
  cost[begin] = 0;
  queue.push(0, begin);
  let goal = -1;
  let goalCost = Infinity;
  const done = new Uint8Array(nx * ny * 4);
  while (queue.size > 0) {
    const state = queue.pop();
    if (done[state] === 1) continue;
    done[state] = 1;
    const node = state >> 2;
    const way = state & 3;
    const i = node % nx;
    const j = (node - i) / nx;
    const sofar = cost[state]!;
    if (sofar + Math.abs(xs[i]! - e.x) + Math.abs(ys[j]! - e.y) >= goalCost) break;
    if (i === ei && j === ej && way !== (arrive + 2) % 4) {
      const total = sofar + (way === arrive ? 0 : TURN);
      if (total < goalCost) {
        goalCost = total;
        goal = state;
      }
      continue;
    }
    for (let next = 0; next < 4; next++) {
      if (next === (way + 2) % 4) continue;                // no turning back
      const ni = i + WAYS[next as Way][0];
      const nj = j + WAYS[next as Way][1];
      if (ni < 0 || nj < 0 || ni >= nx || nj >= ny) continue;
      const blocked = next === 0 ? level[node] : next === 2 ? level[node - 1] : next === 1 ? upright[node] : upright[node - nx];
      if (blocked === 1) continue;
      // The middle of a gap is better than the lane along a part.
      const hugging = next % 2 === 0 ? yl.hugs[j] : xl.hugs[i];
      const step = (Math.abs(xs[ni]! - xs[i]!) + Math.abs(ys[nj]! - ys[j]!)) * (hugging === true ? 1.15 : 1) + (next === way ? 0 : TURN);
      const to = (nj * nx + ni) * 4 + next;
      if (sofar + step < cost[to]!) {
        cost[to] = sofar + step;
        came[to] = state;
        queue.push(sofar + step + Math.abs(xs[ni]! - e.x) + Math.abs(ys[nj]! - e.y), to);
      }
    }
  }
  if (goal < 0) return null;
  const way: Spot[] = [];
  for (let state = goal; state >= 0; state = came[state]!) {
    const node = state >> 2;
    way.unshift({ x: xs[node % nx]!, y: ys[Math.floor(node / nx)]! });
  }
  // The corners only: no point twice, none in the middle of a straight piece.
  const corners: Spot[] = [];
  for (const p of [a.p, ...way, b.p]) {
    if (corners.length > 0 && far(corners[corners.length - 1]!, p) < 1) {
      if (p === b.p) corners[corners.length - 1] = p;
      continue;
    }
    const n = corners.length;
    if (n >= 2) {
      const [u, v] = [corners[n - 2]!, corners[n - 1]!];
      if (Math.abs((v.x - u.x) * (p.y - v.y) - (v.y - u.y) * (p.x - v.x)) < 0.5) corners.pop();
    }
    corners.push(p);
  }
  return corners;
}

/** A small step right after an end looks like a fault: the end slides along its side instead, if the way stays free. */
function unstep(corners: Spot[], own: Rect, others: readonly Rect[], keep: number): Spot[] {
  const [p, a, b, c] = corners;
  if (p === undefined || a === undefined || b === undefined || c === undefined || far(a, b) >= STEP) return corners;
  const level = Math.abs(a.y - p.y) < 0.5;
  // Only a step: the run after it goes the same way as the run before it.
  if (level ? Math.abs(c.y - b.y) > 0.5 || (c.x - b.x) * (a.x - p.x) <= 0 : Math.abs(c.x - b.x) > 0.5 || (c.y - b.y) * (a.y - p.y) <= 0) return corners;
  const moved = level ? { x: p.x, y: b.y } : { x: b.x, y: p.y };
  const onSide = level ? moved.y >= own.y + 8 && moved.y <= own.y + own.h - 8 : moved.x >= own.x + 8 && moved.x <= own.x + own.w - 8;
  const free = others.every((r) => !(Math.max(moved.x, c.x) > r.x - keep + 1 && Math.min(moved.x, c.x) < r.x + r.w + keep - 1
    && Math.max(moved.y, c.y) > r.y - keep + 1 && Math.min(moved.y, c.y) < r.y + r.h + keep - 1));
  if (!onSide || !free) return corners;
  // `c` is where the run ends: a corner, or the other end itself.
  return [moved, ...corners.slice(3)];
}

/** The corners with each one rounded: straight pieces and quarter turns that meet without a corner. */
function rounded(corners: readonly Spot[], most: number): Curve[] {
  const out: Curve[] = [];
  const toward = (p: Spot, q: Spot, by: number): Spot => {
    const long = far(p, q) || 1;
    return { x: p.x + ((q.x - p.x) * by) / long, y: p.y + ((q.y - p.y) * by) / long };
  };
  const straight = (p: Spot, q: Spot): void => {
    if (far(p, q) > 0.5) out.push([p, toward(p, q, far(p, q) / 3), toward(q, p, far(p, q) / 3), q]);
  };
  let from = corners[0]!;
  for (let i = 1; i < corners.length - 1; i++) {
    const [before, corner, after] = [corners[i - 1]!, corners[i]!, corners[i + 1]!];
    const in_ = far(before, corner) / (i === 1 ? 1 : 2);
    const on = far(corner, after) / (i === corners.length - 2 ? 1 : 2);
    const r = Math.min(most, in_, on);
    const start = toward(corner, before, r);
    const end = toward(corner, after, r);
    straight(from, start);
    out.push([start, toward(start, corner, r * 0.55), toward(end, corner, r * 0.55), end]);
    from = end;
  }
  straight(from, corners[corners.length - 1]!);
  return out;
}

// ---- the arrow -------------------------------------------------------------------------------------

function simple(a: Port, b: Port): Curve {
  const gap = a.way % 2 === 0 ? Math.abs(b.p.x - a.p.x) : Math.abs(b.p.y - a.p.y);
  const pull = Math.max(40, gap * 0.45);
  return [a.p, along(a.p, a.way, pull), along(b.p, b.way, pull), b.p];
}

const within = (p: Spot, r: Rect, more: number): boolean => p.x > r.x - more && p.x < r.x + r.w + more && p.y > r.y - more && p.y < r.y + r.h + more;

function drawn(curves: readonly Curve[], mid: Spot): Arrow {
  const last = curves[curves.length - 1]!;
  const [, , c, d] = last;
  return { d: path(curves), head: headAt(d, d.x - c.x, d.y - c.y), mid };
}

export function arrow(from: Rect, to: Rect, others: readonly Rect[], lane: -1 | 0 | 1, label: Words): Arrow {
  const [a, b] = ports(from, to, lane);
  const parts = [from, to, ...others];
  const direct = [simple(a, b)];
  const straight = points(direct, 5);
  const free = straight.every((p) => !within(p, from, -1) && !within(p, to, -1) && others.every((r) => !within(p, r, NEAR)));
  const here = words(straight, label, parts, [], []);
  if (free && here.clear) return drawn(direct, here.spot);
  for (const keep of LANES) {
    let corners = route(a, b, parts, keep);
    if (corners === null || corners.length < 2) continue;
    corners = unstep(corners, from, parts.filter((r) => r !== from), keep);
    corners = unstep([...corners].reverse(), to, parts.filter((r) => r !== to), keep).reverse();
    const curves = rounded(corners, keep * 1.8);
    if (curves.length === 0) continue;
    return drawn(curves, words(points(curves, 5), label, parts, [], []).spot);
  }
  return drawn(direct, here.spot);              // parts lie on each other: there is no way around
}
