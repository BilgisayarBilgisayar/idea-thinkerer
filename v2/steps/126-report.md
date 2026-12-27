# Step 126 report

## Built
- When every step of an app is ticked and nothing else is due, the program writes `REPORT.md` in the app's work folder. What nobody checked comes first. It uses no run and no tokens.
- The build then waits for the user: try the app. `report.tried` marks it done, keeps what the user said as their message, and can be taken back. No page has a button for it yet.
- New module `flows\report.py` (139 lines); small changes in `flows\build.py`, `flows\registry.py` and `flows\gates.py`. Program added: 159 lines (limit 190).
- New tests in `tests\test_report.py`. Older tests changed: the lists of parts in `test_acceptance_of_apps.py`, `test_briefs.py` and `test_steps.py`, the list of modules in `test_registry.py`, the list of waiting stages in `test_build.py`. The list in `test_group_checks.py` needed no change.

## Calls I made
- One line in `flows\gates.py`, outside the modules the brief names: keys and secrets now stand first in what the privacy check found. The brief says it does this already. It didn't, and the list is cut after 30 lines, so a key could have been missing from the report.
- A check that is still to be done, or was given up, is named once, not a second time as "nobody has checked the code".
- When the user says nothing while marking the app as tried, no message is made up.
- The internal number of a run is cut from what a check left out.
- What the checks noted is shown in their own words, without the check's name in front.

## Doubts
- safety: what the privacy check found is taken from the last step that was built. A fix made after that (a check that was still owed) is not looked at again for the report, so a key or an address it adds is not listed.
- The command under "How to open it" is the plan's, which the program runs in Ubuntu. On Windows it may need changing (`python3` is often `python`), and a person who doesn't program won't know that.
- What the user says while marking the app as tried is an ordinary message, so the app answers it like any other, which costs a run.
- A few of the checks' own sentences name a file of the program, such as `PLAN.md`.
- If a command in Ubuntu wrote its own `REPORT.md` into the work folder, the program would not write one, and the list of what nobody checked would be missing.

## Caught before green
- Two of my own tests were set up wrong: a list of acceptance tests without its run command, and a second app nobody had said yes to.
- Reading a sample report: the line on how to open the app read badly, and was changed.

## Not tested
- A real app: that the command in the report opens it, and that the notification arrives on Windows.
- The commit of the report into the history of `projects`: the test folders have no history there.
- The app's answer to the message kept when it is marked as tried.

## Ideas this opened
- The app's page could show the report with a "I tried it" button beside it.

## Left undone
- none

## Tools
- `reading.py map` and `show` for most reads. `show` with a path written with forward slashes printed "not found" and then every function of that name in the repository.
- Parts of `registry.py`, `journal.py`, `group_checks.py` and `acceptance.py` read by line numbers; `flows\build.py` (157 lines) and the sealed test opened whole.
- One shell command of mine waited for input, was stopped, and left an empty file `builder126_edit.py` in the scratchpad, one folder above mine.
