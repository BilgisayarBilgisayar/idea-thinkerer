# The prompt for the check of G6b's short brief (steps 45 and 126)

Written by the conductor on 2026-12-27, the lighter way (X4 in `PROCESS.md`): the acceptance tests were tried on a throwaway version, and the other family reads only what no trial shows.

You check part of a brief of "idea thinkerer v2" as the other family (RECIPE 7.1, 20.3). The planner was Claude. Folder: `C:\Projects\idea-thinkerer-v2`, branch `v2`.

**What step 45 does, in one line:** an AI run writes the next piece of an app in Ubuntu's sandbox; then the program runs the app's tests, and either keeps the work as one commit or puts everything back as it was.

**Read:** `v2\steps\G6b-brief.md`; then `v2\thinkerer\flows\putback.py`, `work_runs.py`, `group_checks.py` (`_fix_setup`, `_fix_settle`), `acceptance.py` (`activate`, `reopen`), `engine\phases.py` (`protected`), RECIPE 4.4 and 21.4.

**Only these parts of the brief,** each by playing it through on a made-up folder, with the existing `putback.py`:
1. **Rules 1, 3, 5 and 6: can work be lost?** The PC goes off at each point: after `begin`, after `activate`, in the middle of the run, during the tests, between the commit and the tick. Quota ends the run three times in a row, then the tests fail. What is on disk after each, and is
   something gone that nothing else holds?
2. **Rules 3 and 6: can something be deleted or overwritten that lay there before the run?** For example a file that a person put into the work's code folder, or an ignored one such as `.env`.
3. **Rule 4: what a run may write.** Is there a file it needs in an ordinary step and doesn't get? Is there one it gets that it could spoil by an ordinary mistake?
4. **Rule 5:** what a run writes into `PROGRESS.md` by an ordinary mistake (a heading of its own, a section twice, Windows line ends, the file emptied). Is anything of the program's lost, or anything the user should see?
5. **Rule 8:** can it go round for ever, or leave the step waiting for nobody?

**A finding** is a must when its case happens in ordinary use: what a person would really do, a mistake a run makes by itself, a power cut, Ubuntu not answering. Not a must: an attacker, a run that cheats on purpose, a file edited by hand in a strange way; one line as a nit is enough.
A rule that stops ordinary use is a mistake too (21.5).

**You may change** the brief (`G6b-brief.md`, rules 1 and 3 to 8 of step 45) and `v2\tests\acceptance\test_step45.py`, only for a must or a should, and each change stands in your list with its reason. Then set the new sha256 of the test file in `v2\tests\acceptance\MANIFEST.json` (leave
`"sealed": false`). No other file, no commit. Not your task: style, step 126, other steps, ideas for more features.

**Write at the end of the brief:** `## Checked by <you> (<day>)` with a table (must, should, nit), a line for each finding with its case and what you changed, what you tried and found right, "Not verified", and then `## Questions for the user`: only what is the user's to decide, or "none".

**Rules:** never open `C:\Projects\_claude\ideas`, `projects`, `state`, `logs` or `projects.toml`, any `.mat` or `.gcf` file, or the real `.claude` folder. Made-up folders in a temp folder only. Tests: `python v2/tests/run_all.py 4 test_acceptance_manifest test_group_checks`.
