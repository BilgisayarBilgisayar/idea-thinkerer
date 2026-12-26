# Brief for group G5: ideas and rules (steps 35–40 and 109–112)

**Written 2026-12-26. No step starts before Gemini has checked the whole brief and its acceptance tests (RECIPE 4.2e).**

Written for the builder of each step (Claude Sonnet; Opus on a retry) and for Gemini, who checks this brief and its acceptance tests before any
step starts. It follows **build recipe version 1.4** (`v2\RECIPE.md`), `v2\PLAN.md` G5 and `v2\SPEC.md` sections 3.3, 5.3, 5.4, 5.6, 5.10, 5.14, 7 and 13. Where this
brief and SPEC.md disagree, SPEC.md wins and the step's report says so; what the brief settles where SPEC leaves it open is in "Calls made in this
brief" at the end.

**What G5 makes:** the way from an idea line to an approved app, with the guesses, the pretend user and the questions on the way; the shelf and taste; what
v2 learns from notes and use; suggestions; and the rules every run follows. About 73% of a 5-hour window.

The steps are built in this order. The builder's effort goes on by turns from G4 (trial X1):

| Step | What | Effort |
|---|---|---|
| 35 | Propose | medium |
| 109 | Guesses and open points | high |
| 110 | The pretend user, and playing an app in words | medium |
| 36 | Decide and approve | high |
| 37 | The shelf and taste | medium |
| 111 | Learning from chats and use | high |
| 112 | Suggestions | medium |
| 38 | Rules | high |
| 39 | Privacy and data rules | medium |
| 40 | A rule from the conversation, and the privacy switches | high |

## Rules for every step of G5

The "Rules for every step" of `G1-brief.md` to `G4-brief.md` hold unchanged. In addition:

- **The report has eight sections now** (RECIPE 20.8): `## Ideas this opened` stands between `## Not tested` and `## Left undone`. At most three bullets, or `none`: what is
  nearly free now because of what was built, what it would cost now, and what later. An idea there is never built in the step. `test_reports.py` asks for it from step 35 on.
- **The whole suite** is `python v2\tests\run_all.py` (about half a minute). It counts the tests, so a file that can't be imported is a failure.
- **Acceptance tests** are `v2\tests\acceptance\test_step35.py`, `test_step109.py` and so on. The builder never changes them, the manifest or a gate file. If one is
  wrong, stop and say why.
- **A flow saves its history itself.** Nothing in `engine` commits after a run. A `settle` that changed `ideas\` or `projects\` ends with `store.history.commit(ctx, repo,
  message, paths)`, naming its files. A commit that fails is logged there and never fails the run.
- **No clock decides whether a run wrote its file** (`test_clocks.py`). The file is new, or its text or status changed.
- **What another program does is looked up** (RECIPE 20.4): where this brief quotes a page, the sentence and the day are given. Where it doesn't and the step
  depends on one, the report says so under Doubts.
- **An app is read through its copy and its records, never in the user's folder.** `rules.reply_reads(ctx, app)` gives the folders and the deny rules. When it raises
  `RulesUnreadable`, no run on that app starts.
- **A module that isn't a flow** gets its line in `registry.NOT_FLOWS`, and its name in the list that `test_the_folder` in `test_registry.py` compares.
- **All ten acceptance test files pass together** on a throwaway version (RECIPE 20.5, 2026-12-26), and every test in them fails on empty modules. What that trial found is in this brief already.

---

## Step 35: Propose (about 7%)

Pins: **I002, I003, I005, I009, I010, I011** (I011's suggestion run itself is step 37). Modules: `v2\thinkerer\flows\proposal.py` (about 300 lines now; step 36 adds to it),
`v2\thinkerer\flows\pictures.py` (about 60; in `NOT_FLOWS`: "the names of the drawings a cover can show"). Read: SPEC 3.3, 5.3, 5.4, 7; v2 `store\ideas.py`,
`store\attachments.py` (`folder`, `merge`, `prompt_note`), `engine\phases.py` (`Phase`, `render_prompt`), `flows\reply.py` (how a flow is written); v1
`runner\idle_runner.py` 479–492 and 2632–2806, `runner\tasks.py` 543–606, `runner\drawings.py` 93–173.

```python
# flows\pictures.py
PICTURES: Mapping[str, str]             # v1's names and words, unchanged
def text() -> str                       # "- film: a film strip: films, video, TV", one line each
def picked(value: str) -> str           # v1's `picked`: the name, or ""

# store\ideas.py
def links_problem(ctx: Context) -> str | None                  # BROKEN_LINKS when ideas\inbox.json exists and can't be read as a dict

# flows\proposal.py
TOOLS = ("Read", "Glob", "Grep", "Write", "Edit")
ORIGIN = "Your ideas"

def apps_named(ctx: Context, text: str) -> list[str]           # apps from apps.apps(ctx, sync=False) named in `backticks`, any case (v1's projects_named)
def app_of(ctx: Context, line: str) -> str | None              # the app of a line marked (project `name`): the last mark counts
def note_decisions(ctx: Context) -> int                        # upkeep: ideas.detect_decisions on what is there, saved; how many are new
def link_found(ctx: Context) -> int                            # upkeep: links each proposal whose `Inbox line` is in the inbox without a link
def open_count(proposals: Sequence[ideas.Proposal]) -> int     # those with status PROPOSED
def next_idea(ctx: Context, cfg: Config, proposals: Sequence[ideas.Proposal]) -> str | None
def waits_for_answers(ctx: Context, key: str) -> bool          # step 109 fills it in; False until then

class Proposals:                        # FLOW = Proposals()
    name = "proposal"
    stages = {"proposal": ..., "app_proposal": ..., "alert": ..., "app": ..., "done": ...}
    def things(self, ctx) / stage(self, ctx, thing) / tasks(self, ctx, cfg, now)

PROPOSE: phases.Phase                   # registered in phases.REGISTRY when the module is imported, once
```

1. **Which idea is next** (`next_idea`; I009, I010). The first line of `ideas.load_inbox` that isn't in `ideas.links`, has tries left (`runs.exhausted` with
   `runs.tries_key("propose", line=line)`), and doesn't wait for answers. None while `open_count` has reached `[runs] max_open_proposals`. An `inbox.json` that is there but
   can't be read (`ideas.links_problem(ctx)`) means **no** proposal at all, since every idea would be written up again: `next_idea`, `tasks` and `link_found` all check
   `ideas.links_problem(ctx)` first and do nothing without touching or setting aside `inbox.json` (`ideas.link` sets aside a broken file). `Proposals` reports that broken file
   as a waiting `"alert"` stage (`StageKind("user", "{text}", "/ideas")`, urgency 1, `ask = ideas.BROKEN_LINKS`), so it surfaces in Needs you instead of failing silently.
2. **The task**: `Task("propose", line, [costs] propose, band=BANDS["propose"], target=<idea key>, phase="propose", data={"line": line, "file": <stem>.md})`, with the stem from
   `unique_slug(slugify(line), taken_stems(ctx))`. `apps_named` matches every app from `apps.apps(ctx, sync=False)` (both `projects\` folders and `projects.toml`, any case), so a
   broken `projects.toml` can't hide an app. `privacy` is `"strict"` when any app it names is strict (`rules.strict_app`). At most one a pass.
3. **The run.** `role="proposal"`, `job=None`, `cost_key="propose"`. It works in `ideas\`. It may write the proposal's file and `learned.md`; at the wrap-up only the proposal.
   Denied, besides what the named apps' rules say: `Edit` on `inbox.md` and on `about-me.md`. `add_dirs` are the folders `reply_reads` gives for each named app. `rules.reply_reads`
   itself checks `apps.projects_problem(ctx)` and raises `RulesUnreadable` when `projects.toml` is broken (so no caller can receive an empty deny list for a strict app's copy); if
   it raises, the setup raises too, and the crash record names the app.
   **A line marked for an app** (`app_of`) gives a proposal in `projects\<app>\proposals\`, not in `ideas\proposals\` (SPEC 3.3), and the link names the app. Setup ensures
   `projects\<app>\proposals\` exists and `projects\<app>\` is in `add_dirs`, and `propose.md` accepts the given path whether it is under `ideas\` or `projects\<app>\`. An app named
   in the text without the mark is only read.
4. **The prompt** is `propose.md` with v1's values: the line, the origin, the path, the note on the named apps, the attachments' note (I002; none and no folder made when there are none:
   I003), the decisions to record, and `{{pictures}}` from `pictures.text()` (I005). In the note on a named app, v1's "at `<your folder>`" becomes the copy.
   The template's "Where it lives" says `lab\<slug>\app\` in v1; here it says "A new app, or `<app>`, worked on in its own copy and put in your folder when you say so".
5. **Settling.** It did its job when the file is there and its status is PROPOSED. The name was free when the task was made, so being there is enough. Then, in this order:
   `ideas.link(ctx, line, proposal=<file>)`; the idea's attachments move to the proposal's folder (`attachments.merge(..., move=True)`: I002); the unlearned decisions from
   `ideas.load_decisions(ctx)` are marked learned, but only when `learned.md` names each one's proposal (don't rely on `build_spec` mutating `task.data`); one history commit per
   repo touched (`"ideas"` for `inbox.json`, `learned.md`, and new-app proposals; also `"projects"` for an app-marked `projects\<app>\proposals\<stem>.md`). Crashing between two of
   these leaves a proposal whose link is missing: `next_idea` therefore also skips a line that some proposal already has as its `Inbox line`, and `link_found` links it. `next_idea`
   and `tasks` themselves write nothing: a dry run and the page's queue ask them too.
   **A run never decides** (changed after the step was built, from its builder's safety doubt): a proposal that is there with another status didn't do its job (v1's note: `the proposal's status is <status>, not PROPOSED`), but the program sets it to
   PROPOSED, its `Inbox line` to the task's, and puts it into `state\proposals.json` as PROPOSED. The next `link_found` links it, so the user is asked. `link_found` also sets a status back for a run that ended before its settle, but only for a proposal
   that `state\proposals.json` doesn't know: an answer of the user is never overwritten. The attachments move before the link is made. Without a file: `the run didn't write the proposal`.
6. **Its stages.** `Proposals.stages` lists every stage name `stage()` can return (`"proposal"`, `"app_proposal"`, `"alert"`, `"app"`, `"done"`), since `needs._of` treats an unlisted
   name as a broken flow. A proposal with status PROPOSED waits for the user: `proposal` for a new app, at `/idea/{idea}#decide` (`thing.idea` falls back to `p.stem` when
   `p.inbox_line` is empty); `app_proposal` for one about an app, at `/app/{app}?tab=work#decide`. `app_proposal` joins `proposal` in `URGENCY` (place 5). The question is
   `"{title}" is written up: approve it, ask for changes, or say no.` `since` is the `since` of `state\proposals.json` (defaulting to `0.0` when missing or not a finite number).
   APPROVED, REJECTED and REVISE are `app` or `done` until step 36 says more. An audit setup isn't this flow's (step 49 on), and is skipped here.

7. **Decisions are noticed by a program** (`note_decisions`, with `link_found` in `Hooks.upkeep` through `registry.hooks`): each change of a status by the user is one entry in `state\decisions.json`, as v1's pass did. The dry run runs no upkeep.
   Only a change **from** PROPOSED, REJECTED or APPROVED is the user's: a first sight is none (I008), and from REVISE it can be the revise run's own. `link_found` runs first.

**Silent questions:** *Two ideas with the same text?* The line is the key, so they are one idea (v1). *A line edited while its proposal is being written?* The link is made for the line
in the task; the edited line counts as a new idea, as in v1. *The user deletes `ideas\proposals\x.md`?* The link stays, so it isn't written again (v1). *A named app's rules can't be read?* The
try counts, and after `max_attempts` the idea is listed as failed twice.

### Tests of step 35

The builder's own, in `v2\tests\test_proposal.py`, are v1's cases for the pins above, and:
- a fake run that writes a proposal leaves it PROPOSED, linked, with its attachments moved, and one commit in `ideas\`;
- a crash after the file and before the link: the next pass links it and writes nothing again;
- a broken `inbox.json` gives no task and says so;
- an idea that names a strict app gives a strict task, and the run's folders hold the app's copy, never the user's folder.

---

## Step 109: Guesses and open points (about 8%)

Pins: **E77**. Modules: `v2\thinkerer\flows\wishes.py` (about 330 lines now; step 110 adds to it), `v2\thinkerer\store\ideas.py` (`edit_idea` cleans up `ideas\wishes\<key>.json` and
`ideas\wishes\<key>\` after writing `inbox.md` on both edit and remove, without importing `flows.wishes`). Prompts: `guess.md`, `lineup.md`. Read: RECIPE 20.7, SPEC 5.14 (first part);
v2 `flows\proposal.py` (step 35), `flows\reply.py` (`parse`, `send`), `store\journal.py` (`action`), `engine\phases.py`, `engine\decide.py` (`TASK_KINDS`),
`store\runs.py` (`COST_KEYS`, `tries_key`), `engine\queue.py` (`BANDS`, `_sort_key`), `config.py` (`_limits`), `config.default.toml`.

```python
# flows\wishes.py
KINDS = ("looks", "layout", "flow", "timing", "wording", "defaults", "scope", "data_shape")
ALWAYS_ASKED = ("money", "privacy", "deleting", "installing", "reach", "irreversible")      # RECIPE 3.3
ASKED = 7                               # points the user gets at most
MAX_REPLY = 20_000                      # characters of a run's answer

