"""Acceptance tests of step 72 (S2 brief, recipe 1.4): the TypeScript build and the base every page stands on.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
The checks of TypeScript are the scripts in this file: Node runs them in Ubuntu on `v2\\web\\src\\` itself, with the small page
below in the browser's place. Steps 77 and 78 use `node`, `Checks` and `PAGE` too.
"""
import support  # noqa: F401

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from typing import Literal, NotRequired, TypedDict
from urllib.parse import quote

if not (support.CODE / "steps" / "72-report.md").exists():
    raise unittest.SkipTest("step 72 isn't built yet (no v2\\steps\\72-report.md)")

from thinkerer.context import Context  # noqa: E402
from thinkerer.engine import wsl  # noqa: E402
from thinkerer.web import server, site  # noqa: E402

WEB = support.CODE / "web"
SRC, STATIC, FIXTURES = WEB / "src", WEB / "static", WEB / "fixtures"
UBUNTU = ["wsl.exe", "-d", wsl.DEFAULT_DISTRO, "-e"]
EDGE = next((p for p in (Path(os.environ.get(k, "C:\\nowhere")) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
                         for k in ("ProgramFiles(x86)", "ProgramFiles")) if p.exists()), None)

# ---- a page for Node: the few parts of a browser the code may use (S2 brief, "What dom.ts may use") ----

PAGE = r"""
import assert from "node:assert/strict";
const load = (name) => import(SRC + name);
const results = {};
async function check(name, fn) {
  let timer;
  const late = new Promise((_, no) => { timer = setTimeout(() => no(new Error("took over 20 seconds")), 20000); });
  try { await Promise.race([fn(), late]); results[name] = null; }
  catch (e) { results[name] = String(e?.stack ?? e).slice(0, 2500); }
  finally { clearTimeout(timer); }
}
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"})[c]);
const VOID = new Set(["input", "br", "hr", "img"]);
function html(t) {                                         // a tree as HTML text, its attributes in name order
  if (t === null || t === undefined || t === false) return "";
  if (Array.isArray(t)) return t.map(html).join("");
  if (typeof t !== "object") return esc(t);
  const attrs = Object.entries(t.attrs).filter(([, v]) => v !== false && v !== null && v !== undefined)
    .sort(([a], [b]) => (a < b ? -1 : 1)).map(([k, v]) => (v === true ? ` ${k}` : ` ${k}="${esc(v)}"`)).join("");
  return `<${t.tag}${attrs}>` + (VOID.has(t.tag) ? "" : html([...t.children]) + `</${t.tag}>`);
}
const flat = (t) => (typeof t !== "object" || t === null ? [] : Array.isArray(t) ? t.flatMap(flat) : [t, ...t.children.flatMap(flat)]);
const text = (t) => (typeof t === "string" ? t : typeof t !== "object" || t === null ? "" : (Array.isArray(t) ? t : [...t.children]).map(text).join(""));
const having = (t, name, value) => flat(t).filter((x) => name in x.attrs && (value === undefined || String(x.attrs[name]) === value));
const classed = (t, name) => flat(t).filter((x) => String(x.attrs.class ?? "").split(" ").includes(name));

class FNode {
  constructor(doc, type) { this.ownerDocument = doc; this.nodeType = type; this.parentNode = null; this.childNodes = []; }
  get firstChild() { return this.childNodes[0] ?? null; }
  get lastChild() { return this.childNodes.at(-1) ?? null; }
  get nextSibling() { const s = this.parentNode?.childNodes; return s ? s[s.indexOf(this) + 1] ?? null : null; }
  insertBefore(n, ref) {
    if (n === ref) return n;
    if (n.parentNode) n.parentNode.removeChild(n);
    const at = ref ? this.childNodes.indexOf(ref) : this.childNodes.length;
    if (at < 0) throw new Error("insertBefore: not a child");
    this.childNodes.splice(at, 0, n); n.parentNode = this; return n;
  }
  appendChild(n) { return this.insertBefore(n, null); }
  removeChild(n) {
    const at = this.childNodes.indexOf(n);
    if (at < 0) throw new Error("removeChild: not a child");
    this.childNodes.splice(at, 1); n.parentNode = null;
    for (let f = this.ownerDocument.activeElement; f; f = f.parentNode) if (f === n) this.ownerDocument.activeElement = null;
    return n;
  }
  replaceChild(n, old) { this.insertBefore(n, old); this.removeChild(old); return old; }
  get textContent() { return this.nodeType === 3 ? this.data : this.childNodes.map((c) => c.textContent).join(""); }
  set textContent(v) {
    if (this.nodeType === 3) { this.data = String(v); return; }
    while (this.firstChild) this.removeChild(this.firstChild);
    if (v !== "") this.appendChild(this.ownerDocument.createTextNode(String(v)));
  }
}
class FElement extends FNode {
  constructor(doc, tag, ns) {
    super(doc, 1);
    this.tagName = ns ? tag : tag.toUpperCase(); this.namespaceURI = ns ?? "http://www.w3.org/1999/xhtml";
    this.attributes = new Map(); this.listeners = new Map(); this.typed = null; this.ticked = null;
    const props = new Map();
    this.style = {props, setProperty: (k, v) => { props.set(k, String(v)); }, removeProperty: (k) => { props.delete(k); }, getPropertyValue: (k) => props.get(k) ?? ""};
  }
  getAttribute(k) { return this.attributes.get(k) ?? null; }
  hasAttribute(k) { return this.attributes.has(k); }
  setAttribute(k, v) {
    if (/^(style|on)/i.test(k)) throw new Error(`the page's policy refuses the attribute ${k}`);
    this.attributes.set(k, String(v));
  }
  removeAttribute(k) { this.attributes.delete(k); }
  addEventListener(k, fn) { if (!this.listeners.has(k)) this.listeners.set(k, new Set()); this.listeners.get(k).add(fn); }
  removeEventListener(k, fn) { this.listeners.get(k)?.delete(fn); }
  get value() {
    if (this.typed !== null) return this.typed;
    if (this.tagName === "TEXTAREA") return this.textContent;
    if (this.tagName === "SELECT") {
      const opts = [...walk(this)].filter((n) => n.tagName === "OPTION");
      const sel = opts.find((o) => o.hasAttribute("selected")) ?? opts[0];
      return sel ? (sel.getAttribute("value") ?? sel.textContent) : "";
    }
    return this.getAttribute("value") ?? "";
  }
  set value(v) { this.typed = String(v); }
  get checked() { return this.ticked ?? this.hasAttribute("checked"); }
  set checked(v) { this.ticked = Boolean(v); }
  get hidden() { return this.hasAttribute("hidden"); }
  set hidden(v) { if (v) this.setAttribute("hidden", ""); else this.removeAttribute("hidden"); }
  get disabled() { return this.hasAttribute("disabled"); }
  set disabled(v) { if (v) this.setAttribute("disabled", ""); else this.removeAttribute("disabled"); }
  get open() { return this.hasAttribute("open"); }
  set open(v) { if (v) this.setAttribute("open", ""); else this.removeAttribute("open"); }
  get name() { return this.getAttribute("name") ?? ""; }
  get type() { return this.getAttribute("type") ?? (this.tagName === "BUTTON" ? "submit" : this.tagName === "TEXTAREA" ? "textarea" : "text"); }
  get elements() { return [...walk(this)].filter((n) => ["INPUT", "TEXTAREA", "SELECT", "BUTTON"].includes(n.tagName)); }
  reset() { for (const e of this.elements) { if (e.type !== "hidden") { e.typed = null; e.ticked = null; } } }
  focus() { this.ownerDocument.activeElement = this; }
  setPointerCapture() {}
  getBoundingClientRect() { return {left: 0, top: 0, right: 1200, bottom: 800, x: 0, y: 0, width: 1200, height: 800}; }
}
function* walk(node) { for (const c of node.childNodes) if (c.nodeType === 1) { yield c; yield* walk(c); } }
function newPage() {
  const doc = {activeElement: null, createTextNode: (s) => Object.assign(new FNode(doc, 3), {data: String(s)}),
               createElement: (tag) => new FElement(doc, tag), createElementNS: (ns, tag) => new FElement(doc, tag, ns)};
  return {doc, host: doc.createElement("main")};
}
const byName = (host, name) => [...walk(host)].find((n) => n.getAttribute("name") === name);
const byTag = (host, tag) => [...walk(host)].filter((n) => n.tagName.toLowerCase() === tag);
async function fire(target, type, more = {}) {             // an event as the browser gives it: from the target up
  const e = {type, target, defaultPrevented: false, button: 0, ctrlKey: false, metaKey: false, shiftKey: false, altKey: false, submitter: null,
             preventDefault() { e.defaultPrevented = true; }, stopPropagation() { e.stopped = true; }, ...more};
  for (let n = target; n && !e.stopped; n = n.parentNode) for (const fn of [...(n.listeners.get(type) ?? [])]) { e.currentTarget = n; fn(e); }
  await settle();
  return e;
}
async function settle() { for (let i = 0; i < 6; i++) await new Promise((r) => setImmediate(r)); }
"""
END = '\nconsole.log("\\n@@" + JSON.stringify(results));\n'


