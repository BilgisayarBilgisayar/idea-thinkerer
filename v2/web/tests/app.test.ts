import test from "node:test";
import assert from "node:assert/strict";
import { createApp, type App, type Env, type Page, type Reply } from "../src/app.ts";
import { el, type Child } from "../src/dom.ts";
import { byName, byTag, fire, newPage, settle, type FElement } from "./dom-fake.ts";

type Answers = (path: URL, init: RequestInit | undefined) => [number, unknown] | null;

interface World {
  app: App; page: FElement; notice: FElement; offline: FElement; url: string; history: string[]; posts: Record<string, unknown>[];
  tick(): Promise<void>; back(): Promise<void>; h: string; live: string; down: boolean; reply: Answers | null;
  hold: ((url: string) => Promise<void> | null) | null; styles: string[]; side: FElement; arrived: string[];
}

async function open(url = "/app/Piano", pages: Record<string, Page> = {}, style?: (name: string) => Promise<void>, down = false): Promise<World> {
  const { dom, doc } = newPage();
  const body = doc.createElement("body");
  const [page, side, notice, offline] = [0, 1, 2, 3].map(() => body.appendChild(doc.createElement("div")) as FElement) as [FElement, FElement, FElement, FElement];
  let tick = (): void => undefined;
  let back = (): void => undefined;
  const w: World = {
    app: undefined as unknown as App, page, side, arrived: [], notice, offline, url, history: [], posts: [], h: "h1", live: "1", down, reply: null, hold: null, styles: [],
    async tick() {
      tick();
      await settle();
    },
    async back() {
      back();
      await settle();
    },
  };
  const answer = (name: string, query: URLSearchParams): unknown => ({
    page: name, view: { name: query.get("name") ?? "", h: w.h }, side: {}, live: w.live, theme: "day", token: "t1", notice: null, go: null,
  });
  const element = (e: FElement): HTMLElement => e as unknown as HTMLElement;
  const env: Env = {
    doc: dom, body: element(body), page: element(page), side: element(side), notice: element(notice), offline: element(offline), token: "t0",
    here: () => w.url,
    push: (u) => void (w.history.push("push " + u), w.url = u),
    replace: (u) => void (w.history.push("replace " + u), w.url = u),
    style: (name) => {
      w.styles.push(name);
      return style?.(name);
    },
    onBack: (fn) => void (back = fn),
    every: (_ms, fn) => void (tick = fn),
    theme: () => undefined,
    title: () => undefined,
    arrived: (id) => void w.arrived.push(id),
    fetch: async (u, init): Promise<Reply> => {
      await w.hold?.(u);
      if (w.down) throw new TypeError("no network");
      const at = new URL(u, "http://x");
      const [status, said] = w.reply?.(at, init) ?? (at.pathname === "/api/live" ? [200, { live: w.live, theme: "day" }]
        : at.pathname.startsWith("/api/view/") ? [200, answer(at.pathname.slice(10), at.searchParams)]
          : [200, { ...(answer("app", new URLSearchParams("name=Piano")) as object), notice: "Saved." }]);
      if (at.pathname === "/api/act") w.posts.push(JSON.parse(String(init?.body)) as Record<string, unknown>);
      return { ok: status < 400, status, json: async () => said };
    },
  };
  const app: Page<{ name: string; h: string }> = {
    title: (v) => v.name,
    draw: (v) => [el("h1", null, v.name), el("a", { href: "/apps" }, "Apps"), el("form", { act: { action: "note", target: v.name, fields: {} } },
      el("input", { type: "hidden", name: "h", value: v.h }), el("textarea", { name: "text" }), el("button", { type: "submit" }, "Save"))],
  };
  const apps: Page = { title: () => "Apps", styles: ["apps.css"], draw: () => el("h1", null, "All apps") };
  w.app = createApp(env, { app, apps, ...pages }, { draw: () => el("form", { act: { action: "now", target: "", fields: {} } }, el("textarea", { name: "text" })) });
  await w.app.start();
  await settle();
  return w;
}

const form = (w: World): FElement => byTag(w.page, "form")[0] as FElement;
const box = (w: World): FElement => byName(w.page, "text");
const gate = (): { wait: Promise<void>; free: () => void } => {
  let free = (): void => undefined;
  const wait = new Promise<void>((done) => void (free = done));
  return { wait, free: () => free() };
};

