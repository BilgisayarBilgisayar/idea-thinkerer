# Step 83 report

## Built
- `v2\thinkerer\migrate\v1.py` (new, about 375 lines): `V1`, the reader of v1's folder that steps 84 to 87 use, with
  its records, `NotV1`, `Problem` and `where_it_lives`, after rules 1 to 10. It writes nothing and starts nothing.
- `v2\tests\v1_data.py` (new, about 285 lines): `build(base, with_git=...)`, the made-up v1 folder with the 8 cases of
  SPEC 9.4, its repositories and the strict project's sparse copy.
- `v2\tests\test_v1.py` (new, 35 tests): the rules on small folders of their own, and the made-up folder read with v1's
  own functions (in a process of its own).

## Calls I made
- A `privacy` that is neither normal nor strict (spaces and capitals aside) is a Problem besides being strict. Rule 7
  asks for one only for a project that isn't a table; the acceptance test's words say an odd privacy is "a problem said".
- Two projects of `projects.toml` that differ only in capitals are both strict when one is, with a Problem: on Windows
  they share one folder of `projects\`.
- An entry of `inbox.json` that isn't an object gives `link` None, as rule 5 says, and also a Problem, since v1 takes such
  a line for written up.
- A file standing where a folder should be (`state` as a file) is a Problem at that file, not "nothing there".
- A number too large for a float (`1e999`) is refused like `NaN` and `Infinity`.
- A `project` or `home` of spaces only counts as empty. A `cost_key` that is empty counts as none.
- A link that a listing meets is a Problem whether files or folders were asked for, so `names` of a work folder also
  names a link to a file.
- Proposals are every `*.md`, a name that starts with `_` too (the brief's words).
- In the made-up folder: `extra_deny` is `Read(readings/)`, so v1's own rules call the same files data as the checkout
  leaves out; `results.json` holds made-up commit ids, which don't change between builds; the audit setup still waits
  (PROPOSED); the files v1's runner writes have CRLF, as it writes them on Windows; each repository has its own user
  and signing off in its local settings.

## Doubts
- safety: a project v1 took for normal can be strict here (`privacy = "Strict"` or any odd value: v1 leaves data out only
  for the exact word `strict`). Its v1 copy then holds the data files, and this reader says nothing about the copy. Step 85
  copies `copies\` whole, so it should look at what a strict project's copy holds. An exact `"Strict"` gives no Problem.
- safety: a folder of `projects\` that isn't in `projects.toml` comes out not strict (rule 7 and the acceptance test),
  though its privacy isn't known: it may be a strict project the user took out of the file. A later step shouldn't read
  `strict=False` with `registered=False` as "may be read".
- The made-up folder can't hold the old root's path anywhere but in `projects.toml` and the `item.json` files, since the
  sealed test compares every other file of two builds. v1 writes such paths into `runs.json` (`log`) too, and SPEC 9.2
  step 5 rewrites them there and in `results.json`: step 85 needs data of its own for that.
- `ideas\proposals\_*.md` is skipped by v1 and by v2's `load_proposals`, and listed here. Step 84 should decide the same
  way on both layouts, or `facts` will differ.
- Half a character (`"\ud800"`) in a JSON file is accepted here; writing it out again would fail. The brief names only
  `NaN` and `Infinity`.

## Caught before green
- Type check: `mypy --strict` found four locals filled from `json()` with `{}` or `[]` that had no type of their own.
  The unit and acceptance tests passed on their first run; the one red of the whole suite was `test_reports` on this
  report while it was still the stub.

## Not tested
- The user's real v1 folder (not opened): how many Problems it gives there.
- A real symbolic link: the tests made junctions where an account can't make one. A link to a single file.
- A file or folder the PC won't open because of its rights (only mocked), and a path longer than Windows takes.
- The reader on Ubuntu.
- A v1 that writes while it is read, beyond the retry of one refused open.

## Ideas this opened
- `migrate --dry-run` also prints the reader's Problems, so the user settles them days before the switch, not during it.

## Left undone
- The made-up folder has no `lab\<slug>\repo\` or `app\`, no `.map\`, no `copy.json`: the brief doesn't ask for them.
  Step 85 will want a work folder with its own `.git`.
- `files._read_bytes` stays private (the brief's call 12).

## Tools
Python 3.13.15, `unittest`, mypy 2.5.0, git 2.56.1. No package installed, no internet.
