import test from "node:test";
import assert from "node:assert/strict";
import type { Tree } from "../src/dom.ts";
import { inline, markdown, splitHead } from "../src/markdown.ts";

function html(t: Tree | string | readonly (Tree | string)[]): string {
  if (typeof t === "string") return t.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
  if (!("tag" in t)) return t.map(html).join("");
  const attrs = Object.entries(t.attrs).map(([k, v]) => ` ${k}="${String(v)}"`).join("");
  return `<${t.tag}${attrs}>${html(t.children)}</${t.tag}>`;
}
const md = (text: string): string => html(markdown(text));

test("markdown: everything is words", () => {
  const out = md("<script>alert(1)</script>\n\n- <img src=x>\n\n`<b>`");
  assert.ok(!out.includes("<script") && !out.includes("<img"));
  assert.ok(out.includes("&lt;script&gt;") && out.includes("<code>&lt;b&gt;</code>"));
});

test("markdown: v1's blocks", () => {
  const out = md("# C# notes\nStatus: APPROVED\n\n- [x] done\n- [ ] open\n  - nested\n\n3. third\n4. fourth\n\n" +
    "| A | B |\n|---|---|\n| 1 | **2** |\n\n```\n<raw>\n```\n\n> quoted _it_");
  for (const need of ["<h1>C# notes</h1>", "<dl class=\"fields\">", "<dt>Status</dt>", "open<ul><li>nested</li></ul></li>", "<ol start=\"3\">",
    "<td><strong>2</strong></td>", "<pre><code>&lt;raw&gt;</code></pre>", "<blockquote><p>quoted <em>it</em></p></blockquote>"]) {
    assert.ok(out.includes(need), need);
  }
  assert.equal(md("\uFEFF## Two ##\r\n"), "<h2>Two</h2>");
});

test("markdown: emphasis across and inside", () => {
  assert.equal(html(inline("a_b_c 2*3*4 **bold** *it*")), "a_b_c 2*3*4 <strong>bold</strong> <em>it</em>");
  assert.equal(html(inline("*a **b** c*")), "<em>a <strong>b</strong> c</em>");
  assert.equal(html(inline("**a *b* c** _d_")), "<strong>a <em>b</em> c</strong> <em>d</em>");
});

test("markdown: links into the app, and brackets in an address", () => {
  for (const [from, to] of [["ideas/proposals/a.md", "/idea/a"], ["../proposals/a%20b.md", "/idea/a%20b"], ["lab/x/PROGRESS.md", "/idea/x"],
    ["/app/Piano?tab=map", "/app/Piano?tab=map"]] as const) {
    assert.equal(html(inline(`[w](${from})`)), `<a href="${to}">w</a>`, from);
  }
  assert.ok(html(inline("[w](https://example.com/a_(b)) (c)")).startsWith("<a href=\"https://example.com/a_(b)\""));
});

test("markdown: any other link is its words", () => {
  for (const href of ["javascript:x", "C:\\x", "../../out.md", "/abs", "//e.example", "../inbox.md", "proposals/_template.md", "lab/..", "proposals/a%2Fb.md", "#x"]) {
    assert.equal(md(`[x](${href})`), "<p>x</p>", href);
  }
});

test("markdown: odd texts end soon", () => {
  const began = performance.now();
  for (const t of [">".repeat(100_000), "*a ".repeat(33_000), "[a](".repeat(25_000), "[".repeat(100_000), "- " + " ".repeat(100_000) + "\u2028",
    "# " + " ".repeat(100_000) + "x", "|".repeat(50_000) + "\n" + "|---".repeat(25_000), "`".repeat(100_001),
    "- [ ] " + " ".repeat(100_000), Array.from({ length: 2000 }, (_, i) => " ".repeat(i) + "- x").join("\n")]) {
    markdown(t);
  }
  assert.ok(performance.now() - began < 5000);
  assert.deepEqual(splitHead("\uFEFF# T\nStatus: A\n\n## N\nx").fields, { Status: "A" });
});
