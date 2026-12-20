# Brief for group G3: the engine (steps 14–30)

Written for the builder of each step (Claude Sonnet; Opus on a retry) and for Gemini, who checks this
brief and its acceptance tests before any step starts (RECIPE 4.2e). It follows **build recipe version
1.1** (`v2\RECIPE.md`), `v2\PLAN.md` G3 and `v2\SPEC.md` sections 4.3, 5.1–5.5, 5.11, 6 and 12. Where
this brief and SPEC.md disagree, SPEC.md wins and the step's report says so; the two places where the
brief settles something SPEC leaves open are in "Calls made in this brief" at the end.

**What G3 makes:** `v2\thinkerer\engine\`: usage readings, the quota rules, the gates, the user's
activity, Ubuntu, phase descriptors, the queue and its players, the run watcher, Claude and agy runs,
shared starts, the pass, and the engine's face for the web; plus `v2\hooks\` and the Windows tasks.
Flows don't exist yet (G4 on), so everything a flow will give the engine is a parameter here, and the
tests pass fakes. About 102% of a 5-hour window: 4 + 7 + 5 + 7 + 7 + 4 + 7 + 6 + 6 + 6 + 7 + 7 + 5 + 7
+ 6 + 5 + 6.

## Rules for every step of G3

The process is RECIPE.md's (4.3: read, tests first, acceptance tests, green, report, commit; section 5:
the gates; 6.3: acceptance tests). G1's and G2's rules hold unchanged (`G1-brief.md` and `G2-brief.md`,
"Rules for every step": typed under `mypy --strict`, every write through `store.files`, text keeps its
bytes, read-modify-write takes a lock, functions for lines pinned later name only this step's lines, no
module-level paths). In addition:

- **Acceptance tests are already written** (RECIPE 6): `v2\tests\acceptance\test_stepNN.py`, one per
  step, listed with their hashes in `v2\tests\acceptance\MANIFEST.json`. Each skips until its step's
  `v2\steps\NN-report.md` exists. The builder never changes them or the manifest. Write the report
  first, as a stub, run the step's acceptance file directly
  (`python -m unittest acceptance.test_stepNN` from `v2\tests\`): at least one test runs, none skips,
  all pass. If one is wrong, stop and say why in the final message (RECIPE 6.3).
- **Layers.** `engine` imports `context`, `config`, `store` and itself; never `flows` or `web`. What a
  flow gives the engine (its tasks, its phases, its upkeep, its half-done approvals) comes in as a
  parameter: `queue.TaskSource` (step 21), `phases.Registry` (step 20), `trigger.Hooks` (step 27).
- **Decisions are pure.** Every function that decides (usage, quota, decide, watch, queue's ordering
  and players) takes `now` and its inputs, and reads no file, clock or environment. Only `claude`,
  `agy`, `activity`, `wsl`, `bases`, `trigger`, `api` and `schedule` touch processes, sockets, the
  home folder or the PC.
- **Tests never touch the outside world:** no real `claude`, `agy`, `wsl.exe`, PowerShell, scheduled
  task, network, `~\.claude`, `~\.gemini`, desktop or `C:\Projects\_claude`. Each such call goes
  through a parameter with a working default (`popen`, `run`, `connect`, `roots`, `home`, `hooks_file`,
  `ps`, `exe`) that the tests replace with a fake: a fake `claude` or `agy` is a small Python script the
  test writes and runs with `sys.executable`.
- **v1 keeps working beside v2** (SPEC 10). Nothing in G3 installs anything: no hook goes into
  `~\.claude\settings.json` or `~\.gemini\config\hooks.json`, no scheduled task and no shortcut is
  made (that comes with the switch). Every name v2 will install later differs from v1's (call 3).
- **v1's words stay.** Decision reasons, run stops and notes are v1's word for word, since the shadow
  comparison of SPEC 10 compares them. A step that adds a new rule says its new sentence in the brief
  (Run now, the environment check).
- **Numbers read from a file or a stream** (RECIPE 8.1) are accepted only when finite, not a bool and in
  range; anything else is missing. Times are accepted in `(0, store.runs.LATEST]`.
- **Caches are remade, not set aside.** `state\usage.json`, `gemini_usage.json`, `ubuntu.json`,
  `heartbeat` and `env_checks.json` hold nothing but the last reading, remade every few minutes: a
  broken one reads as missing and the next reading overwrites it (call 2). Records that are kept
  (`runs.json`, `settings.json`, `item.json`) keep G2's rule: set aside, never overwritten.
- **Clocks** (RECIPE 8.6). A pure function takes `now`. The pass uses `ctx.clock()`. A running
  process is watched with the real clock (`time.time()`), since its life is real time; so is every
  file time (`test_clocks`).

## Step 14: Usage readings (about 4%)

Pins: **Q035–Q038, Q063**. Module: `v2\thinkerer\engine\usage.py` (about 200 lines), and
`engine\__init__.py` (empty). Read: v1 `runner\usage.py`, `runner\hooks\statusline.py`,
`runner\claude_run.py` (`fresh`), and `runner\tests\test_gate_usage.py: UsageTests`.

```python
@dataclass(frozen=True)
class Window:
    util: float          # percent used, 0-1000 (over 100: over the limit)
    resets_at: float     # epoch seconds
    status: str = ""

@dataclass(frozen=True)
class Reading:
    five_hour: Window | None
    seven_day: Window | None
    at: float            # when it was taken
    source: str = ""     # "probe", "run:<id>" or "chat"

SAME = 120
THROTTLE = 30
def parse_event(msg: Any, at: float, source: str) -> Reading | None           # Q035
def merge(old: Reading | None, new: Reading) -> Reading                         # Q036, Q037
def fresh(window: Window | None, now: float) -> Window | None                   # Q063
def age(reading: Reading | None, now: float) -> float | None
def to_dict(r: Reading) -> dict[str, Any]
def from_dict(d: Any) -> Reading | None
def path(state: Path) -> Path                                                   # <state>\usage.json
def load(state: Path) -> Reading | None
def save(state: Path, r: Reading, *, timeout: float = 10.0) -> Reading          # merged with the saved one
def status_line(text: str, state: Path, now: float, env: Mapping[str, str]) -> str   # Q038
```

- `parse_event`, `merge`, `fresh`, `to_dict`, `from_dict`: v1's rules exactly. A window's
  `utilization` and `resetsAt` must be numbers (a bool, NaN, Infinity or a string is refused) with
  `0 <= util <= 10` (×100 gives 0–1000) and a reset in `(0, LATEST]`; a window that breaks this is
  `None`. `from_dict` and `status_line` (`used_percentage`) apply the same finite/non-bool check with
  `0 <= util <= 1000` (already in percent) and reset in `(0, LATEST]`; `from_dict` gives `None` for
  any other shape.
- **The functions take the state folder, not a `Context`**, so the status line hook (step 29) can call
  them without loading the config. `save` holds `files.lock(state / "locks" / "usage.lock",
  stale_after=60, timeout=timeout)` (the same file as `ctx.lock("usage")`) across reading the saved
  reading, merging and writing it, so a run, a probe and the status line never lose each other's
  readings. A broken `usage.json` counts as no reading and is overwritten.
- **`status_line`** (the hook's body; v1's `statusline.main`): `text` is Claude Code's status line
  JSON. It reads only `rate_limits.five_hour` and `rate_limits.seven_day` (`used_percentage`,
  `resets_at`), never the folder, session or model. It saves `Reading(five, seven, now, "chat")`
  unless the same numbers were saved less than `THROTTLE` seconds ago, or `env` has `IDLE_RUNNER`;
  it returns `"5-hour 42% (resets 14:05)"` and `"week 12.5%"` joined by `" · "` (local time), or `""`
  when there are no limits. It never raises: broken JSON returns `""`, and a lock it can't get
  within 1 second skips the save (the status bar must never wait).

**Silent questions.** 1: broken `usage.json` reads as none (call 2); bad numbers as above. 2: the
status line's other fields are ignored, and its input is at most what Claude Code sends (not read
from disk). 3: two readings are of one window when their reset times differ by at most `SAME` seconds
(v1: `new.resets_at > old.resets_at + SAME` is a later window); util is in percent. 4: `save` merges, never replaces. 5: the usage lock, across processes. 6:
`now` given; a reading from before a sleep through the reset is dropped by `fresh`. 7: atomic write
with retries (`files.write_json`). 8, 12, 13: n/a. 9: v1's `usage.json` shape unchanged (SPEC 3.4).
10: n/a (no network). 11: a failed save leaves the old file. 14: only the usage numbers are stored.

### Tests of step 14

v1's `UsageTests`, all of them, plus: a NaN, a bool and a string utilization give no window; a
broken `usage.json` loads as `None` and `save` overwrites it; two threads saving readings of one window
keep the higher (real clock, repeated 20 times in the test); the status line with `IDLE_RUNNER` shows
the line and saves nothing.

**Done when** (PLAN): v1's usage tests' cases pass; all tests pass.

## Step 15: Claude's limits (about 7%)

Pins: **F003, Q022–Q026, Q052–Q055, Q060, Q067–Q068, Q083–Q084, Q092–Q093**. Module:
`v2\thinkerer\engine\quota.py` (first part, about 300 lines). Read: v1 `runner\config.py` (`right_now`,
`night_hours`, `period_at`, `period_settings`, `apply_settings`), `runner\decide.py` (`line_end` to
`pace_name`), `runner\idle_runner.py` (`is_own_window`, `remember_own_window`, `run_config`),
`runner\webui.py` (`week_card`, `week_bar_html`, `change_limits`, `cap_row`, `week_choice`), and the
tests `test_decide: DecideTests` (the pace and Right now cases), `test_lab: PlanExecuteTests`
(`test_turbo_settings_and_the_limits_of_a_run`, `test_own_window_bookkeeping`,
`test_day_and_night_choices`), `test_webui: WeekCardTests`, `HttpTests.test_turbo_choice_*`,
`test_right_now_over_the_defaults`, `test_where_the_weekly_line_ends`.

```python
WEEK = 7 * 24 * 3600
DAY = 24 * 3600
MAX_EARLY_END = 12 * 3600
NIGHT_HOURS = ("23:00", "08:00")
CAP_CHOICES = ((30, "30%: leaves 70% for you"), (80, "80%: leaves 20%"), (100, "All of it"))   # Q083
WEEK_CHOICES = ((98, "98%: nearly all of it"), (90, "90%: keeps the last 10% for you"))         # Q093
def night_hours(settings: Any) -> tuple[str, str]                         # Q054
def period_at(settings: Any, now: float) -> str                           # Q054: "day" or "night"
def period_settings(settings: Any, period: str) -> dict[str, Any]          # Q055
def right_now(settings: Any, now: float) -> dict[str, Any] | None          # Q024
def apply_settings(cfg: Config, settings: Any, now: float) -> Config       # F003, Q023-Q025, Q052, Q055, Q084
def line_end(q: Mapping[str, Any], resets_at: float) -> float              # Q022, Q068
def pace_line(q: Mapping[str, Any], resets_at: float, now: float) -> float # Q022, Q026
def pace_reaches(q: Mapping[str, Any], resets_at: float, p: float) -> float
def pace_rate(q: Mapping[str, Any], resets_at: float) -> float
def pace_name(q: Mapping[str, Any]) -> str                                 # Q026
def run_config(cfg: Config, own: bool) -> Config                           # Q053
def is_own_window(reading: Reading | None, own: Sequence[float], now: float) -> bool   # Q060
def limit_value(kind: str, value: Any) -> int | None                       # Q083, Q092, Q093
def week_rows(q: Mapping[str, Any], seven: Window | None, now: float) -> list[dict[str, Any]]   # Q067, Q068
def run_now_on(run_now: dict[str, Any] | None, reading: Reading | None, now: float) -> bool
```

- **v1's rules exactly,** with `now` always given. When applied (`apply_settings`, `player_limits`),
  cap and ceiling values go through `config.clamp("window_cap", ...)` and
  `config.clamp("week_ceiling", ...)`, the one place a limit is judged (finding 12), so a cap of 100
  applies as 97 (Q025, Q084) and "55.5", `True`, 5, 101 and text fall back (Q052).
  `limit_value("window_cap" | "week_ceiling", value)` is the page's parser for saving a choice:
  `"window_cap"` uses `config.whole(value, config.CAP_MIN, 100)` (so `100` stays `100`, "All of it",
  when saved in `settings.json`, while `apply_settings` clamps it to 97), and `"week_ceiling"` uses
  `config.clamp("week_ceiling", value)` (10–98); `None` means the page answers `err=budget` (Q092,
  Q093; the web step builds the page).
- **`apply_settings` never changes `cfg`** (F003): it returns a deep copy (a `Config`, keeping
  `.problems`) with `quota["period"]`, `quota["night"]` and, while Right now applies,
  `quota["right_now"] = True`. `run_config(cfg, False)` returns `cfg` itself (Q053).
- **`line_end` and `period_at` use local time** (`time.localtime`), as v1. A night that holds a
  daylight-saving change can be an hour off on that one night; that is accepted (SPEC 5.2 keeps v1's
  rules).
- **`week_rows`** is the week card's content as plain data, for the web view (step 66) to draw: v1's
  rows and words (Q067: "you are here: N% used", one row per further percent with the time it opens,
  the resume time marked `"bold": True`, "99–100%: idle runs never use this", the rows below the use
  collapsed into "0–N%: used", "pace line now (x%)"; Q068: the last row says "as your night begins"
  when the line ends before the reset, else "at the reset"). Each row is `{"text": str, "at": float |
  None, "bold": bool}`; with no week reading it returns `[]`.
- **Run now** (SPEC 5.2; `state\run_now.json` from step 11): `run_now_on` is True while the file
  exists and either `until` is `None` and the reading shows an active 5-hour window, or `now < until`.
  So Run now ends at the window's reset (PLAN 15).

**Silent questions.** 1: settings values of any type; bad ones fall back to the config's value; a
`right_now` that isn't a dict, or with bad numbers, is off; a non-numeric, bool or non-finite `until`
is "no end" in `right_now` and treated as invalid/off in `run_now_on`. 2: n/a.
3: caps are whole numbers 10–100 ("at most"); the line reaches the ceiling at `line_end` and stays; a
reset "inside the night" is `start <= t < end` (or across midnight); at most 12 hours early. 4: pure.
5: n/a (pure). 6: local time for nights; DST as above. 7–8: n/a. 9: `settings.json` keys as v1
(`own_window_cap`, `night_own_window_cap`, `night_start`, `night_end`, `weekly_ceiling`,
`right_now`). 10–14: n/a.

### Tests of step 15

v1's cases named in "Read", including the night that holds the reset (a reset at 01:00 local with
nights from 23:00 ends the line at 23:00 the evening before; a reset at 12:00 ends it at the reset; a
night choice that applies only at night). Local times are built with `time.mktime` so the tests pass in
any time zone. `apply_settings` leaves `cfg` equal to a deep copy taken before.

**Done when** (PLAN): v1's pace and cap cases pass; Run now ends at the reset; all tests pass.

## Step 16: Other players' limits (about 5%)

Pins: **G001, G002, G007, G023–G025**. Module: `engine\quota.py` (second part; about 500 lines in all).
Read: v1 `runner\config.py` (`player_limits`), `runner\decide.py` (`quota_gate`), `runner\gemini.py`
(`epoch`, `parse_group`, `parse_quota`, `group_of`, `fresh_quota`, `QUOTA_EVERY`), `runner\players.py`
(`claude_low`), and the tests `test_decide: DecideTests.test_gemini_limits_like_claudes`,
`test_gemini: QuotaTests`, `test_players: PickTests.test_gemini_when_low`.

```python
PLAYER_NAMES = {"gemini": "Gemini", "agy_claude": "Claude in Antigravity"}
QUOTA_EVERY = 600
def player_limits(cfg: Config, settings: Any, player: str, now: float) -> dict[str, Any]   # G001
def quota_gate(group: dict[str, Any] | None, lim: Mapping[str, Any], now: float, name: str,
               force: bool = False) -> str | None                                     # G002
