Today is {{date}}. Step {{step}} of `{{slug}}` (in `{{workdir}}\`{{workdir_note}}) failed twice and is stuck.
You are the **other model**, giving a fresh second opinion so the next try succeeds.

## The stuck step
- Step {{step}}: {{step_text}}
- Brief: `steps\{{brief}}`

## What to do
1. Read `steps\{{brief}}`, `PROGRESS.md` (especially `## Notes for the next run`), and the relevant files in `{{workdir}}\`.
2. Diagnose why the previous attempts failed or got stuck — look for wrong assumptions, subtle bugs, missing imports/dependencies, test setup traps, or a simpler approach.
3. Do **not** edit any code in `{{workdir}}\`: only write your diagnosis to `steps\{{step}}-unstuck.md`.
4. Keep `steps\{{step}}-unstuck.md` short and concrete (under 400 words):
   - `## Why it got stuck`: the root cause.
   - `## What to do on the next try`: exact files, changes, and pitfalls to avoid.

{{rules}}
