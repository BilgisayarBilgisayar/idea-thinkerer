# Pipeline competition: 30 ways from an idea to a finished app

Written on 2026-12-25 before building G5, following `v2\trials\START.md`.

My own list was written first, without opening `ideas-conductor.md`. Afterwards I read `ideas-conductor.md`:
ten ideas independently converged (and were sharpened by combining the best detail from each), and six genuinely
different ones from `ideas-conductor.md` were added and marked below.

---

## Group 1: Touch it first (UI, prototypes, examples, and data before plans)

### 1. Clickable Shell First
*(Independent; sharpened with click-logging from `ideas-conductor.md`)*
- **How it works:** Skip written plans and briefs. First build a live, clickable fake of the whole app (real screens, fake in-memory data, real layout and feel) and let the user play with it for a few minutes while recording what they click and where they hesitate. That lived shell becomes the only spec, and builders swap fake buttons and stores for real code behind it one slice at a time until nothing fake remains.
- **Why it could beat today's way:** Flips "design comes last" upside down so usefulness and pleasure to use lead from minute one, while removing the 700-line prose briefs that caused nearly half of recent mistakes.
- **How it would most likely fail:** A pretty fake shell can hide messy data, locking, or offline realities, forcing awkward workarounds or a rewrite once real backends have to fit behind it.
- **Cost:** middle.

### 2. Live Tasting (Open Kitchen)
- **How it works:** Like a chef letting you taste the sauce while cooking, an idle run builds a rough but genuinely working mini-app with zero upfront approval. That running app *is* the proposal: the user clicks around for two minutes and pins short sticky notes straight onto screens ("bigger", "drop this tab", "add X"), and the builder finishes, hardens, and polishes from those real reactions.
- **Why it could beat today's way:** People are much better at reacting to a real app than judging abstract text proposals, cutting approval fatigue while steering straight toward what feels good to use.
- **How it would most likely fail:** Wastes the opening build if the first guess missed the user's real intent, and needs a disciplined hardening pass so the rough kitchen draft does not keep hidden bugs.
- **Cost:** middle.

### 3. Three Sketches, Build One
- **How it works:** Before writing real logic, three very different interactive sketches (for example: calm minimalist, keyboard power-tool, and playful visual metaphor) are built in parallel from the raw idea. The user picks one — or asks for "A's layout with C's workflow" — and only the chosen direction is built into the real app and checked.
- **Why it could beat today's way:** Directly lifts "useful" and "a pleasure to use" by letting the user compare bold, contrasting takes instead of rubber-stamping one safe proposal.
- **How it would most likely fail:** Quota spent on two discarded sketches hurts efficiency on simple apps, and the real build after the pick can still stumble if verification is weak.
- **Cost:** middle.

### 4. Build It, Burn It
*(From `ideas-conductor.md`)*
- **How it works:** A fast builder produces a quick, ugly working version of the whole app in minutes with no ceremony, purely to hit every real tool quirk, awkward screen, and edge case firsthand. Then all of its code is deleted; only a one-page note of "what bit us and what to do differently" survives, and a fresh builder writes the real app cleanly from that single page.
- **Why it could beat today's way:** Replaces guessing in a long brief with real empirical discovery — catching surprises like external-tool quirks before the real architecture is even drawn.
- **How it would most likely fail:** The quick spike may skip subtle edge cases and leave them out of the memo, or the fresh builder may misread the one-page lessons and introduce new bugs of its own.
- **Cost:** middle.

### 5. The Manual First
*(Independent and `ideas-conductor.md`)*
- **How it works:** Before any architecture or code, write the finished user manual with drawn screens, exact daily workflows, and a short troubleshooting page. The user approves only that readable manual, builders treat it as a literal contract, and at the end a checker walks through every single sentence on the live app to prove every word is true.
- **Why it could beat today's way:** Anchors the entire build in human language and real workflows, exposing clunky multi-click flows long before code exists without drowning the user in technical specs.
- **How it would most likely fail:** A user manual naturally leaves out under-the-hood hazards (locks, crashes, broken files, concurrency), so builders may cut corners behind the curtain.
- **Cost:** low.