def parse_group(group: dict[str, Any]) -> dict[str, Any]                              # G023
def parse_quota(text: str, now: float) -> dict[str, Any] | None                       # G023, G024
def group_of(reading: dict[str, Any] | None, player: str) -> dict[str, Any] | None    # G024
def fresh_quota(state: Path, now: float, read: Callable[[], str | None]) -> dict[str, Any] | None  # G025
def claude_low(reading: Reading | None, cfg: Config, now: float) -> str | None        # G007
```

- v1's rules and sentences exactly. `fresh_quota` reads `<state>\gemini_usage.json` and returns it
  while `now - at < QUOTA_EVERY`; otherwise it calls `read()` (the text of `agy usage --json`; step 25
  gives the real reader), parses it, saves it under `files.lock(state / "locks" / "gemini-usage.lock")`
  and returns it; when `read()` gives `None` or text that doesn't parse, it returns the saved reading
  if any (however old) and otherwise `None`. **Call 4:** v1 returned `None` there, so a Gemini job
  waited; an old reading is safer than none only because its windows still carry their reset times,
  and `quota_gate` ignores a window whose reset has passed. A saved reading over a week old is never
  used: then it is `None`.
- `parse_quota` / `parse_group`: `remaining_fraction` must be a finite, non-bool number in `[0, 1]`
  and `reset_time` a valid ISO time in `(0, LATEST]`; a bucket that breaks this is skipped (RECIPE
  8.1). In `fresh_quota`, a saved `gemini_usage.json` whose `at` is not a finite, non-bool number in
  `(0, LATEST]` is treated as broken (`None`), so `Infinity` can never look forever fresh.
- `claude_low` is the rule behind "low" (G007): step 21's `pick` uses it.

**Silent questions.** 1: broken `gemini_usage.json` reads as none (call 2); broken `agy usage` text
gives no new reading. 2: agy's output is read as JSON only, never run. 3: `>=` the cap or ceiling waits;
`< min_minutes_left` waits; `QUOTA_EVERY` is "younger than" (`<`). 4: each read replaces the saved one.
5: the gemini-usage lock. 6: `now` given; ISO times with `Z` are UTC. 7: atomic write. 8: n/a. 9: v1's
`gemini_usage.json` shape. 10: offline means `read()` gives `None`. 11: a failed save keeps the old
file. 12–13: n/a. 14: only the quota numbers and the group's model names are stored.

### Tests of step 16

v1's cases named in "Read", plus: an old saved reading is used when agy can't answer; one over a week
old is not; a bucket with `"remaining_fraction": NaN` is skipped.

**Done when** (PLAN): v1's player limit cases pass; all tests pass.

## Step 17: The gates (about 7%)

Pins: **Q012–Q021, Q027, Q028**. Module: `v2\thinkerer\engine\decide.py` (first part, about 300
lines). Read: v1 `runner\decide.py` (`Task`, `Decision`, `Snapshot`, `decide`), `runner\idle_runner.py`
(`decision_to_dict`, `decision_from_dict`), SPEC 5.2 and 5.3, and `test_decide: DecideTests`.

```python
WINDOW = 5 * 3600

@dataclass
class Task:
    kind: str                     # v1's task kinds (__main__.TASK_KINDS), or "reply"
    title: str
    cost: float                   # % of a 5-hour window
    band: int = 0                 # SPEC 5.3's band, 1-12
    target: str = ""              # what --target names
    app: str | None = None
    work: str | None = None
    phase: str | None = None      # the Phase's name (step 20)
    step: int = 0
    privacy: str = "normal"       # "normal" or "strict": from the flow's rules
    keep_going: bool = False      # a "build the whole project" item
    last_at: float = 0.0          # its work's last run, for taking turns
    player: str = "claude"        # "claude", "gemini", "agy_claude" or "skip" (step 21)
    player_why: str = ""
    data: dict[str, Any] = field(default_factory=dict)

@dataclass
class Decision:
    action: str                   # "skip", "probe" or "run"
    reasons: list[str]
    task: Task | None = None
    bypassed: list[str] = field(default_factory=list)
    starts_window: bool = False

@dataclass
class Snapshot:
    now: float
    reading: Reading | None
    heartbeat: float | None       # the user's last Claude Code activity
    tasks: list[Task]
    paused: bool = False
    locked: bool = False
    probed: bool = False
    force: bool = False
    keep_going: bool = False
    may_start_window: bool = False
    own_window: bool = False
    run_now: bool = False

def minutes(seconds: float) -> str                                   # v1's common.minutes, word for word
def decide(s: Snapshot, cfg: Mapping[str, Any]) -> Decision          # Q012-Q021, Q027, Q028
def to_dict(d: Decision) -> dict[str, Any]
def from_dict(d: Any) -> Decision | None
```

- **`decide` is v1's, gate by gate, with v1's sentences,** for the parts this step pins: the lock, PAUSE,
  "no active 5-hour window (idle runs never start one)", too close to the reset (even forced), the spend
  zone, the user active, the wrap-up point, "rejected", a stale reading's one probe, no 7-day reading,
  the ceiling (even forced), the pace line, and the first task that fits under the headroom (else the
  cheapest is named). Step 18 adds what happens with no active window, the chat probe and the rest.
- **Run now** (SPEC 5.2) is part of the gates: with `s.run_now`, the spend zone and the user-active
  gates are bypassed as for a keep-going build, and `bypassed` gets `"Run now: spend zone"` and `"Run
  now: you are active"` (the new sentences) unless `s.force` is also set (then `force` wins, giving
  `"spend zone"` and `"you are active"`, as with `keep_going`). Every other gate holds.
- `to_dict`/`from_dict` keep `state\last_decision.json` in v1's shape (`action`, `reasons`, `task`
  with `kind`, `title`, `cost`, `bypassed`, `starts_window`), plus the task's `target`, `app`, `work`
  and `phase`. `from_dict` gives `None` for anything it can't read (including a non-finite or bool
  `cost`).

**Silent questions.** 1: a broken `last_decision.json` reads as none. 2–3: v1's comparisons exactly
(`left < min_minutes_left`, `left > spend_zone`, `now - heartbeat < user_idle`, `util >= limit`, `cost
<= headroom`). 4: pure. 5: n/a. 6: `s.now` only. 7–14: n/a.

### Tests of step 17

Each gate of SPEC 5.2 is one test named by its Q line (PLAN 17), with v1's `DecideTests` cases; plus Run
now's two bypasses and a Run now pass still stopped by the wrap-up point and the ceiling.

**Done when** (PLAN): each gate of SPEC 5.2 is one test named by its Q line; all tests pass.

## Step 18: Windows and probes (about 7%)

Pins: **G013, Q004–Q011**. Module: `engine\decide.py` (second part; about 450 lines in all). Read: v1
`runner\decide.py` (`decide`'s window block, `decide_all`, `is_other_player`, `decide_with_players`,
`chat_probe`), and `test_decide: DecideTests`, `test_players: GateAndRoutingTests.
test_gemini_job_leaves_claudes_gates`.

```python
CHAT_PROBE_SLACK = 120
def chat_probe(s: Snapshot, q: Mapping[str, Any]) -> Decision | None    # Q011
def decide_all(s: Snapshot, cfg: Mapping[str, Any]) -> Decision          # Q004, Q005
def is_other_player(task: Task) -> bool
def decide_with_players(s: Snapshot, cfg: Mapping[str, Any]) -> Decision  # G013
```

- v1's code and sentences exactly: activity after the last known reset (and less than `WINDOW` old)
  probes once (Q007, Q009, Q010); a keep-going build with the switch on probes to start a window unless
  the week is at its pace line (Q005); in a window idle runs started the cap is `own_window_cap`, except
  forced (Q006); no window, no probe, ever, otherwise (Q008); the chat probe (Q011); `decide_all`'s
  second chance for keep-going builds (Q004: the tasks with `keep_going`); a Gemini or agy job leaves Claude's gates but not PAUSE or
  the lock (G013). `is_other_player` reads `task.player` and is True only for `("gemini", "agy_claude")`
  (never `"claude"`, `"skip"` or `""`).

**Silent questions.** 1–2: n/a. 3: v1's (`s.now - s.heartbeat < WINDOW`; `age < every*60 - SLACK`
skips the chat probe). 4: a probe that gave no reading isn't repeated in the same pass (`probed`). 5:
n/a. 6: `s.now` only. 7–14: n/a.

### Tests of step 18

v1's `DecideTests` window and probe cases and `test_gemini_job_leaves_claudes_gates`.

**Done when** (PLAN): v1's decide tests' cases pass; all tests pass.

## Step 19: The user's activity (about 4%)

Pins: **Q043, Q044, Q047, Z12, Z19**. Modules: `v2\thinkerer\engine\activity.py` (about 250 lines) and
`v2\thinkerer\engine\wsl.py` (first part, about 150 lines). Read: v1 `runner\claude_run.py`
(`read_heartbeat`, `transcript_folder`, `IDLE_FOLDERS`, `is_idle_folder`, `transcript_roots`,
`newest_transcript`, `last_activity`, `saved_transcripts`, `drop_transcript`, `online`), `runner\common.py`
(`find_claude`), `runner\wsl.py` (`distro`, `to_linux`, `wsl_bash`, `command`, `stop_runs`,
`transcripts_root`), SPEC 9.5's "Transcript folders" row, and the tests `test_phase4: ActivityTests`,
`test_wsl: CommandTests.test_base_conversations_are_found_on_both_sides`.

```python
# activity.py
def read_heartbeat(ctx: Context) -> float | None                     # <data>\state\heartbeat
def transcript_folder(cwd: Path | str) -> str
def run_prefixes(ctx: Context) -> tuple[str, ...]                    # v2's own run folders
def skipped_prefixes(ctx: Context) -> tuple[str, ...]                # run_prefixes + v1's while side by side
def default_roots(ctx: Context, *, home: Path | None = None) -> list[Path]
def newest_transcript(ctx: Context, roots: Sequence[Path] | None = None) -> float | None   # Q043, Q044
def last_activity(ctx: Context, roots: Sequence[Path] | None = None) -> float | None
def saved_transcripts(ctx: Context, session_id: str, roots: Sequence[Path] | None = None) -> list[Path]  # Q044
def drop_transcript(ctx: Context, session_id: str, roots: Sequence[Path] | None = None) -> None          # Q044
def online(timeout: float = 5.0, *, env: Mapping[str, str] | None = None,
           connect: Callable[..., Any] = socket.create_connection) -> bool                 # Z12
def find_claude(home: Path | None = None) -> Path | None                                    # Z19

# wsl.py (step 24 adds the readiness check)
DEFAULT_DISTRO = "Ubuntu-24.04"
NETWORK_OPEN = {"allowedDomains": ["*"]}
LOGIN_ERROR: re.Pattern[str]                                                                # v1's (used by step 23)
def distro(cfg: Mapping[str, Any] | None) -> str
def to_linux(path: Path | str) -> str
def bash(script: str, cfg: Mapping[str, Any] | None, *, user: str | None = None, timeout: float = 120,
         run: Callable[..., subprocess.CompletedProcess[bytes]] = subprocess.run) -> subprocess.CompletedProcess[bytes]
def command(st: Mapping[str, Any], cwd: Path, args: list[str]) -> list[str]
def stop_runs(st: Mapping[str, Any], marker: str, *, run: Callable[..., Any] = subprocess.run) -> None
def transcripts_root(st: Mapping[str, Any]) -> Path | None                                  # Q047
```

