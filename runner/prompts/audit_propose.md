# Task: propose audit units for {{project}}

Today is {{date}}. The project `{{project}}` at `{{path}}` has no codebase audits yet. Audits are
per-module summaries in `.claude_audits\`, kept by the audit-update skill, so later sessions can read
them instead of re-reading the code. Where one module ends and the next begins is the user's call,
so this run only proposes.

Write the proposal to `{{file}}`, relative to the current folder. Create or change no other file.

1. Use the layout below: tracked files per directory, with counts, sizes and extensions only. Also
   read the project's `CLAUDE.md` and README in `{{path}}`, if they exist. Open nothing else in the
   project: this run needs no other file contents, and data files are off limits.
2. Propose audit units. Usually that's one per package or top-level source directory and one for
   the test suite, with single files only for large entry points. Skip generated, vendored, data and
   build folders.
3. Propose config values: `never_read` globs (data, secrets, and binaries the project marks
   confidential), `guidance_files`, and `notes` (how to count tests, project vocabulary).
4. Write the proposal in exactly this format, then reply with one sentence.

```markdown
# Audit setup: {{project}}
Status: PROPOSED
Origin: Claude's suggestion
Kind: audit setup
Project: {{project}}
Priority:
Cost estimate: about <N>% of a 5-hour window for the first audits
Picture: <the one drawing from the list of pictures below that fits the project best, by its name>

## Your notes
(For the user: approve as is, or set REVISE and write what to change here.)

## What it is
<Two sentences: per-module audits for this project, and what they will cover.>

## Audit units
- `<scope path, forward slashes>`: <what it is> (<n> files, <KB> KB)

## Config
- never_read: `<glob>`, `<glob>`
- guidance_files: <files to read first, or "none">
- notes: <how to count tests, vocabulary, or "none">

## Left out
- `<directory>`: <why: data, generated, build, too small>

## Needs from you
Approve, edit the units, or reject. After approval the runner creates `.claude_audits\`, an idle run
writes the first audits, and the runner installs the staleness hooks.

## Layout
<the layout below, verbatim, in a code block>
```

## Layout

```
{{layout}}
```

## Pictures

The project's cover on the user's pages shows one of these drawings. Pick the one closest to what the
project is about, from its README and layout, and write its name on the `Picture:` line:

{{pictures}}

## Rules for this run

- You run unattended. Never ask anything; put real questions under "Your notes" as suggestions.
- You may write only `{{file}}`. You have no shell, no web access and no connectors.
- Write in English.
