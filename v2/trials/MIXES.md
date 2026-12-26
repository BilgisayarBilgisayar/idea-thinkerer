# What came of the ideas

Claude (Opus 5.6), 2026-12-26. Numbers are those of `IDEAS.md`, G numbers those of
`IDEAS-GEMINI.md`. Earlier versions are in git: four switches in eight mixes (`3bc1cbb`), three parts in all eight combinations (`7ab8187`).

## Decided by the user (2026-12-26)

- Ideas are combined where they fit. They don't have to be tested alone.
- Mistakes are looked for by both, the other family and the pretend user, in every mix. It is not a switch.
- The builders don't see what the user really wants (the envelope is sealed). A lucky guess earns nothing: asking is what counts.
- Extras are suggestions waiting for a yes, never built and then deleted.
- v2's own steps collect suggestions too, from G5 on (text for the recipe at the end).
- More quota is fine. **They said so before the new estimate below.**

- The user's idea: not eight mixes, but one stage after the other, and each stage starts from the winner of the one before. They also asked
  whether two options for each place are enough, and why the length of a brief isn't tried.

- It was getting out of hand, so the list stopped growing. What the builder is told is tried on v2's own briefs.
- **No competition before G5.** v2 gets all the ways of finding out what the user wants, so there is nothing to choose between.
- **The use log is for more than the app it comes from.** v2 suggests improvements for one app from how another is used ("this is used a lot in
  app A, app B may benefit"), and uses the logs as a guide for new apps.

## What went into the design before G5's brief

**Carried in on 2026-12-26:** RECIPE 20.7 and 20.8, FEATURES E77 to E84, SPEC 5.14, PLAN steps 109 to 112. Where they differ from this section,
they are the newer ones.

For FEATURES, SPEC and PLAN (steps 35 to 37 and 43), then Gemini's check. **How the ways are joined is a proposal; that all are in is decided.**

**One path from an idea to a proposal,** in which each way does what it is good at:
1. **What is known already** is gathered: the page about the user, their earlier decisions, the sums of the use logs.
2. **Five guesses,** made with that. What all five agree on is settled. What only one had goes to the suggestions.
3. **The pretend user answers what they disagree on,** says how sure it is and where it knows it from.
4. **Only what it is unsure of goes to the user:** as drawings where it can be seen, in a few words where it can't.
5. **One run decides the small things alone,** and lists them.
6. **Playing the app in a chat** is offered on the idea's page, never required.
7. The proposal and the guide book follow as today. The guide says for each point whether the user said it, v2 knew it, or v2 decided it, so that
   the user knows where to look instead of searching up to 300 lines.

**It is measured in use, not beforehand.** The pretend user writes its answer down before the user gives theirs, and a program counts the hits.
Counted too: questions asked, what the user changed afterwards, and which way each point came from. A way that never adds anything shows up there.

**The use log** (first decided on 2026-12-25, `PROCESS.md` section 5; **not in FEATURES, SPEC or PLAN yet**):
- Every app v2 builds keeps it by itself: buttons, pages, time; that something was typed, never what.
- Its sum is used in four places: improvements for the same app, improvements for another app, new apps, and the page about the user.
- Much used isn't the same as liked: it can also mean too many clicks. Little used isn't the same as useless: nobody restores a backup every
  week. So a log gives suggestions with their reason, never changes.
- Proposed: a strict app's log stays with that app and never counts for another.
- There is nothing to learn from until the first apps with a log are in use.

**What the builder is told, on v2's own steps.** This is X2 of `PROCESS.md`, in G7 and G8: half of their steps get a short brief. X1 (effort)
still runs in G5 and X3 (smarter reading) in G6, and two changes at a time would hide each other. A step that fails with a short brief is tried again with the usual one. Not
every fault fails at once, so what the group check finds for each step counts too. Steps about privacy, rules and the user's data keep the
long brief (RECIPE 20.3).

**Also to be changed then:** PLAN's paragraph "A pause after G4" (the competition is off; the test apps stay with step 107), and the recipe text
on suggestions at the end of this file.

---

# Later

Everything from here on waits. Most of it is work for v2's own trials (SPEC 5.13), in idle time.

## What holds in every build

- **Two who look for mistakes** (from stage 4 on), each alone and on the same version, before anyone fixes: the other family reads the code, the pretend user uses
  the app (7, 6). The log says who found what: only one, only the other, or both. So the worth of each shows without a switch.
- **The pretend user learns the user.** It has a page about the user that they approved, never the envelope. After each round the user's marks
  and answers are compared with what it had guessed, and a miss becomes a line on its page. The page is the same for all builds of a round.
- **Suggestions** (8 in another form): from the guess only one of five had, from the builder, and from the pretend user. Each with its cost
  now and later. Counted: how many got a yes.
- Everything RECIPE 20.3 protects.

## The stages

Each stage tries several ways of doing one job. All of them start from the same saved point, the best result of the stage before. The winner
goes on. **(today)** marks what the recipe does now.

| Stage | Ways that compete | What decides |
|---|---|---|
| **1. Finding out what is wanted** | proposal and guide with questions (today) · one run decides alone · five guesses in words (5) · five guesses and four drawings (1, 5) · play the app in a chat first (4) · the pretend user answers, only what it is unsure of goes to the user (6) | wishes found, questions asked. **Nothing is built** |
| **2. What the builder is told** | a long brief (today) · a short brief: promises, tests, silent questions · a skeleton in real code (11) · a film set (14) · only tests (13, G8) · only the wishes | hidden tests, quota |
| **3. Who builds, and how** | a cheap builder step by step (today) · one strong model in one session (26) · the strong model makes one slice, cheap ones the rest (18) · the cheapest again and again with an empty memory (13) · free first, strict later (G23) · three at once, the best two mixed (20) | hidden tests, quota |
| **4. Who finds the mistakes** | the other family reads the code (today) · the pretend user (7) · the burglar (24) · a program that plays at random against a list of laws (10) | how many of the faults planted by us are found (G11), and real ones. **All look at the same app, nothing is built** |
| **5. How mistakes are mended** | mended in place (today) · the worst parts deleted and grown anew (17) · the text corrected and everything printed again (12) · the other family changes the code itself, without a report (23) | what is right afterwards, what broke, quota. **All start from the same app with the same list** |

**Within a stage it is a knockout,** so that quota goes to the good ones: every way once on the small app; the best three on the middle app; the
best two once more on both. Stages 1, 4 and 5 are cheap and can be repeated more often.

**Rules, fixed before the first build:** what counts as clearly better; when two are about equal, the cheaper one wins.

In stage 4 the user's decision stands: the other family and the pretend user both look. The stage shows what each finds alone, what both find
together, and whether a third one is worth adding.

**What this can miss, and the guard:**
1. A way can lose its own stage and still be the best one together with a later stage. So a close second is kept, and at the end it is put into
   the finished pipeline once in the winner's place.
2. A lucky build can win. So nothing is decided by one build, except who is clearly last.
3. A good stage doesn't have to mean a good app. The final shows that.

## The final

The whole winning pipeline against today's recipe and One sitting, on all three apps, with the change order afterwards. The user marks these
without knowing which is which. Only here is the large app built.

## Why the length of a brief wasn't in the earlier versions

It belongs here: 23 of the 52 mistakes of 2026-12-25 came from briefs. The earlier versions had replaced the brief by a skeleton in every mix
without saying so. Now a long brief, a short one and none at all compete in stage 2. This answers X2 of `PROCESS.md` before G6.

Fine settings come after a stage is won, since they only matter for its winner: how much the builder reads (X3), how large a step is (C2), which
model and effort (C1, X1), what a check asks (C3), who writes the tests (C4). They are tried on v2's own steps, as planned there.

## Where the 43 ideas went

| | Ideas | |
|---|---|---|
| Compete in a stage | 1, 4, 5, 6, 7, 10, 11, 12, 13, 14, 17, 18, 20, 23, 24, 26, G23 | 17 |
| In every build | 8 (as suggestions) | 1 |
| Used to make the hidden tests | 31, G7, G11 | 3 |
| Not tried now | 2, 3, 9, 15, 16, 19, 21, 22, 25, 27, 28, 29, 30, 32, 33, 34, G10, G13, G21, G26, G29, G30 | 22 |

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

| Part | About |
|---|---|
| Stage 1: six ways, two apps, three times each | 0.7 of a window |
| Stage 2: six ways, knockout | 1.5 windows |
| Stage 3: six ways, knockout | 1.5 windows |
| Stage 4: four ways, two apps, twice each | 0.6 of a window |
| Stage 5: four ways, two apps, twice each | 0.6 of a window |
| **The stages together** | **about 5 windows, one week of quota** |
| The final: three ways, three apps, once each | about 6 windows, a bit over a week |

Guesses behind this: building without checks and fixes is half of what a step costs; a start costs 2% of a window, a search for mistakes 4%,
a round of mending a third of the building. `START.md` said 2 to 3 windows for everything. After every stage the user hears what won and
what it cost, and can stop there.

## Suggestions in v2's own steps (the user's yes of 2026-12-26)

A change to the recipe, so Gemini checks it (13.2) before G5's brief. For the session that carries it into `RECIPE.md`, SPEC, PLAN and FEATURES:

> **Ideas on the way.** Every step report has a section `## Ideas this opened`, with at most three lines, or `none`: what is now nearly free
> because of what was built, what it would cost now, and what it would cost later. Nobody builds one without the user's yes (3.3). The
> conductor shows them together when a group ends; one that would cost much more later is shown at once. Each answer is kept, with its reason
> if the user gave one, so that v2 learns what they like. In the app the same holds for every app it builds, with the pretend user as a second
> source.

## New ideas since then

None yet.