- **Whose runs are skipped as activity** (SPEC 9.5): `run_prefixes` is `transcript_folder(ctx.projects_dir)
  + "-"` and `transcript_folder(to_linux(ctx.projects_dir)) + "-"` (Windows' and Ubuntu's names for v2's
  work folders). `skipped_prefixes` adds v1's `lab` prefixes while side by side: when `v2\local.toml` has
  `v1_root = "<v1 folder>"` (git-ignored, so no path of the user's is in the repository), its `lab`
  folder's two prefixes are added. Prefixes compare case-insensitively.
- **Only v2's own transcripts are ever deleted** (Q044, call 5): `saved_transcripts` and
  `drop_transcript` look only in folders matching `run_prefixes`, never v1's and never the user's;
  session ids must match v1's `SESSION_RE`. Deleting uses `files.unlink` and, for the extras folder,
  `shutil.rmtree` (skipping links).
- **The home folder is looked up at call time** (`Path.home()` inside `default_roots` and
  `find_claude`), never at import; the tests pass `roots` and `home`. `default_roots` is
  `~\.claude\projects` plus `wsl.transcripts_root(<state\ubuntu.json>)` when Ubuntu's home is known.
- `newest_transcript` reads file times only, never contents (v1). `online` is v1's: any HTTPS proxy
  in `env` counts as online; else one TCP connection to `api.anthropic.com:443`, nothing sent.
- `wsl.bash` passes the script on stdin (no quoting), as v1 and CLAUDE.md's "a script, not inline
  commands" ask; `command` and `stop_runs` are v1's.

**Silent questions.** 1: a heartbeat file that is empty, broken or not a finite time reads as none; an
unreadable transcript is skipped. 2: a session id like `../x` is refused; file names under the
transcript roots are never joined from input. 3: prefixes compare case-insensitively. 4: dropping a
missing transcript does nothing. 5: n/a. 6: file times against nothing here; callers compare them with
real time. 7: deletes retry (`files.unlink`); links aren't followed. 8: n/a. 9: `local.toml`'s new
optional key `v1_root`. 10: `online` answers offline in at most `timeout` seconds. 11: a failed delete
leaves the file; the next settle tries again. 12–13: n/a. 14: transcripts are never read, only their
times; nothing leaves the PC but one TCP handshake.

### Tests of step 19

v1's `ActivityTests` and `test_base_conversations_are_found_on_both_sides`, with v2's prefixes; a v1
lab folder (from `v1_root`) is skipped as activity but its transcript is never dropped; a user's own
folder holding the same session id is never dropped; `online` with a proxy and with a refused
connection (a fake `connect`); `find_claude` in a fake home.

**Done when** (PLAN): v2's run folders never count as the user's activity; all tests pass.

## Step 20: Phase descriptors (about 7%)

Pins: **F004, F007, F008, R035, R036, S004, S010, S037**. Module: `v2\thinkerer\engine\phases.py`
(about 400 lines), and `v2\prompts\` (v1's templates). Read: SPEC 5.4; v1 `runner\claude_run.py`
(`RunSpec`, `RunResult`), `runner\idle_runner.py` (`render_prompt`, `app_principles`, `lab_protected`,
`execute_model`, `CHECKPOINT_UNRUN`), `runner\prompts\` (every file), and the tests `test_commands:
PromptTests`, `test_phase4: PromptTests`, `test_lab: PlanExecuteTests.test_steps_run_on_sonnet_and_retry_on_opus,
test_plan_outline_and_brief_runs_use_their_settings, GuideBookTests.test_other_runs_cannot_touch_the_guide`,
`test_buildenv: CopyTests.test_runs_never_change_the_build_files`, `test_calls: InvestigateTests.
test_no_run_writes_either_file`.

```python
@dataclass
class RunSpec:                    # v1's fields exactly, plus:
    ...
    lane: str = "main"            # "main" or "reply": which current_*.json it writes (store.runs)

@dataclass
class RunResult:                  # v1's fields exactly, plus:
    ...
    player: str = "claude"        # who ran it: "claude", "gemini" or "agy_claude"

@dataclass(frozen=True)
class Settled:                    # SPEC 5.4
    ok: bool
    note: str = ""
    stage: str | None = None      # the work's new stage, if it changed
    kept: tuple[str, ...] = ()    # files kept

@dataclass(frozen=True)
class RunSetup:                   # what a phase's run needs besides its prompt and lists
    cwd: Path
    tools: list[str]
    deny: list[str] = field(default_factory=list)
    allow: list[str] = field(default_factory=list)
    shell_allow: list[str] = field(default_factory=list)
    add_dirs: list[Path] = field(default_factory=list)
    shell: bool = False
    ubuntu: bool = False
    network: dict[str, Any] = field(default_factory=dict)
    env_file: str = ""
    plugin_dir: Path | None = None
    work_dir: Path | None = None  # the work folder whose files are protected (None: no work item)
    workdir: Path | None = None   # its code folder (app\ or repo\)
    may_write: tuple[str, ...] = ()   # protected names this run writes (GUIDE.md, CHANGE.md, ...)
    design: bool = False
    map_ok: bool = False

@dataclass(frozen=True)
class Phase:                      # SPEC 5.4, with the callables taking the task (call 1)
    name: str
    flow: str
    job: str | None               # the players' job (step 21)
    role: str                     # the [models] and [effort] key
    cost_key: str                 # the [costs] key, stored on the run record (E20)
    setup: Callable[[Context, Task], RunSetup]
    prompt: Callable[[Context, Task], str]
    writable: Callable[[Context, Task], list[str]]
    wrap_up_writable: Callable[[Context, Task], list[str]]
    settle: Callable[[Context, Task, RunResult], Settled]
    tries_key: Callable[[Task], str]
    cost: Callable[[Context, Task], float] | None = None   # None: [costs][cost_key]
    due: Callable[[Work], bool] | None = None              # build phases: is it next for this work?
    checks: str | None = None     # "plan", "brief", "final", "unstuck": the other family checks it

class Registry:
    def register(self, phase: Phase) -> None     # ValueError for a name already registered
    def get(self, name: str) -> Phase            # KeyError for an unknown name
    def names(self) -> list[str]
REGISTRY = Registry()             # the flows fill it (G4 on); tests make their own

PLACEHOLDERS: frozenset[str]      # v1's known list (test_phase4)
WRAP_UP_MESSAGE: str              # v1's
def render_prompt(ctx: Context, name: str, **values: str) -> str                  # F007, F008
def protected(work_dir: Path, workdir: Path, *, allow: Collection[str] = (), design: bool = False,
              map_ok: bool = False) -> list[str]                                  # S004, S010, S037
def model_for(cfg: Mapping[str, Any], role: str, failures: int) -> str            # R035
def effort_for(cfg: Mapping[str, Any], role: str) -> str | None                   # R036
def build_spec(ctx: Context, phase: Phase, task: Task, *, failures: int, model: str | None = None,
               effort: str | None = None, lane: str = "main") -> RunSpec
```

- **`v2\prompts\`** is v1's `runner\prompts\` copied byte for byte (every file), the starting point SPEC
  4.6 names; the flow steps reread and change their own templates later. F004's three texts are
  already in v1's files. `render_prompt` is v1's, reading `ctx.code / "prompts" / name`, with
  `rules` defaulting to `rules.md` plus the app principles (`<data>\ideas\app-principles.md`, as v1),
  `template` to `proposal_template.md`, and `ui_guide` to `ui_guide.md` when the template uses it.
  Every other value (`pictures` included) is the caller's. A missing value raises `ValueError` naming
  the missing ones (F007).
- **`protected`** is v1's `lab_protected` for a v2 work folder, with v1's file names (read them from
  v1's modules: `rules.RULES_FILE`, `attachments.ATTACH`, `lab.GUIDE_DIR`, `lab.MAP_DIR`,
  `investigate.NOTE`/`ANSWER`/`OLD`, `buildenv.protected`, `manual.*`, `lab.FORM*`, `maps.MAP`,
  `shots.*`, `council.REVIEW` and `.council\`), as absolute Windows paths with `\*` for a folder's
  contents. Two changes: the council's names stay protected (old work folders still hold them, D6),
  and **`players.json` is protected too** (call 6: a run must never change who does its jobs).
- **`build_spec`** makes the `RunSpec` in one place: kind from the task (`task.kind`, as v1); prompt, cwd, tools and the setup's rules
  from the phase; `writable` and `wrap_up_writable` from the phase; `protected` from the setup's work
  folder (none without one); model and effort from `model_for`/`effort_for` unless given (`--model`,
  `--effort`); `meta` holds `title`, `app`, `work`, `phase`, `step`, `cost_key`, `player`.
- `model_for` is v1's `execute_model` (role `execute` moves to `execute_retry` after a failed try;
  every other role keeps its model whatever the tries). `effort_for` is `[effort][role]`, `None` when
  the config has none.

**Silent questions.** 1: a missing template raises `FileNotFoundError` naming it; a missing
app-principles file adds nothing. 2: placeholder values are inserted as text, never rendered again (a
value holding `{{x}}` stays as it is). 3: n/a. 4: registering a name twice raises. 5: the registry is
filled at import, before any thread starts. 6: n/a. 7: protected paths are compared by the gate
case-insensitively (step 29). 8: prompts are UTF-8. 9–11: n/a (no writes). 12–13: n/a. 14: prompts
hold only what the caller passes; the protected list is what keeps runs off the user's records.

### Tests of step 20

v1's prompt tests on `v2\prompts\` (F004, F007, F008); a fake phase's `build_spec` for a step in a work
folder gives v1's protected list for the same folder plus `players.json` (PLAN 20); R035 and R036 from
v1's cases; S004, S010 and S037 from v1's protected-list cases.

**Done when** (PLAN): a fake phase produces v1's protected list for the same item; all tests pass.

## Step 21: The queue (about 6%)

Pins: **E39, E59, G003–G006, G008–G012, G014–G017, G032, G034, G046, G047, K004, Q029, Q039, Q041,
Q045, Q046, Q062, X037**. Module: `v2\thinkerer\engine\queue.py` (about 600 lines), and
`v2\config.default.toml` (`[players]`, `[gemini_effort]`). Read: SPEC 5.3 and 5.5; RECIPE 2.1, 14.1
and 14.5; v1 `runner\players.py` (all), `runner\tasks.py` (`plan_tasks`, `plan_manuals`, and the order
inside `execute_tasks`), `runner\idle_runner.py` (`task_targets`, `held_by_you`, `PLAYER_PHASES`,
`CHECK_PHASES`, `assign_players`, `hold_player_tasks`, `skip_checks`), `runner\lab.py` (`check_key`,
`record_checked`), and the tests `test_players` (all), `test_gemini: HoldTests`, `test_lab:
CrossCheckTests, PlanExecuteTests.test_your_ideas_and_revisions_come_before_execution`, `test_tasks:
PlanTests.test_revise_comes_before_propose`, `test_taste: TasteTests.test_the_planner_learns_when_there_are_notes`,
`test_manual: QueueTests.test_your_manual_comes_before_new_proposals`, `test_webui:
HttpTests.test_job_players_settings_and_idea`.

```python
class TaskSource(Protocol):
    name: str
    def tasks(self, ctx: Context, cfg: Config, now: float) -> list[Task]: ...

@dataclass
class Options:
    only: str | None = None
    target: str | None = None
    force: bool = False
    dry_run: bool = False
    paused: bool = False

@dataclass
class Queue:
    tasks: list[Task]             # in order, players assigned, ready for decide
    held: list[str]               # why the others wait, one line each
    skipped: list[Task]           # checks recorded as skipped (the pass plans again once)

BANDS: dict[str, int]             # SPEC 5.3's names -> 1..12
def collect(ctx: Context, sources: Sequence[TaskSource], cfg: Config, now: float) -> tuple[list[Task], list[str]]
def order(tasks: list[Task]) -> list[Task]                                        # Q041, Q045, Q046, Q062
def task_targets(task: Task) -> set[str]       # target, app, work and "<app>/<work>", the empty ones left out
def held_by_you(ctx: Context, tasks: list[Task]) -> tuple[list[Task], list[str]]  # Q029
def limit_active(tasks: list[Task], active: Mapping[str, str], max_active: int) -> list[Task]   # E59
# players (v1's players.py, moved here)
CHOICES: dict[str, str]; JOBS: dict[str, tuple[str, tuple[str, ...], str]]; PHASE_JOB: dict[str, str]
GEMINI_MODELS; AGY_CLAUDE_MODELS; LEVELS; AGY_CLAUDE_LEVELS; DEFAULT_GEMINI_EFFORT
def job_of(phase: str | None) -> str | None                                       # G006
def valid(choice: Any) -> str | None
def idea_choices(work_dir: Path | None) -> dict[str, str]
def set_idea_choice(ctx: Context, app: str, work: str, job: str, choice: str | None) -> None   # G047
def settings_choices(settings: Any) -> dict[str, str]                             # G046
def config_choices(cfg: Mapping[str, Any]) -> dict[str, str]
def choice(job: str, cfg: Mapping[str, Any], settings: Any = None,
           work_dir: Path | None = None) -> tuple[str, str]                       # G003, G005, E39
def balanced_pick(reading: Reading | None, gemini: dict[str, Any] | None, cfg: Config, settings: Any,
                  now: float) -> tuple[str, str]                                  # G004
def gemini_allowed(privacy: str, project: Mapping[str, Any] | None) -> bool       # X037
def pick(job: str | None, cfg: Config, settings: Any, work_dir: Path | None, reading: Reading | None, *,
         privacy: str = "normal", project: Mapping[str, Any] | None = None, now: float,
         gemini: dict[str, Any] | None = None) -> tuple[str, str]                 # G008, G012, X037
def gemini_effort(cfg: Mapping[str, Any], job: str | None, fallback: str | None = None,
                  key: str | None = None) -> str                                  # K004, E39
def gemini_model(cfg: Mapping[str, Any], job: str | None, effort: str | None, kind: str | None = None) -> str   # G009
def agy_model(cfg: Mapping[str, Any], player: str, job: str | None, effort: str | None,
              kind: str | None = None, retry: bool = False) -> str                # G010, G011
def assign_players(ctx: Context, tasks: list[Task], cfg: Config, reading: Reading | None, now: float,
                   gemini_read: Callable[[], str | None]) -> None                 # G014, G016, G032
def hold_player_tasks(ctx: Context, tasks: list[Task], cfg: Config, now: float, force: bool,
                      gemini_read: Callable[[], str | None]) -> tuple[list[Task], list[str]]   # G015, G017, G034, Q039
def skip_checks(ctx: Context, tasks: list[Task], dry_run: bool) -> tuple[list[Task], list[Task]]
def build(ctx: Context, sources: Sequence[TaskSource], opts: Options, *, cfg: Config, reading: Reading | None,
          now: float, gemini_read: Callable[[], str | None], active: Mapping[str, str] | None = None) -> Queue
```

- **`build` is the one queue** the pass and `api.queue` both call (SPEC 5.3, finding 10). In order:
  `collect` (a source that raises is logged with its traceback and gives no tasks this pass, with
  `"<name>: couldn't plan its tasks (<error>)"` in `held`; it never stops the pass), `order`,
  `limit_active`, `--only` (by kind), `--target` (by `task_targets`; a task named by hand is never held
  by `hold.json`) or else `held_by_you`, `assign_players`, `hold_player_tasks` (not while paused), and
  `skip_checks`.
- **`order`** sorts by band, keeping each source's own order inside a band (a stable sort), except
  band 9 (builds): keep-going items first, then by `last_at`, oldest first (the items take turns). The
  bands are SPEC 5.3's: revise 1, work changes 2, app changes and app looks 3, requests 4, manual 5,
  taste 6, propose 7, audits then maps 8 (audits first), builds 9, audit verify 11, suggest 12. A task
  whose `band` isn't a whole number from 1 to 12 sorts last.
- **A waiting app keeps its slot** (E59, RECIPE 14.5): `active` maps each started, unfinished work
  (`"<app>/<work>"`) to `"building"` or `"waiting"` (the build flow gives it from G4 on; tests pass
  it). A build task (`kind == "execute"`) of a work not in `active` starts a new item: it stays only
  while `len(active) < max_active` (`[runs] max_active_items`, 2), and at most one new item a pass,
  keep-going first. Builds of works already active always stay. So with one item waiting for the user
  and one building, no third starts; with one waiting, the next may start.
- **Players.** v1's `players.py` rules and sentences, moved here, with three changes:
  - **"low" is the default for every writing job** (E39, RECIPE 14.1): `config.default.toml`'s
    `[players]` sets all eight jobs to `"low"`, and `choice` falls back to `("low", "default")` when
    no level sets the job (v1: `"claude"`). G003's "balanced is one of the choices" stays.
  - **No job runs on low effort** (E39): `DEFAULT_GEMINI_EFFORT["report"]` is `"medium"` (K004 said
    low), `config.default.toml`'s `[gemini_effort]` says the same, and `gemini_effort` never returns
    `"low"` from a default or a fallback (a `low` the user writes in their own config stays theirs).
  - **Job names** (G006, D1, D6): `plan` covers `plan`; `brief` `brief`; `guide` `guide`, `looks`,
    `design`; `change`, `map`, `form`, `step`, `report` themselves. `outline`, `council_revise` and
    `group` are gone. Checks and audits have no job.
- **The choice files** (G047): an item's choices are `projects\<app>\work\<id>\players.json`
  (`idea_choices` reads it, `{}` when missing or broken); `set_idea_choice` writes it under the work's
  lock (`store.work.lock_key`), refusing an unknown job (`ValueError`); an empty or invalid choice
  removes the job. Settings' choices are `settings.json` `job_players` (G046; the page writes it
  through `state.update_settings`).
- **Privacy** (X037): a task's `privacy` comes from its flow (the rules, G4 on). `pick` keeps a strict
  task on Claude unless the app's `projects.toml` section (`apps.project_section(ctx.projects,
  task.app)`) has `allow_gemini = true`, exactly `True`.
- **Checks** (G016, G032, G034, E19): v1's rules for `plan_check`, `brief_check` and `final_check`,
  reading `item.json`'s `written_by` and `builders` through `store.work.load_item`, with one v2 rule
  from SPEC 5.5 / RECIPE 2.2: **a check never moves to the builder's or writer's own family.** When
  the checking family's weekly quota is spent, `plan_check`, `brief_check` and `final_check` on a
  Claude-built item become `"skip"` (never `"claude"` or `"agy_claude"`; on a Gemini-built item,
  `final_check` may fall back from `"agy_claude"` to `"claude"`, which is still the other family).
  `skip_checks` records a skipped check as v1's `lab.record_checked` did (`item.json` `"checks"` key,
  not `"checked"`), through `store.work.update_item`, unless `dry_run`.

**Silent questions.** 1: a broken `players.json`, `hold.json` or `settings.json` gives no choices (each
already reads as `{}`); a bad `band` sorts last. 2: choices are checked against `CHOICES`, a job name
from the page against `JOBS`. 3: `len(active) < max_active`; at most one new item a pass. 4:
`set_idea_choice` replaces one job's choice. 5: the work lock for `players.json`; `item.json` through
`update_item`'s lock. 6: `now` given. 7: atomic writes. 8: n/a. 9: `players.json` and `item.json` keys
as v1. 10: Gemini's reading comes from `gemini_read`, which gives `None` offline: a Gemini job then
waits (G015). 11: a failed write of `checks` is logged and the check is planned again next pass.
12–13: n/a. 14: privacy as above; nothing leaves the PC here.

### Tests of step 21

v1's tests named in "Read", with fake sources; the band order of SPEC 5.3; `--only`, `--target` and
hold cases (PLAN 21); E59's slot cases; E39's default and efforts; a source that raises.

**Done when** (PLAN): the band order of SPEC 5.3 and `--only`/`--target`/hold cases pass; all tests pass.

## Step 22: The run watcher (about 6%)

Pins: **S025, S029**. Module: `v2\thinkerer\engine\watch.py` (about 250 lines). Read: v1
`runner\claude_run.py` (`run`'s loop, `RUNAWAY`, `thinking_after`, `is_runaway`, `NO_SANDBOX`,
`UNREACHED`, `DISCONNECTED`, `NET_ERROR`, `net_stop`), and the tests `test_phase4: PromptTests.
test_a_run_without_internet_is_not_a_failed_try`, `test_lab: PlanExecuteTests.test_a_long_silent_think_is_a_runaway`.

```python
@dataclass(frozen=True)
class Limits:
    wrap_up_at: float
    hard_stop_at: float
    weekly_ceiling: float
    wrap_up_minutes_before_reset: float
    kill_minutes_before_reset: float
    max_run_minutes: float
    wrap_up_grace_minutes: float
    max_thinking_tokens: int

@dataclass
class Watch:                      # what the watcher has seen of one run
    started: float
    reading: Reading | None = None
    window_end: float | None = None
    thinking: int = 0
    no_sandbox: bool = False
    wrap_started: float | None = None
    stop: str = "finished"

RUNAWAY = "runaway:"
NO_SANDBOX: str; UNREACHED: str; DISCONNECTED: str; NET_ERROR: re.Pattern[str]   # v1's
def limits(cfg: Mapping[str, Any]) -> Limits
def kill_reason(lim: Limits, w: Watch, now: float, *, test_kill_after: float | None = None) -> str | None
def wrap_reason(lim: Limits, w: Watch, now: float, *, user_active: bool, paused: bool,
                test_wrap_after: float | None = None) -> str | None
def tick(lim: Limits, w: Watch, now: float, *, user_active: bool, paused: bool,
         test_wrap_after: float | None = None, test_kill_after: float | None = None) -> str | None
def thinking_after(tokens: int, msg: Any) -> int                     # S029
def is_runaway(stop: str) -> bool                                    # S029
def net_stop(stop: str, reached: bool, returncode: int | None, result: Mapping[str, Any], stderr: str) -> str   # S025
```

- **v1's loop, as pure functions.** `tick` does one check of v1's loop: it updates `w.window_end` from
  `usage.fresh(...)` of `w.reading`, then returns `"kill"` (and sets `w.stop = "killed: " + reason`)
  when `kill_reason` gives one, else `"wrap"` (and sets `w.wrap_started = now` and `w.stop = "wrap-up: "
  + reason`) the first time `wrap_reason` gives one, else `None`. The reasons, their order and their
  sentences are v1's exactly: no sandbox, a runaway, the window's end (`<=` the kill minutes; "the 5-hour
  window reset while the PC slept" once past it), the 5-hour hard stop, the week's ceiling, a wrap-up
  that took too long, the kill test timer; then the wrap-up point, the window's end, the run's length,
  the user, PAUSE, the wrap-up test timer. `claude.run` and `agy.run` call it every poll.
- The time sentences use v1's `common.minutes`, which step 17 puts in `decide.py` as `minutes(seconds)`.
  `Limits` holds floats, but a number in a sentence prints as v1's whole numbers did (`:g`): "the run
  reached 45 minutes", never "45.0 minutes".
- `thinking_after` refuses a bool, NaN or negative `estimated_tokens` (it keeps the count it had).

**Silent questions.** 1: a stream message that isn't a dict changes nothing. 2: n/a. 3: v1's (`>=` for
the usage limits and the thinking cap; `<=` for minutes before the reset; `>=` for the run's length and
the grace). 4: after a kill or a wrap-up, `tick` doesn't wrap up again. 5: n/a (one watcher per run). 6:
the caller passes the real time (a run lives in real time). 7–14: n/a.

### Tests of step 22

Every wrap-up and kill reason is a test with a fake clock (PLAN 22), with v1's sentences; the two tests
named in "Read"; a NaN thinking estimate.

**Done when** (PLAN): every wrap-up and kill reason is a test with a fake clock; all tests pass.

## Step 23: A Claude run: its files (about 6%)

Pins: **R006, R019, R024, R028–R032**. Modules: `v2\thinkerer\engine\claude.py` (first part, about 250
lines), and `v2\thinkerer\engine\agy.py` (first part: its settings, about 120 lines; call 7). Read:
v1 `runner\claude_run.py` (`BASE_FLAGS`, `rule_path`, `sandbox_deny_write`, `run_settings`,
`env_hook`, `command`, `logged_out`), `runner\common.py` (`python_exe`), `runner\gemini_run.py`
(`_rule_path`, `translate_deny`, `protected_deny`, `temp_deny`, `run_settings`), SPEC 6, and the tests
`test_buildenv: EnvTests`, `test_gemini_run: SettingsAndSafetyTests.test_run_settings_has_findings14_rules,
test_browser_is_denied`, `test_phase4: CommandTests.test_a_base_keeps_its_transcript_and_a_copy_forks_it`,
`test_wsl: ReadinessTests.test_a_logged_out_run_is_recognised, CommandTests`.

```python
# claude.py
BASE_FLAGS: list[str]             # v1's
@dataclass(frozen=True)
class RunFiles:
    folder: Path                  # <data>\state\run-files\<run_id>\
    settings: Path                # its settings.json
    gate: Path                    # its gate.json
def run_files(ctx: Context, run_id: str) -> RunFiles      # makes the folder; FileExistsError if it exists
def remove_run_files(files: RunFiles) -> None
def hook_python() -> str                                  # python.exe beside sys.executable, never pythonw
def rule_path(path: Path | str) -> str
def sandbox_deny_write(protected: list[str]) -> list[str]
def env_hook(env_file: str) -> dict[str, Any]
def run_settings(ctx: Context, spec: RunSpec, files: RunFiles) -> dict[str, Any]    # R006, R031, R032
def gate_state(spec: RunSpec) -> dict[str, Any]
def command(exe: Sequence[str], spec: RunSpec, files: RunFiles,
            ubuntu: Mapping[str, Any] | None) -> list[str]                          # R024, R029, R030
def logged_out(returncode: int | None, result: Mapping[str, Any], stderr: str) -> bool   # R028
# agy.py (first part)
def translate_deny(deny: list[str], cwd: Path, ubuntu: bool) -> list[str]
def protected_deny(protected: list[str], ubuntu: bool) -> list[str]
def temp_deny(ubuntu: bool, temp: Path | None = None) -> list[str]
def run_settings(spec: RunSpec) -> dict[str, Any]                                   # R019
```

- **Each run has its own gate and settings files** (SPEC 4.3, call 8): two lanes run at once, so v1's
  single `state\gate.json` and `run-settings.json` become `state\run-files\<run_id>\gate.json` and
  `settings.json`, written with `files.write_json` and removed when the run ends. The gate hook in the
  settings is `<code>\hooks\gate.py <that gate.json>` (step 29 writes the hook): `hook_python()` and
  Windows paths for a Windows run, `python3` and `/mnt/c/...` paths for an Ubuntu run (R031, R032).
- Everything else is v1's exactly: the deny and allow rules, `autoMemoryEnabled: false`, the sandbox
  block of an Ubuntu run with `failIfUnavailable` and the network rule, the SessionStart hook for an
  env file (R006), the command line (`-p`, the flags, `--settings`, `--tools`, `--model`, `--effort`,
  `--add-dir`, `--plugin-dir`, `--resume <id> --fork-session`, and no `--no-session-persistence` for a
  persisted base: R024), and for Ubuntu `wsl.command(ubuntu, spec.cwd, args)` with Ubuntu paths (R029).
  `exe` is the program and any leading arguments (tests pass `[sys.executable, <fake script>]`).
- agy's settings (R019) are v1's `gemini_run.run_settings` and its helpers exactly; `temp_deny`'s
  folder is `tempfile.gettempdir()` unless `temp` is given.

**Silent questions.** 1: n/a (made from the spec). 2: paths in deny rules come from the spec, never from
the prompt. 3: n/a. 4: `run_files` for an existing run id raises (`claude.run` then takes the next
second's id: step 24). 5: per-run files, so the two lanes never share one. 6: n/a. 7: a path with spaces
stays one list item (no shell); `rule_path` lowercases the drive. 8: n/a. 9: the gate file's keys are
v1's (the hooks read them). 10: n/a. 11: a run that fails before starting removes its files. 12–13: n/a.
14: the files are under `state\` (git-ignored, and in no run's folders).

### Tests of step 23

The files for a step in Ubuntu match v1's for the same rules (PLAN 23): v1's tests named in "Read",
with v2's per-run paths; the hook command points at `v2\hooks\gate.py` and the run's own gate file.

**Done when** (PLAN): the files for a step in Ubuntu match v1's for the same rules; all tests pass.

## Step 24: A Claude run: the process (about 7%)

Pins: **B027, B028, R025–R027, Z20, Z21**. Modules: `engine\claude.py` (second part; about 650 lines in
all), `engine\wsl.py` (second part: the readiness check; about 300 lines in all), and `files.open_log`
in `store\files.py`. Read: v1 `runner\claude_run.py` (`run`, `_kill_tree`, `command_record`,
`bash_commands`, `probe`), `runner\wsl.py` (`CHECK_SCRIPT`, `LOGIN_ERROR`, `parse_check`, `verdict`,
`check`, `status`, `cached`, `login_failed`, `LOGIN_HELP`), and the tests `test_commands:
CommandRecordTests`, `test_wsl: PathTests, ReadinessTests`.

```python
# claude.py
def run(ctx: Context, spec: RunSpec, cfg: Mapping[str, Any], *, before: Reading | None,
        exe: Sequence[str] | None = None, ubuntu: Mapping[str, Any] | None = None, watch_user: bool = True,
        test_wrap_after: float | None = None, test_kill_after: float | None = None,
        popen: Callable[..., subprocess.Popen[bytes]] = subprocess.Popen, poll: float = 2.0,
        last_activity: Callable[[], float | None] | None = None) -> RunResult          # Z20, Z21
def kill_tree(pid: int, *, run: Callable[..., Any] = subprocess.run) -> None             # Z21
def bash_commands(log: Path) -> list[dict[str, Any]]                                     # B027
def command_record(commands: list[dict[str, Any]], keep: int = 30, width: int = 200) -> dict[str, Any] | None   # B028
def probe(ctx: Context, *, exe: Sequence[str] | None = None,
          popen: Callable[..., subprocess.Popen[bytes]] = subprocess.Popen) -> tuple[Reading | None, str]
# wsl.py
CHECK_EVERY = 600
RECHECK_NOT_READY = 120
CHECK_SCRIPT: str; LOGIN_HELP: str                                                       # v1's (LOGIN_ERROR is step 19)
def parse_check(out: str) -> dict[str, str]                                              # R026
def verdict(found: Mapping[str, str], last: Mapping[str, Any] | None = None) -> tuple[bool, str]   # R026, R027
def check(ctx: Context, now: float, *, run: Callable[..., Any] = subprocess.run) -> dict[str, Any]
def status(ctx: Context, now: float, *, fresh: bool = False, run: Callable[..., Any] = subprocess.run) -> dict[str, Any]
def cached(ctx: Context) -> dict[str, Any]
def login_failed(ctx: Context, now: float) -> None
# store\files.py
def open_log(path: StrPath) -> TextIO     # a new log, UTF-8, "\n" lines, its folder made; not atomic
```

- **`run` is v1's**, with `cfg` the config the pass gives (`quota.run_config` in a window idle runs
  started), the watcher of step 22 (`watch.tick` every `poll` seconds, real clock),
  `usage.save(ctx.state, ...)` for each rate-limit event, the per-run files of step 23, and:
  - the run id is v1's `YYYYMMDD-HHMMSS-<kind>`; if its run-files folder or log already exists, the run
    waits for the next second and takes the next id (at most twice, then an `error:` stop, not a try);
  - its log is `<data>\logs\<date>\<run_id>.jsonl` (`files.open_log`; v1's lines `{"t", "msg"}`), and
    the lane's current file is written with `store.runs.write_current(ctx, spec.lane, {...})` with
    v1's fields plus `lane`, `cost_key` and the spec's `meta`, and cleared at the end (Z20);
  - PAUSE is `<data>\PAUSE`; the user's activity is `last_activity()` (default
    `activity.last_activity(ctx)`), checked only when `watch_user`;
  - a kill ends the process tree (`taskkill /T /F`, no window) and, in Ubuntu, `wsl.stop_runs` with
    the run's settings path as the marker (Z21);
  - a missing `claude.exe` (whether `find_claude()` is `None`, an explicit `exe[0]` doesn't exist, or
    `popen` raises `OSError`) or an Ubuntu that isn't ready gives v1's `error:` stops before
    `current_run` is written (removing any created run files); an expired Ubuntu login calls
    `wsl.login_failed` and gives v1's stop.
- `wsl.check`, `status`, `cached` and `login_failed` are v1's on `<data>\state\ubuntu.json`, with `now`
  given and the script run through `wsl.bash(..., run=run)`.
- `files.open_log` is the one new function in `files.py`: a log is written as it comes, so it can't be
  atomic. `OnlyFilesWrites` stays green.

**Silent questions.** 1: a stream line that isn't JSON is logged as `{"raw": ...}` (v1); a result
without fields gives empty values; a broken `ubuntu.json` reads as `{}` (call 2), and non-finite or
non-numeric `login`/`checked`/`login_failed` values are treated as missing. 2: the prompt goes in
on stdin; the stream is read line by line, never whole; stderr keeps its last 2,000 characters. 3: v1's
(B028: the last 30 commands, 200 characters as 199 + "…"). 4: n/a. 5: per-run files and the lane's own
current file; the reader threads share one lock (v1). 6: the real clock for the run; `now` for the
Ubuntu check. 7: `taskkill` with `CREATE_NO_WINDOW`; paths are list items. 8: the stream is read as
UTF-8 with replacement. 9: the current file gains `lane` and `cost_key` (store already reads them). 10:
offline, `watch.net_stop` turns the stop into "never reached" or "connection lost" (not a try). 11: a
crash of the runner leaves the lane's current file for the next pass's recovery (step 27); the run's
own files are removed in a `finally`. 12–13: n/a (the login lives in Claude Code's own files, never
read). 14: the log holds the run's stream, under `logs\` (git-ignored).

### Tests of step 24

A fake `claude` script (written by the test, run with `sys.executable`) that streams an init, a
rate-limit event, an assistant message and a result: the run finishes, its log is there, the current
file is gone afterwards, `usage.json` has the reading. A fake that keeps running is wrapped up by
`test_wrap_after` and killed by `test_kill_after` (`poll=0.05`). v1's B027, B028, R025, R026 and R027
cases.

**Done when** (PLAN): a fake run streams, wraps up and is killed as v1's tests expect; all tests pass.

## Step 25: An agy (Gemini) run (about 7%)

Pins: **G026–G028, Q040, R020–R023, S012–S017**. Module: `engine\agy.py` (second part; about 500 lines
in all). Read: v1 `runner\gemini_run.py` (all), `runner\gemini.py` (`find_agy`, `read_quota`),
`runner\hooks\agy_gate.py` (`HOOK_NAME`, `install`, `installed`), and the tests `test_gemini_run`
(all), `test_gemini: QuotaTests`.

```python
HOOK_NAME = "idea-thinkerer-v2-gate"     # v1's is "idea-thinkerer-gate" (call 3)
QUOTA_CHECK_EVERY = 300
SKIP_DIRS; WORKSPACE; FORBIDDEN_FLAGS; LOG_REQUIRED; LOG_FORBIDDEN; UNREACHED; DISCONNECTED
NO_SANDBOX; WROTE_OUTSIDE; FAILED; QUOTA_WORDS                                      # v1's
def find_agy(home: Path | None = None) -> str | None
def is_failure(stop: str) -> bool                                                   # S017
def assert_safe_command(cmd: list[str], settings: Mapping[str, Any], ubuntu: bool = False) -> None   # S012
def command(exe: Sequence[str], spec: RunSpec, log: Path, cfg: Mapping[str, Any], settings: Mapping[str, Any],
            settings_path: Path, *, model: str, ubuntu: Mapping[str, Any] | None = None) -> list[str]   # v1's, model given
def check_agy_log(text: str) -> list[str]                                           # R020
def workspace_problem(text: str, spec: RunSpec) -> str | None                       # R021
def hook_entry(code: Path, python: str) -> dict[str, Any]
def ensure_gate_hook(code: Path, hooks_file: Path, python: str) -> str | None       # R023
def norm(path: str) -> str                                                          # v1's gate.norm
def matches(path: str, patterns: list[str]) -> bool                                 # v1's gate.matches
def snapshot(dirs: list[Path]) -> dict[str, tuple[int, int]]                        # S013
def outside_changes(before: Mapping[str, tuple[int, int]], after: Mapping[str, tuple[int, int]],
                    spec: RunSpec) -> list[str]                                      # S013
def child_env(base: Mapping[str, str], gate: Path) -> dict[str, str]                # S016
def usage_text(*, exe: Sequence[str] | None = None, run: Callable[..., Any] = subprocess.run,
               timeout: float = 60) -> str | None                                   # for quota.fresh_quota
def run(ctx: Context, spec: RunSpec, cfg: Mapping[str, Any], *, before: dict[str, Any] | None, model: str,
        exe: Sequence[str] | None = None, ubuntu: Mapping[str, Any] | None = None,
        hooks_file: Path | None = None, watch_user: bool = False, five_cap: float | None = None,
        test_wrap_after: float | None = None, test_kill_after: float | None = None,
        popen: Callable[..., subprocess.Popen[bytes]] = subprocess.Popen, poll: float = 2.0,
        read_quota: Callable[[], dict[str, Any] | None] | None = None) -> RunResult  # G026-G028, Q040, R022, S014-S016
```

- **v1's `gemini_run` exactly** (its safety flags, log checks, workspace check, snapshots, quota
  wrap-up, pricing, `is_failure`), with the run's gate and settings in its per-run files (step 23),
  its log, `run_id` (`YYYYMMDD-HHMMSS-<kind>`, matching `store.runs.ID_RE` and step 24's uniqueness
  retry — not v1's `-gemini` suffix, since v2 keeps `player` as a field on the record) and current
  file as a Claude run's (step 24), `spec.lane`, `player = str(spec.meta.get("player") or "gemini")`,
  `five_cap` defaulting to `quota.player_limits(cfg, ctx.settings, player, time.time())["five_hour_cap"]`,
  and `RunResult.player` set to `player`.
- **v2's hook entry is its own** (call 3): `ensure_gate_hook` reads `hooks_file` (the caller gives
  `~\.gemini\config\hooks.json`, looked up at call time), adds or updates only `HOOK_NAME`'s entry
  (`PreToolUse`, matcher `*`, command `"<python> <code>/hooks/agy_gate.py"` with `/` separators, timeout
  10), keeps every other key with its value unchanged (v1's `"idea-thinkerer-gate"` included), writes
  atomically, and returns `None`; or the problem in one sentence when the file can't be read as a JSON
  object (it is then left as it is, and the run doesn't start; not a try). Nothing in G3 calls it on the
  real file.
- `norm` and `matches` are v1's `hooks\gate.py` functions, copied: `outside_changes` needs the gate's
  own path rules, and the hook must stay standalone (step 29). Step 29 adds a test that the two copies
  agree on v1's gate cases.
- `child_env` adds `IDLE_RUNNER=1` and `IDLE_RUNNER_GATE=<gate.json>` (v1's names, so either version's
  hook guards the run) and keeps the rest; `run` refuses to start without them (S016).
- `usage_text` runs `agy usage --json` (no window, `timeout`, text mode as UTF-8 with replacement, as v1's
  `read_quota`) and returns its stdout when the exit code is 0, or `None` when
  agy is missing, fails or times out. The pass gives it to `quota.fresh_quota`.

**Silent questions.** 1: a hooks file that isn't a JSON object stops the run with a problem and is never
overwritten; a broken agy log fails the sandbox check (killed, not a try: S014, S017). 2: agy's output
is data; a hostile log line can only fail a check. 3: `QUOTA_CHECK_EVERY` seconds between readings
during a run; v1's sizes. 4: `ensure_gate_hook` twice: no change the second time. 5: the hooks file is
written atomically; two lanes install the same entry. 6: the real clock for the run. 7: the workspace
check compares paths case- and slash-insensitively (v1). 8: n/a. 9: hooks.json keeps every other key.
10: offline: never reached or connection lost (not a try). 11: v1's; the per-run files are removed in a
`finally`. 12–13: n/a. 14: agy runs only in its sandbox, on the run's folders; a strict app never
reaches it unless allowed (step 21).

### Tests of step 25

v1's `test_gemini_run` cases with a fake agy (a script that writes the log lines agy writes and streams
its JSON); `ensure_gate_hook` on a temporary hooks file holding v1's entry and another hook: both stay,
and v2's is added once.

**Done when** (PLAN): v1's gemini_run and agy_gate cases pass with a fake agy; all tests pass.

## Step 26: Shared starts (about 5%)

Pins: **Q064, R039–R041, R043–R050**. Module: `v2\thinkerer\engine\bases.py` (about 400 lines). Read: SPEC
5.4; v1 `runner\idle_runner.py` (`WARM_PROMPT`, `keep_bases_warm`, `warm_base`, `same_settings`,
`step_base`, `settle_base`), `runner\lab.py` (`base_usable`, `fork_changes`, `steps_of_brief`), and
`test_lab: BaseConversationTests`.

```python
WARM_PROMPT: str                                                                    # v1's
def base_usable(base: Mapping[str, Any] | None, brief: str, model: str, effort: str | None, now: float,
                idle_minutes: float, brief_changed: float | None = None) -> bool    # R044
def same_settings(base: Mapping[str, Any], ubuntu: bool, network: Mapping[str, Any] | None,
                  deny: list[str]) -> bool                                          # R047
def fork_changes(work: Work, base: Mapping[str, Any]) -> str                        # R040
def step_base(ctx: Context, task: Task, work: Work, spec: RunSpec, brief: str, cfg: Config, *,
              run: Callable[[RunSpec], RunResult], now: float) -> tuple[dict[str, Any] | None, RunRecord | None]
                                                                                    # R039, R043, R045, R046
def settle_base(ctx: Context, work: Work, base: dict[str, Any], result: RunResult, copy_failed: bool) -> None   # R041
def keep_warm(ctx: Context, cfg: Config, reading: Reading | None, *, run: Callable[[RunSpec], RunResult],
              now: float, titles: Mapping[str, str],
              settings_of: Callable[[Context, Work], tuple[bool, dict[str, Any], list[str]]] | None = None) -> list[RunRecord]  # Q064, R048, R050
def warm_base(ctx: Context, work: Work, base: dict[str, Any], cfg: Config, *,
              run: Callable[[RunSpec], RunResult], title: str) -> RunRecord         # R049
```

- **v1's rules, titles and prompts exactly**, on v2's work folders: `base_session` lives in the work's
  `item.json` (through `store.work.update_item`), a base run is kind `base` and cost key `base`, a ping
  is kind `warm` and cost key `warm`, and their records are made with `store.runs.record` (the pass
  stores them: a base's record goes before its step's, as v1's `"before"`). `run` is the pass's way to
  start a Claude run (a closure over `claude.run`); tests pass a fake that returns a `RunResult`.
- Only Claude steps get a shared start; a step on Gemini starts fresh (v1).
- `brief_changed` is the brief file's modification time, real time like the base's `created` (both
  come from the clock of the PC): the line reading it says `# real time:` (`test_clocks`).
- A dropped base's transcript is deleted with `activity.drop_transcript` (v2's own folders only).