def node(script: str, data: object = None, timeout: float = 90) -> dict[str, str | None]:
    """Run a script's checks in Ubuntu's Node: {check: None, or what went wrong}. The script goes in on stdin: nothing to quote."""
    source = (f"const SRC = {json.dumps('file://' + quote(wsl.to_linux(SRC)) + '/')};\nconst DATA = {json.dumps(data)};\n" + PAGE + script + END)
    done = subprocess.run([*UBUNTU, "node", "--input-type=module", "-"], input=source.encode("utf-8"), capture_output=True, timeout=timeout)
    said = done.stdout.decode("utf-8", "replace")
    if "\n@@" not in said:
        raise AssertionError("the checks stopped: " + said[-1500:] + done.stderr.decode("utf-8", "replace")[-2500:])
    return json.loads(said.rpartition("\n@@")[2])


@unittest.skipUnless(shutil.which("wsl.exe"), "Node is in Ubuntu, and this PC has no WSL")
class Checks(unittest.TestCase):
    """A class whose tests each name one check of its SCRIPT; Node starts once for all of them."""
    SCRIPT = ""
    DATA: object = None

    @classmethod
    def setUpClass(cls):
        cls.results = node(cls.SCRIPT, cls.DATA) if cls.SCRIPT else {}

    def passes(self, *names: str) -> None:
        for name in names:
            with self.subTest(check=name):
                self.assertIn(name, self.results)
                self.assertIsNone(self.results[name], f"{name}: {self.results[name]}")


# ---- the build ------------------------------------------------------------------------------------

@unittest.skipUnless(shutil.which("wsl.exe"), "the compiler is in Ubuntu, and this PC has no WSL")
class Build(unittest.TestCase):
    def bash(self, *args: str, web: Path = WEB) -> tuple[int, str]:
        done = subprocess.run([*UBUNTU, "bash", wsl.to_linux(web / "build.sh"), *args], capture_output=True, timeout=120)
        return done.returncode, (done.stdout + done.stderr).decode("utf-8", "replace")

    def test_what_is_committed_is_what_compiles(self):
        """E07: `build.sh --check` type-checks, compares static\\ with a fresh compile and runs the page tests; it changes nothing."""
        before = {p: p.read_bytes() for p in sorted(STATIC.rglob("*")) if p.is_file()}
        code, said = self.bash("--check")
        self.assertEqual(code, 0, said[-3000:])
        self.assertRegex(said, r"(?m)^# pass [1-9]")                       # node --test's own count
        self.assertRegex(said, r"(?m)^# fail 0")
        self.assertEqual({p: p.read_bytes() for p in sorted(STATIC.rglob("*")) if p.is_file()}, before)
        self.assertTrue({"main.js", "app.js", "dom.js", "markdown.js", "parts.js", "address.js", "base.css"} <= {p.name for p in before})

    def test_the_check_finds_what_is_wrong(self):
        """E07: a wrong type, a page test that fails, and a compiled file that was changed, left over or missing each fail the check."""
        _, tsc = self.bash("--tsc")
        self.assertTrue(tsc.strip().startswith("/"), tsc)

        def broken(change) -> int:
            with support.temp_root() as root:
                copy = root / "web"
                shutil.copytree(WEB, copy, ignore=shutil.ignore_patterns("node_modules"))
                change(copy)
                done = subprocess.run([*UBUNTU, "env", f"THINKERER_TSC={tsc.strip()}", "bash", wsl.to_linux(copy / "build.sh"), "--check"],
                                      capture_output=True, timeout=120)
                return done.returncode

        def more(name: str, words: str):
            def change(web: Path) -> None:
                path = web / name
                path.write_text((path.read_text("utf-8") if path.exists() else "") + words, "utf-8", newline="\n")
            return change

        for what, change, want in (("nothing", lambda web: None, 0),
                                   ("a wrong type", more("src/parts.ts", '\nexport const wrong: number = "x";\n'), 1),
                                   ("a compiled file changed", more("static/main.js", "\n// changed by hand\n"), 1),
                                   ("a style changed", more("static/base.css", "\nbody{color:red}\n"), 1),
                                   ("a file left over", more("static/old.js", "export {};\n"), 1),
                                   ("a file missing", lambda web: (web / "static" / "parts.js").unlink(), 1),
                                   ("a test that fails", more("tests/zz.test.ts", 'import test from "node:test";\ntest("no", () => { throw new Error("no"); });\n'), 1)):
            with self.subTest(what=what):
                self.assertEqual(min(broken(change), 1), want)

    def test_strict(self):
        """E07: the compiler is as strict as mypy is for Python, and nothing is fetched from the internet."""
        options = json.loads((WEB / "tsconfig.json").read_text(encoding="utf-8"))["compilerOptions"]
        for name in ("strict", "noUncheckedIndexedAccess", "exactOptionalPropertyTypes", "noUnusedLocals", "noImplicitReturns",
                     "erasableSyntaxOnly", "verbatimModuleSyntax", "rewriteRelativeImportExtensions"):
            self.assertIs(options.get(name), True, name)
        for path in [*SRC.rglob("*.ts"), *SRC.rglob("*.css"), *(p for p in STATIC.rglob("*") if p.is_file())]:
            words = path.read_text(encoding="utf-8")
            with self.subTest(file=path.name):
                self.assertNotRegex(words, r"@import|url\(\s*[\"']?(https?:)?//|\bfrom\s+[\"']https?:")
                self.assertNotRegex(words, r"\.(innerHTML|outerHTML|insertAdjacentHTML)\b|\bdocument\.write\b|\beval\(|new Function\(")
                self.assertNotRegex(words, r"@ts-(ignore|nocheck|expect-error)|:\s*any\b|\bas any\b")


# ---- the contract between the two languages -------------------------------------------------------

class Inner(TypedDict):
    n: int


class Made(TypedDict):
    name: str
    size: float
    on: bool
    kind: Literal["a", "b"]
    one: Inner
    many: list[Inner]
    words: list[str]
    by_name: dict[str, Inner]
    maybe: str | None
    extra: NotRequired[int]
    free: object


GOOD = {"name": "x", "size": 1.5, "on": True, "kind": "a", "one": {"n": 1}, "many": [{"n": 2}], "words": ["w"], "by_name": {"k": {"n": 3}},
        "maybe": None, "free": [1, {"x": None}]}
BAD = [("a field missing", {k: v for k, v in GOOD.items() if k != "size"}, "size"), ("a field too many", {**GOOD, "new": 1}, "new"),
       ("a wrong type", {**GOOD, "name": 1}, "name"), ("a word for a number", {**GOOD, "size": "1"}, "size"), ("a yes for a number", {**GOOD, "size": True}, "size"),
       ("a number for a yes", {**GOOD, "on": 1}, "on"), ("a word it doesn't know", {**GOOD, "kind": "c"}, "kind"),
       ("an inner field", {**GOOD, "one": {"n": "1"}}, "one.n"), ("in a list", {**GOOD, "many": [{"n": 1}, {}]}, "many[1].n"),
       ("in a table", {**GOOD, "by_name": {"k": {"n": None}}}, "by_name.k.n"), ("nothing where something must be", {**GOOD, "name": None}, "name"),
       ("no list", {**GOOD, "words": "w"}, "words"), ("a list for one", {**GOOD, "one": [{"n": 1}]}, "one")]


