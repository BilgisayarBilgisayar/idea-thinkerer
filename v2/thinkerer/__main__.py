"""The command line: python -m thinkerer <command> [options], run from v2\\."""
from __future__ import annotations

import argparse
import io
import math
import sys
from pathlib import Path
from typing import cast

from . import config
from .context import Context, DataRootError
from .engine import decide, schedule, trigger
from .flows import registry, reply
from .store import apps
from .web import server

TASK_KINDS = decide.TASK_KINDS      # v1's 14 main-queue kinds
REPLY_KIND = "reply"          # the reply lane (SPEC 5.6): also accepted by --only
SOON_WHY = ("now", "ui", "chain", "wake", "message")

# The options that need --force or --dry-run (Z08): option name -> the flag as typed.
NEEDS_FORCE_OR_DRY_RUN = {
    "model": "--model", "effort": "--effort", "only": "--only", "target": "--target",
    "projects": "--projects", "ubuntu": "--ubuntu",
    "test_wrap_up_after": "--test-wrap-up-after", "test_kill_after": "--test-kill-after",
}
FORCE_MESSAGE = ("--model, --effort, --only, --projects, --target, --ubuntu and the --test options "
                 "need --force or --dry-run")

# Commands not built yet: the step that builds them. They exit 3, so a scheduled task fails loudly.
BUILT_IN_STEP = {"migrate": "85-86", "unmigrate": "87", "facts": "84", "shadow": "97"}


def _used(args: argparse.Namespace, name: str) -> bool:
    value = getattr(args, name)
    return bool(value) if name == "ubuntu" else value is not None


def check_pass(args: argparse.Namespace) -> str | None:
    """Why this `pass` command line is refused, or None. The one place that checks it (Z08)."""
    manual = [name for name in NEEDS_FORCE_OR_DRY_RUN if _used(args, name)]
    reply_lane = (args.soon == "message" and args.only == REPLY_KIND and args.target is not None
                  and set(manual) == {"only", "target"})
    if manual and not (args.force or args.dry_run) and not reply_lane:
        return FORCE_MESSAGE
    if args.only is not None and args.only not in (*TASK_KINDS, REPLY_KIND):
        return f"--only must be one of: {', '.join((*TASK_KINDS, REPLY_KIND))}"
    if args.effort is not None and config.clamp("effort", args.effort) is None:
        return "--effort must be one of: " + ", ".join(config.EFFORTS)
    if args.model is not None and config.clamp("model", args.model) is None:
        return "--model must be haiku, sonnet, opus or a name starting claude-"
    for name in ("test_wrap_up_after", "test_kill_after"):
        value = getattr(args, name)
        if value is not None and not (math.isfinite(value) and value > 0):
            return f"{NEEDS_FORCE_OR_DRY_RUN[name]} must be a number of seconds above 0"
    for flag in ("status", "calibrate"):
        if getattr(args, flag):
            others = [name for name in ("dry_run", "force", "soon", "status", "calibrate", *manual)
                      if name != flag and (getattr(args, name) not in (None, False))]
            if others:
                return f"--{flag} goes with nothing but --data"
    return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m thinkerer", allow_abbrev=False,
                                     description="The idea thinkerer: uses leftover Claude quota "
                                                 "before each 5-hour reset for work you approved.")
    commands = parser.add_subparsers(dest="command", metavar="command", required=True)

    def add(name: str, help_text: str, data: bool = False) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=help_text, description=help_text, allow_abbrev=False)
        if data:
            sub.add_argument("--data", metavar="ROOT", help="the data folder (else THINKERER_DATA, "
                             "else data_root in v2\\local.toml)")
        return sub

    p = add("pass", "one pass: decide, maybe probe usage, maybe run tasks", data=True)
    p.add_argument("--dry-run", action="store_true", help="print the decision; change nothing")
    p.add_argument("--force", action="store_true", help="manual run of one task")
    p.add_argument("--status", action="store_true", help="only regenerate STATUS.md")
    p.add_argument("--soon", nargs="?", const="now", choices=SOON_WHY, metavar="WHY",
                   help="a pass started at once, not by the 15-minute scheduled task: WHY is now (the "
                        "default), ui (the web UI), chain (a chained pass), wake (logon, unlock or wake "
                        "from sleep) or message (an answer to your message in a conversation). Only "
                        "changes how the check is recorded")
    p.add_argument("--calibrate", action="store_true",
                   help="compare the cost estimates in the config with what runs actually used")
    manual = p.add_argument_group("manual runs and testing (with --force or --dry-run)")
    manual.add_argument("--model", help="model for this run instead of the config's")
    manual.add_argument("--effort", help="effort for this run instead of the config's")
    manual.add_argument("--test-wrap-up-after", type=float, metavar="SECONDS", dest="test_wrap_up_after",
                        help="force a quota wrap-up this many seconds into the run")
    manual.add_argument("--test-kill-after", type=float, metavar="SECONDS", dest="test_kill_after",
                        help="force a hard stop this many seconds into the run")
    manual.add_argument("--only", metavar="KIND",
                        help="consider only tasks of this kind (%s, or reply for the reply lane)"
                             % ", ".join(TASK_KINDS))
    manual.add_argument("--projects", metavar="FILE",
                        help="a projects file to use instead of projects.toml (keeps tests off real projects)")
    manual.add_argument("--ubuntu", action="store_true",
                        help="a build step runs inside Ubuntu's sandbox with commands, even while "
                             "[ubuntu] build_steps is off")
    manual.add_argument("--target", metavar="NAME",
                        help="only the task for this proposal file, work item or inbox line (the web "
                             "page's \"Do it now\" buttons)")

    p = add("web", "serve the local web page", data=True)
    p.add_argument("--port", type=int, default=8711, help="port on 127.0.0.1 (default 8711)")
    p.add_argument("--no-browser", action="store_true", help="don't open the page in the browser")

    add("shortcut", "make the desktop shortcut")

    p = add("schedule", "the Windows scheduled tasks", data=True)
    p.add_argument("action", choices=("install", "uninstall", "show", "start"),
                   help="install or remove the tasks, show them, or start one now")
    p.add_argument("--name", help="the task's name")
    p.add_argument("--args", help="the arguments the task passes to the pass command")

    p = add("copy-data", "copy v1's live data into a data folder to build and test against")
    p.add_argument("--from", dest="source", metavar="DIR", required=True, help="v1's folder")
    p.add_argument("--to", metavar="DIR", required=True, help="the new data folder (missing, empty, or an "
                   "earlier copy; each run replaces it)")
    p.add_argument("--with-copies", action="store_true", help="also copy the app's copies of projects")

    p = add("migrate", "move v1's data into v2's layout")
    p.add_argument("--from", dest="source", metavar="DIR", help="v1's folder")
    p.add_argument("--to", metavar="DIR", help="v2's data folder")
    p.add_argument("--dry-run", action="store_true", help="say what would change; change nothing")
    p.add_argument("--from-copy", action="store_true", help="read from the copy made by copy-data")

    p = add("unmigrate", "move v2's data back into v1's layout")
    p.add_argument("--from", dest="source", metavar="DIR", help="v2's data folder")
    p.add_argument("--to", metavar="DIR", help="v1's folder")

    p = add("facts", "list the facts of a data folder, to compare two of them")
    p.add_argument("root", metavar="ROOT", help="the folder to read")

    add("shadow", "shadow passes: decide without acting, to compare with v1", data=True)
    return parser


