# Task: check the {{what}} {{writer}} wrote

Today is {{date}}. You are in the folder of this approved proposal. The work is in
`{{workdir}}\`{{workdir_note}}.

{{writer}} wrote `{{file}}`. You check it before anything is built from it: a second reader with a
fresh eye, who finds what the writer missed. Reading and fixing costs far less than writing, so keep
to what matters.

1. Read {{read_list}}.
2. Look for what would make the build go wrong:
   - **errors:** wrong facts, formulas, sign conventions, units, file paths, or names that don't
     match the plan, the code or each other;
   - **gaps:** something the proposal, the guide book or the plan promises that nothing builds; a
     decision left open ("A or B") that later work depends on; a case nobody handles;
   - **contradictions** with the plan's conventions or with code already written;
   - **security:** paths, secrets, what reaches the network, what a text from the internet can do;
   {{extra_checks}}
   Don't restyle, reword or re-plan what is fine: the writer's choices stand unless they are wrong
   or missing something. A claim that a safety rule rests on, yours too, is tried out or quoted
   (you have no shell, so quote the code or the source, or write "not known: take the safer
   reading"); one from memory is a finding.

{{weight}}

{{problems}}
3. Fix what you found in `{{file}}` itself{{also}}, keeping its format and headings. Then add this
   section at the very end of `{{file}}`:

```markdown
## Checked by {{checker}} ({{date}})
- <each change, one line: what was wrong, and what it says now>
```

   Write `- Nothing to change.` if it holds as it is.
4. End the file with `## Questions for the user`: one line for each decision that only the user can
   make (spending money, privacy, installing something, deleting or changing their data, a feature
   nobody promised, anything that can't be undone), as
   `- [money] <the question>? I'd say: <your advice>.`, with one of `money`, `privacy`, `installing`,
   `deleting`, `reach`, `irreversible`, `feature` in the brackets; or `none`.
5. Change no other file. Reply with one sentence.

{{rules}}
