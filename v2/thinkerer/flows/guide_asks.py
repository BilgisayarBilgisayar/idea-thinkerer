"""What the guide book asks (G6 brief, step 116; SPEC 5.3, E43, E70, E79), for `guide`: the lines a program makes from
the plan and the app's rules for "Before you approve", the estimate, where each promise comes from, and what a guide
lacks of all that. The points the user wasn't asked yet (step 109) are asked with it.

Everything here only reads, but `ask_waited` and `save_estimate`, whose callers hold the journal's lock and the work's.
"""
from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ..engine import queue
from ..store import apps, files, plans, timeline
from ..store import work as work_store
from ..store.work import Progress, Work
from . import checks, form, plan, reads, rules, wishes, work_runs

if TYPE_CHECKING:
    from ..context import Context

WISHES = "wishes.json"                  # the idea's, copied into the app at its approval (step 36)
SOURCES_HEADING = "where each promise comes from"
HOW = {"you said": "said", "i knew": "knew", "i decided": "decided"}
_SOURCE = re.compile(r"^[-*][ \t]+\**(P\d+)\**[ \t]*,[ \t]*\**(you said|I knew|I decided)\b\**(.*)$",
                     re.MULTILINE | re.IGNORECASE)
_WRAPPED = re.compile(r"\n[ \t]+(?![-*][ \t])(?=\S)")               # a line that goes on from the one before it
_TICKED = re.compile(r"`([^`\n]+)`")
_QUOTES = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"'})

PERMISSIONS = {
    "ACCESS_COARSE_LOCATION": "know roughly where you are", "ACCESS_FINE_LOCATION": "know exactly where you are",
    "ACCESS_NETWORK_STATE": "see whether you are online", "BLUETOOTH_CONNECT": "use your Bluetooth devices",
    "CAMERA": "use the camera", "FOREGROUND_SERVICE": "keep running while you do other things",
    "INTERNET": "use the network", "POST_NOTIFICATIONS": "send you notifications", "READ_CONTACTS": "read your contacts",
    "READ_EXTERNAL_STORAGE": "read the files on your phone", "READ_MEDIA_IMAGES": "see your pictures",
    "RECEIVE_BOOT_COMPLETED": "start when the phone starts", "RECORD_AUDIO": "use the microphone",
    "VIBRATE": "vibrate the phone", "WAKE_LOCK": "keep the phone awake",
    "WRITE_EXTERNAL_STORAGE": "change the files on your phone"}


@dataclass(frozen=True)
class Source:
    promise: str            # "P3"
    how: str                # "said", "knew" or "decided"
    what: str               # the user's words, or from where it is known


# --- reading ----------------------------------------------------------------------------------------------------------

def _read(work: Work, name: str) -> str:
    return files.read_text(work.dir / name) or ""


def _wishes(ctx: Context, work: Work) -> wishes.Wishes | None:
    return wishes.read(apps.app_dir(ctx, work.app) / WISHES)


def broken_wishes(ctx: Context, work: Work) -> bool:
    """Whether the app's `wishes.json` is there and can't be read: it then adds nothing, and is left as it is."""
    return (apps.app_dir(ctx, work.app) / WISHES).exists() and _wishes(ctx, work) is None


def _points(ctx: Context, work: Work) -> Sequence[wishes.Point]:
    """The points of the idea, for the work that made the app; a later change to the app has none of its own."""
    kept = _wishes(ctx, work) if work.item.get("kind") == "app" else None
    return kept.points if kept else ()


def _question(p: wishes.Point) -> str:
    choices = " / ".join(o.text for o in p.options)
    return f"{p.text} ({choices})" if choices else p.text


def _waited(ctx: Context, work: Work) -> list[wishes.Point]:
    """The points that waited for the guide book (step 109) and have no answer yet."""
    answered = {(q.get("kind"), q.get("text")) for q in work_runs.rows(work.item, "questions") if q.get("answered")}
    return [p for p in _points(ctx, work) if p.state == "later" and p.kind in wishes.ALWAYS_ASKED
            and (p.kind, _question(p)) not in answered]


# --- what is asked ------------------------------------------------------------------------------------------------------

def estimate(cfg: Mapping[str, Any], progress: Progress, groups: tuple[tuple[int, int], ...] | None, *,
             forms: Sequence[str]) -> float:
    """What the steps left will cost, in % of a 5-hour window (RECIPE 19.3): the steps, a brief for each group, and for
    each group that isn't a Look one its trial, the check of its brief and a third of its steps for the fixes; then the
    plan's check, a group check from the second group on and the final one. `groups`: `work.parse_groups`, None for one
    step a group. `forms` changes nothing yet."""
    costs = cfg["costs"]
    built: dict[tuple[int, int], list[work_store.Step]] = {}
    for step in progress.steps:
        if not step.done:
            built.setdefault(work_store.group_of(groups or (), step.n), []).append(step)
    total, functions = 0.0, 0
    for steps in built.values():
        spent = sum(float(costs["step"] if s.cost is None else s.cost) for s in steps)
        total += spent + work_store.brief_cost(costs, len(steps))
        if not all(work_store.is_look_step(s.text) for s in steps):
            total += costs["trial"] + costs["check"] + spent / 3
            functions += 1
    return float(total + costs["check"] * (2 + max(functions - 1, 0)))


