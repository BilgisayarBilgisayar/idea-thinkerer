# Step 41 report

## Built
- `flows\form.py`: the forms, the build environment (v1's `buildenv.py`), the pick, state and end of a form run (v1's `lab.py`), and `emulator_for`.
- `engine\emulator.py`: v1's `emulator.py` with `bash=` and `Started`.
- `phases.CantStart`, `RunSpec.emulator` and `RunSetup.emulator`; `Hooks.around` in `engine\trigger.py`; `engine\bases.py` (no emulator for a base, a ping that can't be set up is skipped); `registry.hooks` gives `around=[form.emulator_for]`; `form` in `NOT_FLOWS`.
- Tests: `test_form.py`, `test_emulator.py`, two cases in `test_bases.py`; the lists in `test_phases.py` and `test_registry.py`.
- Size: `form.py` is 363 lines for the brief's "about 290" (some 170 are the scripts, word for word), so the step's program is over 400; all of it is built.

## Calls I made
- `journal_gate.py` got the line `flows.form.settle` in `UNDER_THE_LOCK`: the brief's rules agree it for this step, though gate files are otherwise not the builder's.
- `emulator_for` takes `bash=` beside the brief's signature, so a test can fake Ubuntu.
- Keep-warm pings go through `Hooks.around` too (rule 3 says each run, and has `warm_base` catch `CantStart`).
- `prepare` makes a failed write a `CantStart` too, not only an `UnsafePath`.
- `choose` also refuses a work without `item.json`, so it never makes a folder; its two sentences are `form.GONE` and `form.PLANNED`. A `form.json` that isn't a JSON object is set aside.
- No v2 copy of the Ubuntu setup scripts: the brief names no module for them. Z25's test holds the profile's path against v1's `runner\tools\setup_builds.sh`, and the emulator's "isn't installed" sentence still names that file.

## Doubts
- v1's stop script sends `adb emu kill` without naming a device. If the user had an emulator of their own running in Ubuntu and ours never started, it would likely be the one stopped; the brief says only AVD `thinkerer` is. Not tried. Ported as it is (v1's test pins the line).

## Caught before green
- Reading the diff (no test): a `CantStart` raised by an `around` factory, not on entering, would have been noted as "setup". Fixed.
- Otherwise none: the new tests and the acceptance file passed on their first run; the first whole suite failed only on this report's stub.

## Not tested
- Anything in real Ubuntu: the emulator's boot and stop, `env.sh` in the sandbox, the adb forwarder, a build reaching the build sites (R2's list).
- The `_around` in a whole pass's keep-warm ping: `warm_base`'s catching is tested, the wrapper itself only around a task's runs.

## Ideas this opened
- `emulator.start` and `stop` say why the PC can't run an Android app, without any run: a line on Settings would cost about 20 lines, with the settings page.

## Left undone
- `form.rule`, `env_script`/`prepare`, `network`, `git_excludes` and `settle` have no caller yet (steps 42 and 45).
- B070's sentence on the page comes with the page.
- `runner\tools\setup_builds.sh` and `setup_ubuntu.sh` must move to v2 before v1's `runner\` is ever removed.

## Tools
- `python -m unittest`, `v2\tests\run_all.py 12` (mypy inside it), Git Bash for the B007 test.
