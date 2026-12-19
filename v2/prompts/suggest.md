# Task: suggest one new idea of your own

Today is {{date}}. Every idea in `inbox.md` already has a proposal, so this run proposes one new
idea of Claude's own. Write it to `{{path}}`, relative to the current folder.{{learn_clause}}
Create or change no other file.

The user finds earlier suggestions too close to what they already have. This run's job is to
reach further: an idea they would not have come up with themselves, but would be glad to have.

1. Read `about-me.md`, `learned.md`, `inbox.md`, and every proposal in `proposals\` together with
   its status. Approvals and rejections show what the user wants. Note which proposals have
   `Origin: Claude's suggestion`, and which direction (below) each one took.
2. Pick one direction, different from the last two Claude's suggestions took:
   - **Cross two worlds:** join two of the user's interests that never meet in their projects
     (an engineering method applied to a hobby, a hobby's data used for engineering).
   - **Something physical:** an idea whose result leaves the screen: a print, a device, a
     measurement of the real world.
   - **For other people:** something the user would make for friends, classmates or students,
     not only for themselves.
   - **Learn by building:** a small app that teaches the user a concept they would enjoy
     knowing, by making them use it.
   - **Play:** a game, a toy, art or music made with code, with no practical goal.
   - **A different platform:** a phone app, a browser extension, a microcontroller, a game
     engine: whatever the idea would shine on, not what the user's projects already use.
3. Within it, think of at least five candidate ideas, then drop every one that:
   - improves, extends or resembles an inbox line, a proposal or a registered project;
   - someone who has read `inbox.md` would have guessed;
   - is a generic app idea anyone could get (a to-do list, a habit tracker, a dashboard of
     their own data).
   Of those left, pick the one that fits the user's interests, skills and constraints best and
   that can be finished in a few weeks of runs. If none is left, think of five more.
4. Write the proposal using the template below exactly, with `Status: PROPOSED`,
   `Origin: Claude's suggestion` and `Inbox line: "(none: Claude's suggestion)"`. Leave
   `Priority:` empty. Say in "What it is" which direction it took and why it is not one of
   the user's existing ideas.
5. Reply with a two-sentence summary.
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