def _estimate_of(cfg: Mapping[str, Any], work: Work) -> float | None:
    """`estimate` of the work as its files are; None without PLAN.md and PROGRESS.md."""
    text = _read(work, plan.PLAN)
    if not text or work.progress is None:
        return None
    return estimate(cfg, work.progress, work_store.parse_groups(text), forms=form.chosen(work.dir))


def _need_ok(ctx: Context, work: Work, said: plans.Facts, forms: Sequence[str]) -> list[tuple[str, str]]:
    """The internet or a site the plan asks for and the app's rules don't give (no tool is in `rules.TOOLS` yet)."""
    try:
        eff = rules.effective(ctx, work.app, work.id)
    except reads.RulesUnreadable:
        return []                                   # no run starts on such an app at all
    now = eff.values["internet"]
    if said.internet == "open" and now != "open":
        return [("needs_ok_internet", "This needs your OK: the open internet while it is built. This app's rules don't "
                                      "allow that yet.")]
    out = []
    if said.internet == "packages" and now == "none":
        out.append(("needs_ok_internet", "This needs your OK: downloading packages while it is built. This app's rules "
                                         "allow no internet yet."))
    allowed = form.network(eff, forms)["allowedDomains"]
    for host in dict.fromkeys(h.lower() for h in _TICKED.findall(said.internet_why)):
        if rules.SITE_RE.fullmatch(host) and "*" not in allowed \
                and not any(host == a or a.startswith("*.") and host.endswith(a[1:]) for a in allowed):
            out.append((f"needs_ok_site_{host}", f"This needs your OK: the site {host} while it is built. This app's "
                                                 "rules don't allow it yet."))
    return out


def _checks(ctx: Context, work: Work) -> list[tuple[str, str]]:
    """Whether the other family checks it and what it then reads; an owed or skipped plan check."""
    settings = apps.settings_of(ctx, work.app)
    strict = work_runs.private(ctx, work)
    reading = "its plan, its briefs with their tests and its code"
    if work_runs.table(work.item, "written_by").get("plan") == "gemini":
        said = f"Claude checks what Gemini writes: it reads {reading}."
    elif queue.kept_out(settings):
        said = "Gemini doesn't check this app: a rule about its code keeps it out."
    elif queue.checks_allowed(settings, "strict" if strict else "normal"):
        said = f"Gemini checks it: it reads {reading}."
    else:
        said = f"Gemini doesn't check this app unless you say yes when you approve it; with your yes it reads {reading}."
    out = [("checks", said)]
    owed = next((r for r in work_runs.rows(work.item, "owed") if r.get("key") == "plan"), None)
    made = work_runs.table(work.item, "checks").get("plan")
    if owed:
        why = str(owed.get("why") or "its week is used up").rstrip(".")
        out.append(("owed", f"The plan hasn't been checked yet: {why}. It is checked as soon as it can."))
    elif (isinstance(made, dict) and made.get("by") == "skipped" and strict and not queue.kept_out(settings)
          and settings.get("gemini_checks") is None):
        out.append(("owed", "The plan hasn't been checked, since you hadn't been asked. With your yes it is checked with "
                            "the first steps."))
    return out


def _phone(plan_text: str, said: plans.Facts, forms: Sequence[str]) -> list[tuple[str, str]]:
    """E70: a phone app works with the PC off (`plans.problems` asked for the promise); a page the phone shows doesn't,
    unless the plan says so or the page is one file, which is copied to the phone."""
    if "android" in forms:
        return [("phone", "Your phone app works with the PC off: what you do on it is kept, and the PC catches up when it "
                          "is next on.")]
    listed = plans.promises(plan_text)
    about = " ".join([said.reach, *(p.text for p in listed)])
    off = any(p.text.casefold().startswith(plans.PC_OFF.casefold()) for p in listed)
    if "page" in forms and re.search(r"\bphone\b", about, re.IGNORECASE) and not off:
        if any(plans.one_file(start) for start in said.starts):
            return [("phone", "On your phone you copy the file over and open it there; it doesn't need the PC. Whether your "
                              "phone's browser opens it well hasn't been tried.")]
        return [("phone", "Your phone shows it only while the PC is on.")]
    return []


