// Parts several pages share.

import { el, type Act, type Tree } from "./dom.ts";

export const HUES: readonly string[] = ["cobalt", "pink", "sun", "mint", "grape", "tangerine", "sky", "lime"];
const LETTER = /[\p{L}\p{N}\p{Extended_Pictographic}]/u;

/** A moon lit as far as f, as v1's looks draw it; null: nothing builds it, a dashed outline. */
export function moon(f: number | null, r: number, cls?: string): Tree {
  const c = r + 1.5;
  const w = 2 * r + 3;
  let lit: Tree | null = null;
  if (f !== null && f >= 1) {
    lit = el("circle", { cx: c, cy: c, r, class: "lit" });
  } else if (f !== null && f > 0) {
    const rx = r * Math.abs(1 - 2 * f);
    const side = f > 0.5 ? 1 : 0;
    lit = el("path", { class: "lit", d: `M${c} ${c - r}A${r} ${r} 0 0 1 ${c} ${c + r}A${rx.toFixed(2)} ${r} 0 0 ${side} ${c} ${c - r}z` });
  }
  const names = ["moon", f === null ? "none" : "", cls ?? ""].filter((n) => n !== "").join(" ");
  return el("svg", { class: names, viewBox: `0 0 ${w} ${w}`, width: w, height: w, "aria-hidden": "true" },
    el("circle", { cx: c, cy: c, r, class: "disc" }), lit);
}

/** An app's cover until its drawing comes: the first letters of its title on its own colour. */
export function cover(a: { name: string; title: string; hue: string }): Tree {
  const shown = a.title.trim() === "" ? a.name : a.title;
  const letters = shown.split(/\s+/).map((word) => LETTER.exec(word)?.[0]).filter((l) => l !== undefined).slice(0, 2);
  return el("div", { class: "cover", "data-hue": HUES.includes(a.hue) ? a.hue : "cobalt" },
    el("span", { class: "letters", "aria-hidden": "true" }, letters.join("").toUpperCase()),
    el("h3", null, shown));
}

/** A box to write in and its button: sent as `act`, the words as the field `text`. */
export function messageBox(b: { act: Act; label: string; hint: string; send: string }): Tree {
  // Two boxes are the same only if all but the page's hash is: words typed for one never move to the other.
  const rest = Object.entries(b.act.fields).filter(([name]) => name !== "h");
  const id = "box-" + encodeURIComponent(JSON.stringify([b.act.action, b.act.target, rest]));
  return el("form", { class: "composer", key: id, act: b.act },
    el("label", { for: id }, b.label),
    el("textarea", { id, name: "text", rows: 2, placeholder: b.hint }),
    el("button", { type: "submit", class: "btn main" }, b.send));
}
