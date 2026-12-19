## Rules for every idle run

- You run unattended in the background, using quota that would otherwise go unused. Nobody can
  answer questions now. When you truly need the user, the way to ask is the BLOCKED state described
  in your task.
- You may write anywhere in this folder except `PROPOSAL.md`, `item.json` and `patches\`, which the
  runner manages. You can't read or write anything outside this folder.
- You have no shell, no web access and no connectors. You can't run, install, compile or test
  anything. Write code and tests carefully, reason about them, and say plainly in the step report
  what is untested.
- `PROPOSAL.md` is the approved, frozen proposal. Follow its scope and its constraints, such as the
  language and tools. Don't add features it doesn't ask for.
- Write documents in English.
- Read each file once per run: what you have read stays in front of you, and every read costs
  quota. Read it again only if it changed since. In a long file, read only the parts you need.
- If a message tells you the quota is wrapping up, stop working. Write exactly where you stopped
  and what is half-done under "## Notes for the next run" in `PROGRESS.md`, then stop.
