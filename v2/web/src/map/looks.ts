// The looks of the map: what one is, what the stage gives it, and the table they register themselves in.
// A look that isn't there, or throws, is the plain one (the stage sees to it).

import type { Box, Cam, Limits } from "./camera.ts";
import type { Model, Place } from "./model.ts";

export const LOOKS: ReadonlyArray<readonly [string, string]> = [["board", "Board colours"], ["calm", "Rooms colours"], ["palace", "Mind palace"]];
export const DEFAULT_LOOK = "board";

export interface Size {
  readonly w: number;
  readonly h: number;
}

/** A key press, as the stage needs it. */
export interface Key {
  readonly key: string;
  readonly target: EventTarget | null;
  preventDefault(): void;
  readonly ctrlKey?: boolean;
  readonly metaKey?: boolean;
  readonly altKey?: boolean;
}

/** What the map needs of the browser. Each `on…` answers the function that ends it. */
export interface Tools {
  readonly doc: Document;
  readonly reduced: boolean;                                   // the system asks for less motion
  here(): string;
  push(url: string): void;
  onBack(fn: () => void): () => void;
  onKey(fn: (e: Key) => void): () => void;
  onSize(fn: () => void): () => void;                          // the window is another size, and still
  act(action: string, target: string, fields: Readonly<Record<string, unknown>>): Promise<boolean>;
  load(name: string): string | null;                           // what this browser remembers
  save(name: string, value: string): void;
  size(element: Element): Size;
  area(): Size;                                                // of the view
  frame(fn: (now: number) => void): number;
  later(ms: number, fn: () => void): void;
}

/** The stage's pointer camera over the view, moving the world. */
export interface Pan {
  readonly cam: Cam;
  area(): Box;                                                 // the part of the view that the bar, dock and card leave free
  set(cam: Cam): void;
  fly(cam: Cam, ms: number): void;
  zoom(factor: number): void;                                  // about the middle of the free area
  readonly moved: boolean;                                     // the last press was a drag
}

export interface LookApi {
  readonly model: Model;                                       // the latest one
  readonly view: HTMLElement;
  readonly world: HTMLElement;
  go(place: Place): void;
  place(): Place;
  depth(): number;                                             // the slider
  hint(): void;                                                // the hint has been read: it goes
  readonly tools: Tools;
  camera: { zoom(factor: number): void } | null;               // the look sets it, for the buttons and keys
  pan(limits: Limits, edge?: () => Box): Pan;                  // edge: the box your hand can't leave, nor zoom out of
}

export interface Look {
  readonly hint: string;
  show(place: Place, animate: boolean): void;
  home(): void;
  update(model: Model): void;
  close(): void;
}

export type Make = (api: LookApi) => Look;

const made = new Map<string, Make>();

export function register(name: string, make: Make): void {
  made.set(name, make);
}

export function lookNamed(name: string): Make | undefined {
  return made.get(name);
}
