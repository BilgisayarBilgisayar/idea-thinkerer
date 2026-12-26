# Brief S2: the web base, built beside the main chat (steps 62, 72, 77 and 78)

**Written 2026-12-26. No step starts before Gemini has checked the whole brief and its acceptance tests (RECIPE 4.2e).**

Written for the builder of each step (Claude Sonnet; Opus on a retry) and for Gemini, who checks this brief and its acceptance tests before any step starts. It follows **build recipe version 1.4**
(`v2\RECIPE.md`), `v2\PLAN.md` G9 and G10 and `v2\SPEC.md` sections 2, 4.5, 8.1, 8.4 and 8.5. Where this brief and SPEC.md disagree, SPEC.md wins and the step's report says so; what the brief settles where
SPEC leaves it open is in "Calls made in this brief" at the end.

**What S2 makes:** the server v2's pages come from, the TypeScript every page stands on, and the map. None of it needs a flow of G5 to G8. It is built on the branch `v2-web`, which the main chat merges.

| Step | What | Effort | Starts |
|---|---|---|---|
| 62 | The server | high | once this brief is sealed |
| 72 | The TypeScript build and base | medium | after 62 |
| 77 | The map stage | high | once step 49 is on `v2-side` and merged here |
| 78 | The map's look | medium | after 77 |

## Rules for every step of S2