test("app: a sent box is emptied although the new page has another hash", async () => {
  const w = await open();
  box(w).value = "words";
  w.h = "h2";
  await fire(form(w), "submit");
  assert.deepEqual([box(w).value, byName(w.page, "h").value, w.notice.textContent], ["", "h2", "Saved."]);
  assert.deepEqual(w.posts[0]?.["fields"], { h: "h1", text: "words" });
});

test("app: words typed while they are sent stay", async () => {
  const w = await open();
  const held = gate();
  w.hold = () => held.wait;
  box(w).value = "first";
  void fire(form(w), "submit");
  await settle();
  box(w).value = "first and more";
  w.hold = null;
  held.free();
  await settle();
  assert.equal(box(w).value, "first and more");
});

test("app: words typed for one app never land in another's box", async () => {
  const w = await open();
  box(w).value = "for Piano";
  await w.app.go("/app/Piano?tab=work");
  assert.equal(box(w).value, "for Piano");
  await w.app.go("/app/Films");
  assert.equal(box(w).value, "");
});

test("app: a live refresh stops no go and draws over none", async () => {
  const w = await open();
  const old = gate();
  w.hold = (u) => (u.includes("name=Piano") ? old.wait : null);
  w.live = "2";
  await w.tick();
  await w.app.go("/apps");
  old.free();
  await settle();
  assert.equal(w.page.textContent, "All apps");
  const slow = gate();
  w.hold = (u) => (u.includes("Films") ? slow.wait : null);
  const going = w.app.go("/app/Films");
  w.live = "3";
  await w.tick();
  slow.free();
  await going;
  assert.ok(w.page.textContent.startsWith("Films"));
});

test("app: a page's styles are there before it is drawn, and one that doesn't come holds nothing up", async () => {
  const sheet = gate();
  const w = await open("/app/Piano", {}, () => sheet.wait);
  const going = w.app.go("/apps");
  await settle();
  assert.ok(w.page.textContent.startsWith("Piano"));
  sheet.free();
  await going;
  assert.equal(w.page.textContent, "All apps");
  const v = await open("/app/Piano", {}, () => Promise.reject(new Error("gone")));
  await v.app.go("/apps");
  assert.equal(v.page.textContent, "All apps");
});

test("app: links, Back and a hash", async () => {
  const w = await open();
  const e = await fire(byTag(w.page, "a")[0] as FElement, "click");
  assert.ok(e.defaultPrevented);
  assert.deepEqual(w.history, ["push /apps"]);
  w.url = "/app/Piano";
  await w.back();
  assert.ok(w.page.textContent.startsWith("Piano"));
  box(w).value = "kept";
  w.url = "/app/Piano#you";
  await w.back();
  assert.equal(box(w).value, "kept");
});

test("app: a sent box of the side panel is emptied too", async () => {
  const w = await open();
  byName(w.side, "text").value = "an idea";
  await fire(byTag(w.side, "form")[0] as FElement, "submit");
  assert.deepEqual([byName(w.side, "text").value, w.posts[0]?.["fields"]], ["", { text: "an idea" }]);
});

test("app: it says when you arrive somewhere, and at what of the page, but not when the page is drawn again", async () => {
  const w = await open("/settings#week", { settings: { title: () => "", draw: () => "Settings" } });
  assert.deepEqual(w.arrived, ["week"]);
  await w.app.go("/apps");
  await w.app.go("/settings#%zz");
  await w.app.act("again", "", {});
  w.live = "2";
  await w.tick();
  w.url = "/apps";
  await w.back();
  assert.deepEqual(w.arrived, ["week", "", ""]);
  assert.deepEqual((await open()).arrived, []);
});

