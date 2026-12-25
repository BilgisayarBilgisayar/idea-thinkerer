# Thirty ways from an idea to a finished app

Claude (Opus 5.6), 2026-12-25, for the competition in `START.md`. You pick eight. Nothing is built before that.

Numbers 1 to 30 were written before `ideas-conductor.md` was opened; 31 to 34 are what was really different there. Everything up to the
last section was written before `IDEAS-GEMINI.md` was opened. The last section compares the two lists and changes one of the eight.

**Cost** is a guess, against today's recipe on the same small app: low is clearly less, middle about the same, high clearly more.

## A. The user shows instead of telling

1. **Sketch artist** (cost: low)
   - **How:** As with a police sketch, you see four very different drawings of the app and say "closest to this one, but the list is
     wrong". After three rounds the last drawing is the only plan. One builder makes it real, and a program compares the pictures.
   - **Why it could win:** You see what is wrong faster than you can describe what is right, and there is no text to misread.
   - **How it fails:** A picture says nothing about what happens behind it. The app looks right and loses data.
2. **Fitting** (cost: low in quota, high in your time)
   - **How:** As at a tailor's, there is a rough but real app as early as possible. You try it on, point at what pinches, and it is
     changed; three or four fittings. Nothing is written down beforehand.
   - **Why it could win:** Your hands decide, not your description.
   - **How it fails:** It needs you the most, and whatever you didn't happen to try stays broken.
3. **Watch once** (cost: low)
   - **How:** You do the job once by hand, the way you do it now, while a program records it. The recording is the order: the app has
     to get from the same start to the same result with less work.
   - **Why it could win:** What people do and what they say they do differ. This takes what you do.
   - **How it fails:** One time isn't every case, and for something new there is nothing to record.
4. **Play the app first** (cost: low)
   - **How:** Before any code, a model plays the app in a chat: you type "add milk", it answers as the app would. The app is then
     written from these recordings, and they are played again as its tests.
   - **Why it could win:** What you expect comes out before anything is built, and the tests come free.
   - **How it fails:** The model is cleverer than the app can be, so the play promises things that code can't keep.

## B. The system guesses what you want

5. **Five guesses** (cost: low)
   - **How:** Five cheap runs each write, alone, what they think the app should do. Where all five agree, nobody asks you. Where they
     differ, your idea is really unclear, and only those points come to you as a few quick choices. Then one builder builds.
   - **Why it could win:** Questions land exactly where today's brief would have guessed without telling anyone.
   - **How it fails:** All five guess the same wrong thing, and nobody asks.
6. **Understudy** (cost: low)
   - **How:** A model plays you, from a page about you that you approved. It answers every question of the build and says how sure it
     is. You get only the unsure ones, and at the end you correct its answers, so it knows you better the next time.
   - **Why it could win:** It practises the thing v2 is for: predicting you.
   - **How it fails:** It turns into a polite average person, and is sure of itself when it is wrong.
7. **Thirty days in one night** (cost: middle)
   - **How:** A quick first version, then a pretend user lives with it for thirty pretend days: enters things, makes mistakes, forgets a
     week, reaches the end of the month. Every few days the builder reads what was slow, unused or broken, and changes the app.
   - **Why it could win:** It finds what only shows with use, such as full lists and too many clicks. Your real use log can take the
     pretend user's place later.
   - **How it fails:** The pretend user is patient and tidy, and the app grows to fit someone who doesn't exist.
8. **Too much, then cut** (cost: high)
   - **How:** As with a block of marble, the app is first built roughly with everything anyone could want. You go through it once and
     strike things out. What is struck out is removed, and the rest is polished.
   - **Why it could win:** Saying no is easier than thinking of everything, and you meet things you would never have asked for.
   - **How it fails:** Much is built for the bin, and stumps of it stay in the code.

## C. Something other than a written plan is the truth

9. **A week on paper** (cost: low)
   - **How:** No rules, only a made-up week filled in: what was entered, and what the screen and the file show after it. You check the
     examples. The builder makes the app that gives exactly these, and a program compares.
   - **Why it could win:** An example can't be vague, and you can see a wrong one at a glance.
   - **How it fails:** The app fits the examples and not the rule behind them.
10. **Laws** (cost: low)
    - **How:** A short list of what must always hold: "undo brings back exactly what was there", "closing at any moment loses nothing".
      A program then does thousands of random things in the app and looks for a broken law.
    - **Why it could win:** A huge number of checks without tokens, in orders nobody would think of.
    - **How it fails:** An app can keep every law and be useless. There is no law for a pleasure to use.
