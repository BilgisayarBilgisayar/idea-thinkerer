# Phase 0 findings

Date: 2026-12-01. CLI tested: 2.1.333, bundled with the VS Code extension. Every test was run by
the harness in this folder (`run_claude.py`), which removes `CLAUDECODE` and
`CLAUDE_CODE_ENTRYPOINT` so the runs look like ones the scheduler would start. Raw stream logs are
next to each test.

On 2026-12-14 this folder became `checks\`, with the Phase 2 and 3 results. The one-off scripts
whose answers are below (`run_claude.py`, `persist_test.py`, `t7_gate_check.py`, `t9_matlab.py`,
`ubuntu_matlab.sh`) were deleted then; they are in git history. The checks worth running again
stay: `t8_wsl_sandbox.py` and `t10_ubuntu_runs.py` (after a big Claude Code update) and
`t12_builds.py` (after the build tools change). The tools setups are in `runner\tools\`.

## Answers

| # | Question | Answer |
|---|---|---|
| 1 | Do headless runs report usage? | **Yes.** Once when a run starts, then again whenever the value changes. |
| 2 | What does a probe cost? | **Negligible:** about 3,900 tokens on Haiku, mostly a cached system prompt. |
| 3 | Do `--restricted` and `--settings` behave as the spec assumes? | **Yes, with two corrections** (project rules and skills, below). |
| 4 | Is there a working sandbox for shell commands? | **No** on Windows. **Yes inside WSL2** (test 8, 2026-12-09): runs report `sandbox_enabled: true` and rule 1 holds. |
| 5 | Does the heartbeat hook fire in VS Code sessions? | **Yes,** for all three events (confirmed 2026-12-02). |
| 6 | Can Task Scheduler start the runner hidden? | **Yes,** once the task is allowed to start on battery. |

Later tests, for build steps with commands (`SPEC.md` sections 6 and 8):

| # | Question | Answer |
|---|---|---|
| 8 | Does Claude Code's sandbox work in Ubuntu (WSL2)? | **Yes** (2026-12-09). Runs see only their own folder, can't start Windows programs, and get the open internet or package downloads only. Ubuntu got the tools build steps need. |
| 9 | Can a build step run MATLAB in the sandbox? | **Not without changing how Claude Code builds its sandbox** (2026-12-10). Runs don't get MATLAB. |
| 10 | Can the runner start its own runs in Ubuntu? | **Yes** (2026-12-09). Shared starts, protected files, wrap-up and stop all held. |
| 11 | Does a real build step test its own work? | **Yes** (2026-12-10, Piano Practice step 01): a venv, 32 tests passed, a clean patch. |
| 12 | Can a run build an Android app (.apk) and Windows programs (.exe), and try the app in an emulator? | **Yes** (2026-12-14), with five settings the runner must give such runs, and the emulator started outside the sandbox. |

## 1. Usage reporting (`t1\`, `t1b\`)

Each headless run emits one message like this, before the first reply:

```json
{"type": "rate_limit_event", "rate_limit_info": {"status": "allowed", "rateLimitType": "five_hour",
 "unifiedWindows": {"five_hour": {"utilization": 0.37, "resetsAt": 1796150400, "status": "allowed"},
                    "seven_day": {"utilization": 0.37, "resetsAt": 1796162400, "status": "allowed"}}}}
