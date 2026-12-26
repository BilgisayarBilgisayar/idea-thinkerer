// The camera as arithmetic (v1's Camera): a place on screen is world * k + (x, y). Every number stays finite,
// also for an empty box or area.

export interface Point {
  readonly x: number;
  readonly y: number;
}

export interface Box extends Point {
  readonly w: number;
  readonly h: number;
}

export interface Cam extends Point {
  readonly k: number;
}

export interface Limits {
  readonly min: number;
  readonly max: number;
  readonly pad?: number;                    // left free around a fitted box; 30
  readonly maxK?: number;                   // how close a fit may come; max
}

const clamp = (v: number, low: number, high: number): number => Math.max(low, Math.min(high, v));
const finite = (v: number, else_: number): number => (Number.isFinite(v) ? v : else_);

/** The camera that shows the box whole and in the middle of the area, as close as the limits let it. */
export function fit(box: Box, area: Box, limits: Limits): Cam {
  const pad = limits.pad ?? 30;
  const most = Math.min(limits.maxK ?? limits.max, limits.max);
  const times = (room: number, size: number): number => (size > 0 ? (room - 2 * pad) / size : most);
  const k = clamp(finite(Math.min(times(area.w, box.w), times(area.h, box.h), most), most), limits.min, limits.max);
  return {
    k,
    x: finite(area.x + (area.w - box.w * k) / 2 - box.x * k, 0),
    y: finite(area.y + (area.h - box.h * k) / 2 - box.y * k, 0),
  };
}

/** Closer or further, with the place under `point` staying where it is. */
export function zoomAt(cam: Cam, point: Point, factor: number, limits: { readonly min: number; readonly max: number }): Cam {
  const k = clamp(finite(cam.k * factor, cam.k), limits.min, limits.max);
  const times = finite(k / cam.k, 1);
  return { k, x: finite(point.x - (point.x - cam.x) * times, cam.x), y: finite(point.y - (point.y - cam.y) * times, cam.y) };
}

/** The place in the world under a point of the view. */
export function toWorld(cam: Cam, point: Point): Point {
  return { x: (point.x - cam.x) / cam.k, y: (point.y - cam.y) / cam.k };
}

/** The camera a share `u` of the way from one to another: the middle of the area travels, the zoom grows evenly. */
export function glide(from: Cam, to: Cam, area: Box, u: number): Cam {
  const share = clamp(finite(u, 1), 0, 1);
  const eased = share < 0.5 ? 4 * share ** 3 : 1 - (-2 * share + 2) ** 3 / 2;
  const middle = { x: area.x + area.w / 2, y: area.y + area.h / 2 };
  const a = toWorld(from, middle);
  const b = toWorld(to, middle);
  const k = finite(from.k * (to.k / from.k) ** eased, to.k);
  return {
    k,
    x: finite(middle.x - (a.x + (b.x - a.x) * eased) * k, to.x),
    y: finite(middle.y - (a.y + (b.y - a.y) * eased) * k, to.y),
  };
}

/** A mouse whose button was let go where nobody heard it: outside the map, before the press had become a drag. */
export const letGo = (e: PointerEvent): boolean => e.pointerType === "mouse" && e.buttons === 0;