def asks(ctx: Context, cfg: Mapping[str, Any], work: Work) -> list[tuple[str, str]]:
    """E43: everything the user settles before the build, as (what, the line). A program makes the lines from the plan's
    facts and the app's rules; what the plan leaves out has none (`plans.problems` asked for it)."""
    text = _read(work, plan.PLAN)
    said, forms = plans.facts(text), form.chosen(work.dir)
    out: list[tuple[str, str]] = []

    def add(what: str, line: str) -> None:
        out.append((what, " ".join(line.split())))

    if said.language:
        add("language", f"The language is {said.language}: {said.why.rstrip('.')}.")
    if said.checker:
        add("checker", f"What checks the code: `{said.checker}`.")
    elif said.checker_why:
        add("checker", f"There is no checker for it: {said.checker_why.rstrip('.')}.")
    if said.install:
        add("install", f"To be installed first: {said.install.rstrip('.')}.")
    if said.packages:
        add("packages", f"It uses these packages: {', '.join(said.packages)}.")
    why = said.internet_why.rstrip(".")
    words = {"none": "While it is being built it uses no internet",
             "packages": "While it is being built it uses the internet only to download packages",
             "open": "While it is being built it uses the open internet"}
    if said.internet in words:
        add("internet", words[said.internet] + (f": {why}." if why else "."))
    for what, line in _need_ok(ctx, work, said, forms):
        add(what, line)
    reach = plans.PERMISSIONS_PART.sub("", said.reach).strip(" ;,.")
    if reach:
        add("reach", f"The finished app may reach: {reach}.")
    for name in said.permissions:
        short = name.rsplit(".", 1)[-1]
        may = PERMISSIONS.get(short, f'do what Android calls "{short.replace("_", " ").lower()}"')
        add(f"permission_{name}", f"On your phone it may {may} ({name}).")
    if said.keys:
        add("keys", "It needs no keys or passwords." if said.keys.casefold().startswith("none") else
            f"Keys it needs: {said.keys.rstrip('.')}. They are never put in the code, its history, a prompt or a log.")
    try:
        strict, patterns = reads.data_rules(ctx, work.app)
    except reads.RulesUnreadable:
        strict, patterns = True, []
    if strict or patterns:
        add("sample", f"I'll make a sample like this, without reading your data: {said.sample.rstrip('.')}. Is its shape "
                      "right?" if said.sample else "The runs can't read your data, and there is no made-up sample of it, "
                                                   "so it is built blind to your real files.")
    for what, line in _checks(ctx, work):
        add(what, line)
    got = _estimate_of(cfg, work)
    if got is not None:
        windows = f" (about {round(got / 100)} windows of 5 hours)" if got > 300 else ""
        add("estimate", f"Building it takes about {round(got)}% of a 5-hour window of your quota{windows}. The build "
                        f"stops to ask you when it has used twice that, about {round(2 * got)}%.")
    if said.use_log:
        add("use_log", f"It keeps a log of its own use, in {said.use_log}: which screens and buttons you use, when and "
                       "for how long, and that something was typed, never what; no names, contents or paths. It stays on "
                       "your devices, and you can look at it, switch it off and delete it.")
    elif said.use_log_why:
        add("use_log", f"It keeps no log of its use: {said.use_log_why.rstrip('.')}.")
    for what, line in _phone(text, said, forms):
        add(what, line)
    for p in _waited(ctx, work):
        add(f"waited_{p.id}", f"You weren't asked yet: {_question(p)}")
    return out


# --- where each promise comes from, and what a guide lacks --------------------------------------------------------------

def sources(text: str) -> list[Source]:
    """E79: the lines of the guide's "## Where each promise comes from"."""
    out = []
    for heading, body in work_store.md_sections(text):
        if heading.rstrip(": ").casefold() != SOURCES_HEADING:
            continue
        for found in _SOURCE.finditer(_WRAPPED.sub(" ", body)):
            how, what = HOW[found[2].lower()], found[3].strip().lstrip(":, ").strip()
            if how == "said" and (quoted := re.match(r'["“](.*)["”]', what)):
                what = quoted[1].strip()
            out.append(Source(found[1], how, what))
    return out


def _plain(text: str) -> str:
    """As two texts are compared: spaces, case and the kind of quote mark aside."""
    return " ".join(text.translate(_QUOTES).split()).casefold()


def _all_said(quote: str, users: Sequence[str]) -> bool:
    """Whether the user said it: the quote as a whole, or each of several quotes in one line ("a", "b" and "c")."""
    def there(words: str) -> bool:
        bare = words.rstrip(".,;:! ")
        return bool(bare) and any(bare in said for said in users)

    whole = _plain(quote)
    return there(whole) or '"' in whole and all(there(part) for part in re.findall(r'"([^"]*)"', f'"{whole}"'))


