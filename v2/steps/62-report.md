# Step 62 report: the server

## Built
- `web\__init__.py` (new, empty).
- `web\site.py` (new): `Refused`, `Done`, `UploadedFile`, `Upload`, `View`, `Action`, `Attach`, `Site`, `Answer`,
  `Live`, `Problem`, `site` (empty tables), `text_hash`, `same`.
- `web\routes.py` (new): `Address`, `address`, `back`, `moved`, `there`, `old`, `file_of`, `manual_of`, and two
  helpers the server also uses, `segment` and `query_of`.
- `web\server.py` (new): the constants, `theme`, `parse_multipart`, `Server`, `Handler`, `make_server`, `main`,
  `data_id`, `already_running`, `tell`.
- `__main__.py`: `web` is built (`run_web`); it left `BUILT_IN_STEP`.
- `v2\web\fixtures\ROUTES.json` (new): the 38 cases of the acceptance table, in order.
- Tests: `test_web_server.py`, `test_web_routes.py` (new). `test_main.py`: `NotBuiltTests.CASES` lost its `web` line.

## Calls I made
- `/idea/<slug>` that is both a piece of work and an idea whose proposal moved into the app (and has no inbox line
  or waiting proposal of that name) goes to the app's Work tab (rule 5), not to the bare app page (rule 4). The
  data request for the same name answers `go` without a tab.
- A number too big to be finite (`1e999`) is refused like `NaN`.
- In a file's path, a segment that ends in a dot or a space is refused: Windows reads it as another name.
- An upload's `at` stays among `upload.fields`; a file part named `at` is not handed to the handler.
- A multipart post without a boundary reaches the handler with nothing in it (U002), it isn't refused.
- After an answer to a body that wasn't read, what is still coming is read for up to 1 second (`LINGER`), so that
  Windows doesn't drop the answer (the 411 "at once", the 400 and the 405 too).
- A broken request line is answered as HTTP/1.0, so that it gets the headers too.
- After an action a new `Context` is made for the page, so a changed setting (the theme) shows at once.
- A view after an action that holds what JSON can't say counts as a page that failed: 200, `view` null, logged.
- The 2,000-character limit is on the page's address; `/api/view/...` has only the request line's own limit.
- The log's `at` is the PC's local time.
- `python -m thinkerer web` keeps the data folder it found at the start; each request loads its settings anew.

## Doubts
- (Settled by the conductor, with a test: what isn't approved keeps its own page.) Rule 4 and SPEC 9.2: the migration puts proposals about an app into `projects\<app>\proposals\`. If a proposal
  that still waits for a decision can lie there, its idea page sends you to the app, and it can't be decided there
  unless the app page shows it. Step 66 or 85 should settle it.
- (Settled the same way; step 35 does write it at once.) Rule 4: `moved` trusts the `app` of a line's link in `inbox.json`. Nothing in v2 writes that yet; a later step
  that records the app when the proposal is written, before the approval, would send the idea's page away too early.
- S055 is in this step's pins, but no test names it: the brief moves it to step 63 in PLAN's appendix.
- Sizes: `server.py` is 554 lines (brief: about 450), `routes.py` 228 (about 200).
- Stopping (idle or Ctrl+C) doesn't wait for a request that is running. With no actions yet it can't matter.

## Caught before green
- The first run of the acceptance tests showed a `SyntaxWarning`: a backslash in the docstring of `routes.py`.
- Nothing else: the acceptance tests, my tests, mypy and the gates passed on their first run.
- Found on rereading, not by a test (tests for both added after): after an action whose page failed, the answer
  said theme `day` and a live version ending `-0` whatever they were; and a view that couldn't be written as JSON
  would have turned a done action into a 500.

- By the conductor's own requests: a request without an HTTP version (`GET /`) raised an error instead of being refused.

## Not tested
- A real browser: the shell asks for `base.css` and `main.js`, which step 72 makes.
- `pythonw` for real (the message box is replaced in the test).
- A browser that hangs up in the middle of an answer (only that `handle_error` doesn't log a hang-up).
- A post from the app's own page that drips: each read has 60 seconds, there is no limit for the whole.

## Ideas this opened
- `/health` could also name the code's version, so that a start after an update replaces the old server instead of
  opening its page.

## Left undone
- The real tables of `site()` are empty, by the brief: every page says it isn't built yet (steps 63 to 70).

## Tools
Python 3.13 standard library, unittest, mypy (strict), the parallel test runner.
