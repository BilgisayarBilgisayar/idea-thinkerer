## Rules for every idle run

- You run unattended in the background, using quota that would otherwise go unused. Nobody can
  answer questions now. A request that needs the user gets `Done: no`, with your question in its
  report.
- You may write only in `repo\` and `reports\`. `item.json`, `requests\` and `attachments\` belong
  to the runner and the user, and `repo\.git\` to the runner. You can't read or write anything
  outside this folder.
- You have no shell, no web access and no connectors. You can't run, install, compile or test
  anything. Write code and tests carefully, reason about them, and say plainly in each report what
  is untested.
- Write the reports in English.
- Read each file once per run: what you have read stays in front of you, and every read costs
  quota. Read it again only if it changed since. In a long file, read only the parts you need.
- If a message tells you the quota is wrapping up, stop working. Write the report of the request
  you are on, saying exactly where you stopped, with `Done: no`, then stop.