class Contract(unittest.TestCase):
    def test_shapes_from_python(self):
        """E07: a view model's fields are read from its TypedDict, and written as TypeScript's types and as SHAPES.json's list."""
        import webfixtures
        shapes = webfixtures.shapes_of([Made])
        self.assertEqual(set(shapes), {"Made", "Inner"})
        self.assertEqual(shapes["Inner"], {"n": {"is": "number"}})
        self.assertEqual(shapes["Made"], {
            "name": {"is": "string"}, "size": {"is": "number"}, "on": {"is": "boolean"}, "kind": {"is": "string", "one_of": ["a", "b"]},
            "one": {"is": "Inner"}, "many": {"is": "Inner", "list": True}, "words": {"is": "string", "list": True},
            "by_name": {"is": "Inner", "map": True}, "maybe": {"is": "string", "null": True}, "extra": {"is": "number", "optional": True},
            "free": {"is": "unknown"}})
        types = webfixtures.types_of(shapes)
        for line in ("export interface Made {", "  readonly name: string;", '  readonly kind: "a" | "b";', "  readonly many: readonly Inner[];",
                     "  readonly by_name: Readonly<Record<string, Inner>>;", "  readonly maybe: string | null;", "  readonly extra?: number;",
                     "  readonly free: unknown;"):
            self.assertIn(line, types.splitlines())

        class Odd(TypedDict):
            pairs: list[list[int]]
        with self.assertRaises(TypeError):
            webfixtures.shapes_of([Odd])

    def test_problems_in_python(self):
        """E07: a fixture that doesn't fit its shape is named with the place in it."""
        import webfixtures
        shapes = webfixtures.shapes_of([Made])
        self.assertEqual(webfixtures.problems({**GOOD, "extra": 4}, "Made", shapes), [])
        for what, value, place in BAD:
            with self.subTest(what=what):
                found = webfixtures.problems(value, "Made", shapes)
                self.assertEqual([p.partition(":")[0] for p in found], [place])

    def test_what_is_committed(self):
        """E07: SHAPES.json, the TypeScript types and every fixture are what Python writes now."""
        import webfixtures
        self.assertEqual(webfixtures.stale(), [])
        shapes = json.loads((FIXTURES / "SHAPES.json").read_text(encoding="utf-8"))
        self.assertTrue({"Answer", "Live", "Problem"} <= set(shapes))
        names = {p.name for p in FIXTURES.glob("*.json")} - {"SHAPES.json", "ROUTES.json"}
        self.assertGreaterEqual(len(names), 4)
        for name in names:
            self.assertRegex(name, r"^[a-z]+(-[a-z0-9]+)+\.json$")

    def test_the_server_answers_in_the_shape(self):
        """E07: what the real server sends fits Answer, Live and Problem."""
        import webfixtures
        shapes = json.loads((FIXTURES / "SHAPES.json").read_text(encoding="utf-8"))
        with serving(views={"home": lambda ctx, query: {"x": 1}}) as get:
            for path, shape in (("/api/view/home", "Answer"), ("/api/live", "Live"), ("/api/view/ideas", "Problem")):
                self.assertEqual(webfixtures.problems(get(path), shape, shapes), [], path)


class ContractInTypeScript(Checks):
    DATA = {"good": {**GOOD, "extra": 4}, "bad": [[value, place] for _, value, place in BAD]}
    SCRIPT = r"""
    import { readFileSync, readdirSync } from "node:fs";
    const web = new URL("../", SRC);
    const read = (name) => JSON.parse(readFileSync(new URL("fixtures/" + name, web), "utf8"));
    const made = {Inner: {n: {is: "number"}}, Made: {name: {is: "string"}, size: {is: "number"}, on: {is: "boolean"}, kind: {is: "string", one_of: ["a", "b"]},
      one: {is: "Inner"}, many: {is: "Inner", list: true}, words: {is: "string", list: true}, by_name: {is: "Inner", map: true},
      maybe: {is: "string", null: true}, extra: {is: "number", optional: true}, free: {is: "unknown"}}};
    await check("the same problems", async () => {
      const { problems } = await import(new URL("tests/shapes.ts", web).href);
      assert.deepEqual(problems(DATA.good, "Made", made), []);
      for (const [value, place] of DATA.bad) assert.deepEqual(problems(value, "Made", made).map((p) => p.split(":")[0]), [place]);
    });
    await check("the routes", async () => {
      const { address, viewUrl } = await load("address.ts");
      const cases = read("ROUTES.json");
      assert.ok(cases.length > 30);
      for (const c of cases) assert.deepEqual(address(c.url) && {page: address(c.url).page, query: {...address(c.url).query}},
                                              c.page === null ? null : {page: c.page, query: c.query}, c.url);
      assert.equal(viewUrl(address("/app/a%20b%26?tab=map&in=x%3Dy")), "/api/view/app?name=a%20b%26&tab=map&in=x%3Dy");
      assert.equal(viewUrl(address("/")), "/api/view/home");
    });
    """

    def test_the_same_in_typescript(self):
        """E07: the TypeScript side finds the same problems in the same places."""
        self.passes("the same problems")

    def test_the_same_addresses(self):
        """E07, S054: both languages agree on every address of the shared table."""
        self.passes("the routes")


# ---- trees, Markdown and the shared parts ---------------------------------------------------------