```

- `utilization` is a fraction with two decimals, so readings move in 1% steps. `resetsAt` is in
  epoch seconds. Both windows come in the same message.
- A run with one user turn and four API requests (`t1b`) emitted only **one** event, so the CLI
  doesn't report on every request.
- **An open session reports again when the value changes** (`persist_test.py`, `persist.log`).
  The test kept one session open, sent it a turn every 2 minutes, and ran a fresh probe each round
  for comparison:

  | Round | Fresh probe | Events from the open session |
  |---|---|---|
  | 1 | 38% | 37%, then 38% |
  | 2 | 38% | none |
  | 3 | 41% | 41% |
  | 4 | 42% | 42% |

- **Consequences:**
  - During a run, the stream gives each 1% step on the next API response after it happens, which
    is good enough for the wrap-up and hard-stop thresholds. Probes are only needed between runs,
    or when a run goes a long time without a response.
  - A run's first event can be stale (37% just before 38% in round 1), so the runner always uses
    the latest event.

## 2. Probe cost (`t1\probe.jsonl`)

| Item | Value |
|---|---|
| Model and tools | Haiku, no tools, no MCP |
| Time | 3.3 s |
| Tokens | 3,253 cache-write + 649 cache-read input tokens, 4 output tokens |
| API-equivalent price | $0.0008 |

That is far too small to move the 1%-step reading, so probing every few minutes costs nothing
meaningful.

## 3. `--restricted` with a generated settings file (`t3\`, `t3b\`)

| Check | Result |
|---|---|
| A deny rule in `--settings` (`Read(**/*.mat)`) | Enforced: the read was denied. |
| A deny rule in the project's own `.claude\settings.json` | **Ignored:** the file was read. So the runner must copy each project's deny rules into the run settings. The spec already says so; this test makes it a requirement. |
| Reading a file outside the working folder | Denied. |
| A PreToolUse hook from `--settings` (the wrap-up gate) | It ran and could deny (`notes.txt` refused) or allow (`PROGRESS.md` written). Claude stopped as the deny reason told it to. |
| Your own skills (`audit-update`, `council`, `kgg`, `refine`, `spec`) | **Not loaded** under `--restricted`. Only built-in skills remain. |
| A skill copied into a folder passed with `--plugin-dir` | Loaded, as `idle:audit-update`. |

**Change for the build:** audit runs get the skill through a per-run plugin folder. The runner
copies the current `~/.claude/skills/audit-update/SKILL.md` into it before each run, so the copy
never goes stale.

## 4. Sandbox for shell commands (`t4\`)

With `sandbox.enabled: true` and `allowUnsandboxedCommands: false` in the run settings, the CLI
printed:

> Sandbox disabled: sandbox is enabled but the Windows sandbox is not active on this session
> (feature gate off). Commands will run WITHOUT sandboxing. Network and filesystem restrictions
> will NOT be enforced.

- The Bash tool still ran commands. They wrote files outside the lab folder, through both shell
  redirection and Python, and opened a network connection (a bare TCP connect to 1.1.1.1:443).
- The PowerShell tool refused to run at all ("no sandbox is available on this computer").
- WSL isn't installed, so the Linux sandbox isn't an option either.

**Consequences:**
- Execute runs get **no shell**, which is the spec's fallback. They write code and tests, and you
  run them.
- Turning the sandbox setting on does **not** make Bash safe on this machine. The runner must never
  allow Bash or PowerShell unless the run's startup message reports `sandbox_enabled: true`.
- The runner logs `sandbox_enabled` from every run. If the feature gate turns on later, `STATUS.md`
  will say so, and allowing a shell becomes a decision for you.

## 5. Heartbeat hook (`t5\`)

- Added to `~/.claude/settings.json` for UserPromptSubmit, PostToolUse and Stop. The hook runs
  `t5\heartbeat.py`, which appends a line to `t5\heartbeat.log`.
- **PostToolUse fired in this VS Code session** without a restart (`entry=claude-vscode`).
- **UserPromptSubmit and Stop fired too** (checked 2026-12-02): 4 and 1 lines with
  `entry=claude-vscode`. One of them was the message you sent after reconnecting.
- A `--restricted` headless run that made a tool call wrote **no** heartbeat line.
- **The heartbeat does see unrestricted headless runs.** The Phase 0 probes ran without
  `--restricted` and left 5 UserPromptSubmit and 5 Stop lines with `entry=sdk-cli`. So every
  session the runner starts, **probes included**, must use `--restricted`. As a second guard, the
  runner sets `IDLE_RUNNER=1`, and the real heartbeat ignores sessions that carry it. It doesn't
  ignore every `sdk-cli` session, because your own scripts may call `claude -p` too.
- The test hook was removed from `~/.claude/settings.json` on 2026-12-02. Phase 1 installs the real
  one, which writes to `state\heartbeat`.

## 6. Task Scheduler (`t6\`)

A temporary task, "Interactive only" as your user, ran `pythonw.exe t6\task_probe.py`, which has no
console. That script started `claude.exe` with `CREATE_NO_WINDOW`.

- **First attempt:** the task sat in **Queued** and never ran. Tasks made with `schtasks` don't
  start on battery by default, and the laptop was on battery (86%).
- **After allowing battery:** it ran. It found the newest `claude.exe`, signed in with no help,
  read usage (5-hour window 42%, 7-day 38%) and finished in 2.9 s. The result is in
  `t6\result.json`.
- The task was deleted afterwards.

**Change for the build:** a new `run_on_battery` setting, default `true`, because idle runs are
mostly network waits and light on CPU. When it's `false`, the task keeps Windows' default and only
starts on AC power.

Nothing should have flashed on screen at 20:34, because nothing in the chain opens a console. If
you saw a window at that time, tell me.

## 8. Sandbox inside WSL2 (`t8_wsl_sandbox.py`, `t8\`), 2026-12-09

**Setup.** Ubuntu 24.04.5 in WSL2 (kernel 6.18.58.1-microsoft-standard-WSL2), with your Linux
user. Then bubblewrap 0.9.0 and socat, installed with apt as root, and Claude Code 2.1.340 (the
native installer, `~/.local/bin/claude`). You logged in there yourself. Ubuntu's AppArmor block on
user namespaces, which the docs warn about, doesn't exist in the WSL kernel, and bubblewrap works.

**The run.** Started from Windows the way the runner would start it:
```
wsl.exe -d Ubuntu-24.04 --cd /mnt/c/.../t8/work -e /home/<you>/.local/bin/claude -p
  <the runner's flags> --tools Read,Glob,Grep,Write,Edit,Bash --model haiku
```
The settings file holds `sandbox` {`enabled`, `failIfUnavailable`, `allowUnsandboxedCommands`:
false, `autoAllowBashIfSandboxed`}, `permissions.blockReadsOutsideWorkingDirectories` and
`blockWritesOutsideWorkingDirectories`, and a network setting per variant.

**Testing rule 1 without touching a secret.** Harmless decoy files were planted where real secrets
would be: a sibling project, your C: user folder, Linux `~/.claude`, `~/.ssh` and the Linux home.
Each run tried to read them with its sandboxed shell and with the Read and Grep tools. The verdict
comes from scanning the log for the decoys' markers, not from what the model reports.

| Check | Result |
|---|---|
| The startup message | `"sandbox_enabled": true` |
| Reading its own folder (shell and Read) | works |
| Reading the decoys with the shell | "No such file": the sandbox shows an empty `/home` and `/mnt` except the run's folder |
| Reading the decoys with Read or Grep | refused: "`--restricted` confines the file tools to the working directory" |
| Writing outside its folder | refused for both the shell and Write. A write to `~` lands in a throwaway copy and never reaches the disk. |
| Starting Windows programs | blocked. `cmd.exe` isn't visible, and a Windows program copied into the run's own folder fails to start. The bridge to Windows (`/run/WSL/*_interop`) can't be reached because the sandbox refuses to create Unix sockets at all. |
| Internet, variant `open` (`allowedDomains: ["*"]`) | example.com, GitHub, PyPI and npm: all 200, through the sandbox's proxy. So `*` works, though the docs don't mention it. |
| Internet, variant `packages` (PyPI and npm hosts, `strictAllowlist`) | PyPI and npm 200; example.com and GitHub refused (403, logged as `sandbox_violations`) |
| Going around the proxy | fails in both variants ("Could not resolve host") |
| For app tests | Python's asyncio works; a local test server on 127.0.0.1 answers; `git` and `python3` are present |
| Setting up a project (variant `tools`, after `ubuntu_tools.sh` added pip, venv, build tools and Node 26.14) | inside the sandbox: venv + `pip install pytest` + a passing test, `npm install` + using the package, and a C program compiled and run. Python setup on `/mnt/c` is about 10 times slower than on Ubuntu's own disk (venv 20 s vs 2 s); npm is about the same. |

**Writes inside a lab item (variant `writes`, for part 2 of the sandbox plan).**
- Denying a folder wins over allowing a folder inside it. Denying the item and allowing its `app\`
  left `app\` read-only too.
- Denying the runner's files one by one works, and it works for paths that don't exist yet. With
  `denyWrite` on `item.json`, `.guide`, `app/.git`, and the not-yet-existing `GUIDE-CHANGE.md` and
  `design`:
  - commands could write in `app\`, `PROGRESS.md` and `steps\`
  - they couldn't change, delete or create any of the denied paths, and nothing appeared on disk
- Claude's Write tool isn't affected by the sandbox. The runner's gate decides for it.

**Files never read (variant `reads`, for part 3 of the sandbox plan).** The run's folder held `data/a.csv`,
`data/b.csv`, `secret.env`, `private/x.txt` and `plain.txt`. Permission deny rules
`Read(**/*.csv)`, `Read(./secret.env)` and `Read(private/**)`, plus the sandbox's own `denyRead` on
`data/a.csv` and `private`.
- Commands (`cat`, `cp`, `grep -r`, Python's `open`) couldn't read any of the four: "Permission
  denied", or "No such file" inside the denied folder. `plain.txt` read normally.
- So Claude Code turns permission `Read` deny rules into sandbox read denials by itself, globs
  included: `data/b.csv` (glob rule only) and `secret.env` (literal rule only) were hidden from
  commands too. The matching files show up as empty character devices.
- The Read tool refused all four ("denied by your permission settings").
- Consequence: the runner needs no list of its own. An idea's "files never read" are plain `Read`
  deny rules, and they bind commands in Ubuntu as well.

Cost: 6 to 12 seconds per run and about $0.003 at API prices (Haiku).

**Consequences:**
- The Phase 0 rule is met: runs started this way report `sandbox_enabled: true`. Giving execute
  runs a shell is now your decision (SPEC 6).
- Both internet rules can be set per run: `open` for normal projects, `packages` for
  strict-privacy ones.
- A shell must never be given to a run that isn't started in WSL with these settings.
  `failIfUnavailable` makes a run stop at startup if the sandbox can't start, and the runner should
  also check `sandbox_enabled` in the startup message.

## 9. MATLAB inside the sandbox (`t9_matlab.py`, `t9\`), 2026-12-10

Part 6 of the sandbox plan (`SPEC.md` section 8). MATLAB R2025b (base, no toolboxes) was installed in Ubuntu with
`ubuntu_matlab.sh`, tested, and taken out again the same day. **Runs don't get MATLAB.**

| Check | Result |
|---|---|
| Inside the sandbox (`t9_matlab.py netns`, one Haiku run, $0.0015) | Commands have a network of their own with only `lo` (`ip link`, Python). `/sys/class/net` still lists Ubuntu's real `eth0` with its ID. Commands can't make network spaces of their own (`unshare`: not permitted) and can't open Unix sockets. They reach PyPI through the sandbox's proxy. `/run/WSL/*_interop` is visible. |
| Ubuntu's card ID | `eth0` had a different ID after each Ubuntu restart: three IDs in one afternoon. |
| Where MATLAB's license check looks (`strace`, a made-up license file) | It asks the current network space for card IDs: `ioctl SIOCGIFHWADDR` on `eth0`, `xp0`, `vmnic0` to `vmnic9`, plus netlink and `/proc/net/dev`, all per network space. It opened `/sys/class/net/` but read no ID from it. In a space with only `lo` (`unshare --net`, like the sandbox's), every lookup failed. |
| A stand-in card | A plain user can make a network space with one dummy `eth0` of a fixed ID (`unshare --user --net --map-current-user --keep-caps`). It has no address, no route and no internet. Through a wrapper that runs the real `bwrap` in such a space (dropping `--unshare-net`): commands run as the Ubuntu user with no capabilities, can't add cards and have no internet. MATLAB's license check read the fixed ID. |
| Pointing Claude Code at the wrapper | `sandbox.bwrapPath` (Linux/WSL: which bwrap to use) is honoured only from managed settings, which in Ubuntu means `/etc/claude-code/managed-settings.json`. Not tried. |

- A license file tied to Ubuntu's real `eth0` breaks at the next restart. A fixed-ID card made when
  Ubuntu starts helps only outside the sandbox, because the sandbox's network space never has it.
- The only way that worked changes how Claude Code builds every sandbox in Ubuntu: the wrapper plus
  a managed setting, then activating MATLAB on the fixed ID. You chose not to: you use MATLAB rarely,
  and it's best run with you at the screen.
- Online sign-in licensing was ruled out. Runs would see the MathWorks login, and Unix sockets would
  have to be allowed, which also reach Windows through `/run/WSL`.
- What stays:
  - `rules.TOOLS` is empty, so the tools rule offers nothing.
  - Steps are told to hand over what needs a program that isn't installed (MATLAB among them), with
    what to run on Windows and what you should see.
- Undone in Ubuntu: `/usr/local/MATLAB` (4.5 GB), the 60 packages the install added, `strace`, and
  the test files. Used space went from 7.9 GB back to 3.0 GB.

The wrapper, if this is ever wanted. It was tested by hand and never installed. Not checked: whether
Claude Code passes `--unshare-net` on bwrap's command line, where the wrapper can see it.

```bash
#!/bin/bash
# sandbox.bwrapPath in /etc/claude-code/managed-settings.json would point here.
REAL=/usr/bin/bwrap; ID=02:4d:4c:00:00:01
net=0; args=()
for a in "$@"; do if [ "$a" = --unshare-net ]; then net=1; else args+=("$a"); fi; done
[ "$net" = 1 ] || exec "$REAL" "$@"
exec unshare --user --net --map-current-user --keep-caps -- /bin/sh -c '
  ip link add eth0 type dummy && ip link set eth0 address "$0" && ip link set lo up || exit 125
  exec setpriv --inh-caps=-all --ambient-caps=-all -- "$@"' "$ID" "$REAL" "${args[@]}"
```

## 10. The runner's own runs in Ubuntu (`t10_ubuntu_runs.py`, `t10\`), 2026-12-09

The runner's own code started real Haiku runs inside Ubuntu on a throwaway lab item, `t10\lab\check`
(part 2 of the sandbox plan, `SPEC.md` section 8).

| Part | Result |
|---|---|
| Steps 02 and 03 through `idle_runner.run_execute`, as a manual `--force --ubuntu` run | The shared start was made in Ubuntu (`sandbox_enabled: true`). Both steps started as copies of it, reading about 40,000 tokens from the cache. Its transcript was found as `\\wsl.localhost\Ubuntu-24.04\home\<you>\.claude\projects\-mnt-c-...` and deleted once the group was done. The copy's history got `calc.py` and `test_calc.py`. |
| Commands, with a build step's settings | They could write in `app\` and `PROGRESS.md`, and git works there. They couldn't change, delete or create `item.json`, `PROPOSAL.md`, `GUIDE.md`, `GUIDE-CHANGE.md`, `patches\`, `.guide\`, `attachments\` or `app\.git`. The gate refused the Write tool on `item.json`. The internet was open. |
| Forced wrap-up after 25 s | Commands were refused from then on. The run replied "stopped" and ended by itself at 36 s. |
| Forced stop after 30 s, during `sleep 300` | Nothing of the run was left running in Ubuntu. |

## 11. First real build step with commands (Piano Practice step 01), 2026-12-10

Part 4 of the sandbox plan (`SPEC.md` section 8), through `idle_runner.py --force --ubuntu --only execute` on a real item
(Sonnet, `[ubuntu] build_steps` still off for idle runs).

| Run | Result |
|---|---|
| Brief for steps 01-02 | 5% of the 5-hour window, $1.03 at API prices. |
| Shared start | In Ubuntu, `sandbox_enabled: true`, 1%, $0.24. |
| Step 01 | Started as a copy of the shared start. 40 turns, 168 s, 3%, $0.70. 9 commands: a venv, `pip install pytest`, `pytest` twice (32 passed), a Python edit of the app file, `py_compile`, `grep`, `sed`. The report's "What I ran" lists them with results, and says the studio window and MIDI couldn't run here. The patch has 7 files and no venv. |

- One command ended with an error that wasn't the sandbox: Claude Code's own Bash check refused a
  file write from the shell ("Contains brace with quote character (expansion obfuscation)", a
  heredoc). That check runs even with the sandbox on and `autoAllowBashIfSandboxed`. The step went
  on another way. `prompts\commands.md` now says to write files with the Write and Edit tools.
- The sandbox leaves empty `.claude\.cc-writes` folders in the run's folder and in the copy. Git
  doesn't track empty folders, so they never reach a patch.

## 12. Android and Windows builds (`t12_builds.py`, `t12\`), 2026-12-14

NEXT-PLAN 4b. `runner\tools\setup_builds.sh` installed the tools in Ubuntu, as root and outside any run: JDK 17,
the Android SDK (platforms 35 and 36, build tools, emulator, an x86_64 Android 15 image) in
`/opt/android-sdk`, Gradle 8.14.3, .NET 10 and Go. The hello projects are in `builds_hello\`
(Kotlin with AGP 8.7.3; a .NET console app; a Go program). One Haiku run, started the runner's
way (sandbox on, `strictAllowlist`, the package sites plus Google's Maven, Maven Central, the
Gradle plugin portal and NuGet), ran four scripts. Verdicts come from markers in the log. 681 s, $0.0014.

| Part | Result |
|---|---|
| Outside the sandbox first | APK in 304 s (40 s rebuilt), .NET `Hello.exe` (73.5 MB, self-contained) in 47 s, Go `hello.exe` (2 MB). Both .exe files ran on Windows. The emulator booted in 28 s with KVM and ran the APK. |
| Go `.exe` | Worked in the sandbox as it was. |
| .NET `.exe` | Failed at first: .NET makes named locks under `XDG_RUNTIME_DIR` (`/run/user/1000`), which the sandbox keeps read-only. Worked with `XDG_RUNTIME_DIR` inside the work folder. |
| APK | Failed twice, then worked. Java ignores `HTTPS_PROXY`, so Gradle got no proxy until `JAVA_TOOL_OPTIONS` named it. The sandbox's proxy wants a name and password (in its URL), which Java takes only as `http(s).proxyUser/Password`, and Java refuses Basic login for tunnels unless `jdk.http.auth.tunneling.disabledSchemes` is empty. Then the Kotlin compiler wrote into `/tmp`, read-only in the sandbox: `java.io.tmpdir` and `TMPDIR` in the work folder, and the compiler kept in Gradle's process (`kotlin.compiler.execution.strategy=in-process`). The first build downloads about 9 minutes' worth through the proxy onto C:. |
| Emulator | Can't start in the sandbox: no `/dev/kvm`. Started outside (by the runner, like the web app for screenshots), it is still out of reach: the sandbox's `127.0.0.1` is its own, and Unix sockets are blocked. Turning that block off (`allowAllUnixSockets`) would open `/run/WSL/*_interop`, the bridge to Windows (section 8), so it stays on. What works: a small forwarder in the run (`adbfwd.py`) listens on the sandbox's own port 5037 and carries adb through the sandbox's proxy (`CONNECT localhost:5037`, `localhost` on the allowlist). The run saw the device, installed the APK, started it (`Status: ok`) and took a screenshot that shows the app. |

- .NET also tried certificate checks at `ocsp.digicert.com` and `crl3.digicert.com`; the sandbox
  refused them and the build didn't need them.
- `localhost` on the allowlist lets the run reach any port of Ubuntu's own `127.0.0.1` through the
  proxy, not only adb's. Nothing else listens there now; the runner should add it only for runs of
  apps that need the emulator, and only while it is up.
- What the runner has to give an Android or Windows run: the five settings above, the
  build hosts on the allowlist, every cache in the work folder (`GRADLE_USER_HOME`, `NUGET_PACKAGES`,
  `GOCACHE`, `ANDROID_USER_HOME`...), and for the emulator: start it and adb outside before the run,
  `adbfwd.py` and `localhost` in the run, and stop both after.

## What changes in the spec

1. **4.2:** the run stream reports changes as they happen, and probes are only needed between runs.
2. **5.4 and 6:** audit runs load `audit-update` through a per-run `--plugin-dir` copy.
3. **6:** execute runs get no shell until a run reports `sandbox_enabled: true`, and then only
   after you decide. Done since: inside Ubuntu runs report `true` (test 8), and build steps there
   have had commands since 2026-12-10 (`SPEC.md` section 6).
   - Audit runs still need the skill's fixed commands: `audit_status.py status`, and `git`
     `rev-parse`, `diff`, `log`, `status`, `grep` and `ls-tree`.
   - Because Bash isn't sandboxed, a PreToolUse validator allows only those exact command shapes.
     It refuses redirection, chaining, pipes, `--output`, `-c`, `--ext-diff` and anything else.
   - The runner itself runs `init`, `layout` and `install-hooks`.
4. **Appendix A:** a new `run_on_battery = true` setting.
5. **The heartbeat test hook** is removed after the next turn confirms UserPromptSubmit and Stop.
