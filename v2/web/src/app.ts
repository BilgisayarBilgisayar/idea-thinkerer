// The app: which page is shown, what a click and a form do, and the look at the server every 10 seconds
// (S2 brief, step 72, rule 7). The browser comes in through `Env`, so that tests bring their own.

import { address, segment, viewUrl, type Address } from "./address.ts";
import { changed, crossed, el, forget, mount, typed, uncross, type Child, type Typed } from "./dom.ts";
import type { Answer } from "./views.ts";

export type Fields = Readonly<Record<string, unknown>>;

export interface Island<V = unknown> {
  update(view: V): void;
  close(): void;
}

// Written as methods so that a page with a view type of its own is still a `Page`.
type IslandMaker<V> = { make(host: Element, view: V, app: App): Island<V> }["make"];

export interface Page<V = unknown> {
  readonly styles?: readonly string[];
  title(view: V): string;
  draw(view: V, app: App): Child;
  readonly islands?: Record<string, IslandMaker<V>>;
}

export interface Reply {
  readonly ok: boolean;
  readonly status: number;
  json(): Promise<unknown>;
}

export interface Env {
  readonly doc: Document;
  readonly body: Element;
  readonly page: Element;
  readonly side: Element;
  readonly notice: Element;
  readonly offline: HTMLElement;
  readonly token: string;
  here(): string;
  push(url: string): void;
  replace(url: string): void;
  style(name: string): Promise<void> | void;
  onBack(fn: () => void): void;
  every(ms: number, fn: () => void): void;
  theme(t: string): void;
  title(t: string): void;
  arrived?(id: string): void;                               // the place you went to is drawn; id: what its "#..." names, or ""
  fetch(url: string, init?: RequestInit): Promise<Reply>;
}

export interface App {
  start(): Promise<void>;
  go(url: string): Promise<void>;
  moved(url: string): void;                                 // an island shows another place of its page already: its address
  act(action: string, target: string, fields: Fields): Promise<boolean>;
  readonly env: Env;
}

export const POLL = 10_000;
const HOPS = 3;                                             // how often one wish may be sent on
const NOT_DRAWN = "This page couldn't be drawn.";
const NOT_SENT = "Not connected, so this was not sent. What you typed is still here.";
const CROSSED = "This changed while you were writing, so nothing was sent. What you typed is still here: look at the page again and press once more.";
const NOT_READ = "The answer couldn't be read. Look at the page before you press again.";

/** What came back: an answer, words why not, or nothing at all. */
type Came<T> = { kind: "ok"; value: T } | { kind: "no"; words: string; status: number } | { kind: "silent" };

/** An action that was done, while the page doesn't show it yet: its form's words are still in their boxes. */
interface Sent {
  readonly form: Element | null;
  readonly before: readonly Typed[];
}

// a new entry in the history, the one that is there, or the one that is there under the new address
type How = "push" | "stay" | "replace";

const isObject = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const wordOrNull = (v: unknown): boolean => v === null || typeof v === "string";

function isAnswer(v: unknown): v is Answer {
  return isObject(v) && typeof v["page"] === "string" && "view" in v && "side" in v && typeof v["live"] === "string"
    && typeof v["theme"] === "string" && typeof v["token"] === "string" && wordOrNull(v["notice"]) && wordOrNull(v["go"]);
}

/** Another page, or another app's or idea's page, is another identity: it starts empty. */
function identity(a: Address): string {
  return JSON.stringify([a.page, a.page === "app" ? a.query["name"] : a.page === "idea" ? a.query["key"] : null]);
}

/** The same tab of the same page: only there is an island's address another place of what is drawn. */
const sameTab = (a: Address, b: Address): boolean => identity(a) === identity(b) && a.query["tab"] === b.query["tab"];

/** The element and its ancestors, up to but without `top`. */
function upTo(from: Node | null, top: Node): Element[] {
  const found: Element[] = [];
  for (let n = from; n !== null && n !== top; n = n.parentNode) if (n.nodeType === 1) found.push(n as Element);
  return found;
}

function dataFields(element: Element): Fields {
  try {
    const found: unknown = JSON.parse(element.getAttribute("data-fields") ?? "{}");
    return isObject(found) ? found : {};
  } catch {
    return {};
  }
}

