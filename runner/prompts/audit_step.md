- **Keep the audits current** (`{{workdir}}\.claude_audits\`). Each `AUDIT.md` says what one folder's
  code does and where, so the runs that plan the next steps read it instead of the code. Once the
  step's tests pass, before the report:
  - For each audit whose `scope:` folder holds files you changed, update its `AUDIT.md`: only what
    your change made wrong or left out (key files and their line counts, interfaces, behaviour,
    known issues, tests). Keep its format. Leave audits of folders you didn't touch alone.
  - A new code folder gets its own audit when it's a top folder of `{{workdir}}\`, or a folder
    inside one that holds at least 2 code files and about 300 lines: write
    `{{workdir}}\.claude_audits\<folder path>\AUDIT.md` in the format below.
  - Never change `last_audited_commit` or `last_verified_commit` in an audit that exists: the
    runner sets them once it has committed your step. Don't edit `AUDIT_INDEX.md` either.
  - Summarize, don't copy code. An audit is usually 40 to 120 lines.

  {{audit_format}}