class Trees(Checks):
    SCRIPT = r"""
    await check("a tree", async () => {
      const { el } = await load("dom.ts");
      assert.equal(html(el("p", {class: "a", hidden: true, title: null, lang: undefined, "data-n": 3, draggable: false}, "x ", ["<b>", [4]], null, false, undefined, "")),
                   '<p class="a" data-n="3" hidden>x &lt;b&gt;4</p>');
      assert.equal(html(el("ul", null, [1, 2].map((n) => el("li", {key: n}, n)))), "<ul><li>1</li><li>2</li></ul>");
      assert.equal(html(el("button", {act: {action: "note", target: "Piano", fields: {h: "x", on: true}}}, "Go")),
                   '<button data-act="note" data-fields="{&quot;h&quot;:&quot;x&quot;,&quot;on&quot;:true}" data-target="Piano">Go</button>');
    });
    await check("nothing unsafe", async () => {
      const { el } = await load("dom.ts");
      for (const tag of ["script", "SCRIPT", "Script", "style", "STYLE", "object", "embed", "base", "meta", "link", "animate", "set", "a b", "x>y", ""]) assert.throws(() => el(tag), tag);
      for (const name of ["onclick", "ONLOAD", "innerHTML", "INNERHTML", "outerHTML", "srcdoc", "SRCDOC", "style", "STYLE", "xlink:href", "a b", "x=\"y"]) assert.throws(() => el("p", {[name]: "alert(1)"}), name);
      for (const href of ["javascript:alert(1)", " javascript:alert(1)", "\tjava\nscript:x", "JAVASCRIPT:x", "data:text/html,x", "file:///C:/x", "//evil.example",
                          "/\\evil.example", "/\t/evil.example", "/\n/evil.example", "https://evil.example/\nx", "C:\\x", "vbscript:x", "x.html", "blob:x", ""]) {
        assert.ok(!("href" in el("a", {href}, "x").attrs), href);
        assert.ok(!Object.keys(el("a", {HREF: href}, "x").attrs).some((k) => k.toLowerCase() === "href"), "HREF " + href);
      }
      for (const src of ["https://evil.example/x.png", "//evil.example/x.png", "/\\evil.example/x.png", "/\t/evil.example/x.png", "/\n/evil.example/x.png", "javascript:x", "data:text/html,x", "data:image/svg+xml,x"]) {
        assert.ok(!("src" in el("img", {src}).attrs), src);
        assert.ok(!Object.keys(el("img", {SRC: src}).attrs).some((k) => k.toLowerCase() === "src"), "SRC " + src);
      }
      for (const src of ["/app/Piano/file/attachments/page.html", "/manual/../app/Piano/file/attachments/page.html", "/manual/%2e%2e/app/x", "/manual/", "/manual/.", "/manual/%2e", "/manual/..", "/manual/%2e%2E",
                         "/manual/a/b", "/manual/a%2fb", "/manual/a%5cb", "/manual/a?x=1", "/manual/a#x", "https://example.com/"]) {
        assert.ok(!("src" in el("iframe", {src}).attrs), src);
        assert.ok(!Object.keys(el("IFRAME", {SRC: src}).attrs).some((k) => k.toLowerCase() === "src"), "IFRAME " + src);
      }
      assert.ok(!Object.keys(el("form", {action: "/x", ACTION: "/x"}).attrs).some((k) => k.toLowerCase() === "action"));
      assert.ok(!Object.keys(el("button", {formaction: "/x", FORMACTION: "/x"}).attrs).some((k) => k.toLowerCase() === "formaction"));
      const framed = el("iframe", {src: "/manual/Piano", sandbox: "allow-scripts allow-same-origin"});
      assert.equal(framed.attrs.sandbox, "allow-popups allow-popups-to-escape-sandbox");
      const ext = el("a", {href: "https://example.com/", target: "_self", rel: ""}, "x");
      assert.deepEqual([ext.attrs.target, ext.attrs.rel], ["_blank", "noopener noreferrer"]);
    });
    await check("only el makes a tree", async () => {
      const { el, mount } = await load("dom.ts");
      const { doc, host } = newPage();
      const made = JSON.parse('{"tag": "script", "key": null, "attrs": {"src": "//evil.example/x.js"}, "css": {}, "on": {}, "children": []}');      // as a view's data could look
      assert.throws(() => mount(host, made, doc));
      assert.throws(() => el("p", null, made));
      assert.throws(() => mount(host, {...el("p"), tag: "script"}, doc));
      assert.equal(host.childNodes.length, 0);
    });
    await check("links", async () => {
      const { el } = await load("dom.ts");
      assert.equal(html(el("a", {href: "/app/Piano?tab=map"}, "x")), '<a href="/app/Piano?tab=map">x</a>');
      assert.equal(html(el("a", {href: "#you"}, "x")), '<a href="#you">x</a>');
      assert.equal(html(el("a", {href: "https://example.com/a?b=c&d"}, "x")), '<a href="https://example.com/a?b=c&amp;d" rel="noopener noreferrer" target="_blank">x</a>');
      assert.equal(html(el("img", {src: "/app/Piano/file/attachments/x.png", alt: ""})), '<img alt="" src="/app/Piano/file/attachments/x.png">');
      assert.equal(html(el("iframe", {src: "/manual/Piano", title: "m"})), '<iframe sandbox="allow-popups allow-popups-to-escape-sandbox" src="/manual/Piano" title="m"></iframe>');
    });
    await check("drawn", async () => {
      const { el, mount } = await load("dom.ts");
      const { doc, host } = newPage();
      let pressed = 0;
      mount(host, [el("p", {class: "a", css: {"--h": "#fff", left: "3px"}}, "<b>x</b>"), el("button", {on: {click: () => { pressed++; }}, disabled: true}, "Go"),
                   el("svg", {viewBox: "0 0 1 1"}, el("path", {d: "M0 0"}))], doc);
      const [p, button, svg] = host.childNodes;
      assert.equal(p.textContent, "<b>x</b>");
      assert.equal(byTag(host, "b").length, 0);
      assert.deepEqual([...p.style.props], [["--h", "#fff"], ["left", "3px"]]);
      assert.equal(svg.namespaceURI, "http://www.w3.org/2000/svg");
      assert.equal(svg.firstChild.namespaceURI, "http://www.w3.org/2000/svg");
      assert.ok(button.hasAttribute("disabled"));
      await fire(button, "click");
      assert.equal(pressed, 1);
    });
    await check("drawn again", async () => {
      const { el, mount } = await load("dom.ts");
      const { doc, host } = newPage();
      let last = "";
      const draw = (n, rows, more = {}) => mount(host, el("section", {class: "c" + n, title: n === 1 ? "t" : null, css: n === 1 ? {left: "1px"} : {top: "2px"}},
        el("h2", null, "Title " + n), n === 2 ? el("p", null, "new") : null,
        el("ul", null, rows.map((r) => el("li", {key: r}, r, el("input", {name: r})))),
        el("button", {on: {click: () => { last = "press " + n; }}}, "Go"), more.end ?? null), doc);
      draw(1, ["a", "b", "c"]);
      const section = host.firstChild, h2 = byTag(host, "h2")[0], b = byName(host, "b"), button = byTag(host, "button")[0];
      b.value = "typed"; b.focus();
      draw(2, ["c", "b", "d"], {end: "tail"});
      assert.equal(host.childNodes.length, 1);
      assert.ok(host.firstChild === section && byTag(host, "h2")[0] === h2 && byTag(host, "button")[0] === button, "the same elements stay");
      assert.ok(byName(host, "b") === b && doc.activeElement === b && b.value === "typed", "what you type in stays");
      assert.equal(section.textContent, "Title 2newcbdGotail");
      assert.deepEqual([section.getAttribute("class"), section.hasAttribute("title"), [...section.style.props]], ["c2", false, [["top", "2px"]]]);
      await fire(button, "click");
      assert.equal(last, "press 2");
      mount(host, [], doc);
      assert.equal(host.childNodes.length, 0);
    });
    await check("typed words", async () => {
      const { el, mount } = await load("dom.ts");
      const { doc, host } = newPage();
      const draw = (h, note, on, open) => mount(host, el("form", null, el("input", {type: "hidden", name: "h", value: h}), el("textarea", {name: "note", value: note}),
        el("input", {type: "checkbox", name: "on", checked: on}), el("details", {open}, el("summary", null, "More"))), doc);
      draw("1", "saved", false, false);
      const note = byName(host, "note"), on = byName(host, "on"), details = byTag(host, "details")[0];
      assert.deepEqual([byName(host, "h").value, note.value, on.checked], ["1", "saved", false]);
      draw("2", "saved again", true, true);
      assert.deepEqual([byName(host, "h").value, note.value, on.checked, details.open], ["2", "saved again", true, true]);      // nothing typed: it follows
      note.value = "mine"; on.checked = false; details.open = false;
      draw("3", "saved once more", true, true);
      assert.deepEqual([byName(host, "h").value, note.value, on.checked, details.open], ["3", "mine", false, false]);           // yours stays
    });
    await check("another box", async () => {
      const { el, mount } = await load("dom.ts");
      const { doc, host } = newPage();
      const draw = (action, target, name, h) => mount(host, el("form", {act: {action, target, fields: {h}}}, el("textarea", {name})), doc);
      const typed = () => byTag(host, "textarea")[0].value;
      draw("say", "Piano", "text", "h1"); byTag(host, "textarea")[0].value = "for Piano";
      draw("say", "Piano", "text", "h2"); assert.equal(typed(), "for Piano");          // the same box, a newer page
      for (const other of [["say", "Films", "text", "h2"], ["note", "Films", "text", "h2"], ["note", "Films", "why", "h2"]]) {
        draw(...other); assert.equal(typed(), "", other.join()); byTag(host, "textarea")[0].value = "words";
      }
    });
    await check("islands", async () => {
      const { el, mount } = await load("dom.ts");
      const { doc, host } = newPage();
      const draw = (n) => mount(host, el("div", {island: "map", class: "m" + n}), doc);
      draw(1);
      const island = host.firstChild;
      island.appendChild(doc.createElement("canvas"));
      draw(2);
      assert.ok(host.firstChild === island && island.childNodes.length === 1);
      assert.equal(island.getAttribute("class"), "m2");
      assert.equal(island.getAttribute("data-island"), "map");
    });
    """

    def test_trees(self):
        """E07, S040: a page is a plain tree of tags, attributes and texts; words are always words."""
        self.passes("a tree", "links")

    def test_unsafe_trees(self):
        """S040, S041, S046: no tree can hold a script, an event in text, HTML from a file or an address that isn't allowed."""
        self.passes("nothing unsafe", "only el makes a tree")

    def test_drawing(self):
        """E07, S040: a tree becomes elements, its words set as text."""
        self.passes("drawn")

    def test_drawing_again(self):
        """U028: drawing the page again changes only what is different: what you type, tick, open or point at stays."""
        self.passes("drawn again", "typed words", "another box", "islands")


