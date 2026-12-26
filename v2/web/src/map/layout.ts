// Where the parts of one board stand (S2 brief, step 78, rules 1 to 5). A pure function of the sizes and the flows,
// so the same map is the same board on every visit.
//
// The parts stand in columns, left to right in the order things flow (a loop is cut where it closes). Between two
// columns there is more than a part's width, and in a column more than half the taller one's height, so there are
// always free lanes for the arrows. The loose look comes from each part's id: how far it sits below the one above.

export interface Size {
  readonly id: string;
  readonly w: number;
  readonly h: number;
  readonly ghost: boolean;                  // outside this board
}

export interface Spot {
  readonly x: number;
  readonly y: number;
}

export interface Flow {
  readonly a: string;
  readonly b: string;
}

export const ACROSS = 264;                  // between columns; rule 2 asks for 252, the rest is air for a label
const TALLEST = 1500;                       // a column that would get taller than this goes on beside it
const GHOSTS_APART = 40;
const LOWER = 150;                          // every other column starts this much lower

/** A small number that is always the same for the same word. */
export function hash(word: string): number {
  let h = 2166136261;
  for (let i = 0; i < word.length; i++) h = Math.imul(h ^ word.charCodeAt(i), 16777619);
  return (h ^ (h >>> 15)) >>> 0;
}

/** For each part the parts it sends to, without the ones that close a loop. */
function forward(ids: readonly string[], flows: readonly Flow[]): { out: Map<string, string[]>; order: string[] } {
  const all = new Map<string, string[]>(ids.map((id) => [id, []]));
  for (const f of flows) if (f.a !== f.b && all.has(f.b)) all.get(f.a)?.push(f.b);
  const out = new Map<string, string[]>(ids.map((id) => [id, []]));
  const state = new Map<string, "open" | "done">();
  const order: string[] = [];
  const visit = (id: string): void => {
    state.set(id, "open");
    for (const next of all.get(id)!) {
      if (state.get(next) === "open") continue;             // back into the chain we are on: the loop is cut here
      out.get(id)!.push(next);
      if (!state.has(next)) visit(next);
    }
    state.set(id, "done");
    order.push(id);
  };
  for (const id of ids) if (!state.has(id)) visit(id);
  return { out, order: order.reverse() };
}

/** The parts of the board in columns: by flow, and those nothing flows to or from where there is room. */
function columns(nodes: readonly Size[], flows: readonly Flow[]): Size[][] {
  const ids = nodes.map((s) => s.id);
  const byId = new Map(nodes.map((s) => [s.id, s]));
  const { out, order } = forward(ids, flows);
  const layer = new Map<string, number>(ids.map((id) => [id, 0]));
  const before = new Map<string, string[]>(ids.map((id) => [id, []]));
  for (const id of order) {
    for (const next of out.get(id)!) {
      layer.set(next, Math.max(layer.get(next)!, layer.get(id)! + 1));
      before.get(next)!.push(id);
    }
  }
  const wired = new Set<string>();
  for (const [id, nexts] of out) for (const next of nexts) wired.add(id).add(next);

  const most = Math.max(2, Math.ceil(Math.sqrt(nodes.length / 1.6)));
  const tall = (column: readonly Size[]): number => column.reduce((sum, s) => sum + s.h * 1.5, 0);
  const full = (column: readonly Size[], next: Size): boolean => column.length >= most || tall(column) + next.h > TALLEST;
  const cols: Size[][] = [];
  const height = new Map<string, number>();                 // how far down its column a part is, to order the next one
  const layers = Math.max(0, ...layer.values()) + 1;
  for (let k = 0; k < layers; k++) {
    const here = ids.filter((id) => wired.has(id) && layer.get(id) === k);
    // Next to what feeds it: fewer arrows cross.
    const wish = new Map(here.map((id, n) => {
      const from = before.get(id)!;
      return [id, from.length === 0 ? n : from.reduce((sum, f) => sum + height.get(f)!, 0) / from.length];
    }));
    here.sort((a, b) => wish.get(a)! - wish.get(b)!);
    let column: Size[] = [];
    for (const id of here) {
      const s = byId.get(id)!;
      if (column.length > 0 && full(column, s)) {
        cols.push(column);
        column = [];
      }
      height.set(id, column.length);
      column.push(s);
    }
    if (column.length > 0) cols.push(column);
  }
  for (const s of nodes) {
    if (wired.has(s.id)) continue;
    let best: Size[] | undefined;
    for (const column of cols) if (!full(column, s) && (best === undefined || tall(column) < tall(best))) best = column;
    if (best === undefined) cols.push([s]);
    else best.push(s);
  }
  return cols;
}

