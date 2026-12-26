// The Markdown the project's files are written in, as trees: v1's md, inline and split_head. Everything is words,
// so no HTML from a file ever reaches the page. Every pass is linear: no text may take long or run out of stack.

import { address, segment } from "./address.ts";
import { el, type Child, type Tree } from "./dom.ts";

type Piece = Tree | string;

const DEEPEST = 20;                          // a quote or list deeper than this is plain text
const LIST_LINE = /^( *)([-*+]|\d+[.)])\s+([^]*)$/;
const FIELD_LINE = /^[A-Z][A-Za-z ]{0,30}:(\s|$)/;
const HEAD_LINE = /^(#{1,6})\s+([^]*)$/;
const RULE_LINE = /^(-{3,}|\*{3,}|_{3,})$/;
const SEPARATOR_CELL = /^:?-{2,}:?$/;
const WORD = /[\p{L}\p{N}_]/u;
const SPACE = /\s/;

const unix = (text: string): string => text.replace(/^\uFEFF/, "").replaceAll("\r\n", "\n");

// ---- links ----------------------------------------------------------------------------------------

/** Where a link of a document leads in the app; null shows its words without a link. */
function target(href: string): string | null {
  if (/\p{Cc}/u.test(href)) return null;
  if (/^https?:\/\//i.test(href)) return href;
  if (href.startsWith("/")) return address(href) === null ? null : href;
  if (/^[a-z][a-z0-9+.-]*:/i.test(href) || href.startsWith("\\") || href.startsWith("#")) return null;
  const path = (href.split("#", 1)[0] ?? "").replaceAll("\\", "/").replace(/^(?:\.\.?\/)+/, "");
  let parts = path.split("/").map((p) => (p === "" ? "" : segment(p)));
  if (parts.some((p) => p === null)) return null;                   // "..", a hidden "/", a broken "%"
  if (parts[0] === "ideas" && parts[1] === "proposals") parts = parts.slice(1);
  let name = "";
  const file = parts[1] ?? "";
  if (parts[0] === "proposals" && parts.length === 2 && file.endsWith(".md")) name = file.slice(0, -3);
  else if (parts[0] === "lab") name = file;
  return name === "" || name.startsWith("_") ? null : "/idea/" + encodeURIComponent(name);
}

interface Link { readonly from: number; readonly to: number; readonly label: string; readonly href: string }

/** The `[label](address)` of a text, left to right; an address may hold brackets in pairs. */
function links(text: string): Link[] {
  const closes = new Map<number, number>();            // "(" -> its ")", within a run without spaces
  const open: number[] = [];
  for (let i = 0; i < text.length; i++) {
    const c = text.charAt(i);
    if (c === "(") open.push(i);
    else if (c === ")") {
      const at = open.pop();
      if (at !== undefined) closes.set(at, i);
    } else if (SPACE.test(c)) open.length = 0;
  }
  const found: Link[] = [];
  let end = -1;                                        // the next "]" or line end
  for (let i = 0; i < text.length; i++) {
    if (text.charAt(i) !== "[") continue;
    if (end <= i) {
      end = i + 1;
      while (end < text.length && text.charAt(end) !== "]" && text.charAt(end) !== "\n") end++;
    }
    if (end === i + 1 || text.charAt(end) !== "]" || text.charAt(end + 1) !== "(") continue;
    const close = closes.get(end + 1);
    if (close === undefined || close === end + 2) continue;
    found.push({ from: i, to: close + 1, label: text.slice(i + 1, end), href: text.slice(end + 2, close) });
    i = close;
  }
  return found;
}

// ---- bold and italics -------------------------------------------------------------------------------

/** A stretch of text with elements in it: each stands as one "\u0001" at its place in `text`. */
interface Run { readonly text: string; readonly holes: ReadonlyMap<number, Tree> }

interface Mark {
  readonly mark: string;
  readonly tag: string;
  opens(s: string, i: number): boolean;
  closes(s: string, i: number): boolean;
}

const solid = (c: string): boolean => c !== "" && !SPACE.test(c);
const MARKS: readonly Mark[] = [
  { mark: "**", tag: "strong", opens: (s, i) => solid(s.charAt(i + 2)), closes: (s, i) => solid(s.charAt(i - 1)) },
  {
    mark: "*", tag: "em",
    opens: (s, i) => !WORD.test(s.charAt(i - 1)) && s.charAt(i - 1) !== "*" && solid(s.charAt(i + 1)) && s.charAt(i + 1) !== "*",
    closes: (s, i) => solid(s.charAt(i - 1)) && s.charAt(i - 1) !== "*" && !WORD.test(s.charAt(i + 1)) && s.charAt(i + 1) !== "*",
  },
  {
    mark: "_", tag: "em",
    opens: (s, i) => !WORD.test(s.charAt(i - 1)) && solid(s.charAt(i + 1)),
    closes: (s, i) => solid(s.charAt(i - 1)) && !WORD.test(s.charAt(i + 1)),
  },
];

function cut(run: Run, from: number, to: number): Run {
  const holes = new Map<number, Tree>();
  for (let i = from; i < to; i++) {
    const hole = run.holes.get(i);
    if (hole !== undefined) holes.set(i - from, hole);
  }
  return { text: run.text.slice(from, to), holes };
}

function pieces(run: Run): Piece[] {
  const out: Piece[] = [];
  let from = 0;
  for (const [at, tree] of [...run.holes].sort((a, b) => a[0] - b[0])) {
    if (at > from) out.push(run.text.slice(from, at));
    out.push(tree);
    from = at + 1;
  }
  if (from < run.text.length) out.push(run.text.slice(from));
  return out;
}

/** The pairs of one mark (and of those after it, inside and outside) as elements. */
function marked(run: Run, level: number): Run {
  const mark = MARKS[level];
  if (mark === undefined || !run.text.includes(mark.mark)) return mark === undefined ? run : marked(run, level + 1);
  const { text } = run;
  const size = mark.mark.length;
  const ends: number[] = [];
  for (let i = text.indexOf(mark.mark); i >= 0; i = text.indexOf(mark.mark, i + 1)) if (mark.closes(text, i)) ends.push(i);
  let out = "";
  const holes = new Map<number, Tree>();
  const copy = (from: number, to: number): void => {
    for (let i = from; i < to; i++) {
      const hole = run.holes.get(i);
      if (hole !== undefined) holes.set(out.length + i - from, hole);
    }
    out += text.slice(from, to);
  };
  let done = 0;
  let next = 0;
  for (let i = text.indexOf(mark.mark); i >= 0; i = text.indexOf(mark.mark, i + 1)) {
    if (i < done || !mark.opens(text, i)) continue;
    while ((ends[next] ?? text.length) <= i + size) next++;
    const end = ends[next];
    if (end === undefined) break;
    copy(done, i);
    holes.set(out.length, el(mark.tag, null, pieces(marked(cut(run, i + size, end), level + 1))));
    out += "\u0001";
    done = end + size;
  }
  copy(done, text.length);
  return marked({ text: out, holes }, level + 1);
}

/** Code spans and emphasis. */
function spans(text: string): Piece[] {
  const out: Piece[] = [];
  text.split(/(`[^`\n]+`)/).forEach((part, i) => {
    if (i % 2 === 1) out.push(el("code", null, part.slice(1, -1)));
    else if (part !== "") out.push(...pieces(marked({ text: part, holes: new Map() }, 0)));
  });
  return out;
}

export function inline(text: string): readonly Piece[] {
  const out: Piece[] = [];
  let from = 0;
  for (const link of links(text)) {
    out.push(...spans(text.slice(from, link.from)));
    const label = spans(link.label);
    const href = target(link.href);
    if (href === null) out.push(...label);
    else out.push(el("a", { href }, label));
    from = link.to;
  }
  out.push(...spans(text.slice(from)));
  return out;
}

// ---- blocks -----------------------------------------------------------------------------------------

interface Item { readonly indent: number; readonly ordered: boolean; readonly marker: string; words: string[] }

function itemContent(item: Item): { task: boolean; content: Child[] } {
  const words = item.words.join(" ");
  const box = /^\[([ xX])\]\s+([^]*)$/.exec(words);
  if (box === null) return { task: false, content: [inline(words)] };
  const tick = el("input", { type: "checkbox", disabled: true, checked: box[1] !== " " });
  return { task: true, content: [tick, " ", inline(box[2] ?? "")] };
}

/** One level of a list, from items[from] on: its element and where the level ends. */
function list(items: readonly Item[], from: number, depth: number): [Tree, number] {
  const first = items[from] as Item;
  const rows: { task: boolean; content: Child[] }[] = [];
  let i = from;
  while (i < items.length) {
    const item = items[i] as Item;
    if (item.indent < first.indent || (item.indent === first.indent && item.ordered !== first.ordered)) break;
    if (item.indent === first.indent) {
      rows.push(itemContent(item));
      i++;
      continue;
    }
    let inner: Child;
    if (depth >= DEEPEST) {
      inner = ` ${item.marker} ${item.words.join(" ")}`;
      i++;
    } else {
      [inner, i] = list(items, i, depth + 1);
    }
    const last = rows[rows.length - 1];
    if (last === undefined) rows.push({ task: false, content: [inner] });
    else last.content.push(inner);
  }
  const start = first.ordered ? Number.parseInt(first.marker, 10) : 1;
  const tree = el(first.ordered ? "ol" : "ul", { start: start === 1 ? null : start },
    rows.map((row) => el("li", { class: row.task ? "task" : null }, row.content)));
  return [tree, i];
}

/** The cells of a table's row: split at "|" but not at "\|". */
function cells(row: string): string[] {
  const inside = row.trim().replace(/^\|/, "").replace(/\|$/, "");
  return inside.split(/(?<!\\)\|/).map((c) => c.trim());
}

function separator(line: string): boolean {
  const s = line.trim();
  return cells(s).every((c) => SEPARATOR_CELL.test(c));
}

/** The words of a heading without the "##" some writers close it with. */
function headWords(words: string): string {
  const whole = words.trimEnd();
  let end = whole.length;
  while (whole.charAt(end - 1) === "#") end--;
  return end < whole.length && SPACE.test(whole.charAt(end - 1)) ? whole.slice(0, end).trimEnd() : words;
}

function paragraph(para: readonly string[]): Tree {
  if (para.every((p) => FIELD_LINE.test(p))) {
    return el("dl", { class: "fields" }, para.map((p) => {
      const at = p.indexOf(":");
      return el("div", null, el("dt", null, p.slice(0, at)), el("dd", null, inline(p.slice(at + 1).trim())));
    }));
  }
  return el("p", null, inline(para.join(" ")));
}

function blocks(lines: readonly string[], depth: number): Tree[] {
  const out: Tree[] = [];
  const para: string[] = [];
  const flush = (): void => {
    if (para.length > 0) out.push(paragraph(para));
    para.length = 0;
  };
  const at = (i: number): string => lines[i] ?? "";
  let i = 0;
  while (i < lines.length) {
    const raw = at(i);
    const s = raw.trim();
    if (s.startsWith("```")) {
      flush();
      let j = i + 1;
      while (j < lines.length && !at(j).trim().startsWith("```")) j++;
      out.push(el("pre", null, el("code", null, lines.slice(i + 1, j).join("\n"))));
      i = j + 1;
      continue;
    }
    if (s === "") {
      flush();
      i++;
      continue;
    }
    const head = HEAD_LINE.exec(s);
    if (head !== null && !raw.startsWith("    ")) {
      flush();
      out.push(el(`h${(head[1] as string).length}`, null, inline(headWords(head[2] as string))));
      i++;
      continue;
    }
    if (RULE_LINE.test(s)) {
      flush();
      out.push(el("hr"));
      i++;
      continue;
    }
    if (s.startsWith("|") && i + 1 < lines.length && separator(at(i + 1))) {
      flush();
      let j = i + 2;
      while (j < lines.length && at(j).trim().startsWith("|")) j++;
      const row = (tag: string, line: string): Tree => el("tr", null, cells(line).map((c) => el(tag, null, inline(c))));
      out.push(el("div", { class: "table" }, el("table", null, el("thead", null, row("th", raw)),
        el("tbody", null, lines.slice(i + 2, j).map((line) => row("td", line))))));
      i = j;
      continue;
    }
    if (s.startsWith(">")) {
      flush();
      const quoted: string[] = [];
      let j = i;
      for (; j < lines.length && at(j).trim().startsWith(">"); j++) quoted.push(at(j).replace(/^\s*>\s?/, ""));
      if (depth >= DEEPEST) out.push(el("p", null, lines.slice(i, j).join(" ")));
      else out.push(el("blockquote", null, blocks(quoted, depth + 1)));
      i = j;
      continue;
    }
    if (LIST_LINE.test(raw)) {
      flush();
      const items: Item[] = [];
      let j = i;
      while (j < lines.length) {
        const line = at(j);
        if (line.trim() === "") {
          let k = j + 1;
          while (k < lines.length && at(k).trim() === "") k++;
          if (k < lines.length && (LIST_LINE.test(at(k)) || at(k).startsWith("  "))) {
            j = k;
            continue;
          }
          break;
        }
        const m = LIST_LINE.exec(line);
        if (m !== null) {
          const marker = m[2] as string;
          items.push({ indent: (m[1] as string).length, ordered: /^\d/.test(marker), marker, words: [m[3] as string] });
        } else if (line.startsWith(" ")) {
          items[items.length - 1]?.words.push(line.trim());
        } else {
          break;
        }
        j++;
      }
      for (let k = 0; k < items.length;) {
        const [tree, next] = list(items, k, 1);
        out.push(tree);
        k = next;
      }
      i = j;
      continue;
    }
    para.push(s);
    i++;
  }
  flush();
  return out;
}

/** A document as trees: headings, paragraphs, "Name: value" lines, lists with tick boxes, tables, code and quotes. */
export function markdown(text: string): readonly Tree[] {
  return blocks(unix(text).split("\n"), 1);
}

/** The "# title" line, the "Name: value" lines under it, and the rest from the first "## " heading on. */
export function splitHead(text: string): { title: string; fields: Record<string, string>; body: string } {
  const whole = unix(text);
  const at = whole.search(/^## /m);
  let title = "";
  const fields: Record<string, string> = {};
  for (const line of (at < 0 ? whole : whole.slice(0, at)).split("\n")) {
    if (line.startsWith("# ") && title === "") {
      title = line.slice(2).trim();
    } else if (FIELD_LINE.test(line)) {
      const colon = line.indexOf(":");
      fields[line.slice(0, colon).trim()] = line.slice(colon + 1).trim();
    }
  }
  return { title, fields, body: at < 0 ? "" : whole.slice(at) };
}
