# Brief for group G6: from the approved idea to a checked brief (steps 41–44, 113–118, 123 and 125)

**Written 2026-12-26. No step starts before Gemini has checked the whole brief and its acceptance tests (RECIPE 4.2e).**

Written for the builder of each step (Claude Sonnet; Opus on a retry) and for Gemini, who checks this brief and its acceptance tests before any
step starts. It follows **build recipe version 1.6** (`v2\RECIPE.md`), `v2\PLAN.md` G6 and `v2\SPEC.md` sections 2, 3.2, 3.5, 5.3–5.5, 5.8, 5.11, 7 and 13. Where this
brief and SPEC.md disagree, SPEC.md wins and the step's report says so; what the brief settles where SPEC leaves it open is in "Calls made in this
brief" at the end.

**What G6 makes:** everything between "approved" and the first line of an app's code: what it becomes and how it is built, the program's own gates, the
plan, the guide book, the briefs with their acceptance tests, and the checks of all of these by the other family. No step of an app is built yet: that is G6b.
About 64% of a 5-hour window.

The steps are built in this order, all at **high** effort. "With" and "without" are the halves of trial X3 (`PROCESS.md`):

| Step | What | Module | X3 |
|---|---|---|---|
| 41 | What it becomes, and the emulator | `flows\form.py`, `engine\emulator.py` | without |
| 113 | The gates of an app: its tests and checks | `store\plans.py`, `flows\gates.py` | without |
| 123 | It starts, and what it reaches | `flows\starts.py` | with |
| 114 | No covered file beside a terminal | `flows\stash.py` | without |
| 125 | The flow of a build | `flows\work_runs.py`, `flows\build.py` | without |
| 42 | Form and plan | `flows\plan.py` | with |
| 115 | Who checks, and the plan check | `flows\checks.py` | without |
| 43 | The guide book | `flows\guide.py` | with |
| 116 | What the guide book asks | `flows\guide.py` | with |
| 44 | Briefs | `flows\briefs.py` | without |
| 117 | Acceptance tests | `flows\acceptance.py` | with |
| 118 | The group check and its fix | `flows\group_checks.py` | with |

## Rules for every step of G6

The "Rules for every step" of `G1-brief.md` to `G5-brief.md` hold unchanged. In addition:

- **What a step builds is for apps that v2 builds, not for v2.** "The gates", "a step", "the brief" and "an acceptance test" mean those of an app in
  `projects\<app>\work\<id>\`. Your own gates are `v2\tests\run_all.py` as always.
- **In a step marked "with":** find your way with `python v2\checks\reading.py map <files>` (every function with its lines) and
  `python v2\checks\reading.py show <file> <name> [<name> ...]` (only those functions). Under "Read" the step names the functions. Open a whole file only when it is new or under
  150 lines, and say in the report which others you had to open and why. In a step marked "without", work as in G5.
- **Two gates are new** (RECIPE 21.3). A write to a file the journal follows (`ideas\`, `projects\<app>\`, `projects.toml`) outside `journal.action` or `ctx.lock("journal")` fails
  the test it happens in (`tests\journal_gate.py`). Everything a flow shows says `private=` (`tests\test_gates_of_g6.py`). An exception isn't yours to add: stop and say why.
- **A settle that writes into `projects\`** takes `with ctx.lock("journal", timeout=journal.LOCK_TIMEOUT)` first and the work's lock (`work_store.lock_key`) inside it, never the
  other way round. When it can't have it, it returns `Settled(False, registry.BUSY)`. Locks aren't re-entrant, so what a settle calls takes none itself: `work_runs.written`, `checks.checked`,
  `checks.take_questions`, `form.settle` and `guide.agreed` change files under `projects\` and their docstrings say "the caller holds the journal's lock and the work's". These five get a line in the gate's
  `UNDER_THE_LOCK` in the step that makes them; those lines are agreed with this brief. Functions that write a work's own files outside a settle (`briefs.family`, `briefs`'s block copy, `acceptance.seal`, `acceptance.activate`, `acceptance.reopen`)
  take `ctx.lock("journal")` themselves. What lies in `app\`, `repo\`, `.build-env\`, `.build-cache\`, `.trial\`, `.check\` and `.tries\` of a work needs no lock: no action names it, and the gate leaves it out.
- **A part only reads.** The page and `STATUS.md` ask the parts too, so a part never writes, deletes or starts anything: that is for a phase's setup and settle, or for the upkeep.
- **What a settle compares with** (a file's text before the run) is put into `task.data` by the phase's setup, as `proposal` does; the settle gets the same `Task`. Nothing new in `state\`.
- **Which phase is a check:** only `plan_check`, `brief_check`, `group_check` and `fix_check` set `Phase.checks` ("plan", "brief", "group", "group"); the runs that write a plan or a brief don't.
- **A safety claim is tried out or quoted** (RECIPE 20.4). Where this brief says "tried", it was, on made-up files in this PC's Ubuntu on 2026-12-26, and the sentence says what came out.
  In your report, do the same for yours, or write "not known: take the safer reading".
- **Nothing starts Ubuntu, a sandbox or the emulator in a test.** Every function that would takes `bash=wsl.bash`, and the tests give a fake that keeps the script and answers with
  text. What only the real thing can show is in "Not tested" of the report and in the list for the real check R2 at the end of this brief.
- **Modules that are no flow** get a line in `registry.NOT_FLOWS` and their name in `test_the_folder` (`test_registry.py`): `form`, `gates`, `starts`, `stash`, `work_runs`, `checks`,
  `plan`, `guide`, `briefs`, `acceptance`, `group_checks`. The one flow of a build is `build`.
- **Text that leaves for a prompt or a notification** is asked of `learn.strict_said(ctx)`, as in G5.
- **A step expected to go over 400 lines of program is too big:** if yours does, stop at the first whole part that is green, and say what is left.
- **All twelve acceptance test files pass together** on a throwaway version (RECIPE 20.5), and every test in them fails on empty modules.
- **Older tests that change with this group,** and no others: the field list in `test_phases.py` (step 41: `RunSpec.emulator`), its list of protected files (step 117), two tests of `test_queue.py` (step 115), `test_the_folder`.

### How the pieces fit

`flows\build.py` holds `FLOW`, the one flow of a build. For each work it asks `PARTS`, in order, what comes next; each part answers with a `Task` (a run is due), a `Wait` (someone has
to do something first) or None (nothing of mine is left, ask the next). A step of this group adds its part to that list, at the place the list below gives it, and
registers its phases in `phases.REGISTRY` when its module is imported:

```
form (42) · plan (42) · plan check (115) · questions (115) · guide (43) · group check, fix, fix check of the group before (118)
· owed checks (118) · brief (44) · trial (117) · brief check (115) · seal (117) · [steps: G6b]
```

`PARTS` is written out in `build.py`, in this order: `build.py` imports the modules of the parts, and they import `work_runs`, never `build`. So the order can be read in one place and doesn't depend on who
imported what. The same for the gates: `gates.run_all` has its list written out, with `starts` and `acceptance` imported inside the function.

| Phase | Model and effort of | Who (the queue's job) | Cost key | May write; at the wrap-up the same |
|---|---|---|---|---|
| form, plan, guide | its own name | its own name | its own name | `FORM.md`; `PROGRESS.md`, `PLAN.md`, `MAP.md`; `GUIDE.md` |
| brief | brief (the group's effort first) | brief | `work_store.brief_cost` | its brief, `PROGRESS.md`, `MAP.md`, `steps\acceptance\*` |
| trial | trial | the `step` job's fast model (`kind="steps"`, without pinning `family`) | trial | `.trial\code\**` |
| plan_check, brief_check | check | the other family from the writer | check | the file it checks (and the tests) |
| group_check, fix_check | check | the other family from the group's | group_check, fix_check | the check's file |
| group_fix, safety_fix | check | the group's family | group_fix | the code folder, the check's file |
| settle_calls | plan | Claude | fix_check | the check's file |

```python
# flows\work_runs.py (step 125)
@dataclass(frozen=True)
class Wait:
    stage: str                          # a stage of build.FLOW: "form_unchosen", "guide_unapproved", "asks", "building", ...
    values: Mapping[str, str] = field(default_factory=dict)     # what its question and link need
    since: float = 0.0
Part = Callable[[Context, Config, Work], Task | Wait | None]
```

What a part needs to know between passes is in the work's `item.json` (`work_store.update_item`), never in a module's memory. The keys this group adds:

| Key | What | Step |
|---|---|---|
| `written_by`: `{"plan": "claude", "brief-03": "gemini"}` | who wrote a plan or a brief (v1's) | 125 |
| `checks`: `{"plan": {at, by, run}}` | who checked it; `by` is a player, `"skipped"` or `"owed"` | 115 |
| `owed`: `[{key, at, why}]` | checks to make as soon as their family can (RECIPE 7.5) | 115, 118 |
| `unchecked`: `[{key, why}]` | checks that never ran: named at the top of the report | 115, 118 |
| `questions`: `[{id, check, kind, text, advice, at, answer, answered}]` | a check's questions for the user (E87) | 115 |
| `gaps`: `[{where, what, at}]` | a check without its questions section, a report without a section | 115 |
| `problems`: `{"plan": [...], "brief-03": [...]}` | what a program found wrong, for the prompt of the next try; gone when it finds nothing | 42, 44 |
| `family`: `{"03": "claude"}` | who builds the group that starts at step 03 (E40) | 44 |
| `recipe`: `{"03": "1.6"}` | the recipe version its brief follows (E56) | 44 |

A value of the wrong shape counts as missing, in every one of them (RECIPE 8.1): `work_runs.table(item, key)` and `work_runs.rows(item, key)` give a dict and a list of dicts, whatever the file holds.

**New settings.** Each goes into `config.default.toml` with a comment and into `config.LIMITS` in the step that is named here, a cost also into `store\runs.py` `COST_KEYS`; nothing else is added.

| Setting | Default | What | Step |
|---|---|---|---|
| `[runs] gate_minutes` | 10 | the longest one gate of an app may take, 1 to 30 | 113 |
| `[privacy] names` | `[]` | more words the privacy gate looks for, beside this PC's own (`texts`) | 113 |
| `[costs] trial` | 4 | the throwaway version of a group (a guess, to measure) | 116 |
| `[models] trial`, `[effort] trial` | `"sonnet"`, `"medium"` | who writes the throwaway version | 117 |
| `[costs] group_check`, `group_fix`, `fix_check` | 3, 6, 2 | (guesses, to measure) | 118 |

---
## Step 41: What it becomes, and the emulator (about 6%)

Pins: **B001–B010, B041, B070, F013, R002–R005, S003, S031, Z25, Z26**. Modules: `v2\thinkerer\flows\form.py` (about 290 lines), `v2\thinkerer\engine\emulator.py` (about 120), and small
changes to `engine\phases.py`, `engine\trigger.py`, `engine\bases.py`. Read: v1 `runner\buildenv.py` and `runner\emulator.py` whole (this step is mostly their port), `runner\lab.py` 600–646, `runner\tools\setup_builds.sh`; v2
`engine\wsl.py`, `flows\rules.py` (`network`, `BUILD_HOSTS`, `commands_rule`), `flows\approval.py` (`_work`, `becomes`), `engine\trigger.py` (`_execute`, `Hooks`), `engine\bases.py` (`step_base`).

```python
# engine\emulator.py
def start_script(minutes: float) -> str
def stop_script() -> str
@dataclass(frozen=True)
class Started: ok: bool; why: str = ""; created: bool = False
def start(cfg, minutes: float, *, bash=wsl.bash) -> Started
def stop(cfg, *, bash=wsl.bash) -> bool
@contextmanager
def running(cfg, wanted: bool, minutes: float, *, bash=wsl.bash) -> Iterator[Started | None]

# flows\form.py
FORMS: Mapping[str, str]                 # v1's {"page": "A page on this PC", "windows": ..., "android": ...}, in this order
HOSTS: Mapping[str, Sequence[str]]       # {"android": ..., "windows": ...}: parts of rules.BUILD_HOSTS (rule 2)
CACHE = ".build-cache"
def chosen(folder: Path) -> list[str]                            # B001: form.json's, ["page"] when it says nothing usable
def pick(text: str) -> list[str]                                 # F013: FORM.md's "Pick:"
def state(folder: Path, item: Mapping[str, Any]) -> str          # B040: "", "missing", "unchosen" or "ok"
def choose(ctx, app: str, work: str, forms: Sequence[str]) -> list[str]       # B041, B070: the user's pick, through the journal
def text(forms: Sequence[str]) -> str                            # "A page on this PC, An Android app (.apk)"
def builds(forms) -> list[str]                                   # B002: android, then windows
def network(eff: Effective, forms) -> dict[str, Any]             # R002–R005
def git_excludes(forms) -> list[str]
def env_script(folder: Path, code: Path, forms) -> str           # B004, B006, B007
def prepare(folder: Path, code: Path, forms) -> str              # B003, B004: writes .build-env\, gives env.sh's Ubuntu path or ""
def rule(forms, internet: str, workdir: str) -> str              # B008: what commands_rule gets as `build`
def settle(folder: Path, before: str | None, ok: bool) -> bool   # S031: the end of a form run (rule 7)
@contextmanager
def emulator_for(ctx, spec: RunSpec) -> Iterator[object]          # one of `Hooks.around` (rule 3)

# engine\phases.py
class CantStart(Exception): ...          # what a run needs around it couldn't be set up; never a try (E48)
RunSetup.emulator: bool = False          # and RunSpec.emulator, last in both; build_spec carries it over
# engine\trigger.py
Hooks.around: Sequence[Callable[[Context, RunSpec], AbstractContextManager[object]]] = ()
```

1. **The port is word for word** where v1's cases pin it (`test_buildenv.py`): the env script, the `adb` wrapper, `emulator-ready`, the forwarder, the build rule. The texts say `runner\buildenv.py` in their comments:
   now `v2\thinkerer\flows\form.py`. Files that bash reads end their lines with LF whatever Windows does.
2. **The hosts come from `rules.BUILD_HOSTS`,** none are named here: `HOSTS["android"]` is its first six and `HOSTS["windows"]` its last three, by name, and a test holds that both together are the whole list. A host that isn't there
   would be refused by `reads.guard` (`rules.beyond`). They come with "packages" only (R003); `localhost` only for Android and under every rule (R004); "open" and "none" stay what they are (R005).
3. **Something set up around a run** (`Hooks.around`). `_execute` enters each of them, in order, right before `world.claude_run` or `world.agy_run`, around **each** run (a shared start's too), and leaves them in the other order, also
   when the run raises. One that raises `CantStart` while entering — or `CantStart` raised by `make_spec()` (phase `setup`, e.g. step 125's `NotNow`) — means the run doesn't start: any already-entered `around` contexts are left again, the reason is logged and shown as `environment_wait` does it, with `one_task=True`, and no try counts.
   The problem is noted as the check "around" (or "setup" from `make_spec()`), and that is cleared by the next run that starts. In a shared start's run it ends the task the same way; in a keep-warm ping (`bases.warm_base`) `CantStart` is caught, logged and returns `None` so other works' pings still run.
   What leaving raises is logged and never changes the run's result. `registry.hooks` gives `around=[form.emulator_for]`, whose context starts the emulator only when `spec.emulator` is true. `bases.step_base` and `warm_base` set it to false for their runs.
4. **An emulator that doesn't start stops the run** (`CantStart("the Android emulator didn't start: <why>")`; RECIPE 4.4 changes v1 here, which went on without it). It is stopped after every run that wanted it, also one that never started right (S003).
   Its minutes: `[runs] max_run_minutes + wrap_up_grace_minutes + 5`.
5. **The emulator starts as in v1,** with the network it has there. (It could be put in a network of its own, which was tried. The conductor left it out on 2026-12-26, when the user asked why so much goes into rare cases; they had just declined it for v1.)
6. **The pick** (`choose`) keeps the known forms in `FORMS`' order, with `claude_picked` from FORM.md, in `journal.action(ctx, "form", ...)` naming `form.json`; nothing known gives [] and writes nothing. It is refused with `WorkError` once the work has a
   `PLAN.md`: the plan was written for the old one. Its history commit is in `projects`. `approval._work` writes the file for every new app already, so the form run is only for work that came over from v1 without a pick.
7. **S031, settling a form run,** is `form.settle(folder, before: str | None, ok: bool) -> bool`: FORM.md must have changed from `before`, name a pick, and `ok` (the run wasn't cut short); else it is put back as it was, or removed. No file time decides (`test_clocks.py`).

**Silent questions:** *`form.json` broken?* `chosen` gives ["page"] and `state` looks at FORM.md; the file is set aside only by `choose`. *Two passes?* The pass lock. A reply never wants the emulator. *Ubuntu doesn't answer?* `Started(False, "Ubuntu didn't answer: ...")`, never an exception;
a stop that fails is logged, and the emulator ends by itself (`timeout`). *Paths with spaces and quotes?* `shlex.quote`, as v1. *A folder whose name ends in a dot, or a link at `.build-env`?* `files.safe(folder, ".build-env")`; an `UnsafePath` is a `CantStart`. *Whose emulator is stopped?* Only AVD `thinkerer`.
*Packages:* none new. *Keys, stored formats, offline:* n/a.

### Tests of step 41
v1's `test_buildenv.py`, `test_emulator.py` and `lab` form cases, ported; and: the two host lists together are `BUILD_HOSTS`; a spec of an Android step passes `guard` under "packages"; `around` is entered in order, left in reverse, also when the run raises; one that raises `CantStart` starts no run, leaves the others and counts no try;
the base's run has no emulator; a pick after PLAN.md is refused; Take it back restores the pick before.

---
## Step 113: The gates of an app, its tests and checks (about 5%)

Pins: **E60** (its first half; step 123 has the other). Modules: `v2\thinkerer\store\plans.py` (about 90 lines: reading PLAN.md's facts), `v2\thinkerer\flows\gates.py` (about 300), and `store\work.py`: `md_sections` takes no heading from inside a closed code fence ("```"). Read: RECIPE 5 and 6.4; SPEC 5.11 ("The runner is the conductor"); v2 `engine\wsl.py` (`bash`,
`to_linux`), `store\work.py` (`md_sections`, `workdir`, `Work`), `store\history.py` (`output`, `GIT_CFG`), `flows\form.py` (`env_script`, `prepare`), `v2\tests\test_privacy.py` (`scan_text`, `USER_PATH`, `EMAIL`).

