# Task: turn one inbox idea into a proposal

Today is {{date}}. The idea, exactly as written in `inbox.md` ({{origin}}):

> {{line}}
{{project_note}}{{attachments}}{{points}}
Write the proposal to `{{path}}` (a path that isn't absolute is relative to the current folder; an
app's proposal goes into that app's own `proposals\` folder).{{learn_clause}} Create or change no
other file.

1. Read `about-me.md` and `learned.md`, then the title and `Status:` line of each existing file in
   `proposals\`, so you don't duplicate a proposal.
2. Work out what would really help the user with this idea, given their profile. Then write the
   proposal using the template below exactly: same headings, same order. Keep
   `Status: PROPOSED` and `Origin: {{origin}}`, copy the inbox line word for word, and leave
   `Priority:` empty. "Cost estimate" counts whole 5-hour windows, where one window is 0 to 100%.
   On the `Becomes:` line pick what the app should be: `page` (opened in a browser), `windows` (a
   program on the PC) or `android` (on the phone); more than one with commas. The user can change it
   when they approve.
3. Reply with a two-sentence summary of the proposal.
{{decisions}}
{{rules}}

## Proposal template

```markdown
{{template}}
```

## Pictures

The idea's cover on the user's pages shows one of these drawings. Pick the one closest to what it is
about and write its name on the `Picture:` line, nothing else:

{{pictures}}
