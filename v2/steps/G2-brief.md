# Brief for group G2: storage (steps 04–13)

Written for the builder of each step (Claude Sonnet; Opus on a retry) and for Gemini, who checks this
brief before any step starts (V2-PROMPT 6.4, 7). It follows `v2\PLAN.md` G2 and `v2\SPEC.md`
sections 3.2–3.6, 4.2, 5.4, 5.6 (the locks), 5.10 and 6. Where this brief and SPEC.md disagree,
SPEC.md wins and the step's report says so.

**What G2 makes:** `v2\thinkerer\store\`, every file format v2 keeps, read and written in one place:
ideas and proposals, apps and `projects.toml`, attachments, work folders, plans and briefs,
timelines, run records and tries, the runtime state, v2's own commits, and the action journal behind
"Take it back". About 55% of a 5-hour window: 5 + 6 + 6 + 5 + 6 + 5 + 6 + 5 + 4 + 7.

## Rules for every step of G2

G1's rules hold unchanged (`G1-brief.md`, "Rules for every step of G1": read first, where, tests
first, imports in tests, line IDs, no module-level paths, report and commit). In addition:

- **Typed (from step 06 on).** `v2\thinkerer\` passes `mypy --strict` (`v2\mypy.ini`, run by
  `test_types.py` with the other tests; the user's choice of 2026-12-18). Annotate every function as you
  write it; `ctx` is `Context`, imported under `if TYPE_CHECKING:`. JSON values may be `Any`; a value read
  from a file is narrowed with `isinstance` before it is returned as a precise type. No `# type: ignore`
  without its error code and a reason. mypy is installed for the user; install nothing else.
- **v2's layout only.** `store\` reads and writes v2's layout (SPEC 3.2): `projects\<name>\work\<id>\`,
  `ideas\inbox.json`, timelines. `v2-data\` is still in v1's layout until the migration (step 88), so
  nothing in G2 runs against it, and no step reads the user's real ideas, proposals or projects for
  fixtures. Fixtures are built by the tests in temporary folders, shaped after v1's own test fixtures
  and `runner\prompts\proposal_template.md`, with a CRLF and a BOM variant where a format is text.
- **Storage knows files and formats, nothing about flows** (SPEC 4.2). No `store` module imports
  `flows`, `engine` or `web`. Store modules may import each other and `context`.
- **Every write goes through `store.files`.** The ast test of step 02 stays green: no module but
  `store\files.py` calls `os.replace`, opens a file for writing, or calls `.write_text`/`.write_bytes`
  on a path. Because `v2\tests\test_files.py` (`OnlyFilesWrites`) currently flags any `.write_text`/
  `.write_bytes` attribute call including `files.write_text`/`files.write_bytes` (03-report.md), step
  04 narrows that scan to allow calls on the `store.files` module itself (imported as `files`) while
  still catching `.write_text`/`.write_bytes` on anything else. `shutil.copy2`, `shutil.copytree`,
  `shutil.move`, `shutil.rmtree` and `Path.unlink` are allowed (they copy, move or delete whole files).
  Steps 09 and 10 add the two functions `files.py` still lacks (below); nothing else is added to it.
- **Text keeps its bytes.** Any edit of a Markdown or TOML file the user can also edit by hand
  (`inbox.md`, proposals, `PROGRESS.md`, `projects.toml`) reads with `files.read_doc` and writes with
  `files.write_doc` (or `write_bytes` for `projects.toml`), so CRLF stays CRLF, LF stays LF and a BOM
  stays (F019). Reading without writing may use `read_text` and `\r\n`-normalize.
- **Read-modify-write takes a lock.** The web server is threaded and two lanes run at once (SPEC 5.6),
  so every store function that reads a file, changes it and writes it back holds `ctx.lock(key)` for
  the whole of it (step 04 adds `ctx.lock`). Pure text functions (`parse_*`, `set_field`, ...) take
  and return strings and need no lock.
- **Functions for lines pinned later.** Some functions built here serve lines a later step pins
  (I013–I022 in step 65, B039/B045/S035 in steps 42/45, B062–B063 in step 67, G036 in step 42,
  R053 in step 45). Test them here with v1's cases, but **name only this step's own lines** in
  docstrings; the later step names its lines when it uses the function.
- **Moved readers.** Step 06 replaces `context._read_projects` with `store.apps.read_projects`, and
  step 11 replaces `context._read_json_dict` for settings with `store.state.settings`; each removes
  the old private reader and its "Step NN moves this" comment.

## Step 04: The inbox (about 5%)

Pins: **I006, I007**. Module: `v2\thinkerer\store\ideas.py` (first part; about 250 lines after this
step), plus `Context.lock` in `context.py`. Read: v1 `runner\tasks.py` (`parse_inbox`, `slugify`,
`unique_slug`), `runner\webui.py` (`add_idea`, `change_idea`, `append_to_section`, `section_bounds`,
`post_idea_edit`), `runner\attachments.py` (`idea_key`), and the tests `test_tasks: ParsingTests,
PlanTests.test_file_name_avoids_existing_proposal`, `test_webui: EditTests.test_add_idea*,
HttpTests.test_change_or_remove_an_idea`.

### `Context.lock` (in `context.py`)

```python
def lock(self, key: str, *, timeout: float = 10.0, stale_after: float = 600.0)
    # files.lock(self.state / "locks" / f"{key}.lock", stale_after=..., timeout=..., clock=self.clock)
```

`key` must match `[A-Za-z0-9_.-]{1,160}`, not start with `.`, and pass `files.safe(self.state / "locks",
f"{key}.lock")` (so reserved device names like `con` are refused too, and a long `work-<64-char-app>-
<55-char-id>` key fits), else `ValueError`. Every small lock of v2 lives in `state\locks\` (outside
the two git repositories, so a lock file is never committed and never read by a run). Keys used in G2:
`inbox`, `proposal-<stem>`, `projects-toml`, `app-<name>`, `attachments-<sha256 of the folder's
data-relative path, 12 hex>`, `work-<app>-<id>`, `timeline-app-<name>`, `timeline-idea-<key>`, `runs`,
`attempts`, `checks`, `run-now`, `settings`, `meta`, `keep-going`, `git-ideas`, `git-projects`,
`journal`. `state\reply.lock` (SPEC 3.5) and `state\lock.json` (step 11) stay where SPEC puts them.

### `store\ideas.py`: the inbox

```python
INBOX_SECTION = "Your ideas"
def inbox_path(ctx) -> Path                          # <data>\ideas\inbox.md
def parse_inbox(text: str) -> list[str]              # I006
def load_inbox(ctx) -> list[str]                     # [] if the file is missing
def idea_key(line: str) -> str                       # "idea-" + sha256(line.strip())[:10], as v1
def add_idea(text: str, idea: str, app: str = "", apps=()) -> str
def change_idea(text: str, old: str, new: str, app: str = "", apps=()) -> str   # new "" removes
def links(ctx) -> dict                               # ideas\inbox.json
def link(ctx, line: str, *, proposal: str | None = None, app: str | None = None) -> None
def edit_idea(ctx, key: str, new: str, app: str = "", apps=None) -> str | None  # new line, None if removed
def slugify(text: str, default: str = "idea") -> str # I007, v1's exactly (customizable fallback)
def unique_slug(slug: str, taken: set[str]) -> str   # I007, v1's (case-insensitive against taken)
def taken_stems(ctx) -> set[str]                     # every "x.md" in proposals\ and work\* (not requests)
class IdeaError(Exception)                           # a refusal, with the sentence the page shows
```

- **`parse_inbox` (I006, change D2):** only `- ` bullets under `## Your ideas` (heading matched
  case-insensitively, as v1, tolerating a leading UTF-8 BOM on line 1) count, in file order, empty
  bullets skipped, each stripped. Every other section is ignored, **including `## Gemini's suggestions`**:
  in v2 Claude's and Gemini's own ideas live on the shelf (`ideas\shelf.md`, step 37), and the migration
  moves unproposed Gemini bullets there (SPEC 9.2). The test shows a Gemini bullet is not returned.
