# The prompt of G6's fix check, part A

Written by the conductor on 2026-12-27. The group check of part A found 8 musts, three of them about safety, so the other family reads the answers and the fix once (RECIPE 7.3, 7.4). Part B's group check
comes after v2 has built its first app.

You read the fix of the first half of group G6 of "idea thinkerer v2" as the other family. The fixer and the conductor were the same Claude, so nobody has read this fix yet but its writer.
Folder: `C:\Projects\idea-thinkerer-v2`, branch `v2`. The fix is one commit: `git show 52b1870`.

**Read first:** `v2\RECIPE.md` sections 7, 21.4 and 21.5; the findings in `v2\steps\G6-check-A.md` with "Claude's answers" at its end; then the diff; then the code around it where you need it.

**What to do**
1. **For each of the 8 musts: accept, or insist.** Play your own case again on a made-up folder, and one case beside it that the fix may have missed. For M3, for example: the power goes off while the copy of the old
   state is being written, or after the commit and before the copy is deleted. Insist only on a must, with the case that still goes wrong. For the shoulds one line is enough: accept, or a note.
2. **Three answers do something else than you asked. Are the reasons right?**
   - M1: the data is refused before anything is copied, and `.trial\code` is not looked through.
   - M6: a run whose gates couldn't judge is put back (its work is lost, but it costs no try), and the gates are asked first the next time.
   - S4: a missing program of Ubuntu is "broken", one that the app's own `.venv` lacks is "failed".
3. **What the fix itself broke.** Look hardest at `flows\putback.py`: it deletes and overwrites files in a work's code folder. Can it take away something that was there before the run? Then `store\check_text.py`: it was moved out of
   `group_checks.py`; does it still read `v2\steps\G5-check-A.md`, `G5-check-B.md` and `G6-check-A.md` as before?
4. **One ordinary app through it (21.5):** a small Python app with a `.venv` made in Ubuntu, whose fix fails its tests once and passes the second time. Does anything stop it that shouldn't?
5. **New findings in the fix's own code only,** as must, should or nit, each with file, line and its case.

**What a must is (21.4):** its case can happen in ordinary use: what the user would really do, a mistake a run makes by itself, a power cut, Ubuntu not answering. A case that needs an attacker, a run that cheats on purpose or a
file edited by hand in a strange way is a nit, in one line. A guard that stops ordinary use is a must or a should like any other mistake.

There is one round only. Don't look for more in code that the fix didn't touch, don't restyle, and no points for guesses: what you couldn't show goes under "Not verified".

**Rules:** change no code, test, brief or log. Write only your own file, `v2\steps\G6-fix-check-A.md`. No commit. Never open `C:\Projects\_claude\ideas`, `projects`, `state`, `logs` or `projects.toml`, any `.mat` or `.gcf` file, or the real
`.claude` folder. Don't run `v2\checks\real_check.py`. Made-up apps in temp folders only. Tests: `python v2/tests/run_all.py 12` (under two minutes), or a part of them: `python v2/tests/run_all.py 4 test_group_checks test_gates`.
Claude may be building the next step in the same folder while you read: judge the commit, not what changes beside it.

**Your file has:** what you read; `| M1 | accept |` or `| M1 | insist |` for each must, with why; the three answers of point 2; new findings; "Not verified"; and at the end `## Questions for the user` with only what is the user's to decide, or
"none".