test("app: words written on words that changed meanwhile are said once, not sent", async () => {
  let line = "old";
  const edit: Page = { title: () => "", draw: () => el("form", { act: { action: "edit", target: "", fields: {} } }, el("input", { type: "text", name: "line", value: line }),
    el("input", { type: "checkbox", name: "on", checked: line === "theirs" }), el("textarea", { name: "note" })) };
  const w = await open("/activity", { activity: edit });
  const boxOf = (name: string): FElement => byName(w.page, name);
  const again = async (live: string): Promise<void> => {
    w.live = live;
    await w.tick();
  };
  boxOf("note").value = "a note";
  await again("2");
  await fire(form(w), "submit");
  assert.equal(w.posts.length, 1);                              // only the hash can have changed: nothing to say
  boxOf("line").value = "mine";
  await again("3");
  line = "theirs";
  await again("4");
  await again("5");
  assert.deepEqual([boxOf("line").value, boxOf("on").checked], ["mine", true]);
  await fire(form(w), "submit");
  assert.equal(w.posts.length, 1);
  assert.ok(w.notice.textContent.startsWith("This changed while you were writing"));
  assert.equal(boxOf("line").value, "mine");
  await fire(form(w), "submit");
  assert.deepEqual((w.posts[1]?.["fields"] as Record<string, unknown>)["line"], "mine");
  boxOf("line").value = "refused";
  w.reply = (at) => (at.pathname === "/api/act" ? [409, { error: "It changed.", why: "stale" }] : null);
  line = "theirs again";
  await fire(form(w), "submit");                                // the server's refusal has said it: the next press is sent
  w.reply = null;
  assert.equal(w.notice.textContent, "It changed.");
  await fire(form(w), "submit");
  assert.equal((w.posts.at(-1)?.["fields"] as Record<string, unknown>)["line"], "refused");
  assert.equal(w.notice.textContent, "Saved.");
});

/** A page with one form whose text the server keeps: an action saves what it was sent, as Windows does. */
async function editing(draw: (saved: string) => Child, first: string): Promise<World & { saved: string }> {
  let live = 1;
  const page: Page<{ saved: string; h: string }> = { title: () => "", draw: (v) => el("form", { act: { action: "edit", target: "", fields: {} } },
    el("input", { type: "hidden", name: "h", value: v.h }), draw(v.saved)) };
  const w = await open("/activity", { activity: page }) as World & { saved: string };
  w.saved = first;
  const answer = (notice: string | null): unknown => ({ page: "activity", view: { saved: w.saved, h: `h${live}` }, side: null, live: String(live),
    theme: "day", token: "t1", notice, go: null });
  w.reply = (at, init) => {
    if (at.pathname.startsWith("/api/view/")) return [200, answer(null)];
    if (at.pathname !== "/api/act") return null;
    w.saved = ((JSON.parse(String(init?.body)) as { fields: { text: string } }).fields.text).replaceAll("\n", "\r\n");
    w.live = String(++live);
    return [200, answer("Saved.")];
  };
  await w.app.go("/activity");
  return w;
}

test("app: a Windows text that was drawn again under your words is saved once, and stays the new one", async () => {
  const w = await editing((saved) => el("textarea", { name: "text", value: saved }), "line 1\r\nline 2\r\n");
  assert.equal(box(w).value, "line 1\nline 2\n");
  box(w).value = "line 1\nline 2\nline 3";
  w.live = "again";
  await w.tick();
  await fire(form(w), "submit");
  assert.deepEqual([w.notice.textContent, box(w).value], ["Saved.", "line 1\nline 2\nline 3"]);
  await fire(form(w), "submit");
  assert.deepEqual(w.posts.map((p) => (p["fields"] as Record<string, unknown>)["text"]), ["line 1\nline 2\nline 3", "line 1\nline 2\nline 3"]);
});

test("app: a choice made on an older choice is said once, not sent", async () => {
  const w = await editing((saved) => el("select", { name: "text" }, ["x", "y", "z"].map((o) => el("option", { value: o, selected: o === saved }, o))), "x");
  box(w).value = "z";
  w.saved = "y";
  w.live = "again";
  await w.tick();
  await fire(form(w), "submit");
  assert.equal(w.posts.length, 0);
  assert.ok(w.notice.textContent.startsWith("This changed while you were writing"));
  await fire(form(w), "submit");
  assert.deepEqual([w.saved, box(w).value, w.notice.textContent], ["z", "z", "Saved."]);
});

/** `editing`, with the requests that were made, on a page with an island. */
async function withIsland(): Promise<World & { saved: string; asked: string[] }> {
  const w = await editing((saved) => [el("input", { type: "text", name: "text", value: saved }), el("div", { island: "map" })], "old line") as World & { saved: string; asked: string[] };
  w.asked = [];
  w.hold = (u) => (w.asked.push(u), null);
  return w;
}
const withPlace = { activity: { title: () => "", draw: () => el("div", { island: "map" }), islands: { map: () => ({ update: () => undefined, close: () => undefined }) } } };

