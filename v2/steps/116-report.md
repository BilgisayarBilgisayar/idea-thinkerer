# Step 116 report

## Built
- `flows\guide_asks.py` (new, about 355 lines; beside `guide.py`, which would have gone well over 500): `asks`, `estimate`, `Source`, `sources`, `missing`, the run's `{{asks}}` / `{{promises}}` / `{{problems}}`, the questions of the points that waited, the saved `estimate` and `stop_at`. `guide` (454 lines) imports the names the acceptance test uses; its settle sends a lacking guide back and, after the last try, shows it with the list above it.
- `store\plans.py`: an Android plan needs "It works with the PC off"; `Facts.install` and `Facts.sample`. `[costs] trial`. `execute_guide.md` and `plan_format.md`.
- Shared with what was there: `work_runs.note_problems` (was `plan`'s), `checks.add_questions` (out of `take_questions`), `wishes.read`.
- Size: about 300 lines of program against the brief's 170: the permissions in words, the variants of the check's lines and the reading of the sources took the rest.

## Calls I made
- The plan had no line for "a program to install" or for the made-up sample (E43): two optional Build facts lines, `Install:` and `Sample:`. "A host the rules don't allow" is a site named in backticks on the Internet line, or internet the app's rules don't give. No tool is in `rules.TOOLS` yet.
- "Data the runs may not read" is a strict app or one with never-read patterns. A phone page is a page whose plan's reach or promises say "phone".
- The estimate counts the steps not done yet (that is what is still to be spent); the third for fixes leaves Look steps out ("they count their steps and briefs only"). Its `forms` parameter changes nothing yet.
- "you said" is looked for in `PROPOSAL.md`, the app's proposal, the conversation's entries by `you`, and the `said` points; not in what the app wrote.
- The points that waited are asked only in the guide of the work that made the app (`kind` "app"), not in every later change to it; an answered one gets no line any more.
- SPEC 5.14 also speaks of a `knew` tag that disagrees with `wishes.json`: not checked, as the brief checks "you said" alone (no promise is tied to a point, and `knew` may come from `about-me.md`).

## Doubts
- The guide book is not rewritten after the user answers a point that waited: it can then be approved still saying "You weren't asked yet: ...", and the answer stands only in PROGRESS.md and the conversation. Step 51's change run, or one more guide run, would have to put it in.
- The lines must stand word for word; a writer that rewords one costs a second guide run (about `[costs] guide`), then the user gets it with the list above it.
- A run sent back writes the guide anew from the draft; if that run is cut short, its half file replaces the draft of the whole one.

## Caught before green
- Type check: `ctx.config` passed where `Config` is asked for (four places).
- Unit test (my own set-up): the guide's run needs the approval's decision to count the work as built.
- Gate reading: my test of `ask_waited` wrote `item.json` without the journal's lock, and passed only because no `state\` folder was there yet.

## Not tested
- A real guide run: whether the model keeps each line as it stands and writes the sources in the form asked.
- A real plan run writing `Install:`, `Sample:` or backticked sites.

## Ideas this opened
- none

## Left undone
- The estimate is worked out again after each group by step 61 (`estimate.now`); the "only what v2 decided" filter is step 67's.

## Tools
- `reading.py map` and `show`; line ranges of the brief, the earlier rules and test files; `python -m unittest`, `run_all.py 12`, mypy.
- Opened whole beyond the rule: `guide.py` (the step asks), the two prompts, the two acceptance files (116 and 42's fixture), report 43.
- No packages installed; nothing started Ubuntu, a sandbox, Claude or agy.