class Markdown(Checks):
    SCRIPT = r"""
    const md = async (t) => html((await load("markdown.ts")).markdown(t));
    await check("escaped", async () => {
      const out = await md("<script>alert(1)</script>\n\n- <img src=x onerror=y>\n\n`<b>`");
      assert.ok(!out.includes("<script") && !out.includes("<img"));
      assert.ok(out.includes("&lt;script&gt;") && out.includes("<code>&lt;b&gt;</code>"));
      for (const t of ["[<b>x</b>](https://example.com)", "# <i>", "| <u> |\n|---|\n| <s> |", "> <q>", "Status: <a>", "```\n<raw>\n```", "**<b>**"])
        assert.doesNotMatch(await md(t), /<(b|i|u|s|q|raw)>|<a>/, t);
    });
    await check("blocks", async () => {
      const out = await md("# C# notes\nStatus: APPROVED\nOrigin: test\n\n- [x] done\n- [ ] open\n  - nested\n\n3. third\n4. fourth\n\n" +
                           "| A | B |\n|---|---|\n| 1 | **2** |\n\n```\n<raw>\n```\n\n> quoted _it_\n\n---\n\nplain\ntwo");
      for (const need of ["<h1>C# notes</h1>", '<dl class="fields">', "<dt>Status</dt><dd>APPROVED</dd>", '<input checked disabled type="checkbox">',
                          "open<ul><li>nested</li></ul></li>", '<ol start="3"><li>third</li><li>fourth</li></ol>', "<td><strong>2</strong></td>", "<th>A</th>",
                          "<pre><code>&lt;raw&gt;</code></pre>", "<blockquote><p>quoted <em>it</em></p></blockquote>", "<hr>", "<p>plain two</p>"])
        assert.ok(out.includes(need), need + "\nnot in\n" + out);
      assert.equal(await md("## Two ##\r\n\r\ntext\r\n"), "<h2>Two</h2><p>text</p>");
      assert.equal(await md("a_b_c and 2*3*4 and **bold** *it*"), "<p>a_b_c and 2*3*4 and <strong>bold</strong> <em>it</em></p>");
      assert.equal(await md("- a\n  goes on\n1. b"), "<ul><li>a goes on</li></ul><ol><li>b</li></ol>");
      assert.equal(await md(""), "");
    });
    await check("links", async () => {
      for (const [href, want] of [["ideas/proposals/a.md", "/idea/a"], ["proposals/a.md", "/idea/a"], ["../proposals/a%20b.md", "/idea/a%20b"], ["lab/x/PROGRESS.md", "/idea/x"],
                                  ["lab/x", "/idea/x"], ["/app/Piano?tab=map", "/app/Piano?tab=map"], ["/idea/x#top", "/idea/x#top"]])
        assert.equal(await md(`[w](${href})`), `<p><a href="${want}">w</a></p>`, href);
      assert.equal(await md("[w](https://example.com/a_(b)) and (c)"), '<p><a href="https://example.com/a_(b)" rel="noopener noreferrer" target="_blank">w</a> and (c)</p>');
      assert.equal(await md("see [**w**](https://example.com/a_b_c) now"),
                   '<p>see <a href="https://example.com/a_b_c" rel="noopener noreferrer" target="_blank"><strong>w</strong></a> now</p>');
    });
    await check("unsafe links", async () => {
      for (const href of ["javascript:alert(1)", "JavaScript:alert(1)", "file:///C:/x", "C:\\Projects\\x", "../../outside.md", "/abs", "//evil.example", "/manual/x", "/api/live",
                          "data:text/html,x", "../inbox.md", "ideas/proposals/_template.md", "ideas/proposals/../../state/x.md", "lab/../state", "lab/..", "proposals/a%2Fb.md", "#x"])
        assert.equal(await md(`[x](${href})`), "<p>x</p>", href);
    });
    await check("odd texts", async () => {
      const { markdown } = await load("markdown.ts");
      const began = performance.now();
      for (const t of [">".repeat(5000) + " x", Array.from({length: 3000}, (_, i) => " ".repeat(i) + "- x").join("\n"), "*a ".repeat(20000), "**a ".repeat(20000), "_a ".repeat(20000),
                       "[".repeat(50000), "[a](".repeat(20000), "`".repeat(50001), "|".repeat(50000) + "\n|---|", "```\nnever closed", "- ", "#", "1.", ">", "|", "\u0000\uFFFF"]) markdown(t);
      assert.ok(performance.now() - began < 5000, "slow: " + (performance.now() - began));
      assert.ok(text(markdown("```\nnever closed")).includes("never closed"));
      assert.ok(text(markdown(">".repeat(5000) + " deep words")).includes("deep words"));
    });
    await check("the head", async () => {
      const { splitHead } = await load("markdown.ts");
      const h = splitHead("# A title\nStatus: PROPOSED\nCost estimate: about 1 window\n\n## Your notes\nx: y\n");
      assert.deepEqual([h.title, {...h.fields}, h.body], ["A title", {Status: "PROPOSED", "Cost estimate": "about 1 window"}, "## Your notes\nx: y\n"]);
    });
    """

    def test_everything_is_words(self):
        """S040: HTML in a document is shown as text, wherever it stands."""
        self.passes("escaped")

    def test_blocks(self):
        """U013: headings, the head's fields, tick boxes, nested lists, numbers kept, tables, code blocks and quotes."""
        self.passes("blocks", "the head")

    def test_links(self):
        """U014, U015: links in old and new documents lead to the app's own pages, and web links open in a new tab."""
        self.passes("links")

    def test_unsafe_links(self):
        """S041: any other link is its words, without a link."""
        self.passes("unsafe links")

    def test_odd_texts(self):
        """S040: a document that is nested deep, never closed or very long can't stop the page."""
        self.passes("odd texts")


class Parts(Checks):
    SCRIPT = r"""
    await check("moons", async () => {
      const { moon } = await load("parts.ts");
      const lit = (t) => classed(t, "lit").map((x) => html(x));
      assert.deepEqual(lit(moon(0, 13)), []);
      assert.deepEqual(lit(moon(1, 13)), ['<circle class="lit" cx="14.5" cy="14.5" r="13"></circle>']);
      assert.deepEqual(lit(moon(1e-9, 13)), ['<path class="lit" d="M14.5 1.5A13 13 0 0 1 14.5 27.5A13.00 13 0 0 0 14.5 1.5z"></path>']);
      assert.deepEqual(lit(moon(.75, 10)), ['<path class="lit" d="M11.5 1.5A10 10 0 0 1 11.5 21.5A5.00 10 0 0 1 11.5 1.5z"></path>']);
      assert.ok(classed(moon(null, 13), "none").length === 1 && lit(moon(null, 13)).length === 0);
      assert.equal(classed(moon(0, 13), "none").length, 0);
      for (const f of [NaN, -1, 2, Infinity]) assert.doesNotMatch(html(moon(f, 13)), /NaN|Infinity/);
      assert.equal(moon(.5, 13).attrs["aria-hidden"], "true");
    });
    await check("the message box", async () => {
      const { messageBox } = await load("parts.ts");
      const t = messageBox({act: {action: "say", target: "Piano", fields: {h: "x"}}, label: "Your message", hint: "What next?", send: "Send"});
      assert.equal(t.tag, "form");
      assert.deepEqual([t.attrs["data-act"], t.attrs["data-target"], JSON.parse(t.attrs["data-fields"])], ["say", "Piano", {h: "x"}]);
      const [area] = flat(t).filter((x) => x.tag === "textarea");
      assert.deepEqual([area.attrs.name, area.attrs.placeholder], ["text", "What next?"]);
      assert.equal(having(t, "for", area.attrs.id).map(text).join(), "Your message");
      assert.equal(flat(t).filter((x) => x.tag === "button" && x.attrs.type === "submit").map(text).join(), "Send");
    });
    await check("covers", async () => {
      const { cover } = await load("parts.ts");
      const t = cover({name: "Piano", title: "Piano <Practice>", hue: "sun"});
      assert.ok(text(t).startsWith("PP"));
      assert.equal(classed(t, "cover").length, 1);
      assert.equal(classed(t, "cover")[0].attrs["data-hue"], "sun");
      assert.equal(text(cover({name: "x", title: "", hue: "sun"})).slice(0, 1), "X");
      const badHue = cover({name: "x", title: "\u{1F3B9} keys", hue: "nope"});
      assert.ok(text(badHue).startsWith("\u{1F3B9}K"));
      assert.equal(classed(badHue, "cover")[0].attrs["data-hue"], "cobalt");
    });
    """

    def test_moons(self):
        """M022: nothing lit for 0, a full circle for 1, a crescent in between; a dashed one when nothing builds it."""
        self.passes("moons")

    def test_the_message_box(self):
        """S047: a labelled box and its button, as data an action can be posted from."""
        self.passes("the message box")

    def test_covers(self):
        """E07: an app's cover until its drawing comes (step 63): its letters on its own colour."""
        self.passes("covers")