**Silent questions.** 1: a `base_session` that isn't a dict, or lacks `brief`, `model`, `id` or a finite
`used`, is not usable and is dropped. 2: a session id from `item.json` goes through `SESSION_RE`
(step 19). 3: v1's: rebuilt when unused for `base_idle_minutes` (`<`), pinged between 35 and 55
minutes, no ping more than `base_keep_warm_hours` after the last step. 4: settling twice keeps one
entry per step run. 5: `item.json` through `update_item`'s lock; one pass at a time (the pass lock). 6:
`now` for decisions, real time for file times. 7: n/a. 8: n/a. 9: `base_session`'s keys as v1. 10: a
ping that can't start (offline) drops the base (R049). 11: a base cut short isn't saved and the step
waits (R043). 12–13: n/a. 14: a base reads only what its step may read (the same deny rules: R046).

### Tests of step 26

v1's `BaseConversationTests`, with a fake run.

**Done when** (PLAN): v1's base cases pass; all tests pass.

## Step 27: A pass, part 1 (about 7%)

Pins: **E48, S026, S030, Z11, Z13, Z14, Z17, Z22**. Module: `v2\thinkerer\engine\trigger.py` (first
part, about 400 lines). Read: SPEC 5.1, 3.3 (half-done approvals) and 5.8; RECIPE 4.4 (the environment
check); v1 `runner\idle_runner.py` (`trigger` up to the run, `acquire_lock`, `recover_lost_run`,
`prune_logs`, `log_decision`, `say`), and the tests `test_phase4: CalibrationAndLogsTests.
test_prune_logs_keeps_recent_days`, `test_lab: PlanExecuteTests.test_a_run_lost_to_a_power_cut_is_recorded_at_the_next_check`.