11. **Frame first** (cost: low to middle)
    - **How:** As in a barn raising, one strong run writes the skeleton of the whole app in real code: every file and every function
      with what goes in and out, but empty. It already starts. Small cheap builders then fill the holes, several at once, each seeing
      only its own.
    - **Why it could win:** A program can check a plan written as code: it can't name something that doesn't exist. Today's briefs did,
      and 23 of the 52 mistakes of 2026-12-25 came from them.
    - **How it fails:** The skeleton has the wrong shape, every filled hole is wasted, and nobody saw the whole.
12. **Only the text is repaired** (cost: middle)
    - **How:** A text of a few pages is the app; the code is made from it in one go, like a print. When something is wrong, the text is
      corrected, the code is thrown away and printed again. Nobody ever edits code.
    - **Why it could win:** Mistakes are mended where they start, and a newer model can print the app again any day.
    - **How it fails:** Every print is a little different, so what worked yesterday breaks today.
13. **Treadmill** (cost: low)
    - **How:** A strong run writes only a long exam that a program marks. The cheapest builder then gets the same short order again and
      again, each time with an empty memory, seeing only the app and a page of notes, until the exam is passed.
    - **Why it could win:** No brief, no reports, no long memory to get muddled, and nearly all the work on the cheapest model.
    - **How it fails:** It learns to pass the exam and nothing else, or walks in circles before the last hard question.

## D. A different order

14. **Film set** (cost: low to middle)
    - **How:** First the whole app as a front: every screen and button works, with made-up data behind it. You click through once and say
      yes. Then each fake is replaced by the real thing, one at a time, in an app that always runs. Each real part has to do what its
      fake did.
    - **Why it could win:** You see the app before it has cost much, in one visit, and the fake is the test.
    - **How it fails:** The front hides the hard parts until late.
15. **Worst first** (cost: middle)
    - **How:** The build starts with the three things most likely to kill the app, each tried alone in a throwaway trial against the real
      programs and files. Only what the trials showed goes into the app. The easy rest comes last.
    - **Why it could win:** The first real check of v2 found in minutes what no test or reading had.
    - **How it fails:** In a simple app nothing is hard and the trials are wasted, or the pieces don't fit together.
16. **Three times from nothing** (cost: middle)
    - **How:** The whole app is built quickly, used, and deleted. Only one page of lessons stays. The same again, and the third one is
      kept.
    - **Why it could win:** By the second time it is clear what the app is, and no patch survives.
    - **How it fails:** Each round brings new mistakes instead of fewer, and good things are lost with the bad.
17. **New grains** (cost: middle)
    - **How:** Your picture of metal. After a quick first build, a program measures the strain in every part: failed checks, the
      builder's own doubts, how often it was changed. The most strained parts are deleted, not mended, and grown anew between their
      healthy neighbours, until no part is over the limit.
    - **Why it could win:** Fixes cost about a third of the steps today and keep the wrong shape. In G3 the builders had doubted 4 of the
      7 worst places themselves.
    - **How it fails:** The strain sits in the shape of the whole, and every new part bends the same way.
18. **One perfect brick** (cost: low)
    - **How:** The strong model builds one small slice, from the button to the saved file, as well as it can. The other family checks that
      slice. Cheap builders then make all the others after its example: "like this one, but for ...".
    - **Why it could win:** An example is understood better than pages of rules, and the dear model is needed once.
    - **How it fails:** A flaw in the first brick is in every brick, and what isn't like it is forced into its shape.

## E. Several heads, or heads that know different things

19. **Blind twins** (cost: middle to high)
    - **How:** Claude and Gemini each build the whole app from the same promises and never see each other's. A program does the same things
      in both. Where they differ, one is wrong or a promise was unclear, and only those places are looked at. The better twin goes on.
    - **Why it could win:** It finds mistakes, unclear promises among them, without anyone writing tests or reading all the code.
    - **How it fails:** Both make the same mistake, or they differ in a hundred harmless ways.
20. **Litter** (cost: high)
    - **How:** Evolution. Six cheap builds of the whole app, each told to care about something else: fast, playful, plain, keyboard only.
      A program and a pretend user choose the best two, and the next litter takes the best of both. Three generations.
    - **Why it could win:** A wide search finds what no single builder would think of, and keeps its lucky hits.
    - **How it fails:** The marks favour what is easy to measure, and mixing two apps breaks both.
21. **Eyes and hands** (cost: middle)
    - **How:** One model sees only the running app, as you would: the picture, the mouse, the keyboard. The other sees only the code. Eyes
      says what is wrong, Hands changes it, until Eyes has nothing left to say.
    - **Why it could win:** Good-looking code and confident reports can't fool the judge. It finds what you would find.
    - **How it fails:** Eyes misses what isn't on the screen, such as data that is lost later.