- **`add_idea`, `change_idea`:** v1's, with `project` renamed `app` and the marker kept exactly as v1
  writes it, ``(project `name`)``, so v1's lines and v2's read the same (SPEC 3.3: such a line makes a
  proposal about that app). `add_idea` appends at the end of `## Your ideas`, creating the section
  before any other `## ` section (v1's `append_to_section`); refuses an empty idea, one over 8,000
  characters (v1's `MAX_TEXT`), a repeat of an existing line, and an unknown app. `change_idea` finds
  the first bullet equal to `old` under `## Your ideas` only (tolerating a leading BOM on line 1 while
  keeping it in the file).
- **`inbox.json`** (SPEC 3.3): `{line: {"proposal": "<stem>.md", "at": epoch, "app": name | null}}`.
  Keys are the exact lines; `proposal` keeps v1's value, the file name with `.md`, so the migration
  moves the file with every key and value as it was and only adds `app`. `links` reads it with
  `read_json(..., {})`; `link` updates one entry under `ctx.lock("inbox")` and writes atomically,
  preserving existing `proposal` and `at` when called later with only `app` (SPEC 3.3 step 4) and
  setting `at` to `ctx.clock()` when creating an entry or setting `proposal`.
- **`edit_idea` (the "keeps its link only before a proposal" rule of PLAN 04):** under
  `ctx.lock("inbox")`: finds the line whose `idea_key` is `key`; refuses (`IdeaError`, "Only an idea
  not written up yet can be changed here. Ask for changes on its proposal instead.") when the line is
  missing or `inbox.json` links it to a proposal; changes or removes it with `change_idea` (`apps`
  defaults to `ctx.projects` if omitted), writing `inbox.md` with its own line endings; on a change,
  returns the normalized new line (even when unchanged) and, when the new key differs from `key`, moves
  `ideas\attachments\<old key>\` and `ideas\timelines\<old key>.jsonl` to the new key's names when
  those don't exist yet (v1 moved only the attachments; the timeline is v2's and follows its idea the
  same way). A removal deletes nothing else (as v1).
- **Proposal stems are unique across the whole data root** (call 1 below): `taken_stems` lists the
  proposals of `ideas\proposals\` and of every app's `proposals\`, plus `<id>.md` for every existing
  `projects\*\work\*` folder other than `requests`, so a stem names one proposal and one work item
  everywhere, and v1's attempts keys (`execute:<stem>:...`, S024) stay unique. `unique_slug` compares
  against `taken` case-insensitively.

### Tests of step 04

- I006: v1's `test_inbox_sections_and_order` cases, adapted: Your ideas in order, empty bullets
  skipped, other sections ignored, a Gemini bullet not returned; CRLF text parses the same.
- I007: v1's `test_slugify` (colon, six words, brackets, Turkish letters, 50 characters, "idea") and
  `test_file_name_avoids_existing_proposal`; `taken_stems` sees a stem used in another app's
  `proposals\`.
- `add_idea`/`change_idea`: v1's EditTests cases (joined line breaks, the app marker, the section
  created before another section, refusals).
- `edit_idea`: a CRLF `inbox.md` stays CRLF; attachments and timeline move to the new key; a linked
  line is refused and nothing changes; removing leaves the attachments where they were.
- `ctx.lock`: a bad key is refused; the lock file is under `state\locks\`.

**Done when** (PLAN): v1's inbox fixtures parse the same (but for D2's Gemini section); an edited
line keeps its link only before a proposal; all tests pass.

## Step 05: Proposals (about 6%)

Pins: **A021, F009, F016, F017, I004, I008**. Module: `store\ideas.py` (second part; about 650 lines
in all). Read: v1 `runner\tasks.py` (`parse_proposal`, `_field`, `is_test`, `teaches_nothing`,
`detect_decisions`, `load_proposals`), `runner\webui.py` (`FIELD_RE`, `split_head`, `set_field`,
`section_bounds`, `append_to_section`, `note_block`, `decide_proposal`, `ACTIONS`),
`runner\audits.py` (`parse_units`), `runner\idle_runner.py` (`LEARNED_HEADER`, `decisions_block`,
`save_state`), and the tests `test_tasks: ParsingTests.test_proposal_fields, DecisionTests`,
`test_webui: MarkdownTests.test_split_head, EditTests`, `test_audits: PlanAuditTests.test_parse_setup_proposal`.

```python
@dataclass(frozen=True)
class Proposal:
    name: str            # "x.md"
    stem: str            # "x"
    app: str | None      # the app whose proposals\ holds it; None in ideas\proposals\
    title: str
    status: str          # first word of Status, upper case; "?" when missing
    origin: str
    inbox_line: str      # quotes stripped
    priority: int | None
    kind: str            # "" or "audit setup"
    project: str         # the Project: field (audit setups)

def parse_proposal(name: str, text: str, app: str | None = None) -> Proposal    # F009, A021
def proposal_path(ctx, stem: str, app: str | None = None) -> Path
def load_proposals(ctx) -> list[Proposal]       # ideas\proposals\*.md then each app's, sorted; "_*" skipped
def find_proposal(ctx, stem: str) -> Proposal | None
def audit_units(text: str) -> list[str]         # A021: backticked bullets of "## Audit units"
def split_head(text: str) -> tuple[str, dict, str]    # F016
def set_field(text: str, name: str, value: str) -> str  # F017
def section_bounds(text: str, heading: str) -> tuple[int, int] | None
def append_to_section(text: str, heading: str, block: str) -> str
def note_block(note: str, day: str, verb: str) -> str
def decide(text: str, action: str, note: str, day: str) -> str   # the decision note
def set_priority(text: str, priority: int | None) -> str
def is_test(p) -> bool ; def teaches_nothing(p) -> bool          # I004
def detect_decisions(proposals, seen: dict, now: float) -> tuple[dict, list[dict]]   # I008
def load_seen(ctx) -> dict ; def save_seen(ctx, seen) -> None           # state\proposals.json
def load_decisions(ctx) -> list[dict] ; def add_decisions(ctx, new) -> None ; def mark_learned(ctx, names) -> None
def learned_path(ctx) -> Path ; def ensure_learned(ctx) -> None         # writes LEARNED_HEADER if missing
def edit_proposal(ctx, stem: str, change: Callable[[str], str]) -> None  # read_doc, change, write_doc, under the lock
```

- `parse_proposal`, `split_head`, `set_field`, `section_bounds`, `append_to_section`, `note_block`,
  `audit_units`, `detect_decisions`, `is_test`, `teaches_nothing`: v1's code, copied as it is (it is
  already the best answer and v1's tests pin it), with one BOM fix: a UTF-8 BOM (`\ufeff`) before `# `
  must still match the title in `parse_proposal`, `split_head` and `set_field`, so inserting a missing
  field puts it under the title and never before `\ufeff`. Say what was copied in the report.
- **`decide`** is v1's `decide_proposal` without the priority (D12: priority moves to ↑ ↓ arrows, so
  `set_priority` is its own function: accepts an `int` — not `bool` — in `1..99`, else `IdeaError`;
  `None` removes the `Priority:` line, or leaves the text unchanged if absent). Actions as v1's
  `ACTIONS` (APPROVED, REJECTED, REVISE, PROPOSED); REVISE needs a note; a note over 8,000 characters
  is refused; a note can never fake a field or a heading (v1's `note_block` indents later lines).
  Refusals raise `IdeaError`.
- **Byte for byte and safe paths.** `proposal_path(ctx, stem, app=None)` checks `stem` (and `app`, if
  given) as single path segments (no `/`, `\`, `..` or reserved names) through `files.safe`.
  `edit_proposal` finds the proposal (raising `IdeaError` if missing), keeps the file's line endings
  and BOM, and writes nothing when the text is unchanged. `set_field` with the value a field already
  has returns the text unchanged.
- **Decisions (I008, I004)** stay in `state\proposals.json` (seen) and `state\decisions.json`, keyed
  by file name as v1 (unique by step 04's rule). Only the main pass writes them, under the pass lock
  (step 11), so they take no `ctx.lock`. `mark_learned(names)` sets `learned: true` on the pending
  decisions of those proposals.
- **`learned.md`:** `ensure_learned` writes v1's `LEARNED_HEADER` when the file is missing (v1 did it
  at the start of each pass). Runs append to it themselves; storage only creates it.

### Tests of step 05

- F009, A021: v1's `test_proposal_fields` and `test_parse_setup_proposal`; `app` is set from the
  folder by `load_proposals` (a proposal in `projects\a\proposals\` has `app == "a"`).
- F016, F017: v1's `test_split_head` and `test_set_field_adds_a_missing_line_under_the_title`.
- I008, I004: v1's DecisionTests (first sight is no decision; a user change is recorded once; Claude's
  PROPOSED after a revise isn't one), plus `test_setup_proposals_are_not_lab_work_or_decisions`'s
  decision half and an `Origin: test` proposal.
- Round trip: for each fixture shape (idea proposal, app proposal, audit setup, a proposal with the
  "(For the user: …)" hint, CRLF, BOM), reading and writing back with no change gives the same bytes,
  and `decide` + `set_priority` change only the Status, Priority and Your notes lines (`difflib`).
- `decide`: v1's EditTests cases (refusals, reject without note changes one line, notes can't fake
  fields or headings).

**Done when** (PLAN): every v1 proposal shape in the fixtures reads and writes back byte for byte;
all tests pass.

## Step 06: Apps (about 6%)

Pins: **F002**. Module: `v2\thinkerer\store\apps.py` (about 550 lines). Read: SPEC 3.3; v1
`runner\rules.py` (`toml_value`, `set_project_value`), `runner\intake.py` (`NAME_RE`, `RESERVED`,
`default_name`, the name and toml checks of `take_in_folder`), `runner\webui.py` (`register_app`'s
toml block), `runner\config.py` (`load_projects`), and `test_rules:
SuggestionApplyTests.test_set_project_value_keeps_the_rest_of_the_file`, `test_intake` (the name cases).

```python
KINDS = ("built_here", "your_folder", "itself")
NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")    # v1's intake rule
@dataclass(frozen=True)
class App:
    name: str; title: str; kind: str; folder: str | None; picture: str | None
    created: float | None; from_: tuple[str, ...]       # "from" in app.json
    privacy: str                                        # projects.toml's, "normal" when absent
    registered: bool                                    # has a [projects.<name>] section
    approving: dict | None                              # SPEC 3.3's half-done approval marker

def read_projects(ctx_or_path) -> dict          # the [projects] table; {} if missing or broken
def projects_problem(ctx) -> str | None         # why projects.toml can't be read, for Needs you later
def valid_name(name: str) -> bool               # NAME_RE, not a reserved device name
def taken_names(ctx) -> dict[str, str]          # lower -> name, from projects\*\ folders and projects.toml
def name_from_title(title: str, ctx) -> str     # SPEC 3.3 step 1
def app_dir(ctx, name) -> Path
def load_app(ctx, name) -> App | None
def save_app(ctx, data: dict) -> None           # app.json, checked, under ctx.lock("app-<name>")
def apps(ctx, *, sync: bool = True) -> list[App]        # every app, sorted by name
def set_project_value(ctx, name, key, value) -> None    # F002, v1's code
def add_project(ctx, name, fields: dict, comment: str) -> None
def set_folder(ctx, name, folder: str) -> None  # projects.toml path, then app.json folder
class AppError(Exception)
```

- **`app.json`** as SPEC 3.3, plus `approving` while an approval is half done and `attachments_from`
  after a migration (SPEC 9.2). `save_app` refuses an invalid name or kind and writes with
  `write_json`. A missing or broken `app.json` makes `load_app` return None.
- **`projects.toml` is the authority** for `path`, privacy and rules (SPEC 3.3), and `store.apps` is
  the only module that writes it. `apps()` lists every `projects\<name>\app.json` and every
  `[projects.<name>]`: an app in both takes `folder` from the toml `path` (and when `sync=True` and
  they differ, updates only `"folder"` in the existing `app.json` dict under `ctx.lock("app-<name>")`
  so hand edits win while extra fields like `attachments_from` and `approving` are kept; read-only
  callers like `--dry-run`, `shadow` and `facts` pass `sync=False`); a toml entry with no `app.json` is
  listed as `your_folder` with its name as title (the migration writes every `app.json`; this only
  covers a hand-added project); a folder under `projects\` with neither `app.json` nor a toml entry
  isn't an app.
- **Names** (SPEC 3.3, v1's Take in): `valid_name` is `NAME_RE` and no reserved device name
  (`CON`, `PRN`, `AUX`, `NUL`, `COM0`–`COM9`, `LPT0`–`LPT9`, case ignored, as v1's `RESERVED`).
  Unique without case against `taken_names` (which checks `projects\*\`, `projects.toml`, and
  `copies\*\` as v1's `intake.py` did). `name_from_title` calls `slugify(title, default="app")` (so
  empty/punctuation titles fall back to `"app"`, never `"idea"`), appends `-app` to a reserved name,
  and `-2`, `-3`... until free.
- **`set_project_value` (F002):** v1's function: one key of `[projects.<name>]` set, every other line,
  comment and line ending kept, a multi-line array replaced whole, the result read back with
  `tomllib` (stripping a leading UTF-8 BOM only for `tomllib.loads`, keeping the BOM in the written
  bytes; `read_projects` and `projects_problem` handle a BOM the same way) before it replaces the file;
  it raises `AppError` and writes nothing when `projects.toml` is missing or the read-back differs. It
  writes with `files.write_bytes` (atomic) under `ctx.lock("projects-toml")`, and refreshes
  `ctx.projects` afterwards.
- **`add_project`** holds `ctx.lock("projects-toml")`, appends `# <comment>` (sanitized to one line, no
  `\r`/`\n` TOML injection) and a `[projects.<name>]` section (keys validated against `[A-Za-z0-9_-]+`,
  values through `toml_value`; v1 wrote `path` in single quotes, v2 writes every string with
  `toml_value`'s JSON quoting, which TOML reads the same and which can hold `'`), with a blank line
  before it, keeping the file's line endings and BOM, reads it back, writes atomically and refreshes
  `ctx.projects`; refuses a taken or invalid name, a `path` holding `\r`, `\n` or `\x00`, and a path
  already registered (compared by whole resolved path parts, case ignored on Windows, as finding 15
  asks). `set_folder` checks `folder` the same way (against other projects), updates `projects.toml`,
  and then updates `"folder"` in `app.json` if it exists (preserving extra keys). `add_project` is the
  one place a section is added (Add a folder, step 60; Put it in a new folder, step 56).
- `Context.load` uses `read_projects`; `context._read_projects` goes.

### Tests of step 06

- F002: v1's `test_set_project_value_keeps_the_rest_of_the_file` cases (a comment kept, a missing key
  added after the last key, a multi-line array replaced whole, CRLF kept, an unknown project refused,
  a value that doesn't read back refuses and leaves the file byte for byte).
- `add_project`: appends one section and nothing else changes (`difflib`: only added lines); a path
  with `'` reads back; a taken name in another case is refused; a sibling path `C:\x\app-old` is not
  "already registered" when `C:\x\app` is (finding 15).
- Names: v1's intake cases (`..`, `.`, `con`, case clashes, 64 characters); `name_from_title`
  fallbacks.
- `apps()`: toml wins over a stale `app.json` folder and corrects it; a toml-only project is listed;
  a stray folder isn't; a broken toml gives `{}` and a problem line.

**Done when** (PLAN): a toml edit changes one line only; names follow v1's Take in rules; all tests
pass.

## Step 07: Attachments (about 5%)

Pins: **T001–T011, T014, T019, X039**. Module: `v2\thinkerer\store\attachments.py` (about 400 lines).
Read: v1 `runner\attachments.py` (all of it) and `runner\tests\test_attachments.py`, and
`webui.attach_action` for how a path is cleaned (T019).

v1's module is already the right shape: keep its constants (`MAX_UPLOAD`, `MAX_FILE`,
`FOLDER_MAX_FILES`, `FOLDER_MAX_BYTES`, `FOLDER_FILE_LIMIT`, `IMAGES`, `SKIP_DIRS`, `SKIP_SUFFIXES`,
`SECRET_RE`), its error codes (`attach_none`, `attach_big`, `attach_path`, `attach_project`,
`attach_scheduler`, `attach_broad`, `attach_secret`, `attach_empty`, `attach_limits`), `index.json`
and `NOTES.md` byte for byte, and its functions `load`, `save`, `notes_text`, `safe_name`,
`add_files`, `check_source`, `copy_source`, `remove`, `set_note`, `merge`, `prompt_note`. Change only:

- **Where:** `folder(ctx, *, idea=None, app=None, work=None) -> Path`:
  `ideas\attachments\<idea key or proposal stem>\`, `projects\<app>\attachments\`,
  `projects\<app>\work\<work>\attachments\` (exactly one of `idea` or `app` given; `work` only with
  `app`; every name checked as a single path segment through `files.safe`). `idea_key` comes from
  `store.ideas`.
- **Writes through `store.files`, with `ctx` for locking:** uploads with `write_bytes`, `index.json`
  with `write_json`, `NOTES.md` with `write_text`; `shutil.copy2`/`copytree`/`move`/`rmtree` for whole
  files and folders. The writing operations (`add_files`, `copy_source`, `remove`, `set_note`, `merge`)
  take `ctx` as their first argument so each holds `ctx.lock("attachments-<hash>")` for its folder
  (derived from its `ctx.data`-relative path; `save` stays the unlocked helper called inside the lock).
  `merge(ctx, src, dest, ...)` is a no-op when `src.resolve() == dest.resolve()`, and otherwise takes
  both locks in sorted key order so opposite merges can never deadlock.
- **Names and links:** every name is also checked with `files.safe(folder, name)` before use, so
  `remove`, `set_note` and `merge` refuse a traversal name (T009) and nothing is written outside the
  folder; `safe_name` additionally checks the first dot-part (`base.split(".")[0].rstrip(" ").upper()`,
  covering `CON`–`LPT9` including `COM0`/`LPT0`) and appends `_` to it (`con.txt` → `con_.txt`,
  `con.tar.gz` → `con_.tar.gz`), so every result passes `files.safe`. In `copy_source`'s folder walk,
  skip symlinked and junctioned subdirectories (`is_symlink() or is_junction()`) and any filename
  `files.safe` refuses, so an NTFS junction inside a copied folder can never leak outside files.
- **What can't be copied (X039):** `check_source(src, refused)` as v1, where the caller's `refused`
  list is built by `refused_sources(ctx)`: every registered project's folder (`(name, path)` from
  `store.apps.read_projects`), plus `ctx.code`, `ctx.data`, and (when `ctx.code.parent` is the
  repository holding `v2\`, i.e. holds `.git` or `runner\idle_runner.py`) `ctx.code.parent`, all
  tagged `"_claude"` so `check_source` refuses them as `attach_scheduler` like v1's `_claude` (SPEC
  4.2, 13; tests with `code = tmp / "v2"` don't accidentally refuse all of `tmp`).
- **`clean_path(text) -> Path`** (T019): strips surrounding blanks and one pair of matching `"` or `'`
  quotes, expands `~`, and refuses an empty or non-absolute path with `AttachError("attach_path")`, as
  v1's attach action did; the web action (step 70) uses it.
- **`merge(ctx, src, dest, move, only=None)`** (T010, T014) is v1's, with case-insensitive clash
  detection (`e["name"].lower() in {t.lower() for t in taken}` so Windows never overwrites `Shot.png`
  with `shot.png`) and `files.safe` on every entry name: the approval (step 36) copies an idea's
  attachments with `move=False` and removes the originals only at its last step (SPEC 3.3).

### Tests of step 07

v1's `test_attachments.py` cases, each named by its T or X line as FEATURES.md gives them (T001–T011,
X039), rebuilt on `folder(ctx, ...)`; plus:
- T014: `merge(..., move=False)` copies files, folders and both notes lists, and the originals stay.
- T019: a quoted path (`"C:\...\folder"`, `'...'`) is copied, skipping `node_modules`.
- X039: the code repository, the data root and a folder inside each are refused as
  `attach_scheduler`; a registered project's folder, a file in it and a folder holding it as
  `attach_project`; nothing is saved for any refusal.
- `con.txt` is saved as `con_.txt`; `remove(folder, "..\\x")` returns False and deletes nothing.

**Done when** (PLAN): v1's attachment tests' cases pass; all tests pass.

## Step 08: Work items (about 6%)

Pins: **B046, F010, F011, F015, N007**. B037 and B048 are dropped with the user's yes (D6): not built,
no `needs_outline` or `needs_groups`. Module: `v2\thinkerer\store\work.py` (first part; about 400
lines after this step). Read: v1 `runner\tasks.py` (`Step`, `Progress`, `STEP_RE`, `COST_RE`,
`parse_progress`, `LOOK_STEP_RE`, `is_look_step`), `runner\lab.py` (`load_item`, `save_item`,
`load_items`, `append_note`, `tick_finished_step`, `DONE_RE`, `step_title`, `workdir`), `runner\webui.py`
(`answer_question`), and `test_lab: ProgressTests, LabTests.test_append_note_and_load_items,
BriefGroupTests.test_a_step_marked_done_but_left_unticked_is_ticked`, `test_webui:
EditTests.test_answer_question`.

```python
REQUESTS = "requests"                       # projects\<app>\work\requests\ (SPEC 3.2)
@dataclass
class Step:  n: int; done: bool; text: str; cost: float | None
@dataclass
class Progress:  state: str; steps: list[Step]; question: str = ""

def work_dir(ctx, app: str, work: str) -> Path          # projects\<app>\work\<work>\, single-segment names
def workdir(work_dir: Path, item: dict) -> Path         # work_dir / ("repo" if kind == "repo" else "app")
def load_item(work_dir: Path) -> dict | None            # work_dir\item.json; None if missing or not a dict
def save_item(work_dir: Path, item: dict) -> None       # writes work_dir\item.json
def update_item(ctx, app, work, changes: dict) -> dict  # under ctx.lock("work-<app>-<work>"); FileNotFoundError if missing
def parse_progress(text: str) -> Progress               # F010, F011, N007: v1's (CRLF and BOM safe)
def is_look_step(text: str) -> bool
def step_title(text: str, width: int = 90) -> str       # F015: v1's exactly
def append_note(progress_path: Path, line: str) -> None # v1's, keeping line endings
def tick_finished_step(work_dir: Path, step: int, since: float) -> bool   # v1's, with files.fresh
def answer_question(text: str, answer: str, day: str) -> str              # v1's (from webui; raises WorkError)
def set_state(text: str, state: str) -> str             # set_field("State", ...)
class WorkError(Exception)                              # refusals of answer_question

@dataclass
class Work:
    app: str; id: str; dir: Path; item: dict
    progress: Progress | None       # None until PLAN's run wrote PROGRESS.md
    interrupted: str                # B046
    last_player: str; last_at: float
def load_work(ctx, app, work) -> Work | None
def all_work(ctx) -> list[Work]     # every app's work\*\ with item.json (not requests), sorted by (app, id)
```

- **`item.json`** keeps v1's fields (SPEC 3.4) plus `id` and `app`; `base_session` is gone after the
  migration and nothing in v2 writes it. `load_item` tolerates any extra field and never raises.
- **`interrupted` (B046):** the last run's `stop` when `last_run` exists, isn't ok, and its stop doesn't
  start with `finished`; else `""`. `last_player` is `last_run.player` or `"claude"`, `last_at` its
  `at` or 0.
- **Line endings:** `append_note` and `tick_finished_step` use `read_doc`/`write_doc` (v1 used
  `read_text`, which lost CRLF). `tick_finished_step` uses `files.fresh(report, since)` for "written
  during the run".
- **The requests copy** (`work\requests\`, `item.json` `"requests": true`) is never in `all_work`, as
  v1's `load_items` skipped it (P003 in step 57).
- `load_work` builds only what storage knows. Flow states (guide, design, change, form, final check,
  checks due) are added by the flows (steps 20, 42–47); `Work` carries no field for them.

### Tests of step 08

- F010, F011, N007: v1's ProgressTests (`test_parse`, `test_tolerates_a_date_before_the_number`,
  `test_blocked_question`), plus a CRLF PROGRESS.md parsing the same.
- F015: v1's `step_title` case from `test_brief_context_is_only_what_the_brief_needs`, and a long title
  cut with "…".
- B046: v1's `test_append_note_and_load_items` half on loading: an item whose last run was cut short
  is interrupted with its stop; a finished or ok one isn't; the requests copy isn't listed.
- `append_note` keeps CRLF and adds the section when missing; `tick_finished_step` ticks only with a
  fresh report and the done mark, never twice; `answer_question` as v1's EditTests case.
- `work_dir` refuses `..` and reserved names (through `files.safe`).

**Done when** (PLAN): v1's PROGRESS fixtures (dates before numbers, BLOCKED) parse the same; all
tests pass.

## Step 09: Plans and briefs (about 5%)

Pins: **F012, F014**. Module: `store\work.py` (second part; about 750 lines in all), and
`files.rename`. Read: v1 `runner\tasks.py` (`GROUP_RE`, `parse_groups`, `EFFORT_RE`,
`group_effort`, `brief_first`, `brief_cost`), `runner\lab.py` (`BRIEF_RE`, `brief_path`, `draft_path`,
`settle_brief`, `briefs_written`, `steps_of_brief`, `md_sections`), `runner\calls.py` (`section`,
`parse`, `of_item`, `Call`), and `test_lab: BriefGroupTests.test_parse_groups,
PlanExecuteTests.test_briefs_on_disk_are_found, BriefGroupTests.test_settle_brief`,
`test_calls.py` (the parse cases).

```python
def parse_groups(plan_text: str) -> tuple[tuple[int, int], ...] | None   # F014: v1's exactly
def group_effort(plan_text: str, step: int) -> str | None                # v1's
def group_of(groups, n: int) -> tuple[int, int]                          # v1's Item.group_of
def brief_cost(costs: dict, size: int) -> float                          # v1's tasks.brief_cost
def brief_path(work_dir: Path, first: int, last: int | None = None) -> Path   # F012
def draft_path(brief: Path) -> Path                                      # F012
def brief_first(name: str) -> int
def briefs_written(work_dir: Path) -> dict[int, str]
def steps_of_brief(work_dir: Path, brief: str) -> list[int]
def settle_brief(brief: Path, draft: Path, ok: bool, written: bool) -> None   # v1's, via files.rename
def report_path(work_dir: Path, step: int) -> Path                       # steps\NN-report.md
def md_sections(text: str) -> list[tuple[str, str]]
def calls(report: str, step: int = 0) -> list[Call]                      # "## Calls I made", v1's parse
def calls_of(work_dir: Path) -> list[Call]                               # every step report's, by step
```

In `store\files.py`: `rename(src, dst) -> None`: `os.replace` with the same Windows retry as
`write_bytes` (5 tries, 50 ms apart); the parent of `dst` must exist. It is the only new function of
`files.py` in this step, and `settle_brief` uses it.

- Everything here is v1's code, copied (the ranges, efforts, names and the calls parse are already
  right and pinned by v1's tests). `calls` keeps v1's `MAX_CALLS = 12` and its "None" handling.
  "Reverse this" and `.map\reversed.json` are not storage: they come with D7 in step 45.
- `parse_groups` returns None for a missing `## Brief groups` section and `()` for an empty one, as
  v1. Since B048 is dropped (D6), v2 never runs a "group" phase: the migration (SPEC 5.4) relies on
  every live plan having the section; step 44 decides what a plan without one does (each step its own
  brief).

### Tests of step 09

- F014: v1's `test_parse_groups` (all line shapes: "- Steps 02–04", "- **Step 05**", "* steps 6-7",
  "Steps 07 to 08", overlapping and backwards ranges dropped, lines outside the section ignored, empty
  vs missing section, an "(effort: …)" note) and `group_effort`'s case.
- F012: v1's `test_briefs_on_disk_are_found` (names, groups, empty files, drafts and reports don't
  count, no `steps\` folder) and `draft_path`.
- `settle_brief`: v1's `test_settle_brief`; `rename` retries on a patched `os.replace` that fails twice.
- `calls`: v1's `test_calls.py` parse cases (headings `##`–`####`, "None" forms, lines that go on,
  "instead of" split, at most 12).

**Done when** (PLAN): group lines with ranges and efforts parse as v1's; all tests pass.

## Step 10: Timelines and runs (about 6%)

Pins: **E17, E20, E21, K001, K017, K019, S024, V007, V008, V009**. B030 is dropped with the user's
yes (D6): no "draw the map" run for old plans. Modules: `v2\thinkerer\store\timeline.py` (about 200
lines), `v2\thinkerer\store\runs.py` (about 450 lines), and `files.append_line`. Read: SPEC 3.5, 5.4,
5.6 (the locks) and 6; v1 `runner\idle_runner.py` (`task_key`, `cost_key`, `crash_record`,
`recover_lost_run`'s record, the record built in `run_execute`), `runner\claude_run.py` (`RunResult.stop`,
`RUNAWAY`, `is_runaway`, `UNREACHED`, `DISCONNECTED`), `runner\gemini_run.py` (`UNREACHED`,
`DISCONNECTED`, `FAILED`, `QUOTA_WORDS`, `is_failure`), `runner\conversation.py` (`in_order`,
`discussion`), and `test_phase4: TaskKeyTests, CalibrationAndLogsTests.test_cost_keys`,
`test_conversation: OrderTests`.

### `files.append_line(path, line: str) -> None`

Creates the parent folders, rejects any `line` containing `\n` or `\r` (`ValueError`), opens the file
in `"a+b"` mode (binary read+append, so it can inspect the last byte), seeks to end, and if the file
is non-empty seeks to `-1` to check whether the last byte is `\n` (a line torn by a crash); if not,
it seeks to end and writes `\n` first, so the torn line stays on its own and is skipped when read,
followed by `line` encoded as UTF-8 plus `\n`. Then flush and `os.fsync`. Callers hold their own lock.

### `store\timeline.py` (E17, V007–V009)

```python
WHO = ("you", "claude", "gemini", "app")
KINDS = ("message", "reply", "proposal", "decision", "plan", "check", "guide", "looks", "pick", "design",
         "step", "question", "answer", "change", "request", "result", "report", "handover", "note")
def path(ctx, *, app: str | None = None, idea: str | None = None) -> Path
    # projects\<app>\timeline.jsonl, or ideas\timelines\<idea key>.jsonl (exactly one, single-segment safe)
def append(ctx, entry: dict, *, app=None, idea=None, at: float | None = None) -> int   # returns seq
def read(ctx, *, app=None, idea=None) -> list[dict]                # file order
def remove(ctx, seqs: set[int], *, app=None, idea=None, with_replies: bool = True) -> list[int]
```

- **`append`** holds `ctx.lock("timeline-app-<name>")` or `("timeline-idea-<key>")`, copies `entry`
  without mutating the caller's dict, sets `seq` (the largest valid `seq` in the file — including
  removed-entry markers below — + 1, starting at 1; never reused) and `at` (`ctx.clock()` when the `at`
  parameter is None; `migrate\seed.py` in step 86 passes historical timestamps via `at`), and writes one
  compact JSON line (`ensure_ascii=False`, `separators=(",", ":")`) with `files.append_line`. It
  refuses (`ValueError`) an entry without a known `who` and `kind`, one that sets `seq` or `at` inside
  `entry` itself, one that isn't JSON, and a `ref` (must be a `str`) or `files` (must be a `list[str]`)
  entry that isn't a relative path `files.safe` accepts against the owner's folder (`projects\<app>\`
  for an app, `ideas\` for an idea; it need not exist): pages turn them into links.
- **`read`** returns the valid non-removed lines in file order. A line that isn't a JSON object with a
  positive `int` (not `bool`) `seq` (a torn line), or that carries `"removed": true`, is skipped. It
  never sorts by `at` or by file dates (the v1 bug this settles: V007).
- **`remove`** (for Take it back, step 13) rewrites the file under the same lock without the entries
  whose `seq` is given and, with `with_replies`, any entries whose `in_reply_to` points (directly or
  transitively) to a removed `seq`; every surviving entry keeps its line byte for byte (it filters
  lines, never re-encodes them). If the highest `seq` in the file was among those removed, it appends
  one tombstone line `{"seq":<max_seq>,"removed":true}` so a later `append` never reuses a removed
  `seq` (even when the last entry — or every entry — was removed). It returns the seqs removed, and
  writes with `files.write_text`.
- **V008, V009 change (§4.10):** v1 read a change's discussion from `CHANGE.md` sections and placed
  undated answers after their wish. v2 never does: each message and reply is its own entry with its
  exact `at`, a reply carries `in_reply_to`, and the file order is the order. Only the migration's
  seed (step 86) still reads `CHANGE.md` that way, once.

### `store\runs.py` (E20, E21, K001, K017, K019, S024)

```python
LOST = "killed: the run stopped unexpectedly (the PC shut down or lost power, or the runner crashed)"
RUNAWAY = "killed: runaway:"
UNREACHED = ("error: the run never reached Claude", "error: the run never reached Gemini")
DISCONNECTED = ("error: the connection to Claude was lost", "error: the connection to Gemini was lost")
AGY_FAILED = (...)                  # gemini_run.FAILED, word for word
QUOTA_WORDS = re.compile(r"quota|exhaust|429|rate.?limit", re.I)
EXTRA_COST_KEYS = ("base", "warm", "probe")
COST_KEYS: frozenset[str]           # config.default.toml's [costs] keys but brief_per_extra_step, plus the extras

@dataclass(frozen=True)
class RunRecord:
    id: str                 # YYYYMMDD-HHMMSS-<kind> (v1's run id)
    kind: str               # a TASK_KINDS name, "reply", "probe", "warm" or "base"
    title: str
    target: str             # what --target names: proposal stem, idea line, app or work
    app: str | None; work: str | None; phase: str | None
    cost_key: str           # E20
    lane: str               # "main" or "reply"
    ok: bool; note: str; stop: str
    started: float; ended: float
    usage_before: float | None = None; usage_after: float | None = None; cost_usd: float | None = None
    model: str | None = None; effort: str | None = None; player: str = "claude"
    log: str | None = None
    extra: dict = field(default_factory=dict)   # v1's other fields: sandbox_enabled, denials, ubuntu,
                                                # rules, commands, exit_code, reply, base, state, stderr, forms, emulator
    def to_json(self) -> dict                   # flat, as v1's records, with the new fields

def record(**fields) -> RunRecord               # the only place a record is made (SPEC 5.4)
def crash_record(*, kind, title, target, app, work, phase, cost_key, lane, error, trace_path, now) -> RunRecord
def lost_record(current: dict, ended: float) -> RunRecord
def append(ctx, *records: RunRecord) -> None    # runs.json, under ctx.lock("runs")
def load(ctx) -> list[dict]
def cost_key(r: dict) -> str                    # the stored cost_key; legacy_cost_key for a v1 record
def legacy_cost_key(r: dict) -> str             # v1's cost_key, word for word (for the migration, step 86)
def tries_key(kind, *, line=None, proposal=None, work=None, phase=None, step=0, app=None, key=None) -> str
def try_verdict(ok: bool, stop: str, *, crashed: bool = False, did_not_start: bool = False) -> str
def attempts(ctx) -> dict
def note_try(ctx, key: str, verdict: str) -> int   # under ctx.lock("attempts"); ValueError on bad verdict
def set_tries(ctx, key: str, n: int) -> None
def exhausted(ctx, key: str, max_attempts: int) -> bool
def current_path(ctx, lane: str) -> Path        # state\current_run.json or state\current_reply.json
def write_current(ctx, lane: str, data: dict) -> None
def read_current(ctx, lane: str) -> dict | None
def clear_current(ctx, lane: str, run_id: str) -> None   # only if it still names run_id
```

- **One record, made in one place (E20, K019 change):** `record()` checks every field and raises
  `ValueError` for: an id not shaped `\d{8}-\d{6}-[a-z_]+(-crash)?`; a `lane` other than `main` or
  `reply`; a `stop` that doesn't start with `finished`, `wrap-up: `, `killed: ` or `error: `; a
  `cost_key` not in `COST_KEYS`; or `extra` containing a core `RunRecord` field name. `COST_KEYS` is a
  constant of `runs.py`: the `[costs]` keys of `config.default.toml` other than `brief_per_extra_step`,
  plus `EXTRA_COST_KEYS` (`probe` is finding 17's zero-cost record); a test checks it against the file,
  so the two can't drift. The cost key comes from the task (its phase, step 20), never from the title:
  unstuck is `unstuck`, the final fix `final_fix`, and the final check `check` (call 6), where v1
  counted all three as `step`. `to_json` keeps v1's field names so `runs.json` stays one list of
  v1-shaped records with `target`, `app`, `work`, `phase`, `cost_key` and `lane` added (SPEC 3.5).
- **K001, K017:** a change answer on an app is `change`, a request run `step`, a looks run `looks`,
  `audit_propose` is `propose`; `cost_key(r)` returns the stored key and falls back to
  `legacy_cost_key` only for a record without one (v1's records, until the migration gives them
  theirs). `legacy_cost_key` is v1's `cost_key` with every title, the old ones included.
- **`runs.json`** is a JSON list, kept for good (costs and history). `append` reads, adds and writes
  under `ctx.lock("runs")` (two lanes write it: SPEC 5.6). A broken file is never overwritten: it is
  renamed to `runs.json.broken-<epoch>` with `files.rename` first and the new list starts empty, with a
  warning in `ctx.log`.
- **S024 (`tries_key`):** v1's attempts keys, unchanged so `attempts.json` migrates as it is:
  `propose:<line>`, `revise:<proposal file>`, `suggest:`, `execute:<work>:<phase>:<step>`,
  `project_change|requests|project_looks:<app>:<key>`, and `<kind>:<app>` for every other kind
  (`taste:`, `manual:<app>`, `audit:<app>`, `map:<app>`...). Work ids are unique across the data root
  (step 04), so `execute:` keys stay unique.
- **The one tries policy (E21, SPEC 5.4).** `try_verdict` returns `"clear"`, `"count"` or `"keep"`:

  | The run | Verdict |
  |---|---|
  | ok | clear (the key is removed) |
  | it crashed (`crashed=True`: an exception in v2's own code during the run) | count |
  | it finished (`finished…`) but its settle says the job isn't done | count |
  | a runaway (`killed: runaway:`) | count |
  | one of agy's own failures (`AGY_FAILED`, unless the stop has `QUOTA_WORDS`) | count |
  | anything else: `wrap-up: …`, every other `killed: …` (quota, the reset, wrap-up too long, PAUSE, the user, a test kill, `LOST`), every other `error: …` (never reached, connection lost, Claude's own errors) | keep |
  | it never started (`did_not_start=True`: a copy that didn't start, a skipped check, a run refused before it began) | keep |

  Precedence: `ok` (`"clear"`), then `did_not_start` (`"keep"`), then `crashed` (`"count"`), then the
  `stop` checks above. This is v1's rule for builds (`run_execute`), applied to every kind. Two v1
  behaviours change with it, as SPEC says: a proposal cut short by quota no longer counts, and map,
  manual and audit runs now also count runaways and agy's failures. `note_try` applies a verdict under
  `ctx.lock("attempts")` and returns the new count. `set_tries` is for the flows' own rules (S033 sets
  the maximum; the unstuck run sets a step's tries to `max - 1`). `exhausted` is
  `count >= max_attempts`: the queue stops planning that task and Needs you says so (steps 21, 31).
- **`current_run.json` and `current_reply.json`** (SPEC 3.5): v1's fields (`pid`, `run_id`, `kind`,
  `title`, `slug`, `phase`, `step`, `brief`, `log`, `started`, `model`) with `slug` renamed `work`,
  plus `app`, `target`, `cost_key` and `lane`. `current_path`/`write_current`/`read_current`/
  `clear_current` validate `lane in ("main", "reply")`: the main lane writes only `current_run.json`,
  the reply lane only `current_reply.json`. `lost_record` builds S030's record from a leftover file
  (the recovery itself is step 27's), falling back to `legacy_cost_key(current)` (or `"step"` if
  unknown), `"reply"`/`"main"` from `kind`, and a synthesized valid `id` if `run_id` is missing or
  malformed, so crash recovery never raises `ValueError`.

### Tests of step 10

- E17, V007: entries come back in file order, never by `at` (an entry appended later with an earlier
  clock still comes after); `seq` rises by one and is never reused after `remove`; a torn last line is
  skipped and the next append starts on a new line; two threads appending 50 entries each leave 100
  valid lines with distinct seqs.
- V008, V009: a wish and the reply to it (with `in_reply_to`) read back as two entries in order with
  their exact `at`; `remove({wish})` also removes its reply and keeps a later, unrelated entry byte for
  byte.
- `append` refuses an unknown `who` or `kind`, a preset `seq`, and `ref: "..\\x"`.
- E20, K019: `record()` refuses a missing or unknown `cost_key` and a bad stop or lane; an unstuck,
  final fix and final check record keep `unstuck`, `final_fix`, `check`; `to_json` has v1's fields plus
  the new ones.
- K001, K017: v1's `test_cost_keys` cases through `legacy_cost_key`, and `cost_key` preferring a stored
  key over the title.
- S024: v1's `TaskKeyTests.test_every_task_kind` through `tries_key`.
- E21: every row of the table above is a test (`try_verdict` with v1's real stop texts); `note_try`
  counts, keeps and clears; `exhausted` at `max_attempts`.
- `runs.json`: two threads appending keep every record; a broken file is set aside, not lost.
- `clear_current` leaves a file that names another run.

**Done when** (PLAN): records carry app, work, phase and cost_key; the tries table of SPEC 5.4 is a
test; all tests pass.

## Step 11: State (about 5%)

Pins: **Q056, Q057, Q059, Q061**. Module: `v2\thinkerer\store\state.py` (about 400 lines). Read: v1
`runner\idle_runner.py` (`LOCK`, `lock_holder`, `acquire_lock`, `note_task`, `record_check`,
`record_end`, `HOLDS_THE_TASK`, `keep_going_slugs`, `may_start_windows`, `remember_own_window`,
`decision_to_dict`, `decision_from_dict`, `held_by_you`, `task_targets`, and the `alerts` lines), and
`test_lab: PlanExecuteTests.test_checks_are_recorded_and_only_the_15_minute_ones_count_as_scheduled,
test_keep_going_file_drops_finished_and_unapproved_items, test_own_window_bookkeeping`.

```python
PASS_STALE = 3 * 3600
@contextmanager
def pass_lock(ctx)                       # files.lock(state\lock.json, stale_after=PASS_STALE, timeout=0)
def lock_holder(ctx) -> dict | None      # the live holder (pid alive, under 3 hours), as v1
def note_task(ctx, title: str, *, app=None, work=None) -> None   # adds task, task_started, app, work
def record_check(ctx, by: str | None, now: float) -> None         # Q056
def record_end(ctx, by: str | None, now: float) -> None           # Q057
def checks(ctx) -> dict
def save_decision(ctx, d: dict) -> None ; def last_decision(ctx) -> dict | None
def keep_going(ctx, approved: set[str], finished: set[str]) -> set[str]   # Q059
def want_keep_going(ctx, work: str, on: bool, now: float) -> None
def run_now(ctx) -> dict | None ; def set_run_now(ctx, until: float | None, now: float) -> None
def pin_run_now(ctx, reset: float) -> None ; def clear_run_now(ctx) -> None
def holds(ctx) -> dict ; def hold_reason(hold: dict, kind: str, targets) -> str | None
def meta(ctx) -> dict ; def remember_own_window(ctx, resets_at: float, now: float) -> None
def add_alert(ctx, text: str, now: float) -> None ; def alerts(ctx) -> list[str]
def settings(ctx_or_path) -> dict ; def update_settings(ctx, changes: dict) -> dict
def may_start_windows(settings: dict) -> bool                     # Q061
```

- **The pass lock** is step 02's `files.lock` on `state\lock.json` with v1's 3-hour rule, `timeout=0`
  (a second pass gives up at once, as v1) and `clock=ctx.clock`. `lock_holder` uses `ctx.clock()` and
  checks non-bool `pid`/`started` with the same `<= PASS_STALE` rule as `files.lock`. `note_task`
  rewrites `lock.json` only when it is this process's, keeping `pid`, `started` and the lock's `token`,
  so the release still matches.
- **`checks.json` (Q056, Q057):** v1's fields (`last`, `last_by`, `scheduled`, `busy_until`) and rules
  exactly: `by` None is the 15-minute task ("scheduled"); `busy_until` is written only for its own
  passes and `chain`; `ui`, `wake`, `message` and `manual` passes don't set it. Both `record_check`
  and `record_end` hold `ctx.lock("checks")` (the reply lane and main pass can write it concurrently).
- **`keep_going.json` (Q059):** `{work id: {"since": epoch}}`; both `keep_going` and `want_keep_going`
  hold `ctx.lock("keep-going")`. `keep_going` drops entries not in `approved` or in `finished`,
  rewrites the file only when something was dropped, and returns the rest. The caller passes the sets
  (storage knows no statuses).
- **`run_now.json`** (SPEC 3.5, 5.7): `{"until": reset epoch or null, "at": epoch}`. `set_run_now`,
  `pin_run_now` and `clear_run_now` all hold `ctx.lock("run-now")` (so `pin_run_now` can't race with
  Pause deleting the file). `pin_run_now` fills a null `until` only when the file exists and never
  changes a set one; `clear_run_now` deletes the file.
- **`hold.json`:** `{"<kind>:<target>": "why"}` with `*` wildcards, matched with `fnmatchcase` against
  `<kind>:<target>` for each target (or `<kind>:` when there is none), first match's reason, as v1's
  `held_by_you`. The queue (step 21) and Settings (E25, step 69) use it.
- **`meta.json`:** `own_windows` (resets within the last week, at most 50, as v1's
  `remember_own_window`) and `alerts` (v1 kept every alert forever; v2 prefixes local `YYYY-MM-DD HH:MM: `
  as v1 did and keeps the last 50 strings: call 7). Both writers hold `ctx.lock("meta")`.
- **`settings.json`:** `settings(ctx_or_path)` accepts a `Context` or a `Path` (like `apps.read_projects`,
  so `Context.load` can call it before `ctx` exists) and returns `{}` for a missing or broken file;
  `update_settings` merges `changes` key by key under `ctx.lock("settings")` (a `None` value removes
  the key, e.g. turning `right_now` off: Q091), writes atomically, and refreshes `ctx.settings`.
  Checking values is the caller's (`config.clamp`, step 15). `Context.load` now reads settings through
  `settings(data / "state" / "settings.json")`.
- `may_start_windows` (Q061): `bool(settings.get("start_windows"))`, off by default.

### Tests of step 11

- Q056, Q057: v1's `test_checks_are_recorded_and_only_the_15_minute_ones_count_as_scheduled`, with
  `message` added to the passes that don't hold the task.
- Q059: v1's `test_keep_going_file_drops_finished_and_unapproved_items`; an unchanged file isn't
  rewritten (its mtime stays).
- Q061: off without the setting, on with `start_windows: true`, off for a broken file.
- The pass lock: a dead PID's lock and a 3-hour-old one are taken over; a live one makes a second
  `pass_lock` fail at once; `note_task` keeps the token so release removes the file.
- `hold_reason`: v1's patterns (`execute:*`, `*:watch*`, `suggest:`), first match wins.
- `run_now`: null `until` pinned once; `clear_run_now`; `update_settings` from two threads keeps both
  keys.

**Done when** (PLAN): a stale lock (dead PID, 3 hours) is taken over; hold patterns match as v1's; all
tests pass.

## Step 12: Its own commits (about 4%)

Pins: **E34, Z34**. Module: `v2\thinkerer\store\history.py` (about 150 lines). Read: SPEC 3.6; v1
`runner\lab.py` (`GIT_CFG`, `git`, `commit`) and `CLAUDE.md`'s rule of 2026-12-10 for `ideas\` and
`projects\`.

```python
REPOS = ("ideas", "projects")
def commit(ctx, repo: str, message: str, paths: list[Path | str]) -> str | None
    # the new commit's hash, or None when nothing was committed (nothing changed, or a failure: logged)
def repo_of(ctx, path) -> str | None       # "ideas", "projects" or None, by whole path parts
```

- **What it runs:** under `ctx.lock("git-<repo>", timeout=30)`, in `<data>\<repo>\`:
  `git add -A -- <paths>` then, if `git diff --cached --quiet -- <paths>` says something is staged,
  `git commit -q -m <message> -- <paths>`. Every git call gets v1's neutral settings: `-c
  user.name=idea-thinkerer -c user.email=idea-thinkerer@localhost -c commit.gpgsign=false -c
  core.autocrlf=false -c core.hooksPath=<os.devnull>`, `GIT_TERMINAL_PROMPT=0`, stdin from
  `subprocess.DEVNULL`, no window (`CREATE_NO_WINDOW` on Windows), and a 60-second timeout. The
  arguments are a list, never a shell string.
- **Only the action's paths** (SPEC 3.6): `repo` must be in `REPOS` (else `ValueError`). Each path must
  be inside the repo by whole resolved path parts and not `.git` or inside `.git`; others are dropped
  with a warning. Paths git ignores (`git check-ignore`) are dropped too, since `git add` refuses an
  ignored path by name, and paths that neither exist on disk nor are tracked (`git ls-files`) are
  dropped too, since `git add -A -- <path>` exits 128 on a nonexistent untracked path. A deleted
  tracked path is committed as a deletion. Other changes in the repo stay uncommitted.
- **Never blocks, never rewrites:** any failure (git missing, not a repository, `index.lock` held by
  the user's own git, a timeout) is logged to `ctx.log` as a warning and returns None; `commit` never
  raises for it. The module never runs `push`, `--amend`, `rebase`, `reset`, `gc`, `prune` or any
  command that deletes a commit. The message is one line: control characters removed, cut to 200
  characters, falling back to `"Update"` if empty.
- The callers (each action in steps 36–70, each run's settle from step 27, the journal in step 13)
  call it after they have finished writing, so each commit is a whole state. The user's own app
  folders are never touched here (only "Update my folder", step 56, commits there).

### Tests of step 12

On a temporary `ideas\` that the test makes a git repository (skipped when git isn't there):
- E34, Z34: a fake action that writes two files and deletes one leaves exactly one new commit, named
  by its message, with exactly those three changes; another file changed outside the action stays
  uncommitted; a second call with nothing changed makes no commit.
- A git failure (an `index.lock` file present) returns None, logs, and leaves the files as written; a
  folder that isn't a repository returns None.
- An ignored path and a path outside the repo are dropped; the message with a newline becomes one line.
- The module's code names none of `push`, `amend`, `rebase`, `reset` (an ast scan of its non-docstring
  string constants).

**Done when** (PLAN): a fake action leaves exactly one commit named after it; a git failure doesn't
stop the action; all tests pass.

## Step 13: The action journal (about 7%)

Pins: **E33**. Module: `v2\thinkerer\store\journal.py` (about 300 lines). Read: SPEC 5.10 and 6, and
steps 10 and 12 of this brief.

```python
@dataclass
class Action:
    id: str; kind: str; label: str; at: float
    app: str | None; idea: str | None
    task: dict | None                     # {"kind", "target"}: the work it queued, if any
    paths: list[str]                      # data-relative, "/"-separated: what it may change
    before: dict[str, str | None]         # path -> sha256 of the file before, None if it didn't exist
    after: dict[str, str | None]
    created_dirs: list[str]
    timeline: list[dict]                  # [{"app" | "idea": name, "seq": n}]
    def appended(self, seq: int, *, app=None, idea=None) -> None

@contextmanager
def action(ctx, kind: str, label: str, paths: list, *, app=None, idea=None, task=None)  # yields Action
def actions(ctx) -> list[Action]          # newest first
def can_take_back(ctx, action_id: str) -> tuple[bool, str]     # (yes, or why not, in plain words)
def take_back(ctx, action_id: str) -> list[str]                # what was put back; JournalError if refused
def prune(ctx, now: float) -> int         # journals of actions whose work began, after 30 days
class JournalError(Exception)
```

- **Recording** (`action`): holds `ctx.lock("journal")` for the whole `with action(...):` block (strict
  lock hierarchy: `journal` → file locks → `git-*`, so concurrent actions and `take_back` never race
  and never deadlock). `files.lock` isn't re-entrant, so actions never nest: an action's body never
  opens another `action(...)` or calls `take_back` (a test shows a nested one raises `files.Locked`
  after its timeout instead of hanging), and a web action that meets `Locked` says the app is busy and
  to try again (step 70). It makes `state\actions\<id>\` (`id` = `YYYYMMDD-HHMMSS-<kind>-<4 hex>`), checks
  every declared path with `files.safe(ctx.data, rel)`, and copies what exists of each into `before\`
  (checking every walked file/folder with `files.safe` — never following symlinks or junctions — and
  **skipping timeline files** `projects\*\timeline.jsonl` and `ideas\timelines\*.jsonl`, which are
  tracked only through `act.timeline`) and records each file's hash. Then it yields. On a normal exit
  it records `after` hashes for every non-timeline file under the declared paths, lists every directory
  at or under the declared paths that didn't exist before (`created_dirs`), and writes `action.json`
  (`write_json`). If the body raises, the journal folder is deleted and the exception goes on: a failed
  action can't be taken back (its own flow finishes or reports it; approvals recover through SPEC 3.3's
  marker). Timelines are not in `paths`: the action reports each entry it appended with
  `act.appended(seq, ...)`. `actions(ctx)` sorts newest first by `(act.at, act.id)` and skips any
  unfinished folder without a valid `action.json`.
- **When it can be taken back** (`can_take_back`), validating `action_id` as a single safe segment
  (`files.safe(ctx.state / "actions", action_id)`, raising `JournalError` if invalid or missing in
  `take_back`, returning `(False, ...)` in `can_take_back`), in this order, each with its sentence:
  1. a run of the action's task (same `kind` and `target`) in `runs.json` that started at or after
     the action's `at`, in the `main` lane (`r.get("lane", "main") == "main"`): "Its work began at
     HH:MM; write what you want instead"; the same for a `current_run.json` naming that task with
     `started >= act.at`;
  2. a later action whose `paths` overlap this one's (equal, or one is an ancestor of the other by
     whole normalized path parts, case ignored on Windows): "A later change built on it";
  3. a live reply in flight for the same app or idea (`current_reply.json` with a live `pid` via
     `files.pid_alive`, matching `act.app == cur.get("app")` or `act.idea == cur.get("target")`): "A
     reply is being written; try again in a moment". A finished or crashed reply run does not block
     (SPEC 5.10).
  An action with no task can be taken back until a later action builds on it. There is no time limit.
- **Taking it back** (`take_back`), under `ctx.lock("journal")`:
  1. validate `action_id` and refuse if `can_take_back` says no;
  2. check every recorded path (`paths`, `before`, `after`, `created_dirs`) with `files.safe(ctx.data,
     rel)` (and every `before\` copy with `files.safe(before_dir, rel)` — a tampered `action.json` with
     `..` or a link is refused), check every file's current hash against `after`, and walk any declared
     folder (skipping timeline files) to refuse if any unexpected new file appeared under it since
     `after`; any difference refuses, naming the files, **before anything is touched**;
  3. put back every file from `before\` (`target.parent.mkdir(parents=True, exist_ok=True)` then
     `shutil.copy2`, keeping bytes) and delete every file that `after` has and `before` hasn't;
  4. remove the action's timeline entries with `store.timeline.remove(..., with_replies=True)`; if a
     folder in `created_dirs` holds a timeline file whose remaining `timeline.read(...)` is empty,
     unlink that timeline file too; then remove `created_dirs` that are now empty (deepest first);
  5. delete `state\actions\<id>\`, and commit what changed (all `act.paths` plus each touched timeline
     path) with `store.history.commit` in each repo it touched, message "Took back: <label>" (a forward
     commit, never a reset).
- **The asking mark** (SPEC 5.6: a reply that asks marks its change or request `waits_for: user`) is
  the reply entry itself in the timeline (`"outcome": "question"`), not a field in `CHANGE.md` or
  `requests.json`: because timeline files are excluded from `before`/`after` hashing even inside a
  declared app folder, removing the linked reply clears it, and no file the action hashed is changed by
  the reply (call 8). Step 32 builds the mark this way.
- **`prune`** holds `ctx.lock("journal")` and deletes the journal folders of actions whose work began
  more than 30 days before `now` (SPEC 5.10), plus any crash-orphaned action folder without
  `action.json` older than 1 hour. Actions whose work never began are kept.

### Tests of step 13

On a temporary data root with `ideas\` and `projects\` as git repositories (git tests skipped without
git):
- E33: a fake approval that changes `ideas\inbox.json`, deletes `ideas\proposals\x.md`, creates
  `projects\x\` with three files and appends two timeline entries is taken back: every file is byte
  for byte as before, `projects\x\` is gone, the two entries are gone, a later unrelated entry stays,
  the journal folder is gone, and both repositories have one new commit "Took back: …".
- Refused, with nothing touched: once a `main` run with the task's kind and target started after the
  action (the sentence names its time); while `current_run.json` names it; when a file was changed
  since (named in the refusal); when a later action overlaps; while a reply is in flight. A `reply`
  run that finished doesn't block.
- An action whose body raises leaves no journal folder; a tampered `action.json` with `..\\x` is
  refused; `prune` removes only begun actions older than 30 days.

**Done when** (PLAN): taking back a fake approval restores every file byte for byte; it is refused
once its run started or a file changed since; all tests pass.

## Calls made in this brief (for the checker)

1. **Proposal stems are unique across the whole data root** (`taken_stems`, step 04), not only
   within an app as SPEC 3.3 allows. So v1's attempts keys (`execute:<stem>:…`) and `proposals.json`
   keys stay unique without a new format, and the migration keeps them as they are.
2. **`parse_inbox` reads only `## Your ideas`** (I006, D2); Gemini's bullets live on the shelf (step
   37), and the migration moves the unproposed ones there.
