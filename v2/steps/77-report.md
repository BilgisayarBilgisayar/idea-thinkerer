# Step 77 report: the map stage

## Built
- `thinkerer\web\views\__init__.py` and `views\map.py` (the map's data: `MapView` and its types, `step_title`, `look_of`,
  `map_data`).
- `web\src\map\`: `model.ts`, `card.ts`, `edit.ts`, `camera.ts`, `looks.ts`, `plain.ts`, `stage.ts`.
- `web\src\styles\map.css`; `web\src\pages\app.ts` and its line in `pages.ts`.
- `web\static\`: the compiled files and `map.css`. `src\views.ts` and `SHAPES.json` rewritten by Python.
- Eleven fixtures `web\fixtures\map-*.json`, built in `tests\webfixtures.py`.
- Tests: `tests\test_web_map.py`; `web\tests\map-model.test.ts`, `map-card.test.ts`, `map-stage.test.ts`; three methods
  in `tests\test_web_build.py` with the ids and the page tests' names; a second case in `tests\test_web_browser.py`
  (drag, wheel, into a part and back, Escape, typing while the data comes again, the full window).
- Changed of step 72's files, only these: `pages.ts` (the line), `tests\webfixtures.py` (the fixtures),
  `tests\test_web_build.py` and `tests\test_web_browser.py` (the new cases).

## Calls I made
- The map's fixture builders are in `webfixtures._maps()`, merged with `BUILDERS` where the files are written; they
  are not typed into the `BUILDERS` dict itself. The made-up map texts stand beside them.
- The plain look is what you see until step 78. Its stage keeps the class `look-<picked>` and gets `plain` too. It
  has no zoom buttons and no depth slider (CSS hides them: it lists everything, and nothing to zoom).
- A look that throws is replaced whether it threw when made, shown, updated or at "Whole map".
- Under the map also: the steps that belong to no part ("For the whole work"), as v1 had them. The brief names only
  + Part and the text, but `loose` is in the data for this.
- A map that can't be read hides the empty stage. Its draft offers Discard only, not Save. The first 8 problems
  show, then "and N more" (v1's 8). Its text stands open; a readable map's text is folded.
- The draft bar stood under the map; the conductor moved it above, as in v1.
- The card's forms are folded into "Change this part" and "Connections", as v1 had them. A connection's two buttons
  are two forms (`map.edit_connection`, `map.disconnect`).
- A card that closes is emptied at once, so no hidden form stays behind; it slides out empty.
- `pan().area()` is `tools.area()` less the bar, the dock and the open card (v1's numbers).
- `setPointerCapture` that fails (the pointer already gone) is passed over.
- A native drag of a link in the view is stopped, or it would end the pan.
- Back to another tab or page of the app moves nothing on the map.
- `MapExtra` items are drawn as a list; a button is `btn sm` with `type="button"`.
- A `+ Part` form is keyed by where you are, so words for one place never go to another. They are not kept when you
  move away.
- The dashed moon and the colours are all by name (`data-hue`); no colour is set from script.

## Doubts
The first is settled by the conductor (`S2-brief.md`, "Settled after each step"): such a press now says it and sends nothing.

- **A live refresh gives typed words the new hash.** The data comes again, `h` follows, and what you typed stays (the
  sealed test asks for exactly that). Pressing then saves over a change made meanwhile, which `h` was to stop. It matters
  most for "The map as text": the whole old text goes back. It is step 72's rule about forms, so it is not changed here.
  Step 70 could refuse a `map.text` whose words were written on an older hash, if the form carried that hash apart.
- The map follows its own moves; `app.ts` still holds the address it drew last, so the next poll after a move fetches the
  view once more. Harmless, one request.
- The same poll counts as a new wish: an action pressed while it is on its way isn't drawn from its answer (the next
  poll draws it).

## Caught before green
- The browser case: a card's box couldn't take focus in the instant the card opened, because `visibility` was still on
  its way. Fixed in `map.css`. No page test could see it.
- The same case: its second change of the map was the same as its first (my test's data).
- By the conductor, in a picture: a map that can't be read explained a Save it doesn't have.
- In the pictures: "1 of 1 steps", and the plain look's entries had no contrast by day.

## Not tested
- Real pointer input: the browser case sends made-up events, so pointer capture itself is not exercised.
- `onSize`'s 120 ms wait in a real window, and "less motion" (`reduced`).
- `pan().fly` over several frames (only the arithmetic, `glide`).
- A real server view with a map: none exists before step 67.
- The narrow layout only by one picture (500 wide).

## Ideas this opened
- The plain look could stay as a fourth, pickable "List", for keyboard and screen reader use.

## Left undone
- none

## Tools
Python 3.13 standard library and unittest, mypy (strict), TypeScript 7.0.2 and Node 26.14 in Ubuntu, Edge without a
window.
