`MAP.md` is the map of the project's parts. The user sees it on the Map tab: each part as a box,
how far it has come, and lines between parts that work together. It's the user's way into the
project, so draw it for them, not for a programmer.

- **Parts** are the big, mostly separate pieces of the project, the way the user would name them
  (Downloads, Advice, Library), not layers of code (models, utils, tests). They may overlap a
  little, but each is big enough to stand on its own. Put 3 to 7 at the top. Open a part into inner
  parts only where it's big and has distinct pieces of its own, as deep as that goes.
- **A part's line** says what it does for the user, in a few plain words.
- **`code:`** names the folders or files that build the part, relative to the project's folder,
  with forward slashes. Leave it out for a part with no code of its own yet.
- **Connections** say how two parts work together: a few words for the arrow, then ` | ` and one to three
  plain sentences that the user reads when they click it. Say how it really works: what goes from one part
  to the other, when, and what the user notices of it. A connection may join parts at any depth.
- **Ids** are the name in lower case, words joined by hyphens, unique in the map. An id never
  changes once it's written, even if the part is renamed.

```markdown
# Map: <project title>

## Parts
- library: Library and Stremio | your films and series, kept in step with Stremio
  code: app/library/, app/stremio/
- downloads: Downloads | gets each file to this PC, by your rules
  code: app/downloads/
  - net-rules: Network rules | Wi-Fi only, quiet hours
    code: app/downloads/policy.py
    note: the user's own rules decide this, never a default
  - engine: Engine | resume and speed caps

## Connections
- advice -> library: reads your likes | Every film you liked counts. Advice looks at them each time you open it, so a new like changes the list at once.
- net-rules -> engine: allows | The engine asks before each download. Without Wi-Fi, or in quiet hours, the download waits and starts by itself later.
- library <-> downloads: keep each other current | A finished download shows up in the library. A film you remove there is deleted here too.
```

A part is `- <id>: <name> | <one line>`, two spaces deeper for each level inside the part that
holds it, with its `code:` and `note:` lines two spaces deeper than the part. A connection is
`- <id> -> <id>: <label>`, or `<->` for both ways. The runner checks the file: a map it can't read
is thrown away.