### 6. Examples Only
*(From `ideas-conductor.md`)*
- **How it works:** No prose describes the app at all. The entire specification is a deck of concrete before-and-after examples — "given this starting state and this input or click, here is the exact output and screen" — and the builder must induce the general rules behind them, graded against held-out examples at the end.
- **Why it could beat today's way:** Eliminates vague wording and misread briefs completely; examples are unambiguous, fast to read, and double immediately as executable checks.
- **How it would most likely fail:** The builder can overfit to the shown examples and miss unshown edge cases, or fail to infer the overall feel and cohesion of the app from isolated snapshots.
- **Cost:** low.

### 7. Messy Data Zoo First
- **How it works:** Start neither with text nor screens, but by building a concrete zoo of ugly, realistic sample files and histories (empty files, broken JSON, weird Unicode, huge inputs, half-written saves, Windows paths with spaces). Every function and screen is written from day one to survive and present that zoo cleanly, and every check runs the live app against it.
- **Why it could beat today's way:** Directly attacks the exact class of bugs dominating the catch log (broken files, weird numbers, encodings, paths, empty states) on step one instead of late group fixes.
- **How it would most likely fail:** Produces a rock-solid tank that handles ugly files gracefully yet can feel dull, technical, or awkward to use.
- **Cost:** low.

---

## Group 2: Executable truth and mechanical checks (no prose briefs)

### 8. Tests as the Only Spec
- **How it works:** Drop `PLAN.md` and prose briefs completely. One model family turns the user's short promise list straight into a locked, runnable test suite (CLI, HTTP, UI flows, and edge cases); the other family receives only those failing tests and builds whatever clean architecture makes them pass, followed by a brief UX polish pass.
- **Why it could beat today's way:** Kills spec-vs-test drift and long brief writing at once, forcing every requirement to be crisp and runnable before a single line of app code is written.
- **How it would most likely fail:** Tests can accidentally over-pin internals or omit everything hard to assert (layout feel, clear wording, visual calm), producing an app that passes every test yet feels robotic.
- **Cost:** low.

### 9. The Slow Twin
*(From `ideas-conductor.md`)*
- **How it works:** First write a tiny, slow, dead-simple, obviously-correct version of the app's core rules in ~50–100 lines with no UI and no optimizations. Then build the real app and run thousands of random inputs and action sequences through both; wherever the real app disagrees with the slow twin, a bug is caught instantly at zero token cost.
- **Why it could beat today's way:** Replaces expensive LLM code reviews with a ruthless, token-free mathematical oracle that catches subtle state, ordering, and boundary bugs humans and models overlook.
- **How it would most likely fail:** Hard to write a clean slow twin for visual, timing-heavy, or subjective apps, and it says nothing about whether the UI is pleasant or easy to understand.
- **Cost:** low.

### 10. State-Machine Skeleton
- **How it works:** Express the whole app first as a compact ~50-line table of screens/states, user actions, stored shapes, and failure or offline paths. A program checks the table mechanically for dead ends, unreachable states, and unhandled errors before coding begins, generates route and test skeletons from it, and a builder fills in the handlers.
- **Why it could beat today's way:** Catches missing error paths, race states, and half-finished failure modes in seconds for almost zero quota, without writing bloated prose briefs.
- **How it would most likely fail:** Can feel stiff for creative or free-form apps, boxing the builder into an early state diagram that didn't anticipate a smoother interaction.
- **Cost:** low.

### 11. Mutation-Hardened Build
- **How it works:** A fast builder writes the app and its tests normally. Then a zero-token mutator automatically injects dozens of small bugs into the app (flips `<` to `<=`, drops error handlers, skips locks, empties filters) and checks whether the test suite notices; only surviving mutants go back to a model to tighten tests and fix exposed holes.
- **Why it could beat today's way:** Directly destroys "green tests that prove nothing" with a mechanical measurement instead of paying a strong model to guess what tests missed.
- **How it would most likely fail:** Slow on large suites, noisy when harmless mutants survive, and blind to visual appeal or whether a feature was misunderstood from the start.
- **Cost:** middle.

