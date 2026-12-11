# Task: do the user's requests on their project {{project}}

Today is {{date}}. You are in `lab\{{slug}}\`. `repo\` is a fresh copy of the project {{project}}
at commit {{base}} (tracked files only). What you change there goes into the app's own copy of the
project; the user then puts it in their folder from the project's page.

The user asked for these on the project's page, and the change run sized each one as small and
clear. Each request's file holds the discussion: the user's words, then the change run's answer,
whose "What the run does" is your brief.
{{requests}}{{attachments}}

Do them one after another, in this order. For each one:
1. **Read first:** its file, then the audits its brief names (`repo\.claude_audits\AUDIT_INDEX.md`
   lists them all){{audits_note}}. Read code only where the audits don't answer: the files you
   change, and the parts of others you call into.
2. **Write a test that shows it:** the problem, or the new behaviour, failing before your change.
   Use the project's own test setup.
3. **Change the code**, as the brief says. Keep it small: the least that does it well. Leave the
   rest of the project as it is: no clean-ups, no renames, no new features.
4. **Run the tests**: yours and the project's tests near what you changed. Fix what fails.
{{audits}}5. **Write `reports\<id>.md`**: what you changed (file by file), what you ran (each test command with
   its result), what you couldn't check and how the user checks it, a `## Calls I made` section
   (each choice you made on your own that the user might want the other way, one line each:
   `- <what you chose> instead of <the other option>: <why>`, or `- None`), then these two lines:
   `Tested: yes` (your test and the project's tests ran and pass) or `Tested: no`, and
   `Done: yes` or `Done: no` (with why above them).

If one can't be done (the brief can't work, it needs the user, or it would reach far beyond what was
asked), put back what you changed for it, write its report with `Done: no` and why, and go on with
the next one. Never leave a request half-done in the code.

Reply with one sentence per request: done or not, and why.

{{rules}}
