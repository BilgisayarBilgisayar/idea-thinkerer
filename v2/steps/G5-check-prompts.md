# The prompts of G5's group check (three parts, side by side)

Written by the conductor on 2026-12-26. G5 with the eight steps built beside it in two other chats is about 30,000 new lines, so the check is split
in three (RECIPE 7.2): each part is small enough to be read whole. Each part is one chat with Gemini. They change no code and
write to different files, so they can run at the same time.

## For both parts (and for Part C)

You check a finished group of steps of "idea thinkerer v2" as the other family (RECIPE 7 and 19). The builders were Claude.
Folder: `C:\Projects\idea-thinkerer-v2`, branch `v2`.

**Read first:** `v2\RECIPE.md` sections 4.2, 7, 19 and 20.4 to 20.8; the top of `v2\steps\G5-brief.md`; then for each of your
steps its part of the brief and its report (the calls and the doubts first); then the code and its tests. Read in this order:
the calls; what touches files, privacy, the network or money; the rest. Say at the end what you didn't read.

**What to look for**
1. Wrong behaviour against SPEC, the brief or FEATURES; a crash; lost data; a privacy hole.
2. What two steps assume about each other, and what no step has: the group is checked as a whole.
3. A crash halfway, two processes at once, a broken or missing file, odd names (Windows' letter case, `_` and `-`, links, short names, `..`).
4. Tests that pass although the rule is gone: take rules out one at a time in a throwaway copy in a temp folder. Prefer rules
   about privacy and about the user's yes. The builders did this too, so choose other places than their reports name.
5. A mistake that is in the brief itself counts as well: say so.

**Findings:** as RECIPE 7.1 says: **must** (tag `safety` where it concerns data, privacy, security or what can't be undone), **should**,
**nit**, each with file and line. A must comes with its case: the state or input, and what goes wrong. Try each must on a
made-up folder before you write it down. Don't restyle or re-plan what works. No points for guesses: what you couldn't show, put
under "Not verified".

**Rules:** change no code, test, manifest, brief or log. Write only your own check file. No commit. Never open
`C:\Projects\_claude\ideas`, `projects`, `state`, `logs` or `projects.toml`, any `.mat` or `.gcf` file, or the real `.claude`
folder. Don't run `v2\checks\real_check.py`. Tests: `python v2/tests/run_all.py 12` (about a minute). Made-up apps in temp folders only.

**Your file has:** scope and summary (how many must, should, nit); a table with must, should and nit for **each step** (the trial
of the builder's effort needs it; don't look up which effort a step had before you're done); a ruling on each doubt in the
reports (accepted, should, must, or for a later step); the findings; "Checked and found right"; "Not verified"; and at the end
`## Questions for the user` with only what is the user's to decide (RECIPE 20.6), or "none".

## Part A: ideas, wishes, taste and learning

- **Steps:** 35, 109, 110, 37, 111, 112. **File:** `v2\steps\G5-check-A.md`.
- **Code:** `git diff 61b060a HEAD -- v2` for `flows\proposal.py`, `wishes.py`, `pictures.py`, `about_me.py`, `shelf.py`, `taste.py`, `learn.py`,
  `suggestions.py`, `needs.py`, `registry.py`, the way a message starts a play in `reply.py`, `store\ideas.py`, `store\state.py`, the changed prompts, and their tests.
- **Asked of you in particular:**
  1. The guesses don't see what is attached to an idea, so a question can ask what an attachment answers. Is naming the files in `guess.md` enough?
  2. Take it back restores whole files. Steps 37, 110, 111 and 112 each found that it is refused once a run or a later answer changed the
     same file (`shelf.md`, `known.json`, `learn.json`, `suggestions.json`). Good enough, or should these lists take back only their own entry?
  3. An approved idea that never stood on the shelf can be offered again in the same words. Worth closing?
  4. Can anything from a strict app reach a prompt, a note, a suggestion or another app: by its name in any form, its use log, a note that was
     kept before the app became strict?
  5. Can a run decide something that is the user's (settle a question about money, privacy or deleting; accept a note; start a build)?

## Part B: approval, rules, privacy, and the four steps built beside the group

- **Steps:** 36, 38, 39, 40, and 81, 82, 49, 83. **File:** `v2\steps\G5-check-B.md`.
- **Code:** `git diff 61b060a HEAD -- v2` for `flows\approval.py`, `rules.py`, `reads.py`, `rule_card.py`, `privacy.py`, `reply.py`, `store\apps.py`, `store\journal.py`,
  `store\history.py`, `store\timeline.py`, `store\runs.py`, everything changed in `engine\`, and their tests. The four side steps: commits
  `adbca27` (81), `409f04d` (82), `d955cf4` (49) and `d4b969d` (83), brief `v2\steps\S1-brief.md`; they had no group check of their own (RECIPE 7.5).
- **Order:** 40, 39, 38, 36 first, since privacy hangs on them; then 83, 49, 81, 82.
- **Asked of you in particular:**
  1. `reads.guard` is the last look before every run. Find a run that gets a strict app's data, the user's own folder or a missing deny rule and still
     passes; and an ordinary run that is refused although it shouldn't be.
  2. The switch to strict while a run is starting, going or ending: is there a moment in which a run goes on with the looser rules?
  3. An error or a crash after each write of the switch, both ways: is the app always strict afterwards?
  4. The pass goes on past a refused task since step 39 (`Decision.one_task`, `Pass.refused`, by the conductor): can it loop, or hide a wait from the user?
  5. Every rule made stricter stops the run that is going (`rules._end_looser`, `runs.stop_live`, by the conductor): does one get past, or is a run stopped for nothing?
  6. A crash at each point of an approval: does the next pass finish it or leave it whole, and is anything of the user's lost?
  7. Writing a value into a `projects.toml` with mixed line ends makes them all CRLF (code of step 01). Worth a fix?
  8. Do the merged parts fit the code they were merged into (`maps.py` and the journal, `migrate\v1.py` and `reads`' idea of strict)?

## Part C: the web server, the page's base and the map

- **Steps:** 62, 72, 77, 78, built in a third chat; brief `v2\steps\S2-brief.md` (with "Settled after each step" at its end). They had a brief check and
  no group check of their own (RECIPE 7.5). **File:** `v2\steps\G5-check-C.md`.
- **Commits:** `2d37dda` (62), `f36e14d` (72), `5e63539` (77), `8fa176d` (78), `ac1c8b8` (one line in `test_claude.py`), merged in `9858779`.
- **Code:** `v2\thinkerer\web\` (all of it), `run_web` in `v2\thinkerer\__main__.py`, `v2\web\src\`, `v2\web\build.sh`, `v2\web\tests\`, `v2\tests\test_web_*.py`, `webfixtures.py`,
  `webpreview.py`. Leave out `v2\web\static\` (made from `src\` by the build) and the fixtures; say whether `static\` is what `src\` gives.
- **Order:** `server.py`, `routes.py`, `dom.ts`, `markdown.ts`, `app.ts`; then the map.
- **Tests:** the page tests need Ubuntu's Node through the build script and Edge without a window; both are used by `run_all.py` already. Start the server
  only on a made-up folder in a temp folder (`--data`), on a port of its own, and stop it.
- **Asked of you in particular:**
  1. Can another page in the user's browser, or another program on the PC without the token, read anything or press anything?
  2. Can text that a run wrote (a proposal, a map, an answer, a file's name) become an element, a script, or a link that leaves the app unseen?
  3. Can a path in an address reach a file it shouldn't: a private app's data, `state\`, `about-me.md`, a link, an odd spelling?
  4. Can what the user typed be lost, sent twice, sent to another app, or put an older text over a newer one?
  5. Does the map hold with odd maps: loops, 120 parts, very long names, a map that can't be read?
  6. Do these steps fit what G5 changed meanwhile: `maps.py`, a private app (step 40), an app that is being approved (step 36)?