### 12. Mystery Shopper (Code-Blind Live Check)
- **How it works:** After a fast builder produces a working app, the checker (the other model family) is forbidden from reading source code. Instead it starts the real app in a real browser, desktop, or terminal, tries real user tasks, corrupts files, kills processes mid-save, inspects screenshots, and files bug and UX reports purely from lived experience.
- **Why it could beat today's way:** Matches the discovery that real runs catch in minutes what code reading and mocks miss, while simultaneously grading real usability and visual polish.
- **How it would most likely fail:** Misses quiet under-the-hood bugs that don't surface in normal interaction (rare races, subtle corruption, hidden leaks) unless paired with basic static checks.
- **Cost:** middle.

### 13. Pre-Mortem First
*(Independent and `ideas-conductor.md`)*
- **How it works:** Before anything is designed or built, the other model family writes a sharp postmortem from a month in the future: ten concrete ways this app failed, lost data, or drove the user crazy. Every design decision and test is then built backward specifically to make those ten failures impossible, keeping everything else as simple as possible.
- **Why it could beat today's way:** Focuses tokens and design energy straight onto catastrophic failure modes and daily UX annoyances instead of spending pages specifying obvious happy-path details.
- **How it would most likely fail:** Can turn overly defensive — producing a safe bunker that never crashes yet feels plain and uninspired.
- **Cost:** low.

---

## Group 3: Competition, adversaries, and evolution

### 14. Blind Twins
*(Independent and `ideas-conductor.md`)*
- **How it works:** Claude and Gemini each build the whole app independently from the same short promise list without ever seeing each other's code. A referee runs each family's test suite against the *other* family's app and compares outputs on shared inputs; wherever the two disagree, one has a bug or the idea is unclear, and only those disagreements are resolved — keeping the stronger app with the best fixes grafted in.
- **Why it could beat today's way:** Turns differing model blind spots into an automatic bug detector via cross-testing, while also giving two complete design takes so the better architecture wins.
- **How it would most likely fail:** Pays double build cost up front, and grafting fixes between two very different codebases can get messy if the referee tries to blend too much.
- **Cost:** high.

### 15. Builder Against Breaker
*(Independent and `ideas-conductor.md`)*
- **How it works:** No planner, no briefs, and no prose reviews. Blue (one model family) builds the app from the promises; Red (the other family) scores points *only* by writing runnable failing tests, fuzzers, or live-app exploits that break Blue's running app. They alternate in short rounds until Red spends two rounds unable to break anything new.
- **Why it could beat today's way:** Replaces vague review prose and late group fixes with undeniable, runnable counterexamples caught right as code is written, automatically building a tough regression suite.
- **How it would most likely fail:** Red can obsess over exotic technical traps while ignoring whether the app is actually pleasant or solves the spirit of the idea, and uncapped rounds can burn quota.
- **Cost:** middle.

### 16. Breeding (Darwinian Generations)
*(Independent and `ideas-conductor.md`)*
- **How it works:** Cheap models generate five or six small, varied drafts of the app with no central planner (varying layout, data shape, and angle). Automated checks plus a fast UX critic score them, cull the bottom half, and crossbreed the best two — feeding each the other's strongest ideas and failures — for two or three generations before a final polish pass.
- **Why it could beat today's way:** True recrystallization: escapes the rut of a single linear plan and can stumble onto a surprisingly clean, creative design no single planner would choose upfront.
- **How it would most likely fail:** High quota burn across generations, and automated scoring can accidentally reward flashy or shallow drafts over deep correctness.
- **Cost:** high.

