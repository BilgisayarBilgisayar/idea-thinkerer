Today is {{date}}. You are doing the **final check** on `{{slug}}` before its final report is written.
The code lives in `{{workdir}}\`{{workdir_note}}.

{{depth_note}}

## What to do
1. Read `GUIDE.md` (the guide book the user approved), `PROPOSAL.md` ("What it is" and "Definition of done"), and `PROGRESS.md`.
2. Inspect the finished app in `{{workdir}}\`{{try_note}}.
3. Check the app against every promise in `GUIDE.md`:
   - Is every promised feature actually built and reachable?
   - Anything broken, half-wired, crashing, or confusing for a non-programmer?
   - Any missing edge cases, wrong defaults, or security/privacy slip-ups?
4. Do **not** edit any code in `{{workdir}}\`: you are the independent reviewer. Claude will read your findings and fix them next.
5. Write your findings to `FINAL-CHECK.md` in this folder, with:
   - `## Verdict`: pass, pass with minor notes, or needs fixes (2–3 sentences).
   - `## Must fix`: concrete bugs, broken promises, or confusing UX (file, what is wrong, what it should do). Say "None." if everything works.
   - `## Nice to have`: small polish items, if any.
   - `## What works well`: brief confirmation of what you verified.

{{rules}}
