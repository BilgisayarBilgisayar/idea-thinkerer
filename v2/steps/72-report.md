# Step 72 report: the TypeScript build and base

## Built
- `web\build.sh` (type-check, compile, copy styles, compare or replace `static\`, `node --test`; `--check`, `--tsc`) and
  `web\tsconfig.json`.
- `web\src\`: `address.ts`, `dom.ts`, `markdown.ts`, `parts.ts`, `app.ts`, `pages.ts` (empty table, no side panel),
  `main.ts`, `views.ts` (written by Python), `styles\base.css` (v1's two colour sets, type, buttons, cards, chips,
  message box, notices, frame, covers, moons, Markdown).
- `web\static\`: the compiled output (9 files).
- `web\tests\`: `address`, `app`, `dom`, `fixtures`, `markdown`, `parts` (31 tests), `shapes.ts`, `node.d.ts`, and
  `dom-fake.ts` (the small page the tests run on; not in the brief's list of files).
- `web\fixtures\`: `SHAPES.json`, `answer-home`, `answer-moved`, `live-night`, `problem-stale`, `problem-unbuilt`.
- `tests\webfixtures.py`, `webpreview.py`, `test_web_build.py`, `test_web_shapes.py`.
- Added by the conductor: `tests\test_web_browser.py`, `Env.arrived`, and the changes under "Step 72" at the end of `S2-brief.md`.

## Calls I made
- The compiler checks and compiles `src\` and `tests\` in one run into a temporary folder; only `src\` is taken from
  it. `views.ts` therefore makes an empty `static\views.js`.
- A message box has a `key` and `id` made of its action, target and fields, leaving out `h`: two boxes that differ
  only in another field never swap words, and a new hash keeps them. A step whose hash field has another name must
  know this.
- A cover takes the first two words that have a letter, digit or pictograph (a lone "-" is passed over).
- A link's address with an unpaired "(" is no link (v1 linked it up to the first ")").
- A notice stays until the next click on a link, `go`, Back or action.
- When a page's data is asked for again (live, or after a refusal) and the answer is an error other than 404, the
  page and what you typed stay; a 404's words take its place. A failed `go` shows the words as the page.
- A post's `at` is the address of the page that is shown, not of the address bar (they differ only if Back was
  pressed with no connection).
- `main.ts` gives up waiting for a style after 5 seconds, and scrolls to the top on a new history entry.
- `webpreview.py` also shows the view of each `answer-<page>.json` on that page, and takes `--theme`.

## Doubts
The first three are settled by the conductor (`S2-brief.md`, "Settled after each step").

- The pages that need `#...` (such as `/settings#you`) are not scrolled there: the browser doesn't do it for an
  address set by script, and `Env` has nothing for it. Step 73 or later needs a rule.
- Nothing moves the focus to `#page` after a new page is drawn (the shell gives it `tabindex="-1"`): no rule asks.
- `el` refuses what rule 3 lists and no more: `srcset`, `poster` and `ping` pass, and only the content policy stops
  an outside address in them.
- A form's `select multiple` would send its first choice only. No page has one.
- Two message boxes with the same action, target and fields on one page would share an `id`.

## Caught before green
- The compiler: my own edit of `tests\node.d.ts` left a module's heading out (TS1128).
- Found by rereading, not by a test: `open` was not set back on a box that lost the attribute; a `select`'s choice
  could be moved by a changed `selected` on an option; `at` was taken from the address bar.
- Found in the screenshots: the covers touched the message box (it got a lower margin); a line above a document's first
  heading.
- By the conductor, reading: `push` scrolled to the top, also for a map; a form of the side panel kept its sent words.
- The page tests and the acceptance tests passed on their first run after the compile error.

## Not tested
- In a real browser: a file box, a pressed Ctrl key on a link, and the poll (`test_web_browser.py` has the rest).
- The look with real pages: none exists before step 73. The base was seen with made-up parts, in day and night, 1300 and
  520 wide.
- The skip of `test_web_build.py` on a PC without WSL.
- The compiler found through `web\node_modules\` (only v1's, through the worktree's `.git` file, and
  `THINKERER_TSC`).

## Ideas this opened
- One browser test that types into a form, sends it and looks at the box, so that `reset` and `value` are checked
  where they differ from the made-up page.

## Left undone
- none

## Tools
Python 3.13 standard library and unittest, mypy (strict), TypeScript 7.0.2 and Node 26.14 in Ubuntu, Edge without a
window, the `frontend-design` skill (read for the port; v1's look was kept).
