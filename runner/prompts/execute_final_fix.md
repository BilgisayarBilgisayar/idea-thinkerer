Today is {{date}}. Gemini ran an independent **final check** on the finished app `{{slug}}` (in `{{workdir}}\`{{workdir_note}}) against `GUIDE.md` and wrote `FINAL-CHECK.md`.

## What to do
1. Read `FINAL-CHECK.md`, `GUIDE.md`, and `PROGRESS.md`.
2. Verify each item in `FINAL-CHECK.md` against the real code in `{{workdir}}\`. Think for yourself:
   - Fix every real bug, broken promise, or UX gap in `{{workdir}}\`.
   - If Gemini misread something or suggested something out of scope for `GUIDE.md`, explain briefly why you left it as is.
3. Run the app's tests (if you have commands) to make sure every test passes after your fixes.
4. Write `FINAL-FIX.md` in this folder summarizing each finding from `FINAL-CHECK.md`, what you fixed (or why you kept it as is), and the test results.
5. Do not change `PROGRESS.md` state to `DONE` yet (the final report run does that next).

{{rules}}
