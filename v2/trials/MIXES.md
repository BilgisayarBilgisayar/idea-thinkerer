# Mixing the ideas

Claude (Opus 5.6), 2026-12-26, second version, after the user's second answer. Numbers are those of `IDEAS.md`, G numbers those of
`IDEAS-GEMINI.md`. The first version (four switches in eight chosen mixes) is in git, `3bc1cbb`.

## Decided by the user (2026-12-26)

- Ideas are combined where they fit. They don't have to be tested alone.
- Mistakes are looked for by both, the other family and the pretend user, in every mix. It is not a switch.
- The builders don't see what the user really wants (the envelope is sealed). A lucky guess earns nothing: asking is what counts.
- Extras are suggestions waiting for a yes, never built and then deleted.
- v2's own steps collect suggestions too, from G5 on (text for the recipe at the end).
- More quota is fine. **They said so before the new estimate below.**

**Still open:** the design with three parts, the wild ones, the sizes, and the new estimate.

## What every mix has

- **A skeleton in real code** before the real parts are built (11).
- **Two who look for mistakes,** each alone and on the same version, before anyone fixes: the other family reads the code, the pretend user uses
  the app (7, 6). The log says who found what: only one, only the other, or both. So the worth of each shows without a switch.
- **The pretend user learns the user.** It has a page about the user that they approved, never the envelope. After each round the user's marks
  and answers are compared with what it had guessed, and a miss becomes a line on its page. The page is the same for all builds of a round.
- **Suggestions** (8 in another form): from the guess only one of five had, from the builder, and from the pretend user. Each with its cost
  now and later. Counted: how many got a yes.
- Everything RECIPE 20.3 protects.

## The three parts that are tried

| Part | With it | Without it |
|---|---|---|
| **Guesses** (1, 5) | five guesses in words, four drawings, questions where they differ | one run decides alone |
| **Film set** (14) | first a front that works on made-up data | the real app at once |
| **Regrow** (G23, 17) | free at first, then locked step by step; the worst parts are deleted and grown anew | strict from the start; mistakes are mended in place |

Three parts give exactly eight combinations, and all eight are built:

| Mix | Guesses | Film set | Regrow |
|---|---|---|---|
| 1 | – | – | – |
| 2 | yes | – | – |
| 3 | – | yes | – |
| 4 | – | – | yes |
| 5 | yes | yes | – |
| 6 | yes | – | yes |
| 7 | – | yes | yes |
| 8 | yes | yes | yes |

**A part that suffers from the one before it.** Three guards:
1. Each part is built behind a start with guesses and behind one without, equally often. A weak start pulls both sides down alike.
2. All combinations exist, so it shows when a part helps only after another one (compare 5 with 2, and 3 with 1).
3. Each stage is measured when it ends, not only the finished app: wishes found after the start, what is right on the screen after the film
   set, hidden tests after the build. A bad end can be traced to where it began.

One build can still be bad luck. That is what the second app and the later rounds are for.

## Beside the eight

- **Two measures:** today's recipe, and One sitting (26). The question for One sitting is up to which size it is good enough.
- **Three wild ones** that can't be a part of a mix, because they change everything. They build the small app only; one that does well goes on.
  Proposed, for the user to change:
  - Treadmill (13): the cheapest model, no memory, only an exam.
  - Litter (20): many at once, nobody plans.
  - Only the text is repaired (12): code is never touched, only printed again.

## Where the 43 ideas went

| | Ideas | |
|---|---|---|
| In every mix | 6, 7, 8 (as suggestions), 11 | 4 |
| Tried as parts | 1, 5, 14, 17, G23 | 5 |
| A measure | 26 | 1 |
| Wild | 12, 13, 20 | 3 |
| Used to make the hidden tests | 10, 31, G7, G11 | 4 |
| Not tried now | 2, 3, 4, 9, 15, 16, 18, 19, 21, 22, 23, 24, 25, 27, 28, 29, 30, 32, 33, 34, G10, G13, G21, G26, G29, G30 | 26 |

They weren't that close to each other: 26 are left out, not merged. They stay on the list for later trials.

## Points for finding out what the user wants

Counted apart from the hidden tests, which only say whether the app is right. Each wish in the envelope is one of two kinds, marked before the
first build:

| | Asked | Not asked, right | Not asked, wrong |
|---|---|---|---|
| **Only the user can know it** | a point | nothing: it was luck | minus a point |
| **It stands on the page about the user** | nothing: they were bothered for no reason | a point: it was known, not guessed | minus a point |

- A small run holds the envelope and answers only what was asked. A question the envelope has no wish for gets "either is fine" and costs a
  little, so asking everything doesn't win.
- The conductor drafts each envelope, the user corrects it. It is kept out of this repository, which is public, and so are the hidden tests.

## Sizes and cost

Nothing exists yet. For comparison: v2 so far is 34 steps and about 14,200 lines of code, so about 400 lines a step. G4 took 11% of the week for
4 steps with the brief, checks, fixes and design changes, which is about 14% of a 5-hour window for each step.

| App | Code | In today's steps | Today's recipe, one build |
|---|---|---|---|
| Small but nasty | about 400 lines | 1 | about 14% of a window |
| Middle | about 1,000 lines | 2 to 3 | about 35% |
| Too large for one head | about 4,000 lines | 10 | about 140% |

After each build comes one change order nobody knew about, given to a fresh session. The old tests must still pass.

| Round | What | About |
|---|---|---|
| 1 | eight mixes and two measures, small and middle app; three wild ones, small app | 5 to 6 windows |
| 2 | the large app: the best mix, the same with one part taken out, and both measures | 5 to 6 windows |
| 3 | the best mix and both measures, two more builds of the small and the middle app | 3 windows |
| | **Together** | **about 14 windows, nearly three weeks of quota** |

`START.md` said 2 to 3 windows. This counts every way as dear as today's recipe, so it may be less. **Proposed: stop after round 1, about a
week, show the user the results, and let them decide about the rest.**

## Suggestions in v2's own steps (the user's yes of 2026-12-26)

A change to the recipe, so Gemini checks it (13.2) before G5's brief. For the session that carries it into `RECIPE.md`, SPEC, PLAN and FEATURES:

> **Ideas on the way.** Every step report has a section `## Ideas this opened`, with at most three lines, or `none`: what is now nearly free
> because of what was built, what it would cost now, and what it would cost later. Nobody builds one without the user's yes (3.3). The
> conductor shows them together when a group ends; one that would cost much more later is shown at once. Each answer is kept, with its reason
> if the user gave one, so that v2 learns what they like. In the app the same holds for every app it builds, with the pretend user as a second
> source.