test("app: an island's move is no new page, for the poll, an action, Back and Forward", async () => {
  const w = await open("/activity?tab=map", withPlace);
  const asked: string[] = [];
  w.hold = (u) => (asked.push(u), null);
  w.app.moved("/activity?tab=map&part=a");
  w.app.moved("/activity?tab=map&part=b");
  assert.deepEqual(w.history, ["push /activity?tab=map&part=a", "push /activity?tab=map&part=b"]);
  await w.tick();
  assert.deepEqual(asked, ["/api/live"]);
  for (const url of ["/activity?tab=map&part=a", "/activity?tab=map", "/activity?tab=map&part=b"]) {
    w.url = url;
    await w.back();
    await w.tick();
    await w.app.act("look", "", {});
    assert.equal(w.posts.at(-1)?.["at"], url);
  }
  assert.ok(asked.every((u) => !u.startsWith("/api/view/")), asked.join(" "));
  w.live = "2";
  await w.tick();
  assert.deepEqual(asked.filter((u) => u.startsWith("/api/view/")), ["/api/view/activity?tab=map&part=b"]);
  await w.app.go("/apps");
  asked.length = 0;
  w.url = "/activity?tab=map&part=a";
  await w.back();                                                // from another page it is a page again
  assert.deepEqual(asked, ["/api/view/activity?tab=map&part=a"]);
  w.app.moved("/apps");                                          // and an island that leads elsewhere leads there
  await settle();
  assert.equal(w.page.textContent, "All apps");
});

test("app: an island that moves while the page is on its way stays where it went", async () => {
  const w = await open("/activity?tab=map", withPlace);
  for (const start of [() => void (w.live += "1"), () => void (w.url = "/activity?tab=map&in=x")]) {
    start();
    const held = gate();
    w.hold = (u) => (u.startsWith("/api/view/") ? held.wait : null);
    void w.tick();
    await settle();
    w.app.moved("/activity?tab=map&part=a");
    w.hold = null;
    held.free();
    await settle();
    const asked: string[] = [];
    w.hold = (u) => (asked.push(u), null);
    await w.tick();
    await w.app.act("look", "", {});
    assert.deepEqual([asked, w.posts.at(-1)?.["at"]], [["/api/live", "/api/act"], "/activity?tab=map&part=a"]);
    w.url = "/activity?tab=map";
    await w.back();
  }
});

/** A page of two tabs that can draw only its own view, with an island and a box: `asked` holds what was sent for. */
async function twoTabs(): Promise<World & { asked: string[]; views: "come" | "fail" | "are gone" | "are silent" }> {
  const activity: Page<{ parts: string[] }> = { ...withPlace.activity, draw: (v) => [el("p", null, "Parts " + v.parts.join()), el("div", { island: "map" }),
    el("form", { act: { action: "note", target: "", fields: {} } }, el("textarea", { name: "text" }))] };
  const w = await open("/apps", { activity }) as World & { asked: string[]; views: "come" | "fail" | "are gone" | "are silent" };
  w.asked = [];
  w.views = "come";
  w.reply = (at) => {
    w.asked.push(at.pathname + at.search);
    const acted = at.pathname === "/api/act";
    if (at.pathname === "/api/live" || (!acted && w.views === "come" && at.pathname !== "/api/view/activity")) return null;
    if (!acted && w.views === "are silent") throw new TypeError("no network");
    if (!acted && w.views !== "come") return [w.views === "fail" ? 500 : 404, { error: "Words why not.", why: "failed" }];
    const parts = acted || at.searchParams.get("tab") === "map" ? ["a", "b"] : ["log"];
    return [200, { page: "activity", view: { parts }, side: null, live: w.live, theme: "day", token: "t1", notice: null, go: null }];
  };
  await w.app.go("/activity?tab=map");
  return w;
}

