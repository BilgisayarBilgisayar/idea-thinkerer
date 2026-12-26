# The catch log

Every mistake found, one line each (RECIPE 10). Every group check reads it; the conductor sums it up every few
groups. **Built by** says the family and, where it matters, the model: every planner, builder and conductor run up
to the G2 fix ran on Sonnet, including the planning work that RECIPE 2.1 gives to the strong model (Opus). From the
G2 fix review on, planning, checking and fixing run on Opus.

| Date | Step | What was wrong | Built by | Caught by | Cost to fix |
|---|---|---|---|---|---|
| 2026-12-18 | 02 | A lock that had just been made was judged stale by the test's fixed clock | Claude (Sonnet) | unit test (a new two-thread test in step 04) | a fix in review |
| 2026-12-18 | 02 | On Windows, releasing a lock failed for an instant and left it held | Claude (Sonnet) | unit test (the same) | a fix in review |
| 2026-12-18 | 04 | A step was committed and pushed with a failing test | Claude (Sonnet) | conductor (the next run) | one fix commit; commits now wait for green |
| 2026-12-18 | 04 | A test's own cleanup hit the same Windows race | Claude (Sonnet) | unit test (flaky) | a fix in the test |
| 2026-12-18 | 01–05 | About 125 type mistakes, once the type check was switched on | Claude (Sonnet) | type check | one annotation pass, no change in behaviour |
| 2026-12-18 | 11 | A broken settings file would have been overwritten and lost | Claude (Sonnet) | conductor (reading the step's calls) | a fix and its test |
| 2026-12-19 | E38 | The group check was put after the brief, not before it | Claude (Sonnet) | conductor (writing RECIPE.md) | a fix in SPEC 5.4 |
| 2026-12-19 | 06 | M1: adding a key after a multi-line array put it inside the array, so no key could be added to a strict project | Claude (Sonnet) | group check | a fix and two tests |
| 2026-12-19 | 06 | M2 (safety): `projects\x\` and `[projects.X]` were two apps, and the folder's spelling lost `privacy = "strict"` | Claude (Sonnet) | group check | a fix and a test |
| 2026-12-19 | 06 | M3 (safety): saving `foo` overwrote the app `Foo` on Windows | Claude (Sonnet) | group check | a fix and a test |
| 2026-12-19 | 10 | M4 (safety): a timeline's app or idea could be several path segments | Claude (Sonnet) | group check | a fix and a test |
| 2026-12-19 | 10 | M5: NaN, Infinity or 1e20 as a time crashed crash recovery and reached runs.json | Claude (Sonnet) | group check | a fix and two tests |
| 2026-12-19 | 13 | M6 (safety): a tampered timeline entry was found only after files were already deleted | Claude (Sonnet) | group check | a fix and a test |
| 2026-12-19 | 13 | M7 (safety): a folder where a deleted file had been was missed, and the backup was copied into it | Claude (Sonnet) | group check | a fix and two tests |
| 2026-12-19 | 13 | M8: prune compared folder times with the injected clock, deleted backups of unreadable records, and crashed on a link | Claude (Sonnet) | group check | a fix, three tests and a gate (`test_clocks.py`) |
| 2026-12-19 | 13 | M9: two actions in one clock tick could swap order or share an id | Claude (Sonnet) | group check | a fix and a test |
| 2026-12-19 | 13 | M10: an empty timeline was deleted outside its lock, so a reply could be lost | Claude (Sonnet) | group check | a fix and a test |
| 2026-12-19 | 04 | M11: editing an idea rewrote the inbox, then moved its files without their locks or retries | Claude (Sonnet) | group check | a fix and two tests |
| 2026-12-19 | 06 | S1: two registrations of one folder could both pass the check (outside the lock) | Claude (Sonnet) | group check | a fix and two tests |
| 2026-12-19 | 04, 07 | S2: a broken inbox.json or attachments index.json was overwritten | Claude (Sonnet) | group check | a fix and three tests |
| 2026-12-19 | 05 | S3: set_field put a field before the BOM | Claude (Sonnet) | group check | a fix and a test |
| 2026-12-19 | 07 | S4: merge copied links, and a failing move could lose track of files | Claude (Sonnet) | group check | a fix and three tests |
| 2026-12-19 | 10 | S5: a lost run's lane ignored the current file's own | Claude (Sonnet) | group check | a fix and a test |
| 2026-12-19 | 10 | S6: a title that isn't text crashed legacy_cost_key | Claude (Sonnet) | group check | a fix and a test |
| 2026-12-19 | 10 | S7: tries_key made keys of "None" for missing fields | Claude (Sonnet) | group check | a fix and a test |
| 2026-12-19 | 10, 13 | S8: deletes without Windows retries; a restore that a crash could leave half-written | Claude (Sonnet) | group check | a fix and three tests |
| 2026-12-19 | 11 | S9: note_task could overwrite a lock taken over from it; `started = Infinity` looked live forever | Claude (Sonnet) | group check | a fix and three tests |
| 2026-12-19 | 11 | S10: one target string was read letter by letter | Claude (Sonnet) | group check | a fix and a test |
| 2026-12-19 | 13 | S11: `Projects/x/timeline.jsonl` didn't map to app x | Claude (Sonnet) | group check | a fix and a test |
| 2026-12-19 | 10 | S12: removing an entry rewrote other lines' bytes | Claude (Sonnet) | group check | a fix and a test |
| 2026-12-19 | 08, 11 | S13: thread tests claimed the real clock but used the fixed one, which hid M8 | Claude (Sonnet) | group check | seven tests changed |
| 2026-12-19 | 07 | A merge would follow an attachment that is itself a junction | Claude (Sonnet) | fixer's own review | a fix and a test |
| 2026-12-19 | 13 | Take it back could raise halfway on an odd timeline file in a created folder | Claude (Sonnet) | fixer's own review | a fix |
| 2026-12-19 | G2 fix | The first M7 fix flagged a folder the action itself had made | Claude (Sonnet) | unit test | a fix before the commit |
| 2026-12-20 | G2 fix | The M4/M6 fix checked an owner's name but not its lock key: a name of 147-160 characters passed the first check, then the lock refused it halfway through Take it back | Claude (Sonnet) | Gemini (fix check) | a fix and two tests |
| 2026-12-20 | G3 brief | The brief gave v1's `item.json` key as `checked` (it is `checks`), kept v1's `-gemini` run id (v2's id rule rejects it), and let a final check fall back to the builder's family (E19 forbids it) | Claude (Opus) | Gemini (brief check) | fixes in the brief |
| 2026-12-20 | 02 (seen at 16) | On Windows the lock's exclusive create was refused for an instant (`PermissionError`) while the last holder's file was being deleted, and it escaped `lock()`; reads refused during another thread's replace weren't retried either | Claude (Sonnet) | conductor's gate run (`test_proposals` failed once) | the step's retry on Opus: a fix and four tests |
| 2026-12-20 | 24 | A test's fake `claude` read its stdin in the locale's encoding, not UTF-8 | Claude (Sonnet) | builder (its own full-suite run) | a fix in the test before the report |
| 2026-12-20 | 29 (acceptance test) | The test forbade the word "thinkerer" in the gates while pinning `HOOK_NAME = "idea-thinkerer-v2-gate"` in `agy_gate.py`: no code could pass both. It now checks the gates import nothing of the package | Claude (Opus, planner) | builder (RECIPE 6.3) | a brief fix (Gemini checks it with the G3 group check) |
| 2026-12-20 | 29 (brief fix) | The fixed acceptance test loads the gates but never runs their functions, so an import of thinkerer inside a function would pass | Claude (Opus, planner) | Gemini (check of the brief fix) | a second brief fix: an `ast` walk of the whole file |
| 2026-12-20 | 21 | M1: the slot rule runs before `--only`/`--target` and `hold.json`, so "Do it now" on a second new build runs nothing, and a held new build blocks the others (the brief's order) | Claude (Opus, planner) / Claude (Sonnet) | group check (flagged by the builder) | a fix and its test (group fix) |
| 2026-12-20 | 25 | M2 (safety): a project-relative deny rule (`Read(/raw_data/**)`) points at Ubuntu's root in an agy run in Ubuntu, so it protects nothing | Claude (Sonnet) | group check | a fix and its test (group fix) |
| 2026-12-20 | 25 | M3 (safety): the agy hook command is unquoted, so a path with a space starts no gate and agy runs ungated (v1's) | Claude (Sonnet) | group check (flagged by the builder) | a fix and its test (group fix) |
| 2026-12-20 | 27 | M4: any run that passes its environment check clears every problem's 24-hour timer, and two problems overwrite each other, so the Needs-you alert never fires | Claude (Sonnet) | group check (flagged by the builder) | a fix and its test (group fix) |
| 2026-12-20 | 28 | M5: a crash in a phase's settle drops the run's own record (usage, cost, player, log) and counts a try even after a quota stop | Claude (Sonnet) | group check (flagged by the builder) | a fix and its test (group fix) |
| 2026-12-20 | 28 | M6: under Run now, a run still wraps up as soon as the user is active | Claude (Sonnet) | group check | a fix and its test (group fix) |
| 2026-12-20 | 20 | M7: a run's spec never carries the brief's name, so a half-written brief is never set aside after a crash | Claude (Sonnet) | group check | a fix and its test (group fix) |
| 2026-12-20 | 16–30 | S1–S11: hand-offs for E41/E52, a stale config mid-pass, agy's environment check in Ubuntu, Run now never pinned, recovery skipped after a failed delete, the real home reachable from a test, a newer Gemini reading overwritten, a cross-drive path crash, huge integers, PowerShell's encoding | Claude (Sonnet) | group check | S3–S11: a fix and a test each (group fix); S1, S2: not a problem in G3, notes for steps 40, 44 and 47 |
| 2026-12-20 | 16 | `quota.fresh_quota` asks agy without the lock and then writes, so it can overwrite a newer saved Gemini reading (S8's case, in step 16's code) | Claude (Sonnet) | fixer's own review | a fix and its test (2026-12-25) |
| 2026-12-20 | 23 | A home deny rule (`Read(~/.ssh/**)`) becomes a folder under the run's folder in agy runs, so it protects nothing (v1 has the same) | Claude (Sonnet) | fixer's own review | a fix and its tests (2026-12-25) |
| 2026-12-25 | 23 | A deny rule with a wildcard (`Read(/raw_data/*.csv)`, `Read(C:/x/*.mat)`) reached agy without its starting point, so it protected nothing there (the same lines as the home rule; v1 has the same). Whether agy honours a wildcard at all is for real check R1 | Claude (Sonnet) | conductor (fixing the home rule) | a fix and its test, with the home rule |
| 2026-12-25 | design | E65 and E66 as drafted: a main pass could pick up a plain question while it was being answered, an answer could undo a later message, and replies whose cost reads 0% never counted against the 1% | Claude (Opus 5.6) | plan check | SPEC 5.6 |
| 2026-12-25 | design | Recipe 1.3 as drafted: a missing report section was both a failing gate and not a try, nobody was named to settle or review a safety doubt, and step 33's estimate left out four of the eight modules it changes | Claude (Opus 5.6) | plan check | RECIPE 19, PLAN |
| 2026-12-25 | design | The guard added for the first of these ran out after 30 seconds, while a reply may wait 10 minutes; and the first of two questions in a row stayed queued | Gemini | conductor (reviewing the check) | SPEC 5.6 |
| 2026-12-25 | design | SPEC 11.2 "verified against GitHub's documentation" chose a token that the same documentation says doesn't work for a collaborator, and counted on a phone notification for every comment | Gemini | conductor (reading the pages) | SPEC 11.2 |
| 2026-12-25 | design | SPEC 5.6's pending-reply guard named the task kinds `change`, `request` and `revise`; only `revise` exists, so the main pass would have started a plain question's work. The brief and its acceptance tests repeated the names, so the tests would have passed | Claude (Opus 5.6) and Gemini | conductor's trial of the acceptance tests | SPEC 5.6, the brief, two tests; a made-up kind is refused now |
| 2026-12-25 | design | SPEC 5.6 cleared the guard when the reply's run is under way, but its file goes before the reply is settled, so a pass could start the work in between | Claude (Opus 5.6) and Gemini | conductor (writing the brief) | SPEC 5.6 |
| 2026-12-25 | 32 brief | (safety) A project's rule such as `Read(/raw_data/**)` counts from the run's own folder; a reply's own folder is a temporary one, so the rule would have protected nothing in the app's copy | Claude (Opus 5.6) | conductor (writing the brief) | `rules.anchored` in the brief, and its tests |
| 2026-12-25 | 33 brief | Do it now looked for the message's task under a name that is gone by then, could start older work of the same app instead, and said "nothing is queued" while a reply was being written | Claude (Opus 5.6) | conductor's trial of the acceptance tests | the brief and a test |
| 2026-12-25 | 32 brief | (safety) Anchoring project deny rules only to `projects\<app>\` and `copies\<app>\` left `work\<id>\repo\`, `work\<id>\app\`, `work\requests\` and drive-letter rules (`Read(C:/...)`) unprotected, and strict work repos or `itself` weren't fully guarded/tested | Claude (Opus 5.6) | brief check | fixes in G4-brief.md and test_step32.py |
| 2026-12-25 | 32 brief | (safety) Broken `projects.toml`, broken `work\*\rules.json`, malformed `extra_deny` or an unreachable project `path` could silently bypass `RulesUnreadable` and expose a strict app's copy | Claude (Opus 5.6) | brief check | fixes in G4-brief.md and test_step32.py |
| 2026-12-25 | 32 brief | Pending-reply guard races: `take` didn't clear `waits`, PID entries had no 30-min staleness cap, step 5 missed unmarked/already-answered messages, and `leave_for_next` after `queue.build` repeated G3 M1 | Claude (Opus 5.6) | brief check | fixes in G4-brief.md, SPEC.md 5.6 and test_step32.py |
| 2026-12-25 | G4 gates | (safety) Gate bypasses: case-sensitive `NAME` and fence bugs in `test_reports.py`; top-level unsealed manifest and unverified unsealed hashes in `test_acceptance_manifest.py`; single-slash `USER_PATH` (`C:\\Users\\<name>`), skipped UTF-16 BOM files and conductor skip in `test_privacy.py` | Claude (Opus 5.6) | brief check | fixes and unit tests in all three gate files |
| 2026-12-25 | 33 brief | `test_step33.py` didn't test `agy.run`/`wsl.check`/`bases`/`reply.run` E67 wiring, used equal timestamps in `latest_model_id` (tie-break trap), and allowed a partial commit contradicting RECIPE 4.3/5.2 | Claude (Opus 5.6) | brief check | fixes in G4-brief.md and test_step33.py |
| 2026-12-25 | 32 brief | `release` didn't update `at` (starving other waiting replies in `next_waiting`), `recover_lost_runs` lock placement, read-only `entries`, `trigger`↔`api` circular import and `take_out` cascade errors weren't pinned | Claude (Opus 5.6) | brief check | fixes in G4-brief.md and test_step32.py |
| 2026-12-25 | 33 brief | (safety) `Do it now: yes` from a reply could auto-force an unrelated older task even on a plain message that queued nothing; `api.activity` for ideas/both lanes and `NotNow` note lacked acceptance tests | Claude (Opus 5.6) | brief check | fixes in G4-brief.md, SPEC.md 5.6 and test_step33.py |
| 2026-12-25 | 31 brief | `registry` belonged in `NOT_FLOWS` (not `flows()`), `status_lines` must return one section block for `status.render`, SPEC 7/3.5 signatures lagged calls 2 and 9, and `test_step31.py` missed four fault/clear cases | Claude (Opus 5.6) | brief check | fixes in G4-brief.md, SPEC.md and test_step31.py |
| 2026-12-25 | 34 brief | (safety) Strict-app toast redaction only mentioned questions (not `data_in_copy` file names or folderless `rules.json` strict apps), and `test_step34.py` didn't test `reply.run`, `registry.hooks().waiting` or truncation | Claude (Opus 5.6) | brief check | fixes in G4-brief.md and test_step34.py |
| 2026-12-25 | R1 plan | (safety) R1 said the headless conductor sees/clicks the toast, misquoted `schedule.show`, omitted `agy_version`, omitted an anchored `--add-dir` Read/Glob/Grep decoy, and only cleaned up Windows' agy hooks file (not Ubuntu's) | Claude (Opus 5.6) | brief check | fixes in G4-brief.md |
| 2026-12-25 | 32 brief | A message sent while a reply was being written would never have been answered: the brief took the messages after the last reply, and that one stands before it | Claude (Opus 5.6) | builder (step 32) | the code and the brief |
| 2026-12-25 | 03, 32 | (safety) A "never read" rule that reaches a project through a wildcard, a parent folder or `~` was skipped, so it protected neither the copy nor the work folders (v1 has the same) | Claude (Sonnet), from v1 | builder's doubt (step 32) | a fix and its tests |
| 2026-12-25 | 32 brief | (safety) Deny rules in a project's `settings.local.json` weren't counted (v1 has the same) | Claude (Opus 5.6) | builder's doubt (step 32) | a fix and its test |
| 2026-12-25 | 32 brief | A reply whose process took over 30 seconds to start, or never started, was dropped without a word | Claude (Opus 5.6) | builder's doubt (step 32) | a fix and its test |
| 2026-12-25 | 28, 32 | A message sent while a pass did its upkeep was dated after the pass's own time, so nothing held its work back | Claude (Sonnet) | builder's own review (step 32's fixes) | a fix and its test |
| 2026-12-25 | 33 brief | (safety) A reply's "Do it now: yes" could have started older work of the app that the message didn't ask for, through a fallback meant for the button | Claude (Opus 5.6) | builder (step 33) | a stricter rule and its test |
| 2026-12-25 | 33 brief | "Doing it now, as you asked." is written although the pass can still skip the task (too close to the reset, no room left) | Claude (Opus 5.6) | builder's doubt (step 33) | waits for the group fix |
| 2026-12-25 | 33 brief | The model that answered last isn't kept apart for Windows and Ubuntu, so two Claude Code versions would make shared starts be built again for nothing | Claude (Opus 5.6) | conductor (reading the step's code) | waits for the group fix |
| 2026-12-25 | 33 brief | Runs on an idea may not show on the idea's page: their target is a file or an inbox line, not the idea's key | Claude (Opus 5.6) | builder's doubt (step 33) | goes into G5's brief |
| 2026-12-25 | 34 brief | (safety) A notification about a failed start, a failed task or an alert carries no app, so its text could have shown a strict app's file name | Claude (Opus 5.6) | builder's doubt (step 34) | a fix and its test |
| 2026-12-25 | G4 brief (R1) | The real check's folder was to be in the temporary folder, which agy is always refused: Gemini would have read nothing at all, and "no decoy was read" would have proved nothing | Claude (Opus 5.6) | conductor (writing the script) | the brief and the script: a folder in the home folder, and a readable twin beside every decoy |
| 2026-12-25 | 32 | M1 (safety): deny rules with `..`, `[...]` or `{a,b}` were dropped, so a strict app's data could be read or copied | Claude (Sonnet) | group check | a fix and five tests |
| 2026-12-25 | 32 | M2 (safety): whole paths in `never_read` were mangled, a linked project folder wasn't matched, and links in an app's records led out of it | Claude (Sonnet) | group check | a fix and five tests |
| 2026-12-25 | 32 | M3: a message whose reply had failed was answered again with the next one | Claude (Sonnet) | group check | a fix and a test |
| 2026-12-25 | 32 brief | M4: a message dated just after the pass's own time counted as waiting, so its work could start before the reply | Claude (Opus 5.6) | group check | a fix and a test |
| 2026-12-25 | 32 brief | M5: a reply whose process died left the message without an answer or a note; a failed send could wipe a question | Claude (Opus 5.6) | group check | a fix and eight tests |
| 2026-12-25 | 33 brief | M6: "Doing it now" was said without looking whether the pass would skip (known since step 33) | Claude (Opus 5.6) | builder's doubt, then group check | a fix and its tests |
| 2026-12-25 | 25 | M7: agy's log line was split at spaces, so every Gemini run in a folder with a space in its path was killed; no test had such a path | Claude (Sonnet) | group check (reading the real check's script) | a fix and tests |
| 2026-12-25 | R1 | M8: four parts of the real check could say ok without the forbidden thing having been tried | Claude (Opus 5.6) | group check | the run's log now has to show each try |
| 2026-12-25 | 31 | S1: a flow that can't be imported ended a pass with a bare traceback | Claude (Sonnet) | group check | a fix and a test |
| 2026-12-25 | 32 | S2: "now" was promised in the last 12 minutes of a window, when nothing starts | Claude (Sonnet) | group check | a fix and a test |
| 2026-12-25 | 32 | S3: what waits on one idea was matched by a part of its key | Claude (Sonnet) | group check | a fix and a test |
| 2026-12-25 | 32 | S4: four rules had no test that would fail without them | Claude (Sonnet) | group check | four tests |
| 2026-12-25 | 33 | S5: the model that answered last wasn't kept apart for Windows and Ubuntu (known since step 33) | Claude (Opus 5.6) | conductor, then group check | a fix and a test |
| 2026-12-25 | 33 | S6: four more rules without a test that would fail; an acceptance test's docstring named one it doesn't call | Claude (Sonnet) | group check | tests |
| 2026-12-25 | 33 | S7: one failed question for agy's version was remembered for good, and long versions were dropped | Claude (Sonnet) | group check | a fix and tests |
| 2026-12-25 | 34 | S8: notifications that hang held the pass's lock 30 seconds each | Claude (Sonnet) | builder's doubt, then group check | a fix and tests |
| 2026-12-25 | 34 | S9: a flow that couldn't be read once made its notifications come again | Claude (Sonnet) | builder's doubt, then group check | a fix and tests |
| 2026-12-25 | R1 | S10: the real check's cleanup had no retries and could leave a conversation behind or print Ubuntu's user name | Claude (Opus 5.6) | group check | a fix |
| 2026-12-25 | 03, 32 | (safety) A relative deny rule such as `Read(secrets/**)` was read as the project's top folder only; Claude Code applies it at any depth (v1 has the same) | Claude (Sonnet), from v1 | fixer's doubt, settled in Claude Code's documentation | a fix and tests |
| 2026-12-25 | 32 | (safety) Links in the app's own copy weren't looked for, only those in its records | Claude (Sonnet) | fixer's doubt | a fix and tests |
| 2026-12-25 | 23 | (safety) Gemini's runs held a rule such as `Read(secrets/**)` at the top of the run's folder only | Claude (Sonnet), from v1 | fixer's doubt | a fix and a test; the real check tries it |
| 2026-12-25 | R1 | The real check's command to be killed was a bare `sleep`, which Claude Code refuses or puts in the background, so the result hung on luck | Claude (Opus 5.6) | real check (its first run) | a fix in the script |
| 2026-12-25 | 23, 25 | (safety) agy ignores every deny rule with a wildcard, so in a Gemini run `Read(**/*.mat)` or a folder's name below the top protected nothing (v1 has the same) | Claude (Sonnet), from v1 | real check | a fix by the strong model: whole paths before the run, and the gate during it |
| 2026-12-25 | 25 | (safety) A command of Gemini's may ask to run outside its sandbox. The gate didn't look at that, and the rule meant to forbid it (`unsandboxed(*)`) is one agy calls invalid and ignores; only the missing person to say yes stood in between | Claude (Sonnet), from v1 | conductor (reading the real check's logs) | in the same fix |
| 2026-12-25 | R1 | In Ubuntu Gemini declined the forbidden write in words and never tried it, so the gate there wasn't shown to answer | Claude (Opus 5.6) | real check (its own "never tried") | the prompt asks it to call the tool all the same |
| 2026-12-25 | 23, 26 | (safety) In Ubuntu a command of either family could read a covered file in the run's folder by writing its name in capitals: the sandbox hides one spelling, the disk opens them all (v1 has the same) | v1's design | fixer's doubt, tried by the conductor | a rule for step 45 (SPEC 13); nothing outside the folder is reachable |
| 2026-12-26 | 32, 25 | (safety) M1 again: a rule that goes up with `..` and comes back was dropped under a folder with a bracket in its name, and when it had more `..` than there are folders | Claude (Opus 5.6) | fix check | a fix and a test |
| 2026-12-26 | 32 | (safety) M2 again: a link to a folder that holds a denied link opened that one by another path, and all of `state\` counted as a place the reply works in | Claude (Opus 5.6) | fix check | a fix and a test |
| 2026-12-26 | design (5.14) | (safety) The plan said that chat excerpts never reach `logs\`, while the engine logs all that a run reads | Gemini, in its check of 5.14 | conductor (reading the check) | the run is marked private (SPEC 5.14, step 111) |
| 2026-12-26 | design (5.14) | The pretend user looked only at apps with a full final check, though the user wanted it for all | Gemini, in its check of 5.14 | conductor (reading the check) | put back (RECIPE 20.7, SPEC 5.14, E78) |
| 2026-12-26 | design (5.14) | The use log's test looked for the length of a word in the log, where a time or a count can match it by chance | Gemini, in its check of 5.14 | conductor (reading the check) | the test checks the fields instead |
| 2026-12-26 | design (SPEC 3.3) | A crash between two steps of an approval left the idea's files in `ideas\` for good: the mark that says "not finished" was cleared before they were removed | Claude, in SPEC | conductor (writing G5's brief) | the mark goes last (SPEC 3.3, step 36) |
| 2026-12-26 | design (SPEC 8.2) | (safety) The switches of an app without a folder stood in its current work's file, so its next piece of work would have started without Strict | Claude, in SPEC; hardened by Gemini | conductor (writing G5's brief) | the app has a rules file of its own (SPEC 3.5, 8.2, step 38) |
| 2026-12-26 | design (SPEC 8.2) | (safety) Turning Strict on was refused while a run was going on the app | Gemini, in its check of 8.2 | conductor (writing G5's brief) | tightening never waits, and stops the run (step 40) |
| 2026-12-26 | plan (109, 110) | Two parts were planned before what they need exists: drawings before the picture program, the pretend user's look at a finished app before the final check | Claude, in the plan; confirmed by Gemini | conductor (writing G5's brief) | moved to steps 53 and 48 |

The G2 lines are told in full in `v2\steps\G2-check.md`, with the answers.

## Summary so far (2026-12-19)

- **What catches things:** the group check found 24 (11 must, 13 should) that the builders' own tests and the
  conductor's reading of reports missed. The type check found about 125 when it was switched on, and none since.
  The privacy scan and the size gate have found nothing yet.
- **What got through to the user, or into use:** nothing. v2 hasn't run on real data.
- **Kinds that repeat:** Windows (case, brief refusals), broken files, locks not held across a check and its
  write, clocks against file times. The first three were already silent questions when G2's brief was written
  without them; the last became a gate (RECIPE 17, version 1.1).
- **Each family's record:** Claude (Sonnet) built G1–G2; Gemini checked. Nothing yet to compare.
