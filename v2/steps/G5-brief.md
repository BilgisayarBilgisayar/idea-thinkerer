# Brief for group G5: ideas and rules (steps 35–40 and 109–112)

**Being written (2026-12-26): the opening and step 35 are here; steps 109, 110, 36, 37, 111, 112, 38, 39 and 40, and all acceptance tests, are still to come.
No step starts before the whole brief is checked by Gemini (RECIPE 4.2e).**

Written for the builder of each step (Claude Sonnet; Opus on a retry) and for Gemini, who checks this brief and its acceptance tests before any
step starts. It follows **build recipe version 1.4** (`v2\RECIPE.md`), `v2\PLAN.md` G5 and `v2\SPEC.md` sections 3.3, 5.3, 5.4, 5.6, 5.10, 5.14, 7 and 13. Where this
brief and SPEC.md disagree, SPEC.md wins and the step's report says so; what the brief settles where SPEC leaves it open is in "Calls made in this
brief" at the end.

**What G5 makes:** the way from an idea line to an approved app, with the guesses, the pretend user and the questions on the way; the shelf and taste; what
v2 learns from notes and use; suggestions; and the rules every run follows. About 76% of a 5-hour window.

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

# flows\proposal.py
TOOLS = ("Read", "Glob", "Grep", "Write", "Edit")
ORIGIN = "Your ideas"

def apps_named(ctx: Context, text: str) -> list[str]           # registered apps named in `backticks`, any case (v1's projects_named)
def open_count(proposals: Sequence[ideas.Proposal]) -> int     # those with status PROPOSED
def next_idea(ctx: Context, cfg: Config, proposals: Sequence[ideas.Proposal]) -> str | None
def waits_for_answers(ctx: Context, key: str) -> bool          # step 109 fills it in; False until then

class Proposals:                        # FLOW = Proposals()
    name = "proposal"
    stages = {"proposal": ..., "app_proposal": ...}
    def things(self, ctx) / stage(self, ctx, thing) / tasks(self, ctx, cfg, now)

PROPOSE: phases.Phase                   # registered in phases.REGISTRY when the module is imported, once
```

1. **Which idea is next** (`next_idea`; I009, I010). The first line of `ideas.load_inbox` that isn't in `ideas.links`, has tries left (`runs.exhausted` with
   `runs.tries_key("propose", line=line)`), and doesn't wait for answers. None while `open_count` has reached `[runs] max_open_proposals`. An `inbox.json` that is there but
   can't be read means **no** proposal at all, since every idea would be written up again: `ideas.links` returns `{}` for it, so ask the file itself. The pass's problem line
   is `ideas.BROKEN_LINKS`.
2. **The task**: `Task("propose", line, [costs] propose, band=BANDS["propose"], target=<idea key>, phase="propose", data={"line": line, "file": <stem>.md})`, with the stem from
   `unique_slug(slugify(line), taken_stems(ctx))`. `privacy` is `"strict"` when any app it names is strict (`rules.strict_app`). At most one a pass.
3. **The run.** `role="proposal"`, `job=None`, `cost_key="propose"`. It works in `ideas\`. It may write the proposal's file and `learned.md`; at the wrap-up only the proposal.
   Denied, besides what the named apps' rules say: `Edit` on `inbox.md` and on `about-me.md`. `add_dirs` are the folders `reply_reads` gives for each named app. If that raises,
   the setup raises too, and the crash record names the app.
4. **The prompt** is `propose.md` with v1's values: the line, the origin, the path, the note on the named apps, the attachments' note (I002; none and no folder made when there are none:
   I003), the decisions to record, and `{{pictures}}` from `pictures.text()` (I005). In the note on a named app, v1's "at `<your folder>`" becomes the copy.
   The template's "Where it lives" says `lab\<slug>\app\` in v1; here it says "A new app, or `<app>`, worked on in its own copy and put in your folder when you say so".
5. **Settling.** It did its job when the file is there and its status is PROPOSED. The name was free when the task was made, so being there is enough. Then, in this order:
   `ideas.link(ctx, line, proposal=<file>)`; the idea's attachments move to the proposal's folder (`attachments.merge(..., move=True)`: I002); the decisions the prompt listed are marked
   learned, but only when `learned.md` names each one's proposal; one history commit. Crashing between two of these leaves a proposal whose link is missing: `next_idea` therefore also skips
   a line that some proposal already has as its `Inbox line`, and links it.
   A proposal that is there with another status is left as it is, with v1's note `the proposal's status is <status>, not PROPOSED`. Without a file: `the run didn't write the proposal`.
6. **Its stages.** A proposal with status PROPOSED waits for the user: `proposal` for a new app, at `/idea/{idea}#decide`; `app_proposal` for one about an app, at
   `/app/{app}?tab=work#decide`. `app_proposal` joins `proposal` in `URGENCY` (place 5). The question is `"{title}" is written up: approve it, ask for changes, or say no.` `since` is
   the `since` of `state\proposals.json`. APPROVED, REJECTED and REVISE are `app` or `done` until step 36 says more. An audit setup isn't this flow's (step 49 on), and is skipped here.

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