```python
@dataclass
class Hooks:                      # what the flows give the pass (G4 on); fakes in G3's tests
    sources: Sequence[TaskSource] = ()
    registry: Registry = field(default_factory=lambda: phases.REGISTRY)
    upkeep: Sequence[Callable[[Context], None]] = ()        # Z14
    finish_approvals: Callable[[Context], None] | None = None   # SPEC 3.3
    active: Callable[[Context], Mapping[str, str]] | None = None   # E59
    env_checks: Sequence[Callable[[Context, RunSpec], str | None]] = ()   # E48: emulator, package host
    status_sections: Callable[[Context], list[str]] | None = None

@dataclass
class World:                      # the outside world; tests replace each
    online: Callable[[], bool] = activity.online
    last_activity: Callable[[Context], float | None] = activity.last_activity
    probe: Callable[[Context], tuple[Reading | None, str]] = claude.probe
    claude_run: Callable[..., RunResult] = claude.run
    agy_run: Callable[..., RunResult] = agy.run
    gemini_read: Callable[[], str | None] = agy.usage_text
    ubuntu: Callable[[Context, float], dict[str, Any]] = wsl.status
    find_claude: Callable[[], Path | None] = activity.find_claude
    find_agy: Callable[[], str | None] = agy.find_agy
    spawn: Callable[[Context], None] = ...                  # spawn_pass, step 28

def run(ctx: Context, args: argparse.Namespace, hooks: Hooks | None = None, world: World | None = None) -> int
def plan(ctx: Context, args: argparse.Namespace, hooks: Hooks, world: World, cfg: Config,
         reading: Reading | None, now: float) -> Queue                # the queue, as api.queue gets it
def load_config(ctx: Context, now: float) -> Config                  # Z13: config.load + settings + quota.apply_settings
def recover_lost_runs(ctx: Context, now: float) -> list[RunRecord]    # S030, Z22
def prune_logs(ctx: Context, keep_days: float, now: float) -> int     # S026
def check_environment(ctx: Context, spec: RunSpec, player: str, hooks: Hooks, world: World,
                      now: float) -> str | None                       # E48
def note_environment(ctx: Context, problem: str | None, now: float) -> None   # E48: Needs you after 24 hours
def log_decision(ctx: Context, d: Decision, now: float) -> None
```

