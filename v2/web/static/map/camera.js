// The camera as arithmetic (v1's Camera): a place on screen is world * k + (x, y). Every number stays finite,
// also for an empty box or area.
const clamp = (v, low, high) => Math.max(low, Math.min(high, v));
const finite = (v, else_) => (Number.isFinite(v) ? v : else_);
/** The camera that shows the box whole and in the middle of the area, as close as the limits let it. */
export function fit(box, area, limits) {
    const pad = limits.pad ?? 30;
    const most = Math.min(limits.maxK ?? limits.max, limits.max);
    const times = (room, size) => (size > 0 ? (room - 2 * pad) / size : most);
    const k = clamp(finite(Math.min(times(area.w, box.w), times(area.h, box.h), most), most), limits.min, limits.max);
    return {
        k,
        x: finite(area.x + (area.w - box.w * k) / 2 - box.x * k, 0),
        y: finite(area.y + (area.h - box.h * k) / 2 - box.y * k, 0),
    };
}
/** The whole box, however small that makes it: what "Whole map" shows, and as far out as your hand can go. */
export const entire = (box, area, maxK) => fit(box, area, { min: 0.1, max: maxK });
/** Closer or further, with the place under `point` staying where it is. */
export function zoomAt(cam, point, factor, limits) {
    const k = clamp(finite(cam.k * factor, cam.k), limits.min, limits.max);
    const times = finite(k / cam.k, 1);
    return { k, x: finite(point.x - (point.x - cam.x) * times, cam.x), y: finite(point.y - (point.y - cam.y) * times, cam.y) };
}
/** The camera held to the box: no empty strip wider than `pad` beside a box that is bigger than the area, and a smaller one
    stays whole in it. `from`: where the camera was; what is outside already may stay there, and goes no further. */
export function keep(cam, box, area, pad, from) {
    const hold = (at, was, start, size, first, room) => {
        const ends = [first + pad - start * cam.k, first + room - pad - (start + size) * cam.k, ...(was === undefined ? [] : [was])];
        return finite(clamp(at, Math.min(...ends), Math.max(...ends)), at);
    };
    return { k: cam.k, x: hold(cam.x, from?.x, box.x, box.w, area.x, area.w), y: hold(cam.y, from?.y, box.y, box.h, area.y, area.h) };
}
/** The place in the world under a point of the view. */
export function toWorld(cam, point) {
    return { x: (point.x - cam.x) / cam.k, y: (point.y - cam.y) / cam.k };
}
/** The camera a share `u` of the way from one to another: the middle of the area travels, the zoom grows evenly. */
export function glide(from, to, area, u) {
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
export const letGo = (e) => e.pointerType === "mouse" && e.buttons === 0;
