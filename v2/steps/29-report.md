# Step 29 report: Hooks

## Built
- `v2\hooks\gate.py`: v1's `runner\hooks\gate.py`, byte for byte (checked with `diff`).
- `v2\hooks\agy_gate.py`: v1's `agy_gate.py`, byte for byte apart from `HOOK_NAME = "idea-thinkerer-v2-gate"` (call 3) and the
  one line of its docstring that names the hook. `installed` is v1's code: it looks for `agy_gate.py` in the entry under
  `HOOK_NAME`, and `install` writes the path of the file it runs from, so v2's entry points at `v2\hooks\agy_gate.py`; the entry is
  the same one `agy.hook_entry` writes (a test compares them). Both gates stay standard library only.
- `v2\hooks\heartbeat.py` (new, about 50 lines): `python heartbeat.py [--data <root>]`. Does nothing when `IDLE_RUNNER` is set.
  Finds the data root with `thinkerer.context.data_root(--data, environment, CODE)` (`CODE` is `v2\`, taken from the hook's own
  place; `v2\` is put on `sys.path`) and writes `<data>\state\heartbeat` with `files.write_text`, the time as v1 writes it
  (`f"{time.time():.0f}\n"`, atomic through `store.files`). Any error ends silently with exit 0; a root that can't be a data root
  (the code folder, a v1 folder, none) writes nothing.
- `v2\hooks\statusline.py` (new, about 55 lines): the same root lookup, then `usage.status_line(text, <data>\state, time.time(),
  os.environ)` (step 14: throttle, `IDLE_RUNNER`, the usage lock, never raises). Prints the line as UTF-8 bytes (the line holds
  a middle dot, which some Windows code pages can't print). A bad data root prints nothing.
- `phases.AUDIT_SHELL_ALLOW` (A019): v1's `audits.SHELL_ALLOW`, same seven patterns (compared with v1's list: equal).
- `activity.HEARTBEAT_LAG = 600` and `activity.heartbeat_problem(ctx, roots=None)` (Z18): v1's sentence word for word, when the
  newest session transcript is more than the lag newer than the heartbeat or there is a session and no usable heartbeat.
  The two times it names are formatted as v1's `local` does (`-` for none).
- STATUS.md (Z18): `status.problems(..., heartbeat=None)` lists the sentence after Ubuntu's problem and before the missing
  `claude.exe`; `trigger.World.heartbeat_problem` (default `activity.heartbeat_problem`) gives it to `trigger.write_status`.
- Tests (written first; each docstring names its FEATURES lines first):
  - `v2\tests\test_hooks.py` (new, 44 tests): v1's gate cases on `v2\hooks\` (`test_gate_usage: GateTests`, `test_audits:
    ShellValidatorTests`, `test_wsl: GateTests`, `test_lab: ProtectedTests`, all of `test_agy_gate`), the gate and agy's gate
    run as processes, `agy.norm`/`agy.matches` against `gate.norm`/`gate.matches` on more path cases, and the heartbeat and the
    status line run as processes with `--data`, `--data=`, `THINKERER_DATA`, `IDLE_RUNNER`, bad roots and broken input (the
    data root is the only thing written, and nothing is written when it can't be a data root).
  - `v2\tests\test_activity.py`: class `Broken` (Z18: the lag exactly, no heartbeat, a broken heartbeat file, no session, v2's own
    run folders are not sessions). `v2\tests\test_status.py`: the sentence's place among the problems. `v2\tests\test_trigger_run.py`:
    STATUS.md lists it and a check that raises is logged. `v2\tests\test_trigger.py`: its `world()` helper gives `heartbeat_problem`
    a fake, so a test pass never looks in the real `~\.claude`.
- Nothing installs anything: no hook goes into `~\.claude\settings.json` or `~\.gemini\config\hooks.json` (tests use temporary files).

## v1 code reused and why
- `gate.py` and `agy_gate.py`: small, tested, and they must stay standalone (`gate.py` runs under Ubuntu's `python3` from `/mnt/c/...`).
  `AUDIT_SHELL_ALLOW` is v1's list; the heartbeat's file format, the status line's text and the Z18 sentence are v1's.
  `heartbeat.py` and `statusline.py` are rewritten: v1's find their root from `parents[2]` and import v1's modules.

## Calls the brief didn't settle
- **An unreadable `--data` value** (`--data` with nothing after it) counts as no argument, so the environment and `local.toml` are tried.
- **The two small hooks each hold a copy of the `--data` reader** (7 lines) rather than share a module, so each stays one file
  that `settings.json` can point at.
- **`World.heartbeat_problem`** is new (a parameter with a working default, as the brief's layers ask), so a pass never looks in the
  home folder in tests; `trigger.write_status` logs a check that raises and goes on.
- **The heartbeat problem with no heartbeat but a session** is a problem (v1's: `beat is None`); a heartbeat file that is broken
  reads as none (`activity.read_heartbeat`, step 19).
- **The status line writes UTF-8 bytes** to `sys.stdout.buffer`, not text through the console's code page.

## Not done
- Nothing installs the hooks (the brief: at the switch).

## An acceptance test that is wrong (RECIPE 6.3): `acceptance.test_step29.Files.test_the_hooks_are_v2s_own_and_standalone`
This one test fails, and it cannot pass honestly. It asserts both
- `load("agy_gate").HOOK_NAME == agy.HOOK_NAME`, where `agy.HOOK_NAME == "idea-thinkerer-v2-gate"` (step 25's acceptance test pins
  that literal), and the brief says agy_gate.HOOK_NAME is exactly that string; and
- `assertNotIn("thinkerer", <the source of agy_gate.py>)`.

The first needs the text `thinkerer` in `agy_gate.py` (as a literal, or as a name made by joining pieces, which would only dodge the
check); the second forbids it. The test's aim is that the gates import nothing of the `thinkerer` package, which holds (neither gate
imports it; `agy_gate` imports only `gate`, and a test in `test_hooks.py` could check that by import statements instead of text). I
did not work around it. The fix is one of: check import lines instead of the word, or drop `"thinkerer"` as the forbidden word.
(v1's docstring also says "the idea thinkerer's Gemini"; that line is kept as v1's, it is not what makes the test unsatisfiable.)
The other seven acceptance tests of the step pass.

## Disagreements with SPEC.md
- None found.

## Tools
- Python 3.13.15, mypy 2.5.0, git; nothing installed.
