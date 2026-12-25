# The pipeline competition: where a fresh session starts

Decided by the user on 2026-12-25: building v2 pauses after G4, and very different ways to build an app compete before G5. The user
wants to see wild ideas first: 30 if there are that many good ones, fewer if not. Eight of them go into the competition.

**Called off by the user on 2026-12-26.** The ideas are found (`IDEAS.md`, `IDEAS-GEMINI.md`). v2 gets all the ways of finding out what the user
wants, so nothing has to be chosen before G5. `MIXES.md` says what goes into the design before G5's brief, and what waits for v2's own trials.
Don't start the competition below.

## Why

- The pipeline is what matters most to the user: v2 should know what they want, predict what they would like, build it as efficiently
  as possible, and ask them only where it needs to.
- Small changes to today's recipe settle back into the same shape. In the user's picture of annealing metal: recovery isn't enough,
  this is to be recrystallization, new grains that start where the strain is highest.
- G6 builds the recipe into the app, so it has to be settled before that.

## What is known (as of 2026-12-25)

- Today's way (`v2\RECIPE.md`): a brief for each group of steps with acceptance tests, a check of the brief by the other model family,
  one builder session per step, a check of the whole group by the other family, a fix, a check of the fix. 34 steps are built like this.
- 102 mistakes are logged in `v2\steps\CATCHES.md` up to that afternoon. Of the 52 of that day, 23 came from the briefs. The group check finds most
  of them (46 of the 102), late and at a price: fixes cost about a third of the steps.
- What each step cost is in `v2\steps\PROCESS.md`, section 4. A full 5-hour window is about a fifth of the week's quota.
- Real programs surprise us: the first real check found in minutes what no test or reading had (Gemini ignores a rule with a wildcard).

## The rules of the competition

1. **Three small, different test apps,** each with fixed promises and hidden tests that no builder sees. Each hidden test is tried on one good
   and one faulty version first.
2. **Round 1:** eight ways and today's recipe as the measure, two apps, one build each. The best four go on. **Round 2:** the third app and a
   second build. **Round 3:** the best two against today's recipe, three builds for each app. Then it ends, whatever the result.
3. **Measured:** hidden tests passed, quota with every fix and check counted, how often the user was needed, and the user's own marks for
   "useful" and "a pleasure to use", given without knowing which way built what. What would count as better is written down before
   the first build.
4. **A cap on each build,** the same for all. A way that hits it is judged by what it has.
5. **Never part of it** (RECIPE 20.3): privacy, deny rules, the user's data, the write gate, the sandbox. The test apps are made up.
6. Rough estimate: 2 to 3 full windows in all. The first two builds show whether that is right, and the user hears it.

## How to find the ideas

1. Write your own list first, **before** you open `ideas-conductor.md` here. Those are the ideas of the session that built G4, and it is
   close to today's recipe.
2. Vary one of these at a time, then several at once: who decides what the app is; what the source of truth is (a text, tests, a picture, a
   working fake, data); in what order things come; how many build at once; what a builder knows; what counts as finished; how
   mistakes are found; what happens to a failed try; what the user does, and when; what is remembered for the next app.
3. Look outside software too: how other crafts and living things get to a good result without a full plan.
4. Two ideas that would run almost the same way count as one. A way that is just today's recipe with a part taken out counts only if the
   missing part changes everything after it.
5. For each: a short name, two or three sentences on how a build goes from the idea to the finished app, why it could beat today's way, how it
   would most likely fail, and a guess of its cost (low, middle, high).
6. Then recommend eight that differ most from each other, with a reason for each. The user picks.
