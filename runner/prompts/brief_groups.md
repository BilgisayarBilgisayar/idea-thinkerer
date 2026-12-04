**Brief groups.** Before steps run, a brief run details them for the coder, and a brief costs
about as much as a whole step, mostly for reading the project. So steps share a brief where that
loses nothing, and get their own where it matters. End `PLAN.md` with this section:

```markdown
## Brief groups
- Steps 03–05: <why these can share one brief>
- Step 06: <why this one gets its own>
```

- Cover every step that isn't ticked, each in exactly one group, in order. A group is 1 to 4
  consecutive steps.
- **Group** steps that are easy to follow and work in the same area: the same module, the same
  data, the same pattern repeated (adapters, pages, CLI commands, fixtures).
- **Give a step its own brief** when it is hard, central or risky: core data structures and
  algorithms, anything many later steps build on, security, money or privacy, tricky
  concurrency, or an unofficial or untested API. A checkpoint usually gets its own brief too.
- Say in a few words why, on each line.