# ---- the app: pages, actions, live ----------------------------------------------------------------

class Page(Checks):
    SCRIPT = r"""
    async function open(url = "/app/Piano", more = {}) {        // the app on a made-up page, with a made-up server
      const { createApp } = await load("app.ts");
      const { el } = await load("dom.ts");
      const { doc, host: body } = newPage();
      const add = (id) => { const e = doc.createElement("div"); e.setAttribute("id", id); return body.appendChild(e); };
      const w = {doc, body, page: add("page"), side: add("side"), notice: add("notice"), offline: add("offline"), url, urls: [], asked: [], timers: [], themes: [],
                 live: "1", h: "h1", token: "t1", views: 0, down: false, titles: [], back: null, hold: null, reply: null, styles: []};
      w.offline.hidden = true;
      const answer = (page, q) => ({page, view: {name: q.get("name") ?? "", tab: q.get("tab") ?? "", h: w.h}, side: {apps: 2}, live: w.live, theme: w.night ? "night" : "day", token: w.token, notice: null, go: null, ...w.extra});
      const env = {doc, body, page: w.page, side: w.side, notice: w.notice, offline: w.offline, token: "t0",
        here: () => w.url, push: (u) => { w.url = u; w.urls.push(["push", u]); }, replace: (u) => { w.url = u; w.urls.push(["replace", u]); },
        style: (n) => { w.styles.push(n); }, onBack: (fn) => { w.back = fn; }, every: (ms, fn) => { w.timers.push([ms, fn]); }, theme: (t) => { w.themes.push(t); }, title: (t) => { w.titles.push(t); },
        fetch: async (u, init) => {
          w.asked.push([u, init]);
          if (w.hold) await w.hold(u);
          if (w.down) throw new TypeError("Failed to fetch");
          const at = new URL(u, "http://x"), say = (status, body) => ({ok: status < 400, status, json: async () => { if (body === undefined) throw new SyntaxError("not JSON"); return body; }});
          if (w.reply) { const r = w.reply(at, init); if (r) return say(...r); }
          if (at.pathname === "/api/live") return say(200, {live: w.live, theme: w.night ? "night" : "day"});
          if (at.pathname.startsWith("/api/view/")) { w.views++; return say(200, answer(at.pathname.slice(10), at.searchParams)); }
          if (at.pathname === "/api/act") return say(200, {...answer("app", new URLSearchParams("name=Piano")), notice: "Saved <b>it</b>."});
          return say(404, {error: "Nothing here.", why: "missing"});
        }, ...more.env};
      const pages = {app: {title: (v) => v.name, draw: (v) => [el("h1", null, v.name + " " + v.tab), el("a", {href: "/apps"}, "Apps"), el("a", {href: "https://example.com"}, "Web"),
        el("a", {href: "/manual/Piano"}, "Manual"), el("a", {href: "#you"}, "You"), el("form", {act: {action: "note", target: v.name, fields: {fixed: 1}}}, el("input", {type: "hidden", name: "h", value: v.h}), el("textarea", {name: "text"}),
        el("input", {type: "checkbox", name: "on"}), el("button", {type: "submit"}, "Save")), el("button", {type: "button", act: {action: "stop", target: "x", fields: {}}}, "Stop")]},
        apps: {title: () => "Apps", styles: ["apps.css"], draw: () => el("h1", null, "All apps")}, ...more.pages};
      w.app = createApp(env, pages, {draw: (s) => el("p", null, s.apps + " apps")});
      await w.app.start(); await settle();
      w.link = (words) => byTag(body, "a").find((a) => a.textContent === words);
      w.form = () => byTag(body, "form")[0];
      w.posts = () => w.asked.filter(([, i]) => i?.method === "POST").map(([u, i]) => ({url: u, headers: i.headers, ...JSON.parse(i.body)}));
      return w;
    }
    await check("a page opens", async () => {
      const w = await open("/app/Piano?tab=map");
      assert.equal(w.asked[0][0], "/api/view/app?name=Piano&tab=map");
      assert.equal(byTag(w.page, "h1")[0].textContent, "Piano map");
      assert.equal(w.side.textContent, "2 apps");
      assert.deepEqual([w.titles.at(-1), w.themes.at(-1)], ["Piano", "day"]);
      assert.deepEqual(w.timers.map(([ms]) => ms), [10000]);
      assert.deepEqual(w.styles, []);
      await w.app.go("/apps"); await w.app.go("/app/Piano"); await w.app.go("/apps");
      assert.deepEqual(w.styles, ["apps.css"]);                      // a page's own styles, once
    });
    await check("another page's box", async () => {
      const w = await open("/app/Piano");
      byName(w.page, "text").value = "words for Piano"; byName(w.page, "on").checked = true;
      await w.app.go("/app/Films"); await settle();
      assert.equal(w.form().getAttribute("data-target"), "Films");
      assert.deepEqual([byName(w.page, "text").value, byName(w.page, "on").checked], ["", false]);      // never sent to another app
      const v = await open("/app/Piano");
      byName(v.page, "text").value = "words for Piano";
      await v.app.go("/app/Piano?tab=work"); await settle();
      assert.equal(byName(v.page, "text").value, "words for Piano");                                     // the same app: they stay
    });
    await check("links", async () => {
      const w = await open();
      const e = await fire(w.link("Apps"), "click");
      assert.ok(e.defaultPrevented);
      assert.deepEqual(w.urls, [["push", "/apps"]]);
      assert.equal(w.page.textContent, "All apps");
      const v = await open();
      for (const [words, more] of [["Web", {}], ["Manual", {}], ["You", {}], ["Apps", {ctrlKey: true}], ["Apps", {shiftKey: true}], ["Apps", {metaKey: true}], ["Apps", {button: 1}]])
        assert.ok(!(await fire(v.link(words), "click", more)).defaultPrevented, words);
      assert.deepEqual(v.urls, []);
      v.url = "/apps"; v.back(); await settle();
      assert.equal(v.page.textContent, "All apps");
      assert.deepEqual(v.urls, []);
    });
    await check("sent on", async () => {
      const w = await open("/idea/x", {env: {}});
      w.reply = (at) => at.pathname === "/api/view/idea" ? [200, {page: "idea", view: null, side: null, live: "1", theme: "day", token: "t1", notice: null, go: "/app/Piano"}] : null;
      await w.app.go("/idea/x"); await settle();
      assert.deepEqual(w.urls.at(-1), ["replace", "/app/Piano"]);
      assert.equal(byTag(w.page, "h1")[0].textContent, "Piano ");
    });
    await check("live", async () => {
      const w = await open();
      const [, tick] = w.timers[0];
      const area = byName(w.page, "text"), before = w.views;
      area.value = "half a thought"; area.focus();
      tick(); await settle();
      assert.equal(w.views, before);
      w.live = "2"; w.h = "h2"; w.night = true;
      tick(); await settle();
      assert.equal(w.views, before + 1);
      assert.ok(byName(w.page, "text") === area && area.value === "half a thought" && w.doc.activeElement === area);
      assert.equal(byName(w.page, "h").value, "h2");
      assert.equal(w.themes.at(-1), "night");
      tick(); await settle();
      assert.equal(w.views, before + 1);
    });
    await check("not connected", async () => {
      const w = await open();
      const [, tick] = w.timers[0], before = w.views;
      w.down = true; tick(); await settle();
      assert.equal(w.offline.hidden, false);
      assert.equal(byTag(w.page, "h1")[0].textContent, "Piano ");
      w.down = false; w.reply = (at) => at.pathname === "/api/live" ? [500, {error: "x", why: "failed"}] : null;
      tick(); await settle();
      assert.equal(w.offline.hidden, true);
      w.reply = null; w.live = "new server"; tick(); await settle();
      assert.equal(w.views, before + 1);
    });
    await check("an action", async () => {
      const w = await open("/app/Piano?tab=map");
      const before = w.views;
      byName(w.page, "text").value = "two\nlines"; byName(w.page, "on").checked = true;
      w.h = "h2";                                                   // the action changes the text, so the new page has another hash
      const e = await fire(w.form(), "submit");
      assert.ok(e.defaultPrevented);
      const [post] = w.posts();
      assert.deepEqual([post.url, post.action, post.target, post.fields, post.at], ["/api/act", "note", "Piano", {fixed: 1, h: "h1", text: "two\nlines", on: true}, "/app/Piano?tab=map"]);
      assert.deepEqual([post.headers["Content-Type"], post.headers["X-Token"]], ["application/json", "t1"]);
      assert.equal(w.notice.textContent, "Saved <b>it</b>.");
      assert.equal(byTag(w.notice, "b").length, 0);
      assert.deepEqual([byName(w.page, "text").value, byName(w.page, "on").checked, byName(w.page, "h").value], ["", false, "h2"]);
      assert.equal(w.views, before);                                 // the answer brought the page
      await fire(byName(w.page, "text"), "click");
      assert.equal(w.posts().length, 1);                             // clicking inside a form doesn't send it
      await fire(byTag(w.page, "button").at(-1), "click");
      assert.deepEqual([w.posts()[1].action, w.posts()[1].fields], ["stop", {}]);
    });
    await check("submitter and edit form", async () => {
      const { el } = await load("dom.ts");
      let saved = "old line";
      const w = await open("/apps", {pages: {settings: {title: () => "Edit", draw: (v) =>
        el("form", {act: {action: "edit", target: "Piano", fields: {}}},
          el("input", {name: "line", value: v.line}),
          el("input", {name: "skip", value: "ignored", disabled: true}),
          el("button", {type: "submit", name: "decision", value: "APPROVED"}, "Approve"),
          el("button", {type: "submit", name: "decision", value: "REJECTED"}, "Reject"))}}});
      w.reply = (at, init) => {
        if (at.pathname === "/api/view/settings") return [200, {page: "settings", view: {line: saved}, side: null, live: w.live, theme: "day", token: w.token, notice: null, go: null}];
        if (at.pathname === "/api/act") {
          saved = JSON.parse(init.body).fields.line;
          return [200, {page: "settings", view: {line: saved}, side: null, live: w.live, theme: "day", token: w.token, notice: "Saved.", go: null}];
        }
        return null;
      };
      await w.app.go("/settings"); await settle();
      const box = byName(w.page, "line"), approve = byTag(w.page, "button")[0];
      assert.equal(box.value, "old line");
      box.value = "new line";
      await fire(w.form(), "submit", {submitter: approve});
      const [post] = w.posts();
      assert.deepEqual(post.fields, {line: "new line", decision: "APPROVED"});
      assert.equal(byName(w.page, "line").value, "new line");        // an edit form shows what was saved, not blank or old
      saved = "later line"; w.live = "2"; w.timers[0][1](); await settle();
      assert.equal(byName(w.page, "line").value, "later line");      // not dirty any more: follows the server
    });
    await check("an action that is refused", async () => {
      for (const [status, why] of [[409, "stale"], [409, "busy"], [413, "too_big"], [500, "failed"]]) {
        const w = await open();
        w.reply = (at) => at.pathname === "/api/act" ? [status, {error: "It changed <i>since</i>.", why}] : null;
        byName(w.page, "text").value = "my words"; w.h = "h2"; w.live = "2";
        await fire(w.form(), "submit");
        assert.equal(w.notice.textContent.includes("It changed <i>since</i>."), true, why);
        assert.equal(byName(w.page, "text").value, "my words");
        assert.equal(byName(w.page, "h").value, "h2");               // the page is fresh, your words are still there
        assert.equal(w.posts().length, 1);
      }
    });
    await check("an old token", async () => {
      const w = await open();
      w.token = "t2";
      w.reply = (at, init) => at.pathname === "/api/act" && init.headers["X-Token"] !== "t2" ? [403, {error: "This page was open from before.", why: "token"}] : null;
      byName(w.page, "text").value = "my words";
      await fire(w.form(), "submit");
      assert.equal(w.posts().length, 1);                             // never sent again by itself
      assert.equal(byName(w.page, "text").value, "my words");
      await fire(w.form(), "submit");
      assert.deepEqual(w.posts().map((p) => p.headers["X-Token"]), ["t1", "t2"]);
      assert.equal(byName(w.page, "text").value, "");
    });
    await check("no connection", async () => {
      const w = await open();
      byName(w.page, "text").value = "my words";
      w.down = true;
      await fire(w.form(), "submit");
      assert.equal(w.offline.hidden, false);
      assert.equal(byName(w.page, "text").value, "my words");
      assert.match(w.notice.textContent, /not sent|not connected/i);
      w.down = false; w.reply = (at) => at.pathname === "/api/act" ? [200, undefined] : null;      // an answer that isn't JSON
      await fire(w.form(), "submit");
      assert.equal(byName(w.page, "text").value, "my words");
      assert.notEqual(w.notice.textContent, "");
    });
    await check("pressed twice", async () => {
      const w = await open();
      let free; w.hold = () => new Promise((r) => { free = r; });
      byName(w.page, "text").value = "once";
      fire(w.form(), "submit"); fire(w.form(), "submit"); await settle();
      assert.equal(w.posts().length, 1);
      w.hold = null; free(); await settle();
      byName(w.page, "text").value = "twice";
      await fire(w.form(), "submit");
      assert.equal(w.posts().length, 2);
      const all = []; w.hold = (u) => u === "/api/act" ? new Promise((r) => { all.push(r); }) : null;
      const pressed = [1, 2, 1].map((k) => w.app.act("undo", "Piano", {k})); await settle();
      assert.deepEqual(w.posts().slice(2).map((p) => p.fields.k), [1, 2]);          // another line's button is another press
      w.hold = null; for (const go of all) go();
      assert.deepEqual(await Promise.all(pressed), [true, true, false]);
    });
    await check("typed while it is sent", async () => {
      const w = await open();
      let free; w.hold = () => new Promise((r) => { free = r; });
      byName(w.page, "text").value = "first";
      fire(w.form(), "submit"); await settle();
      byName(w.page, "text").value = "first and more";
      w.hold = null; free(); await settle();
      assert.equal(byName(w.page, "text").value, "first and more");
    });
    await check("late answers", async () => {
      const w = await open();
      const free = {}; w.hold = (u) => u.includes("Slow") ? new Promise((r) => { free.slow = r; }) : null;
      const slow = w.app.go("/app/Slow"); await settle();
      await w.app.go("/apps"); free.slow(); await slow; await settle();
      assert.equal(w.page.textContent, "All apps");
      assert.equal(w.url, "/apps");
      w.hold = (u) => u.startsWith("/api/act") ? new Promise((r) => { free.act = r; }) : null;
      const act = w.app.act("note", "x", {}); await settle();
      await w.app.go("/app/Piano"); w.hold = null; free.act(); await act; await settle();
      assert.equal(byTag(w.page, "h1")[0].textContent, "Piano ");
      assert.equal(w.url, "/app/Piano");
      const v = await open();                                         // a refresh is no wish: it neither draws over one nor stops one
      v.hold = (u) => u.includes("Piano") ? new Promise((r) => { free.refresh = r; }) : null;
      v.live = "2"; v.timers[0][1](); await settle();
      await v.app.go("/apps"); free.refresh(); await settle();
      assert.equal(v.page.textContent, "All apps");
      v.hold = (u) => u.includes("Films") ? new Promise((r) => { free.films = r; }) : null;
      const films = v.app.go("/app/Films"); await settle();
      v.live = "3"; v.timers[0][1](); await settle();
      free.films(); await films; await settle();
      assert.equal(byTag(v.page, "h1")[0].textContent, "Films ");
    });
    await check("done, but no page", async () => {
      const w = await open(), before = w.views;
      w.reply = (at) => at.pathname === "/api/act" ? [200, {page: "app", view: null, side: null, live: "1", theme: "day", token: "t1", notice: "Saved.", go: null}] : null;
      byName(w.page, "text").value = "my words";
      await fire(w.form(), "submit");
      assert.equal(w.views, before + 1);
      assert.deepEqual([w.notice.textContent, byName(w.page, "text").value], ["Saved.", ""]);
    });
    await check("an action that moves you", async () => {
      const w = await open();
      w.reply = (at) => at.pathname === "/api/act" ? [200, {page: "app", view: null, side: null, live: "1", theme: "day", token: "t1", notice: "Approved.", go: "/apps"}] : null;
      await fire(w.form(), "submit");
      assert.deepEqual(w.urls, [["push", "/apps"]]);
      assert.equal(w.page.textContent, "All apps");
      assert.equal(w.notice.textContent, "Approved.");
    });
    await check("no page", async () => {
      const w = await open();
      w.reply = (at) => at.pathname.startsWith("/api/view/") ? [404, {error: "This page isn't <built> yet.", why: "missing"}] : null;
      await w.app.go("/settings"); await settle();
      assert.ok(w.page.textContent.includes("This page isn't <built> yet."));
      assert.equal(byTag(w.page, "a")[0].getAttribute("href"), "/");
      w.reply = null;
      await w.app.go("/ideas"); await settle();                      // the server has it, this script doesn't draw it
      assert.ok(w.page.textContent.length > 0);
      await w.app.go("//evil.example"); await settle();
      assert.ok(!w.urls.some(([, u]) => u.includes("evil")));
    });
    await check("a page that can't be drawn", async () => {
      const w = await open("/app/Piano", {pages: {settings: {title: () => "S", draw: () => { throw new Error("broken"); }}}});
      await w.app.go("/settings"); await settle();
      assert.match(w.page.textContent, /couldn't be drawn/);
      await w.app.go("/apps"); await settle();
      assert.equal(w.page.textContent, "All apps");
    });
    await check("islands", async () => {
      const { el } = await load("dom.ts");
      const calls = [];
      const w = await open("/activity", {pages: {activity: {title: () => "A", draw: () => el("div", {island: "map"}), islands: {map: (host, view) => {
        calls.push("open"); return {update: (v) => { calls.push("update " + v.h); }, close: () => { calls.push("close"); }}; }}}}});
      assert.deepEqual(calls, ["open"]);
      w.live = "2"; w.h = "h2"; w.timers[0][1](); await settle();
      assert.deepEqual(calls, ["open", "update h2"]);
      await w.app.go("/apps"); await settle();
      assert.deepEqual(calls, ["open", "update h2", "close"]);
    });
    """

    def test_a_page_opens(self):
        """E07: the address says which view to ask for; the page, the side panel, the title and the theme come from the answer."""
        self.passes("a page opens", "no page", "a page that can't be drawn")

    def test_links_and_back(self):
        """E07, U015: the app's own links change the page without a reload; other links and Ctrl-click are the browser's."""
        self.passes("links", "sent on", "late answers")

    def test_live(self):
        """Z33, U028, U030: every 10 seconds it asks for the version, and draws again only when that changed; what you type stays."""
        self.passes("live", "islands")

    def test_not_connected(self):
        """Z33: "Not connected" while the server is gone, and gone when it is back."""
        self.passes("not connected", "no connection")

    def test_an_action(self):
        """S047, S048: an action is posted once with the page's token and address, and its answer is the page."""
        self.passes("an action", "submitter and edit form", "pressed twice", "an action that moves you", "done, but no page")

    def test_your_words_stay(self):
        """S047, S048, S056: refused, stale, an old token or no connection: your words are still in the box, and nothing is sent again by itself."""
        self.passes("an action that is refused", "an old token", "typed while it is sent", "another page's box")