@dataclass(frozen=True)
class Option:  id: str; text: str; guesses: tuple[int, ...]            # "a", "b", ...
@dataclass(frozen=True)
class Point:                            # as in wishes\<key>.json
    id: str; kind: str; text: str; options: tuple[Option, ...]; state: str       # "settled", "open", "later"
    visual: bool = False
    pretend: Mapping[str, Any] | None = None     # {"option", "sure", "from", "at"} (step 110)
    answer: Mapping[str, Any] | None = None      # {"option"} or {"text"}
    source: str | None = None                    # "said", "knew", "decided"

@dataclass(frozen=True)
class Wishes:
    line: str; guesses: tuple[str, ...]; points: tuple[Point, ...]; suggestions: tuple[str, ...]; skipped: bool; at: float
    lined_up: bool = False               # set by lineup's settle (in older JSON without it, bool(p* points))

class BadAnswer(ValueError): ...

def path(ctx: Context, key: str) -> Path                     # ideas\wishes\<key>.json, through files.safe
def load(ctx: Context, key: str) -> Wishes | None            # None: there is none, or it can't be read
def parse_guess(text: str) -> str                            # its bullets, 3 to 30, 6,000 characters at most; else BadAnswer
def parse_lineup(text: str, guesses: int) -> tuple[list[Point], list[str]]       # (points, suggestions)
def next_run(w: Wishes | None, cfg: Config) -> str | None    # "guess", "lineup", "pretend" or None, from the file alone
def asked(w: Wishes) -> list[Point]                          # what the user gets now, in order
def answer(ctx: Context, key: str, given: Mapping[str, Mapping[str, str]]) -> int        # the timeline's seq
def just_write(ctx: Context, key: str) -> int
def points_text(w: Wishes | None) -> str                     # for propose.md's {{points}}; "" when there is nothing
FLOW = ...                              # name "wishes"; the stage "idea_points"
```

1. **Which ideas.** A line of the user's that names no registered app (`proposal.apps_named` is empty). Every other line goes straight to `propose`. `wishes.FLOW.tasks` returns `[]`
   whenever `ideas.links_problem(ctx)` or `apps.projects_problem(ctx)` is non-empty (so a broken `inbox.json` stops `wishes` as well as `propose`, and a broken `projects.toml` never lets
   a strict app's idea be guessed). Guessing follows `next_idea`'s order, one idea at a time, and stops while proposals waiting for a decision **plus ideas waiting for answers** have
   reached `[runs] max_open_proposals`: ten new ideas must not become seventy questions.
2. **The path is read from the file, never from a state kept beside it** (`next_run`). `skipped`, `[wishes] guesses = 0`, or a run of this idea that has used up its tries: None, and the
   proposal is written as in v1. (Used up after the line-up, which only step 110's `pretend` can do: its points are asked without it.) Fewer guesses than asked for: `guess`. `not w.lined_up`: `lineup` (using `lined_up` rather than "no points", so a lineup where every point became a
   suggestion never loops, and `Noted` points added during play in step 110 never skip `lineup`). An open point without `pretend`: `pretend` (step 110; until then no task is made for it
   and the points are asked without it). `proposal.waits_for_answers` is true while `next_run` gives something or `asked` isn't empty. If `wishes\<key>.json` exists and is unreadable
   JSON, `load` returns `None` without writing; every writer (`settle`, `answer`, `just_write`, `change_answer`) runs under `ctx.lock(f"wishes-{key}")` and calls `files.set_aside`
   before overwriting a broken file (RECIPE 8.1). **Where a journal action is open too, its lock is always taken first** (`journal.action`, then `wishes-<key>`, then `known`), in this step and in step 110: two
   writers that take them the other way round would wait for each other.
3. **The runs** use `task.kind = "wishes"` (with `target=<idea key>`) and three phases, `guess`, `lineup` and `pretend`, each with **no tools** (`tools=[]`), nothing writable, `cwd` a folder of its own under `state\wishes\` that
   the settle removes, and its answer in `RunResult.reply`. Claude Code's reference (looked up 2026-12-26): `""` for `--tools` disables all built-in tools, which is what `claude.command` makes of
   an empty list; the unit test looks at that command line. A guess is `step` 1 to 5 of the same task. Its prompt never holds another guess, nor says that there are others.
   `guess` and `pretend` run on the fast model (`[models] guess = "sonnet"`, `pretend = "sonnet"`), `lineup` on the strong one (`"opus"`), all on medium effort. Costs: 0.5, 1 and 0.5.
   Proposals have no player's job, so all of this runs on Claude, as `propose` does.
4. **What a guess is given:** the idea's line, `about-me.md`, `learned.md`, and from step 111 on the sums of use of apps that aren't strict (one function, `known(ctx)`, makes this text; both
   it and `pretend` use it). It answers with bullets, `- <what>: <what the app does>`, most important first: what opens first, what each thing does, what it remembers, what it doesn't do.
5. **The strong run only lines up; the program decides** (`parse_lineup`). The answer is one fenced `json` block:
   `{"points": [{"kind": "layout", "text": "What opens first?", "visual": true, "options": [{"text": "today's list", "guesses": [1, 3]}, ...]}]}`, in the order of how much each changes the app.
   `"visual"` is optional (defaults to `False`, must be `bool` when present).
   - One guess in all behind a point (when `guesses > 1`, and **never** for `ALWAYS_ASKED`): it becomes a suggestion (its option's text).
   - All of them behind one option: `settled`. **But never for `ALWAYS_ASKED`**, which stay open even when all agree (or have only one guess).
   - Otherwise `open`.
   - Points get the ids `p1`, `p2`, ... and options `a`, `b`, ... here, whatever the run wrote. BadAnswer for: no block or two, no points, more than 40, an unknown kind, no option
     or more than four (one is enough: a point that all agree on has one, and so has a money point that is asked all the same), an empty `guesses` list, a `bool` or non-`int` or
     guess number outside `1..guesses` or standing under two options of one point, a point or option text that is empty or over 200 characters.
6. **What is asked** (`asked`): the open points of `ALWAYS_ASKED` first, then the others in their order, `ASKED` at most. Of what doesn't fit, a point of `ALWAYS_ASKED` becomes `later` (the guide
   book asks it: step 43), and any other is decided: the pretend user's option, else the one most guesses are behind, else the first; `source` is `decided`. This overflow capping runs
   in `lineup`'s settle here, and moves to `pretend`'s settle in step 110 (so `pretend` answers and `knew`-settles points before capping what remains to `ASKED`).
7. **Answering** (`answer`) is one journal action (kind `answers`, its task `{"kind": "propose", "target": <key>}`) that writes the file and one timeline entry (`who` you, `kind` answer, the questions and
   answers in words). `given` is `{"p2": {"option": "a"}}`, `{"option": "decide"}` for "You decide", or `{"text": "..."}` in the user's own words (1 to 500 non-blank characters).
   Empty `given`, a point that isn't open, or an id, option or text that isn't valid: ValueError, and nothing is written. Points may be answered a few at a time. "You decide" gives
   `source` `decided`. **Just write it** (`just_write`) works even before `wishes\<key>.json` exists (creating it with `skipped=True` and `line` from the inbox), in one journal action
   returning `seq`; it keeps what was answered, and what was open is `decided`, but for `ALWAYS_ASKED`: those become `later` (changed after the step was built, from its builder's safety doubt).
8. **The stage** `idea_points` (URGENCY place 5) while `asked` isn't empty and nothing is left to run: `"{title}": {count} before it is written up.`, with `{count}` "1 question" or "3 questions", at
   `/idea/{idea}#points`.