/** The top left corner of every part. `moved`: where the user put some; they stand there, the others as if not. */
export function place(sizes: readonly Size[], flows: readonly Flow[], moved: Readonly<Record<string, Spot>> = {}): ReadonlyMap<string, Spot> {
  const spots = new Map<string, Spot>();
  const taken = new Set<number>();                          // no two parts of a board at exactly the same height
  const own = (y: number): number => {
    let at = y;
    while (taken.has(Math.round(at))) at += 3;
    taken.add(Math.round(at));
    return at;
  };
  const nodes = sizes.filter((s) => !s.ghost);
  const cols = columns(nodes, flows);
  const scatter = (s: Size): number => hash(s.id) % 46;
  const gaps = cols.map((column) => column.map((s, n) => (n === 0 ? 0 : Math.max(s.h, column[n - 1]!.h) / 2 + 22 + scatter(s))));
  const heights = cols.map((column, c) => column.reduce((sum, s, n) => sum + s.h + gaps[c]![n]!, 0));
  const highest = Math.max(0, ...heights);
  let x = 0;
  cols.forEach((column, c) => {
    // Short columns sit towards the middle, and every other one hangs lower: not a grid.
    let y = (highest - heights[c]!) * 0.4 + (c % 2 === 1 ? LOWER : 0) + hash(column[0]!.id) % 40;
    column.forEach((s, n) => {
      y = own(y + gaps[c]![n]!);
      spots.set(s.id, { x, y });
      y += s.h;
    });
    x += Math.max(...column.map((s) => s.w)) + ACROSS;
  });

  // Outside the board: what only sends in stands on the left, the rest on the right.
  const sends = new Set(flows.map((f) => f.a));
  const gets = new Set(flows.map((f) => f.b));
  const ghosts = sizes.filter((s) => s.ghost);
  const left = ghosts.filter((s) => sends.has(s.id) && !gets.has(s.id));
  const right = ghosts.filter((s) => !left.includes(s));
  const byId = new Map(sizes.map((s) => [s.id, s]));
  const wish = (g: Size): number => {
    const mates = flows.flatMap((f) => (f.a === g.id ? [f.b] : f.b === g.id ? [f.a] : [])).filter((id) => spots.has(id) && !byId.get(id)!.ghost);
    const middles = mates.map((id) => spots.get(id)!.y + byId.get(id)!.h / 2);
    return middles.length === 0 ? 0 : middles.reduce((sum, v) => sum + v, 0) / middles.length - g.h / 2;
  };
  const stand = (list: readonly Size[], at: (g: Size) => number): void => {
    const wished = list.map((g) => ({ g, y: wish(g) + hash(g.id) % 24 })).sort((a, b) => a.y - b.y);
    let low = -Infinity;
    for (const { g, y } of wished) {
      const top = own(Math.max(y, low));
      spots.set(g.id, { x: at(g), y: top });
      low = top + g.h + GHOSTS_APART;
    }
  };
  const widest = Math.max(0, ...left.map((g) => g.w));
  stand(left, (g) => -ACROSS - widest + (widest - g.w));
  stand(right, () => (cols.length === 0 ? 0 : x));

  for (const s of sizes) if (Object.hasOwn(moved, s.id)) spots.set(s.id, { x: moved[s.id]!.x, y: moved[s.id]!.y });
  return spots;
}