/** The named, enabled boxes of a form; a button only when it is the one pressed. */
function formFields(form: Element, submitter: unknown): Record<string, unknown> {
  const fields: Record<string, unknown> = {};
  for (const box of Array.from((form as HTMLFormElement).elements) as HTMLInputElement[]) {
    const off = box.disabled || upTo(box, form).some((n) => n.tagName === "FIELDSET" && n.hasAttribute("disabled"));
    if (box.name === "" || off) continue;
    const type = box.type;
    if (type === "file" || type === "fieldset" || type === "output") continue;
    if (type === "submit" || type === "button" || type === "reset" || type === "image") {
      if (box === submitter) fields[box.name] = box.value;
    } else if (type === "checkbox") {
      fields[box.name] = box.checked;
    } else if (type !== "radio" || box.checked) {
      fields[box.name] = box.value;
    }
  }
  return fields;
}

export function createApp(env: Env, pages: Partial<Record<string, Page>>, side: { draw(side: unknown): Child } | null): App {
  let token = env.token;
  let wish = 0;                       // the latest place you asked for
  let settled = 0;                    // the latest one that has come or failed
  let generation = 0;                 // how many places have been drawn
  let asked = 0;                      // requests sent, so that an older answer never draws over a newer one
  let applied = 0;
  let version: string | null = null;  // the live version of what is drawn
  let shown: { at: Address; url: string } | null = null;
  const places = new Set<string>();   // where the islands of this page have been: they follow Back there themselves
  let owed: Sent[] = [];              // done, but the page is still from before
  let polling = false;
  const sending = new Set<string>();
  const islands = new Map<Element, Island | null>();
  const styled = new Map<string, Promise<void>>();

  const say = (words: string): void => mount(env.notice, words, env.doc);

  function style(name: string): Promise<void> {
    let done = styled.get(name);
    if (done === undefined) {
      done = Promise.resolve(env.style(name)).catch(() => undefined);       // one that doesn't come holds nothing up
      styled.set(name, done);
    }
    return done;
  }

  // ---- asking the server ------------------------------------------------------------------------

  async function ask<T>(url: string, fits: (v: unknown) => v is T, init?: RequestInit): Promise<Came<T>> {
    let reply: Reply;
    try {
      reply = await env.fetch(url, init);
    } catch {
      env.offline.hidden = false;
      return { kind: "silent" };
    }
    env.offline.hidden = true;
    let body: unknown;
    try {
      body = await reply.json();
    } catch {
      return { kind: "no", words: NOT_READ, status: reply.status };
    }
    if (reply.ok && fits(body)) return { kind: "ok", value: body };
    const words = !reply.ok && isObject(body) && typeof body["error"] === "string" ? body["error"] : NOT_READ;
    return { kind: "no", words, status: reply.status };
  }

  const view = (at: Address): Promise<Came<Answer>> => ask(viewUrl(at), isAnswer);

  // ---- drawing ----------------------------------------------------------------------------------

  function closeIslands(keep: ReadonlySet<Element>): void {
    for (const [host, island] of islands) {
      if (keep.has(host)) continue;
      islands.delete(host);
      places.clear();
      try {
        island?.close();
      } catch { /* a page's own code */ }
    }
  }

  function clearPage(): void {
    closeIslands(new Set());
    mount(env.page, [], env.doc);
  }

  function problem(words: string): void {
    clearPage();
    mount(env.page, el("div", { class: "problem" }, el("p", null, words), el("p", null, el("a", { href: "/" }, "Home"))), env.doc);
    env.title("");
  }

  function drawIslands(page: Page, data: unknown): void {
    const found = new Set<Element>();
    const walk = (node: Node): void => {
      for (const child of Array.from(node.childNodes)) {
        if (child.nodeType !== 1) continue;
        const element = child as Element;
        const name = element.getAttribute("data-island");
        if (name === null) {
          walk(element);
          continue;
        }
        found.add(element);
        try {
          const island = islands.get(element);
          if (island !== undefined) island?.update(data);
          else {
            islands.set(element, null);             // once, also when its code throws
            const make = page.islands?.[name];
            if (make !== undefined) islands.set(element, make(element, data, app));
          }
        } catch { /* the rest of the page stands */ }
      }
    };
    walk(env.page);
    closeIslands(found);
  }

  /** Draw an answer for `at`. The address is already the page's own. */
  function draw(at: Address, url: string, answer: Answer): void {
    token = answer.token;
    version = answer.live;
    env.theme(answer.theme);
    if (side !== null && answer.side !== null) {
      try {
        mount(env.side, side.draw(answer.side), env.doc);
      } catch {
        mount(env.side, [], env.doc);
      }
    }
    if (shown === null || identity(shown.at) !== identity(at)) clearPage();
    shown = { at, url };
    generation++;
    const page = pages[at.page];
    if (page === undefined) {
      problem(NOT_DRAWN);
      return;
    }
    try {
      mount(env.page, page.draw(answer.view, app), env.doc);
      env.title(page.title(answer.view));
      drawIslands(page, answer.view);
    } catch {
      problem(NOT_DRAWN);
    }
  }

  /** The page's own styles are there before it is drawn. */
  async function styles(at: Address): Promise<void> {
    const names = pages[at.page]?.styles ?? [];
    if (names.length > 0) await Promise.all(names.map(style));
  }

  const onPage = (element: Element): boolean => upTo(element, env.body).some((n) => n.parentNode === env.body);

  /** Right before the page is drawn as it is after an action: sent words leave their box, unless you changed something
   *  in it meanwhile. Never earlier, or the box would show the words from before the action again. */
  function clean({ form, before }: Sent): void {
    if (form !== null && onPage(form) && !changed(form, before)) forget(form);
  }

  /** What the page asked for now will show: all that was done before. `giveBack` when it wasn't drawn after all. */
  function takeOwed(): Sent[] {
    const due = owed;
    owed = [];
    return due;
  }

  function giveBack(due: readonly Sent[]): void {
    owed = [...due, ...owed];
  }

  // ---- going somewhere --------------------------------------------------------------------------

  /** A wish: the newest one wins. `how`: what the history does when the page is there. */
  async function load(url: string, how: How): Promise<void> {
    const at = address(url);
    if (at === null) return;
    const mine = ++wish;
    const due = takeOwed();
    let target = url;
    let where = at;
    let hops = 0;
    let came = await view(where);
    while (mine === wish && came.kind === "ok" && came.value.go !== null && hops < HOPS) {
      const next = address(came.value.go);
      if (next === null) break;
      token = came.value.token;
      target = came.value.go;
      where = next;
      hops++;
      came = await view(where);
    }
    if (mine === wish && came.kind === "ok") await styles(where);
    if (mine !== wish) return giveBack(due);
    settled = mine;
    const first = shown === null;
    if (came.kind === "silent") return giveBack(due);        // what is shown stays; the poll tries again
    const seq = ++asked;
    applied = seq;
    if (how === "push") {
      if (target === env.here()) env.replace(target);
      else {
        env.push(url);
        if (hops > 0) env.replace(target);
      }
    } else if (hops > 0 || how === "replace") {
      env.replace(target);
    }
    places.clear();
    if (came.kind === "ok") {
      due.forEach(clean);
      draw(where, target, came.value);
    } else {
      problem(came.words);
      giveBack(due.filter(({ form }) => form !== null && onPage(form)));
      shown = { at: where, url: target };
      version = null;
      generation++;
    }
    const mark = target.indexOf("#");
    const id = mark < 0 ? "" : segment(target.slice(mark + 1)) ?? "";
    if (how === "push" || (first && id !== "")) env.arrived?.(id);
    if (owed.length > 0) await refresh();                    // done while this was on its way, so it may not show it
  }

  /** The same page again, in place. No wish: it stops nothing, and is dropped when you went elsewhere since. */
  async function refresh(): Promise<void> {
    if (shown === null || settled !== wish) return;
    const seq = ++asked;
    const then = { wish, generation };
    const due = takeOwed();
    const still = (): boolean => wish === then.wish && generation === then.generation && seq > applied;
    const came = await view(shown.at);
    if (still() && came.kind === "ok" && came.value.go === null) await styles(shown.at);
    if (!still() || came.kind === "silent") return giveBack(due);
    if (came.kind === "no") {
      // Gone: its words take the page's place. Anything else leaves the page and your words, and is asked again.
      if (came.status !== 404) return giveBack(due);
      applied = seq;
      problem(came.words);
      giveBack(due.filter(({ form }) => form !== null && onPage(form)));
      version = null;
      return;
    }
    if (came.value.go !== null) {
      giveBack(due);
      await load(came.value.go, "replace");                 // load looks at it, and does nothing if it is no address
      return;
    }
    applied = seq;
    due.forEach(clean);
    // The same place drawn again is no new one: an action on its way still finds it.
    const before = generation;
    draw(shown.at, shown.url, came.value);                  // `shown` is where an island is by now
    generation = before;
  }

  async function tick(): Promise<void> {
    if (polling) return;
    polling = true;
    try {
      const came = await ask("/api/live", (v): v is { live: string; theme: string } => isObject(v)
        && typeof v["live"] === "string" && typeof v["theme"] === "string");
      if (came.kind !== "ok" || settled !== wish) return;
      env.theme(came.value.theme);
      if (shown === null) await load(env.here(), "stay");
      else if (address(env.here()) !== null && viewUrl(address(env.here()) as Address) !== viewUrl(shown.at)) await load(env.here(), "stay");
      else if (version === null) version = came.value.live;
      else if (version !== came.value.live || owed.length > 0) await refresh();
    } finally {
      polling = false;
    }
  }

  // ---- doing something --------------------------------------------------------------------------

  async function send(action: string, target: string, fixed: Fields, more: Fields, form: Element | null): Promise<boolean> {
    const press = JSON.stringify([action, target, fixed]);
    if (sending.has(press)) return false;
    // A page drawn again by itself brings the new hash, so the server can't see that you wrote on the old words.
    if (form !== null && crossed(form)) {
      uncross(form);
      say(CROSSED);
      return false;
    }
    sending.add(press);
    let told = false;
    const sent: Sent = { form, before: form === null ? [] : typed(form) };
    try {
      const then = { wish, generation, settled: settled === wish };
      const seq = ++asked;
      say("");
      const came = await ask("/api/act", isAnswer, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Token": token },
        body: JSON.stringify({ action, target, fields: { ...fixed, ...more }, at: shown?.url ?? env.here() }),       // where it was pressed
      });
      if (came.kind === "silent") {
        say(NOT_SENT);
        return false;
      }
      told = true;
      if (came.kind === "no") {
        say(came.words);
        await refresh();                      // a fresh hash and token; what you typed stays
        return false;
      }
      const answer = came.value;
      token = answer.token;
      if (answer.notice !== null) say(answer.notice);
      const here = (): boolean => then.settled && wish === then.wish && generation === then.generation;
      const drawable = (): boolean => here() && answer.go === null && answer.view !== null && seq > applied;
      if (shown !== null && drawable()) await styles(shown.at);
      if (shown !== null && drawable()) {
        applied = seq;
        clean(sent);
        draw(shown.at, shown.url, answer);
        return true;
      }
      owed.push(sent);
      if (shown !== null && here() && answer.go !== null && address(answer.go) !== null) await load(answer.go, "push");
      else await refresh();
      told = !owed.includes(sent);
      return true;
    } finally {
      if (told && form !== null) uncross(form);        // its own answer changed it, or the refusal has said so
      sending.delete(press);
    }
  }

  const act = (action: string, target: string, fields: Fields): Promise<boolean> => send(action, target, fields, {}, null);

  function actOn(element: Element, form: Element | null, submitter: unknown): void {
    const more = form === null ? {} : formFields(form, submitter);
    void send(element.getAttribute("data-act") ?? "", element.getAttribute("data-target") ?? "", dataFields(element), more, form);
  }

  function click(e: MouseEvent): void {
    if (e.defaultPrevented) return;
    for (const element of upTo(e.target as Node | null, env.body)) {
      const tag = element.tagName.toUpperCase();
      if (element.hasAttribute("data-act")) {
        if (tag !== "FORM" && !element.hasAttribute("disabled")) {
          e.preventDefault();
          actOn(element, null, null);
        }
        return;
      }
      if (tag !== "A") continue;
      const href = element.getAttribute("href");
      const held = e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey;
      if (held || href === null || address(href) === null || element.hasAttribute("download") || element.hasAttribute("target")) return;
      e.preventDefault();
      say("");
      void load(href, "push");
      return;
    }
  }

  function submit(e: SubmitEvent): void {
    const form = e.target as Element;
    if (e.defaultPrevented || !form.hasAttribute("data-act")) return;
    e.preventDefault();
    actOn(form, form, e.submitter);
  }

  function back(): void {
    const at = address(env.here());
    if (at === null) return;
    if (settled === wish && shown !== null && (viewUrl(at) === viewUrl(shown.at) || places.has(viewUrl(at)))) {
      shown = { at, url: env.here() };                       // only the "#..." changed, or the island goes there itself
      return;
    }
    say("");
    void load(env.here(), "stay");
  }

  const app: App = {
    env,
    act,
    async go(url: string): Promise<void> {
      if (address(url) === null) return;
      say("");
      await load(url, "push");
    },
    moved(url: string): void {
      const at = address(url);
      if (at === null) return;
      if (shown === null || !sameTab(at, shown.at)) {
        void load(url, "push");                              // another page after all
        return;
      }
      if (settled !== wish) settled = ++wish;                // the newest wish: a page on its way isn't drawn over it
      places.add(viewUrl(shown.at)).add(viewUrl(at));
      env.push(url);
      shown = { at, url };
    },
    async start(): Promise<void> {
      env.body.addEventListener("click", (e) => click(e as MouseEvent));
      env.body.addEventListener("submit", (e) => submit(e as SubmitEvent));
      env.onBack(back);
      env.every(POLL, () => void tick());
      if (address(env.here()) === null) problem(NOT_DRAWN);
      else await load(env.here(), "stay");
    },
  };
  return app;
}
