# Handoff: "three looks per app" (2026-12-07)

Claude's weekly quota ran out, so this task moves to another agent. It is planned but not
started: no code for it exists yet. Everything else from that session is committed.

## Ground rules for this repo
- Privacy: never read or send anything from `C:\Projects\Building_Acc` (sensor data). Never read
  `ideas\about-me.md`, `state\` or `logs\` unless a task needs them.
- Don't commit `ideas\`. Don't modify `C:\Projects\watch-companion` (another chat works there).
- Tests: `cd runner; python -m unittest discover -s tests` (240 pass at this commit).
- Restart the web UI (http://127.0.0.1:8710) after changing `webui.py`:
  stop the `pythonw ... runner\webui.py` process, then start
  `pythonw C:\Projects\_claude\runner\webui.py --no-browser` from `runner\`.
- Names: the user's casual words describe things; pick clear names for code and UI.

## The feature
Today the guide run (phase `guide`) writes `GUIDE.md`, `DESIGN.md` and one mock
(`design\mock.html`), and `shots.py` photographs the mock at laptop and phone size. The user
wants a choice instead: **three looks per new app, each drawn from that app's own subject and
audience** (a personal trainer app gets something sporty and energetic, a film app something
from posters and cinemas). The user picks one, optionally with a note ("look 2 with look 3's
colours"), and only then is the design written. Existing projects (copies of a repo) keep
today's single-design flow: they already have a look.

## Plan
1. **Prompts.**
   - `runner\prompts\ui_guide.md`: for a new app with screens, the guide run writes
     `design\looks.md` and `design\look-1.html` to `look-3.html`, not `DESIGN.md` or `mock.html`.
   - The three looks must really differ in mood, type, colour, density and their one memorable
     thing. Each shows the same main screen with the same sample content, so the user compares
     looks, not content.
   - `looks.md` uses this format: `# Looks: <product>`, then a `## Look N: <short name>` heading
     and 2–4 sentences per look.
   - Existing projects and apps with no screens stay as they are.
   - `execute_guide.md` steps 5–6: same change, plus the writable file list.
   - The guide's "How it looks" section says three looks are offered and the chosen one becomes
     the design.
   - New `prompts\execute_guide_design.md`:
     - The user picked look N, with an optional note.
     - Write `DESIGN.md` (the format in `ui_guide.md`) and `design\mock.html`, starting from
       `look-N.html` with the note applied.
     - Rewrite only the "How it looks" section of `GUIDE.md`.
     - Never change the look files. End with `{{ui_guide}}` and `{{rules}}`.
2. **State** (`runner\lab.py`, `guide_state` at ~line 340): add two states, checked after the
   change states and before `unapproved`/`ok`, when the guide isn't approved yet:
   - `pick`: look files exist and `.guide\state.json` has no `look`. The user picks.
   - `design`: `look = {"n", "note", "at"}` is set without `"done"`. The next run writes the design.

   Put `LOOKS = 3` and the file names in `shots.py` (lab may import shots; shots imports only
   common).
3. **Runner.**
   - `tasks.py:248`: `elif item.guide == "design"` gives phase `guide_design` (label "write the
     design from the look you picked"). `pick` joins the waiting states.
   - `config.py:38`: add `"guide_design": 4`.
   - `idle_runner.py`:
     - `cost_key` (~line 319): map the new label.
     - `own_file` (line 516): add `"guide_design": lab.GUIDE`.
     - `writable` (~line 590):
       - `guide` gets the look files.
       - `guide_design` gets `GUIDE.md`, `DESIGN.md` and `design\mock.html`.
     - `DESIGN_PHASES` (line 683): add `guide_design`.
     - `guide_prompt` (line 701): new branch for `guide_design`.
     - `settle_guide` (line 751): on success, set `look["done"]` and call
       `lab.guide_agreed(item_dir, approved=False, clear_attached=False)`, since the run edited
       GUIDE.md. Phases starting with `guide` already get Opus, saved files and undo.
     - `lab_protected` (line 686): protect every runner picture (`design\*.png`); look pages are
       writable only in phase `guide`.
4. **Pictures** (`shots.py`):
   - Photograph every page that exists (`mock.html`, `look-N.html`) as `<stem>-desktop.png` and
     `<stem>-phone.png`.
   - Skip pages whose pictures are newer than the page.
   - Keep the names `mock-desktop.png` and `mock-phone.png`.
   - Expose the set of picture names. `webui.raw_file` (~line 3170) and `lab_protected` use it.
5. **Web UI** (`runner\webui.py`):
   - `guide_card` (~line 2911): in state `pick` (and `design`, to change the pick), show the
     three looks:
     - each look's desktop picture, phone picture, name and text (parsed from `looks.md`)
     - a radio button per look and an optional note field
     - a "Use this look" button posting `action=look` to `/work/<slug>/guide`
   - `guide_action` (~line 2989): validate the pick and the guide state, save `look`, and return
     a new notice. Approval needs state `unapproved`, so a pending pick already blocks it.
   - `GUIDE_STATES` gets `pick` and `design` texts.
   - The "needs you" lists (lines ~1043, ~1840, ~2394, ~2739) treat `pick` like `unapproved`
     ("pick one of three looks for …").
   - `DO_LABELS` (~line 1259) and `COST_GROUPS` "Guide books" (~line 2165) get `guide_design`.
6. **Tests:**
   - `tests\test_lab.py`: guide tests near line 896 for the states, phase selection, writable
     and protected lists.
   - `tests\test_webui.py`: guide tests near line 610 for the picker, the pick and approval being
     blocked.
   - `tests\test_shots.py`, if it exists.
7. **Docs:** `SPEC.md` 5.3 (design stage) and 5.7 (UI). In the same pass, add the usage and
   Gemini work below to 5.7.

## Committed with this note, worth knowing
- **Your chats' usage.** A Claude Code `statusLine` (`runner\hooks\statusline.py`, set in
  `~/.claude/settings.json`) saves the 5-hour and weekly percentages while the user chats.
  - It hadn't fired in the VS Code extension when this was written. "Developer: Reload Window"
    may be needed, or it may only work in the terminal CLI.
  - Fallback: `decide.py` now probes (one tiny Haiku request) when a new window starts while the
    user is active.
  - `usage.merge` keeps the higher reading within one window.
- **Gemini.** `runner\gemini.py` reads the Antigravity quota (`agy usage --json`, free, cached
  10 min). It prices the runner's Gemini plan reviews at Gemini 4 Neon API rates ($3 in / $15 out
  per million tokens, checked 2026-12-07). Both show in the side panel and on Activity. Usage in
  the Gemini app itself can't be read by programs.
