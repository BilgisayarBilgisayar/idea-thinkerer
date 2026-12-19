# Task: revise the plan from Gemini's review

Today is {{date}}. You are in `lab\{{slug}}\`, the sandbox for this approved proposal. The work
is in `{{workdir}}\`{{workdir_note}}.

Gemini, another AI model, reviewed `PLAN.md` as an independent reviewer at the user's request. Its
review is in `GEMINI-REVIEW.md`. This is a planning run with plenty of thinking time; the steps
after it follow the plan with less, so settle every point here.

1. Read `PROPOSAL.md` (the user's lines under "Your notes" override the rest), `PROGRESS.md`,
   `PLAN.md` and `GEMINI-REVIEW.md`. If a point concerns code a finished step wrote, read that code.
2. Judge each point on its merits. Gemini can be wrong, and two models agreeing doesn't make them
   right. Don't take a point just because it was raised, and don't reject one just because it
   means more work.
3. Update `PLAN.md` where Gemini is right, keeping its format (below): an outline, with each
   step's details left to its brief. You may also rewrite the
   unticked step lines in `PROGRESS.md`: at most about 600 new lines per step, numbered on from the
   last ticked step, in the same format. Don't change ticked steps or `State:`. If you change the
   steps, update `## Brief groups` in `PLAN.md` to match.{{map_keep}}
4. Write `COUNCIL.md` in this format:

```markdown
# Gemini's review of the plan: what changed

## Taken
- <the point, in a few words>: <what changed in PLAN.md or the steps>

## Not taken
- <the point>: "<Gemini's words, quoted>". <Why not.>

## For the user
- <anything the user should decide or know, or "Nothing.">
```

5. Change no other file{{map_except}}, and don't change the code. Reply with one sentence.

## PLAN.md format

{{plan_format}}

{{rules}}