### 17. The Bidders (Quota Auction)
*(From `ideas-conductor.md`)*
- **How it works:** Three models (or model-and-strategy pairs) each pitch a short approach to the app along with a fixed price in quota. The best offer wins and builds; any quota it spends above its bid — including every fix after checking — counts against its credibility in future auctions.
- **Why it could beat today's way:** Creates real economic pressure for lean, honest plans and right-sized models instead of paying the same heavy ceremony for easy and hard work alike.
- **How it would most likely fail:** Bidders can lowball to win and cut corners on quality or edge cases, and the reputation loop needs many apps before it calibrates well.
- **Cost:** low.

### 18. Stigmergic Swarm (Ant Colony)
- **How it works:** No central boss, no step list, and no briefs. Small specialist agents (Layout, Data, Edge-Cases, Simplifier, Tester) wake up in turns, read only the live app folder, current test results, and short "scent markers" (TODOs or UX gripes) left by earlier agents, make one small improvement, and stop once no agent finds a marker worth touching.
- **Why it could beat today's way:** Naturally handles cross-cutting polish and resilience without a brittle master plan, letting specialists notice things a generalist planner overlooks.
- **How it would most likely fail:** Circular edits (one agent adds a helpful touch, another simplifies it away), weak overall cohesion, and high token cost without strict stopping rules.
- **Cost:** high.

---

## Group 4: Different build shapes and craft rhythms

### 19. One Breath (Single Continuous Craftsman)
*(Independent and `ideas-conductor.md`)*
- **How it works:** One strong model gets the idea, the promises, and the real environment, and builds the entire app in a single continuous session — no briefs, no step splits, no cold-start re-reading. Only once the full app runs and passes its own checks does the other model family run one thorough end-to-end audit and fix pass.
- **Why it could beat today's way:** Eliminates almost all process overhead (briefs, handoffs, and cold starts that ate millions of tokens in G3) while keeping one coherent mind across the whole app.
- **How it would most likely fail:** On larger apps, context gets crowded and the single builder develops tunnel vision around an early mistake that is expensive to untangle at the end.
- **Cost:** low.

### 20. Ping-Pong Relay
- **How it works:** Instead of one family building a whole group and the other checking it late, Claude and Gemini trade the keyboard every tiny slice: Model A writes one failing test for the next small behavior, Model B writes minimal code to pass it and adds the next failing test, and so on until all promises are green.
- **Why it could beat today's way:** Cross-family checking happens continuously in real time rather than after five steps have baked in a wrong assumption, slashing late rework.
- **How it would most likely fail:** Constant handoffs between two models can cause stylistic whiplash ("two cooks fighting over the pot") and extra context-loading cost if slices are too small.
- **Cost:** middle.

### 21. Headless Core, Swappable Skins
- **How it works:** Build the entire app first as a pure, zero-UI engine plus a tiny CLI that tests in milliseconds and gets hammered cheaply by edge-case tests and cross-family checks. Only once the core is rock-solid does a dedicated UI/craft pass (potentially the model family best at visuals) wrap a joyful skin around it — even offering two distinct skins over the same verified engine.
- **Why it could beat today's way:** Separates strict correctness (where engineering rigor shines) from visual delight (where creative freedom shines), so UI polish never risks corrupting data or logic.
- **How it would most likely fail:** Can produce a "database form dressed up as an app" if the core commands were shaped around storage rather than natural human workflows.
- **Cost:** low.

### 22. Apprentice + Watchmaker's Loupe (Regenerate, Never Patch)
- **How it works:** Invert where quota is spent: a fast, cheap model blasts out a working app from a one-page prompt in minutes, while strong-model quota goes almost entirely into ruthless live and automated verification. Whenever a module has more than two serious bugs, nobody patches it — it is deleted and regenerated clean from the exact failure list.
- **Why it could beat today's way:** Exploits the huge cost gap between fast and strong models and avoids the messy patch-on-patch rot that makes group fixes so expensive.
- **How it would most likely fail:** Cheap models can repeat the same structural blind spot across regenerations if the failure diagnosis does not pinpoint the root cause.
- **Cost:** low.