test("app: you go on with an island while another page is on its way: you stay, and what you typed too", async () => {
  for (const to of ["/apps", "/app/Piano", "/activity?tab=log"]) {
    for (const how of ["Back", "a link"]) {
      for (const views of ["come", "fail", "are gone", "are silent"] as const) {
        for (const moves of [["a"], ["a", "b"]]) {
          const what = `${how} to ${to}, ${moves.length} moves, the views ${views}`;
          const w = await twoTabs();
          box(w).value = "words";
          const held = gate();
          w.hold = (u) => (u.startsWith("/api/view/") ? held.wait : null);
          if (how === "Back") {
            w.url = to;
            await w.back();
          } else void w.app.go(to);
          w.views = views;
          for (const part of moves) w.app.moved(`/activity?tab=map&part=${part}`);
          const at = w.url;
          held.free();
          await settle();
          const now = (): unknown[] => [byTag(w.page, "p")[0]?.textContent, box(w)?.value, w.url];
          const stays = ["Parts a,b", "words", `/activity?tab=map&part=${moves.at(-1)}`];
          assert.deepEqual([now(), at], [stays, stays[2]], what);
          w.asked = [];
          w.hold = null;
          await w.tick();
          await w.app.act("look", "", {});
          assert.deepEqual([w.asked, w.posts.at(-1)?.["at"]], [["/api/live", "/api/act"], at], what);
          w.views = "come";
          w.live = "2";
          await w.tick();
          assert.deepEqual([now(), w.asked.at(-1)], [stays, "/api/view" + at], `${what}: a newer version comes`);
          w.url = to;
          await w.back();
          assert.equal(w.page.textContent.includes("Parts a,b"), false, `${what}: and Back still goes there`);
          assert.equal(w.asked.at(-1), to.startsWith("/app/") ? "/api/view/app?name=Piano" : "/api/view" + to);
        }
      }
    }
  }
});

test("app: a move under the address of another tab, as the map makes one after Back, leads to that tab", async () => {
  const w = await twoTabs();
  w.url = "/activity?tab=log";
  w.views = "are silent";
  await w.back();                                                // no connection: the map is still there
  w.app.moved("/activity?tab=log&part=a");
  await settle();
  assert.deepEqual([w.url, byTag(w.page, "p")[0]?.textContent], ["/activity?tab=log", "Parts a,b"]);
  w.views = "come";
  await w.tick();
  assert.equal(byTag(w.page, "p")[0]?.textContent, "Parts log");
  await w.app.go("/activity?tab=map");
  const held = gate();
  w.hold = (u) => (u.startsWith("/api/view/") ? held.wait : null);
  w.url = "/activity?tab=log";
  await w.back();
  w.app.moved("/activity?tab=log&part=a");
  held.free();
  await settle();
  assert.deepEqual([w.url, byTag(w.page, "p")[0]?.textContent], ["/activity?tab=log&part=a", "Parts log"]);
});

test("app: saved while the page is on its way, the box never shows the words from before", async () => {
  const w = await withIsland();
  const seen = (): string[] => [w.notice.textContent, box(w).value];
  const slow = gate();
  const old = [200, { page: "activity", view: { saved: "old line", h: "h1" }, side: null, live: "1", theme: "day", token: "t1", notice: null, go: null }] as [number, unknown];
  const reply = w.reply as Answers;
  let late = true;                                              // the first view was read before the action, and comes after it
  w.hold = (u) => (late && u.startsWith("/api/view/") ? slow.wait : null);
  w.reply = (at, init) => (late && at.pathname.startsWith("/api/view/") ? (late = false, old) : reply(at, init));
  box(w).value = "new line";
  w.url = "/activity?tab=map";
  void w.tick();
  await settle();
  await fire(form(w), "submit");
  assert.deepEqual(seen(), ["Saved.", "new line"]);
  slow.free();
  await settle();
  assert.deepEqual([...seen(), byName(w.page, "h").value], ["Saved.", "new line", "h2"]);
  await fire(form(w), "submit");
  assert.equal((w.posts.at(-1)?.["fields"] as Record<string, unknown>)["text"], "new line");
});

test("app: saved, but the page can't be had: the words stay until it can", async () => {
  const w = await withIsland();
  const reply = w.reply as Answers;
  let failing = true;
  w.reply = (at, init) => {
    const said = reply(at, init);
    if (at.pathname === "/api/act") (said?.[1] as { view: unknown }).view = null;
    return failing && at.pathname.startsWith("/api/view/") ? [500, { error: "Broken.", why: "failed" }] : said;
  };
  box(w).value = "new line";
  await fire(form(w), "submit");
  await w.tick();
  assert.deepEqual([w.notice.textContent, box(w).value, byName(w.page, "h").value], ["Saved.", "new line", "h1"]);
  failing = false;
  w.live = "1";                                                 // also when nothing else says that the page is an old one
  await w.tick();
  assert.deepEqual([box(w).value, byName(w.page, "h").value], ["new line", "h2"]);
  w.saved = "theirs";
  w.live = "later";
  await w.tick();
  assert.equal(box(w).value, "theirs");                         // it follows the page again
});