3. **`inbox.json`'s `proposal` keeps v1's value**, the file name with `.md`, so the migration moves
   the file unchanged but for `app` (SPEC 9.2: "every key exactly as it was").
4. **All small locks live in `state\locks\`** through `ctx.lock(key)`, outside the two git
   repositories, so no lock file is committed or read by a run.
5. **`add_project` writes strings with JSON quoting** (`toml_value`), not v1's single quotes, so a
   path with `'` can be registered; TOML reads both the same.
6. **The final check's cost key is `check`** until it has a measured cost of its own; unstuck and the
   final fix keep theirs (E20). `probe`, `base` and `warm` are valid cost keys with no estimate.
7. **`meta.json` keeps the last 50 alerts** (v1 kept all, and nothing ever cleared them).
8. **The asking mark is the reply's timeline entry** (`outcome: question`), so Take it back can remove
   it with the reply, and the journal's "a file changed since" check isn't tripped by a reply.
9. **The tries policy keeps v1's build rule word for word** (count: finished but not done, a crash, a
   runaway, agy's own failures; keep: everything else) and applies it to every kind (E21).
   Claude's other `error:` stops (an API error, for example) still don't count, as in v1, so a
   transient outage can't use up a task's tries.
10. **A failed action leaves no journal**: Take it back is offered only for actions that finished
    writing.
