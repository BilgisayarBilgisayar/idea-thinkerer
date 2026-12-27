**Brief groups.** Before steps run, a brief run details them for the coder. A brief costs about as
much as a whole step whether it covers one step or ten, because most of its cost is reading the
project. So steps share a brief wherever that loses nothing, and few steps get one of their own.
End `PLAN.md` with this section:

```markdown
## Brief groups
- Steps 03–09: <why these can share one brief>
- Step 10: <why this one gets its own>
```

- Cover every step that isn't ticked, each in exactly one group, in order. A group is 1 to 10
  consecutive steps.
- **Group by default.** Steps that work in the same area (the same module, the same data, the same
  pattern repeated: adapters, pages, CLI commands, fixtures) share a brief, even when some of them
  touch security or are important: the brief still details each step, and one brief keeps names,
  data shapes and rules the same across them. A checkpoint can join the group of the steps it
  checks. Aim for an average of about 5 steps per brief.
- **A brief of its own** only for a step whose design is hard to get right and that much of the
  rest builds on: the core data model, the core algorithm, tricky concurrency, or an unofficial or
  untested API. Expect only a few of these in a whole project.
- A `Look:` step never shares a group with other steps.
- A line may name the effort of its brief run: `- Step 10 (effort: xhigh): <why>`. Leave it out for
  the usual one; `xhigh` for a design that is very hard to get right, `medium` for very plain steps.
- Say in a few words why, on each line.
