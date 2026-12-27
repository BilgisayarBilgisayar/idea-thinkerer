# Step 125 report

## Built
- `flows\work_runs.py` (285 lines): `Wait`, `Part`, `NotNow`, `Build`, `builds`/`split`, `private`, `task`, `used_up`/`last_try`, `now`, `setup`, `values`, `written`, `settle`.
- `flows\build.py` (152 lines): the flow `build` with its stages, `things`, `stage`, `tasks`, `active`, `titles`; `PARTS` is empty, so no run is planned yet.
- `queue.limit_active`: a second work starts only while the first waits (E59). `registry.hooks` hands on `active` and `titles`; `work_runs` in `NOT_FLOWS` and `test_the_folder`.
- `approval._make` takes the journal's lock for its last two writes; the sentence for an app with no code is the brief's. One line in `journal_gate.UNDER_THE_LOCK` (`written`).
- Tests: `test_build.py` (35), with v1's slot and turn cases.
- Size: `work_runs` is half again over the brief's 190: the start and end of a run with their docstrings, and the works that are said but not built.

## Calls I made
- `setup(commands=True)` gives a shell only when the run is in Ubuntu (`task.data["ubuntu"]`) and the rules give commands, instead of on `commands` alone: by the brief's line, `[ubuntu] build_steps` off would give a shell on Windows with no sandbox (SPEC: builds run in it; v1 `step_ubuntu`).
- `setup` sets `emulator` for a run with commands on an Android form (v1). The brief doesn't list it, and the rules text `values` gives says an emulator runs.
- `setup` notes what it gave in `task.data["commands"]`; `values` reads it, so it is asked after `setup` (as `build_spec` does).
- A yes that only the conversation has gives `approved` the entry's time (else the work's), instead of the work's alone: rule 2 says "the newest approval's time", and the sealed test orders by it.
- `values(attached=)` is the phase's sentence on how to use the attachments; "" leaves them out, as v1 did for phases without one.
- `settle(written=)` are names below the work folder. No note for a run that never reached the model (v1). Rules that can't be read are a `NotNow` in words of our own, since theirs name files.
- `setting_up` is the not-begun work the queue would start next (asked of `limit_active` itself), `queued` any other.
- An id two apps have, and an approved work with a broken `item.json`, are an `alert` each, and logged.
- No `PROPOSAL.md` names nothing; one that can't be read keeps the work on Claude.

## Doubts
- safety: the first call above departs from the brief's words. A step run with `build_steps` off now writes code without running it, as v1.
- The gate's line `flows.approval.code_folder` ("so must step 42's setup") is out of date: it takes the lock itself, so no caller may hold it. I left it (one line agreed); taking it out would let the gate check this, and `test_build` does so by removing it for one test.
- `task` calls `state.keep_going`, as the brief says, which rewrites `keep_going.json`, though the page asks parts too. A wish for a work that is left out for a moment (its approval unfinished) is dropped.
- A yes clicked on the page moves to the later time once the next pass notes it in `decisions.json`, so two works of one priority could swap places once.
- A work that has begun and whose parts all say None counts as "building" and holds its slot (no such case until G6b's steps are there).
- For step 45: a repo work without `form.json` is taken for a page in `setup` (the brief's own note), so no emulator and no build sites.

- **Settled by the conductor (2026-12-27).** The first is right and stays: no shell without Ubuntu's sandbox. The gate's line for `approval.code_folder` is taken out: its one caller holds no lock, and the gate watches that write itself now.

## Caught before green
- The sealed test: the order of a conversation's yes (I first took the work's time).
- mypy: `ctx.config` isn't typed as `Config` for the parts.

## Not tested
- A real run: Ubuntu, the emulator, Claude; `setup`'s spec was only put through `reads.guard`.
- The stages on a page (there is none for builds yet).

## Ideas this opened
- none

## Left undone
- none of step 125 (the parts come with steps 42 to 118).

## Tools
- `python -m unittest`, `run_all.py 12` (mypy inside it). Files were read whole or by the parts named. No packages installed, nothing started in Ubuntu.
