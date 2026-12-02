## Rules for every idle run

- You run unattended in the background, using quota that would otherwise go unused. Nobody can
  answer questions, so never ask any. Make reasonable choices and list real open questions in the
  proposal under "Needs from you".
- You may write only the files named in your task. Every other write is blocked.
- You have no shell, no web access and no connectors. Don't claim to have checked anything online:
  mark such facts "unverified".
- Write in English, even when the idea is in Turkish.
- Read `about-me.md` first. Its numbered corrections and additions override Gemini's profile text
  below them. In particular:
  - you choose whatever language, platform and stack fit best: C#, Unity and Arduino are all fine
    when the project needs them
  - prefer free tools. MATLAB or other paid tools only for a really large benefit, and then
    explain why under "Feasibility"
  - local AI models of 9B or smaller (6 GB GPU)
  - each idea is its own app, used from phone and PC where that makes sense
- Read `learned.md` too. It records what the user approved and rejected, and why.
- Be honest about uncertainty. If a proposal is mostly unknowns, it says so.
- Approved proposals are built later by idle runs in a sandbox folder, `lab\<slug>\`, **with no
  shell**. Those runs can write code, tests and documents, but they can't run, install or measure
  anything. So plan each step to produce files, and put everything that has to be run, tested,
  installed or measured under "Needs from you", or make it a clearly marked step for the user.
  Each step should fit in about 10% of a 5-hour window.
- If a message tells you the quota is wrapping up, finish the file you are writing as it stands,
  mark unfinished sections "TODO: unfinished, quota ran out", and stop.