# ---- in a real browser ----------------------------------------------------------------------------

class serving:
    """A real server on the committed static\\ files, with made-up views; `get(path)` answers its JSON."""

    def __init__(self, views=None, actions=None) -> None:
        self.site = site.Site(views=views or {}, actions=actions or {}, attach={}, live=lambda ctx: "1", side=None)

    def __enter__(self):
        import http.client
        self.root = support.temp_root()
        data = self.root.__enter__()
        for name in ("ideas", "projects", "state"):
            (data / name).mkdir()
        app = data / "projects" / "Demo"
        app.mkdir()
        (app / "app.json").write_text(json.dumps({"name": "Demo", "title": "Demo", "kind": "built_here"}), encoding="utf-8")
        self.server = server.make_server(lambda: Context.load(str(data), env={}), port=0, site=self.site)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

        def get(path: str):
            c = http.client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=20)
            try:
                c.request("GET", path)
                return json.loads(c.getresponse().read())
            finally:
                c.close()
        get.base = self.base                               # type: ignore[attr-defined]
        return get

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)
        self.root.__exit__(*exc)


def in_edge(url: str, size: str = "1200,900", picture: Path | None = None) -> tuple[str, str]:
    """(the page as it stands after its script ran, what the browser had to say): Edge without a window, in a profile of its own.

    Git Bash sets __COMPAT_LAYER, with which Edge starts itself anew and ends at once, so it isn't passed on. Edge's helpers can hold
    the profile for a moment after it ended, so its folder is deleted with patience."""
    profile = tempfile.mkdtemp(prefix="thinkerer-test-edge-")
    try:
        cmd = [str(EDGE), "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions", "--disable-sync", "--mute-audio",
               f"--user-data-dir={profile}", f"--window-size={size}", "--virtual-time-budget=6000", "--enable-logging=stderr", "--v=0"]
        cmd += [f"--screenshot={picture}"] if picture else ["--dump-dom"]
        env = {k: v for k, v in os.environ.items() if k.upper() != "__COMPAT_LAYER"}
        done = subprocess.run([*cmd, url], capture_output=True, timeout=60, env=env)
        return done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace")
    finally:
        for _ in range(100):
            shutil.rmtree(profile, ignore_errors=True)
            if not os.path.exists(profile):
                break
            time.sleep(0.1)


