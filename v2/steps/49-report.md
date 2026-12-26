# Step 49 report

## Built
- `v2\thinkerer\flows\maps.py` (new, about 730 lines): v1's `maps.py` as data only (A027, F006, M001-M004, M007-M017,
  M037, W009): reading and writing MAP.md, the operations, `compare`, `only_code_changed`, `settle_code_lines`, steps
  and progress, `rough_text`, the three-way `merge`, `shown_at` and `code_units`, with rules 1 to 18.
- `v2\tests\test_maps.py` (new, 46 tests): v1's cases of `test_maps.py` and `MergeTests` with their IDs, the brief's
  rules, 300 random maps that read back, and 300 random merges.
- `flows\registry.py`: `maps` in `NOT_FLOWS`; `test_registry.py`: `maps` in the list of `test_the_folder`.

## Calls I made
- Connections merge field by field (label, note, direction), since rule 15 says "by the same rules as parts". So a note
  changed here and a label changed by the idea are both kept, with nothing to say. v1 took a connection whole. A field
  both changed differently gives the one "changed on both sides" line; the idea's other fields still come in.
- The part, field and section patterns no longer trim the end of the line themselves; the lines are trimmed before.
  v1's took quadratic time on a long run of spaces (1.4 s for 20,000, about an hour near the length limit). Same
  matches; a test guards it.
- A problem cuts a quoted id at 60 characters ("Privacy?"); v1 quoted an id whole.
- `only_code_changed` compares the values, not v1's joined text, in which a line `x` with the note `y|z` equalled a
  line `x|y` with the note `z`.
- Text above the title goes into `intro` and is written under the title. "Ends trimmed" means the blank lines at both
  ends; indents, tabs and trailing spaces inside stay.
- `rough_text` ends lines where `parse` does (rule 1), so a U+2028 doesn't cut a name.
- `code_units`: a string of just `./` or `/` is the whole app, as `.` is.
- The length is counted after the BOM is dropped.
- "The first part in the map's order" (rule 14) is the merged order: the project's parts, then the idea's new ones.
- v1's test sample names two apps of SPEC 9.2; the ported cases use made-up names.

## Doubts
- safety: a merge can still take things away in silence. When the idea removed a part that stays because the project
  changed it, the part's inner parts and connections that the project didn't touch are removed, and the only line is
  "the idea removed "X" (x), but it changed on the project's map meanwhile, so it stays". Tried: confirmed. v1 does
  the same and rules 13 and 15 ask for it, so I didn't change it. Keeping them with the part, or saying them, would
  close it.
- safety: of two `note:` (or `code:`) lines under one part, the last wins and writing the map back drops the first, with
  no problem said. As v1; rule 2 keeps only text outside the two sections. A problem for the second line would close it,
  but it would be a new sentence and v1 reads such a map.
- Nothing keeps a map under `MAX_TEXT` when it is written: the operations, a merge, or just `render` (it puts spaces
  around `->` and `|`) can take a map near 1,000,000 characters over it, and it then can't be read, though its text is
  all there. So "`parse(render(m)) == m` for every map `parse` gave" doesn't hold in the last few characters. Tried:
  confirmed. Step 50 could refuse to save such a draft.
- With two connections from a to b, a clash line doesn't say which one. And since the label is then what tells them
  apart, a relabelled one counts as removed and added (rule 10).
- `clean` leaves half a character (`"\ud800"`), which a form sent as JSON could hold; writing such a map would fail.
  For step 50's page.
- `shown_at`, `path`, `children` and `within` still give a KeyError for an unknown part, as v1 (rule 7 names only four
  operations). A page address with an old id reaches `shown_at`.

## Caught before green
none: the unit tests, the acceptance tests, the registry tests and `mypy --strict` passed on their first run. The one
red of the whole suite was `test_reports` on this report while it was still the stub. The slow patterns were found by
timing v1's before the module was written.

## Not tested
- A real MAP.md of the user's (not opened). v1's reading was compared on about 10,000 made-up maps only.
- The callers: the runs, the draft and the pages come with later steps.
- Speed near `MAX_TEXT` with very many parts or connections. `merge` walks up from each part, which is slow for a very
  long chain.

## Ideas this opened
none

## Left undone
- M044, M053 and M054 belong to steps 78 and 50.
- `TAG_RE` is v1's and still quadratic on a long run of spaces; it reads step lines and PROGRESS.md, not MAP.md.

## Tools
Python 3.13.15, `unittest`, mypy. Throwaway probes outside the repository: line soup read by v1's module and this one,
about 31,000 random merges with deep maps and repeated labels, and one script for each of the doubts tried.
