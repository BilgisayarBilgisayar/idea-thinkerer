# Step 34 report: Windows notifications

## Built
- `engine\notify.py` (new): `Waiting`, `page_url`, `toast_xml`, `toast`, `check`, with `state\notified.json` under the
  lock `notified` (E32).
- `engine\trigger.py`: `Hooks.waiting`, `World.notify`, `check_notifications`, which `finish` calls after STATUS.md.
- `flows\needs.py`: `for_notify`: the app's name or the thing's title, the question as plain text, the cuts, a blocked
  step as stuck, and only "asks you something" for a strict app.
- `flows\registry.py`: `hooks` fills `waiting` from the flows it was given.
- `flows\reply.py`: `run` calls `check_notifications` at its end.
- Tests: `v2\tests\test_notify.py` (new). `v2\tests\support.py` changed: it replaces the default `run` of
  `notify.toast` with `no_toast`, so no test can start PowerShell through `World`'s or `check`'s default, and has a
  small `hhmm`. No existing unit test changed. No existing test reached the sender before the stand-in either: I
  recorded every call of it in one whole-suite run, and only my own test of the stand-in made one.

## Calls I made
- Each key is written down just before its own notification is sent, not all of them first: a process that dies while
  sending loses at most the one it was at.
- A strict app's text is the one sentence "asks you something" for every stage (the acceptance test asks for it for
  `data_in_copy` too), although SPEC 5.9 gives "a look to pick" as another example.
- A `strict_app` that raises counts as strict.
- The settings are read again before each check, so the switch or night hours changed during a long run count.
- `page_url` also refuses a link that starts with `//`.
- PowerShell's output is thrown away, so a pipe can't hold a toast past its 30 seconds. The real check sees only
  True or False.

## Doubts
- safety: only stages that carry an app are redacted. Three of the flow `needs` carry none and go into a toast as they
  are: `start_failed` (the last run's error text, which for a crash is the exception's message and could name a file
  of a strict app), `failed_twice` (the task's key: an app's name with a work id or a request's key, or an inbox
  line) and `alert` (its text). The brief redacts "every stage of that app", so I left them.
- A key is the same for every question of one app (`reply:app:<name>:reply_asks`). A second question is notified only
  if a check ran between the first being answered and the second being asked. The web action of step 70 gives that
  check, since sending a message clears the question; step 70 should be sure to call it.
- A flow that can't be read for a moment drops its keys, so what it waits for is notified again once it reads.
- The first check with many things waiting shows one notification each, inside the pass lock, and a PowerShell that
  hangs costs 30 seconds each, again at every pass while it goes on failing.
- Two checks at once with different lists can drop a key the other has just written, so that one shows once more.

## Caught before green
- Type check (`test_types`): mypy couldn't infer a lambda with a default argument in `check`.
- Gate (`test_reports`): the report was still the stub at the first whole run (expected).

## Not tested
- The PowerShell script itself, that Windows shows the toast, and that Open and a click reach the page (the real check
  after this group; the server is step 62).
- A toast Windows keeps back, or notifications switched off for PowerShell in Windows: the script may still end with
  0, and it then counts as shown.
- Two real processes checking at once (the tests nest one check inside another).

## Left undone
- The check after each web action is step 70's.

## Tools
Python 3.13 standard library, unittest, mypy (through `test_types.py`), the parallel test runner.