### 23. Simulated Annealing (Hot, Then Cold)
- **How it works:** Start "hot": cheap, high-creativity exploration that freely rewrites layouts, workflows, and data models with zero strict typing or ceremony until the app genuinely clicks. Then "cool" in stages — lock the UX, lock interfaces, switch on strict type and static checks, and finish with cold, mechanical, tiny surgical bug fixes.
- **Why it could beat today's way:** Today's recipe runs "cold" from step one (strict types, sealed tests, rigid briefs before the idea is explored), freezing early flaws in place; heating first lets a much better shape form before hardening.
- **How it would most likely fail:** Hard to time the cooling — staying hot too long burns quota on churn, while cooling too early locks in the same flaws as today's recipe.
- **Cost:** middle.

### 24. Bonsai & Compression Ratchet (Overgrow, Then Shrink)
*(Independent, combined with "Smaller every time" from `ideas-conductor.md`)*
- **How it works:** First let a creative builder deliberately overgrow the app — adding helpful touches, shortcuts, and bold ideas freely so nothing good is missed. Then run a strict subtraction pass by the other model family whose rule is a compression ratchet: every round must cut UI clutter, merge awkward flows, and shrink code size while keeping all tests green, until nothing more can be removed without losing value.
- **Why it could beat today's way:** Separates generous invention from ruthless editing — the way great writers and designers reach apps that feel both unexpectedly thoughtful and effortlessly clean.
- **How it would most likely fail:** Spends extra tokens writing code meant to be thrown away, and an over-eager pruner can trim a subtle useful touch if tests don't guard it.
- **Cost:** middle.

---

## Group 5: Memory across apps, the user's role, and open-ended growth

### 25. Only From Parts (Curated LEGO Shelf)
*(Independent and `ideas-conductor.md`)*
- **How it works:** Maintain a personal shelf of pre-tested, battle-hardened building blocks (Windows-safe atomic files, locks, offline queues, settings stores, layout shells). New app code may only wire shelf parts together with the app's unique heart; if a general part is missing, it is built and tested for the shelf rather than buried inside the app.
- **Why it could beat today's way:** Wipes out whole families of repeating plumbing bugs across every future app and lets almost all quota go toward what makes each app special.
- **How it would most likely fail:** Little advantage on the very first app before the shelf exists, and an overgrown shelf can turn into a straitjacket that makes every app feel cookie-cutter.
- **Cost:** low.

### 26. Field Guide + Real Probes First
- **How it works:** Before writing app code, run 60-second *real* probes against every external tool, OS quirk, or browser behavior the app touches (so mocks never lie). Then run a lean two-stage build (fast build → live cross-family audit) steered by a compact two-page "Field Guide of Scar Tissue & Delight" distilled automatically after every app from failures, usage logs, and blind user ratings.
- **Why it could beat today's way:** Combines real-world grounding upfront with compounding craft memory across apps, getting smarter and better aligned with the user's taste without heavy per-app bureaucracy.
- **How it would most likely fail:** Thin payoff on app one before memory builds up, and stale rules in the field guide can bias future apps if old scars aren't retired when models improve.
- **Cost:** low.

### 27. Two Doors
*(From `ideas-conductor.md`)*
- **How it works:** Never ask the user a question in words and never show a proposal or guide book. Whenever the build hits a real choice (layout style, workflow, interaction), it builds two tiny working versions — Door A and Door B — and the user simply clicks the one that feels better.
- **Why it could beat today's way:** Zero reading fatigue and zero misunderstandings from prose; every decision is grounded in real look-and-feel, directly boosting "a pleasure to use."
- **How it would most likely fail:** Building two working options at multiple forks multiplies quota, and asking too many times turns into click fatigue instead of reading fatigue.
- **Cost:** high.