11. **`runs.json` that can't be read is set aside**, never overwritten, since it is kept for good.

## Checked by Gemini 4 Neon (2026-12-18)
- Rules / Step 04 (`test_files.py`): Step 02's `OnlyFilesWrites` ast scan flagged `files.write_text`/`files.write_bytes` (03-report.md), which would fail Steps 06, 07 and 10; Step 04 now narrows the scan to allow calls on the `store.files` module itself while still catching `.write_text`/`.write_bytes` on paths.
- Step 04 (`Context.lock`, `store\ideas.py`): raised the lock key cap from 100 to 160 chars (a `work-<64-char-app>-<55-char-id>` key reaches 125) and validated keys with `files.safe` (blocking reserved names like `con`); added `checks` and `run-now` lock keys; added `default="idea"` to `slugify` for Step 06's `"app"` fallback; made `unique_slug` case-insensitive and `taken_stems` include `projects\*\work\*` folders; specified `link()` preserves `proposal`/`at` when updating only `app`; added `apps` and same-text handling to `edit_idea`; and tolerated a leading UTF-8 BOM in `parse_inbox`/`change_idea`.
- Step 05 (`store\ideas.py`): fixed BOM corruption in copied v1 `parse_proposal`/`split_head`/`set_field` (where `\ufeff# Title` broke `^# ` and inserted fields before the BOM); validated `stem`/`app` as single safe segments in `proposal_path`/`edit_proposal`; and specified `set_priority` bounds (`1..99`, non-bool `int`, else `IdeaError`).
- Step 06 (`store\apps.py`): stripped a leading UTF-8 BOM before `tomllib.loads` (Python's `tomllib` raises `TOMLDecodeError` on BOM) while keeping BOM on write; fixed `name_from_title` to pass `default="app"` to `slugify` (v1's `slugify` never returns `""`); added `copies\*\` to `taken_names` (matching v1 `intake.py`); preserved extra `app.json` keys (`attachments_from`, `approving`) when `apps()` syncs a hand-edited `folder` and added `sync: bool = True` for read-only callers; added locking, `ctx.projects` refresh, one-line `comment` sanitization, key validation and `\r`/`\x00` checks to `add_project`/`set_folder` and missing-file `AppError` to `set_project_value`.
- Step 07 (`store\attachments.py`): passed `ctx` to writing functions so they can take `ctx.lock("attachments-<hash>")`, with sorted two-lock acquisition and same-folder no-op in `merge`; validated `folder()` segments and `merge()` entries with `files.safe`; fixed `safe_name` for multi-dot reserved names (`con.tar.gz` → `con_.tar.gz`); skipped symlinked/junctioned subdirectories in `copy_source`; fixed case-insensitive clashes in `merge`; scoped `ctx.code.parent` refusal in `refused_sources` to real repo roots (tagged `"_claude"` for `attach_scheduler`) so tests with `code = tmp/"v2"` don't refuse `tmp`; and added `expanduser()` + absolute-path refusal to `clean_path`.
- Steps 08–09 (`store\work.py`): added missing `workdir`, `WorkError` and `brief_cost` to the API lists, clarified `work_dir` vs `progress_path` arguments, validated single-segment `app`/`work` names, added BOM normalization to `parse_progress`, sorted `all_work` by `(app, id)`, and specified `FileNotFoundError` in `update_item`.
- Step 10 (`files.append_line`, `store\timeline.py`, `store\runs.py`): changed `append_line` to `"a+b"` mode (binary `"ab"` cannot read the last byte); fixed the `seq`-reuse contradiction after `remove` removes the last entry by writing a `{"seq":<max>,"removed":true}` tombstone skipped by `read()` and expanding `with_replies` transitively; added optional `at` parameter to `timeline.append` so `migrate\seed.py` (step 86) can write historical timestamps; clarified `ideas\` as owner folder for idea `ref`/`files`; added `cost_key`/`lane` to `current_run.json`/`current_reply.json` with safe fallbacks in `lost_record` so crash recovery never raises `ValueError`; specified `try_verdict` precedence, removed unused `max_attempts` from `note_try`, and rejected core fields in `extra`.
- Step 11 (`store\state.py`): added `ctx.lock("checks")` to `record_check`/`record_end`, `ctx.lock("keep-going")` to both `keep_going` and `want_keep_going`, and `ctx.lock("run-now")` to `set_run_now`/`pin_run_now`/`clear_run_now` (preventing concurrent-lane and Pause races); accepted `ctx_or_path` in `settings()` so `Context.load` can call it before `ctx` exists, with `None` removing keys in `update_settings` (Q091); used `ctx.clock()` in `pass_lock`/`lock_holder`; and clarified `add_alert`'s timestamp prefix.
- Step 12 (`store\history.py`): validated `repo in REPOS`, dropped `.git` paths and nonexistent untracked paths before `git add -A -- <paths>` (preventing exit 128 on an untracked missing path), added `"Update"` fallback for an empty message, and scoped the forbidden-verb ast scan to non-docstring string constants.
- Step 13 (`store\journal.py`): held `ctx.lock("journal")` across the whole `action()` block and `prune()`; excluded timeline files from `before`/`after` hashing even inside declared app folders so replies never trip "file changed since" (preserving Call 8), ran `timeline.remove` before removing `created_dirs` (unlinking empty timelines in created dirs), and included touched timelines in `history.commit`; validated `action_id` and all walked/restored paths with `files.safe` (no symlinks/junctions) and refused unexpected extra files under declared folders; matched overlapping paths by whole normalized parts; checked `files.pid_alive` on `current_reply.json` and `started >= act.at` on `current_run.json`; and pruned crash-orphaned action folders without `action.json`.

## Reviewed by Claude (2026-12-18)
- Gemini's changes hold. Checked against Python: `tomllib.loads` refuses a leading BOM, and a file
  opened `"ab"` can't be read, so the BOM handling of step 06 and `append_line`'s `"a+b"` are needed.
  Checked against the code: step 02's scan flags `files.write_text` too (03-report.md), so step 04
  narrows it.
- Step 13 now holds `ctx.lock("journal")` across the whole action, and `files.lock` isn't re-entrant:
  it now says actions never nest (a nested one raises `Locked` after its timeout, with a test), and a
  web action that meets `Locked` says the app is busy.
