// The app's page. So far only its map (the Map tab); step 75 builds the rest around it. The map's code and styles
// are loaded here, when there is a map to show, and the browser's side of `Tools` is made here.

import { address } from "../address.ts";
import type { App, Island, Page } from "../app.ts";
import { el, mount } from "../dom.ts";
import type { Stage, Tools } from "../map/stage.ts";
import type { MapView } from "../views.ts";

export interface AppView {
  readonly map?: MapView;
}

const STILL = 120;                                            // ms without another size before the map is drawn again

function listen<E extends Event>(on: EventTarget, type: string, fn: (e: E) => void): () => void {
  const listener = (e: Event): void => fn(e as E);
  on.addEventListener(type, listener);
  return () => on.removeEventListener(type, listener);
}

function browser(app: App, host: Element): Tools {
  const view = (): DOMRect => (host.querySelector(".mp-stage .view") ?? host).getBoundingClientRect();
  return {
    doc: app.env.doc,
    reduced: matchMedia("(prefers-reduced-motion: reduce)").matches,
    here: app.env.here,
    push: app.env.push,
    onBack: (fn) => listen(window, "popstate", fn),
    onKey: (fn) => listen<KeyboardEvent>(document, "keydown", fn),
    onSize: (fn) => {
      let waiting: ReturnType<typeof setTimeout> | undefined;
      const end = listen(window, "resize", () => {
        clearTimeout(waiting);
        waiting = setTimeout(fn, STILL);
      });
      return () => {
        clearTimeout(waiting);
        end();
      };
    },
    act: app.act,
    load: (name) => {
      try {
        return localStorage.getItem(name);
      } catch {
        return null;                                          // a private window
      }
    },
    save: (name, value) => {
      try {
        localStorage.setItem(name, value);
      } catch { /* a private window */ }
    },
    size: (element) => ({ w: (element as HTMLElement).offsetWidth, h: (element as HTMLElement).offsetHeight }),
    area: () => ({ w: view().width, h: view().height }),
    frame: (fn) => requestAnimationFrame(fn),
    later: (ms, fn) => void setTimeout(fn, ms),
  };
}

function mapIsland(host: Element, first: AppView, app: App): Island<AppView> {
  let data = first.map;
  let stage: Stage | null = null;
  let closed = false;
  // The looks register themselves as they load. The styles come first: a look measures its cards.
  void Promise.all([import("../map/stage.ts"), import("../map/board.ts"), import("../map/palace.ts"),
    app.env.style("map.css"), app.env.style("board.css"), app.env.style("palace.css")]).then(([{ openMap }]) => {
    if (!closed && data !== undefined) stage = openMap(host, data, browser(app, host));
  }).catch(() => {
    if (!closed) mount(host, el("p", null, "The map couldn't be drawn."), app.env.doc);
  });
  return {
    update(view) {
      data = view.map;
      if (data !== undefined) stage?.update(data);
    },
    close() {
      closed = true;
      stage?.close();
    },
  };
}

export const appPage: Page<AppView> = {
  title: (v) => v.map?.title ?? "",
  draw: (v, app) => (v.map !== undefined && address(app.env.here())?.query["tab"] === "map"
    ? el("div", { island: "map" }) : el("p", null, "This page isn't built yet.")),
  islands: { map: mapIsland },
};