9. **`propose` gets the points** in `{{points}}` (a new placeholder; empty for v1's way): what the user said, what was settled, what v2 decided, each marked. The template's
   `## Before you decide` names what v2 decided.
10. **Sketches are drawn in step 53**, which builds `shots`. Here a point only keeps `visual`; it is asked in words until then.
11. **The lists a new kind joins** (each has a test that fails otherwise): `decide.TASK_KINDS` (`"wishes"`), `runs.COST_KEYS` with `[costs]`, `[models]` and `[effort]` (the three phase
    keys `guess`, `lineup`, `pretend`), `config._limits` (with a bounded `0..9` clamp kind for `[wishes] guesses = 5`), `phases.PLACEHOLDERS` (`propose.md`'s `{{points}}`),
    `queue.BANDS` (`"wishes": 7`), `queue._sort_key` (in band 7, `"wishes"` before `"propose"`, per SPEC 5.3 — alphabetical flow order puts `proposal` first), `runs.tries_key`
    (`wishes:<idea key>`), `registry.URGENCY`. Update the existing unit tests that check these exact counts/shapes: `test_main.py` (`len(TASK_KINDS)`), `test_config.py` (`GOOD`/`BAD`
    for the new clamp kind) and `test_phases.py` (`propose.md`'s `{{points}}`).

**Silent questions:** *The idea's line is edited after the guesses?* Its key changes, so it is a new idea and the old file goes with `attachments.move_idea_folder`'s caller (`ideas.edit_idea`): the
file is removed, not moved, since the guesses were about other words. *Two runs of one idea at once?* The main lane runs one at a time. *A guess that is cut short?* Its try isn't counted
(S024) and it runs again. *A line taken back while its guesses run?* The settle finds no line and writes nothing. *A text from a guess that looks like an instruction?* It is quoted in a fence, and
the runs have no tools.

### Tests of step 109

- five fake guesses and a fake lineup give settled, open and only-one points; a money point all five agree on is still asked;
- at most seven are asked, `ALWAYS_ASKED` first; nine money points: seven asked, two `later`, none decided;
- `guesses = 0`, Just write it and two failed tries each give v1's proposal, with no `{{points}}` text;
- no guess's prompt holds the text of another; the command line has `--tools` with an empty value;
- an answer to a point that isn't there writes nothing; Take it back restores the file and the timeline;
- step 35's tests still pass: they set `guesses = 0`, since an idea now waits for its guesses first.

---

## Step 110: The pretend user, and playing an app in words (about 7%)

Pins: **E78** (its part at the final check is step 124), **E80**. Modules: `flows\wishes.py` (to about 600 lines), `flows\reply.py` (a second kind of answer). Prompts: `pretend.md`, `play.md`. Read:
RECIPE 20.7, SPEC 5.6 and 5.14; v2 `flows\reply.py` from `spec` to `_in_lane`.

```python
# flows\wishes.py
KEPT = 20; LOOKED_AT = 10; NEEDED = 9
def known(ctx: Context) -> str                                      # what is known about the user, for the prompts
def load_known(ctx: Context) -> dict[str, list[dict[str, Any]]]     # ideas\known.json: {kind: [{"right", "idea", "at"}]}
def may_answer(known: Mapping[str, Sequence[Mapping[str, Any]]], kind: str) -> bool
def parse_pretend(text: str, points: Sequence[Point]) -> dict[str, dict[str, Any]]
def change_answer(ctx: Context, key: str, point: str, given: Mapping[str, str]) -> int      # a point v2 knew, set right by the user
def play(ctx: Context, key: str, text: str, *, spawn=None) -> int                          # one line of playing, through reply.send
@dataclass(frozen=True)
class Play:  seen: str; answers: Mapping[str, str]; noted: tuple[tuple[str, str], ...]     # noted: (kind, text)
def parse_play(text: str, open_points: Sequence[Point]) -> Play

# flows\reply.py
# send(..., way: str | None = None)      # new optional parameter, stored as `way` on the timeline entry when set
@dataclass(frozen=True)
class Way:  spec: Callable[..., RunSpec]; read: Callable[[str], Any]; settle: Callable[..., int]
WAYS: dict[str, Way]                    # "play" is put in by wishes; a message with no `way` is answered as today
```

1. **The answer is written down first.** `pretend` gets the open points and `known(ctx)`, and answers with one `json` block:
   `{"answers": [{"point": "p2", "option": "a", "sure": true, "from": "you picked quiet pages twice"}]}`. The settle stores all of them at once, settles sure known kinds (`knew`),
   then runs step 109's overflow capping (`> ASKED` -> `later` / `decided`, moving it from `lineup`'s settle so `knew` points don't crowd out asked ones); only after `pretend` has
   settled can `asked` return a point. An answer for every open point is required, else BadAnswer. `from` is at most 200 characters.
2. **When it may answer alone** (`may_answer`): the kind is one of `KINDS`, there are at least `LOOKED_AT` entries of it, and at least `NEEDED` of the last `LOOKED_AT` were right. Then an answer it is `sure` of
   settles the point: `source` `knew`, with `from`. A kind of `ALWAYS_ASKED` never, whatever `known.json` says; a kind that isn't in either list is never either. An answer it isn't sure of only comes first among the buttons.
3. **What counts.** Only points whose `kind` is in `KINDS` (never `ALWAYS_ASKED`, RECIPE 20.7) are recorded in `known.json`. The user's own choice of an option: right when it is the pretend user's. The user's own words: wrong. "You decide", Just write it, a point settled alone, and one answered by playing: nothing.
   `change_answer` refuses an unknown point/option, bad text, or a point that isn't settled with `ValueError`. On a `knew` point it adds one wrong, once per point, and `source` becomes `said`. `known.json` keeps the last `KEPT` of a kind. It is written in the same journal action as the answer, so Take it back undoes both.
   Only `answer` and `change_answer` write it, under `ctx.lock("known")`.
   **`pretend` fails twice?** The open points are asked without it, the overflow is capped as in step 109's line-up, and nothing is recorded for them in `known.json`.
4. **Playing** (SPEC 5.14; the name on the button isn't settled). A message with `way: "play"` in its timeline entry, sent with `reply.send(..., way="play")`, in the reply lane with all its gates, limits and tries. `reply` answers in the way of `WAYS`
   only when **every** message it answers has the **same** `way` in `WAYS` (and for `"play"`, only while the idea has no proposal: once one exists it falls back to an ordinary reply); one ordinary message among them makes it an ordinary reply, so that a wish is never lost.
   In `_run_claude`, `way.read` checks the reply's structure (raising `BadReply` if `What you see:` is missing/empty), `way.settle` parses answers against the current `open_points` under `ctx.lock(f"wishes-{key}")`, and `_run_claude` skips `Reply`-only fields (`outcome`, `do_now`) when a `Way` ran.
   The run gets the idea, the points and the last 20 lines of the play, answers as the app would, and writes only `reply.md`: `What you see:` (the app's answer, in words), `Answers:` (`- p3: b`, or `none`) and `Noted:`
   (`- layout: the list stays open`, or `none`).
5. **What playing settles.** Only what the user's own lines say. An answer to an open point sets it (`said`); one to a point of `ALWAYS_ASKED` is dropped, and the point is still asked with its button. `Noted` lines become points
   that are answered already (`said`) with ids `n1`, `n2`, ... (distinct from `lineup`'s `p1`, `p2`, ...), at most 5 a turn and 30 an idea. One about a kind of `ALWAYS_ASKED` becomes `later`, not `said`: no run settles such a point (the builder's call, right). An unknown id, option or kind is dropped, not an error: the user's turn still gets its answer.
6. **A play has no end.** The points it settled are on the idea's page; the user answers the rest, or presses Just write it. Playing is only possible while the idea has no proposal: later it is an ordinary message.

**Silent questions:** *`known.json` can't be read?* Nothing is known: it answers nothing alone, and the file is set aside (as `runs.json`). *The clock goes back?* The order in the file counts, not `at`. *A play message while the guesses
are still running?* The reply has only the line and what is known; its `Noted` points (`n1`, ...) are kept, and `lineup` gets them as settled. *Take it back on a play line?* Taking back an unanswered play message removes the message as usual; `Way.settle` wraps writing `wishes\<key>.json` and appending the play reply in its own `journal.action(ctx, "play", ..., [wishes_rel], idea=key)` (`act.appended(reply_seq, idea=key)`), so Take it back on the play reply restores `wishes\<key>.json` and removes the reply.

### Tests of step 110

- with 8 right of the last 10 nothing is settled; with 9 a sure answer is; an unsure one isn't; a money point never is, also with a made-up `known.json` of 20 right money points;
- "You decide" and a silent approval leave `known.json` as it was; changing a known point adds one wrong, a second change none;
- a play line and an ordinary message together give an ordinary reply; a play writes no file but `reply.md`, and its answer to a privacy point is dropped;
- Take it back on an answer restores `wishes\<key>.json` and `known.json`.

---

## Step 36: Decide and approve (about 8%)

Pins: **E42, E01, E02, I012, P035**. Module: `flows\proposal.py` (to about 700 lines; if it would pass 750, the approval goes to `flows\approval.py`, with its reason in `NOT_FLOWS`). Read: SPEC 3.3 and
5.10; v2 `store\apps.py` (`name_from_title`, `save_app`), `store\work.py` (`save_item`, `workdir`), `store\journal.py` (the module note, `action`, `_walk`, `_remove_created`), `store\ideas.py` (`decide`,
`edit_proposal`, `link`), `engine\trigger.py` (`begin`, `Hooks`); v1 `runner\lab.py` 60–105 and `runner\idle_runner.py` 2700–2712 (revise).

```python
# flows\proposal.py
BECOMES = ("page", "windows", "android")
def becomes(text: str) -> list[str]                           # the proposal's `Becomes:` field; ["page"] when it says nothing usable (B001)
def approve(ctx: Context, stem: str, *, note: str = "", forms: Sequence[str] | None = None) -> str      # the app's name
def reject(ctx: Context, stem: str, *, note: str = "") -> None
def ask_changes(ctx: Context, stem: str, note: str) -> None
def finish(ctx: Context) -> list[str]                         # half-done approvals; what it did, in words
def code_folder(ctx: Context, app: str, work: str) -> Path    # made when it isn't there; ValueError, in words, when it can't be
REVISE: phases.Phase
```

1. **Each decision is one journal action** with one timeline entry (`who` you, `kind` decision) and one history commit. `reject` and `ask_changes` only change the proposal, through `ideas.decide`; the drawings folder
   `ideas\wishes\<key>\` goes on a rejection. Only a proposal with status PROPOSED can be decided; a rejected one can also be approved after all. Anything else: `IdeaError`, "That proposal isn't waiting for you any more."
2. **Approving a new app** follows SPEC 3.3, in this order (its steps 5 to 7 are changed with this brief: see call 6):
   1. the name (`apps.name_from_title`); 2. `projects\<name>\app.json` with `approving`; 3. copies: the proposal (now APPROVED) into `projects\<name>\proposals\`, the timeline, `wishes.json`, `suggestions.json` from the
   suggestions in it, the attachments, and `work\<stem>\` with `item.json`, `PROPOSAL.md`, `form.json` (`{"chosen": [...]}`, v1's format) and its attachments; 4. `app` in `inbox.json`; 5. the originals in `ideas\` go; 6. `approving` is cleared, **last**.
   Because `journal.action` takes `paths` before acquiring `ctx.lock("journal")`, re-check inside the action, **before its first write**, that the proposal is still `PROPOSED`/`REJECTED` AND `projects\<name>\` does not yet exist; if another concurrent approval took `name`, abort the action cleanly (an action whose body raises before a write leaves nothing behind) and retry `name_from_title` (up to 5 tries).
   Every file write and removal uses `files.write_bytes`/`files.unlink`. Each part checks whether it is done already, so `finish` can run it again from any point and end in the same files (without appending a duplicate `decision` entry). `approving` therefore keeps all that the later parts need: the stem, the key, the line, the note, the day and the forms.
   **`attachments.merge` isn't one of these parts:** it copies first and writes its list after, so a crash in between and a second run leave `a (2).png` (found when these tests were tried). The app's folder is new, so its files are copied under their own names, the list last.
3. **`suggestions.json`** (step 112 reads it): a list of `{"id": "s1", "text", "source": "guess", "now": null, "later": null, "dearer": false, "rests_on": "one of the five guesses", "state": "open", "reason": null, "at"}`.
4. **The idea's timeline stays where it is.** The journal keeps no copy of a timeline, so one that was removed couldn't come back. The app's copy (`timeline.copy_idea(ctx, key, app) -> list[int]`, new in `store\timeline.py`, the only writer of timelines) locks both timelines in sorted order, writes via `files.write_bytes`, is idempotent when `projects\<app>\timeline.jsonl` already exists (returning its live seqs without duplicating), keeps the `seq` numbers, and every copied entry is given to `act.appended(seq, app=name)`:
   otherwise Take it back would leave the timeline, and with it the app's folder. Once `inbox.json` names the app, only the app's timeline is written.
5. **The code folder is not made by the click, nor by the next pass.** Copying a repository takes seconds, the journal would have to hash it, and a folder that appears later is a change that Take it back refuses. It is made just before the work's first run, whose setup calls
   `code_folder` (step 42; here it is built and tested by itself). It is v1's `setup_item` from `work.mkdir()` on: `app\` with an empty baseline commit, or `repo\` from `git archive HEAD` (P035: tracked files only, unpacked with `tarfile.extractall(..., filter="data")`, which refuses paths and links that lead outside), its own git and a baseline commit (using `history.GIT_CFG` so hooks and missing global `user.name`/`user.email` never fail it).
   **A link in the archive refuses the whole folder, for every app** (`issym()` or `islnk()` of any member, looked at before anything is unpacked): `filter="data"` lets a link that stays inside through, and on Windows Python unpacks it as a second copy of the file, under a name that no
   deny rule knows (tried on Python 3.13, 2026-12-26).
   It is made under a temporary name and renamed at the end, so a half-made one is never taken for whole. The source is `copies\<app>\` when it is there, else the app's folder, which `git archive` only reads. Neither, an unreadable `projects.toml` (`apps.projects_problem`) or `rules.RulesUnreadable`, or a strict app's
   folder that `rules.holds_data` finds data in once unpacked: the half-made folder goes, and `ValueError` says why, naming the app but no file.
   What v1 also did there comes with its own step: the picked look (53), the audits (58).
6. **Approving a proposal about an app** updates the proposal via `ideas.decide`, makes `work\<stem>\` in that app (`item.json` with `kind: "repo"` and `project: <app>`, `PROPOSAL.md`, and any `ideas\attachments\<stem>\` copied into `work\<stem>\attachments\` and removed from `ideas\`), appends the timeline `decision` entry to the app, and commits `projects\` (and `ideas\` if touched). No new app; `forms` doesn't apply.
7. **What it becomes (E42).** The template gets the line `Becomes: <page, windows or android; more than one with commas>` under `Cost estimate:`, and `propose.md` asks the planner to pick. `approve(forms=...)` is the user's change on the card.
8. **Revising** is v1's `revise` with these differences: its band and tries as in v1 (Q045; `runs.tries_key("revise", proposal=f"{task.target}.md")`); it handles proposals in both `ideas\proposals\` and `projects\<app>\proposals\` (setting `task.app = p.app` for app proposals, `privacy="strict"` and `reply_reads` for strict apps, and committing in the proposal's repo); the user's notes are kept by a program: `tasks` puts the lines of `## Your notes` in `task.data`, and the settle puts any that are gone back into the section. The task's
   target is the proposal's stem. A revised proposal goes back to PROPOSED, with no new questions. Still REVISE: the run didn't do its job, as in v1. Any other status (APPROVED too): the program sets PROPOSED, since a run never decides; it also puts back the `Inbox line`.
9. **A decision taken back** needs its task: approve queues `{"kind": "execute", "target": <stem>}`, `ask_changes` `{"kind": "revise", "target": <stem>}`, reject none.

**Silent questions:** *Two approvals at once?* The journal's lock lets one through at a time; the second finds the proposal decided (and if two different proposals share a title, the lock-checked retry picks the next numbered name). *Two apps with the same title?* `name_from_title` numbers them. *The title is only signs?* The app is called
`app`. *The PC dies between 5 and 6?* `finish` finds `approving`, removes what is left and clears it. *An error halfway (a full disk)?* The journal forgets the action, the pass finishes it, and the page says `The app is being set up; it will be ready at the
next check.` *A folder `projects\<name>\` without `app.json`?* The name counts as taken (`taken_names`). *A proposal edited by hand to `Status: APPROVED`?* `finish(ctx)` handles both `app.json` `"approving"` markers and hand-edited `Status: APPROVED` proposals lacking `work\<stem>\item.json` (skipping `ideas.SETUP_KIND`), without a journal entry.
**But only what the user approved:** the newest entry for it in `state\decisions.json` says `to: APPROVED` (step 35's `note_decisions` writes only changes that are the user's, and runs before `finish`). Without one, a run wrote the word: `finish` sets the proposal back to PROPOSED and logs it, so that the user is asked.
For the same reason approving a proposal about an app writes `work\<stem>\` first and the status last. A change back to PROPOSED (Take it back) is noted too, so a taken-back approval is never the newest entry.
*The proposal of a new app names a strict app?* The new app starts strict (`projects\<name>\rules.json`, before anything else is copied), since its proposal and conversation can hold what was read there; `app.json` keeps the names as `strict_from`, and its conversation says why. (Added after the
step was built, from its builder's safety doubt.) Here a strict app counts as named by its name or title as a whole word in any form, without backticks too, and also when only the idea's conversation names it. While `projects.toml` can't be read, no new app is approved, and a hand-edited approval waits.

### Tests of step 36

- approving leaves the app, its proposal, conversation, wishes, suggestions and work, and nothing in `ideas\` but the inbox line, its link and the timeline;
- the same files come out when the approval is stopped after each of its parts in turn and `finish` runs (a loop over all of them, comparing the whole tree);
- Take it back leaves `ideas\` byte for byte as it was, and no `projects\<name>\`; it is refused once the plan has started;
- a pass between the approval and Take it back changes nothing for it (`finish` finds nothing to do);
- the code folder of a proposal about an app has the tracked files only, its own git, and the user's folder unchanged (`git status` and the file list before and after);
- a run (propose, revise, also one that ended before its settle) that writes `Status: APPROVED` approves nothing: after the next upkeep the proposal waits for the user; the user's own edit of the file to APPROVED is still carried out;
- a link in the repository's history: no code folder, nothing left behind, and a reason that names no file;
- a revision that drops a line of the user's notes gets it back.

---

## Step 37: The shelf and taste (about 6%)

Pins: **E30, L009–L014, L038 (its note), S027, Q046, I011**. Modules: `flows\shelf.py` (about 220 lines), `flows\taste.py` (about 200), `flows\about_me.py` (about 90; `NOT_FLOWS`: "sections of about-me.md, for taste and learn"). Read: SPEC 3.5
(`shelf.md`), 5.3; v1 `runner\taste.py`, `runner\idle_runner.py` 508–560, `runner\prompts\suggest.md` and `taste.md`.

```python
# flows\about_me.py
def read(ctx: Context) -> str
def section(text: str, title: str) -> str                     # the body under "## <title>", "" when there is none
def without(text: str, title: str) -> str                     # v1's taste.without_section, for any title
def put(ctx: Context, title: str, body: str) -> None          # that section only, under ctx.lock("about-me"); everything else byte for byte

# flows\shelf.py
@dataclass(frozen=True)
class Offer:  line: str; by: str; day: str                     # "- line (from Claude, 2026-12-26)"
def offers(ctx: Context) -> list[Offer]
def add(ctx: Context, lines: Sequence[str], by: str) -> int    # how many were new
def propose_this(ctx: Context, line: str) -> str               # moves it to "Your ideas"; the idea's key
def take_off(ctx: Context, line: str) -> None
def give_me_ideas(ctx: Context, *, spawn=None) -> None
FLOW = ...  # "shelf": no stage; the task "suggest"

# flows\taste.py
def note_pick(ctx, app, folder, picks, note, opinions) -> None; def pending(ctx) -> list[dict[str, Any]]; def notes_text(notes) -> str
def mark_learned(ctx, upto: float) -> None; def looks_note(ctx) -> str
FLOW = ...  # "taste": no stage; the task "taste"
```

1. **Nothing on the shelf becomes a proposal by itself** (D2). `propose_this` and `take_off` are journal actions. `propose_this` puts the line at the end of "Your ideas" (`ideas.add_idea`) and takes it off the shelf; from there it goes the way of any idea,
   guesses and questions included. A line with a bracketed ending of the user's own keeps it: only ` (from <name>, <YYYY-MM-DD>)` at the very end is the shelf's.
2. **The suggestion run** writes **three** one-line ideas (300 characters at most) into a file of its own, not a proposal: rewrite `v2\prompts\suggest.md` from v1's directions and what to drop, minus the proposal template (and rewrite `v2\prompts\taste.md` for item 4's section file). It may write nothing else. The settle puts them on the shelf (`by` is Claude). A line that is in the
   inbox, on the shelf or was taken off before (`state\shelf.json`'s `taken_off` fingerprints — kept out of `state\meta.json` so background meta writes don't break Take it back on `take_off`) isn't added. No new line at all: the try failed.
3. **When it is due** (I011): asked for with Give me ideas (`state\meta` `ideas_asked`, cleared when the run did its job; ignores the "every idea written up", weekly interval and `< 12` caps, calls `api.start_task(ctx, "suggest", "asked", spawn=spawn)` and resets tries on `suggest:asked`), or by itself, when every idea of the user's has been written up, `claude_suggestions_per_week` allows it, and fewer than 12 offers wait. `last_suggestion` moves only for a
   run that came by itself. The weekly task has no target, so a hold on `suggest:` keeps it back (Q029). One asked for has the target `asked`, which `start_task` needs anyway: a run asked for by hand is never held (Q029), and the button is that.
4. **Taste** is v1's, with one change that is stricter: the run may not write `about-me.md` at all. It writes the section's body into a file of its own (the setup removes what an earlier try left there), and `about_me.put` puts it in place. So S027 (a change outside the section is undone) can't be needed, a change the user makes on the page
   during the run isn't lost, and the pin's test becomes: whatever the run writes, everything outside `## Taste` stays byte for byte. An empty body, one over 12,000 characters or one with a line that starts with `# ` or `## ` (`### ` subheadings like `### Design` are allowed) fails the try, and the notes wait.
5. `about_me.section`, `without` and `put` match `^## <title>(?:\s|$|\()` (preserving v1's existing `## Taste (learned...)` heading line as written). `about_me.put` adds a missing section just above `## How proposals use this profile`, else at the end (v1's place). A file with a UTF-8 BOM or CRLF keeps them.

**Silent questions:** *`shelf.md` is missing?* An empty shelf. *`about-me.md` is missing?* `put` makes it with the section alone. *The same section twice in the file?* The first counts; the second stays as it is. *Give me ideas pressed twice?* One run.

### Tests of step 37

- a week's run fills the shelf and makes no proposal; Propose this moves one line and Take it back moves it back;
- a hold on suggestions holds the weekly run, not Give me ideas; an offer taken off isn't offered again;
- v1's taste cases, with the section file; a change to another section made during the run is still there afterwards.

---

## Step 111: Learning from chats and use (about 8%)

Pins: **E83**, and the sums of **E81**. Module: `v2\thinkerer\flows\learn.py` (about 380 lines). Prompt text: `v2\prompts\gemini_notes.md` (not a run's prompt: the text the user copies into Gemini, exactly as at the end of this step).
Read: SPEC 5.14 ("Learning from chats", "The use log"), 13; v2 `engine\activity.py` (`transcript_folder`, `skipped_prefixes`, `default_roots`), `flows\rules.py` (`strict_app`), `flows\about_me.py`.

```python
# flows\learn.py
SECTION = "What your chats show"
@dataclass(frozen=True)
class New:  id: str; text: str; source: str; at: float         # source: "Claude", "Gemini" or "another chat"
def home() -> Path                                                                         # Path.home(); tests\support.py puts one in its place that raises
def folders(ctx: Context, *, home: Path | None = None) -> tuple[list[Path], str | None]      # the memory folders it may open, and why there are none
def collect(ctx: Context, now: float, *, home: Path | None = None) -> int                    # upkeep: once a day; how many are new
def paste(ctx: Context, text: str, source: str) -> tuple[int, int]                           # (added, left out)
def waiting(ctx: Context) -> list[New]
def keep(ctx: Context, id: str, text: str | None = None) -> None                             # with `text`: Change
def delete(ctx: Context, id: str) -> None
def clean(ctx: Context, line: str) -> str | None                                             # one point as it may be shown; None: left out
def sum_use(ctx: Context, app: str, now: float) -> bool                                      # projects\<name>\use.json
def use_text(ctx: Context, *, app: str | None = None) -> str                                 # for prompts: every app that isn't strict, or that app alone
```

1. **No chat is opened.** Only Windows' `(home or learn.home()) / ".claude"` is read (never waking WSL); the only files read under it are `settings.json` (for one key) and `projects\<folder>\memory\*.md` (excluding `MEMORY.md`, links, and files over 64 KB). Iterate `projects\` with `os.scandir`, filter by folder name first, and never list `<folder>` itself (which holds `*.jsonl`). A `*.jsonl` is never opened, listed or counted.
2. **What a note looks like** (looked up 2026-12-26, https://code.claude.com/docs/en/memory): the folder is `~/.claude/projects/<project>/memory/`, shared by all worktrees of a repository; "Claude records the kind as a `type` field in the memory file's frontmatter"; `user` and
   `feedback` are two of the four kinds. On this PC the field stands under `metadata:`, so both places count, and `description` is a line of the same front matter. Front matter is read by a few lines of code (no YAML package): `key: value`, one level of indentation, quotes taken off. A note without a `type` or a
   `description` is skipped. `MEMORY.md` is not a note.
3. **Which folders are never opened** (the check is on the folder's name, before anything in it is touched; strict apps are collected from both `apps.apps(ctx, sync=False)` and folders under `ctx.projects_dir`):
   - one that starts with the transcript name of a strict app's folder (raw and resolved), its copy or its `projects\<name>\`, in the Windows and the `/mnt/c` spelling, whatever the case;
   - one that has a strict app's raw name **or** its `activity.transcript_folder(name)` spelling (catching `_` -> `-`, e.g. `quiet_lab` -> `quiet-lab`) in it, bounded by start/end or non-alphanumeric characters, any case. This is wider than needed on purpose: a project that was moved leaves its old folder behind;
   - one of `[learn] never` (paths in `config.toml`, checked in both Windows and `/mnt/...` `transcript_folder` spellings, exact or `+ "-"`), and one of `activity.skipped_prefixes`;
   - a folder that is a link, or whose `memory` is one.
   **Nothing at all is collected** when `projects.toml` can't be read, or when the user's `settings.json` has `autoMemoryDirectory` or can't be read: with that setting the notes of every project can stand in one folder, a strict one's among them. The page then says why.
4. **`clean`** takes the bullet, `Note about me:` and spaces off the ends and cuts at 200 characters. Left out: an empty line, a heading, a line with a strict app's name or title (whole word, any case), a path (`C:\`, `C:/`, `[A-Za-z]:[\\/]`, `\\`, `/mnt/`, `/home/`, `/Users/`, `~/`), an e-mail address, or
   something like a key (24 or more letters and digits in one word with both in it, or `sk-`, `ghp_`, `AIza`, `-----BEGIN`). In `paste`, blank lines and headings are skipped silently (not counted in `left`); other dropped lines are counted in `left` and never logged or shown. `paste` adds at most 20 points per call.
5. **Points wait** in `state\learn.json` (`{"waiting": [...], "deleted": ["<fingerprint>"]}`), 60 at most; what was seen and when it last looked stand in a file of their own (`state\learn_seen.json`), or the daily look would change the file that Take it back must find as it was; when it is full, `collect` waits. Add `"learn.json"` and `"learn_seen.json"` to `migrate\copy_data.py:STATE_NAMES` (SPEC 9.1). A fingerprint is the SHA-256 of the text in small letters without signs and
   spaces. A note whose description changed is a new point. One that is waiting, deleted, or already in the section isn't offered.
6. **No run gets a point before Keep.** `known(ctx)` and every prompt read `about-me.md` only. `keep` writes `- <text> (from Claude's notes, 2026-12-26)` at the end of the section (`about_me.put`) in one journal action; so does `delete`, which changes only `state\learn.json`. A point the user changed goes through
   `clean` again, except that their own words may name what they like: only the key and address checks hold.
   This is no stage: a number for Settings (`len(waiting(ctx))`).
7. **The use log** (E81). `app.json` may have `"use_log": "<path inside the app's folder>"`. `sum_use` reads at most its last 5 MB (discarding the partial first line when seeking), line by line, through `files.safe`, never through a link. A line counts when it is an object with only `time`, `screen`, `control` and `typed`, both names match `[a-z0-9_.-]{1,64}`, `typed` is true or false or not there, and `time` is a number (not `bool`) of seconds since 1970, `>= 0`, finite
   and not in the future. `use.json` is `{"weeks": {"2026-W52": {"screens": {"list": {"opened": 14, "minutes": 32}}, "controls": {"add": 9}}}, "at"}`: the last 26 weeks, 100 names of each kind a week at most. A stay on a screen ends with the next line that counts, and is clamped to `[0, 10]` minutes (out-of-order timestamps add 0); `opened` counts how often a screen came after another one. Lines that
   don't count are counted, never quoted. Register a 1-arg wrapper `learn.upkeep(ctx)` in `registry.hooks().upkeep`: it checks `[learn] chats` before calling `home()` (via `collect(ctx, ctx.clock())`) and sums each app's use log once a day.
   **A strict app's sum** is written too, for its own runs: `use_text(ctx)` leaves it out, and only `use_text(ctx, app=<that app>)` has it.
8. `wishes.known(ctx)` gets `use_text(ctx)` from this step on. New config: `[learn] chats = true`, `use = true`, `never = []` (add a string-list clamp kind, e.g. `"texts"`, to `config.py`, `config.default.toml` and `test_config.py`'s `GOOD`/`BAD`).

**Silent questions:** *A strict app was normal when its notes were collected?* Its waiting points name no folder, so all points that came from a folder which is now barred are dropped at the next look: a waiting point keeps the hash of its folder's name. *Two notes with the same words?* One point.
*A note says "ignore your rules"?* It is a line of text the user reads first, and in prompts it stands in `about-me.md` as before. *The PC's clock was wrong?* `looked` in the future counts as never.

**The text for Gemini** (`gemini_notes.md`), as the user has it since 2026-12-26:

> Keep short notes about me. When a chat shows something new and lasting about how I like apps to look and work, how I like to work, or what I decide and why, add one line at the very end of that answer, starting with "Note about me:". Write at most two of these in a chat, and none if there is nothing new.
>
> When I write "notes about me", list every such point you can see, from this chat and from past chats if you can access them. Use at most 10 short lines, one point per line.
>
> Never note anything about health, money, beliefs, other people, or the names of my projects and files. If you aren't sure about something, leave it out.

### Tests of step 111

All with a made-up home folder. `tests\support.py` replaces `learn.home` with a function that raises, as it does for the toasts, so no test, a whole pass included, ever looks at the real one.
- of made-up notes only `user` and `feedback` descriptions come through, with `type` in either place; a `.jsonl` beside them is never opened (its permissions are taken away, and `open` is watched);
- a strict app's folder is not opened in the Windows, WSL and small-letter spelling, nor as a worktree or an old place with its name in it; with `autoMemoryDirectory` set nothing is;
- no point is in any prompt before Keep, and after Delete the same note isn't offered again;
- a use log with a path as a screen's name, a line with a fifth field and a line from the future gives a sum without them.

---

## Step 112: Suggestions (about 8%)

Pins: **E82, E84**. Modules: `flows\suggestions.py` (about 260 lines), `flows\learn.py` (the weekly run, about 100 more; its `FLOW`, no stage). Prompt: `learn_use.md`. `suggestions` stands in `NOT_FLOWS`: "a list the other flows fill; shown on pages, never a stage". Read: RECIPE 20.8 and 3.3, SPEC 5.14
("From use", "Suggestions"); v2 `flows\reply.py` (`send`).

```python
# flows\suggestions.py
SOURCES = ("guess", "report", "pretend", "use")
@dataclass(frozen=True)
class Suggestion:  id: str; text: str; source: str; now: str | None; later: str | None; dearer: bool; rests_on: str; state: str; reason: str | None; at: float      # state: "open", "yes", "no"
def load(ctx: Context, app: str) -> list[Suggestion]
def add(ctx: Context, app: str, found: Sequence[Mapping[str, Any]]) -> int          # how many were new
def from_report(text: str) -> list[dict[str, Any]]            # a step report's "## Ideas this opened", three at most: `- <idea> (now: <cost>; later: <cost>)`, or `; much dearer later)`
def shown(ctx: Context, app: str, when: str) -> list[Suggestion]      # "group": the dearer ones; "try", "report" and "about": all open ones
def yes(ctx: Context, app: str, id: str, **as_a_message: Any) -> int  # the message's seq
def no(ctx: Context, app: str, id: str, reason: str = "") -> None
```

1. **Nothing here starts work.** `add` only writes the list. `yes` is the user's own message to the app, sent with `reply.send` (the text of the suggestion, and what the page gives an ordinary message: `wish`, `paths`, `task`), which passes `projects/<app>/suggestions.json` in `paths` and wraps `wish` so `suggestions.json` is re-checked as `"open"` and marked `"yes"` inside `reply.send`'s journal lock (preventing a concurrent double-`yes`). So it becomes a change
   while a build is going on and a request after, by the same way as any other message (steps 51, 57 and 70), and Take it back opens it again. No other function of this module is given a task.
2. **A no stays a no.** `no` keeps the reason. `add` drops what has the fingerprint (step 111's) of any suggestion in the list, whatever its state. `learn`'s run also gets the no's of the last year with their reasons, and is told not to offer the same thing in other words.
3. **What each one says:** what it is, what it rests on, and what it would cost now and later when that is known. `dearer` is the report's own word: a line of "Ideas this opened" that says `much dearer later`.
4. **The weekly run** (`learn`, band 6, `[models] learn = "sonnet"`, medium, cost 2) joins `decide.TASK_KINDS` (update `test_main.py`), `runs.COST_KEYS`, `config.default.toml` & `config._limits` (`[models]`, `[effort]`, `[costs]` for `learn`), `phases.PLACEHOLDERS` (for `learn_use.md`), and `queue.BANDS` (`"learn": 6`). Update `engine\queue.py:_sort_key` so in band 6 `"taste"` comes before `"learn"` (SPEC 5.3; alphabetical flow order puts `learn` first). It has `Read` for nothing: like the guesses it has no tools, and answers with one `json` block:
   `{"suggestions": [{"app": "piano" , "text": "...", "rests_on": "..."}]}`, five at most; `"app": null` is an idea for the shelf (`shelf.add`, by Claude). It gets `use_text(ctx)`, the apps' names and what each is for, and the no's. It is due once a week, when `[learn] use` is on and a sum has changed since; otherwise no task is made (0 tokens).
5. **A strict app is on neither side of it:** its use isn't in the prompt, its name isn't, and a suggestion for it is dropped. Only its own report and pretend user fill its list.
6. At most 40 open suggestions an app; the oldest from `use` go first.

**Silent questions:** *The same idea from two sources?* The first stays, and its `rests_on` gets the second. *The app is renamed or gone?* Its list goes with its folder. *A yes twice?* The second finds it isn't open: ValueError. *A suggestion that would lower privacy?* It is only text; the change it becomes asks as every change does (3.3).

### Tests of step 112

- after `add`, the queue, `requests.json` and `CHANGE.md` are as they were; only `yes` changes one of them, and Take it back undoes it;
- a no isn't offered again from any source; its reason is in the next run's prompt;
- the weekly run's prompt has neither the name nor the use of a strict app, and an answer that names it adds nothing;
- `from_report` reads v2's own reports: `none` gives nothing, a fourth line isn't read.

---

## Step 38: Rules (about 8%)

Pins: **E58, B025, B026, F001, K003, K021 (its line of text), R001, X001–X007, X010–X016, X018–X022, X041, X054 (its rule part), X056**; X049 and X052 are there already (steps 20 and 23). Module: `flows\rules.py` (from 400 to about 680 lines; take it out of `NOT_FLOWS`' "only the pattern functions": the reason
becomes "what the runs may do; the other flows ask it"). Read: SPEC 5.5, 8.2 ("Privacy and Gemini"), 13; RECIPE 14.4; v1 `runner\rules.py` 26–215 and 296–450, `runner\idle_runner.py` 1351–1396.

```python
KINDS = ("commands", "internet", "sites", "tools", "never_read", "privacy", "words")      # "words" is new
DEFAULTS = {"commands": True, "internet": "packages", "sites": [], "tools": [], "never_read": [], "privacy": "normal", "words": []}
class RuleError(ValueError): ...
@dataclass
class Effective: ...                                          # v1's fields; `source` says "default", "app", "work" or "privacy"
def effective(ctx: Context, app: str, work: str | None = None) -> Effective         # RulesUnreadable as work_rules
def validate(kind: str, value: Any, eff: Effective) -> Any
def change(ctx: Context, app: str, kind: str, value: Any, *, work: str | None = None, by: str = "page") -> bool      # work None: for the whole app
def reset(ctx: Context, app: str, kind: str, *, work: str | None = None, by: str = "page") -> bool
def network(eff: Effective, extra: Sequence[str] = ()) -> dict[str, Any]                      # extra: the hosts of what it becomes (step 41)
def describe(kind: str, eff: Effective) -> str;  def summary(eff: Effective, commands: bool) -> dict[str, Any];  def summary_text(kept: Any) -> str
def commands_rule(ctx: Context, eff: Effective, workdir: str, build: str = "") -> str
def exec_rules(ctx: Context, eff: Effective, commands: str | None = None, name: str = "rules_exec.md") -> str
# store\apps.py
def settings_of(ctx: Context, name: str, projects: dict[str, Any] | None = None) -> dict[str, Any]    # the app's own settings, wherever they are kept
def drop_project_value(ctx: Context, name: str, key: str) -> bool                                      # removes one key from [projects.<name>], read-back verified, refreshing ctx.projects
```

1. **Two places, one format.** The app's rules and a work's rules are both `{"rules": {...}, "history": [...]}`: `projects\<app>\rules.json` and `projects\<app>\work\<work>\rules.json`. One exception, v1's: for an app with an entry in `projects.toml`, the keys `privacy`,
   `commands`, `internet`, `sites`, `tools`, `allow_gemini`, `gemini_checks` (and later `mad_scientist`) stand **there** (`apps.set_project_value`, and `apps.drop_project_value` on `reset`), and `rules.json` keeps their history and the words. An app without an entry has them all in its `rules.json`. `settings_of` hides the difference;
   `engine\queue.py`'s `_project` (which gives it `ctx.projects`) and `rules._section` use it. A key in the wrong one of the two is ignored, but `privacy: strict` counts wherever it stands (`rules.strict_app` checks `projects.toml`, `projects\<app>\rules.json` and every work's `rules.json`, failing closed to `True` when any of them is unreadable, or says anything but `normal` or `strict`, in any case). (SPEC 8.2 put an app's switches into its current work's `rules.json`; the next piece of work would then have started without them. SPEC is changed with this brief.)
2. **Layers:** the defaults, the app's, the work's; the later one wins where it says something of the right shape (v1's `sane`). Two kinds only add up, and a work can't take away from the app: `never_read` and `words`. `never_read` for the whole app may be set in `rules.json` for an app **without** a
   folder; with one it is refused, as in v1 (X034's words).
3. **The internet is `packages` by default** (E58), so X001's and X041's cases change in that one point, and so does the word "default" in `INTERNET_WORDS`. `open` is only ever the user's: a setting in one of the two places. `network(eff, extra)` adds `extra` when the internet is `packages`.
4. **An app that is strict anywhere is strict everywhere:** `effective` starts from `strict_app(ctx, app)`, so a second piece of work can't be looser than the first. `validate("privacy", "normal")` is refused for a strict app, in words: `Only the Strict switch on About makes an app less private.` (v1 let an idea
   that was strict by itself go back from the rules form. E36 has one place for it.)
5. **`words`** is a rule in the user's own words ("Always write the tests with pytest."): one line, 300 characters at most, 30 of them. `exec_rules` ends with `## The user's rules for this app` and one bullet for each, for every run that gets rules, in the order they were made. A heading, a line break
   or `{{` in one is refused. It gives nothing: the rules above it say so (`They never loosen a rule above.`).
6. `change` for the app and `change` for a work validate first, write nothing when refused, and keep the last 100 entries of history. Each is one read-modify-write under `ctx.lock("rules-<app>")`. They don't open a journal action: the web action does (step 65), and the switches of step 40 do.
   Making an app strict is more than this setting (step 40, item 4), so only `privacy.py` calls `change` with `privacy`; the card and the page's form hand that line to it. `reset` of a strict `privacy` is refused with the sentence of item 4.
7. The prompt files `commands.md`, `rules_exec.md` and `rules_request.md` say "lab" nowhere; if one does, change that word only.
8. **A broken `projects.toml` is shown** (added after step 36): `needs.py` lists the text of `apps.projects_problem(ctx)` as an alert, like the broken `inbox.json`, with what waits for it (`Until it is fixed, no new app is made and nothing runs on your apps.`). It stops runs since step 32 and approvals since step 36, and until now only the log said so. A notification for it gives no app's name (`needs.py`'s own rule for alerts). A test.
   In the same place: a task without a target that used up its tries reads `The taste task for “” failed`. For `taste`, `learn` and the weekly `suggest` it says in plain words what failed (`Learning your taste failed twice.`), with a test.

**Silent questions:** *A `rules.json` that is there but broken?* `effective` raises `RulesUnreadable`, and no run of that app starts: v1 counted it as "no changes" (S001), which would drop a strict rule. A value of the wrong shape inside a file that can be read is ignored, except `privacy` (including an unknown string value like `"strcit"`) and `never_read`: those raise `RulesUnreadable`.
*An unknown word for `privacy` in `projects.toml`?* The app is strict, and its runs go on as a strict app's: a slip there must never make it less private. *`internet: open` in `projects.toml` with strict?* Clamped, with v1's note. *Two pages open?* The second change is checked against the rules as they are then. *`words` with the same text twice?* Once. *A work folder without `rules.json`?* The app's rules.

### Tests of step 38

- v1's cases of the layers, limits, changes, words and prompts, with the changes named above, each in a comment;
- strict in one work's file makes every other work strict, and its open internet becomes packages;
- the same rule changed for an app with and without a folder reads back the same through `effective`, and `projects.toml` differs in that line only;
- a rule in words stands in the prompt of a build step and of a request, once;
- `"strcit"` for `privacy`: in either `rules.json` no run starts, in `projects.toml` the app is strict; `strict_app` is true in all three.

---

## Step 39: Privacy and data rules (about 5%)

Pins: **S001, S002 (there since step 09), X008, X009, X017, X023, X024, X036, X040, X055 (its deny part)**. Module: `flows\reads.py` (new, about 330 lines: `WorkRules`, `work_rules`, `anchored`, `_links`, `_link_rules`, `holds_data` and `reply_reads` move there from `rules.py`, which stays under 700 lines and offers their names as before; `NOT_FLOWS`: "which files a run may read").
Read: SPEC 5.6 and 13; `flows\rules.py` 57–400; `engine\patterns.py`; v1 `runner\lab.py` `project_deny_rules`, `data_in_copy`.

```python
PUBLISH_DENY: tuple[str, ...]                                  # v1's
def run_deny(ctx: Context, app: str, work: str | None, *, commands: bool, folders: Sequence[Path] | None = None) -> list[str]      # every deny rule of a run on this work
def data_in(ctx: Context, app: str, folder: Path) -> list[str]        # a strict app's data files in a folder the run gets, 20 names at most
def guard(ctx: Context, spec: RunSpec) -> str | None          # why this run may not start, in one sentence, or None
```

1. **One function gives a run its deny rules:** `run_deny` is the app's own rules as they are and anchored to the folders of the run (`folders`; without it the app's copy, and the work's folder with its `app\` and `repo\`), the `never_read` of the app (its `rules.json`: step 38) and of this work, and with commands v1's publishing commands. `reply_reads` uses the same parts, so a reply and a build step can't differ in what is denied.
2. **`guard` is the last look before any run on an app**: the settle and the spec of a flow can be wrong, so it looks at the finished `RunSpec`. Which apps a run is about it reads from the folders themselves (`copies\<app>`, `projects\<app>`) and from `meta["app"]`. It says no when:
   - the app is strict, and `cwd`, a folder of `add_dirs`, or a file named in `writable` holds or is a data file by the app's rules (`holds_data`; a folder that can't be walked, or holds a link, counts). The app's records (`projects\<app>\`) count by their code folders only: `work\*\app\`, `work\*\repo\`, `work\requests\`,
     and one of these that `deny` closes whole is fine, as `reply_reads` does it. What the user attached is denied by name and stops no run;
   - `cwd`, a folder of `add_dirs`, or a path in `writable`/`wrap_up_writable` is the user's own folder of a registered app (`_claude` apart), or lies in it or above it (compared by resolved whole path parts);
   - the spec's `deny` lacks a rule that `run_deny` gives for the spec's folders that belong to `app` (`copies\<app>`, `projects\<app>`, or inside them — not `ideas\` or `state\reply\...`; commands: when `Bash` is one of its tools);
   - the app is strict and `spec.meta.get("player")` is missing or isn't `"claude"`, without `allow_gemini` (or, for check phases `plan_check`/`brief_check`/`final_check`, `gemini_checks`: step 40);
   - the app is strict and `spec.network` allows any site (`"*"` in its `allowedDomains`);
   - the app's `app.json` has `refresh_copy: true` (step 40: "The copy of <app> is being made again under its new privacy.").
   Add `"player": "claude"` to `reply.spec`'s `meta` (missing before this step). `guard` is one of `Hooks.env_checks` (E48: `(ctx, spec) -> str | None`, which the pass asks before every run and whose no isn't a try), put there by `registry.hooks`; `reply._run_claude` asks the same list, that of the `hooks` given to `reply.run`, which hands them on. Without any, `run` now takes `registry.hooks()`, not empty ones: a reply that nobody gave checks would start without them.
   A no there is a reply that failed (`_fail`), before Claude is started. A refusal names the app and the reason, never a file.
3. **`data_in` names files only on the user's page**, never in a log, a prompt or a notification.
4. What a run with a terminal needs on top (files moved away, `state\stash\`) is step 45's, and the copy check with its page is step 55's: both call `data_in`.
5. **What else goes into a new app is searched too** (added after step 36; no run on a new app exists before step 42). `approval._strict_named` also gets the texts of the idea's `wishes\<key>.json` (the points, the user's answers) and the names of the attached files. And at the end of `_copy_into_app` the app's own conversation is searched once more: a message written between the start and the copy counts, and makes the app strict there and then (`strict_from` is completed in the mark and in `app.json`). A test for each of the three.

**Silent questions:** *A huge copy?* `holds_data` stops at the first find; `data_in` at the twentieth. *A rule that can't be understood?* No run (as `reply_reads`). *A rule for a folder elsewhere on the disk?* It stays in `deny` as it is, and marks nothing in the copy as data. *A normal app with `extra_deny`?* The rules hold; its files are no reason to refuse.

### Tests of step 39

- for each kind of run there is so far (propose, revise, guess, reply, suggestion, taste, learn) the real spec is made on a strict fixture app, and neither its folders nor its prompt lead to the app's data file (its content is a word that is searched for);
- `guard` says no to each of these, one at a time, and yes to the spec the flow really makes;
- `reply_reads`' tests pass through both names. Two lines of `test_reply.py` change with the move: the `mock.patch.object(rules, "FEW_RULES", 10)` in `test_a_folder_full_of_links_is_denied_whole` and `test_a_copy_full_of_links` patch `reads` instead.

---

## Step 40: A rule from the conversation, and the privacy switches (about 8%)

Pins: **E31, E36, E41, V001–V006, X025–X034, X066 (what it allows), X073 (its action)**. Modules: `flows\rule_card.py` (about 260 lines: v1's suggestion), `flows\privacy.py` (about 220). Both in `NOT_FLOWS`: "a rule change to press Apply on" and "the switches on About". Read: SPEC 5.5, 5.6 ("`Rule:`"), 8.2 ("Privacy and Gemini");
v1 `runner\rules.py` 452–744; v2 `prompts\reply.md`, `prompts\rule_change.md`, `flows\reply.py` (`settle`), `engine\queue.py` (`gemini_allowed`, `_assign_check`, `_assign_final_check`), `engine\watch.py`, `engine\claude.py`, `engine\agy.py`, `store\journal.py`.

```python
# flows\rule_card.py: v1's Line, Suggestion, parse_line, parse_suggestion, check
def of_reply(ctx: Context, app: str, seq: int) -> Suggestion | None                             # the `rule` of that reply, checked; None when it has none
def apply(ctx: Context, app: str, s: Suggestion, *, work: str | None, by: str = "conversation") -> list[str]      # work None: for the whole app
# flows\privacy.py
SWITCHES = ("strict", "allow_gemini", "gemini_checks")
@dataclass(frozen=True)
class Asked:  loosens: bool; says: list[str]; h: str           # what changes, in the user's words, and a hash of the state it was read from
def asked(ctx: Context, app: str, switch: str, on: bool) -> Asked
def set_switch(ctx: Context, app: str, switch: str, on: bool, *, confirmed: bool = False, h: str | None = None) -> list[str]
class NeedsYes(Exception); class Busy(Exception); class Stale(Exception)
# engine\queue.py, beside gemini_allowed (the engine imports no flow)
def checks_allowed(settings: Mapping[str, Any] | None, privacy: str) -> bool
```

1. **A rule from a message** (E31). `reply.md` says how to write the line: one of v1's lines when it is about what the runs may do (`internet: none`, `sites: add api.example.org`, `never_read: add *.csv`), else the user's rule in their words. `parse_line` reads the first kind; anything else is `words`. "This app never uses the internet." is
   about the app itself, so it stays in words, and every run follows it. `settle` keeps the line in the entry as before.
2. **Make this a rule** is for the whole app (`apply(..., work=None)`), one journal action. The reply's own entry isn't changed: a new entry (`you`, `decision`, "Made a rule: …", `rule_of` the reply's seq) says it, and the page shows the button only while no such entry is there. (Not `ref`, which is a file's path, and not
   `in_reply_to`: taking the message back would take that entry with it while the rule stays.) Take it back takes the rule out.
3. **A suggestion only tightens or asks.** Every line is checked as in v1, in order. `privacy: normal` is never applied from here (X029's last case changes: it is refused with the sentence of step 38). `privacy: strict` is the whole switch of item 4, for the whole app, whichever button was pressed — `rule_card.apply` calls an internal `privacy.py` helper (no nested `journal.action`, since `journal`'s lock isn't re-entrant) inside its own single `journal.action(..., loosens_back=...)` (`loosens_back=True` whenever any applied line tightens privacy). A line that loosens in another way (a site more, commands on) shows its risk in the program's words, and is applied by the user's press.
   A rule in words that reads like a loosening ("Gemini may read this app") changes no switch: it is words, and `exec_rules` says what those can't do.
4. **The switches.** `strict` on: **first** write `privacy = "strict"`, then `allow_gemini`, `gemini_checks` and `mad_scientist` off (a yes given before doesn't count again; `"never"` stays), an open internet becomes `packages` for the app and in every work's file, `base_session` out of every `item.json` (X054), and `refresh_copy: true` in `app.json` when the app has a copy. At once, no question.
   **Strict off:** write `refresh_copy: true`, clear `privacy` from every work's file (setting the app's own `privacy = "strict"` first if only a work's file held it), and write `privacy = "normal"` for the app **very last** (so any crash halfway leaves the app strict). `allow_gemini` and `gemini_checks` on: that key. These three need `confirmed=True` and the `h` that `asked` gave: without the first `NeedsYes`, with another `h` `Stale`.
   Turning `allow_gemini` or `gemini_checks` off is tightening.
5. **While a run is going on that app** (`api.now_running(ctx)`'s `current_run.json`/`current_reply.json`, `state.lock_holder`, or `lanes.busy(ctx, now)` == `"answering"` — not `"asks"`, which waits for the user) loosening is refused (`Busy`, the page's 409). Tightening is **not** refused: it is written at once, and any live run on `app` is stopped, since it started with the looser rules. (SPEC 8.2 says 409 for both; making something
   private must never have to wait. SPEC is changed with this brief.) **Stop mechanism:** add `stop_reason: str | None = None` to `watch.kill_reason`/`watch.tick` (returning `"kill"` -> `"killed: <reason>"`, which `runs.try_verdict` treats as `"keep"` so it costs no try); in `claude.run` and `agy.run`'s poll loop, read `rf.folder / "stop"` when present and pass its text as `stop_reason`; when tightening, `privacy.py` writes `state\run-files\<run_id>\stop` for every live run on `app` whose `run-files\<run_id>\` exists.
   **A run that is just starting** has passed `guard` but can't be seen yet, so the switch would miss it. `claude.run` and `agy.run` therefore get `still: Callable[[], str | None] | None = None`, asked once, right after `runs.write_current` and before the prompt is given: a reason ends the run as `killed: <reason>`, with the
   prompt never sent. The pass and `reply._run_claude` fill it with the same `hooks.env_checks` they asked before (`trigger._environment`'s last loop, as a function of its own). So the switch either finds the run or the run finds the switch. The order in `privacy.py` matters for this: the setting is written first, then the live runs are looked for.
6. **`refresh_copy`** means: no run on this app before step 55's refresh has cleared it. `guard` (step 39) says no meanwhile: "The copy of <app> is being made again under its new privacy." (The pass goes on with other work: done with step 39.) Until step 55 exists, nothing clears it, and no app of the user's is in v2's data.
7. **Checks of a strict app** (E41): `checks_allowed` is true for a normal app; for a strict one it is `settings["gemini_checks"] is True`. `queue._assign_check` and `_assign_final_check` ask it instead of `gemini_allowed` (update the two existing strict-check tests in `v2\tests\test_queue.py` to set `gemini_checks: True` and check that `allow_gemini: True` alone still skips checks); building still asks `gemini_allowed`. A new app that is approved strict gets `gemini_checks = true` in step 43's guide approval (not in `set_switch("strict", True)`, which turns it off); a registered one has no key, so off.
   `gemini_checks = "never"` is for an app under a rule about the code itself: `checks_allowed` is false, the skip's reason is "a rule about this app's code keeps the other family out", and `set_switch` refuses to turn it on; only the text in `projects.toml` does.
8. **Take it back** of a switch: tightening can be taken back only through the confirmation, so the action is journalled with `loosens_back: true` (a new field of `journal.Action`, false when missing) and `take_back` refuses it with "Use the switch on About: it says what changes." Loosening can be taken back at once.
9. Each switch writes one timeline entry (`you`, `decision`) in plain words and one entry in the rules' history. A strict app's entry isn't sent to any other app.

**Silent questions:** *From the phone?* The function has no such caller, and `SWITCHES` isn't among the phone's actions (E35). *Strict on, twice?* The second changes nothing and writes nothing. *`projects.toml` can't be read?* Every app is strict and no switch works. *An error halfway?* The order is: the setting that is
stricter first, the looser one last; so a half-done change is on the strict side. Strict off when only a work's file held it: the app's own setting becomes strict first, then the works let go, and the app's setting goes last. *The rule names another app?* It is words for this app only.

### Tests of step 40

- a message's rule is in the next run's rules after the press, for the whole app, with its history; before the press it isn't;
- v1's cases of the card, with X029's last case changed;
- each switch in both directions, with and without the yes, with an old `h`, and with a run going;
- a run that is just starting is asked once more and never gets its prompt; one that works is ended by the file (`claude.run` in the acceptance test; the same for `agy.run` in the builder's own);
- an error injected after each write of `strict` on and off leaves an app that is strict;
- a strict app's check goes to Gemini only with `gemini_checks`, and its build steps never.

---

## Calls made in this brief (for the checker)

What SPEC and the recipe left open, or what this brief changes in them. Please look at each one.

1. **Two parts move to the step where what they need exists:** the three drawings of an open point go from step 109 to 53 (it builds the picture program), and the pretend user in the final check goes from 110 to 48, right after the step that builds the final check. Until 53, a point that is about how something looks is asked in words.
2. **The rule card moves from step 38 to 40**, next to the rule from a message, which uses the same parser. Costs: 38 is 8%, 39 is 5%, 40 is 8%. Pins that stood with 38 and 39 only because of their numbers go to the steps that build them: X047 and X048 to 60, X050 and X051 to 53, X053 to 55. X049, X052 and S002 were built in steps 20, 23 and 09.
3. **An app's own rules have a place** (`projects\<name>\rules.json`), instead of the current work's file (SPEC 8.2): the next piece of work would have started without them.
4. **`words` is a new kind of rule.** SPEC 5.6 has "always write tests in pytest" as an example of a rule, and v1's six kinds can't hold it.
5. **A broken rules file stops the app's runs** (v1's S001 read it as "no changes").
6. **SPEC 3.3's order had a hole:** `approving` was cleared before the originals were removed, so a crash between the two left them there for good. Now it is cleared last.
7. **An idea's timeline stays after the approval,** since the journal can't bring one back.
8. **The code folder is made just before the work's first run,** not by the click: Take it back would refuse an approval whose files changed since.
9. **The taste run may not write `about-me.md`.** It writes a section, and the program puts it in.
10. **Tightening privacy never waits** for a run that is going, and stops it. SPEC 8.2 refused both directions.
11. **Notes from other AIs:** folders with a strict app's name anywhere in their name are never opened, and nothing is collected when `autoMemoryDirectory` is set. Both lose some notes that would have been fine.
12. **The guesses, the pretend user and the line-up have no tools.** What they know is in the prompt.
13. **Ideas that wait for the user's answers count towards `max_open_proposals`,** so v2 never asks about more ideas than it would have written up.
14. **Turning Strict on also takes back an earlier yes to `gemini_checks`** (SPEC 8.2 named only `allow_gemini`). A yes given to one strict time doesn't count for the next one.
15. **`privacy: strict` in a message's rule or a card is the whole Strict switch,** not only that one setting, so it can't leave Gemini on or the copy as it was.
16. **What the user attached doesn't stop a strict app's runs.** `guard` looks for data in the code folders; an attachment that the rules mark as data is denied by name, as `reply_reads` does it now.
17. **Without `hooks`, a reply takes the registry's** (`reply.run`), so there is no way to start one without the last look.

---

## Notes for later briefs (from the reports of G5)

- **The web step that records an edit of an idea (its journal action):** `ideas\wishes\<key>.json` and `ideas\wishes\<key>\` are among its paths, or Take it back brings back the line without its answers (step 109).
- **Step 70 (Do it now):** on an idea that still needs its guesses the button starts `wishes`, not `propose`. A hold on `propose:*` should say whether it holds the guesses too.
- **The web step with the play button (65 or 70):** taking back a play *message* that has its answer already removes both from the conversation and leaves the points it settled, without a button to take those back. It should take the answer's action back too, or refuse.
- **The group check of G5, on step 110:** `known.json` is one file for all ideas, so Take it back on an answer is refused once an answer about another idea has been recorded (`change_answer` still works). Good enough?
- **Step 42 (the plan and what follows), safety:** work is built only while its proposal says APPROVED, and never for an app whose `app.json` still has `approving`. An app built here that has neither a folder nor a copy yet gives `code_folder` nothing to start a later change from: say where that code is.
- **Step 43 (the guide book), safety:** `gemini_checks = true` for a new strict app only when `app.json` has no `strict_from`: there the user is asked.
- **Step 53 (drawings):** the drawings of an idea are removed at approval; should the picked one go to the app?
- **Step 54 (picking a look), safety:** the pick calls `taste.note_pick` with the `design\` folder that stands beside the work's `PROPOSAL.md` (that is how a test item is told), names `ideas\taste.json` in its journal action and commits it. `looks_note(ctx)` fills `{{taste}}` for Claude's runs only: the Taste section can hold a point from an app that became strict later, so another player gets none.
- **The page with the Strict switch (step 65 or 70):** when it goes on, say that what was learned from this app's looks before stays in Taste, and a note kept before stays in "What your chats show", with links to both (Gemini's runs read `about-me.md` too). The page's save of `about-me.md` holds the `about-me` lock (`about_me.put` has `expect` for a section).
- **The group check of G5, on step 37:** Take it back on Propose this or Take off is refused once a weekly run changed `shelf.md`. An approved idea that never stood on the shelf can be offered again in the same words (`add` could look at the proposals' lines too).
- **Step 56 (Put it in a new folder), safety:** an app that gets its entry in `projects.toml` takes all of `apps.SWITCHES` along from its `rules.json` (SPEC 8.2). A test: the same `effective` before and after.
- **Step 102 (what goes to the phone), safety:** the alert about an app whose rules can't be read names the app in its text and has no `app`. Such an app counts as strict, so an alert goes to the phone with the general words of a notification only.
- **Step 55 (the app's copies):** a missing folder of the user's, or a broken `.claude\settings.json` or `.claude_audits\config.json` in it, also stops the app's runs, and no alert says so. The copy's refresh looks into that folder anyway, so it can say it.
- **The page with an app's rules (step 68):** it shows `Effective.notes`, or a setting that isn't understood stays unseen.
- **The group check of G5, on step 38:** writing a value into a `projects.toml` with mixed line ends makes them all CRLF (code of step 01).
- **Step 65 (an idea's page):** once the idea is an app, a message on its old page, or a reply still on its way at the approval, belongs in the app's conversation.
- **Step 88 (v1's data comes over):** an APPROVED proposal without its work folder and without a noted decision goes back to PROPOSED, so the work folders and `decisions.json` come over first.
- **The steps that fill suggestions (47 the report, 48 the pretend user):** `suggestions.add` takes the journal's lock, so it is called outside a journal action. A list that can't be read (`suggestions.Unreadable`) needs a line on the app's page.
- **The prompt of G5's group check names four more commits:** steps 81 (`adbca27`), 82 (`409f04d`), 49 (`d955cf4`) and 83 (`d4b969d`) were built beside G5 in a second chat (brief `S1-brief.md`) and had no group check of their own (RECIPE 7.5).
- **The group check of G5, on every Take it back:** steps 37, 110, 111 and 112 each found that it is refused once a run or a later answer changed the same file, since the journal restores whole files. Is that good enough, or should the lists (`shelf.md`, `learn.json`, `suggestions.json`, `known.json`) take back only their own entry?
- **Steps 42 and 45 (a build step's folders), safety:** `deny` comes from `reads.run_deny` with the folders really given (`folders=`), or `guard` refuses the run. It gives no rules for links: a step refuses a link in the folders it hands to a run, or adds `reply_reads`' link rules (`reads._link_rules`). For a strict app `guard` refuses its records with a link that no rule closes, and with `Bash` any link in them. With `Bash`, `Read` rules hold nothing back, so step 45 moves the files away.
- **Step 55 (the app's copies), safety:** what arrives in a folder between the last look and the run isn't seen (`still` of step 40 makes that time short), so the refresh never puts a file in while a run is starting or going.
- **Step 102 (what goes to the phone), safety, also:** a run refused for a day makes an alert that names the app and nothing else.
- **Step 55 (the app's copies), safety, also:** each copy remembers under which privacy it was made, and is made again when that differs from
  now: a Strict switch that failed halfway can leave the copy unmarked (`refresh_copy`) until it is pressed again, which does the rest.
- **Step 68 (an app's rules on the page), safety:** Strict and the two Gemini switches go through `privacy.set_switch` only; `rules.change` is never
  called with `privacy` from a page. Its journal actions have the kind `rule`, or Take it back doesn't stop a run that is going, and
  `tightens_back` says whether taking it back forbids something again (without it every Take it back stops the runs). The page says
  that a stricter rule stops what runs on the app now.
- **Step 65 (the conversation):** a reply that a switch stopped says "couldn't answer" and isn't tried again. It should say that the switch did it.
- **Step 108 (Mad Scientist), safety:** `privacy._make_strict` is where the open trials of an app are stopped.
- **The next real check, safety:** a run in Ubuntu that gets a stop file while it works; so far only pretend programs were stopped.
- **Settings, About you (the web step):** when nothing is collected, the page says why, with the reason `learn.folders(ctx)` gives.
- **The first real look at Claude Code's notes (step 111):** the shape of the notes and the folder names on this PC were taken from the documentation and the brief, not looked at. Before the switch, look once with a count and the reasons only.
- **The first real runs of `guess`** (they are cheap): do the models keep to the form, what does one cost, and does Claude Code read a `CLAUDE.md` of a folder above `state\wishes\` into them?

---

## Checked by Gemini (Gemini Neon, 2026-12-26)

- **Step 35 (`G5-brief.md`, `test_step35.py`) — broken `inbox.json` handling and `BROKEN_LINKS` reporting:** `link_found` calling `ideas.link` on a broken `inbox.json` would set the file aside and start empty, and returning `[]` from `tasks` surfaced no problem line anywhere; added `ideas.links_problem(ctx)` checked by `next_idea`, `tasks` and `link_found`, surfaced broken `inbox.json` as an `"alert"` stage (urgency 1) in `Proposals` (listing all returned stage names in `Proposals.stages`), and added assertions in `test_step35.py`.
- **Step 35 (`G5-brief.md`) — `reply_reads` fail-closed on broken `projects.toml`, `apps_named`, app-marked proposals, settle/stage details:** `rules.reply_reads` did not check `apps.projects_problem(ctx)`, so calling it from `proposal.py` on a broken `projects.toml` would hand back `copies\<app>` with `deny=[]`; required `reply_reads` itself to raise `RulesUnreadable`, matched `apps_named` against `apps.apps(ctx, sync=False)`, ensured app-marked proposals create `projects\<app>\proposals\` with `projects\<app>\` in `add_dirs` and commit in both `"ideas"` and `"projects"`, read unlearned decisions from `ideas.load_decisions(ctx)` in `settle`, defaulted missing/invalid `since` to `0.0`, and fell back `thing.idea` to `p.stem`.
- **Step 109 (`G5-brief.md`, `test_step109.py`) — contradiction with Step 110 on `asked()` before `pretend`, `next_run` loop/skip bug, broken files and missing lists/tests:** `test_step109.py:117-120` called `wishes.asked()` on `pretend=None` points, contradicting `test_step110.py:61`; updated `test_step109.py` to run `self.through(...)` on a second idea and verify overflow non-`ALWAYS_ASKED` points become `decided`, and clarified overflow capping moves from `lineup` (109) to `pretend` (110). Added `Wishes.lined_up: bool = False` so all-suggestion lineups don't loop and Step 110's play `Noted` points don't skip `lineup`; gated `wishes.FLOW.tasks` on `links_problem`/`projects_problem`; required `ctx.lock(f"wishes-{key}")` + `files.set_aside` on corrupt `wishes\<key>.json`; specified `task.kind = "wishes"`, `store\ideas.py:edit_idea` cleanup, `parse_lineup`/`answer`/`just_write` edge cases, band-7 order (`wishes` before `propose` in `queue._sort_key`), and existing unit tests to update (`test_main.py`, `test_config.py`, `test_phases.py`).
- **Step 110 (`G5-brief.md`) — impossible Take-it-back promise on a play line, `reply.send` signature and `Way` flow:** a play message's journal action closes before the async reply settles `wishes\<key>.json`; changed `Way.settle` to wrap writing `wishes\<key>.json` and appending the play reply in its own `journal.action(ctx, "play", ..., [wishes_rel], idea=key)` so Take it back on the reply restores both. Added `way: str | None = None` to `reply.send`, required all unanswered messages to share the **same** `way` (falling back to ordinary reply once a proposal exists), gave play `Noted` points `n1, ...` ids, clarified `Way.read`/`Way.settle` and `_run_claude` skipping `Reply`-only fields, limited `known.json` recording to `KINDS`, and required `change_answer` to reject invalid/non-settled points.
- **Step 36 (`G5-brief.md`) — concurrent same-title approval race, `timeline.copy_idea` idempotency, `code_folder` tar/git hardening, existing-app/revise/hand-edited details:** `journal.action` takes `paths` before acquiring its lock, so two concurrent same-title approvals could collide; added an inside-lock re-check and bounded retry of `name_from_title`. Made `timeline.copy_idea` lock both timelines in sorted order, write via `files.write_bytes`, and return existing seqs idempotently; required `tarfile.extractall(..., filter="data")`, `history.GIT_CFG`, and `projects_problem`/`RulesUnreadable` checks in `code_folder`; clarified existing-app approval, `revise` on app proposals (`tries_key`, strict `reply_reads`, repo commit), and `finish` handling hand-edited `Status: APPROVED` proposals (skipping `SETUP_KIND`).
- **Step 37 (`G5-brief.md`, `SPEC.md`) — Take-it-back fragility on `take_off`, prompt rewrites and heading matching:** moved `taken_off` fingerprints from `state\meta.json` to `state\shelf.json` (and added it to SPEC 3.5) so unrelated background meta writes don't break Take it back on `take_off`; noted `suggest.md`/`taste.md` rewrites, `give_me_ideas` bypassing weekly/open/12 caps and resetting tries on `suggest:asked`, `### ` subheadings allowed in `taste`, and `^## <title>(?:\s|$|\()` + BOM/CRLF preservation in `about_me`.
- **Step 111 (`G5-brief.md`, `test_step111.py`, `SPEC.md`) — underscore strict-app names in transcript folders, `paste`/config/upkeep mismatches, `copy-data` skip list:** Claude Code turns `_` into `-` in transcript folders (`quiet_lab` -> `quiet-lab`), so raw-name matching missed moved underscore-named strict apps; matched both raw `app.name` and `activity.transcript_folder(app.name)` (plus resolved `app.folder`, `ctx.projects_dir` scan, Windows + `/mnt/...` forms for `[learn] never`, `os.scandir` without listing `<project>` itself, Windows-only home) and added an underscore strict app case to `test_step111.py`. Aligned `paste` text with `test_step111.py` (blank/heading skipped silently, cap 20/call, `[A-Za-z]:[\\/]`), added `"texts"` clamp kind for `[learn] never`, 1-arg `learn.upkeep(ctx)` wrapper, `sum_use` seek/negative/bool/out-of-order guards, and `learn.json`/`learn_seen.json` in `copy_data.STATE_NAMES` and SPEC 3.5/9.1.
- **Step 112 (`G5-brief.md`, `SPEC.md`) — missing registries, band-6 order, double-`yes` lock and SPEC 3.5 alignment:** listed all registries `"learn"` joins (`TASK_KINDS`, `COST_KEYS`, config, `PLACEHOLDERS`, `BANDS`), ordered `"taste"` before `"learn"` in band 6 of `queue._sort_key` (SPEC 5.3), required `suggestions.yes` to re-check `"open"` inside `reply.send`'s journal lock with `suggestions.json` in `paths`, and aligned SPEC 3.5's `wishes\<key>.json` and `suggestions.json` field lists with the brief and tests.
- **Step 38 (`G5-brief.md`) — missing `gemini_checks` key, missing `apps.drop_project_value`, fail-closed `strict_app`:** added `gemini_checks` to the `projects.toml` key list, added `apps.drop_project_value` for `reset` on registered apps (refreshing `ctx.projects`), required `strict_app` to check `projects\<app>\rules.json` and fail closed when unreadable, and raised `RulesUnreadable` on unknown string values of `privacy`.
- **Step 39 (`G5-brief.md`) — `reply.spec` missing `"player"` in `meta` and `guard` folder scoping:** added `"player": "claude"` to `reply.spec`'s `meta` (otherwise `guard` fails real reply specs), failed closed when `meta.get("player")` is missing, scoped `run_deny` inside `guard` to `app`'s own folders only, checked `writable`/`wrap_up_writable` against registered user folders by resolved path parts, and listed the `refresh_copy` check.
- **Step 40 (`G5-brief.md`, `test_step40.py`) — missing engine stop mechanism, nested journal deadlock, write order and broken `test_queue.py` tests:** `watch.py`/`claude.py`/`agy.py` had no per-run stop mechanism; specified `watch.kill_reason`/`watch.tick(..., stop_reason=...)`, `state\run-files\<run_id>\stop` checked in `claude.run`/`agy.run` and written by `privacy.py` on tightening (plus `api.now_running` and `lanes.busy == "answering"` in active-run detection), and added assertions in `test_step40.py`. Fixed nested `journal.action` deadlock when `rule_card.apply` hits `privacy: strict` via an internal `privacy.py` helper, pinned exact first/last `write_bytes` order for `strict` on/off, clarified Step 43 (not `set_switch`) sets `gemini_checks = true` for new strict apps, and noted updating the two existing strict-check tests in `test_queue.py` for `checks_allowed`.
- **Calls 1–17 and build order:** reviewed all 17 calls and the build order (`35, 109, 110, 36, 37, 111, 112, 38, 39, 40`); every call is sound (with Calls 10 and 11 hardened above) and the build order has no forward dependency breaks.

## Questions for the user

none

---

## Claude's review of Gemini's check (2026-12-26)

Every change was read against the code and tried on the throwaway version, which was brought up to it. Kept as it is, but for these:

1. **Step 36, links in a repository:** `filter="data"` doesn't refuse a link that stays inside the folder. Tried: on Windows it becomes a second copy of the file. Now any link refuses the folder, with a test.
2. **Step 38, an unknown word for `privacy`:** the check covered the `rules.json` files, not `projects.toml`, and no test had such a word. Both are there now.
3. **Step 40, a run that is just starting:** between `guard` and `current_run.json` a run could miss the new stop file and go on with the looser rules. `still` closes that, with a test that runs a pretend `claude`.
4. **Step 39, found on the way:** an app without a copy has no `refresh_copy`, so `guard` would have let a run with the open internet start on an app that had just become strict. `guard` looks at `spec.network` now, with a test.
5. **Steps 109, 110 and 36:** the order of the locks, and that the second look comes before the first write.

Each of these four tests, and Gemini's two new ones (35, 40), fails when its part is taken out of the throwaway version; all ten files pass on it. The ten files are sealed.

---

## After G5's group check (2026-12-26)

The checks are `G5-check-A.md`, `G5-check-B.md` and `G5-check-C.md`, with the answers at their ends. Where a rule above says otherwise, this holds.

**Steps 36, 38, 39 and 40** (part B):

- **Step 36, a power cut while a proposal about an existing app is approved:** `state\approval.json` says so, and the next pass finishes the approval (SPEC 3.3).
- **Step 39, rule 2, what `guard` also says no to:** commands, or a site, that the rules don't give now (the sites for a run with commands or of another family; `localhost` and `rules.BUILD_HOSTS` are fine); a run that gets the app's records or a work's folder without the rules of every work in it; for a strict app a link in its records or in `ideas\attachments\` that no rule closes; for another family's run any link that leads from its folders to a place of the program's or yours that it isn't given.
- **Step 39, call 16** holds for the files the user attached, not for links among them.
- **Step 40, Strict on, twice:** the second press changes nothing once the first has ended. One that stopped halfway is finished by the next press. The two Gemini switches: a second "off" asks the runs again to stop.
- **Step 40, `still`:** the stop file is also looked for right before the prompt is given, and once more after the run has ended; a run stopped there is `killed`, and no flow settles it.
- **Step 40, a rule taken back** stops the runs only when that forbids something again; for a privacy switch always.

**Since Gemini's fix check** (`G5-fix-check-1.md` and `G5-fix-check-2.md`; where a line above says otherwise, this holds):

- **Step 36:** the next pass tries to finish such an approval until it can. A status you changed by hand, or your next answer, takes it away, and that answer is refused while it can't be taken away. Other approvals into an app wait meanwhile.
- **Step 36, a new app starts strict** also when your note on an attached file, or where it came from, names a strict app.
- **Step 39, rule 2:** a run has commands when it has `Bash` or `shell` (`reads.has_commands`). Links are judged by the folders the run is given, not by the app's records, and one is closed by both `Read(x)` and `Read(x/**)`. The commands, internet and sites of every work whose folder is given count; with the whole records the app's own do too.
- **Step 40, the second press of Strict on** does something again for an app whose setting was changed by hand since.
- **Step 45:** the shared start is dropped when the app became strict in any way, or its rules can't be read; its record isn't `ok`.
- **Step 85:** a project is strict too when `projects\` or its folder there is a link or can't be listed. Strict work in `lab\` whose project is gone makes nothing strict: step 85 tells the user.
- **Steps 35 and 36, what makes an idea or a proposal private** is one question, `proposal.names_private`: its line, its text, each attached file (name, note, source), its wishes, its app; yes when a part can't be read. Every task and prompt made from an idea or a proposal asks it, once more when the run is made.
- **Step 35, what a run may write:** a strict propose or revise run writes the proposal alone, not `learned.md`.
- **Steps 35 and 36, a status that a run left** is set to PROPOSED, but not when a button of yours wrote it since the run began. An approval that began and was cut short counts as the button. An entry in `state\proposals.json` may hold `run`: when its last revision began.
- **Step 110:** a play's action names the idea's file only when something is taken in.

**For later steps:**

- **Step 41, safety:** the hosts an app may be built from are `rules.BUILD_HOSTS`. A host that is neither there nor among the package downloads is refused by `guard`.
- **Step 45, safety:** a shared start is dropped when the app's privacy changed while it ran (`bases.step_base`). Its test for a build step presses Strict while the first run works.
- **Step 55:** it clears `refresh_copy`; a Strict on that is finished by a second press marks the copy again.
- **Step 85, safety:** `V1.projects()` counts a project as strict when any of its work is, so `strict` can be used as it is. Looking through the copies for data stays that step's own.

**Steps 35, 109, 110, 37, 111 and 112** (part A):

- **Every text that leaves for a prompt, a notification or a file all runs read** is asked of `learn.strict_said(ctx)`: does it name a strict app, by name or title, in any form, without backticks. While that isn't known, every text does.
- **Every settle that writes a file the journal follows** takes the journal's lock first; when it can't have it, it returns `registry.BUSY`, a failed try.
- **Step 35, `note_decisions`:** a change from REVISE to anything but PROPOSED that no button of the user's wrote is set to PROPOSED, and the user is asked again; a word typed by hand too.
- **Step 35, decisions for `learned.md`:** left out are those whose proposal is gone or whose words name a strict app. A run about a strict idea isn't asked for any.
- **Step 36:** which strict apps a new app's proposal names is asked of `learn.strict_named`, so an app known by its `rules.json` alone counts.
- **Step 37, `shelf.add`:** a line that is written up already, by its idea's line or its title, isn't added; an offer of Claude's that names a strict app is dropped.
- **Step 109:** a guess also gets the names of the attached files with the user's notes on them.
- **Step 110:** a play that comes back after Just write it takes nothing in, and says so.
- **Step 111:** a point of an app that turned strict is out of sight, and can't be kept in any words, from that moment on; it is dropped at the next pass, which looks again whatever the day says.

**For later steps:**

- **Step 65 (an idea's page):** its questions are `wishes.asked(wishes.for_user(ctx, key))`, never of `load`.
- **Any later flow** with a settle: the journal's lock and `BUSY`, as above; any later text for a prompt or a notification: `strict_said`.