**What it is for:** after each step of an app, the program itself runs these (step 45 calls `run_all`), and nothing a model says about its own tests counts. Each gate is run once. The plan's facts are what they run by:

```markdown
## Language
Python: a small tool that reads files.

## Build facts
- Test command: `.venv/bin/python -m pytest -q`
- Checker: `.venv/bin/python -m mypy --strict src`
- Start (page): `.venv/bin/python -m app --port 8123` at http://127.0.0.1:8123/
- Packages: `flask` (the server), `pytest` (its tests)
- Internet: packages
- Reach: its own folder; no network
- Keys: none

## Promises
- P1: It loops a hard part.
- P2: It feels quick to use. (judged by the user)
```

```python
# store\plans.py: pure, reads no file
@dataclass(frozen=True)
class Start: form: str; command: str; at: str = ""          # "page"; what to run; the address, or the file it makes
@dataclass(frozen=True)
class Facts:
    language: str = ""; why: str = ""; test: str = ""; checker: str = ""; checker_why: str = ""      # checker "" with a reason: "none: <why>"
    starts: tuple[Start, ...] = (); start_why: str = ""; packages: tuple[str, ...] = (); internet: str = ""; internet_why: str = ""
    reach: str = ""; permissions: tuple[str, ...] = (); keys: str = ""; use_log: str = ""; use_log_why: str = ""
@dataclass(frozen=True)
class Promise: id: str; text: str; judged: bool = False
def facts(plan: str) -> Facts                                # permissions reads both `- Permissions:` and `permissions:` in `- Reach:` (`none` -> ()); use_log reads `- Use log:` (`none: <why>` -> "", why)
def promises(plan: str) -> list[Promise]

# flows\gates.py
@dataclass(frozen=True)
class Ran: code: int | None; out: str; why: str = ""        # code None: it never ran (`why`): the environment, not the app
@dataclass(frozen=True)
class Counts: passed: int; failed: int; skipped: int
@dataclass(frozen=True)
class Gate: name: str; state: str; why: str = ""; out: str = ""       # state: "passed", "failed", "noted" or "broken"
@dataclass(frozen=True)
class Verdict:
    gates: tuple[Gate, ...]; passed: int | None = None      # tests that passed, for the next step's `before`
    ok: bool        # property: nothing failed or broken
    broken: str     # property: why the environment didn't work, or ""

def box(code: Path, command: str, *, seconds: int, env_file: str = "") -> str               # the bash script: `command` in the sandbox
def run(cfg, code: Path, command: str, *, seconds: int = 600, env_file: str = "", bash=wsl.bash) -> Ran
def counts(out: str) -> Counts | None
def tests(ran: Ran, before: int | None, removed: int = 0) -> tuple[Gate, int | None]
def checker(facts: Facts, ran: Ran | None) -> Gate
def silenced(code: Path, since: str, *, lock_gates: bool = False) -> Gate     # what is skipped or silenced without a reason; lock_gates: refuse changed gate files once a step is done
def names(ctx: Context) -> list[str]                        # what the privacy gate looks for
def privacy(ctx: Context, code: Path, since: str) -> Gate
def run_all(ctx: Context, work: Work, *, before: int | None, removed: int = 0, bash=wsl.bash) -> Verdict
```

1. **The sandbox** (`box`) is Ubuntu's `bwrap`, without Claude Code: `timeout -k 5 <seconds> bwrap --die-with-parent --new-session --unshare-all`, `/usr`, `/etc` and `/opt` read-only, `/bin`, `/lib`, `/lib64` and `/sbin` as links into `/usr`, `--proc /proc --dev /dev --tmpfs /tmp`,
   `HOME=/tmp`, the code folder bound with its own path and as the working folder, and its `.git` read-only over it. With an env script, its folder is bound read-only and the script is sourced first. Nothing else of the PC is in there.
   **Tried:** the internet is unreachable ("Network is unreachable") while a server of its own on 127.0.0.1 answers; the folder beside the bound one, `/home`, `/mnt/c/Users` and `cmd.exe` don't exist in it; what a command leaves running in the background is gone when it ends; and stopping `wsl.exe` ends it all.
   So "left no process behind" (E64) and "reached nothing" need no gate of their own for what runs here.
2. **Running it** (`run`): the script goes through `wsl.bash` on stdin with `timeout=seconds + 30` (so Ubuntu's own `timeout` fires with 124 before `wsl.bash`'s 120 s default); the command stands in it quoted once, as the argument of `bash -c`. Its output is cut in Ubuntu to its last 64 KB (`tail -c`), so a program that prints without end can't fill the PC's memory, and the command's own exit code is
   kept (`PIPESTATUS`) and written on a last line of its own, `<marker> <code>`. The marker is `secrets.token_hex(16)`, made for this one run, so the output can't know it, and the only such text in the script. No marker, a timeout of `wsl.bash` or an `OSError`: `code=None` with the reason. `timeout`'s own 124 is the app's failure ("it didn't end within N s"), not the environment's.
3. **How many tests ran** (`counts`) is read from the last summary in the output, of the runners the plan format names: pytest (`5 passed, 1 skipped, 2 failed`), unittest (`Ran 12 tests` with `OK (skipped=1)` or `FAILED (failures=2, errors=1, skipped=1)`), `node --test` (`# pass`, `# fail`, `# skipped`),
   cargo (`test result: ok. 5 passed; 0 failed; 1 ignored`, all of them added up), `dotnet test` (`Passed: 5, Skipped: 1`, added up), `go test -v` (its `--- PASS`, `--- FAIL`, `--- SKIP` lines at the left edge) and gradle or MATLAB through a line of the app's own, `tests: 12 passed, 0 failed, 1 skipped`.
   An expected failure (`xfailed`) counts as neither. Colour codes are taken out first. No summary: None.
