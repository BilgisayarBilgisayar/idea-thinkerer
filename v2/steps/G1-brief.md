# Brief for group G1: foundations (steps 01–03)

Written for the builder of each step (Claude Sonnet; Opus on a retry) and for Gemini, who checks this
brief before any step starts (V2-PROMPT 6.4, 7). It follows `v2\PLAN.md` G1 and `v2\SPEC.md`
sections 2, 3.1, 4.1, 4.2, 9.1, 12 and 13. Where this brief and SPEC.md disagree, SPEC.md wins and
the step's report says so.

**What G1 makes:** the package and its command line, the config, the meta tests that hold for every
later step, the one place that reads and writes files, and a copy of the live data to build against.
About 16% of a 5-hour window: 6 + 4 + 6.

## Rules for every step of G1

- **Read first:** `V2-PROMPT.md` sections 2 and 9, `CLAUDE.md`, this brief, and only the v1 files the
  step names. v1 (`C:\Projects\_claude\runner\` and the live data beside it) is read, never changed.
  Never read `ideas\about-me.md`, `state\` or `logs\` contents of the live data: step 03 copies them
  without opening them (its code opens only `state\lock.json`, for its check; the builder reads none).
- **Where:** all code in the worktree, `C:\Projects\idea-thinkerer-v2\v2\`. Python 3.13, standard library
  only; git is the only outside tool. No packages are installed.
- **Tests first,** then code. Tests live in `v2\tests\` and run with
  `python -m unittest discover -s v2\tests` from the worktree root. They are headless, use temporary
  folders (`tempfile`), never `v2-data\` or the live data, and cost no quota.
- **Imports in tests.** `discover -s v2\tests` puts only `v2\tests\` on `sys.path`. So step 01 writes
  `v2\tests\support.py`, which puts `v2\` on `sys.path` and holds shared helpers (a temporary data
  root, a fixed clock). Every test file starts with `import support  # noqa: F401` before importing
  `thinkerer`.
- **Line IDs.** Each test that pins a FEATURES line names it first in its docstring:
  `"""Z30: a crash mid-write leaves the old file."""`. One test may name several IDs.
- **No module-level paths or config.** Functions take a `Context` (or plain paths, for `store.files`).
  Nothing reads `os.environ` or the config at import time.
- **Report and commit.** `v2\steps\NN-report.md`: what was built, which v1 code was reused and why,
  each call you made that this brief didn't settle, and anything left. Then scan the diff (no user
  name, email address or concrete `C:\Users\<name>` path; `test_privacy.py` does this from step 01
  on), make one commit on `v2` ending with the co-author line, and push.

## Step 01: Package and settings (about 6%)

Pins: **E06, Z08, Z29, Z35**. Z10 (`--once`) is dropped with the user's yes (D6): not built, and
`--once` is an unknown flag in v2.

### Files

```
.gitignore                     add v2/local.toml (first change of the step, before anything creates it)
v2\config.default.toml         the defaults, with v1's comments (below)
v2\thinkerer\__init__.py       empty but for a docstring
v2\thinkerer\__main__.py       the command line
v2\thinkerer\context.py        Context and the data root
v2\thinkerer\config.py         load, merge, check, clamp
v2\thinkerer\store\__init__.py  empty (step 02 fills store\)
v2\tests\support.py            sys.path and shared helpers
v2\tests\test_main.py  test_context.py  test_config.py
v2\tests\test_sizes.py  test_privacy.py  test_features.py
```

### `.gitignore` (Z35)

Add, next to the existing `v2-data/` line:

```
# copy-data's working and leftover folders beside it (step 03), which hold the same private data
v2-data.partial/
v2-data.old/

# v2's own settings on this PC: the data root and the private deny list (SPEC.md 3.1, 12)
v2/local.toml
```

`test_main.GitignoreTests` (Z35) runs `git check-ignore -q` from the repository root for `ideas/x`,
`projects/x`, `projects.toml`, `state/x`, `logs/x`, `lab/x`, `copies/x`, `v2-data/x`,
`v2-data.partial/x`, `v2-data.old/x` and `v2/local.toml`, and expects each to be ignored. It skips (not fails) when git or the repository
isn't there.

### `v2\local.toml` (never committed; read only)

```toml
data_root = 'C:\Projects\idea-thinkerer-v2\v2-data'

[privacy]
deny = ["a name", "another name"]     # words test_privacy.py fails on; may be absent
```

Read with `tomllib`. A missing file, a missing key or a broken file means "not set" (a broken file
is reported in the message when no other root is given).

### `context.py`

```python
def check_data_root(path: Path, code: Path) -> Path      # resolves and checks; reused by copy-data
def data_root(arg: str | None, env: Mapping[str, str], code: Path) -> Path
```

The order: `--data` (`arg`), then `THINKERER_DATA`, then `data_root` in `<code>\local.toml`. There is
**no default**: with none set it raises `NoDataRoot` with the message "No data folder: give --data,
set THINKERER_DATA, or put data_root in v2\local.toml". The result (and `code`) is resolved
(`Path.resolve()`), and containment is compared by whole path parts (case ignored on Windows).

