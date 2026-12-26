"""The base in a real browser (step 72): a made-up page types, sends, is refused and goes Back in Edge, and says what it
saw. The page tests run on a small page of their own; here are the things in which a real one could differ from it."""
import support

import json
import re
import shutil
import threading
import unittest
from html import unescape

from acceptance.test_step72 import EDGE, in_edge
from thinkerer.context import Context
from thinkerer.web import server, site

STATIC = support.CODE / "web" / "static"

# In place of the table of pages. `drive` acts as a person would and writes what it saw into the document.
PAGES = r"""
import { el } from "./dom.js";
const button = (name, more) => el("button", { type: "submit", ...more }, name);
const far = (id) => el("section", { id, css: { "margin-top": "3000px", height: "2000px" } }, id);
export const pages = {
  app: {
    title: (v) => v.name,
    draw: (v) => [el("h1", null, v.name), el("p", { id: "count" }, String(v.count)), el("a", { id: "away", href: "/ideas" }, "Ideas"),
      el("form", { id: "f", act: { action: "say", target: v.name, fields: { fixed: 1 } } },
        el("input", { type: "hidden", name: "h", value: v.h }), el("textarea", { name: "text", rows: 2 }, v.text), el("input", { type: "text", name: "line", value: v.line }),
        el("input", { type: "checkbox", name: "tick", checked: v.tick }),
        ["a", "b", "c"].map((r) => el("input", { type: "radio", name: "pick", value: r, key: r, checked: v.pick === r })),
        el("select", { name: "one" }, ["x", "y", "z"].map((o) => el("option", { value: o, selected: v.one === o }, o + v.count))),
        el("input", { type: "text", name: "off", value: "no", disabled: true }),
        button("Save", { id: "save", name: "how", value: "save" }), button("Try", { id: "try", name: "how", value: "try" })),
      el("details", { id: "more" }, el("summary", null, "More"), "inside"),
      el("button", { id: "again", type: "button", act: { action: "again", target: v.name, fields: {} } }, "Again"),
      el("svg", { id: "s", viewBox: "0 0 10 10", width: 10, height: 10 }, el("circle", { cx: 5, cy: 5, r: 4 })), el("div", { island: "own" })],
    islands: { own: (host) => { let n = 0; host.append("made"); return { update: () => { host.textContent = "made " + ++n; }, close: () => {} }; } },
  },
  ideas: { styles: ["made-up.css"], title: () => "Ideas", draw: () => [el("h1", { id: "styled" }, "All ideas"), el("a", { id: "far-link", href: "/settings#there" }, "far")] },
  settings: { title: () => "Settings", draw: () => [el("h1", null, "Settings"), el("a", { id: "home", href: "/ideas" }, "Ideas"), far("here"), far("there")] },
};
export const side = null;

const $ = (id) => document.getElementById(id);
const saw = {};
const until = async (what, true_) => {
  for (let i = 0; i < 400; i++) { if (true_()) return; await new Promise((r) => setTimeout(r, 5)); }
  throw new Error("waited in vain for: " + what);
};
const box = (name) => $("f").elements.namedItem(name);
const type = (field, words) => { field.focus(); field.select(); document.execCommand("insertText", false, words); };
const boxes = () => ({ text: box("text").value, line: box("line").value, tick: box("tick").checked, pick: box("pick").value, one: box("one").value });
const counted = (n) => until("count " + n, () => $("count")?.textContent === String(n));

async function drive() {
  await counted(0);
  const entries = history.length;
  type(box("text"), "my words"); type(box("line"), "my line"); box("tick").click(); box("pick")[1].click(); box("one").value = "z"; $("more").open = true;
  $("again").click();                                            // the page is drawn again under what was typed
  await counted(1);
  saw.kept = { ...boxes(), open: $("more").open, focus: document.activeElement.name, words: box("one").selectedOptions[0].textContent };
  $("try").click();
  await until("a refusal", () => $("notice").textContent !== "");
  await until("a new hash", () => box("h").value !== "h1");
  saw.refused = { ...boxes(), notice: $("notice").textContent };
  $("save").click();
  await until("saved", () => $("notice").textContent === "Saved.");
  await counted(3);
  saw.sent = { ...boxes(), h: box("h").value };
  $("again").click();
  await counted(4);
  saw.follows = boxes();
  type(box("text"), "for Demo");
  saw.svg = typeof $("s").firstChild.getBBox === "function" && $("s").firstChild.getBBox().width === 8;
  saw.island = document.querySelector("[data-island]").textContent.startsWith("made ");
  $("away").focus(); $("away").click();
  await until("the ideas", () => $("styled") !== null);
  saw.away = { path: location.pathname, colour: getComputedStyle($("styled")).color, focus: document.activeElement.id, title: document.title };
  $("far-link").click();
  await until("the settings", () => $("there") !== null);
  saw.far = { address: location.pathname + location.hash, at: Math.abs($("there").getBoundingClientRect().top) < 2 };
  $("home").click();
  await until("the ideas again", () => $("styled") !== null);
  saw.top = scrollY;
  history.go(-3);
  await until("back", () => $("f") !== null);
  saw.back = { path: location.pathname, text: box("text").value, entries: history.length - entries };
}
drive().catch((e) => { saw.error = String(e); }).finally(() => {
  const out = document.createElement("pre");
  out.id = "saw";
  out.textContent = JSON.stringify(saw);
  document.body.appendChild(out);
});
"""