@unittest.skipUnless(EDGE, "Edge isn't on this PC")
class InTheBrowser(unittest.TestCase):
    def test_edge_would_say_so(self):
        """S046: what the browser tests look for does show up when a page breaks its policy or its script fails (or they would pass on silence)."""
        from http.server import BaseHTTPRequestHandler, HTTPServer

        class Bad(BaseHTTPRequestHandler):
            def do_GET(self):
                script = self.path.endswith(".js")
                self.send_response(200)
                self.send_header("Content-Type", "text/javascript" if script else "text/html")
                self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'")
                self.end_headers()
                self.wfile.write(b"nothing.here();" if script else b'<!doctype html><p style="color:red">x</p><script src="/a.js"></script>')

            def log_message(self, *args):
                pass
        with HTTPServer(("127.0.0.1", 0), Bad) as bad:
            threading.Thread(target=bad.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
            try:
                page, said = in_edge(f"http://127.0.0.1:{bad.server_address[1]}/")
            finally:
                bad.shutdown()
        self.assertIn("<p style=", page)
        self.assertIn("Content Security Policy", said)
        self.assertRegex(said, r"CONSOLE.*(Uncaught|SyntaxError|TypeError)")

    def test_the_base_runs(self):
        """E07, S046, S051: in a real browser, under the page's own policy, the script asks for the page and draws the answer."""
        with serving() as get:
            page, said = in_edge(get.base + "/settings")
        self.assertRegex(page, r'<main id="page"[^>]*>.*isn.t built yet', page[-2000:])
        self.assertIn('<p id="offline"', page)
        self.assertRegex(page, r'<p id="offline"[^>]*\shidden')
        self.assertNotIn("Content Security Policy", said)
        self.assertNotRegex(said, r"CONSOLE.*(Uncaught|SyntaxError|TypeError)")


if __name__ == "__main__":
    unittest.main()
