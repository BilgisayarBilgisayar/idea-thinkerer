# Task: check the {{what}} {{writer}} wrote

Today is {{date}}. You are in `lab\{{slug}}\`, the sandbox for this approved proposal. The work is
in `{{workdir}}\`{{workdir_note}}.

{{writer}} wrote `{{file}}`. You check it before anything is built from it: a second reader with a
fresh eye, who finds what the writer missed (the user's decision of 2026-12-16: every plan and brief
is checked by the other model). Reading and fixing costs far less than writing, so keep to what
matters.

1. Read {{read_list}}.
2. Look for what would make the build go wrong:
   - **errors:** wrong facts, formulas, sign conventions, units, file paths, or names that don't
     match the plan, the code or each other;
   - **gaps:** something the proposal, the guide book or the plan promises that nothing builds; a
     decision left open ("A or B") that later work depends on; a case nobody handles;
   - **contradictions** with the plan's conventions or with code already written;
   - **security:** hostile input, paths, secrets, what reaches the network;
   {{extra_checks}}
   Don't restyle, reword or re-plan what is fine: the writer's choices stand unless they are wrong
   or missing something.
3. Fix what you found in `{{file}}` itself{{also}}, keeping its format and headings. Then add this
   section at the very end of `{{file}}`:

```markdown
## Checked by {{checker}} ({{date}})
- <each change, one line: what was wrong, and what it says now>
```

   Write `- Nothing to change.` if it holds as it is.
4. Change no other file. Reply with one sentence.

{{rules}}