The "Rules for every step" of `G1-brief.md` to `G5-brief.md` hold unchanged (the report's eight sections and `## Tools`, the whole suite, no edits of acceptance tests, manifest or gates). In addition:

- **Work only in this worktree** (`C:\Projects\idea-thinkerer-v2-web`). PLAN, SPEC, RECIPE, FEATURES, PROCESS and CATCHES aren't edited here: what they need is listed at the end of this file, and a report adds to it under Doubts.
- **Nothing is installed.** Node 26.14 and TypeScript 7.0.2 are in Ubuntu already (the compiler is the one v1 uses). No package, no download, no `npm`.
- **Ubuntu runs script files or stdin, never an inline command** (CLAUDE.md): `wsl.exe -d Ubuntu-24.04 -e bash <file>`, or `engine.wsl.bash`.
- **TypeScript is as strict as the Python:** no `any`, no `@ts-ignore`, no `innerHTML`, `eval` or `document.write`; words from data reach the page as text only. `test_step72.Build.test_strict` looks for them.
- **All tests use made-up data.** No test reads `ideas\`, `projects\` or `state\` of the real data folder.
- **An id of FEATURES.md stands in the docstring of a Python test.** A test in TypeScript has no docstring, so `test_web_build.py` (step 72) carries the ids of what the page tests check.
- **What other programs do** (RECIPE 20.4; looked up 2026-12-26, and tried in this PC's Ubuntu and Edge):
  - MDN, `style-src`: "styles properties that are set directly on the element's style property will not be blocked", while setting the `style` attribute in a script is. So colours and places are set with `style.setProperty`, and the policy needs no `'unsafe-inline'`.
  - MDN, `Origin`: browsers add it "to same-origin POST, OPTIONS, PUT, PATCH, and DELETE requests". So a post without one isn't from a page.
  - MDN, `Cross-Origin-Resource-Policy: same-origin`: "Resources can only be loaded from the same origin."
  - nodejs.org, TypeScript: "By default Node.js will execute TypeScript files that contain only erasable TypeScript syntax", "file extensions are mandatory in `import` statements and `import()` expressions", and "Node.js ignores `tsconfig.json` files". So sources import `./dom.ts`, enums are out, and `tsc` turns `.ts` into `.js` in what it writes (`rewriteRelativeImportExtensions`; tried with 7.0.2, dynamic imports too).
  - Python's `http.server` turns a path that starts with `//` into one with a single `/` before your code sees it: the path is read from the request line.
  - Edge started from Git Bash ends at once and says nothing, because of the variable `__COMPAT_LAYER`; and its helpers hold the profile folder for a moment after it ended. `in_edge` (test_step72) takes care of both: use it, don't start Edge yourself.

---

## Step 62: The server (about 8%)

Pins: **S043–S056** without S042, **U002, U025, U028 and U030** (their server half), **Z23, Z31**, and **E07** (its server half). Modules: `v2\thinkerer\web\__init__.py` (empty), `web\site.py` (about 120 lines), `web\routes.py` (about 200),
`web\server.py` (about 450), and `__main__.py`'s `web`. Tests: `v2\tests\test_web_server.py`, `test_web_routes.py`. Read: SPEC 8.1 and 8.4; v1 `runner\webui.py` 6275–6365 (requests, headers, bodies), 6968–7054 (starting), 815–840 (`parse_multipart`),
5980–5996 (`raw_file`), 1464–1470 (`theme`), and its `CSP` and `MANUAL_CSP`; v2 `store\files.py` (`safe`, `append_line`), `store\apps.py`, `store\ideas.py`, `store\work.py`, `store\attachments.py` (`folder`, `IMAGES`, `MAX_UPLOAD`), `context.py`.

**This step is the mechanism.** What a page shows and what a button does come from a `Site`: tables of functions that later steps fill, one line each. Until then a page answers "This page isn't built yet."

```python
# web\site.py: what the server asks of pages, actions and uploads
Query = Mapping[str, str]; Fields = Mapping[str, object]
class Refused(Exception): status: int; text: str; why: str        # Refused(status, text, why="refused")
@dataclass(frozen=True)
class Done:  notice: str; go: str | None = None                   # go: the app's address to move to
@dataclass(frozen=True)
class UploadedFile:  field: str; name: str; data: bytes
@dataclass(frozen=True)
class Upload:  fields: Mapping[str, str]; files: tuple[UploadedFile, ...]
View = Callable[[Context, Query], Mapping[str, object]]
Action = Callable[[Context, str, Fields], Done]
Attach = Callable[[Context, str, Upload], Done]
@dataclass(frozen=True)
class Site:
    views: Mapping[str, View]; actions: Mapping[str, Action]; attach: Mapping[str, Attach]
    live: Callable[[Context], str]                                # step 63: from the files' times; until then always "0"
    side: View | None = None                                      # step 63
class Answer(TypedDict): page: str; view: object; side: object; live: str; theme: Literal["day", "night"]; token: str; notice: str | None; go: str | None
class Live(TypedDict): live: str; theme: Literal["day", "night"]
class Problem(TypedDict): error: str; why: str
def site() -> Site                                                # the real tables: empty until step 63
def text_hash(text: str) -> str                                   # 12 hex of sha256, line ends read as "\n"
def same(shown: object, now: str) -> None                         # Refused(409, ..., "stale") saying it changed unless `shown` is text_hash(now)

# web\routes.py: addresses
@dataclass(frozen=True)
class Address:  page: str; query: Query
def address(url: object) -> Address | None                        # one of the app's own pages, or None
def back(url: object) -> str                                      # url if it is one, else "/"
def moved(ctx: Context, at: Address) -> str | None                # where an idea's page leads once it is an app
def there(ctx: Context, at: Address) -> bool                      # the app or idea it names exists
def old(ctx: Context, path: str, query: Query) -> str | None      # v1's /work/<slug>, /project/<name>, /idea/<slug>
def file_of(ctx: Context, path: str) -> Path | None               # /app/<name>/file/<path>, /idea/<key>/file/<path>
def manual_of(ctx: Context, path: str) -> Path | None             # /manual/<app>, /manual/thinkerer

# web\server.py
CSP; MANUAL_CSP; MAX_BODY = attachments.MAX_UPLOAD + 2 * 1024 * 1024; MAX_FIELDS = 256_000; DRAIN = 10.0; IDLE_EXIT = 3 * 3600; APP = "idea-thinkerer-v2"
def theme(ctx: Context, now: float) -> str
def parse_multipart(body: bytes, ctype: str) -> tuple[dict[str, str], list[tuple[str, str, bytes]]]      # v1's
class Server(ThreadingHTTPServer): token: str; started: str; last_request: float
def make_server(make: Callable[[], Context], *, port: int, site: Site | None = None, token: str | None = None, static: Path | None = None) -> Server
def main(make: Callable[[], Context], *, port: int, browser: bool, open_browser: Callable[[str], object] = webbrowser.open, idle: float = IDLE_EXIT) -> int
```

1. **The pages' addresses** (`address`): `/`, `/ideas`, `/apps`, `/settings`, `/activity`, `/app/<name>`, `/idea/<key>`, exactly so (no slash at the end). Their pages are `home`, `ideas`, `apps`, `settings`, `activity`, `app`, `idea`. The name is one
   segment, percent-decoded strictly as UTF-8: a `%` without two hex digits, bytes that aren't UTF-8, a `/`, `\` or control character in it, `.` and `..` make it no address. The same holds for a text that doesn't start with exactly one `/`,
   holds a backslash or control character anywhere, or is longer than 2,000 characters. What follows `#` is left out. The query is a table of the first value of each key (`+` is a space, an empty value stays), and the path's name goes in as `name` or `key` over
   one of the same name. `web\fixtures\ROUTES.json` holds the cases, `[{"url", "page", "query"}]`: exactly those of `test_step62.Addresses.CASES`, in their order. Both languages are tested on it.
2. **`GET` of a page** answers the shell, the same for each page. `there` decides 404: the app is one of `apps.apps(ctx, sync=False)` with exactly this name; the idea is the key of a line in the inbox, or the stem of a proposal in `ideas\proposals\` (not one starting with `_`, such as `_template.md`: S043) or of one in an app's folder that isn't approved.
   The shell is this text, with only the theme and the token filled in (both escaped). No other script, no style in it, no `http-equiv`:

   ```html
   <!doctype html>
   <html lang="en" class="day"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Idea thinkerer</title>
   <meta name="token" content="…"><link rel="icon" href="data:,"><link rel="stylesheet" href="/static/base.css"><script type="module" src="/static/main.js"></script></head>
   <body><div class="frame"><aside id="side"></aside><main id="page" tabindex="-1"></main></div><p id="offline" role="status" hidden>Not connected. This page tries again every 10 seconds.</p>
   <div id="notice" role="status" aria-live="polite"></div><noscript><p>These pages are drawn by the app's own script: they need JavaScript on.</p></noscript></body></html>
   ```

   A 404 is a small page of its own ("Nothing here." and a link to Home): no script, no token.
3. **`GET /api/view/<page>?...`** answers an `Answer` as JSON: the view's data, the side panel's (`null` without one), the live version, the theme and the token; `notice` and `go` are `null`. The query is the address's own (`/api/view/app?name=Piano&tab=map`),
   read as in rule 1. A known page nobody has built yet is a 404 `Problem` ("This page isn't built yet."); a page that doesn't exist and a name that isn't there are 404 `Problem`s too. When `moved` says the idea became an app, `view` and `side` are `null` and `go` is the app's address.
4. **An idea's page after the approval** (`moved`): **a proposal that isn't approved has moved nowhere**, wherever it lies: one about an app you have is written into that app's folder, and its line names the app from the start. Otherwise: its line's link in `inbox.json` names an app that exists (by the line's key, or by the link's `proposal`), or its proposal is in `projects\<app>\proposals\`, or an app's `from` holds the stem. The page answers 303 to `/app/<app>`.
5. **v1's addresses** (`old`), each a 303, tried when rule 1 finds no address or the app or idea it names isn't there: `/project/<name>` to `/app/<name>`; `/work/<slug>` and `/idea/<slug>` of a piece of work to its app's Work tab; `/work/<stem>` of a proposal to `/idea/<stem>`, or to its app (rule 4).
   Their `tab` becomes: `map` stays `map` and keeps `in` and `part`, encoded anew; `requests`, `audits` and `rules` become `about`; `proposal`, `guide` and `progress` become `work`; `conversation` and any other, no tab (for a piece of work: `work`).
   `done`, `err` and every other word go. The place is always built from names that exist, never from the request's text.
6. **Live** (`GET /api/live`): `{"live", "theme"}`. `live` is `<started>-<site.live(ctx)>`, and `started` is random for each server, so an open page fetches its view (and the new token) after a restart too. The theme is `settings["appearance"]` when that is `day` or `night`,
   else `quota.period_at(ctx.settings, now)`.
7. **`POST /api/act`:** a JSON object `{action: str, target: str = "", fields: {} = {}, at: str = ""}`. The answer is the action's `notice`, and the page of `at` as rule 3 has it, or `go` with `view` and `side` `null`. `at` and `go` pass `back`: what isn't this app's address is `/`.
   `Refused` becomes its status and a `Problem`. **When the action is done and the page then fails (or is gone or unbuilt), the answer still is 200 with the notice** and `view` `null` (or `go` if the idea moved); a view's error is logged.
8. **`POST /api/attach/<kind>/<target>`:** multipart; the target is what follows the kind, each segment decoded as in rule 1 and joined by `/`. The page's address is the field `at`, which the handler doesn't get as a file. No `<target>`, or a kind nobody has built: 404. Handlers come with steps 65, 68 and 70.
9. **Order of the checks, for every request:** the Host is one header, exactly `127.0.0.1:<port>` or `localhost:<port>`, else 400 and nothing more. For a post, from its headers and in this order: no `Transfer-Encoding` and one `Content-Length` of ASCII digits only (no `+`, `_` or sign), else 411 (`bad`) at once; the address (404 `missing`); the Origin, exactly `http://<one of the two hosts>` (403 `origin`);
   the token, in the header `X-Token`, compared with `secrets.compare_digest` on bytes (403 `token`); the content type (`application/json` or `multipart/form-data`, parameters such as `charset` allowed: 415 `bad`); the size, at most `MAX_FIELDS` for `/api/act` and `MAX_BODY` for an upload (413 `too_big`, with the limit in MB for an upload). **Only a post that passes all of these is kept in memory.** The body of any other is read in pieces and thrown away
   before the refusal is sent (Windows breaks a connection closed with unread bytes), for at most `DRAIN` = 10 seconds: then the refusal is sent and the connection closed, so a huge or dripping post can't hold a thread. The cap is time and not bytes, because a picture that is too big, sent from the app's own page, must get its words and not a broken connection. Then: a body shorter than its length (400 `bad`), the JSON (400 `bad`; `NaN`/`Infinity` via `parse_constant` and nesting too deep for Python's reader too), and the action's name (404 `missing`). Only then anything runs. No other address takes a post, and no other method is answered (405).
10. **Every answer** has the strict policy (`default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-src 'self'; form-action 'none'; frame-ancestors 'none'; base-uri 'none'`), `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin` (with
    `no-referrer` v1's Approve button posted `Origin: null`), `Cache-Control: no-store` and `Cross-Origin-Resource-Policy: same-origin`; redirects and errors too, also those Python's server makes itself (`send_error`). No `Access-Control-` header ever.
11. **Files.** `/app/<name>/file/<path>` and `/idea/<key>/file/<path>`: every segment is decoded by itself (rule 1), then the path is one of these, checked with `files.safe`, and a real file:
    - of an app: `attachments\...` and `work\<id>\attachments\...`: a picture (`attachments.IMAGES`) inline with its own type, anything else as `application/octet-stream` with `Content-Disposition: attachment; filename*=UTF-8''<quote(path.name)>`. HTML and SVG are "anything else".
    - of an app: `looks\<id>\...` and `work\<id>\design\...`: only `.png`.
    - of an idea: `attachments\...` (in `ideas\attachments\<key>\`, same image/download rule as an app's attachments), and `wishes\...` (in `ideas\wishes\<key>\`, `.png` only). The key is the one in the address; the idea must exist and not have moved.

    Everything else is 404: a folder, any other file of the data folder, a name with `:`, a link or junction on the way, a reserved name.
12. **Manuals** (`/manual/<app>`, `/manual/thinkerer`): `projects\<app>\MANUAL.html` as `text/html; charset=utf-8` under v1's `MANUAL_CSP`, copied whole, in place of the page's policy (the other headers of rule 10 stay). `<app>` must exist with exact case (rule 2), `thinkerer` mapping to `_claude` unless an app has exactly that name, and `MANUAL.html` is checked with `files.safe` and `is_file()` (no links or junctions).
13. **Static files:** `.js` and `.css` files of `v2\web\static\` whose path is exactly the one asked for, capitals too, found by comparing with the folder's own list. No decoding: a `%` is no name.
14. **Errors** (Z31): whatever a view, action or handler raises (but `Refused`) is a 500 `Problem` (`failed`): "Something went wrong. The details are in logs\webui-errors.log." The log gets one JSON line, `{"at", "where", "error"}`, with the method and path but not the query, which can hold the user's words.
    An error the same as the last one written (method, path and exception) isn't written again, or a page that polls would fill the disk. A browser that hangs up is no error. The log is on this PC only; an exception's own words may stand in it.
15. **A Context for each request** (`make()`), as `context.py` says. Requests run side by side; what an action must keep to itself it locks (`ctx.lock`). A socket waits at most 60 seconds for its client.
16. **Starting** (Z23): bound to 127.0.0.1 only, with `SO_EXCLUSIVEADDRUSE` and without address reuse, as v1. The port is taken: `/health` there answers `{"app": APP, "data": <12 hex of os.path.normcase(str(ctx.data.resolve()))>}` with this data folder's: it runs already, so open its page and end with 0. Anything else: say so (naming the port, as v1), end with 1. It is asked with `http.client`: no proxy, and `test_files` takes any `.open(` for writing a file.
    Under `pythonw` there is no console, so a message goes in a message box (v1's `tell`). It stops after `idle` seconds without a request; an open page asks every 10 seconds, so only a closed one counts. `python -m thinkerer web` without a data folder: `web: <reason>` on stderr and 1. `Context.load` accepts a `--data` that isn't there, so `web` looks itself.
    `web` leaves `BUILT_IN_STEP`, and `test_main.py`'s `NotBuiltTests.CASES` loses its line.

**Silent questions:** *Broken input?* Rules 1, 9 (`NaN`/`Infinity` refused) and 14; a broken `settings.json` or `inbox.json` reads as empty (their stores do that). *Hostile?* That is this step: rules 1, 9 (drain capped), 10, 11, 12, 13. *Limits?* All "at most": 2,000 characters of address, 256,000 bytes of fields, 32 MB of upload. *Twice?* The same post
twice runs twice; the hash (`same`) and each action guard against it. *At once?* Rule 15; the last logged error is behind a lock. *Time?* `ctx.clock` for the theme; the real, monotonic clock for idling. *Windows?* Rules 9, 11, 13 and 16. *Language?* UTF-8 everywhere; names in headers with `filename*`. *Stored formats?* None of its own. *Offline?* Localhost only: works offline. *Failure
halfway?* Rule 7. *Privacy?* The token only in the shell and in answers to a right Host; no query in the log; nothing leaves the PC. *Old data?* Rule 5. *Undo?* n/a: actions bring their own journal (step 71). *Cost?* None: no run is started here. *Accessibility?* The shell's landmarks and live regions; the pages come later.

### Tests of step 62

- v1's security cases (S043–S056) on a real server, each refusal with its code and with nothing run;
- every address of the table in both directions, v1's three addresses, an idea before and after its approval;
- pictures, downloads, and 40 ways to ask for something else; a junction in an attachments folder;
- a post that broke off, one too big from somewhere else, one that never ends, a length or Host said twice, and the same post whole;
- started twice, on a taken port, with another data folder, idle, without a data folder.

---

## Step 72: The TypeScript build and base (about 7%)

Pins: **E07, Z33, S040, S041, U013–U015** (these five are the Markdown renderer, which SPEC 8.4 has in TypeScript; PLAN has them at 62) and the page half of **S047, S048, U028, U030**. Files: `v2\web\build.sh`, `tsconfig.json`, `src\{address,dom,markdown,parts,app,pages,main,views}.ts`, `src\styles\base.css`, `static\` (compiled, committed),
`tests\*.test.ts`, `tests\shapes.ts` and `tests\dom-fake.ts` (the small page), `fixtures\`; `v2\tests\webfixtures.py`, `test_web_build.py`, `test_web_browser.py`, `test_web_shapes.py`, `webpreview.py`. Read: SPEC 2 and 8.4; v1 `webui.py` 136–335 (Markdown), its `LIVE_JS` and base CSS, `mapstage.moon`.

**Pages are data.** A page is a function from a view to plain trees; `dom.ts` alone touches the document. So a page is tested by looking at its tree, without a browser.

```ts
// dom.ts
export interface Tree { readonly tag: string; readonly key: string | null; readonly attrs: Readonly<Record<string, string | number | boolean>>; readonly css: Readonly<Record<string, string>>;
                        readonly on: Readonly<Record<string, (e: Event) => void>>; readonly children: readonly (Tree | string)[] }
export type Child = Tree | string | number | null | undefined | false | readonly Child[]
export interface Act { readonly action: string; readonly target: string; readonly fields: Readonly<Record<string, unknown>> }
export function el(tag: string, attrs?: Attrs | null, ...children: Child[]): Tree       // attrs: names and values, and key, on, css, act, island
export function mount(host: Element, tree: Child, doc: Document): void                  // the first time draws, later changes what is different
// address.ts
export function address(url: string): Address | null; export function viewUrl(a: Address): string
// markdown.ts
export function markdown(text: string): readonly Tree[]; export function inline(text: string): readonly (Tree | string)[]
export function splitHead(text: string): { title: string; fields: Record<string, string>; body: string }
// parts.ts
export function moon(f: number | null, r: number, cls?: string): Tree                   // v1's mapstage.moon
export function cover(a: { name: string; title: string; hue: string }): Tree
export function messageBox(b: { act: Act; label: string; hint: string; send: string }): Tree   // textarea name="text", labelled by `label`
// app.ts
export interface Page { styles?: readonly string[]; title(view: V): string; draw(view: V, app: App): Child; islands?: Record<string, (host: Element, view: V, app: App) => Island> }
export interface Island { update(view: V): void; close(): void }
export function createApp(env: Env, pages: Partial<Record<string, Page>>, side: { draw(side: unknown): Child } | null): App
export interface App { start(): Promise<void>; go(url: string): Promise<void>; act(action: string, target: string, fields: Fields): Promise<boolean>; readonly env: Env }
```

1. **`build.sh`** (LF line ends, run with `bash`): without arguments it type-checks (`src\` and `tests\`; the few names of `node:test` and `node:assert` the tests use are declared in `tests\node.d.ts`, since `@types/node` isn't installed), compiles into a temporary folder, copies `src\styles\*.css` beside it, puts the result in `static\` (what is no longer made goes), and runs `node --test` with the TAP reporter.
   `--check` does the same but only compares with `static\` (line ends aside: git gives Windows its own) and changes nothing. `--tsc` prints the compiler's path. The first thing that fails ends it with a code that isn't 0. The compiler: `$THINKERER_TSC`, else `web\node_modules\`, else v1's `runner\web\node_modules\` in the main checkout, which the worktree's `.git` file names
   (`gitdir: C:/…/.git/worktrees/…`; git in Ubuntu can't follow a Windows path). None: say so, code 1.
2. **`tsconfig.json`:** `strict` and what `test_strict` names, `target` and `lib` ES2023 with the DOM, `module` `esnext`, `moduleResolution` `bundler`, no `types`, `newLine` `lf`. No source maps, no bundler: the browser loads the modules as they are.
3. **`el` can't make anything unsafe**, whoever calls it. All tag and attribute safety checks compare ASCII case-insensitively (safe SVG attributes such as `viewBox` keep their case). It throws on a tag that isn't letters and digits or is one of `script style object embed base meta link animate set`, and on an attribute that isn't a plain name of letters, digits and `-` (so no `xlink:href`), starts with `on`, or is `style`, `srcdoc`, `innerHTML` or `outerHTML`. It leaves out:
   an `href` that isn't a local path starting with one `/` (not `//`, no backslash and no control character: a browser drops tabs and line ends; Markdown in rule 6 narrows local links further to `address()`), `#…`, or `http(s)://…` (all without control characters); a `src` that isn't a local path starting with one `/` (not `//`, no backslash and no control character) or a `data:image/` PNG, JPEG, GIF or WebP (without control characters); an `iframe`'s `src` that isn't `/manual/<one safe segment>` (strictly UTF-8 decoded: no `.`, `..`, `/`, `\`, `?`, `#` or control characters); `action`, `formaction`, `srcset`, `poster` and `ping`. A web link always gets
   `target="_blank" rel="noopener noreferrer"`, and an `iframe` always gets `sandbox="allow-popups allow-popups-to-escape-sandbox"`, overwriting any caller value. `null`, `undefined` and `false` are no attribute, `true` is an empty one; children that are nothing are dropped, lists are flattened, numbers become words. `act` becomes `data-act`, `data-target` and `data-fields` (JSON); `island` becomes `data-island`.
   **Only `el` makes trees:** it remembers those it made (a `WeakSet`), and `el` and `mount` throw on any other object, so data that looks like a tree never becomes an element.
4. **What `dom.ts` and `app.ts` may use of the document** (the tests' small page has just these): `createElement`, `createElementNS`, `createTextNode`; `nodeType`, `parentNode`, `childNodes`, `firstChild`, `nextSibling`, `insertBefore`, `appendChild`, `removeChild`, `replaceChild`, `textContent`; `tagName`, `namespaceURI`, `getAttribute`, `setAttribute`, `hasAttribute`, `removeAttribute`,
   `addEventListener`, `removeEventListener`, `style.setProperty`, `style.removeProperty`, `value`, `checked`, `open`, `hidden`, `disabled`, `name`, `type`, `elements`, `reset`, `focus`, and the document's `activeElement`. `svg` and what is inside it is made with `createElementNS`.
5. **Drawing again** changes only what is different. Children are matched by `key`, the others by tag, in their order; an element is never reused for one with another `type`, `name`, `data-act`, `data-target` or `data-island`, so words typed in one box can't end up in another. Of several alike forms each gets a `key`. An element that stays is never taken out and put back while it holds the focus. `value`, `checked` and `open` are set as properties, and **only while they still are what was drawn last**: what the user typed, ticked or opened stays. The children of an island are its own.
6. **Markdown** is v1's `md`, `inline` and `split_head`, giving trees, with v1's tests. New: a link's address may hold brackets in pairs (v1 cut `…/a_(b)` at the first `)`). Links: an address of the app stays; `proposals/<stem>.md` (with or without `ideas/`) and `lab/<slug>` with anything after it become `/idea/<stem or slug>` (rule 5 of step 62 leads on); leading `./` and `../` are dropped first; web links stay; anything else, a name starting with `_` or a `..` further on, is its words.
   No text may take long or run out of stack: deeper than 20 levels, a quote or list is plain text, and 100,000 characters of any kind take under a second or so.
7. **The app** (`createApp`). `Env` is what `main.ts` takes from the browser: `doc, body, page, side, notice, offline, token, here(), push(url), replace(url), style(name), onBack(fn), every(ms, fn), theme(t), title(t), arrived?(id), fetch(url, init)`. `style` links `/static/<name>` once and is done when it is there, or when it didn't come.
   - `arrived` is told when a place you went to is drawn (a link, `go`, an action's `go`, and the start with a `#…`; not Back, not a refresh), with what its `#…` names or `""`: `main.ts` scrolls there, else to the top, and puts the focus on `#page` when the link you pressed went with its page. **`push` itself never scrolls**, so a map can push addresses.
   - `start` fetches the view of `here()`, draws, listens on `body` for `click` and `submit`, and polls `/api/live` every 10,000 ms.
   - **A click** on a link whose `href` is one of the app's pages is `go`, unless a key or another button is held or it was handled already. Any other link is the browser's. `go` of something that isn't an address does nothing. The address changes when the page is there, just before it is drawn (so a page's code reads its own address with `here()`); Back draws without adding to the history.
   - **Another page, or another app's or idea's, starts empty:** nothing typed on one is ever in a box of the other. Another tab of the same app keeps what both have.
   - **An answer's `go`:** from a view, `replace` it (after a clicked link: `push` that link, then `replace` it, so the history gets one entry); from an action, `push` it. Only an answer to the latest wish counts: a slow page or action never draws over the one you went to since. An action's notice still shows.
   - **An action** is any element with `data-act`: a form on submit (never on click), a non-form element such as a button on click. It posts `{action, target, fields, at}` with `data-fields`, over which go the form's enabled named elements (a tick box as true or false; only a checked radio; buttons only when pressed via `submitter`, when it has a name), and the header `X-Token`. While one is on its way, the same action on the same target with the same
     `data-fields` isn't sent again. Done: the notice, the page from the answer (fetched, when the answer has neither a page nor a `go`), and the form resets to what the new view gives (empty for a message box, the saved values for an edit form, so it follows future refreshes again), unless you changed something in it meanwhile (its hidden fields don't count: the new page brings a new hash).
   - **Refused, stale, an old token or an error:** its words show as the notice, the page is fetched again (so the hash and token are fresh), and **what was typed stays**. Nothing is sent a second time by itself.
   - **Words written on words that changed:** the page draws itself again and brings the new hash, so the server can't see that you wrote on the old words. When the page gives a box something else while it holds your words, the next press of its form says so, sends nothing and keeps them; the press after that sends (as after a refusal, which has said it already).
   - **No answer at all:** `offline` shows, what was typed stays, and the notice says it was not sent. The next answer of any kind, an error too, hides it.
   - **Live:** when the version differs from the page's, the view is fetched and drawn again in place. This is no wish: it never stops a `go` that is on its way, and it is dropped when you went elsewhere since.
   - **A page that has no code yet or throws** while it is drawn: "This page couldn't be drawn." with a link to Home; the next page works. A 404's words show the same way.
   - Notices are words, never HTML. `islands`: after drawing, each `data-island` element gets its code once, `update` with every later view, and `close` when it goes.
8. **`pages.ts`** is the table of pages, empty until step 73, but for the app page's map (step 77). A page's own code is loaded when it is needed (`import()`), so a page without a map never loads the map (S051). The shell links only `base.css`: a page's own styles stand in its `styles` and are there before it is drawn; an island asks `app.env.style` for its own before it measures anything.
9. **The look of the base** (`base.css`): v1's variables for day and night (`:root` and `:root.day`), type, buttons, cards, chips, the message box, notices, the frame with the side panel. No font, picture or style from outside. A step that needs a new part adds it here or in a file of its own.
10. **`cover`** (`.cover`) shows the first letter, digit or pictograph of each of the first two words of the title (else of the name), in capitals, on the app's colour (`data-hue`; an unknown one is `cobalt`), and the title. The drawings of covers come with step 63 (U017–U022).
11. **The contract** (SPEC 2). View models are `TypedDict`s in `web\views\*.py` (and `Answer`, `Live`, `Problem` in `site.py`). `v2\tests\webfixtures.py` reads them (`shapes_of(types)`): `str`, `int`/`float`, `bool`, a `Literal` of words, another `TypedDict`, `list[…]`, `dict[str, …]` or `Mapping[str, …]`, `… | None`, `NotRequired[…]` and `object`; anything else is a TypeError. It writes
    `fixtures\SHAPES.json` (`{type: {field: {"is", "list", "map", "null", "optional", "one_of"}}}`, only what applies), **`src\views.ts`** (via `types_of(shapes)`, the same as TypeScript's types, so a page that uses a field that is gone no longer compiles), and the fixtures `<page>-<case>.json` (at least four in step 72, covering `answer`, `live` and `problem`), from builders with a fixed clock. `python v2\tests\webfixtures.py` writes them all; `stale()` lists what differs from what it would write;
    `problems(value, type, shapes)` lists what doesn't fit, each as `<place>: <words>`, with places like `many[1].n`. A `Literal` with a name of its own (`Kind`) is written out in place. The first word of a fixture's file name gives its type: `answer` Answer, `live` Live, `problem` Problem, `map` MapView; each later step adds its own. `tests\shapes.ts` has the same `problems`, and `node --test` runs it over every fixture.
12. **The gate.** `test_web_build.py` runs `build.sh --check`, fails when it fails, and has the ids in its docstrings, each with the names of the page tests that must be among those that passed. Where there is no WSL it is skipped with a message; the conductor's own run may not skip it.
13. **`webpreview.py`** serves the fixtures through the real server on a free port, with the page `/app/<name>` showing `map-<name>.json`, so that you and the conductor can look at a page before its data exists. It reads and writes no data folder but a temporary one.

**Silent questions:** *Broken input?* An answer that isn't JSON, or of another shape than asked, is an error with words (rule 7); leading BOM stripped in `markdown`/`splitHead`. *Hostile?* Rules 3 and 6. *Limits?* At most 20 nested levels, 10 seconds poll. *Twice?* Rule 7. *At once?* The latest wish counts. *Time?* The server's theme, never the browser's clock. *Windows?* Line ends in rule 1. *Language?* Words are never compared but as they are; the title's letters
by code point, so an emoji stays whole. *Stored formats?* Rule 11. *Offline?* Rule 7 (`offline` banner; no external requests). *Failure halfway?* Rule 7. *Keys & Privacy?* Token stays in memory (never in `localStorage` or the URL); nothing from outside is loaded, and `noreferrer` on web links. *Accessibility?* `role="status"`, labels tied to boxes, real links and buttons. *Cost?* A poll of a few bytes every 10 seconds.

### Tests of step 72

- the check passes on what is committed and finds seven kinds of fault in a copy;
- the same 13 broken values are found in the same places by both languages; every fixture and the real server's answers fit;
- trees, drawing again while you type, v1's Markdown tests, unsafe links, documents of 100,000 odd characters;
- the app on a made-up server: links, Back, live, no connection, a refusal, an old token, pressed twice, late answers, words typed before you went to another app;
- Edge without a window: the shell runs under its own policy, asks, and draws the answer; and Edge does report a page that breaks its policy, so silence means something.

---

## Step 77: The map stage (about 8%)

Pins: **M018–M024, M040, M043, M057**. Starts when step 49 (`flows\maps.py`) is on `v2-side`: merge it first. Files: `v2\thinkerer\web\views\__init__.py`, `views\map.py` (about 250 lines), `src\map\{model,card,edit,camera,looks,plain,stage}.ts`, `src\styles\map.css`, `src\pages\app.ts` (about 60 lines) with its line in `src\pages.ts`. Tests: `v2\tests\test_web_map.py`, `web\tests\map-*.test.ts`, and the
`map-*` fixtures. Read: SPEC 8.5; v1 `runner\mapstage.py` and its tests, `runner\static\map\map.js` and `map.css`, `webui.py` 4703–5000 (the draft and the forms); `flows\maps.py`.

**The map's data, fixed here** (steps 50, 67 and 70 give and take it):

```python
# web\views\map.py
HUES = ("cobalt", "pink", "sun", "mint", "grape", "tangerine", "sky", "lime")          # v1's ORDER; the colours themselves are in map.css
LOOKS = {"board": "Board colours", "calm": "Rooms colours", "palace": "Mind palace"}; DEFAULT_LOOK = "board"
Kind = Literal["build", "project", "rough"]     # work with a plan; an app's own map; a proposal's rough one
class Count(TypedDict): done: int; total: int
class MapStep(TypedDict): n: int; title: str; optional: bool; done: bool; own: bool; part: str       # part: the part that owns it, "" for none
class MapButton(TypedDict): label: str; action: str; target: str; fields: dict[str, object]
class MapExtraItem(TypedDict): text: str; note: NotRequired[str]; button: NotRequired[MapButton]    # text: Markdown
class MapExtra(TypedDict): title: str; text: str; items: NotRequired[list[MapExtraItem]]            # text: Markdown (may be "")
class MapPart(TypedDict): id: str; name: str; line: str; note: str; code: list[str]; parent: str; children: list[str]; depth: int; hue: str; own: str; done: int; total: int; steps: list[MapStep]; extra: list[MapExtra]
class MapConnection(TypedDict): a: str; b: str; label: str; note: str; both: bool
class MapDraft(TypedDict): changes: list[str]; after: str; busy: bool
class MapView(TypedDict): kind: Kind; target: str; title: str; subtitle: str; top: list[str]; parts: list[MapPart]; connections: list[MapConnection]; whole: Count; loose: list[MapStep]
                          look: Literal["board", "calm", "palace"]; editable: bool; draft: MapDraft | None; text: str; h: str; problems: list[str]
def step_title(text: str) -> tuple[str, bool]                     # v1's
def look_of(settings: Mapping[str, Any]) -> str                   # settings["map_look"] if it is one of LOOKS, else DEFAULT_LOOK
def map_data(text: str, steps: Sequence[Step] | None, *, target: str, kind: Kind, title: str = "", subtitle: str = "", look: str = DEFAULT_LOOK, editable: bool = False,
             current: str | None = None, busy: bool = False, extra: Mapping[str, Sequence[MapExtra]] | None = None) -> MapView
```

1. **`map_data` is a pure function of the text shown.** It is v1's `mapstage.data`: parts in map order, a family's `hue`, each part's `own` colour, counts with the inner parts' steps, `whole` over all steps, and new: `loose`, the steps that belong to no part, and `h`, `site.text_hash(text)`. The title is the map's, else `title`, else "Map" (v1 had `title` first).
   `current` is the saved map when `text` may be a draft: when they differ (line ends aside), `draft` has `maps.compare`'s lines (none: "Only the order of parts changed: saving changes nothing else.", or `[]` if `current` itself can't be parsed) and `after`, v1's words of what Save does (`draft_bar`: one text for `project`, the other for the rest). A map that can't be read has its `problems` and its text, and no parts; `draft` then has no changes, `whole` still counts the steps and `loose` is empty.
2. **Colours are names.** `map.css` gives each name its colour and ink (v1's `drawings.HUES`), so the two colour sets and day and night are only styles.
3. **`model.ts`** ports the first part of `map.js` (`kids, path, inside, shown, links, frac, count, opens`) and `board.js`'s `level` (`board(at)`: `nodes`, `inner`, `outer`, `ghosts`), as pure functions: `model(view)`, with `part(id)` (throws on an unknown one), `levels`, `place(query)` and `placeUrl(here, place)`. `opens(id, at, depth)`: the part has parts, and lies fewer than `depth` levels below where you are.
   **Where you are is in the address**, `in` and `part`; `place` drops ids that aren't there (an id may be called `constructor`: use a Map), and `in` of a part without parts is the part that holds it. `placeUrl` keeps the rest of the address and puts `in` and `part` last.
4. **`card(m, id, here)`** is v1's `sheet` as a tree, in its order and words: the path, the name, its line, how far (`.prog`), Keep in mind (`.keep`), Inside it, Works with (`.links`, each with `.dir` to, from or with), Built in these steps (`.steps`), Its code; then `extra`, each title with its Markdown (`text`, if non-empty) and optional `items` list (each item's Markdown `text`, optional `note`, and optional action `button` via `act`, used by step 67 for "Calls made here" and "Reverse this"). Links have real addresses and `data-in` and `data-part`.
5. **`camera.ts`** is v1's `Camera` as arithmetic: `fit(box, area, {min, max, pad?, maxK?})`, `zoomAt(cam, point, factor, {min, max})`, `glide(from, to, area, u)`, `toWorld(cam, point)`. Every number stays finite, also for an empty box or area. The pointer, wheel and pinch code of v1 is in `stage.ts` around it: a drag is never also a click.
6. **A look** registers itself: `register(name, make)`, `make(api) => {hint, show(place, animate), home(), update(model), close()}`. One that isn't known is `board`; one that isn't there or throws, when it is made or shown, is `plain`: every part as a nested list with its moon, line and link. In this step `plain` is the only look. `api` has `model`, the `view` and `world` elements, `go(place)`,
   `place()`, `depth()`, `hint()` (the hint is read: it goes), `tools`, a `camera` the look may set (`{zoom(factor)}`, for the buttons and keys), and `pan(limits)`, the stage's own pointer camera over `view` that moves `world`: `{cam, area(), set(cam), fly(cam, ms), zoom(factor), moved}`. An element with `data-nopan` keeps the pointer for itself.
7. **The stage** (`openMap(host, view, tools)`) is a `section.mp-stage.look-<name>` (`aria-label="The map of <title>"`) with v1's parts: the bar with where you are (`.where`), the depth slider (only with more than one level; remembered as `map-depth`, 2 at first), the zoom buttons (`data-zoom` out, in, home, big), `.view` with `.world`, the `.panel` with the card, `.hint`, the dock (`data-look-pick` buttons), `.toast`. It answers `{go(place), update(view), close()}`. Under it, still in `host`, stands `div.mp-under` (rule 9).
   Moving pushes the address and never reloads; Back follows it; Escape closes the card, then goes one level up, then leaves the full window (not while you type). Picking a look switches in place and posts `map.look` once. `tools` is what it needs of the browser (`doc, reduced, here, push, onBack, onKey, onSize, act, load, save, size, area, frame, later`; each `on…` answers the function that ends it), so the tests bring their own; `pages\app.ts` gives the real ones.
   Another window size (`onSize`; the real one waits until it is still for 120 ms) shows the same place again, without motion.
   `stage.ts`, `plain.ts` and `board.ts` (step 78) keep to the document's parts of step 72's rule 4, with `setPointerCapture` and `getBoundingClientRect`.
8. **`update`** (the page's data came again) keeps where you are, the look you picked, the slider, the camera and what you are typing. A part that is gone closes its card and leads to the nearest part around it that is still there.
   When the address isn't the one the stage last saw (a link elsewhere on the page led to another place on this map), it goes to the place the address names.
9. **Changing the map** (`edit.ts`), only when `editable`. Under the card: change it, move it, remove it ("Remove it, with the 2 parts inside it"), its connections, connect it. Under the map (`.mp-under`): + Part where you are, and the map as text. With a draft, over the map as in v1 (`.mp-under.over`, before the stage): `.draft` with its changes, `after`, Save and Discard; Save waits (`disabled`) while `busy`. A map that can't be read shows its problems and its text to put right.
   Each is a form with `data-act`, the `target` of the view, and `h`. These are the actions step 70 takes:

   | Action | Fields beside `h` |
   |---|---|
   | `map.add` | `inside`, `name`, `line` |
   | `map.edit` | `part`, `name`, `line`, `note` |
   | `map.move` | `part`, `inside` (`""`: at the top) |
   | `map.remove` | `part` |
   | `map.connect` | `part`, `b`, `label`, `note`, `both` |
   | `map.edit_connection`, `map.disconnect` | `k` (its place in the list), and for the first `label`, `note`, `both` |
   | `map.text` | `text` |
   | `map.save`, `map.discard` | |
   | `map.look` (target `""`, no `h`) | `look` |

   Lists of parts leave out the part itself, and for a move the parts inside it. Two forms of different parts have different keys, so words typed for one never land in another.
10. **The styles** touch only what is inside `.mp-stage` and `.mp-under`: every selector has one of them, and keyframes start with `mp-`. The full window is `.mp-stage.big` (`position: fixed`, `overscroll-behavior: contain` in place of v1's lock on the page's scrolling), with nothing outside changed.
11. **`pages\app.ts`** shows the map when the app's view has one (`{"map": MapView}`) and the address says `tab=map`, else "This page isn't built yet.": an island that loads `map/stage.ts` with `import()` and `map.css` with `env.style`, and opens the map when both are there (a card is measured, so its styles come first). Step 78 adds the import of its looks and their styles there. Step 75 builds the rest of this page around it.
12. **Fixtures:** `map-build` (parts inside parts, a plan, a part outside each inner board), `map-project`, `map-rough`, `map-draft`, `map-broken`, `map-one`, `map-deep` (5 levels), `map-wide` (24 parts or more), `map-loop` (a loop of three), `map-long-names`, `map-odd-names` (HTML in names, a right-to-left name, an id `constructor`). All made up.

**Silent questions:** *Broken input?* Rules 1, 3 and 8; a remembered slider or place that isn't one is ignored. *Hostile?* A map is written by runs: its words are words (step 72's rule 3). *Limits?* 20 levels, as `maps.MAX_DEPTH`. *Twice?* Picking the same look again does nothing. *At once?* `h` refuses a change to a map that moved on. *Time?* None. *Windows?* Line ends don't count in `h` and drafts.
*Language?* Names in any script; right-to-left names have `dir="auto"`. *Stored formats?* The slider's number in `localStorage`; the look in `settings.json` (`map_look`). *Failure halfway?* A refused form keeps its words. *Privacy?* n/a. *Old data?* v1's saved looks `rooms` and `sky` show the default. *Accessibility?* Real links and buttons with names, the card is `aria-live`, `plain` reads as a list, no motion when the system asks for less.

### Tests of step 77

- v1's own cases of `test_mapstage.py`, on the data, the cards, the moons and the stage;
- where you are: in, out, Back, Escape, addresses that no longer fit; the slider; looks that aren't there or break;
- every form's fields, for a part, for one that holds parts, for a map that isn't yours to change; words kept when the data comes again;
- in Edge: the map of a fixture is drawn, with the part of the address open, without a word from the policy.

---

## Step 78: The map's look (about 7%)

Pins: **E26**, with M022 and M024 on the looks. Files: `src\map\{layout,arrows,board,palace}.ts`, `src\styles\{board,palace}.css`, and their imports in `src\pages\app.ts`. Tests: `web\tests\{layout,arrows,board}.test.ts`, more in `test_web_map.py`. Read: SPEC 8.5; v1 `runner\static\map\board.js`, `palace.js`, `rooms.js` (its colours and moons); the pictures `v2\guide\pictures\map-board.png` and `map-rooms.png`.

```ts
// layout.ts
export interface Size { readonly id: string; readonly w: number; readonly h: number; readonly ghost: boolean }
export function place(sizes: readonly Size[], flows: readonly { a: string; b: string }[], moved?: Readonly<Record<string, Spot>>): ReadonlyMap<string, Spot>      // Spot: {x, y}, the top left corner
// arrows.ts
export interface Arrow { readonly d: string; readonly head: string; readonly mid: Spot }
export function arrow(from: Rect, to: Rect, others: readonly Rect[], lane: -1 | 0 | 1, label: { w: number; h: number }): Arrow
```

1. **The layout** is a pure function: the same sizes and flows give the same places. Columns by flow (v1's `layered`: a loop is cut where it closes): for every connection from a to b that isn't part of a loop, a's right side is left of b's left side. Parts without connections, and columns that would get too long, spread over more columns, and whole columns may stand lower than their neighbours: 4 to 20 equal parts with no more than three connections take neither one row nor one long column. A long chain is a long board, and may be.
2. **Room:** any two parts of the board have at least 252 (a part's width) between them across, or at least half the height of the taller one up and down. This holds before the scatter and after it.
3. **The scatter:** each part stands at its own height, moved by an amount that comes from its id only (a small hash, not `Math.random`), and no two parts of a board stand at exactly the same height.
4. **Parts outside the board** (`ghost`) stand at its edges: on the left those that only send in, on the right the others, clear of the board by enough for an arrow and its label (at least 180 across, e.g. 252 like a column) and at least 24 from each other. What a part on the right sends goes right to left: the one case beside a loop where rule 1 doesn't hold.
5. **`moved`:** a part the user dragged stands exactly where they put it, also over another; the others stand as if it hadn't been moved. An id that isn't there is ignored. 120 parts take well under a second.
6. **An arrow** goes from the edge of one part to the edge of the other, on the sides that face each other (left and right when there is room between them across, else top and bottom). `d` is one `M` and one or more `C`, absolute, and smooth where they meet. **It goes through no part**, its own two included, whenever the parts have rule 2's room: free lanes between the columns and above and below the parts are always there.
   `mid` is a point on the curve where the label's box covers no part. `lane` moves the two arrows of a pair (there and back) apart by more than a label's height. When parts lie on each other there may be no way around: then it is any smooth curve, and never `NaN`. An arrow takes under 2 ms on a board of 40 parts, since a dragged part's arrows are redrawn with each move.
7. **The board** (`board.ts`) registers `board` and `calm`, the same code: only the stage's class differs. Each part is a `div.mp-card[data-id]` (a button by role, reached with Tab, opened with Enter), with its moon and count, its name and line, a `.mp-block` for each inner part with **its own moon** and "+N inside" when it holds more that isn't shown, as deep as the slider says, and Go inside.
   A part outside is `.mp-card.ghost`, "Outside this board, in <name>", and leads there. Each connection is a `g.mp-arrow[data-a][data-b]` with the path, the head and a wide unseen path to point at, and its label. The label shows while there are few arrows (at most 12), else when you point at the arrow or its parts, or have one of them open. Its words are cut at 30 characters ("…"; the whole, with the note, in a `title`), and the size given to `arrow` is reckoned from their number.
   A part nothing builds yet has v1's dashed moon, `moon(null)`.
8. **A dot** travels along each arrow (`circle` with `animateMotion`), the way things flow; both ways for `both`. With `tools.reduced` there is none.
9. **Dragging:** the part follows the pointer, and its own arrows are redrawn with each move; the others don't change. The page's data coming again meanwhile is drawn when you let go: what you hold stays in your hand. Dropped, all arrows are drawn once more, so that you see now what you find on the next visit, and its place is remembered (`localStorage`, `map-board:<target>:<at>`), for both colour sets. A memory that isn't finite numbers is none. A drag is not a click.
10. **`fit`** shows the whole board when it stays readable (at least 0.62), else its left edge at that size, as v1. `home` fits again. Going inside zooms towards the part, and out of it, as v1's `show`, without motion when the system asks for less.
11. **The colours:** Board's are the parts' `own` colours with their ink. Rooms' are v1's `rooms.js`: a card tinted with the part's colour (`color-mix`), a coloured edge, serif text. Both in day and night.
12. **Mind palace** (`palace.ts`) is v1's `palace.js`, looks and movement unchanged, moved to TypeScript, `el` and `mount`, with its styles in `palace.css` (scoped under `.mp-stage` with `mp-` keyframes, and using `style.setProperty` rather than v1's `style.cssText`, which `style-src 'self'` blocks). It may use the browser's whole DOM; it is tested in Edge.

**Silent questions:** *Broken input?* Rules 5, 6 and 9 (non-finite saved numbers ignored). *Limits?* "At least" for every distance; "at most" 12 arrows for always-shown labels and 30 characters per label. *Twice?* Rule 1. *At once?* One hand drags. *Time?* None in the layout; animation by `tools.frame`. *Language?* Heights are measured, so long names in any script make taller parts, not overlaps. *Stored formats?* Rule 9. *Failure halfway?* A look that throws is `plain` (step 77). *Privacy, Windows, cost?* n/a.
*Accessibility?* Tab and Enter, moons beside words, reduced motion, and `plain`.

### Tests of step 78

- on every board of every fixture and on 80 made-up ones: the room between parts, left to right, the same places twice, each part at its own height;
- every arrow of those boards from edge to edge, smooth, through no part, its label clear of the parts;
- both colour sets give the same tree for every fixture; a moon on every block; the dots; dragging with its arrows; the memory; a saved `rooms` or `sky`;
- in Edge: all three looks, without a word from the policy. **The conductor looks at pictures** (`webpreview.py` and Edge) of `map-build`, `map-wide` and `map-long-names` in all looks, day and night, before the step is committed, and shows the user one of each.

---

## What waits for G9 (and why)

- **63:** `Site.live` from the files' times, `Site.side`, the covers' drawings, **U004** (Gemini's quota read in the background: its reader is the side panel).
- **65, 68, 70:** the handlers of `/api/attach/`. **67:** the app view's `map` (guide book, audits and calls go in as `extra`, with `items`/`button` for "Reverse this"), and W021's work-in-development manual if kept alongside `/manual/<app>`. **63 and 69:** the actions behind **S055** (Pause), **S053** (settings), **S056** (About you) and the saving half of **U030**; this step has the ways they are refused. **70:** the `map.*` actions.
- **38 or 68:** **U001** (each rule in plain words: `flows\rules.py`, step 38, isn't here; shown on About in step 68). **48 or 67:** the manual of a piece of work before its app has one (W007): `/manual/<app>` serves only the app's.
- **80:** phone width; the base only keeps from breaking on it.

## Calls made in this brief (for the checker)

What SPEC and the recipe left open, or what this brief changes in them. Please look at each one.

1. **Markdown moves from step 62 to 72** (S040, S041, U013–U015): SPEC 8.4 has it in TypeScript.
2. **The style policy is stricter than v1's:** `style-src 'self'` without `'unsafe-inline'`, and `form-action 'none'`. All colours and places are set by script on `element.style`.
3. **The token goes in a header** (`X-Token`), for actions and uploads alike, and comes with every view, so that an open page works again after a restart. A page from another address can read neither the shell nor a view.
4. **A post names the page it was pressed on** (`at`), and the answer brings that page, so an action takes one request.
5. **Nothing is ever sent again by itself,** not after an old token either: the user presses once more.
6. **When the action worked and the page didn't, the answer is still "done".**
7. **The types of the views are written from Python** (`src\views.ts`), beside SPEC's `SHAPES.json`: a page that uses a field that is gone then fails at compile time, not only in a test.
8. **Pages are plain trees.** SPEC says the page sets text as text; here one function makes every element and refuses the rest.
9. **The compiler is v1's,** found through the main checkout. When v1's `runner\` goes (step 99 on), v2 needs its own copy: a question for the user then, not now.
10. **`/health` names the data folder** (as 12 hex of its path), so that a v2 on test data isn't taken for the real one.
11. **Rooms' colours are called `calm` in the settings.** v1's saved `rooms` was another look; PLAN says it shows the default, and this way it does.
12. **The spacing rule read exactly:** "at least a part's width across and half its height up and down" is, for each pair, one or the other. Both at once would put parts on a diagonal.
13. **"Half its height"** is of the taller of the two.
14. **An arrow's label shows only up to 12 arrows on a board,** as v1 hid them all until you pointed.
15. **A plain look** (a nested list) stands in when a look breaks, and for the time between steps 77 and 78.
16. **The acceptance tests of TypeScript are scripts inside the Python test files,** so that the manifest's hash covers them. They run on `src\` with a small page of their own; three tests use Edge without a window, with a profile in a temporary folder.
17. **`Cross-Origin-Resource-Policy`** is new: another site can't even find out whether a picture exists here.
18. **Who asks comes before what is sent:** a post is judged by its headers first, and only one from the app's own page is kept in memory.
19. **Words typed for one app never move to another:** going to another app or idea empties the boxes, and a box is only itself while its action, target and name are the same.
20. **Changed from v1's map:** the page's scrolling isn't locked in the full window, a part nothing builds has a dashed moon on the board too, and a drop redraws every arrow.

## Changes other files need (for the main chat)

- **PLAN appendix (single-owner rule in `test_features.py`):** every ID can belong to only ONE step's appendix row, so move IDs cleanly instead of duplicating "halves" across two rows:
  - S040, S041 and U013–U015 from 62 to **72**; U004 from 62 to **63**; U001 from 62 to **38** (its `rules.describe` writes the words; not built yet, so its own tests can name the id); S053 and S056 from 62 to **69**, S055 to **63** (Pause is on the side panel); M044 from 49 to **78**, as brief S1 has it.
  - U028, U030, S047 and S048 stay in 62. Their page half is tested in 72 too, but they are owned once.
- **PLAN 72, "Done when":** "the shapes test passes on both sides, and `src\views.ts` is what Python writes".
- **SPEC 4.5:** `web\site.py` (what a page, an action and an upload are) and `web\routes.py` (addresses); in `web\src\`: `app.ts`, `address.ts`, `dom.ts`, `markdown.ts`, `pages.ts`, `views.ts` (written by Python).
- **SPEC 8.4:** the token's header, `at` in `POST /api/act`, `go` in an answer; stricter CSP (`style-src 'self'` without `'unsafe-inline'`, `form-action 'none'`) and `Cross-Origin-Resource-Policy: same-origin`; "headings, lists, emphasis, code and links to the app's own pages" also has tables, quotes, tick boxes, the head's fields and web links (U013, U015).
- **SPEC 8.5:** "at least a part's width across **or** half its height up and down" (call 12); left to right "but for loops and what a part outside the board both gets and sends"; the saved names `board`, `calm`, `palace`.
- **CLAUDE.md** (at the switch): the web page's address and what it writes.
- **Step 49** (side chat): `flows\maps.py` as v1 has it isn't strict-mypy clean (19 places) and needs its line in `NOT_FLOWS`, or `test_types`, `test_reply` and step 31's test fail.
- **`tests\test_claude.py`** (step 24, changed here in a commit of its own): `test_three_clashes_are_an_error_not_a_try` asked for 1.5 seconds, but two waits for the next second take 2 less where in one they began, so it failed whenever it started in the second half of a second (shown by starting it at four moments). It asks for 1.0 now.
- **The merge of `v2-side`** is on this branch already (one conflict, in `MANIFEST.json`: both sides' lines kept). `v2` can take `v2-web` alone, or `v2-side` first.
- **Merging `v2-web` into `v2`** (tried on 2026-12-26 in a throwaway clone, with `v2` at step 112, `dc55b12`): four files clash, each in one place, and with these answers every test passes:
  - `tests\acceptance\MANIFEST.json`: `v2`'s line for `test_step40.py` (sealed since), then this branch's new entries.
  - `tests\test_claude.py`: `v2`'s line (0.95 seconds); both chats fixed the same test.
  - `thinkerer\flows\registry.py`: both lines of `NOT_FLOWS`, `maps` and `suggestions`; `tests\test_registry.py`: `v2`'s list with `"maps"` in it.
  - A plain clone finds no TypeScript compiler (`build.sh` looks beside the main checkout), so its page tests fail there; a worktree finds it.
- **PROCESS and CATCHES:** what the trial and the checks of this brief found, below.

## What the trial found (2026-12-26, for PROCESS and CATCHES)

Two Sonnet helpers wrote a throwaway version outside the repository: steps 62 and 72 in 12 minutes (248,000 tokens), steps 77 and 78 in 14 (305,000). Afterwards the planner brought it in line with this brief by hand. **All four acceptance files pass on it together** (62 in 9 s, 72 in 11 s, 77 in 3 s, 78 in 5 s), from PowerShell and from Git Bash. On stubs that do nothing
every test fails that looks at the stubbed part; the one that didn't (a post that broke off) got its counter-case.

- **Mistakes in the acceptance tests, put right:** a name used before it was declared (77); "left to right" asked of a part outside the board what the layout's own rule forbids, and the label's place was measured to points on the curve instead of to the curve (78); the browser helper found nothing from Git Bash and left its profile folders behind (72).
- **Holes in the brief, closed with a rule and a test:** words typed for one app could end up in another app's box; a control character in a link's address (`/<tab>/evil.example`); a manual's frame could show any path below `/manual/`; data shaped like a tree could become an element; a refresh could stop the page you had just gone to; an "it is done" without a page left the old one standing;
  a post that broke off; 34 MB kept in memory for someone who isn't allowed to send; a second button of the same kind ignored while the first was on its way; a part slipping out of your hand when the page's data came.
- **Missing from the brief, written in:** how the map's styles arrive, who loads the looks, the stage's camera for the looks, where the things under the map stand, and what happens when the window's size changes.

---

## Checked by Gemini Neon (2026-12-26)

### Findings

- **must** `safety` — Step 72, `S2-brief.md` rule 3 & `test_step72.py` (`Trees.nothing unsafe`, `PAGE`): `el` didn't specify ASCII case-insensitive safety checks on tag/attribute names (`IFRAME`, `STYLE`, `SRCDOC`, `HREF`, `SRC`, `ACTION`, `FORMACTION`), didn't reject `/\...` or control characters in `src` (only in `href`), didn't reject `.`, `%2e`, `%2f`, `%5c`, `?`, `#` or control characters in `/manual/` `iframe` `src`, and didn't require forced `sandbox` on `iframe` and `target`/`rel` on external `a` to overwrite caller attributes; `FElement.setAttribute` also checked only lowercase `style`. Tightened rule 3 and added these cases to `test_step72.py`.
- **must** `safety` — Step 62, `S2-brief.md` rules 2 & 12 & `test_step62.py` (`make_root`, `Pages.test_views`, `Files.test_manuals`): rule 2 didn't exclude proposal stems starting with `_` (`_template.md`, S043) and `make_root` never created `_template.md`, so the `/idea/_template` 404 test passed only because the file was absent; rule 12 (`/manual/<app>`) didn't require exact-case app existence, `files.safe` + `is_file()` (blocking symlinks/junctions), or `Content-Type: text/html; charset=utf-8`. Fixed rules 2 and 12, added `_template.md` to `make_root`, and added `/api/view/idea?key=_template`, `/manual/piano`, and manual header checks to `test_step62.py`.
- **must** `safety` — Step 62, `S2-brief.md` rules 9 & 10 & `test_step62.py` (`Safety.test_headers`, `test_a_bad_post`, `test_a_length_that_is_not_one`): draining a refused POST had no byte/time cap (a 2 GB or trickled hostile POST could tie up a worker thread), `Content-Length` didn't reject duplicate headers/`+`/`_`/non-ASCII digits or `Transfer-Encoding`, JSON parsing didn't reject `NaN`/`Infinity` (RECIPE 8.1), and `test_headers` didn't check `style-src`, `form-action`, `frame-src`, `img-src`, or headers on 400/403/405/`send_error`. Capped refused-body draining, tightened `Content-Length`/JSON rules, and expanded `test_step62.py` to test all CSP directives, error responses (including `send_error`), `NaN` in JSON, `+2`/`1_0` lengths, and bad `/api/attach/` target segments.
- **must** — Step 77, `test_step77.py` (`Files.test_the_styles_stay_on_the_stage`): scanned every `*.css` under `v2\web\src\` except `base.css` and required `.mp-stage`/`.mp-under` in every selector. Once sealed, this would fail Step 73 (`home.css`) and every later page stylesheet. Narrowed the test to the map's own CSS files (`map.css`, `board.css`, `palace.css`, `map-*.css`, or inside a `map/` subfolder).
- **must** — Step 72, `S2-brief.md` rule 7 & `test_step72.py` (`Page`, `PAGE`): rule 7 said a submitted form "is cleared", which works for an empty message box but wipes or reverts an edit form (`map.edit`, `map.text`, About you) if `form.reset()` runs after `mount` or without syncing to the new view's values; `test_step72.py` also never tested `submitter` with two named submit buttons, disabled controls, or clicking inside `<form data-act>`, and `FElement.value` didn't read `<option selected>` on `<select>`. Clarified rule 7, added `submitter and edit form` and in-form click checks to `test_step72.py`, and taught `FElement.value` to fall back to `<option selected>` for `<select>`.
- **must** — Step 77, `S2-brief.md` `MapView` / rule 4 & `test_step77.py` (`Card`, `Data.test_the_shape`): `MapExtra` only held `{title, text}` (static Markdown), so step 67 couldn't put "Calls made here" (`M058`) with its "Reverse this" action button (`C029`) into `extra` as "What waits for G9" claimed. Added optional `items: NotRequired[list[MapExtraItem]]` (Markdown `text`, optional `note`, optional `button: MapButton`) to `MapExtra` (keeping `{title, text}` backwards compatible) and added a test in `test_step77.py`.
- **must** — Step 62, `S2-brief.md` rule 11 & `test_step62.py` (`Files`): rule 11 read as if `.png`-only applied to idea `attachments\` as well as `wishes\` (contradicting SPEC 8.1), didn't state that `filename*` is UTF-8 percent-encoded (`quote(path.name)` — unquoted non-ASCII crashes `http.server`), and `test_step62.py` didn't test a non-ASCII download, an idea non-PNG attachment, or a moved idea's file returning 404. Fixed rule 11 and added all three cases to `test_step62.py`.
- **should** — Step 78, `S2-brief.md` rules 4, 9 & 12: rule 4 allowed ghosts as close as 24 px from the board, which is geometrically incompatible with rule 6's `150 × 26` arrow label clearance; rule 12 didn't warn against v1 `palace.js`'s `style.cssText` (blocked by `style-src 'self'`), `:root` rules, or unprefixed `@keyframes`; rule 9 didn't specify finite numbers. Clarified rules 4 (at least 180 across from the board, 24 between ghosts), 9 (finite numbers), and 12 (`style.setProperty`, `.mp-stage`, `mp-` keyframes).
- **should** — Brief/test alignment (right code could fail tests): added missing exact expectations to `S2-brief.md`: Step 62 `site.same` 409 message says it changed, rule 3 unbuilt page 404 says `"This page isn't built yet."`, rule 7 `at`/`fields` defaults and 200 notice when `at` is missing/moved after an action, rule 16 port-in-use message names the port and `/health` hashes `os.path.normcase(str(ctx.data.resolve()))`; Step 72 rule 3 clarifies `el` allows any single-`/` local `href` (not only `address()`, so `/manual/` and `/app/.../file/` work), rule 10 names `.cover` (and `test_step72.py` asserts `data-hue === "cobalt"` on unknown hue), rule 11 names `webfixtures.types_of(shapes)` and the 4+ initial fixtures, `messageBox` names `textarea[name="text"]`; Step 77 rule 1 handles a broken `current` without crashing and rule 7 names `aria-label="The map of <title>"` and `data-look-pick`.
- **should** — `S2-brief.md` "What waits for G9" and "Changes other files need": fixed wrong step numbers (`U001` is step 38/68, not 60/69; `W007` is step 48/67, not 49–51/67), noted `W021`, warned that `test_features.py` enforces exactly one owning step per ID in `PLAN.md`'s appendix (never duplicate IDs across two rows), and added the stricter CSP and CORP headers to `SPEC 8.4`'s note.
- **nit** — `S2-brief.md` silent questions (RECIPE 8): filled minor gaps for offline (62, 72), token storage (72), BOM in `markdown`/`splitHead` (72), and explicit "at most" bounds (72, 78).

### Checked and found right

- **Quoted documentation (RECIPE 20.4):** verified MDN `style-src` (`element.style` properties allowed without `'unsafe-inline'`, `style` attribute and `cssText` blocked), MDN `Origin` (sent on same-origin POST/OPTIONS/PUT/PATCH/DELETE), MDN `Cross-Origin-Resource-Policy: same-origin`, nodejs.org TypeScript type-stripping rules (erasable syntax, mandatory extensions, ignores `tsconfig.json`), and Python 3.13's `http.server.BaseHTTPRequestHandler.parse_request` collapsing leading `//` to `/` (requiring reading the request line).
- **20 calls in "Calls made in this brief":** all 20 are sound and well-motivated, with no SPEC/RECIPE violations (calls 2, 3, 8, 10, 18 and 19 strengthened by the findings above; call 12 mathematically required).
- **Layout & arrows math (Step 78):** with ghosts given `>= 180` px horizontal room from the board, DFS back-edge cycle breaking + column splitting preserves left-to-right for all non-loop edges (other than right-side ghosts that both receive and send), 252 px column gaps and `max(h)/2` vertical gaps guarantee collision-free corridors for smooth Bézier arrows and `150 × 26` labels, and `test_step78.py`'s geometry checks are consistent.
- **Step 62–78 security architecture:** Host/Origin/`X-Token` ordering, `secrets.compare_digest`, `CORP: same-origin`, `WeakSet`-branded `el` trees, no `innerHTML`/`eval`, `MANUAL_CSP` sandbox, `store.files.safe` + junction checks, and v1 URL redirect sanitisation form a cohesive defense.
- **Pinned FEATURES coverage:** every pinned ID for steps 62, 72, 77 and 78 maps to brief rules and acceptance tests (with G9/G10 splits reconciled cleanly for `PLAN.md`).

### What couldn't be checked

- Running the four acceptance test files (`test_step62.py`, `test_step72.py`, `test_step77.py`, `test_step78.py`) against the throwaway implementation, and running Edge headless (`in_edge`, `__COMPAT_LAYER` behaviour) or Ubuntu `tsc 7.0.2` / `Node 26.14` against built code: the steps aren't built in this repository yet (skipped here, to be re-run by Claude on the throwaway version per RECIPE 20.5).

## Questions for the user

none

## Reviewed by Claude (Opus 5.6, 2026-12-26)

Every finding is accepted, and every change but one is kept. The throwaway version failed three of the changed tests, each for a real gap: `NaN` in a post, `%2f` in a manual's address, and the button of a call on a part's card. Changed or added after the check:

- **A refused body is read for at most 10 seconds, not `MAX_BODY` bytes** (step 62, rule 9). With the byte cap a picture over the limit would have got a broken connection in place of "too big", which `test_too_big` forbids. A post that never ends now has a test, and so do two Hosts, two lengths and `Transfer-Encoding`, which had only the rule.
- **A message box is emptied although the action changed the page's hash** (step 72, rule 7). The throwaway compared the hidden hash too and kept the sent words in the box; no test saw it, as the hash never changed in one.
- **180 between the board and what stands outside it** (step 78, rule 4) is now measured by the test.
- **The list for PLAN's appendix** names one step for each id, where the check left some open.

The four files are sealed with this commit.

## Settled after each step (the conductor)

### Step 62

- **A waiting proposal about an app keeps its own page** (rules 2 and 4 changed). Rule 4 sent the page of an idea to its app as soon as the proposal lay in the app's folder or the link named the app; step 35 does both when the proposal is written, so it could never have been decided. The builder's doubt. The tests are in `test_web_routes.py`; no sealed test said otherwise.
- **A request without an HTTP version** is refused with 400 like any other without a Host; it stumbled and wrote an error to the log. Found by the conductor's own requests (32 hostile ones, 12 at once, 5 hang-ups: nothing else).
- **For step 66:** the Ideas page and the app's page must both lead to `/idea/<stem>` for a waiting proposal about an app.
- **Agreed:** the builder's calls in `62-report.md`, among them that `/idea/<slug>` of a piece of work leads to the Work tab, and up to a second of reading after a refusal.

### Step 72

- **`#…` addresses, the scroll and the focus** (rule 7, `arrived`). The builder's first two doubts: v1 has links such as `/settings#week`, and a browser doesn't scroll to one that a script opens. The builder scrolled in `push`, which would have thrown the page to the top at each step into the map (77).
- **A form outside `#page`** (the side panel's, from step 63) kept its words after they were sent; now it is emptied like any other. Found by reading.
- **`srcset`, `poster` and `ping` are left out by `el`** (rule 3), so that not only the policy stops an address in them.
- **`tests\test_web_browser.py`** is new, the builder's own idea: a made-up page in Edge types, ticks, chooses, sends, is refused, follows a `#…` and goes Back, so the small page of the tests is held against a real browser. It agreed in everything.
- **A document that starts with a heading** had a line above it: gone. The base was looked at in day and night, 1,300 and 520 wide, with the notice and "Not connected" on it.
- **Agreed:** the other calls in `72-report.md`. A step whose hash field isn't called `h` must know that a message box's name leaves out only `h`; two message boxes with the same action, target and fields don't stand on one page; `select multiple` isn't used.
- **For step 73:** Back to a long page starts where the browser puts it before the page is drawn; look whether that is good enough once a real long page exists.

### Step 77

- **Your words over newer ones** (step 72, rule 7, new). The builder's doubt: a run changes the map while you write in "The map as text"; the page takes the new text's hash and keeps your words, as the sealed test asks, and Save would have put the old text back without a word. Now the first press says that it changed and sends nothing. It is in `dom.ts` and `app.ts`, so it holds for every form of every page (About you, settings, the rules).
- **What you haven't saved stands over the map** (rule 9), as in v1: under it nobody would see it. On a map that can't be read it says why there is no Save.
- **Esc works right after the slider** (rule 7): the slider is no box for words.
- **Seen in real Edge** (`test_web_browser.py`): dragging, the wheel, two fingers, the slider, into a part and back without a reload, Esc, typing while the data comes again, the full window. Pictures of four maps, day and night.
- **Agreed:** the other calls in `77-report.md`: a look that throws at any time makes way for the plain one; the forms of a card are folded; loose steps stand under the map; one more request after a move.
- **For step 75:** v1 scrolled to the map when you opened its tab; the page around it decides that. **For step 80:** closing a card leaves the keyboard's place at the top of the page.

### Step 78

- **A mouse let go outside the map** (rule 9): a press that had not become a drag yet stayed in the hand, so the part (or the board) stuck to the pointer when it came back. `letGo` in `camera.ts` ends it, for the parts, the palace's cards and the stage's camera (step 77). A page test has it; without the change it fails.
- **Where you are, beside an open part, on a window under 1180 wide** (step 77's styles): it shrank to an empty pill. The bar goes on in a second row there. Seen in pictures at 900 and 700 wide.
- **Seen in Edge:** six fixtures over the three looks, day and night, and with a part open or gone into. A picture of Mind palace shows a pile of cards when Edge has no window: it draws a few frames of the opening and stops. `--force-prefers-reduced-motion` shows the cards at rest.
- **Agreed:** the calls in `78-report.md`. The room between columns makes long boards, as SPEC 8.5 asks; what doesn't fit is reached by dragging.
- **Known, and left:** two arrows that go round the same parts can share a stretch, and on `map-wide` one leaves "Front desk" where another arrives. Points of their own along a side would settle both (the builder's idea).
- **For step 80:** a board wider than the window is cut at the right below a zoom of 0.62 (rule 10, as v1); touch is untested. **For the first run with a window:** the dots, the flights between boards and the palace's opening were seen only as stills.

### After the four steps

- **Owed after the merge:** these four steps have no group check of their own. They are read in the next group check, so its prompt names their commits (RECIPE 7.5), as for S1.
- **Cost, for PROCESS** (builders, one Sonnet each, no retry): step 62: 220,000 tokens, 8 minutes; 72: 304,000, 17; 77: 51,000 as reported, 15; 78: 365,000, 20. The trial before: 553,000.
- **What the conductor found after a green step, for CATCHES:** 72: a form outside the page kept its words, a new page didn't start at its top; 77: Save could put an old text over a newer one, what you hadn't saved stood under the map; 78: the two above. All by reading or in pictures and real Edge, none by the sealed tests.
- **Seen once:** `test_claude.Ends` (step 24) failed in one whole run, as Windows still held a temp folder while the test deleted it.

## After G5's group check (2026-12-26)

The check is `G5-check-C.md`, with the answers at its end. Where a rule above says otherwise, this holds:
- **Step 62, rules 2 and 4:** an app that is being approved is there from the moment its `approving` says `copied`; until then the idea keeps its page, and from then on it leads to the app, also while the original still says PROPOSED.
- **Step 62, rule 13:** a link or junction at any part of a path below `static\` is a 404.
- **Step 72, rule 5:** "what was drawn last" is what the box shows, not what the page gave it. Half a number or date counts as typed, the radios of a form go together, and a choice whose option is gone leaves the select empty and is said.
- **Step 72, rule 7:** `App` also has `moved(url)`. A form is emptied right before the page is drawn as it is after the action; when it can't be drawn, the page is asked for again and the words stay.
- **Step 77, rule 1:** `draft` says a changed title too. There is no more request after a move.
- **For steps 63 and 66:** a list of apps leaves out one that is still being copied (`routes`' rule, not `apps.apps` alone). **For step 73 and later:** no `select multiple` without building its guard first.
  **For step 75 and later:** an island that changes the address calls `app.moved`, not `env.push`, and follows Back to those places itself.

**Since Gemini's fix check** (`G5-fix-check-2.md`):
- **Step 72, rule 5:** a radio is never used again for one with another `value`. A choice that is gone is said for radios as for lists, until you choose again or were told; nobody chooses for you.
- **Step 72, rule 7:** `moved` also drops a page that is still on its way, and another tab counts as another page.