`check_data_root` refuses (raises `BadDataRoot`, saying why) a root that:
- is the code root (`v2\`), is inside it, or contains it;
- is a v1 root: a folder holding `runner\idle_runner.py` (that is `C:\Projects\_claude`, and also the
  worktree's own root);
- is one of v1's data or code folders, directly under a v1 root: `ideas`, `projects`, `lab`, `state`,
  `logs`, `copies`, `runner`, or inside one of them.

`<worktree>\v2-data` passes: it is under a v1 root but not one of those folders.

```python
@dataclass
class Context:
    data: Path            # the data root
    code: Path            # v2\
    config: dict          # config.load(...)
    settings: dict        # <data>\state\settings.json, {} if missing or broken
    projects: dict        # the [projects] table of <data>\projects.toml, {} if missing or broken
    clock: Callable[[], float] = time.time
    log: logging.Logger = logging.getLogger("thinkerer")

    # paths: ideas, projects_dir, state, logs, copies (properties under data)

    @classmethod
    def load(cls, data_arg=None, *, env: Mapping[str, str] | None = None, code=None,
             clock=time.time) -> "Context"   # env defaults to os.environ at call time
```

`settings` and `projects` are read here with small private readers (`json`, `tomllib`; a missing or
broken file gives `{}`). Step 06 moves `projects` to `store.apps` and step 11 moves `settings` to
`store.state`; this step leaves a one-line comment saying so. `code` defaults to the folder holding
the `thinkerer` package.

### `config.py` (Z29, finding 12)

```python
def load(data: Path | None, code: Path) -> Config     # Config is a dict subclass with .problems: list[str]
def whole(value, low: int, high: int) -> int | None   # v1's whole-number parser (reused by Settings for 10–100)
def clamp(kind: str, value) -> int | float | str | bool | None
LIMITS: dict[tuple[str, str], str]                     # (section, key) -> kind
```

- `load` reads `<code>\config.default.toml`, then merges `<data>\config.toml` over it (if present) as
  v1's `config._merge` does: section by section, key by key; a missing key keeps its default (Z29).
  If a known section in `<data>\config.toml` is not a table (e.g. `quota = 5`), keep the default
  section and add a problem line.
- Every merged value goes through `clamp(LIMITS[section, key], value)`. A value that fails falls back
  to the default and adds a line to `.problems` ("`[runs] max_attempts = 0` is out of range; using
  2"). Unknown sections and keys are kept and also noted in `.problems`; `costs.outline`,
  `costs.group` and `costs.council_revise` are noted as "no longer used (D1, D6)". `load` never
  raises for a bad user file: a file that isn't valid TOML is one problem and the defaults hold.
- **One rule per kind of limit** (finding 12). `clamp` is the only code in v2 that decides whether a
  limit's value is acceptable; step 15's settings overlay (Right now, day and night, players' limits)
  calls it too, and is added to this module then as `with_settings(cfg, settings, now)` (SPEC 4.1).
  All numeric kinds reject `bool` (`isinstance(v, bool)`) and non-finite floats (`math.isfinite`).
  The kinds:

  | Kind | Accepts | Becomes | Pins (tested in step 15) |
  |---|---|---|---|
  | `window_cap` | a whole number 10–100 (also `"80"`, `"80%"`, `80.0`; never a bool or `55.5`) | `min(v, 97)` (Settings saves raw `whole(v, 10, 100)` so 100 stays ticked: Q083) | Q025, Q052, Q053, Q084 |
  | `week_ceiling` | a whole number 10–98, same forms | itself; 99 and up are refused | Q023, Q092, Q093 |
  | `percent` | a number 0–99 (`wrap_up_at`, `hard_stop_at`) | itself | — |
  | `window_percent` | a number 0–1000 (`change.ask_above`) | itself | — |
  | `minutes`, `hours`, `days` | a number ≥ 0 | itself | — |
  | `count` | a whole number ≥ 0 | itself | — |
  | `positive_count` | a whole number ≥ 1 (`max_attempts`, `max_runs_per_trigger`, `max_active_items`, `requests.per_run`, `audits.verify_units_per_run`, `replies.per_window`) | itself | — |
  | `cost` | a number ≥ 0 | itself | — |
  | `period` | `day`, `night` (`quota.period`) | itself | — |
  | `model` | `haiku`, `sonnet`, `opus`, or a string starting `claude-` | itself | — |
  | `effort` | `low`, `medium`, `high`, `xhigh`, `max` | itself | — |
  | `player` | `claude`, `gemini`, `low`, `balanced`, `agy_claude`, `agy_claude_low` (the last two hidden: D17) | itself | — |
  | `gemini_model` | a string starting `gemini-` | itself | — |
  | `switch` | a bool | itself | — |
  | `text` | a string (`distro`, `apps_home`) | itself | — |

  After clamping, if `hard_stop_at < wrap_up_at`, `hard_stop_at` becomes `min(wrap_up_at + 3, 99)`
  (the rule Q053 uses for windows idle runs started), with a problem line.
  The cap and ceiling rules are v1's (`config.whole`, `cap_value`, `week_value`, `CAP_TOP = 97`) and
  keep every keep line above; what finding 12 fixes is that each is now one named rule, used
  everywhere, instead of being repeated per caller.
- The config never changes after `load`: callers get a deep copy from `with_settings` later (F003, step
  15).

### `v2\config.default.toml`

Every section and key of v1's `runner\config.py` `DEFAULTS`, with the values of v1's tracked
`config.toml` where it sets them (so `max_active_items = 2`, `brief = 5`, `brief_per_extra_step = 1.5`,
`step = 4`, `[ubuntu] build_steps = true`, `models.check = "opus"`), and v1's comments carried over
where they say why a value is what it is. Then:
- **Left out:** `costs.outline`, `costs.group`, `costs.council_revise` (D1, D6).
- **Added:** `models.looks = "opus"`, `effort.looks = "high"` (finding 6: one `looks` setting for item
  and project looks; v1's fallback for both was Opus, high); `gemini_effort.check = "high"` (from v1's
  `players.DEFAULT_GEMINI_EFFORT`, so user overrides aren't flagged as unknown); `models.reply = "opus"`,
  `effort.reply = "medium"`, `costs.reply = 2`, and a section `[replies] per_window = 10` (SPEC 5.6).
- `costs.looks = 20` and `costs.design = 6` as v1's `DEFAULTS` (v1's `tasks.py` fallback of 8 for looks
  never applied, since the default exists).
- Every key has a `LIMITS` entry; `test_config` checks that the two lists are the same.

### `__main__.py` (Z08, finding 16)

`python -m thinkerer <command> [options]`, run from `v2\`. Commands, each a subparser, with `--data
ROOT` accepted by every command that reads data:

| Command | Options | Built in |
|---|---|---|
| `pass` | `--dry-run`, `--force`, `--status`, `--soon [WHY]` (WHY: `now` (the default when no value), `ui`, `chain`, `wake`, `message`), `--calibrate`, and with `--force` or `--dry-run` (plus the reply-lane form below): `--model`, `--effort`, `--only KIND`, `--target NAME`, `--projects FILE`, `--ubuntu`, `--test-wrap-up-after S`, `--test-kill-after S` | step 28 |
| `web` | `--port` (8711 while side by side; default 8711 until step 100), `--no-browser` | step 62 |
| `shortcut` | — | step 62 |
| `schedule` | `install`, `uninstall`, `show`, `start`; `--name`, `--args` | step 30 |
| `copy-data` | `--from DIR`, `--to DIR`, `--with-copies` | step 03 |
| `migrate` | `--from DIR`, `--to DIR`, `--dry-run`, `--from-copy` | steps 85–86 |
| `unmigrate` | `--from DIR`, `--to DIR` | step 87 |
| `facts` | `ROOT` | step 84 |
| `shadow` | — | step 97 |

- `--help` lists every command, and each command's `--help` its options, with help texts in plain
  words (v1's texts where they fit).
- **Checked one way** (Z08, finding 16): one table, `NEEDS_FORCE_OR_DRY_RUN`, names `--model`,
  `--effort`, `--only`, `--target`, `--projects`, `--ubuntu` and both `--test-*` options. One function
  checks it. The one non-forced exception is the reply lane (SPEC 5.6):
  `pass --soon message --only reply --target NAME` (with no other flag from `NEEDS_FORCE_OR_DRY_RUN`),
  because replies still obey the quota gates and must not pass `--force`. Every other use without
  `--force` or `--dry-run` fails with v1's message (`--ubuntu` added): "--model, --effort, --only,
  --projects, --target, --ubuntu and the --test options need --force or --dry-run", through
  `parser.error` (exit code 2). The same function checks: `--only` is one of `TASK_KINDS` or `"reply"`;
  `--effort` is an `effort`; `--model` a `model` (both through `config.clamp`); `--test-*` are numbers
  > 0; `--status` and `--calibrate` go with nothing but `--data`.
- `TASK_KINDS` in `__main__.py`: v1's 14 main-queue kinds with their names unchanged, so "Do it now"
  and the side-by-side comparison keep matching: `revise`, `execute`, `project_change`,
  `project_looks`, `requests`, `manual`, `taste`, `propose`, `audit`, `audit_propose`, `audit_setup`,
  `map`, `audit_verify`, `suggest`. The `--only` help lists all 14 plus `reply` (finding 16). Step 21
  adds a test that every kind the main queue makes is in `TASK_KINDS`.
- A command whose step hasn't come yet prints "`<command>` is built in step NN" to stderr and exits 3.
- `main(argv=None) -> int`; `if __name__ == "__main__": sys.exit(main())`. stdout is reconfigured to
  UTF-8 as v1 does. Nothing is written anywhere by `--help` or a refused command line.

### The three meta tests

- **`test_sizes.py` (E06):** every `.py` and `.ts` file under `v2\` (skipping `__pycache__`,
  `node_modules`, `web\static\`) has at most 1,500 lines. The failure names each file and its count.
- **`test_privacy.py`** (SPEC 12): every existing file git tracks in the repository, plus untracked
  files that aren't ignored (`git ls-files` and `git ls-files --others --exclude-standard`, skipping
  paths deleted in the working tree), read as text (binary files, by a NUL byte in the first 8 KB,
  are skipped), must not hold:
  - a concrete Windows user folder: `X:\Users\<name>` or `X:/Users/<name>`, and the WSL forms
    `/mnt/<drive>/Users/<name>` and `/<drive>/Users/<name>`, where `<name>` is not `Public`,
    `Default`, `All Users`, `you`, `me`, or a placeholder (starting `<`, `%`, `$` or `{`);
  - an email address with a dotted domain (so git's local `idle-runner@localhost` and `t@localhost`
    in v1's code aren't flagged), except `noreply@anthropic.com` and anything `@example.com`/`.org`;
  - any word from `[privacy] deny` in `v2\local.toml`, case ignored, when that file exists.

  The failure names the file and line number but **never prints the matched text** (the test's output
  may be pasted somewhere). Its own unit tests build synthetic bad strings dynamically (e.g.
  `"C:\\Us" + "ers\\alice"`) so the test file never triggers itself. It skips when git isn't
  available. Today's repository passes: `C:\Users\Public`, `C:\Users\you` and `/c/Users/me` are the
  only user folders it names, and it holds no real email address.
- **`test_features.py`**, in report mode until step 101:
  - parses every table row of `v2\FEATURES.md` whose first cell is a line ID (`[A-Z]\d{3}`, `E\d\d`,
    `Z\d\d`), with its status (the last cell; E lines have none and count as "change"). IDs are unique.
  - collects the IDs named in the docstrings of test classes and methods under `v2\tests\` and check
    scripts under `v2\checks\` (parsed with `ast`, so a comment or string elsewhere doesn't count).
  - **report mode** (`FAIL_MODE = False` at the top of the file): prints how many keep and change lines
    are named, and the IDs not yet named, and passes. Step 101 sets `FAIL_MODE = True`, and then every
    keep, change, E and Z line that isn't a drop must be named by a test in `v2\tests\` or a check
    script in `v2\checks\`.
  - **always failing, from now on:** an ID named in a test that isn't in FEATURES.md (a typo), and a
    keep or change line (or non-drop E/Z line) that `v2\PLAN.md`'s appendix doesn't give to exactly one
    step (matching 2- or 3-digit step numbers `01`–`105`, expanding ranges like `Q012–Q021`, taking only
    the text before `Dropped with the user's yes`, and ignoring lines marked `drop` in FEATURES.md).

### Tests of step 01

- `test_main`: `--help` lists all nine commands; each flag of
  `NEEDS_FORCE_OR_DRY_RUN` alone exits 2 with v1's message, and passes with `--force` and with
  `--dry-run` (Z08); `--soon message --only reply --target x` passes without `--force`/`--dry-run`
  (SPEC 5.6), while `--only reply` without `--soon message` or with extra manual flags still requires
  `--force`/`--dry-run`; `--ubuntu` alone is refused (Z08, finding 16); `--only nonsense` and `--once`
  are refused; a command not built yet exits 3 and writes no file; `.gitignore` (Z35).
- `test_context`: the order of `--data`, `THINKERER_DATA`, `local.toml`; no root at all; each refused
  root (code root, a fake v1 root made in a temporary folder with `runner\idle_runner.py`, its
  `state\`, its `runner\`, a folder inside its `ideas\`); `<fake v1 root>\v2-data` accepted; missing
  and broken `settings.json`/`projects.toml` give `{}`.
- `test_config`: a missing user `config.toml` gives the defaults; a user file with one key changes
  only that key (Z29); a broken TOML file is one problem and the defaults hold; a non-table section
  (`quota = 5`) keeps its default section with a problem; every `clamp` kind with good and bad values
  (bools, `nan`, `inf`, `55.5`, `"80%"`, 101, 0, -1); `window_cap` 100 → 97; `week_ceiling` 99 refused;
  `hard_stop_at` below `wrap_up_at` is raised; `LIMITS` and `config.default.toml` have the same keys;
  the dropped cost keys are noted, not used.

**Done when** (PLAN): `python -m thinkerer --help` lists every command; `v2/local.toml` is
git-ignored; a bad flag combination exits with v1's message; the three meta tests run and pass (the
features test in report mode).

## Step 02: Files (about 4%)

Pins: **F019, Z30**. Module: `v2\thinkerer\store\files.py` (about 300 lines). It imports nothing from
the rest of `thinkerer`; everything else that reads or writes a file goes through it.

```python
def read_text(path, default: str | None = None) -> str | None        # UTF-8; default if missing
def read_json(path, default)                                           # see below
def read_doc(path) -> tuple[str, str]                                  # (text with \n, "\r\n" or "\n")
def write_text(path, text: str) -> None                                # atomic; verbatim UTF-8 (no newline conversion)
def write_bytes(path, data: bytes) -> None                             # atomic
def write_json(path, data) -> None                                     # atomic; indent=1, ensure_ascii=False, as v1
def write_doc(path, text: str, newline: str = "\n") -> None            # normalizes line endings to newline, calls write_text
def fresh(path, since: float, *, nonempty: bool = False, slack: float = 1.0) -> bool
def safe(root, rel) -> Path                                            # raises UnsafePath
def pid_alive(pid: int) -> bool
@contextmanager
def lock(path, *, stale_after: float, timeout: float = 10.0, clock=time.time)
```

- **Atomic write (Z30):** create the parent folders, write to a temporary file in the same folder
  named `<name>.<pid>.<random>.tmp` (unique, so two writers never share one; it ends in `.tmp`, which
  `projects\.gitignore` and `copy-data` skip), flush and `os.fsync`, then `os.replace` onto the target.
  On Windows `os.replace` can fail for a moment while another process (a reader, an antivirus) holds
  the target: retry up to 5 times, 50 ms apart, then raise. The temporary file is removed on any
  failure. v1's `common.write_text` and `webui.write_doc` are the model; both are folded into this.
- **Line endings (F019):** `read_doc` returns the text with `\n` only and the file's own newline
  (`"\r\n"` if the file holds any `\r\n`, else `"\n"`), as v1's `webui.read_doc`. `write_text` encodes
  `text` as UTF-8 and calls `write_bytes`, never converting line endings (bytes kept exactly matter for
  the hashes in `.guide\state.json` and `.map\draft.json`, SPEC 3.4). `write_doc` normalizes
  `text.replace("\r\n", "\n").replace("\n", newline)` and calls `write_text`, so a CRLF file stays CRLF
  with no bare `\n` and no `\r\r\n`, and an LF file stays LF. A UTF-8 BOM is kept as it was (plain
  `"utf-8"` preserves `\ufeff`).
- **`read_json(path, default)`:** the parsed value, or a deep copy of `default` when the file is
  missing, isn't valid JSON, isn't UTF-8, or (when `default` is a dict or a list) parses to another
  type. It never raises for those. (v1 returned a wrong-typed value as it was, and callers checked.)
- **`fresh`:** "written by this run": `path` is a file, its mtime is at least `since - slack`, and with
  `nonempty` its size is above 0. One place for v1's several copies (`idle_runner.settle_form`,
  `settle_looks`' inner `fresh`, `lab.py` 308 and 577).
- **`safe(root, rel)`:** the path `root / rel`, refused (`UnsafePath`, with a short reason) when `rel`
  is empty, resolves to `root` itself (e.g. `.`), is absolute or rooted (has any `anchor` — catches
  drives, UNC prefixes, and leading `/` or `\`, since `Path("\\foo").is_absolute()` is `False` on
  Windows), contains a `..` part, contains `:` (alternate data streams) or `\x00`, has any part whose
  stem is a Windows reserved device name (`CON`, `PRN`, `AUX`, `NUL`, `COM1`–`COM9`, `LPT1`–`LPT9`,
  case-insensitive), or when after resolving `root` any existing component under `root` down to the
  target is a symbolic link or a junction (`Path.is_junction()`), or when the resolved result isn't
  strictly inside the resolved `root` (compared by whole path parts, case ignored on Windows: finding
  15's lesson). The target itself need not exist.
- **`pid_alive`:** v1's `idle_runner.pid_alive` on Windows (OpenProcess with
  `PROCESS_QUERY_LIMITED_INFORMATION`, then `GetExitCodeProcess` == 259); elsewhere `os.kill(pid, 0)`.
  `pid <= 0` is never alive.
- **`lock(path, stale_after=...)`:** creates `path.parent`, then creates `path` with `O_CREAT | O_EXCL`
  holding `{"pid", "started", "token"}` (using `clock()` and a random per-acquisition token). If it
  exists and its holder is stale (dead PID, `started` older than `stale_after`, or unreadable and older
  than `stale_after` by mtime), take it over by renaming it to a unique `<name>.<pid>.<random>.stale`
  (only one taker's rename can succeed; ignore `FileNotFoundError`/`PermissionError` and retry if
  another contender won) and trying again; then delete the renamed file. Otherwise, if `timeout <= 0`,
  raise `Locked` at once; else wait in 100 ms steps up to `timeout` and raise `Locked` with the holder.
  On exit it removes `path` only if its record still carries this acquisition's `token` (so neither
  another process nor another thread in the same process loses a lock it took over). This is the small
  general lock (`runs.json`, `usage.json`, `attempts.json`, the git commits of step 12, `reply.lock`);
  step 11 builds the pass's `lock.json` on it with v1's 3-hour rule and `timeout=0`.

### Tests of step 02

- Z30: a write that fails after the temporary file is written (patch `os.replace` to raise) leaves the
  old file byte for byte and no `.tmp` behind; two writes in a row never leave a `.tmp`; a write
  creates missing parent folders; `os.replace` failing twice then succeeding still writes.
- F019: a CRLF file read with `read_doc`, edited and written with `write_doc` is CRLF throughout, with
  no bare `\n` and no `\r\r\n`; an LF file stays LF; a BOM survives; `write_text` keeps bytes exactly.
- `read_json`: missing, empty, broken, non-UTF-8, and wrong type each give the default, and changing
  the returned default doesn't change the caller's.
- `fresh`: older, newer, within the slack, empty with `nonempty`.
- `safe`: `..`, `.`, empty, absolute, `\foo`, `/foo`, `C:x`, `\\server\share`, `a:b`, `a\x00b`, `nul`,
  `CON.txt`, a symbolic link inside the root pointing out (skipped where the test can't make links), a
  sibling `root-old` (refused for `root\..\root-old`, and `safe(root-old, ...)` isn't confused with
  `root`), a good nested path.
- `lock`: taken and released (including when `path.parent` didn't exist); held by this live process and
  waited on until `timeout` (and `timeout=0` fails immediately); a dead PID's lock taken over; an old
  lock taken over (fixed clock); release doesn't remove a lock another holder took over (even with the
  same PID).

**Done when** (PLAN): a crash mid-write (simulated) leaves the old file; CRLF survives an edit; all
tests pass; `store\files.py` is the only place in `v2\thinkerer\` that calls `os.replace`,
`open(..., "w")`, `Path.write_text` or `Path.write_bytes` (step 01's `context.py` only reads; step
03's `shutil.copy2` copies files whole and writes `PAUSE` and `COPIED.md` through `store.files`).

## Step 03: The copy of the live data (about 6%)

No FEATURES line (SPEC 9.1). Module: `v2\thinkerer\migrate\copy_data.py` (and `migrate\__init__.py`),
plus the first two functions of `v2\thinkerer\flows\rules.py` (and `flows\__init__.py`), and the
`copy-data` command in `__main__.py`.

`python -m thinkerer copy-data --from C:\Projects\_claude --to C:\Projects\idea-thinkerer-v2\v2-data
[--with-copies]`

### What it copies

`ideas\`, `projects\` (both with their `.git`), `lab\`, `state\`, `logs\` and `projects.toml` (any
optional folder or `projects.toml` missing in `--from` is simply skipped), from `--from` into `--to`,
bytes and modification times kept (`shutil.copy2`). `copies\` only with `--with-copies`. Nothing else
at the top (not `runner\`, not v1's `config.toml`, not `PAUSE`).

### What it skips

- **Everywhere:** `.mat` and `.gcf` files; folders that are virtual environments (holding
  `pyvenv.cfg`), `node_modules`, `.build-cache`, `__pycache__`; `*.tmp`; git's own transient lock
  files (`.git\index.lock` and any `*.lock` inside a `.git` folder); symbolic links and junctions
  (never followed, listed as skipped).
- **In `state\`:** `lock.json`, `reply.lock`, `current_run.json`, `current_reply.json`, `gate.json`,
  `agy-gate.json`, `gate-*.json`, `settings-*.json`, `run-settings.json`, `agy-run-settings.json`,
  and the whole `phone\` folder. (These names are matched in `state\` and its subfolders, wherever v1
  puts them.)
- **Per project** (each entry of `projects.toml`'s `[projects]`, matched case-insensitively on Windows
  by project name or normalized `path`): its data rules are gathered as v1's `lab.project_deny_rules`
  does (`extra_deny`, plus the `permissions.deny` of the user's folder's `.claude\settings.json`, read
  only, and skipped if the folder is gone), plus the `never_read` of the folder's
  `.claude_audits\config.json` turned into rules as v1's `rules.pattern_rules` does. They are turned
  into patterns with `rules.data_patterns` and matched with `rules.is_data` against each file's path
  relative to: `projects\<name>\`, `copies\<name>\`, and each `lab\<slug>\` whose `item.json` names
  that project (`project` field, or `home` matching the project's `path`), relative to the work folder
  and to its `app\` and `repo\` folders so rooted patterns hold for the code too.
- **Per work item:** the `rules.never_read` list of `lab\<slug>\rules.json` (v1 stores it under the
  nested `"rules"` dict: `{"rules": {"never_read": [...], "privacy": "..."}}`), matched the same way
  relative to the work folder and to its `app\` and `repo\` folders. A work item whose `rules.json`
  sets `rules.privacy == "strict"` is also skipped whole (same as a strict project's work).
- **A strict project** (`privacy = "strict"`): every `lab\<slug>\` whose `item.json` names it (by
  `project` or by `home` matching its `path`), its `lab\<name>-requests\`, its `copies\<name>\` (even
  with `--with-copies`), and its `projects\<name>\attachments\`. Its `projects\<name>\` otherwise is
  copied (map, conversation, requests, results: the app's own notes), with the data rules above
  applied.

`flows\rules.py` gets v1's `rules.pattern_rules`, `rules.data_patterns`, `rules.is_data` and `_glob`,
copied as they are (they are already the best answer and have v1 tests: `test_rules`, the cases of
`data_patterns` and `is_data`). Steps 38–39 build the rest of `rules.py` around them. Each copied
function's tests come with it, as v1's cases.

### How it runs

1. **Checks** (each refusal prints why and exits 1, writing nothing):
   - `--from` looks like a v1 root: it holds `ideas\` and `runner\idle_runner.py`. Tests make such a
     fake root in a temporary folder.
   - `--to` is not `--from`, not inside it except as `<from>\v2-data` (never one of its data folders),
     and `--from` is not inside `--to`. `--to` passes `context.check_data_root` (it becomes a data
     root).
   - `--to` is missing, empty, or an earlier copy (it holds `COPIED.md`). Anything else is refused,
     so a typo can't empty a real folder.
   - v1 isn't in a pass: `<from>\state\lock.json` with a live PID younger than 3 hours refuses ("v1
     is running a pass; try again when it ends"). The copy should be a quiet moment's.
2. **Copy** into `<to>.partial` (first, if a crash left `--to` missing and `<to>.old` holding
   `COPIED.md`, rename `<to>.old` back to `--to`; then remove any leftover `<to>.partial` or `<to>.old`). The source is only read: no `open` for writing, no `git` command, no `chmod` in it.
3. **Finish:** write `PAUSE` in `<to>.partial` ("made by copy-data: v2 never runs live work on this
   copy"; dry runs only) and write `COPIED.md`, then swap safely: if `--to` exists, rename `--to` to
   `<to>.old` first (if a file in `--to` is locked on Windows, this fails before anything is deleted),
   rename `<to>.partial` to `--to` (renaming `<to>.old` back to `--to` if that fails), and only then
   remove `<to>.old` (making read-only files such as `.git\objects` writable first, as v1's
   `copies.remove_tree`). A crash or locked file leaves the old copy whole or a `.partial`/`.old`,
   never half of either copy under `--to`.

### `COPIED.md`

```markdown
# The copy of the live data

Made by `copy-data` on 2026-12-18 09:14 from the v1 folder, with copies: no.
v2 runs only dry runs here: PAUSE is set.

## Copied
| Folder | Files | Size |
...

## Left out
### Strict projects (whole folders)
- lab\<slug>\  (strict project <name>)
### Data rules
- <path>  (<rule>)
### Runtime and caches
- state\lock.json ...
- 312 files in node_modules, .build-cache, virtual environments and __pycache__ (folders listed)
```

Paths are relative to the copy. A skipped folder is one line, not one per file. Every skip has its
reason.

### Tests of step 03

On a fake v1 root built by the test in a temporary folder, with: `ideas\` with a `.git` folder holding
a read-only object file, `projects\a\` and `projects\s\`, a normal project `a` and a strict project `s`
in `projects.toml` (each with a folder of its own in the temporary tree, `s`'s with
`.claude\settings.json` deny rules and `.claude_audits\config.json` `never_read`), `lab\` items for
both, `lab\s-requests\`, `copies\a\` and `copies\s\`, a `rules.json` with `never_read`, `.mat`, `.gcf`,
`.csv` files, every runtime file of the list, `state\phone\key`, a `node_modules\`, a virtual
environment, a `*.tmp`, and (where the test can make one) a symbolic link pointing out of the tree.

- The source is never written: every file's bytes, size and `st_mtime_ns`, and the list of names, are
  the same after the copy, and the run succeeds with the whole source made read-only.
- Each skip rule holds, one test each; `--with-copies` copies `copies\a\` but never `copies\s\`.
- What is copied is byte for byte the same, with its modification time; `.git` folders come whole
  (`git -C <copy>\ideas log` works, when git is there).
- `PAUSE` and `COPIED.md` are written, and `COPIED.md` names each skip with its reason.
- Running it twice replaces the copy (a file removed from the source is gone from the copy);
  a crash during the copy (patched to raise) leaves the earlier copy as it was.
- Each refusal: `--to` a non-empty folder without `COPIED.md`, `--to` the source or one of its data
  folders, `--from` without `runner\idle_runner.py`, v1's lock held by a live process.
- `flows\rules.py`: v1's `data_patterns` and `is_data` cases.

### Run once by hand

After the tests pass, the builder runs it once on the real data:
`python -m thinkerer copy-data --from C:\Projects\_claude --to C:\Projects\idea-thinkerer-v2\v2-data`
(from `v2\`), then checks that `git status` in the worktree shows nothing new from `v2-data\` (it is
ignored) and that `COPIED.md` exists. The report gives only the counts and the size, never file
names from the user's data. `v2-data\` is never committed.

**Done when** (PLAN): `v2-data\COPIED.md` lists what was copied and skipped; a test shows the source
is never written and every skip rule holds; all tests pass.

## Calls made in this brief (for the checker)

1. No default data root, and a guard against v1's root and its data folders (SPEC 3.1 gives only
   `THINKERER_DATA` and `local.toml`; `--data` comes from SPEC 4.6 and 9.5). A missing setting is an
   error, never a fall-back onto live data.
2. `config.py` loads and clamps in step 01; its settings overlay (`with_settings`) is added in step 15,
   in the same module, so SPEC 4.1's "then settings.json" holds once step 15 is done.
3. The clamp rules keep v1's numbers (keep lines Q023, Q025, Q052, Q053, Q084, Q092, Q093); finding 12
   is met by one named rule per kind, not by changing the numbers. Values from `config.toml` are now
   checked too (v1 used them unchecked).
4. `TASK_KINDS` keeps v1's 14 main-queue kind names, so the side-by-side comparison (SPEC 10) pairs
   kinds by name; `--only` also accepts `reply` (and `--soon` accepts `message`, exempt from
   `--force`/`--dry-run` when paired with `--only reply --target`) for SPEC 5.6's reply lane.
5. `read_json` returns the default for a wrong type, unlike v1; every caller in v1 checked the type
   anyway.
6. The temporary file of an atomic write has a unique name (v1 used `<name>.tmp`, which two writers
   could share).
7. `copy-data` reads the user's project folders only for their deny rules, as v1 does before each run;
   it treats a strict project's `projects\<name>\attachments\` as its work (skipped), and refuses to
   run while v1's pass holds its lock.
8. `rules.data_patterns`, `is_data`, `pattern_rules` and `_glob` move into `flows\rules.py` in step 03,
   copied from v1, so that copy-data and the later rules use one definition.
9. Commands not built yet exit with code 3, so a scheduled task pointed at v2 too early fails loudly.

## Checked by Gemini 4 Neon (2026-12-18)
- Step 01 `__main__.py` contradicted SPEC 5.6 (`pass --soon message --only reply --target ...` without `--force`): added `message` to `--soon`, accepted `reply` in `--only` alongside v1's 14 `TASK_KINDS`, exempted `--soon message --only reply --target NAME` (with no other manual-only flags) from `NEEDS_FORCE_OR_DRY_RUN`, and added a test case.
- Step 01 `config.py` `clamp(kind, value)` couldn't enforce two ranges under one kind and omitted `[quota] period` and `gemini_effort.check`: split out `window_percent` (0–1000 for `change.ask_above`) and `positive_count` (≥ 1), added `period` (`day`/`night`), added `gemini_effort.check = "high"` (from v1 `players.DEFAULT_GEMINI_EFFORT`), rejected `bool` and non-finite floats across all numeric kinds, handled non-table section values safely, and exposed `whole()` so Settings (step 69) can still store `100` for Q083 while `window_cap` clamps runtime config to 97.
- Step 01 `context.py`: added `runner` to the refused subfolders of a v1 root, exposed `check_data_root` for `copy-data` to reuse (comparing resolved paths by whole parts, case-insensitive on Windows), and defaulted `env` to `None` (reading `os.environ` at call time).
- Step 01 meta tests: `test_privacy.py` now requires a dotted domain for emails (so v1's tracked `idle-runner@localhost`/`t@localhost` don't fail), checks any drive letter in WSL paths, skips unstaged deletions, and builds synthetic test strings dynamically so it doesn't fail on itself; `test_features.py` collects IDs from both `v2\tests\` and `v2\checks\` (no `"check script"` tag exists in `FEATURES.md`), matches 2- or 3-digit step numbers (`01`–`105`, so step `104`/`E35` isn't missed), and reads only the text before `Dropped with the user's yes` while ignoring `drop` rows.
- Step 02 `store\files.py`: fixed the `write_text`/`write_doc` contradiction (`write_text(path, text)` now takes no `newline` and writes verbatim UTF-8 bytes; `write_doc` normalizes `\r\n`/`\n` before calling `write_text` so no bare `\n` or `\r\r\n` can occur); hardened `safe(root, rel)` to refuse `.`, drive-less rooted paths (`\foo`, `/foo`), `\x00`, and Windows reserved names (`CON`, `NUL`, etc.), checking links under resolved `root`; hardened `lock` to create `path.parent`, use a per-acquisition `token` (checked on release) and unique `.stale` rename, and support `timeout=0`.
- Step 03 `copy-data`: fixed `lab\<slug>\rules.json` path (v1 nests `never_read` and `privacy` under `"rules"`, matched relative to `app\`/`repo\` too, and `rules.privacy == "strict"` skips the work item whole); matched strict/project work by both `item.json`'s `project` and `home`, case-insensitively on Windows; tolerated missing optional top-level folders or `projects.toml`; and replaced delete-then-rename with a crash-safe rename-to-`.old`, rename-`.partial`-into-place (rolling back on failure), then delete-`.old` swap.

## Reviewed by Claude (2026-12-18)
- Gemini's changes hold against v1 (`rules.json` nests under `"rules"`, `gemini_effort.check` is in
  `players.DEFAULT_GEMINI_EFFORT` but not in `config.DEFAULTS`) and SPEC 5.6 (the reply lane's command).
- `<to>.partial` and `<to>.old` sit beside `v2-data\` in the worktree and weren't git-ignored, so a
  crashed copy could be committed: step 01 adds `v2-data.partial/` and `v2-data.old/` to `.gitignore`.
- The crash-safe swap could still lose the earlier copy: a crash between the two renames leaves only
  `<to>.old`, which the next run removed first. It now renames `<to>.old` back when `--to` is missing.
