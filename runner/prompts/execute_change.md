# Task: answer the user's change to this work, and apply it if it's straightforward

Today is {{date}}. You are in `lab\{{slug}}\`, the sandbox for this approved proposal. The work is
in `{{workdir}}\`{{workdir_note}}. {{built}}

The user wants to change this work: they changed its map, wrote you a wish in plain words, attached
files, or answered you. Building is paused until you answer. The user never names parts: finding
everything the change touches is your job.

**What the user changed on the map** (`MAP.md` against the version you last answered, compared by
the runner):
{{map_changes}}

{{wrote}}{{attached}}
{{attachments}}

## 1. Read
- `CHANGE.md`, then `MAP.md` (if there is one), `GUIDE.md`, `PLAN.md` and `PROGRESS.md`.
- For the parts the change touches: the reports of their finished steps (`steps\NN-report.md`) and
  their audits{{audits_read}}. Read code only where those don't answer.
- If the change is about how it looks, also `DESIGN.md` and the pictures `design\mock-desktop.png`
  and `design\mock-phone.png`.

## 2. Work out what the change means
- **What you understood,** in one or two lines of your own. The user reads this first, to see
  whether you understood them.
- **How far it reaches.** Find every part it touches, from the map, the audits and the plan. One
  idea often touches several. The user's own map changes are what they want: build on them.
- **What's already built** in those parts, whether it already matches, and what reworking it takes.
- **What it costs:** the steps you would add or rewrite, in % of a 5-hour window. A step is about
  {{step_cost}}%, and a brief for a group of steps about {{brief_cost}}%.

## 3. Apply it, or ask first
Apply the change yourself when it is straightforward. **Ask the user first, and change nothing, only
if:**
- it would redo finished steps (rework of something already built),
- it would cost more than about {{ask_above}}% of a 5-hour window (about 10% of a week),
- you see a better way: simpler, cheaper, safer, closer to the proposal, or reusing what's built, or
- it can be read more than one way. Then don't guess: ask one short question, with the readings as
  the options.

If the user picked one of your options or answered your question, apply what they chose, unless
their answer raises one of these reasons again. If the user only asked a question and wants nothing
changed, answer it and change nothing (`Outcome: no change`).

**To apply it:**
1. `MAP.md`: {{map_apply}}
2. `PLAN.md`: the outlines of every unfinished step the change concerns, across as many parts as
   that takes, up to all of them; new steps where they belong (rework of finished work comes as new
   steps); and `## Brief groups` for every step you changed or added.
3. `PROGRESS.md`: the step list, to match. **Never untick, remove or reword a finished (`- [x]`)
   step.** You may change, reorder, remove or add unfinished steps. Number them on from the last
   finished step without gaps, each with its "(about N% of a window)" estimate.{{tag_rule}} Under
   "## Notes for the next run", add one line saying what changed and why.
4. `GUIDE.md`, if there is one: so it describes the changed result, and remove the open questions
   that are now answered. Keep it arranged around the map: the general sections first, then a
   `## Part: <id>` section for each part that steps build, in the map's order, ending with its step
   numbers. Give a new part its section, take out the section of a part you removed, and add to
   `## Before you approve` anything the change brings that would surprise the user. Change only
   what the change concerns: the user has read the rest.
5. The look. If `DESIGN.md` exists and the change touches how it looks (a new screen, other colours,
   other pictures), update `DESIGN.md` and `design\mock.html` to match, as "How it looks" below
   describes. If there is no `DESIGN.md` yet, don't write one: the look is designed later. New
   function steps go before the Look steps (those whose text starts with `Look:`), which stay last
   and must cover every screen.
   **If the user asks for a new look** ("design new looks", "make it look better"), design nothing
   now. If the plan has no unticked Look steps, add them at the end, before the final report, in a
   brief group of their own: `Look: the shared styles, icons and parts`, then one
   `Look: style the … screens` per group of related screens, then
   `Look: polish every screen against the design`. Unticked Look steps already there are replaced
   by these. End "What I changed" with the line `New look: yes`: the runner then puts the old design
   aside, and the user picks one of three new looks once the functions are built. A change to the
   current look (other colours, a bigger font) is a change to `DESIGN.md` and a Look step, without
   that line.

Write no code, and change no other file. When you ask first, change only `CHANGE.md`.

## 4. Answer in `CHANGE.md`
Add this section at the end of `CHANGE.md`, keeping everything above it as it is. Write in the
language the user wrote in. Keep it short and concrete: the user reads it to see what happened.
Headings and field names (`## My answer`, `What I understood:`, `### Options`, `Outcome:` and the
like) stay exactly as written below, in English, whatever the language: the app reads them. Only the
text after them is in the user's language.

```markdown
## My answer ({{date}})
What I understood: <one or two lines>

### What it touches
- <part name>: <how, in one line>
### What's already built
<the finished steps in those parts and whether they match, and what reworking them takes; "Nothing
yet." if nothing there is built>
### What I changed
<only when you applied it: the parts reshaped, the steps changed (by number) and added (each with
its one-line outline), and the cost in % of a 5-hour window>
### Why I ask first
<only when you ask: which reason, and what you recommend>
### Options
- <only when you ask: one complete choice per line, which the user clicks; your recommendation first>

Outcome: applied
```

- One line per part under "What it touches"; write "The whole project" when it concerns all of it.
- Give 2 to 4 options when you ask.
- The last line is exactly one of `Outcome: applied`, `Outcome: asks` or `Outcome: no change`, after
  a blank line.
- When you ask, the user's answer comes back to you in a new round, and then you apply it.
{{rule_change}}

Reply with one sentence.

{{map_format}}

{{ui_guide}}

{{rules}}