### 28. Invented Users & Taste Twin
*(Independent and `ideas-conductor.md`)*
- **How it works:** Build four simulated users — one modeled closely on the real user's past picks, chats, and usage logs, plus three contrasting habits (impatient first-timer, keyboard power user, clumsy breaker). After each build pass they actually *use* the running app and complain; their complaints are the *only* work list, and the real user sees the app only once all four are satisfied.
- **Why it could beat today's way:** Directly targets "know what the user wants, predict what they would like, ask only when needed" while catching real UX friction and bugs with near-zero human interruptions.
- **How it would most likely fail:** Overfitting to past likes can turn the Taste Twin into a caricature (repeating old gimmicks everywhere), or the simulated personas can bicker in circles and bloat the app.
- **Cost:** middle.

### 29. Zero-Touch Surprise Box
- **How it works:** Never stop for the user between the raw idea and the finished app. Using the user's taste profile, the pipeline makes bold, opinionated product calls, builds, cross-checks, and polishes completely overnight, then hands over the working app with a one-page "4 Big Calls I Made" card where each call has a one-click flip to the alternative.
- **Why it could beat today's way:** Zero user interruptions — ideal for overnight idle quota, where waking up to a finished, surprisingly thoughtful app with easy undo flips beats waking up to approval forms.
- **How it would most likely fail:** High risk of building the wrong interpretation of an ambiguous idea, turning "zero stops" into a full rebuild if the core guess missed.
- **Cost:** middle.

### 30. A Better One Each Night
*(From `ideas-conductor.md`)*
- **How it works:** Start with the barest app that launches and does one real thing. From then on there is no plan and no finish line: each idle run inspects the live app, picks the single highest-value improvement it sees (a feature, a fix, a delight, or a cleanup), leaves all tests green, and stops only when the user says "enough."
- **Why it could beat today's way:** Fits an idle-quota scheduler like a glove — zero upfront planning cost, always shippable at any moment, and able to surprise the user with organic polish they didn't know to ask for.
- **How it would most likely fail:** Can drift sideways into random gimmicks or hit an architectural ceiling without an overall shape, leaving core promises half-finished while polishing trivial corners.
- **Cost:** middle.

---

## Recommended 8 for the competition

These eight were chosen to sit as far apart from each other as possible — varying source of truth, build order,
number of builders, how bugs are found, how the user is involved, and quota cost — while every one is cleanly
testable on three small test apps and directly attacks today's highest-strain failure points.

| # | Idea | Cost | Why it belongs in the 8 |
|---|---|---|---|
| **19** | **One Breath** | low | The ultimate low-ceremony baseline: tests whether one continuous strong model with zero briefs and one final check beats today's multi-step bureaucracy at a fraction of the quota. |
| **4** | **Build It, Burn It** | middle | Directly attacks the #1 strain point (23/52 mistakes from briefs written in the dark): replaces upfront speculation with a throwaway real spike, then builds clean from one page of lived lessons. |
| **1** | **Clickable Shell First** | middle | Flips build order completely (outside-in, UI first) and tests whether a live fake shell plus user click tracking beats text specs on "useful" and "a pleasure to use." |
| **9** | **The Slow Twin** | low | Pure zero-token correctness: tests whether a tiny, naive reference model plus thousands of random differential inputs catches more hidden bugs than LLM reviews and hand-written acceptance tests. |
| **15** | **Builder Against Breaker** | middle | Adversarial co-evolution: replaces passive prose reviews and late group fixes with runnable live exploits from the other model family, round by round. |
| **14** | **Blind Twins** | high | Parallel cross-family divergence: Claude and Gemini build in total isolation and cross-test each other's apps, testing whether spending high quota up front wipes out single-track blind spots. |
| **28** | **Invented Users & Taste Twin** | middle | Empathy and live black-box use with minimal user interruption: four simulated personas (one modeled on the user) actually run the app and drive all work from lived complaints. |
| **24** | **Bonsai & Compression Ratchet** | middle | The only subtraction-driven pipeline: deliberately overgrows creative touches first, then forces a strict shrink-and-simplify ratchet to test whether editorial subtraction produces the cleanest, most delightful apps. |