test("app: words added while another's change came in are still said of when the answer isn't drawn", async () => {
  const w = await withIsland();
  const reply = w.reply as Answers;
  const held = gate();
  w.hold = (u) => (u === "/api/act" ? held.wait : null);
  box(w).value = "mine";
  void fire(form(w), "submit");
  await settle();
  box(w).value = "mine and more";
  w.saved = "theirs";
  w.live = "later";
  await w.tick();
  w.reply = (at, init) => (at.pathname.startsWith("/api/view/") ? [500, { error: "Broken.", why: "failed" }] : at.pathname !== "/api/act" ? null
    : [200, { ...(reply(at, init)?.[1] as object), view: null }]);
  held.free();
  await settle();
  assert.deepEqual([w.notice.textContent, box(w).value], ["Saved.", "mine and more"]);
  await fire(form(w), "submit");
  assert.equal(w.posts.length, 1);
  assert.ok(w.notice.textContent.startsWith("This changed while you were writing"));
});

test("app: Back to where an island was, once the island is gone, is a page again", async () => {
  let there = true;
  const w = await open("/activity?tab=map", { activity: { ...withPlace.activity, draw: () => (there ? el("div", { island: "map" }) : "no map") } });
  w.app.moved("/activity?tab=map&part=a");
  there = false;
  w.live = "2";
  await w.tick();
  const asked: string[] = [];
  w.hold = (u) => (asked.push(u), null);
  w.url = "/activity?tab=map";
  await w.back();
  assert.deepEqual(asked, ["/api/view/activity?tab=map"]);
});

test("app: refused, failing or gone", async () => {
  const w = await open();
  box(w).value = "mine";
  w.h = "h2";
  w.reply = (at) => (at.pathname === "/api/act" ? [409, { error: "It changed.", why: "stale" }] : null);
  await fire(form(w), "submit");
  assert.deepEqual([w.notice.textContent, box(w).value, byName(w.page, "h").value], ["It changed.", "mine", "h2"]);
  w.reply = (at) => (at.pathname.startsWith("/api/view/") ? [500, { error: "Broken.", why: "failed" }] : null);
  w.live = "2";
  await w.tick();
  assert.equal(box(w).value, "mine");
  w.reply = (at) => (at.pathname.startsWith("/api/view/") ? [404, { error: "Nothing here.", why: "missing" }] : null);
  await w.tick();
  assert.ok(w.page.textContent.includes("Nothing here."));
});

test("app: no connection, and it comes back", async () => {
  const w = await open();
  box(w).value = "mine";
  w.down = true;
  await fire(form(w), "submit");
  assert.ok(w.offline.hidden === false && box(w).value === "mine" && w.notice.textContent.includes("not sent"));
  w.down = false;
  await w.tick();
  assert.equal(w.offline.hidden, true);
});

test("app: a go without a connection leaves the page and the address", async () => {
  const w = await open();
  w.down = true;
  await w.app.go("/apps");
  assert.ok(w.page.textContent.startsWith("Piano"));
  assert.equal(w.url, "/app/Piano");
});

test("app: started without a connection, the page comes when the server does", async () => {
  const w = await open("/app/Piano", {}, undefined, true);
  assert.equal(w.page.textContent, "");
  assert.equal(w.offline.hidden, false);
  w.down = false;
  await w.tick();
  assert.ok(w.page.textContent.startsWith("Piano"));
});

test("app: pressed twice, sent once", async () => {
  const w = await open();
  const held = gate();
  w.hold = (u) => (u === "/api/act" ? held.wait : null);
  const pressed = [1, 1, 2].map((k) => w.app.act("undo", "Piano", { k }));
  await settle();
  held.free();
  assert.deepEqual(await Promise.all(pressed), [true, false, true]);
  assert.equal(w.posts.length, 2);
});

test("app: islands come once, follow and go", async () => {
  const calls: string[] = [];
  const w = await open("/activity", {
    activity: {
      title: () => "A", draw: () => el("div", { island: "map" }),
      islands: { map: () => (calls.push("open"), { update: () => void calls.push("update"), close: () => void calls.push("close") }) },
    },
  });
  w.live = "2";
  await w.tick();
  await w.app.go("/apps");
  assert.deepEqual(calls, ["open", "update", "close"]);
});