- **`run` is SPEC 5.1's pass**, one function calling one function per part. Step 27 builds parts 1–4.4
  up to the probe; step 28 adds the run, the warm pings and the end. Its words are v1's.
- **The lock** (Z11): `state.pass_lock(ctx)`; held by another pass: log `skip: another idle run is in
  progress`, set `args.locked_out = True`, return 0.
- **Lost runs** (S030, Z22): for each lane (`main`, `reply`), a current file whose `pid` is dead is
  recorded as v1 did: `store.runs.lost_record(current, ended)` appended to `runs.json` (`ended`: its
  log's modification time, real time, else `started`), the file removed, and for a work item (not for a
  `base` or `warm` run) a note in `PROGRESS.md` (`store.work.append_note`), `item.json`'s `last_run`
  with the LOST stop, and a half-written brief turned into its draft (`store.work.settle_brief`). Not a
  try. A live `pid` is left alone. Order 66 (Z22) is the same case.
- **Then, as v1:** half-done approvals (`hooks.finish_approvals`), `learned.md` (Z17:
  `store.ideas.ensure_learned`), pruning logs (S026: date-named folders of `<data>\logs\` older than
  `keep_logs_days`, compared by the folder's date against `now`; others stay), the internet check
  (`world.online()`: offline logs v1's skip and stops), then the loop: PAUSE and the settings again
  (Z13), the upkeep (Z14: each callable in turn, not while paused or in a dry run; one that raises is
  logged and listed in the pass's problems and the rest still run), the queue (`plan`), the snapshot
  (the own-window rule from `state.meta(ctx)`, `state.may_start_windows`, Run now from
  `quota.run_now_on`), `decide.decide_with_players`, and a probe (`world.probe`, then
  `usage.save`, and `state.remember_own_window` when it started a window).
- **The environment check** (E48, RECIPE 4.4): before each run, `check_environment` gives the first
  problem of: a Claude run in Ubuntu whose Ubuntu isn't ready (`world.ubuntu`: "Ubuntu isn't ready:
  <why>"), a Windows Claude run without `claude.exe` ("No claude.exe found under .vscode\extensions"),
  an agy run without agy ("agy isn't installed"), then each of `hooks.env_checks` (the emulator and a
  package host come with the steps that need them). A problem means the run doesn't start and isn't a
  try: the decision's reasons get `"<task title>: waits, <problem>"`, and the loop ends for this pass.
  `note_environment` keeps `state\env_checks.json` (`{problem: {"first": epoch, "alerted": bool}}`):
  a problem seen for 24 hours (`now - first >= 86400`) fires `state.add_alert` once
  (`"<problem> (for a day now)"`, then marks `alerted: True` so later passes don't duplicate it), and
  `note_environment(ctx, None, now)` clears the file when the check passes.
- **The decisions log** is v1's `logs\<date>\decisions.log`, one line per decision, in v1's format,
  through `files.append_line` (the shadow compares it: SPEC 10).

**Silent questions.** 1: a broken current file is removed and recorded as lost with what it holds
(`lost_record` already copes); a broken `env_checks.json` (or an entry whose `first` isn't a finite,
non-bool time) reads as `{}` (call 2); a log folder not named
by date stays. 2: n/a. 3: `keep_logs_days` whole days, folder date `<` the cut-off; 24 hours
(`>=`) for the alert. 4: recovering twice records once (the file is gone the second time). 5: the pass
lock; the reply lane's current file is recovered only when its `pid` is dead, so a live reply run is
never touched. 6: `ctx.clock()` for the pass, real time for file times. 7: deletes retry
(`files.unlink`), log folders removed with `shutil.rmtree` (links skipped). 8: n/a. 9: `env_checks.json`
is new (`state\`, git-ignored). 10: offline is a skip. 11: an upkeep that fails leaves its own state;
the pass goes on. 12–13: n/a. 14: logs and state stay under the data root.

### Tests of step 27

A pass with fakes logs v1's decisions for v1's cases (PLAN 27): held lock, offline, PAUSE, nothing to do,
a probe that merges its reading; v1's lost-run and prune tests; an upkeep that raises; the environment
check, its 24-hour alert, and a passing check dropping its entry.

**Done when** (PLAN): a pass with fakes logs v1's decisions for v1's cases; all tests pass.

## Step 28: A pass, part 2 (about 6%)

Pins: **Q058, Z04–Z07, Z09, Z15, Z16**. Modules: `engine\trigger.py` (second part; about 650 lines in
all), `v2\thinkerer\engine\status.py` (about 300 lines), `v2\thinkerer\engine\calibrate.py` (about 150
lines), and `__main__.py` (`pass`). Read: SPEC 5.1, 7; v1 `runner\idle_runner.py` (`trigger` from the
run on, `execute`, `crash_record`, `task_key`, `run_config`, `ubuntu_wanted`, `step_ubuntu`,
`chain_needed`, `spawn_pass`, `calibrate`, `status_problems`, `write_status`, `main`), `runner\status.py`,
and the tests `test_lab: PlanExecuteTests.test_a_whole_project_build_chains_passes_only_while_it_goes_well`,
`test_phase4: CalibrationAndLogsTests`.

```python
# trigger.py
def run_task(ctx: Context, task: Task, args: argparse.Namespace, hooks: Hooks, world: World, cfg: Config,
             reading: Reading | None, now: float) -> list[RunRecord]      # its records, base first
def ubuntu_wanted(cfg: Mapping[str, Any], args: argparse.Namespace) -> bool   # Z09
def chain_needed(runs_done: int, max_runs: int, last_ok: bool, last_keep_going: bool, paused: bool,
                 force: bool) -> bool                                        # Q058
def spawn_pass(ctx: Context, *, popen: Callable[..., Any] = subprocess.Popen) -> None   # Z15
def main(ctx: Context, args: argparse.Namespace, hooks: Hooks | None = None, world: World | None = None) -> int   # Z16
# status.py
def render(ctx: Context, cfg: Config, reading: Reading | None, decision: Decision | None, problems: list[str],
           paused: bool, sections: list[str]) -> str                         # Z06
def write(ctx: Context, text: str) -> None                                   # <data>\STATUS.md
def crash_notice(ctx: Context, trace: Path, now: float) -> None              # Z16
# calibrate.py
def rows(ctx: Context, cfg: Config) -> list[dict[str, Any]]                  # Z07
def main(ctx: Context) -> int
```

- **`run_task`** (SPEC 5.4): the phase is `hooks.registry.get(task.phase or task.kind)`; the tries so
  far are `store.runs.attempts(ctx)[phase.tries_key(task)]`; `phases.build_spec` with `--model` and
  `--effort`; `task.data["ubuntu"] = ubuntu_wanted(cfg, args)` before the spec is built, for a step's
  setup to read (Z09: `[ubuntu] build_steps`, or `--ubuntu` with `--force`); the environment check; for
  a Claude step, its shared start (`bases.step_base`); the run on its player (`world.claude_run` or
  `world.agy_run`, with `quota.run_config(cfg, own and not args.force)`, the test timers and
  `watch_user` as v1); `phase.settle`; the record from `store.runs.record` (v1's fields, `phase`,
  `cost_key`, `player`, and `extra` with `sandbox_enabled`, `denials` and
  `claude.command_record(result.commands)`); and the try, with `store.runs.note_try(ctx, key,
  store.runs.try_verdict(...))`. An exception anywhere in it gives `store.runs.crash_record` and counts a
  try (v1). Records are appended with `store.runs.append`, the base's first.
- **The loop ends** as v1: after `--force`, a run that wasn't ok, or `max_runs_per_trigger` runs. Then
  shared starts are kept warm (`bases.keep_warm`, not forced, paused or dry), STATUS.md is written, the
  lock released, and `chain_needed` decides whether `world.spawn` starts the next pass (Z15:
  `pythonw.exe -m thinkerer pass --data <root> --soon chain` in `ctx.code`, detached, no window, v1's
  flags).
- **`main`** (Z16) is v1's `main` after the arguments: `--calibrate` (Z07: `calibrate.main`, reading
  each record's stored `cost_key` through `store.runs.cost_key`), `state.record_check` (not for
  `--status` or a dry run), `run`, `state.record_end` (not for `--status`, a dry run or a locked-out
  pass), and for an exception outside a run: the traceback in `<data>\logs\<date>\<stamp>-trigger-crash.txt`,
  `status.crash_notice` (v1's notice at the top of STATUS.md), and exit code 1.
- **`--dry-run`** (Z04) takes no lock, writes nothing (no state, log, record or STATUS.md) and prints
  v1's lines: the decision, the candidate tasks with their costs, and the reading's time and source.
  **`--status`** (Z05) only rewrites STATUS.md from `state.last_decision`.
- **`status.render`** is v1's STATUS.md for what the engine knows (the reading, the decision with its
  reasons and bypasses, the last runs, the problems: alerts, Ubuntu, `claude.exe`, the last run that
  failed to start) and appends `hooks.status_sections(ctx)` (the flows' parts, G4 on). Step 29 adds
  the heartbeat problem.
- **`__main__.py`**: `pass` makes the `Context` (`Context.load(args.data)`; `--projects FILE` replaces
  `ctx.projects` with `apps.read_projects(FILE)`) and returns `trigger.main(ctx, args)`; `pass` leaves
  `BUILT_IN_STEP`. Update `v2\tests\test_main.py` (`ForceOrDryRunTests` and `NotBuiltTests.CASES`,
  which asserted exit 3 while `pass` was unbuilt) so accepted `pass` flag combinations are tested
  through `check_pass` (or missing-data-root exit 1) without starting a real pass.

**Silent questions.** 1: a phase name nobody registered is a crash record (a try), so a planning bug
can't loop; a broken `runs.json` is set aside by `store.runs` (G2). 2: titles in STATUS.md are cut as
v1 cuts them. 3: v1's (`runs_done >= max_runs`). 4: n/a. 5: the pass lock is held from before the
first run to after STATUS.md is written; the chained pass starts after it is released. 6: `ctx.clock()`;
the crash file's name uses local time as v1. 7: `pythonw.exe` beside `sys.executable`; detached flags
as v1. 8: STATUS.md is UTF-8. 9: run records gain nothing new beyond G2's fields. 10: offline is step
27's skip. 11: a crash outside a run leaves STATUS.md with its notice and the lock released (`finally`).
12–13: n/a. 14: STATUS.md is under the data root; no prompt text goes into it.

### Tests of step 28

A crash outside a run writes its notice (PLAN 28); a keep-going build chains, and every other ending
doesn't (v1's `chain_needed` cases); a dry run writes nothing; `--status`; `--calibrate` with stored
cost keys; a run with a fake registry, fake phase and fake `claude_run` gives one record, base first
for a step, and one try for a failed settle.

**Done when** (PLAN): a crash outside a run writes its notice; a keep-going build chains; all tests pass.

## Step 29: Hooks (about 5%)

Pins: **A019, A020, Q032–Q034, R007–R018, R033, R034, S008, S011, S032, X038, Z18**. Folder:
`v2\hooks\` (`gate.py`, `agy_gate.py`, `heartbeat.py`, `statusline.py`), plus
`phases.AUDIT_SHELL_ALLOW` and `activity.heartbeat_problem`. Read: SPEC 4.6; v1 `runner\hooks\` (all),
`runner\audits.py` (`SHELL_ALLOW`), `runner\idle_runner.py` (`status_problems`, `HEARTBEAT_LAG`), and
the tests `test_gate_usage: GateTests`, `test_agy_gate` (all), `test_audits: ShellValidatorTests`,
`test_wsl: GateTests`, `test_lab: ProtectedTests`.

```python
# v2\hooks\gate.py and agy_gate.py: v1's, as they are (agy_gate.HOOK_NAME = "idea-thinkerer-v2-gate")
# v2\hooks\heartbeat.py, statusline.py: python <hook> [--data <root>]
# phases.py
AUDIT_SHELL_ALLOW: list[str]          # v1's audits.SHELL_ALLOW, unchanged (A019)
# activity.py
HEARTBEAT_LAG = 600
def heartbeat_problem(ctx: Context, roots: Sequence[Path] | None = None) -> str | None   # Z18
```

- **`gate.py` and `agy_gate.py` are v1's, copied as they are** (they are small, tested, and stay
  standard-library only: `gate.py` runs under Ubuntu's `python3` from `/mnt/c/...`, outside the
  sandbox). The one change: `agy_gate.HOOK_NAME` is v2's own (call 3), and `installed` looks for v2's
  `agy_gate.py` path.
- **`heartbeat.py` and `statusline.py`** find v2's data root as SPEC 4.6 says: `--data <root>`, else
  `THINKERER_DATA`, else `v2\local.toml` (`thinkerer.context.data_root`; never `parents[2]`), with
  `v2\` put on `sys.path` from the hook's own place. The heartbeat writes `<data>\state\heartbeat`
  (`files.write_text`, the time as v1 writes it) and does nothing when `IDLE_RUNNER` is set. The status
  line calls `usage.status_line` (step 14). Both never fail: any error prints nothing more and exits 0.
- **Nothing installs them in G3** (the rules above): no step changes `~\.claude\settings.json`.
- **Z18:** `heartbeat_problem` is v1's sentence ("The activity hook looks broken: ...") when the
  newest transcript is more than `HEARTBEAT_LAG` seconds newer than the heartbeat; `status.render`
  lists it with the other problems.

**Silent questions.** 1: v1's: a missing or broken gate file allows only reading (S008, S011); a broken
data root makes the heartbeat and status line do nothing. 2: v1's path checks (R009: `..`, other case,
`/mnt/c` forms; R010: double-encoded paths; R015: chaining, pipes, `$(...)`). 3: v1's. 4: installing
the agy hook twice changes nothing (R014). 5: the heartbeat's write is atomic; the status line holds
the usage lock (step 14). 6: the heartbeat writes the real time. 7: v1's path normalising (drive letter
and case ignored). 8: n/a. 9: `state\heartbeat` as v1. 10: n/a. 11: the hooks never block Claude Code.
12: none (standard library). 13: n/a. 14: the status line keeps only the usage numbers (Q038); the
gates are what keeps runs inside their folders.

### Tests of step 29

v1's gate tests' cases (PLAN 29) on `v2\hooks\`; the heartbeat and status line run as processes with
`--data <temporary root>` (and with `THINKERER_DATA`): each writes there and nowhere else, and nothing
with `IDLE_RUNNER`; Z18's two cases; `agy.norm` and `agy.matches` agree with `v2\hooks\gate.py`'s on
v1's path cases.

**Done when** (PLAN): v1's gate tests' cases pass; all tests pass.

## Step 30: Engine API and Windows tasks (about 6%)

Pins: **Z01–Z03, Z24**. Modules: `v2\thinkerer\engine\api.py` (about 250 lines now),
`v2\thinkerer\engine\schedule.py` (about 250 lines), and `__main__.py` (`schedule`, `shortcut`).
Read: SPEC 4.3, 5.3, 5.7; v1 `runner\schedule.py` (all), `runner\webui.py` (`make_shortcut`, and the
"Do it now", pause and resume handlers), and v1's `test_schedule` if any.

```python
# api.py
def queue(ctx: Context, hooks: Hooks, world: World, *, now: float) -> Queue    # trigger.plan, as a dry pass sees it
def next_chance(cfg: Mapping[str, Any], reading: Reading | None, now: float) -> float | None
def now_running(ctx: Context) -> dict[str, dict[str, Any]]        # lane -> its live current file
def start_task(ctx: Context, kind: str, target: str, *, spawn: Callable[[list[str]], None] | None = None) -> None
def start_pass(ctx: Context, why: str = "ui", *, spawn: Callable[[list[str]], None] | None = None) -> None
def pause(ctx: Context) -> None
def resume(ctx: Context) -> None
def paused(ctx: Context) -> bool
# schedule.py
TASK = "Idea thinkerer v2"
WAKE_TASK = "Idea thinkerer v2 (wake)"
SHORTCUT = "Idea thinkerer v2"
def time_limit(runs: Mapping[str, Any]) -> int                    # Z01
def quote(text: str) -> str                                       # v1's q
def common_parts(ctx: Context, pythonw: Path, extra_args: str) -> str
def install(ctx: Context, *, ps: Callable[[str], subprocess.CompletedProcess[str]] | None = None,
            pythonw: Path | None = None, name: str | None = None, extra_args: str = "") -> int   # Z01, Z02
def uninstall(ctx: Context, *, ps=None, name: str | None = None) -> int
def show(ctx: Context, *, ps=None, name: str | None = None) -> int
def start(ctx: Context, *, ps=None, name: str | None = None) -> int                              # Z03
def make_shortcut(ctx: Context | Path, *, ps=None, pythonw: Path | None = None) -> int           # Z24
def main(ctx: Context, action: str, *, ps=None, name: str | None = None, extra_args: str = "") -> int
```

- **`api.queue` is the pass's queue** (SPEC 5.3, finding 10): it calls `trigger.plan` with the same
  config, reading and options as a dry pass, so "Do it now" offers exactly what a pass would run.
- `next_chance` is when the spend zone opens (`reset - spend_zone_minutes`, or `now` inside it), `None`
  with no active window. `now_running` reads both lanes' current files and keeps those whose `pid` is
  alive. `start_task` checks `kind` against `__main__.TASK_KINDS` and `target` (one line, at most 400
  characters), then starts `pythonw -m thinkerer pass --data <root> --soon ui --force --only <kind>
  --target <target>` detached (SPEC 5.7); `start_pass` starts `pass --data <root> --soon <why>`.
  `pause` writes `<data>\PAUSE` and clears Run now (`state.clear_run_now`); `resume` removes `PAUSE`.
- **`schedule.py` is v1's** PowerShell, with v2's task names, the action `pythonw.exe -m thinkerer
  pass --data <root>` in `ctx.code`, and the same settings: every 15 minutes, `IgnoreNew`, v1's
  `time_limit`, the battery flags from `run_on_battery`, an interactive logon, limited rights; the wake
  task's triggers and its fallback to logon and unlock (Z02). `make_shortcut` makes `"Idea thinkerer
  v2.lnk"` on the desktop, running `pythonw.exe -m thinkerer web` in `ctx.code` (Z24). `ps` runs a
  PowerShell script (default: `powershell -NoProfile -NonInteractive -Command -` with the script on
  stdin, no window); tests pass a fake that records the scripts and registers nothing.
- **`__main__.py`**: `schedule <install|uninstall|show|start>` forwards `--name` and `--args` to
  `schedule.main`, and `shortcut` calls `schedule.make_shortcut(code)` (so `shortcut` needs no
  `--data`, while `make_shortcut` also accepts a `Context`); both leave `BUILT_IN_STEP`, and
  `v2\tests\test_main.py`'s `NotBuiltTests.CASES` drops both.

**Silent questions.** 1: a broken PAUSE file is still a PAUSE file (it exists). 2: `target` is one line
(no `\r`, `\n` or NUL), passed as one list item, never through a shell; PowerShell strings go through
`quote` (v1's single-quote doubling), so a path with `'` or spaces stays one string. 3: at most 400
characters; v1's time limit. 4: installing twice replaces the task (`-Force`, v1). 5: `pause` and
`resume` touch one file each; Run now's file is cleared under its lock (step 11). 6: n/a. 7: paths
quoted; `pythonw.exe` beside `sys.executable`. 8: n/a. 9: n/a. 10: n/a. 11: a failed PowerShell call
prints its error and exits 1. 12–13: n/a. 14: the tasks run as the user, with limited rights; nothing
installs in G3.

### Tests of step 30

`api.queue` equals the pass's queue for the same data (PLAN 30, with fakes); the install script's
settings match v1's for the same config (PLAN 30's "task XML": v1 makes the task with PowerShell, so the
script is what is compared); uninstall, show and start scripts; the shortcut's script; `start_task`'s
command line, and a target with a newline refused.

**Done when** (PLAN): `api.queue` equals the pass's queue for the same data; the task's settings match
v1's; all tests pass.

## Calls made in this brief (for the checker)

1. **A phase's callables take the task** (`prompt`, `writable`, `wrap_up_writable`, `settle`,
   `tries_key`, `cost`, `setup`), not the `Work` of SPEC 5.4's sketch, since SPEC 4.4 also gives
   proposals, audits, maps and requests settle functions, and those have no work item. A phase on a work
   item reads its work through the task (`task.app`, `task.work`). `due` keeps SPEC's `Work`. A
   `cost_key` field is added, since the models key (`execute`) and the costs key (`step`) differ.
2. **Caches are remade, not set aside**: `usage.json`, `gemini_usage.json`, `ubuntu.json`, `heartbeat`
   and `env_checks.json` read as missing when broken and are overwritten by the next reading (RECIPE
   8.1's "set aside" is for records that are kept).
3. **What v2 installs later has names of its own**: agy's hook entry `idea-thinkerer-v2-gate`, the
   tasks `Idea thinkerer v2` and `(wake)`, the shortcut `Idea thinkerer v2`. v1's entries are never
   changed, so v1 keeps working beside v2 and after a fallback. Nothing installs in G3. The env names
   `IDLE_RUNNER` and `IDLE_RUNNER_GATE` stay v1's, so either version's hook guards either version's
   agy runs with the same rules.
4. **`fresh_quota` falls back to the saved reading** (up to a week old) when agy can't answer; v1 gave
   none, so a Gemini job waited even with a known, recent reading.
5. **Only v2's own transcripts are ever deleted.** v1's `lab` folders (from `local.toml`'s new optional
   `v1_root`) are skipped as the user's activity while side by side, and never deleted.
6. **`players.json` is protected from runs** (new): a run must never change who does its own jobs.
7. **`agy.py` starts in step 23** with its settings, since PLAN's appendix gives R019 there; step 25 adds
   the rest.
8. **Each run has its own gate and settings files** (`state\run-files\<run_id>\`), since the reply lane
   and the main lane run at once (SPEC 4.3 says "per-run gate/settings files").
9. **E39 changes two kept lines**: the default player is `low`, not `claude` (G003), and Gemini's report
   runs at medium, not low (K004).
10. **G013 moves from step 16 to step 18** (PLAN's appendix is changed in this commit): it is
    `decide_with_players`, which needs step 17's and 18's `decide`.
11. **The week card's content and the limit choices are built as data in step 15** (Q067, Q068, Q083,
    Q092, Q093), since PLAN gives those lines to step 15; the page draws them in the web steps.
12. **New sentences**: Run now's two bypasses (step 17), the environment check's problems and alert
    (step 27), and a source that couldn't plan (step 21). Everything else is v1's word for word.
13. **E59's slot rule**: a work counts as active from its first run until it is done; no new item starts
    while `len(active) >= max_active_items`; at most one new item a pass.
14. **A Claude run's id is unique**: a clash with an existing run's files waits a second for a new id.
15. **Acceptance tests are hashed with `\r\n` read as `\n`**, so git's line endings on Windows don't
    change a sealed hash.

## Checked by Gemini (Neon, 2026-12-20)
- Step 14 (`usage.py`): clarified that `from_dict` and `status_line` validate `util`/`used_percentage` in `0 <= util <= 1000` (percent), whereas `parse_event` validates `0 <= utilization <= 10` before multiplying by 100.
- Step 15 (`quota.py`, `test_step15.py`): fixed `limit_value("window_cap", ...)` to use `config.whole(value, config.CAP_MIN, 100)` so `100` ("All of it") is saved as `100` (while `apply_settings`/`player_limits` clamp 100 to 97 via `config.clamp`), added `limit_value("window_cap", 100) == 100` to `test_step15.py`, and made non-finite/bool `until` handling explicit under RECIPE 8.1.
- Step 16 (`quota.py`): clarified `parse_quota`/`parse_group` checks `remaining_fraction` in `[0, 1]` and `reset_time` in `(0, LATEST]`, and `fresh_quota` treats a non-finite/out-of-range saved `at` as broken (`None`).
- Step 17 (`decide.py`): specified `force` precedence over `run_now` in `bypassed` labels, and noted `from_dict` rejects non-finite/bool `task.cost`.
- Step 18 (`decide.py`, `test_step18.py`): narrowed `is_other_player` to `task.player in ("gemini", "agy_claude")` so `"skip"` is never treated as another player, and added that assertion to `test_step18.py`.
- Steps 19, 23 and 24 (`wsl.py`, `claude.py`): moved `wsl.LOGIN_ERROR` from step 24 to step 19 so step 23's `claude.logged_out` can import it; clarified in step 24 that a missing explicit `exe[0]` or `OSError` from `popen` returns an `error:` stop (matching `test_step24.py`) and that non-finite `login`/`checked`/`login_failed` values in `ubuntu.json` count as missing.
- Step 21 (`queue.py`): fixed v1's `item.json` key name from `"checked"` to `"checks"` (`lab.record_checked`), and fixed `final_check` on a spent weekly quota to follow SPEC 5.5 / RECIPE 2.2 / E19 (never falling back to the builder's own family: a Claude-built app's `final_check` becomes `"skip"`, never `"claude"` or `"agy_claude"`).
- Step 25 (`agy.py`): fixed `agy.run`'s `run_id` to `YYYYMMDD-HHMMSS-<kind>` (matching `store.runs.ID_RE`, which rejects v1's `-gemini` suffix and would crash `store.runs.record` in step 28), and added optional `ubuntu` and `five_cap` parameters (defaulting `five_cap` from `quota.player_limits` and `player` from `spec.meta`).
- Step 26 (`bases.py`): added optional `settings_of` callback to `keep_warm` so rules-change checks (`same_settings`, R050) stay decoupled from `flows`.
- Step 27 (`trigger.py`): aligned `note_environment`'s `env_checks.json` shape (`{problem: {"first", "alerted"}}`) and `problem=None` clearing behavior with `state.add_alert` (which does not deduplicate) and `test_step27.py`, plus RECIPE 8.1 finite check on `first`.
- Steps 28 and 30 (`__main__.py`, `schedule.py`): added the required `v2\tests\test_main.py` updates when `pass`, `schedule` and `shortcut` leave `BUILT_IN_STEP`; typed `schedule.make_shortcut(ctx: Context | Path, ...)` so `python -m thinkerer shortcut` works without `--data`; and added optional `name`/`extra_args` parameters on `schedule.*` to forward `__main__.py`'s `--name` and `--args` flags.
- Checked all 15 calls and `test_step14.py`–`test_step30.py`: all 15 calls are sound, all v1 sentences match word for word, and no acceptance test touches the outside world.

## Brief fix (Claude Opus, 2026-12-20)
- test_step29.py, `Files.test_the_hooks_are_v2s_own_and_standalone`: it asserted the word "thinkerer" is absent from `gate.py` and `agy_gate.py`, which `agy_gate.HOOK_NAME = "idea-thinkerer-v2-gate"` (call 3, asserted on the next line) and v1's docstring contradict; it now loads each gate in an isolated Python (`-I`: no PYTHONPATH, no cwd) and checks it loads with no `thinkerer` module imported (RECIPE 6.3; for the other family to check).

## Brief fix after the group check (Claude Opus, 2026-12-20)
The group fix of G3 (`v2\steps\G3-check.md`, parts 1 and 2) changed what this brief says in these places (RECIPE 7.4):
- Step 20 (`phases.build_spec`): `meta` also holds `brief` when `task.data["brief"]` is a non-empty string, so a lost brief run's half-written brief becomes its draft (M7).
- Step 21 (`queue.build`): the order is `collect`, `order`, `--only`, `--target` (or else `held_by_you`), and only then `limit_active`, then the players, the quota holds and the skipped checks: the slot rule chooses among the builds that may run (M1).
- Step 24 (`wsl.CHECK_SCRIPT`, `wsl.check`): the check also looks for Ubuntu's own agy (`~/.local/bin/agy`) and saves `"agy"` in `ubuntu.json` (its path, or ""); `ready` is unchanged, since it is about Claude's runs (S4).
- Step 25 (`agy._rule_path`): a rule path with one leading `/` (`Read(/raw_data/**)`, Claude Code's "from the project's top") is under the run's folder on both sides, in Ubuntu as its `/mnt` path, never Ubuntu's root; `//...` stays absolute (M2, safety).
- Step 25 (`agy.hook_entry`, new `agy.command_word`; `agy_gate.install`): each word of the hook's command (the Python, the script) is put in double quotes when it holds a space; without one the command stays `<python> <code>/hooks/agy_gate.py`. agy hands the command to cmd.exe as written and skips a hook that fails (M3, safety). This is a second change to step 29's "v1's `agy_gate.py`, as it is".
- Step 25 (`agy.run`): it takes `last_activity: Callable[[], float | None] | None = None`, as `claude.run` does (S7); the reading saved after a run never replaces one up to `quota.QUOTA_EVERY` seconds newer (S8); a changed file with no path from the run's folder (another drive) is named in full (S9).
- Step 27 (the environment check): an agy run in Ubuntu gets Ubuntu's readiness and then a check of its own (`"ubuntu agy"`), "agy isn't installed in Ubuntu" when the saved `agy` isn't a path (a new sentence, call 12); `find_agy` (agy.exe) is checked only for an agy run on Windows (S4).
- Step 27 (`note_environment(ctx, problem, now, *, check=None, passed=None)`): `env_checks.json` is `{problem: {"first", "alerted", "check"}}`; each problem keeps its own day, a passing check clears only its own problems, a check that didn't run for this run leaves its own, and a check that finds a new problem drops its old one; `note_environment(ctx, None, now)` with no `passed` still clears the file (M4).
- Step 27 (`load_config`): it also sets `ctx.config` to the config file as read this turn, without the settings (S3).
- Step 27 (the pass): a new `trigger.pin_run_now(p, now)` pins a Run now with no end to the active window's reset in each turn, before the decision, except in a dry run (S5).
- Step 27 (`recover_lost_runs`): the LOST record, then the work settled, then the current file removed, so a file that can't be removed never leaves its work unsettled (S6).
- Step 28 (`run_task`): an exception before the run's result gives `store.runs.crash_record`; one in `phase.settle` keeps the run's own record (its id, log, usage, cost, model, player and stop), failed, with the crash in its note and the traceback in `logs\<date>\<run id>-settle-crash.txt`, and counts a try (M5).
- Step 28 (`run_task`): `watch_user` is `not (force or task.keep_going or run_now)`, with Run now from `quota.run_now_on` (M6), and `world.claude_run` gets `last_activity=lambda: world.last_activity(ctx)` (S7).
- Step 30 (`schedule.run_powershell`): the default `ps` is `powershell -NoProfile -NonInteractive -Command <schedule.BOOTSTRAP>` with the script on stdin as UTF-8; the bootstrap reads stdin as UTF-8, runs it whole, writes its output as UTF-8 and exits with 1 when the script's last statement failed, as v1's `-Command <script>` did. `-Command -` read the script in the console's code page and line by line (S11).
- Step 29's acceptance test (`test_step29.py`, `Files.test_the_hooks_are_v2s_own_and_standalone`): besides the `-I` import probe, an `ast` walk of `gate.py` and `agy_gate.py` fails on any `import thinkerer...` or `from thinkerer... import` anywhere in the file (inside a function or under `if __name__` too), as Gemini's brief fix check asked; it fails on a scratch gate copy with an import inside a function (RECIPE 6.3; the conductor reseals `MANIFEST.json`; for the other family to check).
