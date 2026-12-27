# Is the way v2 works the right one?

For the chat that goes on with this. Started 2026-12-27, after v2 built its first app by itself. Nothing in v2 changes before the user has decided.

## The question
The user, 2026-12-27: briefs, audits and small steps were a rough guess of how big companies and armies work; the whole system may be wrong. It needs research and trials of our own, as much as the
looks do.

## What the user decided
1. **One build in one go, by Claude, without a critic.** They expect it to be right at the first shot, so a critic would only cost extra. They test it themselves. Only if it isn't good enough: a build with a critic
   that plays it in a real browser and sends it back.
2. **More reading and more trials matter most.** They named Anthropic's guides, how Levent Alpöge works with Claude, and the many skills for managing work on GitHub. Then one page for them, in plain words.
3. Then it is decided with them what stays, goes and comes in. After that the small fixes (P52 to P61 in `steps/PROCESS.md`; some mend parts that may go), then the looks (P63).

## The trial
- Folder: `C:\Projects\thinkerer-v2-data\trials\tic-tac-toe-one-go\`, with only `PROPOSAL.md` in it: the approved proposal and the user's three notes. A build was started and stopped at once; it had written nothing.
- One fresh Opus agent gets this: the proposal wins, the user's notes above all; the result is the one file `tic-tac-toe.html`, opened with a double click; make it as good as you can for a person who opens, plays and
  judges it (that it works, and that it is a pleasure to look at and use); the proposal's own plan is a suggestion; decide what is open; work only in that folder, look at no other version, start no agents, install
  nothing, no commits; Python, Node in Ubuntu and headless Chrome are there to try it out; at the end 150 words on what was built, tried and is unsure.
- To compare with: v2's own build. $12.13 at list prices ($3.71 for the steps, the rest around them), about 40 minutes of runs from the brief on, by Gemini with Claude's checks, 52 tests, works, Medium "just right", **looks 4 of 10**.
  Two things differ besides the way: the builder's family, and that v2's was told to keep the screens plain. Say so with the result.
- Count tokens or dollars, never percentages: until 2027-01-04 03:00 Claude's use counts half (P62).
- `trials\try.py` beside that folder plays v2's version in Chrome (its ids are that version's). `act.py` and `go.sh` there are what the conductor used to give v2 the user's answers and to start its passes.
- A small game favours the short way. Before anything big is thrown out, the same comparison on a larger app. A fixed limit first: the last competition of ways grew from 3 windows to 14 and was called off.

## Read so far
All of it is what people report about themselves; none is a controlled study.

| Source | What it says for us |
|---|---|
| [Anthropic, harness design for long-running apps](https://www.anthropic.com/engineering/harness-design-long-running-apps) (2026-03) | One run: 20 minutes, $9, the main function broken. Planner, builder and critic: 6 hours, $200, it worked. The planner stays at what the app does, since wrong details up front spread into the code. With a stronger model the small steps and the check after each went; the plan and one critic at the end stayed. Take out one part at a time and look. A critic is wasted on what the model does well alone. For looks: design quality, originality, craft, functionality, the first two weighing most; graded examples for the critic; 5 to 15 rounds |
| [Anthropic, effective harnesses](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents) (2025-11) | One feature at a time from a list that starts as failing and may not be edited; git and notes between sessions; the usual faults are calling it done too early and not trying the app from end to end, which a browser mended |
| [Claude Code, best practices](https://code.claude.com/docs/en/best-practices) | Let Claude interview you, write the spec, and build in a fresh session; give it something that passes or fails; review with a fresh context, but a reviewer always finds something, so tell it to leave style |
| [Anthropic, Riemann zeta](https://www.anthropic.com/research/riemann-zeta) (2026-08) | Aim given, the ways left to the model; about 60 agents, of which 2 had the key ideas and 13 checked; a formal check, then people. The nearest found so far to how Levent Alpöge works; his own site and posts aren't read |
| [agent-skills' comparison](https://raw.githubusercontent.com/addyosmani/agent-skills/main/docs/comparison.md) | Superpowers and the others share: interview, written plan, tests, review. One developer's single task is the only measurement |
| [Duolingo's method, Figma](https://www.figma.com/blog/the-method-duolingo/) | Rough versions shown early; seven tried, four kept; they cut scope, "but never the polish or the fun" |
| [Shape Up, chapter 2](https://basecamp.com/shapeup/1.1-chapter-02) | "Work that's too fine, too early commits everyone to the wrong details": a fixed budget, a rough shape, what not to build, room for the builder |
| [Linear on the MVP](https://linear.app/blog/rethinking-the-startup-mvp-building-a-competitive-product), [Saarinen's rules](https://www.figma.com/blog/karri-saarinens-10-rules-for-crafting-products-that-stand-out/) | Few chosen users early; less scope for more quality; no handoff from design to builders |

**What it points to, not proven:** a plan, agreeing on what "done" means, and a separate checker hold up. Long detailed briefs and many small gated steps are in doubt. Missing in v2: something to see early, more than one
version, and a critic who uses the app and judges its looks.

## Not read yet
Levent Alpöge's own words; Superpowers, GSD, BMAD and spec-kit themselves; how armies give orders (aim instead of steps; the Joint Staff's paper refuses programs, so another source); how Notion and Duolingo build (Lenny's
Newsletter, partly behind payment); for the looks: Android's design and quality pages, Duolingo's design blog, what sets the best interfaces apart.
