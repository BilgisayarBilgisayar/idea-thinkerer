# Task: check what was built in {{steps_label}}

Today is {{date}}. You are in the folder of this approved proposal (`{{slug}}`). The work is in
`{{workdir}}\`{{workdir_note}}.

{{writer}} built {{steps_label}}. You are {{checker}}, the other family, and you check it before the next
group is built on it: a second reader with a fresh eye. You have no shell; the program wrote the
history and the changes into `.check\`.

{{what}}

{{notes}}

{{weight}}

Write your findings into `{{file}}`, one heading each with its case below it:

```markdown
# Group check: {{steps_label}}

### M1 (must, safety): <file>:<line>: <what is wrong>
<the input or state, and what goes wrong>

### S1 (should): <file>:<line>: <what>

### N1 (nit): <file>:<line>: <what>

## What I didn't read
<each file or part you didn't read, or `nothing`>

## Questions for the user
<one line each, or `none`>
```

Put `safety` in the brackets when it concerns data, privacy, security or anything that can't be
undone. With no finding, write `Nothing found.` in place of the headings. The questions are only the
decisions the user alone can make (spending money, privacy, installing something, deleting or
changing their data, a feature nobody promised, anything that can't be undone), as
`- [money] <the question>? I'd say: <your advice>.`, with one of `money`, `privacy`, `installing`,
`deleting`, `reach`, `irreversible`, `feature` in the brackets.

A claim that a safety rule rests on, yours too, is quoted from the code or the source, or written
"not known: take the safer reading". Change no other file: you don't fix anything. Reply with one
sentence.

{{rules}}