def _users_words(ctx: Context, work: Work) -> list[str]:
    """Where a "you said" may be found: the proposal with its notes, what the user wrote in the app's conversation, and
    the points of `wishes.json` that are theirs."""
    proposals = apps.app_dir(ctx, work.app) / "proposals" / f"{work.id}.md"
    out = [_read(work, "PROPOSAL.md"), files.read_text(proposals) or ""]
    out += [str(e.get("text") or "") for e in timeline.read(ctx, app=work.app) if e.get("who") == "you"]
    kept = _wishes(ctx, work)
    for p in kept.points if kept else ():
        if p.source == "said":
            out += [p.text, _answer(p)]
    return [_plain(text) for text in out]


def missing(ctx: Context, work: Work, text: str) -> list[str]:
    """What of step 116 the guide `text` lacks, a line each: a line of `asks` that isn't there, a promise without its
    source, a "you said" the user never said."""
    have = _plain(text)
    out = [f'the line "{line}" under "What you agree to"' for _what, line in asks(ctx, ctx.config, work)
           if _plain(line) not in have]
    said = sources(text)
    named = {s.promise for s in said}
    out += [f'{p.id} has no line under "Where each promise comes from"'
            for p in plans.promises(_read(work, plan.PLAN)) if p.id not in named]
    users = _users_words(ctx, work)
    for source in said:
        if source.how == "said" and not _all_said(source.what, users):
            out.append(f'{source.promise} says "you said", but the user never said "{source.what}": quote their own words, '
                       'or write "I knew" or "I decided"')
    return out


# --- for the run ------------------------------------------------------------------------------------------------------

def _answer(p: wishes.Point) -> str:
    """A point's answer in words."""
    answer = p.answer or {}
    if isinstance(answer.get("text"), str):
        return str(answer["text"])
    return next((o.text for o in p.options if o.id == answer.get("option")), "")


def prompt_values(ctx: Context, cfg: Mapping[str, Any], work: Work) -> dict[str, str]:
    """`execute_guide.md`'s {{asks}}, {{promises}} and {{problems}}."""
    lines = "\n".join(f"- {line}" for _what, line in asks(ctx, cfg, work))
    listed = "\n".join(f"- {p.id}: {p.text}" for p in plans.promises(_read(work, plan.PLAN)))
    known = []
    for p in _points(ctx, work):
        if p.source is None:
            continue
        with_what = str((p.pretend or {}).get("from") or "") if p.source == "knew" else ""
        said = f" -> {_answer(p)}" if _answer(p) else ""
        known.append(f"- [{p.source}] {p.text}{said}" + (f" (known from: {with_what})" if with_what else ""))
    promises = (f"The plan's promises:\n{listed}\n\nThe points that were settled before the proposal, each with who "
                f"settled it:\n{chr(10).join(known) or '- none'}\n\nThe section's lines begin `- P1, you said: \"...\"` "
                "(their own words, exactly, from `PROPOSAL.md` or a `[said]` point), `- P1, I knew from ...: ...` or "
                "`- P1, I decided: ...`. A promise no point stands behind, one the plan added, and every one of an idea "
                "written without guesses is `I decided`.")
    found = work_runs.table(work.item, "problems").get("guide")
    again = ("\n**Your guide book is there as the draft and lacks what follows. Change only what these name:**\n"
             + "".join(f"- {line}\n" for line in found)) if isinstance(found, list) and found else ""
    return {"asks": lines, "promises": promises, "problems": again}


# --- writing (the caller holds the journal's lock and the work's) -------------------------------------------------------

def ask_waited(ctx: Context, work: Work) -> None:
    """The points that waited become questions of the work, so the guide book isn't approved before they are answered."""
    asked = []
    for p in _waited(ctx, work):
        option = (p.pretend or {}).get("option")
        advice = next((o.text for o in p.options if o.id == option), "")
        asked.append(checks.Asked(p.kind, _question(p), advice))
    item = work_store.load_item(work.dir)
    if item is None or not asked:
        return
    questions = work_runs.rows(item, "questions")
    checks.add_questions(questions, "guide", asked, ctx.clock())
    item["questions"] = questions
    work_store.save_item(work.dir, item)


def save_estimate(ctx: Context, work: Work) -> None:
    """E50: what the user approves to spend, and at twice that the build stops to ask (`item.json`'s `estimate` and
    `stop_at`)."""
    got = _estimate_of(ctx.config, work)
    item = work_store.load_item(work.dir)
    if got is None or item is None:
        return
    item["estimate"] = {"approved": got, "now": got}
    item["stop_at"] = 2 * got
    work_store.save_item(work.dir, item)