22. **Ants** (cost: middle)
    - **How:** No plan and no leader. Many very short cheap runs: each lands somewhere in the app, does the most useful small thing it sees
      there, and leaves a mark for the next ("unfinished", "smells wrong"). A program sends runs to where the marks are thickest.
    - **Why it could win:** No run has to understand everything, and there is no plan that can be wrong.
    - **How it fails:** An anthill instead of a house: busy everywhere, and nothing fits together.

## F. Another idea of "finished"

23. **Ping-pong** (cost: low to middle)
    - **How:** The app goes back and forth between Claude and Gemini. Whoever has it may change anything as long as the tests stay green,
      and nobody writes findings or reports. It is finished when one gives it back unchanged.
    - **Why it could win:** Check, fix and check of the fix become one thing.
    - **How it fails:** A quarrel about taste that never ends.
24. **Burglar** (cost: middle)
    - **How:** One builds, the other only breaks in: it wins for every real input that crashes the app or loses something, and each
      break-in becomes a test for good. A program has also planted faults in secret. The share of those that the burglar finds says
      roughly how many real ones are left, and so when to stop.
    - **Why it could win:** Mistakes are shown, not argued about, and "finished" becomes a number.
    - **How it fails:** A fortress that nobody enjoys, and nobody notices what is missing.
25. **Echo** (cost: low)
    - **How:** Someone who doesn't know your idea uses the app and writes down what it is, whom it is for and what it can't do. That is laid
      beside your idea, and the differences go back to the builder. It is finished when the stranger describes what you asked for.
    - **Why it could win:** It catches the largest mistake: the wrong thing, neatly built.
    - **How it fails:** A description is too coarse to show small mistakes.

## G. Hardly any process, or one that changes itself

26. **One sitting** (cost: low)
    - **How:** One strong model, your idea, one session. No plan to approve, no brief, no other checker. It builds, starts and uses the app
      itself, and stops when it is content.
    - **Why it could win:** Nothing gets lost between heads. It also shows what all the rest is worth.
    - **How it fails:** It believes itself, and the mistakes it can't see stay.
27. **Smallest thing that does it** (cost: low)
    - **How:** First the question whether it has to be an app: a ready tool or a short script, then a single page, then an app that stores
      things. It climbs only when a promise can't be kept one step lower. At the end code is taken away until a check fails.
    - **Why it could win:** What isn't there can't break, and is easy to change.
    - **How it fails:** It does the minimum, and feels like it.
28. **Box of parts** (cost: high for the first app, low later)
    - **How:** The app is put together from finished, well tested parts: a list, a calendar, saving, undo, search. Models write only the
      glue. What is missing is built as a new part and goes into the box.
    - **Why it could win:** Every app makes the next one cheaper and safer.
    - **How it fails:** All apps look alike. In this competition the box starts empty, so three apps can't show its strength.
29. **Graft** (cost: middle)
    - **How:** It looks for the nearest finished app whose licence allows it, and changes that one until it is yours: cuts away, adds,
      reshapes.
    - **Why it could win:** Years of other people's corrections come with it.
    - **How it fails:** More reading of strange code than building, and it brings packages nobody planned.
30. **Made to measure** (cost: that of the way it writes, plus a little)
    - **How:** Before each build a run reads the idea and the records of all earlier builds, and writes a way of building for this app alone.
    - **Why it could win:** A timer and a statistics tool don't need the same way, and the pipeline improves by itself.
    - **How it fails:** With so few builds to learn from it only guesses, and nothing can be compared.

## H. Really different in the earlier session's list

31. **Slow twin** (cost: low to middle)
    - **How:** First a tiny, slow version of the app's rules, without a screen, so simple that it is obviously right. The real app then
      has to give the same answers as this one on thousands of random inputs.
    - **Why it could win:** A program always knows the right answer, at no tokens.
    - **How it fails:** It covers only rules and sums. For an app that is mostly screen there is nothing to compare.
32. **Two doors** (cost: middle to high)
    - **How:** At every real choice two working versions are shown, and you press the better one. No question is ever asked in words.
    - **Why it could win:** You judge things you can touch, and every press teaches v2 your taste.
    - **How it fails:** Everything at a choice is built twice, you are needed often, and early presses close off better ways.
