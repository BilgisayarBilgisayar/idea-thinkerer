// The app's addresses, as thinkerer/web/routes.py reads them. web/fixtures/ROUTES.json holds the cases for both.

export interface Address {
  readonly page: string;
  readonly query: Readonly<Record<string, string>>;
}

const PAGES: ReadonlyMap<string, string> = new Map([
  ["/", "home"], ["/ideas", "ideas"], ["/apps", "apps"], ["/settings", "settings"], ["/activity", "activity"],
]);
const NAMED: ReadonlyMap<string, string> = new Map([["app", "name"], ["idea", "key"]]);
const MAX_ADDRESS = 2000;
const CONTROL = /\p{Cc}/u;
const BAD_PERCENT = /%(?![0-9A-Fa-f]{2})/;
const LONE_SURROGATE = /\p{Surrogate}/u;

/** One segment of a path, percent-decoded strictly as UTF-8; null for what isn't one plain name. */
export function segment(raw: string): string | null {
  if (BAD_PERCENT.test(raw)) return null;
  let name: string;
  try {
    name = decodeURIComponent(raw);
  } catch {
    return null;
  }
  if (name === "" || name === "." || name === ".." || name.includes("/") || name.includes("\\")) return null;
  return CONTROL.test(name) || LONE_SURROGATE.test(name) ? null : name;
}

/** A part of a query: "+" is a space, and what can't be decoded stays or becomes U+FFFD, as Python has it. */
function word(raw: string): string {
  return raw.replaceAll("+", " ").replace(/(%[0-9A-Fa-f]{2})+/g, (run) => {
    const bytes = new Uint8Array(run.length / 3);
    for (let i = 0; i < bytes.length; i++) bytes[i] = Number.parseInt(run.slice(i * 3 + 1, i * 3 + 3), 16);
    return new TextDecoder("utf-8", { ignoreBOM: true }).decode(bytes);
  });
}

function queryOf(text: string): Record<string, string> {
  const found = Object.create(null) as Record<string, string>;
  for (const piece of text.split("&")) {
    if (piece === "") continue;
    const at = piece.indexOf("=");
    const key = word(at < 0 ? piece : piece.slice(0, at));
    if (!(key in found)) found[key] = at < 0 ? "" : word(piece.slice(at + 1));
  }
  return found;
}

/** One of the app's own pages, or null. */
export function address(url: string): Address | null {
  if (typeof url !== "string" || !url.startsWith("/") || url.startsWith("//") || url.includes("\\") || CONTROL.test(url)) return null;
  if (url.length > MAX_ADDRESS && [...url].length > MAX_ADDRESS) return null;
  const whole = url.split("#", 1)[0] ?? "";
  const mark = whole.indexOf("?");
  const path = mark < 0 ? whole : whole.slice(0, mark);
  const query = queryOf(mark < 0 ? "" : whole.slice(mark + 1));
  const page = PAGES.get(path);
  if (page !== undefined) return { page, query };
  const parts = path.split("/");
  const kind = parts[1] ?? "";
  const key = NAMED.get(kind);
  if (parts.length !== 3 || key === undefined) return null;
  const name = segment(parts[2] ?? "");
  if (name === null) return null;
  query[key] = name;
  return { page: kind, query };
}

/** What to ask the server for the data of an address: the path's name goes first. */
export function viewUrl(a: Address): string {
  const first = NAMED.get(a.page);
  const keys = Object.keys(a.query).sort((x, y) => Number(y === first) - Number(x === first));
  const query = keys.map((k) => `${encodeURIComponent(k)}=${encodeURIComponent(a.query[k] ?? "")}`).join("&");
  return `/api/view/${encodeURIComponent(a.page)}${query === "" ? "" : "?" + query}`;
}