def run_copy_data(args: argparse.Namespace) -> int:
    from pathlib import Path
    from .migrate import copy_data
    try:
        result = copy_data.run(Path(args.source), Path(args.to), with_copies=args.with_copies)
    except copy_data.CopyRefused as err:
        print(f"copy-data: {err}", file=sys.stderr)
        return 1
    print(f"copy-data: {result.summary()}")
    return 0


def run_pass(args: argparse.Namespace) -> int:
    """`pass`: the context (the data root from --data, THINKERER_DATA or local.toml; none is exit 1 with the reason), the
    projects file `--projects` names in place of the data root's, and the pass (`trigger.main`). `--only reply` is the
    reply lane's pass instead (`flows.reply.run`), but for a dry run."""
    try:
        ctx = Context.load(args.data)
    except DataRootError as err:
        print(f"pass: {err}", file=sys.stderr)
        return 1
    if args.projects is not None:
        ctx.projects = apps.read_projects(Path(args.projects))
    try:                                    # a flow that can't be imported is a crash of the pass (Z16), not a bare error
        hooks = registry.hooks()
        if getattr(args, "only", None) == REPLY_KIND and not args.dry_run:
            return reply.run(ctx, args.target or "", hooks)
    except Exception as err:
        return trigger.crashed(ctx, err)
    return trigger.main(ctx, args, hooks)


def run_web(args: argparse.Namespace) -> int:
    """`web`: serve the pages from the data root. No data folder is exit 1 with the reason; under pythonw, which has no
    stderr, it is said in a message box."""
    try:
        data = Context.load(args.data).data
        if not data.is_dir():                   # `load` accepts a --data that isn't there
            raise DataRootError(f"There is no data folder at {data}")
    except DataRootError as err:
        if sys.stderr:
            print(f"web: {err}", file=sys.stderr)
        else:
            server.tell(f"web: {err}")
        return 1
    return server.main(lambda: Context.load(str(data)), port=args.port, browser=not args.no_browser)


def run_schedule(args: argparse.Namespace) -> int:
    """`schedule <action>`: the context (a data root is needed: the task's command names it), then `schedule.main`, with the
    task's `--name` and `--args`. The tasks are only made, shown, started or removed by what the user typed."""
    try:
        ctx = Context.load(args.data)
    except DataRootError as err:
        print(f"schedule: {err}", file=sys.stderr)
        return 1
    return schedule.main(ctx, args.action, name=args.name, extra_args=args.args or "")


def run_shortcut() -> int:
    """`shortcut`: the desktop shortcut to v2's web page. It needs no data root, only the code folder."""
    return schedule.make_shortcut(Path(__file__).resolve().parent.parent)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            cast(io.TextIOWrapper, stream).reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "pass":
        error = check_pass(args)
        if error:
            parser.error(error)          # prints the usage and exits with code 2
    if args.command == "copy-data":
        return run_copy_data(args)
    if args.command == "pass":
        return run_pass(args)
    if args.command == "web":
        return run_web(args)
    if args.command == "schedule":
        return run_schedule(args)
    if args.command == "shortcut":
        return run_shortcut()
    print(f"{args.command} is built in step {BUILT_IN_STEP[args.command]}", file=sys.stderr)
    return 3


if __name__ == "__main__":
    sys.exit(main())