33. **Manual first** (cost: middle)
    - **How:** The user's manual is written with drawn screens as if the app existed. The app is finished when every sentence in it is true,
      and each sentence is tried.
    - **Why it could win:** One text serves you, the builder and the checker.
    - **How it fails:** It is the closest of all to today's guide book, so it may settle back into today's recipe.
34. **Bidders** (cost: middle)
    - **How:** Three models each offer a plan with a price in quota. The best offer builds, and what it needs over its price counts against
      its next offer.
    - **Why it could win:** It is the only way here that pushes on cost itself.
    - **How it fails:** Models are bad at guessing their own price, and a cheap offer wins with a poor plan.

The other twelve of that list run almost like one of the thirty: One breath (26), Build it, burn it (16), Breeding (20), Builder against
breaker (24), Invented users (7), Blind twins (19), Only from parts (28), A better one each night (22), The clickable fake (14), Smaller
every time (27), Examples only (9), The postmortem first (15).

## The eight I recommend

Each of them has another answer to the question "how do we know what is right?". Two that share an answer would teach us the same thing
twice.

| | Way | What says what is right | Why it is in |
|---|---|---|---|
| 26 | One sitting | one head | shows what all process together is worth; if it wins, much can go |
| 5 | Five guesses | what five readings agree on, and you for the rest | the cheapest try at "ask only where it is needed" |
| 14 | Film set | a front you clicked through | you see the app first, and in one visit |
| 11 | Frame first | a skeleton that a program checks | aims at the briefs, where most mistakes came from |
| 13 | Treadmill | an exam | nearly everything on the cheapest model, without memory |
| 19 | Blind twins | two families that agree | finds mistakes without anyone looking for them |
| 17 | New grains | the strain in the code | the only one that deletes instead of mending |
| 7 | Thirty days in one night | use | the only one where time passes, and it leads to the use log |

**Next in line:** Burglar (24), if you want one more way of finding mistakes; it lost its place because Thirty days also finds them by using
the app. Then Two doors (32), if you don't mind being needed often, and Litter (20), if cost doesn't matter.

**Not for this competition:** Box of parts (28) and Made to measure (30) get better with every app, which three apps can't show.

## Two things to settle before the first build

1. **The ways that find out what you want need something to find out.** If every builder gets the full list of promises, Five guesses and
   Film set can't win anything. Proposed: a build starts from two or three sentences, as a real idea does. What you really want stands on
   an answer sheet that no builder sees. A way learns only what it asks for, and each question is counted. The answer sheet also answers in
   your place in round 1, so that your marks at the end stay blind.
2. **The estimate looks too low.** Round 1 is 18 builds (nine ways, two apps), round 3 is 27 (three ways, three apps, three builds), and
   round 2 about ten. That is about 55 builds. In three full windows each could use about 5% of a window, and one single step of today's
   recipe is estimated at 4 to 10%. The first two builds will show it; cutting round 3 to two builds each would save nine.

## Together with Gemini's list

Written after both lists were finished. G numbers are those of `IDEAS-GEMINI.md`.

**The same, or nearly:** 1 = G3, 2 = G2, 7 = G28, 8 = G24, 9 = G6, 13 = G8 (without the empty memory), 14 = G1, 16 = G4, 17 = G22, 19 = G14,
20 = G16, 21 = G12, 22 = G18, 23 = G20 (by small slices instead of the whole app), 24 = G15, 26 = G19, 28 = G25, 31 = G9, 32 = G27, 33 = G5,
34 = G17.

**Only in Gemini's:** G7 Messy data zoo, G10 State table, G11 Planted bugs, G21 Core first, G23 Hot, then cold, G26 Field guide, G29 Surprise
box. G13 (The postmortem first) and G30 (A better one each night) are from the earlier session's list; this list folded them into 15 and 22.

**Only here:** 3, 4, 5, 6, 10, 11, 12, 15, 18, 25, 27, 29, 30.

That makes 43 different ways.

**Both recommend:** One sitting (26), Film set (14), Blind twins (19), and a pretend user who lives with the app (7).
**Only Gemini:** Three times from nothing (16), Slow twin (31), Burglar (24), Too much, then cut (8).
**Only this list:** Five guesses (5), Frame first (11), Treadmill (13), New grains (17).

**The eight I recommend now:** 26, 14, 19, 7, 5, 11, 17 and 8. Too much, then cut takes the place of Treadmill. Gemini's list showed a gap in
mine: none of my eight tried to surprise you with something you would like, and that is half of what v2 is for. Treadmill goes because
its exam is close to the acceptance tests that today's recipe already has. For 8, Gemini's form is the better one: the other family does
the cutting, so you aren't needed. Next in line: Burglar (24), then Treadmill (13).