@unittest.skipUnless(EDGE, "Edge isn't on this PC")
class InEdge(unittest.TestCase):
    def test_a_page_in_use(self):
        """S047, S048, U030: in a real browser what you type outlives a redrawing and a refusal, and a sent form follows the page again."""
        now = {"count": 0, "h": "h1", "text": "", "line": "", "tick": False, "pick": "a", "one": "x"}
        posted = []

        def app(ctx, query):
            return {"name": query["name"], **now}

        def again(ctx, target, fields):
            now["count"] += 1
            return site.Done("")

        def say(ctx, target, fields):
            posted.append(dict(fields))
            now["count"] += 1
            now["h"] = f"h{now['count']}"
            if fields["how"] == "try":
                raise site.Refused(409, "It changed.", "stale")
            now.update(line=fields["line"], tick=fields["tick"], pick=fields["pick"], one=fields["one"])
            return site.Done("Saved.")

        made = site.Site(views={"app": app, "ideas": lambda ctx, query: {}, "settings": lambda ctx, query: {}},
                         actions={"again": again, "say": say}, attach={}, live=lambda ctx: "1")
        with support.temp_root() as root:
            for name in ("ideas", "projects/Demo", "state"):
                (root / "data" / name).mkdir(parents=True)
            (root / "data" / "projects" / "Demo" / "app.json").write_text(
                json.dumps({"name": "Demo", "title": "Demo", "kind": "built_here"}), encoding="utf-8")
            shutil.copytree(STATIC, root / "static")
            (root / "static" / "pages.js").write_text(PAGES, encoding="utf-8")
            (root / "static" / "made-up.css").write_text("#styled{color:rgb(1,2,3)}", encoding="utf-8")
            running = server.make_server(lambda: Context.load(str(root / "data"), env={}), port=0, site=made, static=root / "static")
            thread = threading.Thread(target=running.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
            thread.start()
            try:
                page, said = in_edge(f"http://127.0.0.1:{running.server_address[1]}/app/Demo")
            finally:
                running.shutdown()
                running.server_close()
                thread.join(5)
        found = re.search(r'<pre id="saw">(.*?)</pre>', page, re.S)
        self.assertIsNotNone(found, page[-1500:] + said[-1500:])
        saw = json.loads(unescape(found[1]))
        self.assertNotIn("error", saw)
        mine = {"text": "my words", "line": "my line", "tick": True, "pick": "b", "one": "z"}
        self.assertEqual(saw["kept"], {**mine, "open": True, "focus": "line", "words": "z1"})
        self.assertEqual(saw["refused"], {**mine, "notice": "It changed."})
        self.assertEqual(posted, [{"fixed": 1, "h": "h1", **mine, "how": "try"}, {"fixed": 1, "h": "h2", **mine, "how": "save"}])
        self.assertEqual(saw["sent"], {**mine, "text": "", "h": "h3"})
        self.assertEqual(saw["follows"], {**mine, "text": ""})
        self.assertTrue(saw["svg"] and saw["island"], saw)
        self.assertEqual(saw["away"], {"path": "/ideas", "colour": "rgb(1, 2, 3)", "focus": "page", "title": "Ideas · Idea thinkerer"})
        self.assertEqual(saw["far"], {"address": "/settings#there", "at": True})
        self.assertEqual(saw["top"], 0)
        self.assertEqual(saw["back"], {"path": "/app/Demo", "text": "", "entries": 3})
        self.assertNotIn("Content Security Policy", said)
        self.assertNotRegex(said, r"CONSOLE.*(Uncaught|SyntaxError|TypeError)")


if __name__ == "__main__":
    unittest.main()