4. **The tests gate fails** when the exit code isn't 0, a test failed, no summary was found ("the output names no number of tests"), no test passed, or fewer passed than `before - removed`. It is broken when the run never started. A skipped test alone doesn't fail it: `silenced` looks for its reason.
5. **The checker:** the plan's command, with an exit code of 0. A plan that says `none: <why>` gives "noted" with its reason (RECIPE 5.1: MATLAB's `checkcode`), never "passed". Exit code 127, or 126, on the checker is broken, not failed: it isn't installed there. The same codes from the tests are a failure of the app.
6. **Nothing is silenced without a reason** (`silenced`), looked for in the lines added since `since` (a commit; `git diff --unified=0 --no-ext-diff --no-textconv <since>`, and the files git doesn't know yet), in files by their ending. A finding names the file and the line:
   - Python: `# type: ignore` without `[code]` and words after it; `# noqa` without a code; `@pytest.mark.skip`, `skipif`, `xfail`, `pytest.skip(`, `@unittest.skip` without a text of at least 5 letters;
   - TypeScript and JavaScript: `@ts-ignore`, `@ts-expect-error`, `@ts-nocheck`, `eslint-disable` without words after it; `test.skip`, `it.skip`, `describe.skip`, `test.only`, `{ skip: true }`;
   - Kotlin, Java, C#: `@Ignore`, `@Disabled`, `[Ignore]`, `Skip = ""` without a text; `@Suppress(...)`, `#pragma warning disable` without a comment on its line or the one above;
   - Rust: `#[ignore]` without `= "..."`, `#[allow(...)]` without a comment; MATLAB: `%#ok` without `<ID>`.
   A changed gate file is one too: `mypy.ini`, `setup.cfg`, `pytest.ini`, `tsconfig*.json`, and a `[tool.mypy]`, `[tool.pytest` or `[tool.ruff` line of `pyproject.toml`, changed since `since`, when the work has a step that is done already.
7. **The privacy gate** (`privacy`) looks through the same added lines, and the names of the files, for: a user folder and an email address (the two expressions of `test_privacy.py`, copied without its lists of allowed addresses and names), each of `names(ctx)` as a whole word in any case, and strings that look like keys: a private key's first line, `AKIA...`, `AIza...`, `ghp_`, `github_pat_`,
   `sk-`, `xoxb-`, a JWT, and `key`, `token`, `secret` or `password` set to a quoted text of 16 or more characters without a space that isn't a placeholder (`example`, `your`, `xxx`, `<`, `$`, `{`, `test`). `names`: the name of the Windows user folder, git's own `user.name` and `user.email` on this PC, and `[privacy] names` of the config, those of 3 letters or more.
   **With no names it fails** ("the privacy scan has no names to look for"; E64). A finding says the file, the line and the kind, **never the text**: it goes into prompts and logs. What the app held before v2 (the baseline of a `repo` work) is not looked at.
8. **All of them** (`run_all`): the env script of the work's forms, then `silenced`, `privacy` (both on Windows, free), the tests, the checker. The acceptance tests come with step 117 and the start with 123: the whole order is `silenced`, `privacy`, tests, checker, acceptance tests, start. The last two get `(ctx, work, facts, run)`, where `run(command) -> Ran` is `gates.run` for this work, and give a `Gate`, a list or None.
   `since` is the work's `baseline` in `item.json` (`approval._make` writes it for every work), so each time all that was added is looked at; for a migrated v1 work with no `baseline`, fall back to `base_commit` or (for a new app) the empty git tree so `silenced` and `privacy` still scan cleanly, and pass `lock_gates=bool(work.progress and any(s.done for s in work.progress.steps))` to `silenced`. What `form.prepare` or the rules raise (`CantStart`, `RulesUnreadable`) makes the verdict broken.
   It stops at the first broken one: the rest would say nothing. A work without PLAN.md, or whose plan has no test command: one failed gate that says so.
   Since this runs code that a model wrote, and its output goes back to a model, step 114 puts `stash.away` around all of it, inside `run_all`: until then nothing calls it.

**Silent questions:** *A binary or huge file?* A NUL in its first 8 KB: only its name is looked at; over 1 MB: the gate fails and names it. *Output that isn't UTF-8?* Decoded with replacement. *Limits:* 600 s for a command, "at most"; `[runs] gate_minutes = 10` in the config, clamped to 1–30.
*A file name with a newline or a quote?* git is asked with `-z`. *A link in the code folder?* It isn't followed by the scans, and a new link is a finding of the privacy gate ("a link"). *Two runs at once?* Each has its own marker and its own sandbox. *Line ends and time?* n/a. *Commands off for this app?* `run_all` runs `silenced` and `privacy`
only, and gives a "noted" gate "this app's rules allow no commands, so its tests weren't run". *Packages:* none.

### Tests of step 113
`counts` for each runner, on real output of theirs (made in Ubuntu or quoted from its documentation with the page), and on a summary printed twice; a drop by one test; a removal the brief names; the marker forged in the output; a command with every kind of quote in it; `box` never holds a path of the PC but the code folder and the env folder;
each silenced line with and without its reason; each kind of key, and the placeholders that aren't one; a finding never holds the matched text; no names fails; a file of the baseline isn't looked at; a broken run stops the rest.

---
## Step 123: It starts, and what it reaches (about 5%; X3: with)

Pins: **none in FEATURES** (E60's second half, pinned with step 113: name E60 first in these docstrings too). Module: `v2\thinkerer\flows\starts.py` (about 250 lines); `gates.run_all` calls `start_gates` last. Read: `flows\gates.py`: `box`, `run`, `Ran`, `Gate`, `run_all`; `store\plans.py`: `Start`, `Facts`;
`flows\form.py`: `chosen`, `rule`; `engine\emulator.py`: `running`, `Started`; `engine\wsl.py`: `bash`, `to_linux`; v1 `runner\buildenv.py`: `EMULATOR_READY`, `rule`.

```python
def page_script(command: str, url: str, seconds: int) -> str             # starts it, waits for an answer, stops it: one command for gates.run
def page(cfg, code: Path, start: Start, *, env_file="", bash=wsl.bash) -> Gate
def windows(cfg, code: Path, start: Start, *, env_file="", bash=wsl.bash) -> Gate
def android(ctx, code: Path, start: Start, permissions: Sequence[str], *, env_file="", bash=wsl.bash) -> list[Gate]      # "it starts", "its permissions"
def permissions_of(dump: str) -> list[str]                               # from `aapt2 dump permissions`
def permission_gate(dump: str, package: str, allowed: Sequence[str]) -> Gate
ASK: str                                                                 # the program that asks a page: `python3 -I ask.py <address> <seconds>`, 0 when it answered, else 1
def start_gates(ctx, work: Work, facts: Facts, run, *, env_file="", bash=wsl.bash) -> list[Gate]
```

In PLAN.md: `- Start (page): <command> at http://127.0.0.1:<port>/`, `- Start (windows): <build command> makes dist/app.exe`, `- Start (android): <build command> makes dist/app.apk`, or `- Start: none: <why>` (a library).

1. **A page:** in the sandbox of step 113, the command runs in the background as a `bash -c` of its own (quoted), and a small Python program of ours asks its address every half second for `seconds` (30) until it answers with a status under 500. Then both end. It fails when the program ends first (with the last lines it printed) or never answers.
   The address must be `http://127.0.0.1:<port>` or `localhost` with a port from 1024 to 65535; any other one fails without running.
2. **A Windows program:** its build command ends with 0, and the file it names is there, was made by this run (it is taken away first), begins with `MZ` and isn't empty. Its tests ran with the tests gate. It is never started: a `.exe` of a build doesn't run on this PC until the user starts it.
3. **An Android app:** after checking `files.safe(code, start.at)`, any old `.apk` there is taken away first. The build runs **in the sandbox**, so without the internet (`gradle --offline` is the plan's to say; a build that needs a download fails, and says so). Then the program itself, outside the sandbox, parses `aapt2 dump badging` (sourcing `/etc/profile.d/idea-thinkerer-builds.sh` and finding `aapt2` on `PATH` or under `$ANDROID_HOME/build-tools/*/aapt2`) for the package and its first activity, starts the emulator, waits for boot (`sys.boot_completed` = `1`, up to 120 s, as `emulator-ready`), installs the finished `.apk` (`adb install -r -t`), starts it (`am start -W -n <package>/<activity>` with `Status: ok`), and after 3 seconds checks its process is still there (`pidof`). The emulator is started for this alone and stopped after it. What comes from the `.apk` (package, activity) must match `[A-Za-z0-9_.$]+` before it stands in a command.
   The app is uninstalled first and after.
4. **Its permissions:** those `aapt2 dump permissions` names must all be in `facts.permissions` (from `- Permissions:` or `permissions:` in `- Reach:`, full names). The two that Android's own tools add by themselves (`<package>.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION`) don't count. One outside the list fails, naming it. An app whose plan names none may ask for none.
5. **The environment isn't the app:** no Ubuntu, no emulator, no `aapt2` is "broken", so step 45 waits instead of failing the step. For a new app (`kind == "app"`), a chosen form the plan gives no start for fails ("the plan says nothing of how <form> starts") and a start for an unchosen form is left out; for an existing project (`kind == "repo"`, no `form.json`), every `Start` the plan declares runs (or `start_why` is noted when `Start: none: <why>`).
6. **While there is nothing to start:** `start_gates` gives nothing until at most one non-`Look:` step is still unticked (every earlier one is ticked, and the last one is either ticked or the one that just went before step 45 ticks it). (Step 45 may ask earlier, once a plan's `Makes` can say when.)

**Silent questions:** *A server that answers 404?* It answers, so it started; 500 and above is a failure. *A redirect to another host?* Not followed. *A port that is taken?* The sandbox has a network of its own, so none is. *A page that never closes its answer?* The first line is enough. *An `.apk` of 2 GB?* Over 300 MB fails. *Two Android works at once?* The pass lock.
*A path in the plan with `..` or a link?* `files.safe(code, ...)`, else it fails. *Time zones, text, packages, keys:* n/a. *Offline:* the sandbox is.

### Tests of step 123
Each kind with a fake `bash` that keeps the scripts: it starts, it ends early, it never answers, an address elsewhere, an old `.exe` left from before, one that isn't an `.exe`; the package name with a `;` in it; a permission outside the list, Android's own one, none at all; the emulator is stopped, also when the install raises; broken and failed told apart.
The page's program is tried for real on Windows with Python against a small server in the test (it is plain Python), in all three endings.

---
## Step 114: No covered file beside a terminal (about 4%)

Pins: **S033**. Module: `v2\thinkerer\flows\stash.py` (about 200 lines), small changes in `flows\needs.py` (`copy_data`), `flows\approval.py` (`_make`), `flows\registry.py` (`hooks`), `engine\status.py`. Read: SPEC 13 ("Runs") and 3.5 (`state\stash\`); `flows\reads.py` (`run_deny`, `_walk`, `guard`, `_owners`), `engine\patterns.py` (`data_patterns`,
`is_data`), `flows\needs.py` (`CopyData`), `flows\approval.py` (`_make`, `_unpack`), `engine\trigger.py` (`Hooks.around`, upkeep), `store\files.py` (`rename`, `safe`).

**The rule** (SPEC 13): a run with commands never has a file in its folders that a deny rule or a never-read list covers. A `Read` rule holds a command back from nothing, and Ubuntu's sandbox hides only the exact spelling of a path while Windows' disk opens every one. So the file is not there while the run goes.

```python
class Tracked(phases.CantStart): ...                            # git tracks a covered file: names the app, and how many
def covered(ctx, app: str, work: str | None, folders: Sequence[Path]) -> list[Path]          # full paths, no link followed
def tracked(folders: Sequence[Path], paths: Sequence[Path]) -> list[Path]
@contextmanager
def away(ctx, name: str, app: str, work: str | None, folders: Sequence[Path]) -> Iterator[list[Path]]
def around(ctx, spec: RunSpec) -> AbstractContextManager[object]     # joins Hooks.around, before the emulator's
def put_back(ctx) -> list[str]                                  # upkeep: what a crash left out goes back; one line each
def left_out(ctx) -> list[Path]                                 # what couldn't go back, for Needs you
def copy_data(ctx) -> Iterable[CopyData]                        # S033, N008
```

1. **What is covered:** every file in `cwd` and `add_dirs` that matches the patterns of `reads.run_deny(ctx, app, work, commands=True, folders=folders)`, read with `patterns.data_patterns(rules, str(folder))` for each folder, `**/.git/**` aside. When a folder is a work folder (`projects\<app>\work\<id>`), scan only its code folders (`app\`, `repo\`, `requests\`, `.trial\code\`) and `attachments\`, never the runner's own metadata (`item.json`, `rules.json`, `PLAN.md`, `PROGRESS.md`, `GUIDE.md`, `MAP.md`, `steps\`, `.guide\`, `.map\`, `.build-env\`), so a user rule like `*.json` or `*.md` never stashes runner files out from under `reads.guard`. A covered folder is taken as one. A link that is covered, or in a folder that is, isn't followed: it refuses the run
   (`CantStart`), as does a folder that can't be listed, or rules that can't be read.
2. **For which runs:** a spec with `Bash` in its tools or `shell` true, on an app (`spec.meta["app"]`), Claude's and Gemini's alike. Any other run: `around` does nothing. `name` is the run's own: the run id isn't known yet, so it is `<epoch>-<4 hex digits>`.
   `gates.run_all` (step 113) does the same for itself, around everything it runs: `away` with the code folder. What it raises (`CantStart`) makes the verdict broken.
3. **Git tracks one:** `git ls-files -z` of each folder that has a `.git`, and of `app\` and `repo\` below. Then no run starts: `CantStart("<app>: git keeps <n> files its rules cover, so no run with commands starts on it")`. `git show` would show them.
   **So that this doesn't happen to every such app,** `approval._make` leaves the covered files of a project that isn't strict out of the code folder before its baseline: the work's repository has a history of its own, so nothing of them is in it. `item.json` gets `left_out: <how many>`. A strict app's repository with data files is refused, as now.
4. **Taking them out:** for each file, first a line in `state\stash\<name>\list.json` (`[{from, to}]`, written whole and synced **before** the first rename), then `files.rename` into `state\stash\<name>\<n>` (a number, so no name can clash). Renaming only: an `OSError` for another disk puts back what was taken and raises `CantStart`. Nothing is ever copied, and nothing deleted.
   While the other lane's run is on the same app (`state\current_run.json` or `current_reply.json`, with a `pid` that isn't this process), nothing is taken out: `CantStart`.
5. **Putting them back,** also when the run raised: from the list, the last first, `files.rename` to where it was; an entry whose stash file `<to>` doesn't exist (crash between writing `list.json` and renaming, or already put back) is skipped. A file that has been made there since stays, and so does the one in the stash. A folder that is gone is made again (never through a link). When all are back, the stash folder goes. What couldn't go back stays on the list with `"kept": "<why>"`.
6. **After a crash:** `put_back` in the upkeep, and before any other run: each `state\stash\*\` whose run is over goes back. `list.json` holds the process (`pid`) and `at` (real `time.time()`, compared against `time.time()`): a stash is left alone only while another process (`pid != os.getpid()`) that is alive (`files.pid_alive`) took it out less than two hours ago. `around` calls it first (never nested inside another `away` in the same process), so a run never starts while files of an earlier one are out. While `left_out` has anything, the flow `needs` shows an `alert`: `"<n> files of <app> are in <folder>, since new ones with their names were made: put back the ones you want."` It names no file.
7. **A strict app with data in its folder** never gets here: `reads.guard` says no first, and that stays. `copy_data` gives it to Needs you (`needs.FLOW`'s `copy_data` calls it, with `stash` imported inside the function, and its `upkeep` calls `put_back` and logs the lines): for each strict app's work that is approved and not done, and its copy, the data files by name (`reads.data_in`, 10 at most). v1 also set the tries to the most: not needed, since a refused run is no try and is asked again
   each pass, so it goes on by itself once the files are gone. `STATUS.md` shows `data_in_copy` too, once: `needs.status_lines` keeps it.
8. **Take it back** of an action while files are out: the journal follows none of these files (they are in code folders or attachments), except `ideas\` and `projects\<app>\attachments\`. Taking one out is no action, and its rename back gives the same bytes, so the hashes the journal compares still match. Taking out and putting back each hold `ctx.lock("journal")`, which is the only lock here.

**Silent questions:** *`list.json` broken?* Nothing is put back by guess: the alert says which folder to look in. *A file open in another program?* `files.rename` tries 5 times; then the others go back and it is a `CantStart`. *Names that differ only in case, `con`, a trailing dot?* The stash uses numbers. *A 2 GB file?* A rename moves nothing. *Two runs at once?* Rule 6, and the pass
lock keeps two passes apart. *What does the run see?* That the file isn't there; `work_runs.values` (step 125) says so in the prompt of a run with commands: `"Files this app's rules keep from you aren't in the folder while you work. That isn't a fault to fix."` *Time:* the injected clock for the name only. *Packages, keys, offline:* n/a.

### Tests of step 114
A covered file is gone inside `around` and back after it, also when the run raises; in every spelling of its name (`NOTE.TXT`, the 8.3 name); after a crash between the list and the first rename, in the middle, and after the last one; a new file with its name; a tracked one; a covered folder; a link; another disk (a fake rename that raises `EXDEV`); a run without commands takes nothing out; `copy-data` skips `state\stash\`;
a project whose never-read file git tracks gets a code folder without it, and its baseline doesn't hold it in any commit; the journal's Take it back works on an attachment that was out in between.

---
## Step 125: The flow of a build (about 5%)

Pins: **B044, B045, Q048, Q049, Q050, Q051**. Modules: `v2\thinkerer\flows\work_runs.py` (about 190 lines), `v2\thinkerer\flows\build.py` (about 170), `flows\registry.py` (`hooks` takes `active` and `titles` from the flow that has them), `engine\queue.py` (`limit_active`), `flows\approval.py` (`_make`). Read: v1 `runner\tasks.py` 238–288 and the last six lines of `execute_tasks` (slots and turns); v2
`store\work.py` (`Work`, `all_work`, `load_work`, `append_note`), `store\ideas.py` (`load_proposals`, `load_decisions`), `store\state.py` (`keep_going`), `engine\queue.py` (`limit_active`, `_sort_key`, `BANDS`), `engine\phases.py` (`RunSetup`, `Settled`), `flows\approval.py` (`code_folder`, `SettingUp`), `flows\reads.py`
(`run_deny`), `flows\registry.py` (`make`, `hooks`), `flows\proposal.py` (its `FLOW`, as the pattern).

**What it is for:** one place says which approved works are being built, whose turn it is and what waits for the user; the steps after this one only add what comes next. With `PARTS` empty no run is planned at all.

```python
# flows\work_runs.py
class NotNow(phases.CantStart): ...                                # a work that can't be built now, in the user's words; no run and no try (step 41, rule 3)
@dataclass(frozen=True)
class Build: work: Work; title: str; priority: int | None; approved: float      # approved: when the user said yes
def builds(ctx) -> list[Build]                                     # Q051's order; the finished ones too
def finished(work: Work) -> bool                                   # State: DONE
def table(item, key) -> dict[str, Any]
def rows(item, key) -> list[dict[str, Any]]
def task(ctx, cfg, build: Build, phase: str, label: str, *, step: int = 0, cost: float | None = None, **data) -> Task
def private(ctx, work: Work) -> bool                               # rule 4: whether its runs stay on Claude
def used_up(ctx, cfg, work: Work, phase: str, step: int = 0) -> bool                # its tries
def last_try(ctx, cfg, task: Task) -> bool                         # in a settle: no more after this one
def now(ctx, task: Task) -> Work                                   # the task's work as it is now; NotNow when it is gone
def setup(ctx, task, *, commands: bool = False, may_write=(), map_ok=False, design=False, read=()) -> RunSetup
def values(ctx, task, work: Work, *, attached: str = "") -> dict[str, str]          # date, slug, workdir, workdir_note, rules, attachments
def written(ctx, work: Work, key: str, player: str) -> None         # who wrote a plan or a brief; its old check goes (v1's record_written)
def settle(ctx, task, result, label: str, take: Callable[[Work], Settled], *, written: Sequence[str] = ()) -> Settled

# flows\build.py
PARTS: list[Part] = []                                             # each step writes its own in, in the order of "How the pieces fit"
class Builds: name = "build"; stages; things; stage; tasks; active; titles
FLOW = Builds()
```

1. **Which works are built, safety:** those of `work_store.all_work` whose proposal, `projects\<app>\proposals\<id>.md`, says `APPROVED`, whose app's `app.json` has no `approving`, that isn't an audit setup (`ideas.SETUP_KIND`), and that `state\approval.json` doesn't name (its approval isn't finished). A run could have written the word: either the newest decision noted for that proposal (`ideas.load_decisions`) is `"APPROVED"`, **or** the app's `timeline.jsonl` holds a user approval entry (`who == "you"`, `kind == "decision"`, `approves == <id>`, written only by `approval._entry` — covering the moment right after clicking Approve before pass upkeep runs `note_decisions`, and `Origin: test` items which `decisions.json` skips) with no newer `decisions.json` entry of another status; `approved` takes that decision's `at` (else `item["created"]`). While `projects.toml` can't be read, no work is built (`apps.projects_problem`).
2. **The order (Q051):** priority from the proposal, the lower number first and none last; then `approved` (the newest approval's time); then the name.
3. **Slots and turns (Q048–Q050, E59)** are the queue's (`limit_active`, `_sort_key`), which exist since G3. This step feeds them: `active(ctx)` maps `"<app>/<work>"` of every work that has begun (it has a `last_run`) and isn't finished to `"building"` or `"waiting"` (its stage waits for the user), and `registry.hooks` passes it on, beside `titles`.
   `limit_active` lets a second work start as soon as fewer than `max_active_items` (2) have begun, also while the first is still building. E59 and RECIPE 14.5 say: while the first **waits**. So a new item also needs fewer than `max(1, max_active - 1)` works that are `"building"`. When the one that waited gets
   its answer, both go on, and `_sort_key` gives them turns; no third starts. All tests of the queue stay as they are.
4. **`tasks`** asks, for each work in order, each of `PARTS` in turn; the first that doesn't say None decides. `work_runs.task` itself builds each `Task` with `band=BANDS["builds"]`, `kind="execute"`, `target=<id>`, `app`, `work`, `last_at`, `keep_going` (`state.keep_going` with the approved and the finished ids) and `privacy`: "strict" when `private` says so (so parts tested directly still carry the right `privacy`).
   **`private`, safety:** the app is strict (`rules.strict_app`), its rules can't be read, or what was approved names a strict app: `PROPOSAL.md`, and the names, notes and sources in the work's own `attachments\` (`approval._attached` on that folder), asked of `learn.strict_said(ctx)`.
   A new app made from such a proposal is strict already (step 36). An app you have stays as you set it, so this work alone stays on Claude, and the other family's checks of it are "skipped" with that reason (`queue.checks_allowed`).
   A part that raises is logged with the work's name, the work shows an `alert` ("<title> can't go on: <kind of error>. The log says more."), and the other works go on.
5. **`used_up`:** a phase that has had its tries (`runs.tries_key("execute", work=, phase=, step=)`, `[runs] max_attempts`) isn't planned again. In a settle this try isn't counted yet: `last_try(ctx, cfg, task)` says whether it was the last one. What follows is the part's to say: most return `Wait("failed_twice", {"what": label})`.
6. **The stages:** `form_unchosen`, `guide_unapproved`, `blocked`, `asks`, `failed_twice` wait for the user; `alert` too; `building`, `queued` (approved, not begun, no slot) and `setting_up` for the app; `done`. Each user-waiting one has its sentence and its link here, with the tab where its button will be: `/app/{app}?tab=work#{work}`. Their extra placeholders (`registry.make` supplies `{app}`, `{title}`, `{work}`): `blocked` uses `{question}`; `asks` uses `{what}`, `{question}`, `{advice}`; `failed_twice` and `alert` use `{what}`; `form_unchosen` and `guide_unapproved` use none. `stage` asks the same parts as `tasks`, once a
   pass for each work: `things` keeps what they said in the `Thing` it yields (as `_Written` does in `proposal.py`), and its `private` is `private(ctx, work)`.
7. **`setup`** is every build run's: `cwd` is the work folder; the code folder comes from `approval.code_folder(ctx, app, work)`, which makes it when it isn't there (its last two writes, `update_item` and the rename in `approval._make`, take the journal's lock now, so that no button waits while git works); `tools` is `["Read", "Glob", "Grep", "Write", "Edit"]` plus `"Bash"` when `commands` is true; with `commands=True`, `shell=True`, `ubuntu=bool(task.data.get("ubuntu"))`, `network=form.network(eff, form.chosen(work.dir))` (for `kind == "app"`, else `rules.network(eff)`), and `env_file=form.prepare(work.dir, code, form.chosen(work.dir))` when `ubuntu`; `add_dirs` is empty but for `read` (folders to read, given by the phase); `deny` is `reads.run_deny(ctx, app, work, commands=commands, folders=[cwd, *add_dirs])`, with the folders really given; `work_dir`, `workdir`,
   `may_write`, `map_ok` and `design` go to `phases.protected`. `SettingUp` and an app with no code to start from become `NotNow`. Its sentence is the `ValueError`'s own; for an app without a copy and a folder it says where its code should be: "<app> has no folder and no copy yet, so there is nothing to build on; put it in a folder first (its About page)". `NotNow` is a `CantStart`: no try.
   **Only the own work's folder,** never the app's whole records: `run_deny` would then need every work's rules, and the strictest would decide (G5's fix check, M5).
8. **`settle`** is every build run's end: under the journal's lock and then the work's, it reads the work again, calls `take(work)`, and when the run was cut short adds v1's note to `PROGRESS.md` (B045: `append_note`, "run <id> was stopped (<why>) during <label>. Check the files before continuing.", including `PROGRESS.md` in the commit), then commits `written` and what `take`
   says it kept in `projects` with the message `"<label>: <title>"`. A work that is gone: `Settled(False, "its work folder is gone")`. No lock: `Settled(False, registry.BUSY)`.

**Silent questions:** *A broken `item.json`?* `load_item` gives None, so the work isn't in `all_work`; the flow shows an `alert` for a work folder with an approved proposal and no readable `item.json`. *A priority that isn't a number?* None. *A time that isn't finite, or in the future?* 0. *Two works with one id in two apps?* Ids are the proposals' names, unique over all apps (step 35); if it still
happens, both get a line in STATUS.md and neither is built, since they would share their tries. *Taken back while a run works on it?* Take it back stops the run first (step 40); `settle` finds no work and writes nothing. *Same time?* The pass lock, one build run at a time. *A clock that went back?* Turns only compare. *Packages, keys, offline:* n/a.

### Tests of step 125
v1's slot and turn cases of `test_lab.py` and `test_tasks.py`, ported; an APPROVED that no decision or timeline approval of the user's stands behind is no build, while a fresh UI or `Origin: test` timeline approval is; an app with `approving`, an audit setup, a strict app whose rules can't be read; the order; the second item starts only while the first waits, a third never, a keep-going one takes the free slot first (never past a full house); `private`: a strict app, a proposal about a normal app that names a strict one, a note on an attached file that does, rules that can't be read; a part that raises stops only its own work;
`setup` refuses (`NotNow`) an app without code; `settle` after a cut run writes the note once, commits only the named files, and writes nothing when the work is gone; `hooks()` has `active` and `titles`.

---
## Step 42: Form and plan (about 6%; X3: with)

Pins: **B033, B034, B040, B042, B043, E37, E44, E81, E88**. Modules: `v2\thinkerer\flows\plan.py` (about 300 lines), `store\plans.py` (its `problems`, about 90 more), the prompts `execute_form.md`, `execute_plan.md`, `plan_format.md`, `rules.md`, and `store\work.py` (`md_sections`). Read: `flows\work_runs.py`: `task`, `setup`, `values`, `settle`, `used_up`, `Wait`; `flows\build.py`: `PARTS`; `flows\form.py`: `state`,
`chosen`, `settle`, `FORMS`; `store\plans.py`: `facts`, `promises`; `store\work.py`: `parse_progress`, `parse_groups`, `md_sections`; `flows\maps.py`: `problems`, `tag_problems`, `part_tag`; v1 `idle_runner.py`: `form_note`, `map_values`, `about_me_text`, `run_execute` (lines 1680–1705: `values`, and 1737–1757: the plan and the form); the three prompts whole.

```python
# flows\plan.py: the parts "form" and "plan", and their phases "form" and "plan"
def form_part(ctx, cfg, work) -> Task | Wait | None
def plan_part(ctx, cfg, work) -> Task | Wait | None
def form_note(ctx, work) -> str                                    # B042: v1's words
def plan_format(ctx, work, *, runs: bool) -> str                   # runs: its steps will have commands (B055)
def problems(ctx, work) -> list[str]                               # what `store\plans.problems` finds in the files as they are
# store\plans.py
class Made: ...                                                    # one step's `Makes` and `Needs`
def steps_of(plan: str) -> dict[int, Made]
def problems(plan: str, progress: Progress, *, forms: Sequence[str], strict: bool, exists: Callable[[str], bool]) -> list[str]
def usual(text: str) -> str                                        # a path or name as it is compared: / for \, no ./, case kept
```

1. **The form** (B033, B034, B040): `form.state` is `""` for an app that is there already, and then this part says None. `missing`: the run "say what it should become". `unchosen`: `Wait("form_unchosen", ...)`. `ok`: None. Approval picks what a new app becomes (E42), so this run is only for a work that came over from v1 without a pick. It gets the user's profile (B043),
   on Claude only when the app is strict; it may write `FORM.md` and nothing else, and `form.settle` ends it.
2. **The plan** is due while there is no `PROGRESS.md` with steps, `PLAN.md` is missing or empty, `problems` in `item.json` has a `plan` list, or `last_run` is an unfinished `plan` run (`phase == "plan"`, `ok` false) with `"plan"` not in `written_by` (so a power cut or wrap-up after writing `PROGRESS.md` first still finishes `PLAN.md`). It may write `PROGRESS.md`, `PLAN.md` and `MAP.md`, never the code. A plan that fails is not thrown away: the files stay, what is wrong is saved in `problems["plan"]` (on a cut-short run too, while returning `Settled(False, ...)` so `try_verdict` counts no try), the settle says `Settled(False, "<n> things are missing in the plan: <first>")`, and the next run's
   prompt gets the list with "Your plan is there. Change only what these name." After `max_attempts`: `failed_twice`, and Needs you shows the list. A run cut short by quota counts as no try and keeps its files, as v1's "write as you go" means it to.
3. **What a plan must have now** (E37, E44, E88), found by `store\plans.problems` (`plan.problems` passes `forms=form.chosen(work.dir)` for `kind == "app"`, and `forms=()` for `kind == "repo"` where any declared `Start` or `Start: none: <why>` is accepted), each one line that names the step or the section:
   - `State: ACTIVE`, at least one step, numbers without a gap or a twin, each step with "(about N%)" of at most 10; a `## Step NN` section for every step and no other;
   - `## Language`: one line, language and reason. `## Build facts`: the test command, the checker (or `none: <why>`), a start for each chosen form (or `none: <why>`), packages, internet, reach, keys (the format of step 113). `Internet: open` on a strict app is a problem, and a host that isn't in the app's rules is named in the guide book (step 116);
   - `## Promises`: ids `P1, P2, ...` without a gap or a twin, each used by the `Promises:` line of at least one step or marked `(judged by the user)`; no step names one that isn't there;
   - `## Brief groups` that cover every step once, in order, 1 to 10 steps each, and never a function step together with a `Look:` step; `Look:` steps last;
   - every step's `Makes:` and `Needs:` (rule 4);
   - the use log (rule 5), and for an Android app its promise "works with the PC off" (step 116 says how it is asked);
   - a map without `maps.problems` and `maps.tag_problems` (these two, and "there already" by the work's `kind`, are asked in `plan.problems`, which has the files; `plans.problems` gets text alone).
4. **`Makes` and `Needs`** (RECIPE 21.2). The plan format gets two lines in each step, in place of "Uses":
   `- **Makes:** ` paths and names later steps rely on, each in backticks; `- **Needs:** ` each in backticks with its step, "`store.py` (01), `P2` (03)", or `none`. A program checks: every need is among the `Makes` or the promises of the step it names, and that step has a lower number. "(there already)" is allowed only in a work on an app that exists (`kind` "repo"), and only for a path
   that is in the code folder (`exists`, through `files.safe`; no link). Text outside backticks isn't checked, and a step whose line has text other than `none` and no backticks is a problem: "Needs names nothing in backticks". `Files:` stays as it is, and a path in backticks there counts as made too,
   so nobody has to write it twice.
5. **The use log is a promise** (E81): one promise whose text begins with "It keeps a log of its own use", with a step that makes it. The plan format says what it is, in words a builder can follow: which screens and buttons (commands and flag names for a command-line tool), when and for how long; that something was typed, never what; no names, contents or paths; at most 1 MB, the oldest half dropped;
   on the user's devices only, and looked at, switched off and deleted by the user in the app. Its line is what `learn.sum_use` reads (step 111): one JSON object, `{"time": <epoch>, "screen": "<slug>", "control": "<slug>"}` and `"typed": true` at most, no other key; a slug is `learn._SLUG`'s form. Build facts name the file, inside the app's folder: `- Use log: use.jsonl`
   (step 56 puts that name in `app.json`'s `use_log` when the app goes home). A library without a user says `- Use log: none: <why>`, and then needs no such promise.
6. **The prompts.** `execute_plan.md`: today's text with `lab\{{slug}}\` changed to "the folder of this approved proposal", v2's names, `{{problems}}` (rule 2) and one sentence of E85: "A claim that safety rests on (data, privacy, security, what can't be undone) is tried out in a few lines or quoted from its source with the page and the day; one you can do neither for is written 'not
   known: take the safer reading'." `plan_format.md`: the new sections, `Makes` and `Needs`, and the checkpoint sentence in both of v1's forms (B055: `runs`, asked of `rules.effective(...).values["commands"]` and `[runs] build_steps`). `execute_form.md` and `rules.md`: only the folder. `values` gives no `rules`, so `render_prompt` fills them in. `{{blocks}}` and `{{problems}}` join `PLACEHOLDERS`.
7. **`## Blocks`** (SPEC 11): a plan that uses a building block names it: `- phone-sync: <why>`. The blocks are the folders of `v2\blocks\` that hold a `prompt.md`; `{{blocks}}` lists each with that file's first line, or is empty when there are none (`phone-sync` is there). A name that isn't one of them is a problem. The guide, the brief and the step prompts of a work whose plan names a block get its
   whole `prompt.md`, through `plan.blocks_text(ctx, work)`.
8. **Who writes it** is recorded when it is done (`work_runs.written(ctx, work, "plan", task.player)`), so step 115 checks it. A plan of the user's own hand isn't checked by anyone: no record.

**Silent questions:** *PLAN.md of 2 MB, or not UTF-8?* Over 512 KB, or unreadable: a problem, nothing is parsed. *CRLF and a BOM?* Taken as v1 does (`_clean`). *A heading inside a code fence?* `md_sections` skips closed fences from step 113 on (it doesn't now); `facts`, `steps_of` and `checks` use it. *A plan with 100 steps?* No limit but the 10% each. *Two passes?* The pass lock. *The user edits PLAN.md by hand while it runs?* The run's file wins, as in v1; the history has both.
*A work from v1 with a plan of the old format?* Nothing is asked of it again: the check runs only on a plan that a run of this phase wrote (`written_by` set by v2, or `problems`), and what the later steps miss in it (no test command) they say themselves. *Text and language:* headings are compared with `casefold`. *Packages, keys, offline:* n/a.

### Tests of step 42
v1's form and plan cases ported; each line of rule 3 missing, one at a time, on one good plan that passes, with the sentence that names it; a need of a later step, of itself, of a step that doesn't exist, of a thing no step makes; "(there already)" in a new app, with `..`, with a path that isn't there, with a link; a promise nobody makes; the second try's prompt holds the list and not the whole format's text twice; after two tries
`failed_twice`; a cut run is no try and keeps its files; a v1 plan is left alone; a strict app's form run is never Gemini's; the prompts say no `lab\`, and each of their placeholders is filled.

---
## Step 115: Who checks, and the plan check (about 5%)

Pins: **E19, E87, E89, G030, G031, G033, G035, G036**, and what stays of the council's: **B029, G019–G022, G037–G040, X044–X046, X063** (changed by D1: there is no separate Gemini review; its place is this check, and its switches are About's). Modules: `v2\thinkerer\flows\checks.py` (about 330 lines), a small change in `engine\queue.py`, the prompt `execute_check.md`. Read: v1 `runner\lab.py`
118–150, `runner\idle_runner.py` 2082–2115 and 3049–3105; v2 `engine\queue.py` from `check_key` on, `engine\phases.py` (`Phase.checks`), `flows\work_runs.py`, `flows\build.py`, `store\work.py` (`answer_question`), `store\journal.py` (`action`), `flows\needs.py`; RECIPE 7, 20.4 and 20.6; SPEC 5.5.

```python
# flows\checks.py
WEIGHT: str                                                        # E89: what a must is, for the prompts of all checks
def checked(ctx, work, key: str, by: str, run: str) -> None
def due(work) -> tuple[str, ...]                                   # G030: "plan", "brief-03"
def tag(text: str) -> str | None                                   # the newest "## Checked by <who> (<day>)" line, for `finished`
def finished(before: str, after: str) -> bool                      # G035: one more such section than before
@dataclass(frozen=True)
class Asked: kind: str; text: str; advice: str
def asked(text: str) -> list[Asked] | None                         # the last "## Questions for the user"; [] for none; None when it isn't there
def take_questions(ctx, work, key: str, text: str, run: str) -> None      # into item.json's `questions` and `gaps`
def open_questions(work) -> list[Mapping[str, Any]]
def answer(ctx, app: str, work: str, id: str, said: str) -> None   # the user's, through the journal
def plan_check_part(ctx, cfg, work) -> Task | Wait | None          # phase "plan_check"
def questions_part(ctx, cfg, work) -> Task | Wait | None
def brief_check_part(ctx, cfg, work) -> Task | Wait | None         # phase "brief_check"; step 44 puts it in PARTS
```

1. **What is checked** (G030, G031, G036): a plan or a brief whose writer is recorded (`work_runs.written`, which drops the old check) and that has no check yet and no row in `unchecked`; the plan only while no step is done, a brief while its first step isn't (plus any reopened `"acceptance-NN"` for an unticked step `NN`, step 117). The plan check comes before the guide book, a brief's before its steps. Who checks is the queue's (`_assign_check`): always the other family (E19). It is kept as `checks[key] = {at, by, run}`, and `checks.checked` removes any matching `key` from `item.json`'s `owed`.
2. **When the other family can't** (RECIPE 7.5, 2.3; this changes the queue):
   - the app's rules keep it out, or its checks are off: `by: "skipped"` with the reason, as now;
   - its **week** is spent: `by: "owed"`, and a row in `owed` (`{key, at, why}`, deduplicated by `key`), which step 118 makes up for. `hold_player_tasks` says so with `task.player = "owe"`, `player_why` "Gemini's week is used up; it is checked as soon as it can" (and likewise for a Claude check when Claude's `seven_day` usage is at or above `weekly_ceiling`, passing optional `reading` into `hold_player_tasks`), and `skip_checks` records `"owe"` as it does `"skip"` (`_record_skip`) and includes it in `skipped` so the pass replans once. A final check that is Gemini's too (step 47 reads it); the one that moves from Claude in Antigravity to Claude stays as it is;
   - its 5-hour limit: waited out, as now.
   Both let the build go on from the text as written. Neither is a try.
3. **A check that failed twice** (`used_up`) doesn't hold the build: on `last_try`, `settle` writes a row in `unchecked` (`{key, why}`, deduplicated by `key`) and removes `key` from `owed`; the part sees `used_up` and returns None without writing (so a crash on try 2 doesn't block either). `store\runs.py:holds_up` returns False for check phases (`plan_check`, `brief_check`, `group_check`, `fix_check`, `final_check`) and `trial`, so `needs.FLOW` never shows a stuck `failed_twice` alert for a check that fell through. The report names it (step 47).
4. **When a check is finished** (G035): the run ended, and the file has one more `## Checked by` section than before. A check may write only its own file: `PLAN.md` and `PROGRESS.md`, or that one brief with its acceptance tests (step 117). If it didn't finish (cut short, or no new `## Checked by`), restore `PLAN.md` and `PROGRESS.md` (or the brief and any changed `steps\acceptance\*` files) from `before` saved in `task.data`. For a plan, `plan.problems` is asked again after it: a check that breaks the plan's form (or, on a migrated v1 plan that already had problems in `before`, introduces any new problem) isn't finished, the files go back to what they were before it, and it counts as a try.
5. **Its questions** (E87). The prompt ends with: "End the file with `## Questions for the user`: one line for each decision that only the user can make (spending money, privacy, installing something, deleting or changing their data, a feature nobody promised, anything that can't be undone), as `- [money] <the question>? I'd say: <your advice>.`, with one of `money`, `privacy`, `installing`, `deleting`,
   `reach`, `irreversible`, `feature` in the brackets; or `none`." `asked` reads the last such section, whatever stands after it. Not there, or a line it can't read: a row in `gaps`, which the next group check's prompt names (step 118), and the check still counts. A question about anything else than those kinds is a gap too, not a question. At most 7 are taken, each text cut to 500 characters; an id is `<key>-<number>`, counted on over the whole work.
6. **They wait for the user** as the stage `asks` ("The check of {title}'s {what} asks: {question}", the `{advice}` shown with it, where `{what}` names the check — `plan`, `brief`, `group check`, or `guide book`), before the next part of the build. `answer` is one journal action (kind `answer`): the answer goes into `questions[n]` and as a note into `PROGRESS.md` (`append_note`: "The user, on <question>: <answer>"), and with `timeline.append` into the app's conversation. "What you
   advise" is an answer too. An id that isn't open, an empty answer or one over 2,000 characters: `WorkError`. An answer that changes the plan is taken in by whoever runs next: the guide's prompt and the brief's get the notes. A question of a strict app is never a notification's text (`private`).
7. **The prompt** (`execute_check.md`): v1's, with the folder in v2's words, the section of rule 5, E85's sentence ("a claim that a safety rule rests on, yours too, is tried out or quoted; one from memory is a finding"), what a must is (E89, RECIPE 21.4: `checks.WEIGHT`, one text, which step 118's prompts take too: what counts, the three things that always do, "if the proposal says that other people will use the app too, what they would really do counts", and should and nit as RECIPE 7.1 has them), the plan's `problems` list if any are left, and for a plan its fixed form: `Makes`, `Needs`, promises. The section heading it asks for is
   `## Checked by {{checker}} ({{date}})`; `asked`'s goes after it.
8. **The council's leftovers** (D1): no code asks for a review of its own. A v1 work with `GEMINI-REVIEW.md` or `council` in its `item.json` is left as it is: the file is protected and nothing reads it. X063: strict on turns the checks off through `privacy` (step 40), tested here for a plan's check. G037–G040 and X044–X046 are satisfied by there being no such card and no such text: their tests here hold that no
   prompt of a check holds "Your notes" of another app, and that a strict app's plan reaches no other family while its switch is off.

**Silent questions:** *`written_by` with a name that isn't a player?* Counts as Claude (the queue's rule). *A `## Checked by` that the writer itself put there?* `finished` counts before and after the check's run, so it doesn't matter. *The heading inside a code fence?* Not counted (`md_sections`). *Two devices answer at once?* `answer` looks again inside the journal's lock: the second gets "That question has its answer
already." *Taken back?* The action restores `item.json` and `PROGRESS.md`; refused once a later run changed them, as everywhere. *Time?* The injected clock. *A file of 2 MB?* `asked` reads the last 64 KB. *Packages, keys:* n/a. *Offline:* the pass doesn't run.

### Tests of step 115
v1's check cases ported; a Claude plan gets a Gemini check, a Gemini one Claude's, a strict app "skipped" with its reason, and never the writer's family; a spent week is "owed" and the build goes on; the last try's failure becomes `unchecked` once; a check that broke the plan's form is put back; the questions: none, two, a kind that isn't one, the section missing, text after it, eight of them; an answer reaches the notes and
the conversation, twice is refused, Take it back; `test_queue.py`'s two tests on a spent week say "owed" now (a changed rule of this brief: name it in the report).

---
## Step 43: The guide book (about 6%; X3: with)

Pins: **S036, W010–W013, W015, W028, W029, W031**. Module: `v2\thinkerer\flows\guide.py` (about 340 lines). Read: v1 `runner\lab.py` 655–800 whole (this step is mostly its port); `runner\idle_runner.py`: `step_numbers`, `guide_prompt`, `settle_guide`; v2 `flows\work_runs.py`: `setup`, `values`, `settle`; `flows\maps.py`: `parse`, `built_by`; `flows\approval.py`: how `reject` makes its action;
`flows\privacy.py`: `set_switch`, `asked`; `store\journal.py`: `action`; `store\timeline.py`: `append`; `execute_guide.md` whole.

```python
# flows\guide.py
@dataclass
class Book: general: str; parts: dict[str, str]; loose: list[tuple[str, str]]
def text_hash(text: str) -> str                                    # v1's guide_hash, digit for digit
def split(text: str, m: Map | None = None) -> Book                 # W010
def part_named(heading: str, m: Map | None) -> str                 # W011
def state(work_dir: Path) -> str                                   # "missing", "unapproved" or "ok"
def gaps(work_dir: Path) -> list[str]                              # W015: parts that steps build and the guide says nothing of
def agreed(ctx, work, approved: bool) -> None                      # .guide\agreed.md and state.json
def waits(ctx, app: str, work: str) -> str                         # W031: why it can't be approved now, or ""
def approve(ctx, app: str, work: str, *, shown: str, checks: bool | None = None, h: str | None = None) -> None      # W029: the user's button; `shown`: the hash the page showed
def guide_part(ctx, cfg, work) -> Task | Wait | None               # phase "guide"
def step_numbers(numbers: Sequence[int]) -> str
```

1. **When it is due** (W012): a plan is there, its check is done, skipped, owed or unchecked, no question waits, and a step is left: `missing` gives the run, `unapproved` waits as `guide_unapproved`, `ok` lets the briefs begin. **Nothing is built before the user approves it.** With no step left to build there is no guide run.
2. **Approved stays approved.** `state` reads `.guide\state.json` as v1 wrote it: `approved: true` is enough, whatever the text says now, so a migrated guide stays approved byte for byte. `text_hash` must give v1's digits for v1's text: a fixture made with v1's `guide_hash` holds it (line ends and trailing spaces don't count). A `state.json` that is broken counts as not approved, and is never written over before
   it is set aside.
3. **The run** (W013, W015): role `guide`; it may write `GUIDE.md` and `MANUAL.html` alone (`may_write`); its prompt is built round the map, with a section for each part that steps build, in the map's order with their steps. A run cut short: `GUIDE.md` goes to `.guide\draft.md` (`files.rename`), and the next run is told to finish it (S036). If a power cut stopped `guide` after writing half of `GUIDE.md` (`last_run` has `phase == "guide"`, `ok` false, and `.guide\state.json` has no matching `agreed` hash for `GUIDE.md`), `guide_part` treats it as `"missing"` instead of `"unapproved"`, and `guide`'s `setup` moves that half-written `GUIDE.md` to `.guide\draft.md` so the user is never asked to approve a crashed guide. A finished one is `agreed(approved=False)`, and the note names the parts
   without a section. Whether the file is this run's own is told by its text (it must differ from what stood there before, or have been missing), not by a file time.
4. **The manual** comes with step 48: until then the prompt has `{{manual_part}}` empty and `may_write` leaves out `MANUAL.html`. `guide.py` has `after_guide: list[Callable[[Context, Work, str | None], str]]`, empty now; what each says is added to the note.
5. **The user approves** (W029, W031): `approve` is one journal action (kind `guide`, the task it queued is this build), refused with `WorkError` and `waits`' sentence while map edits aren't saved or a change isn't answered (v1's two sentences; steps 50 and 51 make those two and add them to `waits`), while a question of a check waits, or when the text isn't the one the page showed: `approve` takes no text, so the page sends the hash it showed as `shown=` and a
   different one is refused: "The guide book has changed since you opened it. Read it again." It writes `.guide\state.json` with the hash of the guide and of the map, a line in the app's conversation, and a commit in `projects`. Taking it back is refused once a brief was written (the journal's `task` rule).
6. **The other family's checks of a new strict app, safety.** "Before you approve" asks whether the other family may check it (step 116). `approve(checks=True or False)` sets `gemini_checks` through `privacy.set_switch`, and only for a strict app. A yes gives runs more, so the page shows what `privacy.asked(ctx, app, "gemini_checks", True)` says beside the choice and sends its `h`; `approve` presses the switch first (`confirmed=True, h=h`), an action of its own with its own Take it back, and approves only when that went well. **It is asked, never assumed:** with `checks=None` nothing is set. SPEC 5.5 has "a new strict app: on, and its guide book says so"; that holds only when `app.json` has no
   `strict_from`: there the page shows the choice already on, and where the app is strict because of another one's data, it shows nothing chosen, and approving without a choice is refused.
   The plan was written before anyone had been asked, so its check stands as `"skipped"` then. With a yes `approve` takes that row out of `checks` and puts `plan` into `owed`: the first group's check reads the plan with it (118, rule 6).
7. **What the page gets:** `split`, `gaps`, `waits` and `state` are pure or read-only, and escape nothing: the text is Markdown for the page's own renderer.

**Silent questions:** *A guide of 5 MB, or not UTF-8?* Over 512 KB or unreadable: not finished, and the run's file goes to the draft. *A heading with a part's name in Turkish letters?* `casefold` on both sides, and only against the map's own names. *Two `## Part:` sections for one part?* The second is `loose` and still shown (W010). *Approve pressed twice?* The second says "It is approved already." and writes nothing. *Two
devices?* The journal's lock, and the look at `state` inside it. *A link at `.guide`?* `files.safe`. *Migration?* No format changes. *Time?* The injected clock. *Packages, keys, offline:* n/a.

### Tests of step 43
v1's guide cases ported (`test_lab.py`, `test_guide.py`); v1's hash on five texts; a migrated `state.json`; the draft, and the run after it; each reason of `waits`; `approve`: twice, with an old hash, with a map that changed since, taken back; a strict app with `strict_from` and no choice, with a yes, with a yes to something that has changed since; a yes makes the skipped plan check owed; the switch is set through `privacy` and its line stands in the conversation; no build run is planned while the guide waits.

---
## Step 116: What the guide book asks (about 4%; X3: with)

Pins: **E43, E70, E79**. In `flows\guide.py` (about 170 lines more), `store\plans.py` (rule 3), the prompts `execute_guide.md` and `plan_format.md`. Read: `flows\guide.py` whole; `store\plans.py`: `Facts`, `promises`, `problems`; `flows\form.py`: `chosen`, `text`; `flows\wishes.py`: `load`, `Point`, `words`; `flows\rules.py`: `effective`, `one_internet`; `flows\checks.py`: `Asked`; `store\work.py`: `brief_cost`, `parse_groups`;
RECIPE 3.2, 4.6, 19.3, 19.6 and 20.7.

```python
def asks(ctx, cfg, work) -> list[tuple[str, str]]                  # (what, the line): made by a program from the plan, for the prompt
def estimate(cfg, progress, groups, *, forms) -> float             # % of a 5-hour window
@dataclass(frozen=True)
class Source: promise: str; how: str; what: str                    # "P3", "said"|"knew"|"decided", from where
def sources(text: str) -> list[Source]                             # from the guide's own section
def missing(ctx, work, text: str) -> list[str]                     # what of this step the guide lacks: it is sent back
```

1. **"Before you approve" has two halves.** The program writes the second: `asks` gives a line for each thing of E43 from the plan's facts and the app's rules, and the prompt says "put these under `## Before you approve`, after your own 3 to 5 points, under `### What you agree to`, each as it stands; you may explain one in a sentence, never leave one out":
   - the language and its reason, its checker (or why there is none), and any program that has to be installed, on the PC or in Ubuntu;
   - the packages by name; the internet while building, and why; a host or a tool the app's rules don't allow yet, as "this needs your OK: ...";
   - what the finished app may reach: files, the network, each Android permission in words;
   - keys: which, and where they will be kept ("Windows' own password store", "typed by you each time"), never in the code, its history, a prompt or a log;
   - for an app whose data the runs may not read: the made-up sample ("I'll make a sample like ... ; is its shape right?") or that it is built blind without one;
   - whether the other family checks it, and what it then reads; an owed plan check: "The plan hasn't been checked yet: Gemini's week is used up. It is checked as soon as it can"; a new strict app's: "The plan hasn't been checked, since you hadn't been asked. With your yes it is checked with the first steps";
   - the estimate and where the build stops to ask (rule 2); that it keeps a log of its use, what is in it, and how to switch it off (E81);
   - a phone app: rule 3.
   A line for something the plan leaves out isn't written: `plans.problems` has asked for it already.
2. **The estimate** (RECIPE 19.3): each step's own "(about N%)" (defaulting to `costs.step` when `step.cost` is None); for each group a brief (`brief_cost`; with `groups` None, one step per group); for each group with acceptance tests its trial (`[costs] trial`); each check (`[costs] check`): the plan's, each brief's, a group check from the second group on, the final one; and a third of the steps' cost for the fixes after checks. Look groups count their steps and briefs only. When the user approves (`guide.approve`, which declares `item.json` in its `journal.action` paths too), it is saved as `item.json`'s `estimate = {"approved": <n>, "now": <n>}` and `stop_at = 2 * approved` (whenever `PLAN.md` and `PROGRESS.md` are present); step 61 uses them.
3. **A phone app works with the PC off** (E70, RECIPE 19.6). When `form.chosen` has "android": the plan has a promise whose text begins with "It works with the PC off" and is not "judged by the user", its step's acceptance test comes with the brief (117), and the plan says under `## Shared design` what has to wait for the PC, if anything. `plans.problems` sends back a plan without it (add it to step 42's list, with its test here).
   The guide's line says what the phone does alone, what waits, and what happens to what was typed meanwhile. The same for a phone page of an app on this PC: "Your phone shows it only while the PC is on", unless the plan says more.
4. **Where each promise comes from** (E79). The prompt gives the plan's promises and, from `projects\<app>\wishes.json` (step 36 put it there), each settled point with its `source`: `said` (the user's own words or answer), `knew` (with what it was known from), `decided`. The guide has a section `## Where each promise comes from`, a line for each: `- P3, you said: "..."`, `- P4, I knew from your page about you: ...`,
   `- P5, I decided: ...`. A promise that no point stands behind, one the plan added, and every one of an idea written without guesses is `decided`. A "you said" whose words are in neither the proposal, its notes, the idea's conversation nor `wishes.json` is a problem: the words after it must be found there, spaces and case aside. Of `wishes.json` only what is the user's counts: points with `source` "said", and their answers. The line begins `- P3, you said`, `- P3, I knew` or `- P3, I decided`; the prompt gives these three.
5. **`missing`** is asked in the guide's settle: a line of `asks` that isn't there (the whole line, spaces and case aside), a promise without its source, or a false "you said". The guide is then kept as the draft with the list in `problems["guide"]`, `Settled(False, ...)`, and the next run fixes only that. After the last try (`work_runs.last_try`) the guide is shown to the user with what it lacks written above it, `agreed(ctx, work, approved=False)` is called, `problems["guide"]` is cleared, and `settle` returns `Settled(True, ...)` so the guide waits at `guide_unapproved`, not held back.
6. **The points that waited** (`ALWAYS_ASKED` points with `state: "later"`, step 109) are asked here: each becomes a line of `asks`, "you weren't asked yet: ...", and, when the guide's settle takes the guide, one of `item.json`'s `questions` (step 115, skipping any already present in `questions`), so the guide can't be approved before they have an answer.

**Silent questions:** *No `wishes.json`, or a broken one?* `wishes.json` contributes no points to the prompt or the `said` check (the proposal, its notes and the conversation still back `you said`, and `I knew` from `about-me.md` is allowed; a broken `wishes.json` is left untouched and noted). *A cost in the plan that isn't a number, or 900?* `plans.problems` allowed at most 10 a step. *Estimate over 300%?* It is shown as windows too: "about 3 windows of 5 hours". *A strict app's words in the guide?* The guide is the app's own file and never leaves it.
*Numbers?* Stored with a point, shown as the page does. *Same time, packages, keys, offline:* n/a.

### Tests of step 116
A good guide passes; each line of E43 left out, one at a time; an owed check; an estimate counted by hand for three groups, one of them Look; an Android plan without "It works with the PC off"; the sources: each kind, a false "you said", a promise without one, no `wishes.json`; a point that waited holds the approval; after the last try the guide is shown with what it lacks; `stop_at` is twice the approved figure.

---
## Step 44: Briefs (about 6%)

Pins: **E40, E56, E85, B038, B039, B047, B049–B053, K020, R037, R038, S034**. Module: `v2\thinkerer\flows\briefs.py` (about 340 lines); small changes in `engine\queue.py` (`assign_players`), `engine\trigger.py` (`_model_and_effort`), the prompts `execute_brief.md`, `brief_groups.md`. Read: v1 `runner\idle_runner.py` 1764–1781 (the brief), 2613–2630 (`brief_values`), 1470–1498
(`settle_brief_map`); `runner\lab.py` 472–560; `runner\tasks.py` 338–362; v2 `store\work.py` (plans and briefs), `engine\bases.py` (`brief_context`), `flows\maps.py` (`settle_code_lines`), `flows\checks.py`, `flows\plan.py` (`blocks_text`); RECIPE 4.2d–e, 8, 20.4.

```python
# flows\briefs.py
RECIPE_VERSION = "1.6"
@dataclass(frozen=True)
class Group: first: int; last: int; look: bool; steps: tuple[Step, ...]       # the steps of it that aren't done
def next_group(work) -> Group | None                               # B047, B049, B050
def groups(work) -> list[Group]                                    # all of them, for the estimate and step 118
def silent(brief: str, group: Group) -> list[str]                  # E56: which steps don't answer which questions
def problems(ctx, work, group: Group) -> list[str]
def brief_part(ctx, cfg, work) -> Task | Wait | None               # phase "brief"
def family(ctx, cfg, work, group: Group) -> str                    # E40: "claude" or "gemini", chosen once
def previous(work, group: Group) -> Group | None                   # the group that was built before it
```

1. **When** (B038, B049): the guide is approved, the next step that isn't done has no brief (`briefs_written`), and, from the second group on, the group before it has had its group check and its fix (step 118 stands before this part). One brief for a group, from its first step that isn't done to its last (B050). **It never spans function steps and Look steps:** where a group of a v1 plan does, it ends at the last step of the first one's kind.
   For a Look group, while `DESIGN.md` isn't there yet (steps 53 and 54 add their parts before this one), `brief_part` returns `Wait("building")`. What a brief costs is `brief_cost` (K020).
2. **The run** (B051–B053, R037, R038): v1's prompt values and context, with v2's words for the folder. The effort is the group's, `(effort: high)` in PLAN.md's line, over the config's: `Task.data["effort"]`, which `_model_and_effort` takes when `--effort` isn't given; "low" there counts as "medium" (E39), and for a Gemini run `xhigh` and `max` are `high` (v1). It may write its own brief, `PROGRESS.md`,
   `MAP.md` (only its code lines: `maps.settle_code_lines`, else the map is put back) and the group's acceptance files (step 117).
3. **What a brief must have now,** found by `problems`, one line each naming the step:
   - on its second line, "Recipe 1.6" (E56): the version comes from `RECIPE_VERSION`; a test holds it against `v2\RECIPE.md`'s own version line. It is kept in `item.json`'s `recipe` for that group and never changes while the group is built;
   - for each step a section `## Step NN` with Goal, Files, Interfaces, Behaviour, Tests, Not in this step;
   - in each step (for a group: or once under `## Shared by these steps`) `### Silent questions`: each of RECIPE 8's 14 by its short name, answered or `n/a`. The names are a list in this module, tested against RECIPE.md's section 8: broken input, outside input, limits, repeated calls, at the same time, time, Windows, text and language, stored formats, offline, failure, packages, keys and passwords, privacy and reach.
     On a Look group the section isn't asked for;
   - E85: an external web address (`http(s)://`, not `127.0.0.1` or `localhost`) has a day (`YYYY-MM-DD`) beside it; what is `not known: take the safer reading` is counted in the note. A program can't tell what should have been quoted: the prompt asks for it, and the check judges it;
   - what the group's steps `Need` of groups that aren't built yet is a problem (PLAN.md's own check should have caught it).
   A brief with problems stays, they go to `problems["brief-NN"]`, and the next run fixes only those, as with a plan (step 42, rule 2).
4. **Cut short, blocked, empty** (S034, B039): `work_store.settle_brief` as it is: a cut brief becomes the draft, and one of a failed run that wrote nothing goes. The run may end with `State: BLOCKED` and a question: that is a finished run (`blocked`, the user's stage; step 119 adds the note for investigating). A brief that failed twice isn't tried again (`failed_twice`).
5. **One family builds a group** (E40, RECIPE 2.2). `family` is chosen when the group's first step is about to start (step 45's setup asks it; here it is the function, taking `ctx.lock("journal")` around `work_store.update_item`, and what the queue does with it): the pick of the job "step" as it is then, and it is kept in `item.json`'s `family[NN]`. `assign_players` finds the group's key via `work_store.brief_first(work_store.briefs_written(folder).get(task.step))` (no import of `flows.briefs`) and gives a step of that group to that family from then on: when the pick would be another family now, it says so ("the group stays with Gemini: it began there") and waits for that family's limits like any other task. Within
   Claude's family, Claude and Claude in Antigravity are one. A strict app whose Gemini switch went off meanwhile: Claude takes the group over, and the note says so, since a rule wins over the family.
   The brief itself may be written by either; its check goes to the other one from its **writer**.
6. **Which model** a run was given, and a try's escalation, stay the engine's (`model_for`).
7. **Blocks:** a work whose plan names a block gets its `prompt.md` in the brief's and the steps' prompts, and the block's files to read as a copy in `work\<id>\blocks\<name>\` (made by the program before the run, made again when the block changed, and `protected`). No run is given a folder of `v2\` itself: once the program stands in a folder of the user's,
   `reads.guard` would refuse it, and rightly.
8. **The step prompts** (`execute_step.md`, `step_read.md`, `step_read_fork.md`, `execute_base.md`) are step 45's: here only the words "the folder of this approved proposal" and E85's sentence go in.

**Silent questions:** *A brief of 1 MB?* Over 512 KB: a problem. *`family` with a word that isn't one?* Chosen again. *A group that changes after a plan change?* Step 121 sets its brief and family aside. *Two briefs for one step?* The later one in the folder's order counts, as v1. *A step number of 0 or 1000?* `plans.problems` refused it. *A brief file named `con-brief.md`?* The name is made here, never read from text. *Same time?*
The pass lock. *Time, keys, offline, packages:* n/a.

### Tests of step 44
v1's brief and group cases ported; a mixed group of a v1 plan ends before its Look steps; a brief without the version, without a step's section, with one of the 14 missing, with `n/a`; the second try gets only the problems; the group's effort for each family; the family is chosen once and kept on a retry, held by its limits, and taken over when the switch goes off; the code lines of the map; `RECIPE_VERSION` and the 14 names against RECIPE.md;
a block's copy is there, is made again when the block changed, and no run gets a folder of `v2\`.

---
## Step 117: Acceptance tests (about 6%; X3: with)

Pins: **E45, E86**. Module: `v2\thinkerer\flows\acceptance.py` (about 330 lines); it joins `gates.run_all`, `PARTS` (trial, seal), the upkeep (`seal`) and the brief's prompt; `engine\phases.py` (`protected`). Read: `flows\gates.py`: `run`, `box`, `counts`, `Ran`, `Gate`, `run_all`; `flows\briefs.py`: `Group`, `next_group`, `problems`; `flows\checks.py`: `brief_check_part`, `due`; `store\plans.py`: `facts`, `promises`; `flows\work_runs.py`: `setup`,
`settle`; `flows\stash.py`: `away`; `flows\approval.py`: `_rmtree`; `v2\tests\test_acceptance_manifest.py` whole (how this repository seals its own); RECIPE 6 and 20.5.

```python
FOLDER = "acceptance"                                              # work\<id>\steps\acceptance\
@dataclass(frozen=True)
class Test: file: str; step: int; promises: tuple[str, ...]; target: str; sha256: str     # target: where it goes in the code folder
def listed(work_dir: Path) -> dict[str, Any]                       # MANIFEST.json, checked; {} when there is none
def problems(ctx, work, group: Group) -> list[str]                 # joins the brief's
def trial_part(ctx, cfg, work) -> Task | Wait | None               # phase "trial"
def seal(ctx, work) -> str                                         # the upkeep's, for each work of `builds`: "" when it is sealed, else why not
def seal_part(ctx, cfg, work) -> Task | Wait | None                # `Wait("building")` until it is, then None; writes nothing
def activate(ctx, work, step: int) -> list[str]                    # step 45 calls it as the step starts
def gate(ctx, work, facts, run) -> Gate | None                     # the acceptance tests of the steps done and the one that goes
def broken(work_dir: Path) -> str                                  # what of the sealed isn't as it was; "" when all is
def reopen(ctx, work, step: int, why: str) -> None                 # a brief fix: unsealed until it is checked again
def promises_left(ctx, work) -> list[str]                          # for the final check: neither tested nor judged by the user
```

1. **What the brief's run writes** beside the brief: in `steps\acceptance\` a few tests for each step, in the app's own language and runner, from what the brief fixes and nothing it leaves open, and `MANIFEST.json`: `{"tests": [{"file": "P1_loop_test.py", "step": 3, "promises": ["P1"], "target": "tests/acceptance/test_loop.py"}], "run": "<command that runs a list of targets, {files} in it>"}`. The program adds
   the hashes. `problems`: every step of the group has at least one test (Look groups none at all, and so a step the brief marks "nothing to try: <why>"); each promise named is in the plan; each file and target is a plain relative path (`files.safe`), no link, no two with one target, not one of the app's own test files; `run` begins with the plan's own runner; and for a later group, no already-sealed test entry or file from an earlier group was removed or altered. A brief without its tests is sent back. For a migrated v1 brief (no `MANIFEST.json`, or no tests for `next_group`), `trial_part`, `seal_part`, `seal`, `activate` and `gate` treat it as having no acceptance tests and never block.
2. **The trial** (E86), after the brief and before its check: a run of the `step` job's **fast** model (`[models] trial`, role `trial`; `queue.assign_players` picks it like `step` without pinning `item["family"]`, and `_model_and_effort` uses `kind="steps"` on agy), in Ubuntu's sandbox with no internet, on a copy of the code folder at `work\<id>\.trial\code\` (with `trial`'s `setup` clearing any leftover `.trial\` from a crash first). It gets the brief, may read nothing else of the work, writes only there, and is told that this version is thrown away and only has to make the tests pass; it isn't told of the acceptance files,
   and its `deny` names their folder (plus `reads.run_deny` for `[cwd]`). Then `trial`'s `settle` runs the tests (`gates.run`) on a temporary copy of the untouched `code` folder (each must fail: "a test that passes on nothing tests nothing", deleting that temp copy after) and on `.trial\code\` (each must pass). What each did goes to `.trial\result.json` (`{"round": 0|1|2, "recheck": ""|"needed"|"done", "failed": [...]}`).
3. **When one doesn't:** if `round == 0`, `trial.settle` saves the failures into `problems["brief-NN"]` and sets `round = 1` in `.trial\result.json` so `brief_part` gives the planner one run to fix the brief or tests; then `trial_part` runs once more (`round = 2`). What still isn't right is written into the brief check's prompt ("these two were never seen to pass"), and the build goes on. A trial that couldn't run (no sandbox) counts as neither: it waits, as any run without its environment. An app whose rules allow no commands has no trial; its tests are
   written, and the check is told that nobody ran them.
4. **The check** may change the brief and its tests (`brief_check`'s writable list grows by `steps\acceptance\*`). Afterwards `brief_check.settle` compares the acceptance files against `before` and, if any changed while `.trial\code\` is still there, runs the changed tests on `.trial\code\` with no tokens; if any fails there, it sets `result.json["recheck"] = "needed"` so `trial_part` runs one more trial (setting `recheck = "done"`), once.
5. **Sealing** (E45): once the brief's check is done, skipped, owed or unchecked, no test of the group is awaiting a planner fix (`reopen`), and `.trial\result.json` does not have `recheck == "needed"`: `seal` (taking `ctx.lock("journal")`) gives each unsealed test of the group in `MANIFEST.json` its sha256 and sets `sealed: <time>`, the files join `protected` (`steps\acceptance\*`) for every run but the planner's, and `.trial\` is deleted, always, before the first step starts (`_rmtree`; when a file can't be deleted, the step waits). `seal_part` and `seal` check whether any test of `next_group` lacks a 64-hex `sha256` (or is `reopened`) or `.trial\` still exists — never `data.get("sealed")` alone, which an earlier group already set.
6. **Activating:** when a step starts, `activate` (taking `ctx.lock("journal")`) copies its tests to their targets in the code folder and marks them `activated` in `MANIFEST.json`; a target that holds another file already (not one previously activated by this test) is a problem of the brief, and the step waits for a brief fix. `gate` runs the `run` command with the targets of every step so far: exit code 0, at least one passed for each file, **no skip at all**. Before it, `broken` compares every sealed file (entries with a `sha256` and not `reopened`), and every activated copy of a step that has begun, with its hash:
   a changed one isn't run but fails, by name. `gate` writes nothing: the next try's `activate` puts the copies back (RECIPE 5.3).
7. **A builder that thinks one is wrong** ends BLOCKED "for the planner" (step 119 tells that apart from the user's). `reopen` (taking `ctx.lock("journal")`) takes the seal off that step's tests alone, marks them `reopened: "needs_fix"` (so `seal` never reseals before the fix and check), and puts `[why]` in `problems["brief-NN"]` so `brief_part` gives the planner its fix run; when that fix finishes it writes `written_by["acceptance-NN"]` and clears `"needs_fix"`; then the other family checks them (`checks.due` gives `"acceptance-NN"` for any unticked step `NN`, even after earlier steps of the group are done, and `brief_check_part` takes it as a check of that brief that may write those tests alone) or owes it; then `seal` seals them again, with the reason in the manifest. One such round for a step (`rounds`); a second one is a plan change (step 121).
8. **Promises:** `promises_left` compares the plan's with those that the manifest's tests of ticked steps name (a step is ticked only when they passed); `(judged by the user)` ones are left out. Step 47 runs it before the final check.

**Silent questions:** *`MANIFEST.json` broken?* Before the seal: a problem of the brief. After it: nothing is activated and no step starts, an `alert` says so; its last good version is in `projects`' history. *A test that hangs?* `gates.run`'s limit. *The step's own tests in the same folder as the targets?* Their names are given by the brief. *A trial left by a crash?* It is seen in the folder, and either finished
(`result.json` there) or deleted and begun again. *Disk?* A copy of the code without `.git` and the caches; over 2 GB there is no trial, and the check is told. *A strict app?* The trial is Claude's then, with the same `deny`, and `stash.away` around it like around any run with commands. *Line ends?* Hashes are of the bytes; the files are written with LF. *Two devices, time, keys, packages, offline:* n/a.

### Tests of step 117
A brief without tests, without a step's, with an unknown promise, with a target outside, with two on one target; the trial's spec: fast model, no network, one folder, the tests not in it; pass and fail on both sides; one fix and one more trial, then the check's prompt names what is left; a changed test runs on the throwaway version without a run; the folder is gone before the first step, also after a crash; a sealed file changed by one byte;
an activated copy changed by the builder; a skip fails; a reopened test is checked by the other family; `promises_left`.

---
## Step 118: The group check and its fix (about 6%; X3: with)

Pins: **E38, E51**, and the first half of E52 (its pin is step 47's). Module: `v2\thinkerer\flows\group_checks.py` (about 340 lines); the prompts `group_check.md`, `group_fix.md`, `fix_check.md` (new); `engine\queue.py` (`CHECK_PHASES`; `check_key` gives `group-NN` for `group_check` and `fix-NN` for `fix_check`, so an owed `fix_check` never overwrites `group-NN`; `_assign_check` goes by `family` for those, and the two fixes go to that family); `flows\reads.py` (add `"group_check"` and `"fix_check"` to `CHECK_PHASES`, so strict apps with `gemini_checks = True` aren't refused by `reads.guard`); `engine\trigger.py` (`_model_and_effort` treats `phase.checks == "group"` like `"plan"`/`"brief"` for `[gemini_effort] check`). Read: `flows\checks.py`: `due`, `checked`, `asked`, `take_questions`, `used_up`; `flows\briefs.py`: `groups`, `previous`, `Group`; `flows\gates.py`: `run_all`,
`Verdict`; `flows\work_runs.py`: `setup`, `settle`, `rows`; `flows\stash.py`: `away`; `store\work.py`: `calls_of`, `report_path`; `v2\checks\open_points.py`: how findings and answers are read; `v2\steps\G5-check-A.md` for the shape of both; RECIPE 4.2, 7 and 19.5.

```python
@dataclass(frozen=True)
class Finding: id: str; weight: str; safety: bool; where: str; text: str       # "M1", "must"|"should"|"nit"
@dataclass(frozen=True)
class Answer: id: str; how: str; text: str                         # "fixed" or "not_a_problem"
def findings(text: str) -> list[Finding] | None                    # None: it can't be read as a check
def answers(text: str) -> list[Answer]
def unanswered(work_dir: Path, first: int) -> list[Finding]        # musts and shoulds without a good answer
def insisted(text: str) -> list[Finding]                           # what the fix check still asks for
def state(work, group: Group) -> str                               # "", "check", "fix", "fix_check", "safety_fix", "settle", "done"
def group_part(ctx, cfg, work) -> Task | Wait | None               # phases "group_check", "group_fix", "fix_check", "safety_fix", "settle_calls"
def owed_part(ctx, cfg, work) -> Task | Wait | None                # what `owed` says, as soon as its family can
```

1. **When there is one** (E38): for the group that was built last, before the next group's brief. The first group has nothing before it; an item with one group has none at all, and the last group's is the final check (step 47). A Look group is checked with the final check. Its file is `steps\<NN-MM>-check.md`, and `state` is read from the files and `item.json`'s `checks`, never kept anywhere else.
2. **What it reads:** every commit of the code folder since the last group check (`git log` and the diff are written for it into `.check\` by the program, since it gets no shell; at most 400 KB, the rest is named as not read), the reports with their calls first, the brief, the acceptance results, `gaps` and `unchecked`, reports without a section. It is the other family's from the **group's builder** (`item.json`'s
   `family`), role `check`, and may write its own file only.
3. **What it writes:** findings as `### M1 (must, safety): <file:line>: <what is wrong>` with the case (`checks.WEIGHT` says in the prompt what a must is), `### S1 (should): ...`, `### N1 (nit): ...`; `## What I didn't read`; `## Questions for the user` (step 115). `findings` returns None for a file without one of these headings and without "Nothing found": the check isn't finished. What it didn't read gives at most one follow-up run on that alone (marked `unread_done` on `checks["group-NN"]` so it never loops), then `unchecked`. A `group_check` or `fix_check` that fails twice falls through to `unchecked` (never holding up the build).
4. **The fix** (E51): only when there is a must or a should. The other family from the checker (so the builder's), strong model, with commands in the sandbox; its `setup` records pre-existing untracked files in `task.data`; the prompt is RECIPE 19.5's: each finding, "look for the same mistake elsewhere", E85's sentence, "answer every must and should at the end of the file, under `## Answers (<who>, <day>)`: `- M1: fixed: <what>, <test>` or `- M1: not a problem, because <why>`". Then the program:
   `run_all` (with `before=work.item.get("passed")`, updating `passed` when green; a fix that isn't green is a failed try: its diff goes into `.tries\`, then `git reset --hard`, and of the files git doesn't know only those not in `task.data`'s pre-existing list are deleted, never `git clean`: a file of the user's may lie there), one commit, and `unanswered`: an answer without a test's name found in a file of the code folder (tracked files when `.git` exists, else walking `code` skipping `.git` and `PACKAGE_EXCLUDES`), or without a reason, isn't one. Whatever is unanswered goes back once; after the last try a **must** without an answer holds the next brief (`failed_twice`), and a should goes to `unchecked` and lets the build go on.
5. **The fix check** only after a must: the same checker's family, once, with the answers and the fix's diff (keyed `"fix-NN"` in `checks`/`owed`/`unchecked`). If `fix-NN` is skipped, owed or in `unchecked`, `state` is `"done"`. Otherwise it writes `## Fix check by <who> (<day>)`: `- M1: accepted` or `- M1: insisted, because ...`, and new findings of the fix itself (`NF1`, with a weight). Then there is no further round (RECIPE 7.4); `state` checks each insisted finding after `## Fix check` in this order (so a check insisting on both a safety and a non-safety must settles both):
   - any insisted or new `safety` finding without a post-fix-check `## Answers` line (`answers` accepts both `fixed:` and `applied:` as `how="fixed"`): `"safety_fix"`, one mandatory fix run that takes the safer side; if it fails twice, the user gets `failed_twice` with the finding's text;
   - else any insisted non-safety finding without a `## Settled by the planner (<day>)` line: `"settle"`, one short run of the planner (`settle_calls`) decides by the brief and the plan: `- M1: stays as it is, because ...` or `- M1: to change: <what>`. The user sees it in the conversation as a call and can reverse it (step 119). Any `"to change"` entry without a later `## Answers` line gets one more `group_fix` (`"fix"`) for those alone;
   - a new finding that isn't about safety goes to the next group's check, in its prompt.
6. **Owed checks** (E52): `owed_part` looks at `item.json`'s `owed` before each brief and checks the **cached** quota (`quota.load_quota` / `usage.load`, never starting `agy` in a read-only part) against `quota_gate` (`weekly usage` for Gemini; `seven_day >= weekly_ceiling` for Claude): if the checking family's week isn't spent, it returns the check task (a 5-hour limit is then waited out by `hold_player_tasks`). While no step is done and the guide isn't approved yet, an owed `"plan"` runs as `plan_check`; once the guide is approved or a brief is sealed, owed `"plan"` and `"brief-NN"` checks wait to be folded into the next `group_check` (or `final_check` for a one-group work, step 47) so they never rewrite an approved plan or edit sealed acceptance tests. An owed `"group-NN"` (or `"fix-NN"`) runs as `group_check` (or `fix_check`) as soon as its family can; when `group_check` finishes it records its checked commit SHA and clears `"group-NN"` plus any earlier owed `"plan"`/`"brief-XX"`/`"group-XX"` (`XX <= group.last`) it covered. The final check waits for what is left (step 47).
7. **What a check costs is counted** on its own cost key: `group_check`, `group_fix`, `fix_check` join `COST_KEYS` and `[costs]` (3, 6 and 2, to be calibrated), and `[models]`/`[effort]` get their roles from `check` and `plan`. The queue's table of jobs doesn't list them: nobody picks who checks.
8. **Nothing it says is followed blindly:** the text of a check reaches the fixer's prompt as a quoted block; a line in it can't change what the run may write, since that is set by the phase.

**Silent questions:** *A check file edited by hand?* Read as it is; the user may add an answer, "- M1: not a problem, because ..." counts. *Two findings with one id?* The second gets "b". *A finding about a file that is gone?* It stays. *A group whose builder changed (a switch)?* The family that built its last step. *The other family is never allowed?* "skipped" with the reason, no fix, and the brief goes on. *A crash between the fix
and the answers?* `state` sees a check without answers: the fix runs again, on the committed code. *Same time?* The pass lock. *Strict?* As every check: only with the switch on. *Time, packages, keys, offline:* n/a.

### Tests of step 118
The parsing on this repository's own G5 checks (a copy in the fixtures, made-up names); the second group's brief waits, a one-group item has none, a Look group none; the builder's family gets the fix; a must unanswered, answered without a test, answered with a reason; the fix check: accepted, insisted on safety (one run, then done), insisted on something else (a call), a new finding; an owed check runs once its week is over and goes from the list;
a fix that isn't green puts the code back; what wasn't read becomes one more run and then a line for the report.

---
## Calls made in this brief (for the checker)

1. **The files.** SPEC 4.2 and 4.4 put the plan, the briefs and the group check in `build.py` and `checks.py`. They are files of their own here (`plan.py`, `briefs.py`, `group_checks.py`), and what they share is in `work_runs.py`, so that none grows past a size that can be read whole. SPEC's tables follow.
2. **Step 42 is two steps** (125 and 42): together they came to more than 400 lines.
3. **`PARTS` instead of `Phase.due`.** The order of a build is one list of functions that only read, each asking the files where the work stands. `Phase.due` stays unused; a phase says how a run goes, not when.
4. **Around a run** (`Hooks.around`, `CantStart`, step 41): the emulator and the moved files are both set up around each run. What can't be set up isn't a try.
5. **An emulator that doesn't start stops the run** (RECIPE 4.4). v1 went on without it.
6. **The emulator keeps v1's network** (step 41): a build "with package downloads only" could reach other sites through it. The conductor left the fix out after the user's question about too much safety (2026-12-26), and told them.
7. **The gates of an app run in `bwrap`, without Claude Code** (step 113): no tokens, and nothing of the PC in there but the code folder.
8. **A skipped test alone doesn't fail the tests gate;** a skip without a reason does, and in an acceptance test every skip does (RECIPE 5.1, 18.4e).
9. **The files a project's rules cover are left out of a new work's code folder** when the app isn't strict (step 114). Else every run with commands on such a project would be refused, since git would still show them. A strict one is refused, as before.
10. **A build run gets its own work's folder only,** never the app's whole records (step 125), so the rules of its other works don't decide.
11. **A second work starts only while the first waits** (step 125; E59, RECIPE 14.5). Until now the queue also let it start beside one that was building.
12. **Files stay when a plan or a brief lacks something;** the next run gets the list and changes only that.
13. **`Makes` and `Needs` in backticks** (step 42): a program can compare names, not sentences.
14. **A check whose family's week is spent is "owed", not "skipped"** (step 115; RECIPE 7.5). Two tests of `test_queue.py` change with it.
15. **Which questions of a check reach the user:** only those of RECIPE 3.3's kinds. Any other is named in the next group check.
16. **Who checks a new strict app** is asked in the guide book. The choice stands on "yes" already, unless the app is strict because of another one's data (step 43).
17. **The estimate** adds a third of the steps' cost for fixes, and one trial for each group (step 116).
18. **One family builds a group,** and Claude in Antigravity counts as Claude (step 44).
19. **The throwaway version's run doesn't see the acceptance tests** (step 117), only the brief, as the real builder.
20. **After the fix check** a finding about safety gets one more fix run; anything else the planner settles as a call (step 118; RECIPE 7.4).
21. **The council of v1 is gone** (D1): its features are pinned to step 115, where the other family's check takes its place.

## What the trial showed (RECIPE 20.5, 2026-12-26)

One run (Sonnet, high effort, 350,735 tokens, 68 tool calls, 17.8 minutes) wrote a throwaway version of all twelve steps, 2,965 lines. All 99 tests passed there, and none had to be changed; each fails on empty
modules. It wrote down about 40 holes in the brief. What would have stopped a builder, given wrong behaviour in ordinary use or lost files is closed above. The five that weighed most:

- A settle was told to call functions that take a lock the settle holds already: every plan, brief and check would have ended as "busy".
- A part of the build sealed tests and deleted a folder, and the page asks the parts too. A part only reads now.
- The pass would have put covered files back into a folder where a reply's run was still going (114, rule 6).
- "Gemini may check this app" was to be pressed for the user without the confirmation that switch asks for (43).
- A planner's decision on a finding was written nowhere, so the same finding would have come back for ever (118, rule 6).

Then the emulator's own network was taken out (41), and the tests of 41, 43, 114, 117 and 123 were changed with the brief: two more, one replaced, 101 in all. All pass on the throwaway version, which was changed in the same
places. **Left as it is:** cases that need a run that cheats on purpose, such as a builder that looks for the sealed tests outside its folder.

## The list for the real check R2 (after G6b; what no test here can show)

- The emulator boots, `emulator-ready` sees it from Claude Code's sandbox, and the stop leaves no process in Ubuntu.
- `bwrap` runs the gates of a real small app: its tests, its checker, its page.
- A covered file is gone from the folder while a real run with commands goes, and back after it.
- A real plan run fills in the new sections at the first try: how many tries it takes, and what `plans.problems` said.
- A real trial of acceptance tests: what the fast model costs for a group, and whether it caught anything.
- agy with a folder of a normal app: the `_leads_out` look takes how long on a large one.

## Notes for later briefs

- **Step 45, safety:** `acceptance.activate` before the run, `gates.run_all` after it (it moves the covered files away itself: step 114); the run gets only its own work's folder; a shared start is dropped when the app became strict while it ran (`bases.step_base`). `agy_gate.py` counts a command by its name (G4's check, line 175 then): a build step of Gemini's needs that looked at again.
- **Steps 45 and 46:** putting the code back after a failed try deletes only files that the run made (step 118, rule 4), never `git clean`.
- **Step 45, from step 113's report:** each step that passed is committed (a gate file is compared with the first commit that holds it); nothing is committed after a finding "a link" (Windows' git can't add a link made in Ubuntu);
  `gates.privacy` runs once more right before the commit, since the tests can write files after the scan; the tools of an app (pytest, mypy) are in its own `.venv` or installed for the whole system, since the box has no home folder.
- **Step 45, from step 123's report:** a run on an existing Android or Windows project needs the build sites and settings of the forms its plan starts (`work_runs.setup` takes it for a page), else the gates' build, which is offline, finds nothing downloaded.
  Whether a plan that a run wrote may open these sites is asked in the group check.
- **Step 45, from step 114's report:** the commit of a step leaves out what the app's rules cover (a made-up `*.csv` that a build commits would stop every later run with commands: `stash.Tracked`); `gates.run_all` is called outside the journal's lock, which isn't re-entrant.
  A strict app whose code folder holds data in an earlier commit gets no run with commands (the conductor's fix): it needs a way on, such as a code folder made anew from the files as they are.
- **Step 88, from step 114's report:** a v1 work whose baseline holds covered files gets no run with commands either.
- **Steps 50 and 51:** add their two sentences to `guide.waits`.
- **Step 50, from step 43's report:** a change run that ends on a guide book that isn't approved either puts the text back or calls `guide.agreed`; else the guide counts as half-written and is written again.
- **Step 45, from step 116:** the yes to a guide book with a "This needs your OK" line (the open internet, a site) doesn't change the app's rule, so such a build would run without it. What it does then is asked in the group check.
- **Step 45, from step 117's report:** `acceptance.activate` before each try, and what it returns becomes a problem of the brief.
- **Before step 45, from the conductor's look at step 117:** an app's `.venv` made in Ubuntu holds links (`python3` to `/usr/bin/python3`, `lib64` to `lib`), and `node_modules\.bin` does too. `reads.guard` refuses every build run of a strict app with them and every Gemini run of any app, and the throwaway copy leaves them out. What is asked in the group check decides it.
- **Steps 119 and 121, from step 117's report:** `PROGRESS.md` is set back from BLOCKED before `acceptance.reopen`; a plan change sets aside the sealed tests and `.trial\`.
- **Step 45, from step 118's report:** the put-back of a failed fix (`group_checks._snapshot`, `_changed`, `_put_back`, `_commit`) is what a failed step needs too: it goes into a module of its own then, not a second copy. A plan without a test command (a v1 plan) fails its gate every time. What a run lost to a power cut leaves uncommitted code behind that no later commit holds.
- **Step 47, from step 118's report:** the check of the last group and of a Look group, and the owed checks of a one-group work.
- **Step 45, from step 44's report:** `briefs.family` picks from the saved quota readings, so it can differ from the player the queue gave the group's first step a moment before: the setup follows it or refuses, and never runs on the other one. The step prompts get `plan.blocks_text`, and the setup `briefs.copy_blocks`.
- **Steps 53 and 54, from step 44's report:** a Look group waits as `building` until `DESIGN.md` is there, so their parts stand before `brief_part`.
- **Step 50, from step 116's report:** an answer to a point that waited isn't written into the guide book, which can be approved still saying "You weren't asked yet: ..."; a change run puts it in.
- **Step 45:** the step prompts (`execute_step.md`, `step_read*.md`, `execute_base.md`) still say `lab\` where step 44 didn't change them.
- **Steps 119 and 121:** BLOCKED "for the planner" (117, rule 7) against BLOCKED for the user; a plan change sets aside briefs, `family`, `recipe` and the sealed tests of its groups.
- **Step 47:** `acceptance.promises_left`, `item.json`'s `unchecked`, `owed` and `gaps`, the first group's missing group check; the report names them at its top.
- **Step 48:** `guide.after_guide` and `may_write` for `MANUAL.html`.
- **Step 53:** Look steps wait until its parts stand before `brief_part` in `PARTS`.
- **Step 55:** the refresh of an app's copy never runs while files of that app are in `state\stash\`; what `approval._make` left out of a code folder isn't a deletion when the work goes back into the copy (it would delete the user's covered files — the exact set is `base_commit`'s files minus `baseline`'s files, so no private filename needs to sit in `item.json`).
- **Step 56, safety:** the same when the work goes into the user's folder: `left_out` files (`base_commit` minus `baseline`) are never taken for deleted ones. B058 (an app's own CLAUDE.md) is pinned there now.
- **Step 61:** `estimate` and `stop_at` are in `item.json` from the approval of the guide on.
- **Steps 81–82 (the phone block, already built):** `v2\blocks\phone-sync\prompt.md`'s first line (`# The phone-sync block`) is what the plan's prompt shows.
- **Step 122:** the counts of a trial (`.trial\result.json`) and of `plans.problems` are what RECIPE 20.5 and 21.2 want to see in the process log.
- **The step with the build's page:** its buttons are `form.choose`, `guide.approve(shown=...)`, `checks.answer`.

---

## Checked by Gemini Neon (2026-12-27)

Played a guitar-tuner build station by station (happy path, Gemini's week used up, cut-short/power-cut runs, a question answered two days later, an Android app, and a change to an existing app), checked all twelve steps against SPEC, PLAN, FEATURES, the existing modules named in each "Read" list, `journal_gate.py`, and all twelve acceptance test files.

| Step | Must | Should | Nit | Changed? |
|---|---:|---:|---:|---|
| 41 What it becomes, and the emulator | 2 | 2 | 0 | brief, `test_step41.py` |
| 113 The gates of an app: its tests and checks | 2 | 1 | 0 | brief |
| 123 It starts, and what it reaches | 1 | 1 | 0 | brief |
| 114 No covered file beside a terminal | 1 | 1 | 0 | brief |
| 125 The flow of a build | 2 | 1 | 0 | brief, `test_step125.py` |
| 42 Form and plan | 1 | 1 | 0 | brief |
| 115 Who checks, and the plan check | 1 | 1 | 0 | brief, `test_step115.py` |
| 43 The guide book | 1 | 1 | 0 | brief |
| 116 What the guide book asks | 1 | 1 | 0 | brief, `test_step116.py` |
| 44 Briefs | 0 | 2 | 0 | brief |
| 117 Acceptance tests | 3 | 0 | 0 | brief |
| 118 The group check and its fix | 3 | 1 | 0 | brief |

*(Plus 2 brief-meta nits fixed in Call 8 and Notes for later briefs.)*

### Changes made

- **Opening rules (`journal_gate.py`, S2/S1 of steps 41, 43, 44, 117, 118):** `journal_gate.FOLLOWED` matches every path under `projects/<app>/`, including `.build-env/` (`form.prepare`, no `ctx`), `app/dist/` (`starts.windows`/`starts.android`, no `ctx`), `form.settle` and `guide.agreed` (called inside settles that hold `journal` lock), and `blocks/` / `.check/` / `MANIFEST.json` writes. Added `form.settle` and `guide.agreed` to the agreed `UNDER_THE_LOCK` list, `form.prepare` and `starts.windows`/`starts.android` to `APART`, and specified `ctx.lock("journal")` for `briefs.family`, block copies, `acceptance.seal`/`activate`/`reopen`, and `.check\` diffs.
- **Step 41, rule 3 & `test_step41.py` (M1, M2, S1):** `trigger._execute` only caught `CantStart` while entering `Hooks.around`, so `work_runs.setup` raising `NotNow` (`CantStart`) inside `make_spec()` would crash `run_task` and burn a try; `bases.warm_base` didn't catch `CantStart`; and `test_step41.py:test_what_is_set_up_is_taken_down_in_the_other_order` never called `trigger.run_task` at all. Extended rule 3 to catch `CantStart` from `make_spec()` and inside `bases.warm_base`, and replaced the stub test in `test_step41.py` with real `trigger.run_task` calls verifying enter/exit order, raise cleanup, and `CantStart` from both `around` and `setup` (0 runs, 0 tries, `one_task=True`).
- **Step 113, `Facts`, rules 2, 6, 8 (M1, M2, S1):** `Facts` lacked `use_log`/`use_log_why` (needed by steps 42 and 116), and `Facts.permissions` conflicted between step 123 (`permissions:` in `- Reach:`) and `test_step116.py` (`- Permissions: none`); `gates.run` defaulted to `seconds=600` while `wsl.bash`'s default timeout is 120 s (turning >2 min test suites into "broken environment" instead of exit 124); `gates.silenced(code, since)` lacked a flag for "once a step is done"; and `run_all` had no fallback for migrated v1 works without `baseline`. Added `use_log`/`use_log_why` and dual parsing for `permissions`, `timeout=seconds + 30` on `bash`, `lock_gates: bool = False` on `silenced`, and a `base_commit`/empty-tree fallback when `baseline` is absent.
- **Step 123, rules 3–6 (M1, S1):** `starts.android` started the emulator and ran `adb install` without waiting for boot (`sys.boot_completed = 1`, ~30 s), which fails on real runs; didn't unlink an old `.apk` or locate `aapt2` under `$ANDROID_HOME/build-tools/*/`; forced `form.chosen` (`["page"]`) onto `kind == "repo"` works with no `form.json`; and didn't specify how `start_gates` detects "the step that just went" before ticking. Added boot wait, old-`.apk` unlink, `aapt2` lookup, `kind == "repo"` handling, `facts.permissions` alignment, and the `<= 1` unticked non-`Look:` step condition.
- **Step 114, `Tracked`, rules 1, 5, 6 (M1, S1):** `stash.covered` walking all of `cwd` (`work\<id>\`) would stash `item.json`, `rules.json`, `PLAN.md` and `PROGRESS.md` whenever a user sets `never_read = ["*.json"]` or `["*.md"]`, breaking `reads.guard` mid-run (verified `run_deny` + `data_patterns` on a temp folder); `Tracked` subclassed `Exception` instead of `phases.CantStart`; rule 5 didn't skip missing `<to>` files on crash-recovery between `list.json` and rename #1; and rule 6 didn't specify real `time.time()` and `pid != os.getpid()`. Scoped work-folder scans to code folders (`app\`, `repo\`, `requests\`, `.trial\code\`) and `attachments\`, made `Tracked(phases.CantStart)`, and closed the recovery/clock rules.
- **Step 125, rules 1, 4, 6–8, Tests & `test_step125.py` (M1, M2, S1):** Rule 1 required `decisions.json` for every build, but `approval.approve()` writes `timeline.jsonl` (`who: "you", kind: "decision", approves: <stem>`) and not `decisions.json` (which only updates in pass upkeep `note_decisions` and skips `Origin: test` in `store\ideas.py:521-543`), hiding newly approved apps from `/app/<name>`/"Do it now" and preventing R2's `Origin: test` app from ever building; rule 4 placed `privacy` in `build.FLOW.tasks` instead of `work_runs.task` (breaking direct part tests like `test_step115.py:101`); stage placeholder names and `setup(commands=True)` fields were unspecified; and the Tests line ("a keep-going one always") contradicted `test_queue.py:240`. Accepted either newest `decisions.json == "APPROVED"` or a user timeline approval entry with no newer revocation (and added that case to `test_step125.py`), moved `privacy` into `work_runs.task`, pinned all stage placeholders and `setup` fields, included `PROGRESS.md` in cut-short commits, and fixed the keep-going test note.
- **Step 42, rules 2–3 (M1, S1):** A `plan` run that writes `PROGRESS.md` first (per `plan_format.md`) and is cut short or killed by a power cut left `PROGRESS.md` with steps and no `problems["plan"]`, causing `plan_part` to return `None` and skip finishing `PLAN.md` and `plan_check`; and passing `form.chosen` (`["page"]`) for `kind == "repo"` rejected non-page existing projects. Made `plan_part` also run when `PLAN.md` is missing/empty or `last_run` is an unfinished `plan` run without `written_by["plan"]` (and saved `problems["plan"]` on cut-short too, costing no try), and passed `forms=()` for `kind == "repo"`.
- **Step 115, rules 1–4, 6 & `test_step115.py` (M1, S1):** `checks.checked` and `last_try` -> `unchecked` didn't clear `key` from `item["owed"]` (looping step 118's `owed_part`), `skip_checks` didn't deduplicate `owed` or return `"owe"` in `skipped`, `store\runs.py:holds_up` returned `True` for check phases (leaving permanent `failed_twice` cards in `needs.FLOW`), and Claude's spent week (`weekly_ceiling`) wasn't owed under RECIPE 2.2/7.5; unfinished checks only restored `before` on broken plan form and rejected migrated v1 plans; and `asks` hardcoded `'s plan asks:`. Closed all of these in rules 1–4 & 6 and added a `checks.checked` clears `owed` assertion in `test_step115.py`.
- **Step 43, Read list & rule 3 (M1, S1):** A power cut mid-`guide` left half-written `GUIDE.md` with no matching `.guide\state.json`, which `guide.state` reported as `"unapproved"` (showing a crashed guide for user approval); and the Read list named nonexistent `flows\privacy.py:_state` (actual function is `asked`). Made `guide_part` treat an unfinished `guide` `last_run` with mismatched `state.json` as `"missing"` (and `guide.setup` move it to `.guide\draft.md`), and fixed the Read list.
- **Step 116, Modules, rules 2, 5, 6, Silent questions & `test_step116.py` (M1, S1):** The silent question ("No `wishes.json` -> every promise is `decided`") contradicted `test_step116.py`, which has no `wishes.json` and expects `P1, you said` (from `PROPOSAL.md` `## Your notes`) and `P3, I knew` to pass; `guide.approve` saving `estimate`/`stop_at` didn't declare `item.json` in `journal.action` (nor did `test_step116.py` test it); `guide.estimate` needed `step.cost is None` and `groups is None` defaults for v1 plans; `last_try` needed `Settled(True, ...)` so the guide lands at `guide_unapproved`; rule 6 needed deduplication of `later` questions; and Modules omitted `store\plans.py`. Fixed all five and added the `guide.approve` `estimate`/`stop_at` + Take-it-back check to `test_step116.py`.
- **Step 44, rules 1, 3, 5 (S1, S2 — length trim):** Removed nonexistent `"Do it now" with a named player` rule (neither `api.py` nor `__main__.py` has a `--player` flag); narrowed rule 3's E85 mechanical check from ordinary words `"documentation"`/`"docs"` (false-positive rejections on normal briefs) to external web URLs (`http(s)://` outside localhost/127.0.0.1) having a date; specified `ctx.lock("journal")` on `briefs.family` and `brief_first(briefs_written(...))` for `queue.assign_players` (no circular import); and gated Look groups' `Wait("building")` on `not (work.dir / "DESIGN.md").is_file()`.
- **Step 117, rules 1–7 & How the pieces fit table (M1, M2, M3):** Multi-group `MANIFEST.json` checking `data.get("sealed")` alone would skip sealing Group 2 and leave `.trial\` on disk (and Group 2's brief could drop/alter Group 1's sealed tests); migrated v1 briefs without `MANIFEST.json` had no rule; upkeep's `seal` runs before `PARTS` and would seal edited tests and delete `.trial\` before rule 4's post-`brief_check` re-trial could run; `.trial\result.json` state (`round`, `recheck`, `failed`), before-code testing on a temp copy, and `trial`'s `assign_players`/`_model_and_effort` routing were underspecified; and in rule 7 (`reopen`), `seal` could reseal before the planner fixed, `checks.due` missed `acceptance-02` once step 01 was done, and `activate` would refuse overwriting its own target after a quota cut-short or `reopen`. Closed all three in rules 1–7 and the phases table.
- **Step 118, Modules & rules 2–6 (M1, M2, M3, S1):** `flows\reads.py:CHECK_PHASES` omits `"group_check"` and `"fix_check"`, so `reads.guard` would refuse them forever on every strict app with `gemini_checks = True` and `allow_gemini = False` (deadlocking Group 1); `check_key("fix_check", step)` sharing `"group-NN"` with `group_check` would overwrite `checks["group-NN"]` with `by: "owed"` when Gemini's week runs out before `fix_check` and re-trigger `group_check`; `unanswered` required git-tracked files even though `test_step118.py:Turns.setUp` has no `.git` in `self.code`; rule 5 wrote `"applied:"` while `test_step118.py:113` writes `"fixed:"`; `state` needed explicit precedence when `fix_check` insists on both safety and non-safety musts; `owed_part` (read-only) must use cached quota and fold owed `plan`/`brief-NN` into `group_check`/`final_check` once approved/sealed so it never rewrites an approved plan or edits sealed tests; and `group_fix` needs pre-existing untracked files in `task.data` and `before=work.item.get("passed")` in `gates.run_all`. Fixed all of these in step 118.
- **Brief meta (N1, N2):** Fixed Call 8's reference (`18.4d` -> `18.4e`), Notes for later briefs' phone-block step number (`Step 98` -> `Steps 81–82 (already built)`), and noted `base_commit` minus `baseline` for steps 55/56's `left_out` recovery.

### Findings for SPEC, PLAN or code

- **Code (`v2\thinkerer\flows\reads.py:37`):** `CHECK_PHASES = ("plan_check", "brief_check", "final_check")` needs `"group_check"` and `"fix_check"` (added to step 118's Modules).
- **Code (`v2\thinkerer\store\runs.py:410`):** `holds_up(key)` only excludes `"wishes:"`, not check phases or `trial` that fall through after 2 tries (added to step 115's rules).
- **Code (`v2\thinkerer\engine\trigger.py:553`):** `_model_and_effort` checks `phase.checks in ("plan", "brief")`, omitting `"group"` (added to step 118's Modules).
- **Code (`v2\tests\journal_gate.py:30-45`):** Needs conductor-approved entries for `flows.form.settle` and `flows.guide.agreed` (`UNDER_THE_LOCK`) and `flows.form.prepare`, `flows.starts.windows`, `flows.starts.android` (`APART`) — or exclude `work/[^/]+/(?:app|repo|\.build-env|\.trial|\.check)/` from `FOLLOWED`.
- **Code (`v2\thinkerer\flows\approval.py:721`):** `_carry_out` only checks `decisions.json`, so an `Origin: test` proposal edited to `Status: APPROVED` by hand (not via `approval.approve()`) is still reset to `PROPOSED` by `finish()` because `ideas.teaches_nothing` skips `Origin: test`. (UI/code `approval.approve()` works for `Origin: test` once step 125 accepts the timeline entry.)
- **PLAN (`v2\PLAN.md`, Appendix "what each step needs"):** Step 116's Needs row lists `43, 115, flows.wishes`; it also edits `store\plans.py` (built in steps 113 and 42, both already earlier).

### Calls agreed with

Agree with all 21 calls — **1, 2, 3, 4, 5, 6 (settled), 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21** — with the brief fixes folded into calls 4 (`CantStart` on `setup` and `warm_base`), 7 (`timeout=seconds + 30`), 8 (`18.4e` citation), 12 (cut-short/crashed `plan` after `PROGRESS.md`), 14 (deduplicating/clearing `owed`, distinct `fix-NN` key, Claude's spent week), and 20 (mixed safety + non-safety insisted findings).

### What I didn't read

- Full bodies of v1 `runner\idle_runner.py` and `runner\tasks.py` outside the lines referenced by v2's already-ported modules (`queue.py`, `trigger.py`, `work.py`, `rules.py`, `reads.py`) and `runner\tools\setup_builds.sh`.
- Full bodies of `v2\steps\G1-brief.md` to `G5-brief.md` and `v2\steps\G5-check-A.md` (checked `v2\checks\open_points.py` directly instead).
- Part 2's scope (`plan_order.py`, `CATCHES.md`, git diffs of `PLAN.md`/`SPEC.md`/`69dc11c`).

### Not verified

- The four updated acceptance tests (`test_step41.py`, `test_step125.py`, `test_step115.py`, `test_step116.py`) were syntax-checked and hash-verified against `MANIFEST.json`, and the existing suite was run, but the four changed tests stay skipped until the conductor re-runs them on the throwaway version (RECIPE 20.5) and the steps are built.
- Live Ubuntu `bwrap`, Android emulator boot/install/`aapt2`, and real Claude/Gemini runs (deferred to R2 per rules).

## Questions for the user

none

## Reviewed by Claude (2026-12-27)

- Gemini's changes are kept. Checked in the code: a `CantStart` from a phase's setup would have been counted as a crash and a try (`trigger._execute`); `wsl.bash` ends after 120 s; approving writes the conversation and not `decisions.json`; a run lost in a power cut
  does leave its phase and `ok: false` in `last_run` (`recover_lost_runs`), which the plan's and the guide's new rules rely on.
- **A line in the conversation counts as the user's yes** (step 125, rule 1): safe, since no run may write `timeline.jsonl` (each phase's `writable` names its own files, and a build's lie in its work folder), a yes that was taken back is not among its entries any more, and a build needs the work folder that only an approval makes.
- **Changed after it:** `NotNow` is a `CantStart` in the code block too; a build's own files need no lock (the gate leaves them out now), so there are no lines for `APART`; a yes to the checks of a new strict app makes the skipped plan check owed (43, 116); `none` under `Needs:`, and `Files:` counts as made (42);
  what `checks.WEIGHT` says (115).
- **The four changed tests** failed at first on the throwaway version, three of them exactly where Gemini had added a rule. With those three rules in it all 101 tests of the twelve files pass. No test had to be changed.
