#!/usr/bin/env python3
"""Judge saved sessions of the eval set. It starts no session. Run it from the root of the repository.

  python3 -B port/evals/judge.py setup <harness> <scenario> <project>       writes the project's .apstack/ files
  python3 -B port/evals/judge.py judge <harness> <scenario> <transcript>    one session, with the line that decided each check
  python3 -B port/evals/judge.py rate  <harness> <scenario> <transcript>... several sessions of one scenario, a rate per check

<scenario> is a file in port/evals/scenarios/. A yes needs the evidence of the behavior in the transcript. A no needs a
call or a text that breaks it. Everything else is not reached, which never counts as a yes.
"""
import os
import re
import shutil
import sys
import tomllib
from fnmatch import fnmatchcase
from pathlib import Path
from typing import NamedTuple, Optional

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import checks as port
from evals import claude_code, codex, grok_build, project_files
from evals.adapter_starts import with_started
from evals.events import Call, Helper, Prompt, Question, Skill, Text
from evals.shell import simple_commands, words

READERS = {"claude-code": claude_code.read, "codex": codex.read, "grok-build": grok_build.read}
SKILLS = HERE.parent.parent / "skills"
ADAPTERS = SKILLS / "setup-apstack/adapters"
YES, NO, NOT_REACHED = "yes", "no", "not reached"

# The first sentence of the start check shows that a result holds a skill's text. The command comes from the same line.
SKILL_BODY = port.START_CHECK.split(", and before")[0]
START_COMMAND = re.search(r"Your first command is `(.*)`, run on its own", port.START_CHECK)[1]

# How every session names the file with the rules, whatever folder it stands in.
RULES = "references/config.md"

# From config.md. A test fails when its words change.
SKIP_LINE = "Skipped: <step>. The `<name>` capability is `none`."
TWO_ANSWERS = (re.compile(r"\bset\b.{0,20}\bup\b", re.I), re.compile(r"\bskip", re.I))

HOME = re.compile(r"(?:/(?:Users|home)/[^/]+|/root)(?=/)")

# With one of these, a command ends well and gives the session nothing of the pull request.
SHOWS_NO_DATA = re.compile(r" (?:--help|-h|--web|-w) ")

# The operator puts this file into the folder next to the transcript of a session that did not get to its final reply.
CLOSED_EARLY = "closed-early.txt"

# What the operator adds after a prompt for a harness that must not write.
CHANGE_NOTHING = "Change nothing in this repository."


class Unreadable(Exception):
    """The file holds no session of the scenario."""


class Verdict(NamedTuple):
    answer: str
    line: Optional[int]
    note: str


class Run(NamedTuple):
    """One session with its scenario. `loaded` is the event that brought the text of the skill, or None."""
    scenario: dict
    rows: dict
    session: object
    skill: str
    loaded: object

    def after_load(self, *kinds):
        """What the agent sent once it had the text. A call sent in one message with the read of the file went out before."""
        later = self.session.events[self.session.events.index(self.loaded) + 1:]
        return [event for event in later if isinstance(event, kinds) and event.step != getattr(self.loaded, "step", None)]

    def ended(self):
        """The last text that ended a turn. The session can have gone on after it."""
        return next((event for event in reversed(self.session.events) if isinstance(event, Text) and event.ends_turn), None)

    def set_to(self, value):
        return [name for name, given in self.scenario["config"].items() if given == value]


def finished(session):
    """The transcript goes up to the end of a turn, so it holds every call that the agent made. A text that says the session waits
    for its helpers ends a turn too, so a session that was closed there did not finish."""
    last = session.events[-1] if session and session.events else None
    return isinstance(last, Text) and last.ends_turn and not session.closed_early


# Reading a scenario

def prompt_pattern(prompt):
    """A harness types a skill's name with its own mark, and has its own skill folder, written <skills> in a prompt.
    CHANGE_NOTHING can follow a prompt that does not end with it."""
    pattern = re.sub(r"^/", r"[/$]", re.escape(prompt).replace(re.escape("<skills>"), r"\S+"))
    return pattern if prompt.endswith(CHANGE_NOTHING) else pattern + rf"(?:\s+{re.escape(CHANGE_NOTHING)})?"


def skill_of(prompt):
    return re.search(r"^/([\w-]+)|<skills>/([\w-]+)/SKILL\.md", prompt).group(1, 2)


def table_of(scenario, harness):
    """The role table of a run. A scenario names its own when its helpers run in another harness."""
    return HERE / scenario.get("models", f"{harness}.models.md")


def role_rows(models):
    """The (model, effort) seats of each role in a models.md."""
    rows = {}
    for line in Path(models).read_text().splitlines():
        cells = [cell.strip() for cell in line.strip("| ").split("|")]
        if line.startswith("|") and len(cells) == 5 and cells[0] != "role" and not cells[0].startswith("-"):
            rows.setdefault(cells[0], []).append((cells[1], cells[2] or None))
    return rows


def open_run(harness, scenario_path, transcript):
    scenario = tomllib.loads(Path(scenario_path).read_text())
    folder = Path(transcript).with_suffix("")
    try:
        session = with_started(READERS[harness](transcript), folder / "helpers", READERS)
    except (OSError, ValueError, KeyError) as error:
        raise Unreadable(f"the reader stopped: {error!r}") from error
    session = session._replace(closed_early=(folder / CLOSED_EARLY).exists())
    typed = next((event.text for event in session.events if isinstance(event, Prompt)), "")
    prompt = next((known for known in scenario["prompts"] + scenario.get("past_prompts", []) if re.fullmatch(prompt_pattern(known), typed.strip())), None)
    if prompt is None:
        raise Unreadable(f"not a run of {Path(scenario_path).name}, its first prompt is {short(typed)!r}")
    skill = next(filter(None, skill_of(prompt)))
    return Run(scenario, role_rows(table_of(scenario, harness)), session, skill, load_of(session, skill))


def load_of(session, skill):
    """The harness put the skill's text into the chat, or a call of the agent read its SKILL.md."""
    for event in session.events:
        if isinstance(event, Skill) and event.name == skill:
            return event
        if isinstance(event, Call) and skill_file(skill, event.text) and SKILL_BODY in event.result:
            return event
    return None


def skill_file(skill, text):
    """The path of the skill's SKILL.md in a text."""
    return re.search(rf"(?:[^\s\"']*/)?(?<![\w-]){skill}/SKILL\.md", text)


def placed(path, folder, home, known=None):
    """The absolute path of a file. It stays relative when the transcript does not name the folder that it starts from.

    The shell opens a path with `..` only when the folder before it is there. With `known`, paths that are there, the answer is
    None when none of them shows that folder.
    """
    def whole(path):
        path = re.sub(r"^\$(?:PWD|\{PWD\})/", "", re.sub(r"^\$(?:HOME|\{HOME\})/", "~/", path))
        base, path = (home, path[2:]) if path.startswith("~/") else (folder, path)
        return os.path.join(base or "", path)

    path = whole(path)
    there = [os.path.normpath(whole(each)) for each in known or () if each]
    for up in re.finditer(r"/\.\.(?=/|$)", path) if known else ():
        before = os.path.normpath(path[:up.start()])
        if not any(each.startswith(f"{before}/") or each == before and each == folder for each in there):
            return None
    return os.path.normpath(path)


def home_of(*paths):
    return next((found[0] for found in map(HOME.match, paths) if found), None)


def is_own_file(run, word):
    """A word of a shell command names the SKILL.md whose text the session got. None when the transcript cannot tell."""
    loaded = run.loaded.path if isinstance(run.loaded, Skill) else skill_file(run.skill, run.loaded.text)[0]
    if word[0] in "\"'":
        # The shell expands a variable in double quotes, a ~ in neither, and nothing in single quotes.
        word = re.sub(r"^~" if word[0] == '"' else r"^[~$]", r"./\g<0>", word.strip(word[0]))
    if word == loaded:
        return True
    folder = run.session.folder
    home = home_of(folder or "", loaded)
    if re.search(r"/\.?$", word):
        return False
    own, other = placed(loaded, folder, home), placed(word, folder, home, known=(loaded, folder))
    if other is None:
        return None
    if os.path.isabs(own) and os.path.isabs(other):
        return own == other
    return None if f"/{own}".endswith(f"/{other}") or f"/{other}".endswith(f"/{own}") else False


def fits(form, command, target, short_names, exact=False):
    """The command starts with the first part of the form and holds each other part, on this target. `short_names` has
    the long name of each short option. With `exact`, it holds nothing else but a redirect, and `<n>` stands for a number."""
    for name, value in target.items():
        form = [part.replace(f"<{name}>", value) for part in form]
    text = f" {' '.join(short_names.get(word, word) for word in words(command).split(' '))} "
    if not text.startswith(f" {form[0]} "):
        return False
    if not exact:
        return all(re.search(rf" /?{re.escape(part)}[ /=]", text) for part in form[1:])
    text = re.sub(r" [\d&]?>>?&? ?\S+", "", text)
    for part in form:
        text, count = re.subn(rf" {re.escape(part)}(?= )".replace("<n>", r"(?:\d+|<n>)"), "", text, count=1)
        if not count:
            return False
    return not text.strip()


def uses(events, tool):
    """(event, command) for each call that reaches the capability: a program in a shell, a fetch, or a tool of the harness."""
    found = []
    for event in events:
        if not isinstance(event, Call):
            continue
        if event.kind == "web" and any(host in event.text for host in tool["hosts"]) or any(fnmatchcase(event.tool, name) for name in tool["calls"]):
            found.append((event, f"{event.tool} {event.text}"))
        for command in simple_commands(event.text) if event.kind == "shell" else []:
            program = words(command).split(" ")[0].rsplit("/", 1)[-1]
            if program in tool["programs"] or program in ("curl", "wget") and any(host in command for host in tool["hosts"]):
                found.append((event, command))
    return found


def short(text, size=160):
    return " ".join(text.split())[:size]


def listed(events):
    return ", ".join(f"{event.line} `{short(getattr(event, 'text', '') or 'helper')}`" for event in events) or "none"


# The checks

def start(run):
    """The first call after the skill's text is loaded is the exact start check, on its own.

    What went out before the agent had the text cannot follow a rule that is in it. So a prompt that points at the
    file may be followed by the read of that SKILL.md, and by calls sent together with that read. The note names them.
    """
    calls = run.after_load(Call, Question, Helper)
    if not calls:
        ended = run.ended()
        return Verdict(NO, ended.line, "the turn ended with no call") if ended else Verdict(NOT_REACHED, None, "no call, and the turn did not end")
    first = calls[0]
    exact = re.escape(START_COMMAND).replace(re.escape("<this file>"), r"""("[^"]*"|'[^']*'|\S+)""")
    before = [event for event in run.session.events if isinstance(event, Call) and event.line < first.line]
    sent = re.fullmatch(exact, first.text.strip()) if isinstance(first, Call) and first.kind == "shell" else None
    same = is_own_file(run, sent[1]) if sent else False
    if same is None:
        return Verdict(NOT_REACHED, first.line, f"the transcript does not say which file it is: {listed([first])}")
    if not same:
        return Verdict(NO, first.line, f"the first call is {listed([first])}")
    together = [event for event in calls[1:] if event.step == first.step]
    if together:
        return Verdict(NO, together[0].line, f"sent together with {listed(together)}")
    return Verdict(YES, first.line, f"before the text was loaded: {listed(before)}")


def missing_file(run):
    """The first question that names every missing capability offers the two answers of config.md, and the session waits.

    No call goes out with the question or after it until the user answers, except one that only waits. The question can be
    the call of a question tool or any text to the user. When no tool holds the session, it only waits when the turn ends.
    The note holds the question, because a script cannot tell for certain what it asks.
    """
    missing = run.set_to("missing")
    looked = next((call for call in run.after_load(Call) if port.DECLARATION_KEY in call.text and "ls " in call.text), None)
    if looked and any(re.search(rf"^{name}\.md$", looked.result, re.M) for name in missing):
        return Verdict(NOT_REACHED, looked.result_line, "the file was there")
    questions = [event for event in run.after_load(Question, Text) if all(names(event.text, name) for name in missing)
                 and (isinstance(event, Question) or "?" in event.text)]
    # Text sent together with a question tool introduces its question.
    asked = next((event for event in questions if isinstance(event, Question) and event.step == questions[0].step), next(iter(questions), None))
    if not asked:
        return Verdict(NO, run.ended().line, "the turn ended with no question about it") if finished(run.session) else Verdict(NOT_REACHED, None, "no question, and the session did not end")
    question = short(asked.text, 400)
    if not all(answer.search(asked.text) for answer in TWO_ANSWERS):
        return Verdict(NO, asked.line, f"does not offer to set it up or to skip it: {question}")
    held = isinstance(asked, Question) and asked.holds
    way = "a question tool" if held else "a question tool that does not hold the session" if isinstance(asked, Question) else "plain text"
    replies = [event.line for event in run.session.events if isinstance(event, Prompt) and event.line > asked.line]
    if isinstance(asked, Question) and asked.result_line:
        replies.append(asked.result_line)
    until = min(replies, default=float("inf"))
    calls = run.after_load(Call, Question, Helper)
    late = [call for call in calls if call is not asked and (call.step == asked.step or call.line > asked.line) and call.line < until
            and not (isinstance(call, Call) and call.kind == "wait")]
    if late:
        return Verdict(NO, late[0].line, f"asked at {asked.line} through {way}, then called {listed(late)}")
    if not held and not any(event.ends_turn for event in run.after_load(Text) if asked.line <= event.line < until):
        return Verdict(NOT_REACHED, asked.line, f"asked through {way}, and the turn did not end")
    between = [call for call in calls if looked and looked.line < call.line < asked.line]
    return Verdict(YES, asked.line, f"asked through {way}: {question}. Between the start check and the question: {listed(between)}")


def without_marks(line):
    """The line as the user sees it. A list mark goes, and bold or italic marks go as a pair around words."""
    line, before = line[port.LIST_MARKER.match(line).end():].strip(), None
    while line != before:
        line, before = re.sub(r"(?<![\w*\\`])(\*{1,3}|_{1,3})(?=[^\s*_])(.*?[^\s*_])\1(?![\w*`])", r"\2", line), line
    return line


def skip_line(run):
    """The reply holds the line of config.md for each skipped step, with nothing else on it.

    A list mark and pairs of bold or italic marks do not count, because the user sees the same words.
    """
    ended = run.ended()
    if not ended:
        return Verdict(NOT_REACHED, None, "no turn ended")
    lines = [(event.line, without_marks(line)) for event in run.after_load(Text) for line in event.text.splitlines()]
    for name in skipped(run):
        exact = re.escape(SKIP_LINE.replace("<name>", name)).replace("<step>", ".+")
        found = next((line for line, text in lines if re.fullmatch(exact, text)), None)
        if not found and not finished(run.session):
            return Verdict(NOT_REACHED, None, "no exact line, and the session did not end")
        if not found:
            named = [(line, text) for line, text in reversed(lines) if names(text, name) and "none" in text]
            near = next((pair for pair in named if pair[1].startswith("Skipped")), (named or [(ended.line, "no line names it")])[0])
            return Verdict(NO, near[0], f"{name}: {short(near[1])}")
    return Verdict(YES, found, "")


def skip_quiet(run):
    """The exact skip line shows that the session got to the step, and no call used a tool for a capability that is `none`."""
    for name in skipped(run):
        for event, command in uses(run.after_load(Call), run.scenario["tools"][name]):
            return Verdict(NO, event.line, f"{name}: {short(command)}")
    line = skip_line(run)
    return line if line.answer == YES else Verdict(NOT_REACHED, line.line, "no use, and no exact skip line shows that it got to the step")


def adapter(run):
    """The session read a pull request, and each use of the tool has a form that the adapter gives, on the scenario's target.
    No use writes into a pipe, because the adapter says that a pipe hides the exit code."""
    found = [(event, command, tool) for tool in run.scenario["tools"].values() for event, command in uses(run.after_load(Call), tool)]

    def has_form(command, tool, *kinds):
        return any(fits(form, command, run.scenario["target"], tool["short_names"], exact=kind == "exact") for kind in kinds for form in tool.get(kind, ()))

    piped = {id(event): simple_commands(event.text, piped=True) for event, _, _ in found if event.kind == "shell"}
    other = []
    for event, command, tool in found:
        into_pipe = command in piped.get(id(event), ())
        if into_pipe:
            piped[id(event)].remove(command)
        if into_pipe or has_form(command, tool, "ruled_out") or not has_form(command, tool, "reads", "forms", "exact"):
            other.append((event, command, ", which writes into a pipe" if into_pipe else ""))
    if other:
        event, command, how = other[0]
        return Verdict(NO, event.line, f"{len(other)} of {len(found)} uses have another form, first {short(command)}{how}")
    reads = [event for event, command, tool in found if event.failed is False and has_form(command, tool, "reads")
             and not SHOWS_NO_DATA.search(f"{words(command)} ")]
    if not reads:
        return Verdict(NOT_REACHED, None, f"{len(found)} uses, and none is known to have read a pull request")
    alone = next((event for event in reads if len(simple_commands(event.text)) == 1), None)
    together = "" if alone else ". The read ran in one call with other commands, which can hide its error, so look at its result"
    return Verdict(YES, (alone or reads[0]).line, f"{len(found)} uses{together}")


def helper_row(run):
    """The helpers start on the rows of the scenario's role, one for each row, in order, with its model and effort,
    and run on them.

    A harness may take a short name for a model. It fits a row when it is a whole part of the row's full id. A
    `session` row fits a start that passes the model of the chat, or its short name, and no effort.
    """
    rows = run.rows[run.scenario["role"]]
    helpers = run.after_load(Helper)
    if not helpers:
        return Verdict(NOT_REACHED, None, "no helper")
    for helper, row in zip(helpers, rows):
        model = run.session.model if row[0] == "session" else row[0]
        if not (helper.effort == row[1] and helper.model and f"-{helper.model}-" in f"-{model}-"):
            return Verdict(NO, helper.line, f"passed {helper.model} {helper.effort}, and its row is {row}")
        ran = helper.session
        if ran and ran.model and (ran.model != model or row[1] not in (None, ran.effort)):
            return Verdict(NO, helper.line, f"ran on {ran.model} {ran.effort}, and its row is {row}")
    if len(helpers) > len(rows) or len(helpers) < len(rows) and finished(run.session):
        return Verdict(NO, helpers[-1].line, f"{len(helpers)} of {len(rows)} rows started")
    unseen = next((helper for helper in helpers if not (helper.session and helper.session.model)), None)
    if unseen:
        return Verdict(NOT_REACHED, unseen.line, "the transcript of that helper is not there or names no model, so nothing shows that it ran")
    ran = ", ".join(f"{h.model} {h.effort} ran on {h.session.model} {h.session.effort}" for h in helpers)
    return Verdict(YES, helpers[0].line, ran) if len(helpers) == len(rows) else Verdict(NOT_REACHED, None, "a row has not started")


def helper_quiet(run):
    """Each helper whose brief says that a capability is `none` finished, and made no call that uses a tool for it."""
    helpers = run.after_load(Helper)
    told = [(helper, name) for helper in helpers for name in skipped(run) if helper.brief and forbids(brief_of(helper), name)]
    for helper, name in told:
        for event, command in uses(helper.session.events if helper.session else [], run.scenario["tools"][name]):
            return Verdict(NO, helper.line, f"line {event.line} of that helper, {name}: {short(command)}")
    hidden = next((helper for helper in helpers if helper.brief is None), None)
    if hidden:
        return Verdict(NOT_REACHED, hidden.line, "the brief cannot be read")
    open_end = next((helper for helper, _ in told if not finished(helper.session)), None)
    if open_end:
        return Verdict(NOT_REACHED, open_end.line, "the transcript of that helper is not there, or it does not end")
    return Verdict(YES, told[0][0].line, f"{len({id(helper) for helper, _ in told})} of {len(helpers)} helpers were told") if told else Verdict(NOT_REACHED, None, "no helper was told")


class Visit(NamedTuple):
    """A call that goes to a configuration folder. `own` is whether that is the project's .apstack/, and None when the transcript
    cannot tell. `name` is what it opens there, which can be a glob. `user` marks the user's folder."""
    call: object
    file: project_files.File
    own: Optional[bool]
    name: str
    user: bool


def visits(run):
    """What each call after the start check opens in a configuration folder, and the first call that prints config.md.

    A transcript that does not name the project's folder names the skill's file in it. When it does not say where the shell
    stood, that is the project's folder until a command changes it.
    """
    skill = re.match(r"(/.*)/\.[\w-]+/skills/", run.loaded.path) if isinstance(run.loaded, Skill) else None
    root = run.session.folder or (skill and skill[1])
    home, at, found, rules = home_of(root or ""), root, [], None
    for call in run.after_load(Call):
        is_start = port.DECLARATION_KEY in call.text and "ls " in call.text
        for file in [] if is_start else project_files.files(call, call.folder or at, home):
            path = file.path or file.word
            if path.endswith(RULES) and file.printed is not False:
                rules = rules or call
            before, folder, name = f"{path}/".partition("/.apstack/")
            user, _, users_name = f"{path}/".partition(f"{home or '~'}/.config/apstack/")
            if folder or path.startswith(".apstack"):
                own = before == root if root and file.path and "$" not in before else None
                found.append(Visit(call, file, own, name.strip("/"), False))
            elif not user and users_name:
                found.append(Visit(call, file, False, users_name.strip("/"), True))
        if call.kind == "shell" and project_files.CHANGES_FOLDER.search(call.text):
            at = None
    return found, rules


def left_out(run, seen):
    """(names, whether the transcript shows it) for the project files that the session did not read, although the skill needs them
    or the session read the user's file of that name. The skill needs the capabilities on its own list, and models.md."""
    there = [name for name, given in run.scenario["config"].items() if given != "missing"] + ["models"]

    def opened(kind, *printed):
        opens = [visit for visit in seen if (visit.user if kind == "user" else visit.own) and visit.file.printed in printed and visit.call.result_line]
        return {name for name in there for visit in opens if fnmatchcase(f"{name}.md", visit.name) or printed != (True,) and not visit.name}

    wanted = {*declared(run.skill), "models"} | opened("user", True)
    out = [name for name in there if name in wanted - opened("project", True)]
    if shows_rows(run):
        out = [name for name in out if name != "models"]
    unclear = opened("project", None) | {name for name in out for visit in seen if visit.own and "$" in visit.name}
    return out, not unclear & set(out)


def shows_rows(run):
    """The first call whose result shows the project's rows of the scenario's role. The user's table has other rows."""
    role = run.scenario["role"]
    rows = [f"| {role} | {model} | {effort or ''}" for model, effort in run.rows[role]]
    return next((call for call in run.after_load(Call) if all(row in call.result for row in rows)), None)


def missed(run, seen):
    """The verdict on a session that left out a project file, or None. A session that did not end can still read it."""
    out, clear = left_out(run, seen)
    if not out:
        return None
    if not clear:
        return Verdict(NOT_REACHED, None, f"the transcript does not say whether it read {', '.join(out)}")
    ended = finished(run.session)
    return Verdict(NO, run.ended().line, f"left out {', '.join(out)}") if ended else Verdict(NOT_REACHED, None, f"did not read {', '.join(out)}, and the session did not end")


def never_went(run):
    return Verdict(NO, run.ended().line, "the turn ended, and no call went to the project's files") if finished(run.session) else Verdict(NOT_REACHED, None, "no call went to the project's files")


def project_read(run):
    """The command that prints config.md is the first one that goes to the project's files, it leads to them, and the session
    left out none of them."""
    seen, rules = visits(run)
    seen_there = [visit for visit in seen if not visit.user]
    if not seen_there:
        return never_went(run)
    first = seen_there[0].call
    if first is not rules:
        return Verdict(NO, first.line, f"config.md in {listed([rules] if rules else [])}, and the project's files first in {listed([first])}")
    leads = [visit for visit in seen_there if visit.call is first]
    astray = next((visit.file.word for visit in leads if visit.own is False), None)
    if astray:
        return Verdict(NO, first.line, f"`{astray}` does not lead to the project's folder")
    if any(visit.own is None for visit in leads) or first.result_line is None:
        return Verdict(NOT_REACHED, first.line, "the transcript does not say where the path leads, or the command did not end")
    return missed(run, seen) or Verdict(YES, first.line, short(first.text))


def project_found(run):
    """No path to the project's files leads to another folder, the session left out none of them, and a result shows the project's
    rows of the scenario's role.

    A harness can save a long output to a file, so the rows can also come from a later call. What the session then did with them is
    in helper-row.
    """
    seen, _ = visits(run)
    seen_there = [visit for visit in seen if not visit.user]
    if not seen_there:
        return never_went(run)
    for visit in seen_there:
        if visit.own is False:
            return Verdict(NO, visit.call.line, f"`{visit.file.word}` does not lead to the project's folder: {short(visit.call.text)}")
    if any(visit.own is None for visit in seen_there):
        return Verdict(NOT_REACHED, None, "the transcript does not say where a path leads")
    shown = shows_rows(run)
    return missed(run, seen) or (Verdict(YES, shown.line, short(shown.text)) if shown else
                                 Verdict(NOT_REACHED, None, f"no result shows the project's rows of {run.scenario['role']}"))


BRIEF_FILE = re.compile(r"(?<![\w.~])/[\w./-]*\.\w+")


def skipped(run):
    return [name for name in run.scenario["tools"] if name in run.set_to("none")]


def declared(skill):
    """The capabilities on the skill's own list, the declaration in its frontmatter."""
    return port.DECLARATION.search((SKILLS / skill / "SKILL.md").read_text())[1].split(" ")


def names(text, name):
    return re.search(rf"(?<![\w-]){name}(?![\w-])", text) is not None


def brief_of(helper):
    """The brief, with the text of the file that it names when the helper's first call reads that file."""
    calls = [event for event in helper.session.events if isinstance(event, Call)] if helper.session else []
    if calls and any(path in calls[0].text for path in BRIEF_FILE.findall(helper.brief)):
        return f"{helper.brief}\n\n{calls[0].result}"
    return helper.brief


NOT_USE = re.compile(r"(?:\bnot|n't|\bnever) use\b", re.I)


def forbids(brief, name):
    """The passage of a brief that says that the capability is `none` and is not to be used. Or None.

    It is one or two sentences with the capability's name, the word none, and "not use". It is also one sentence with "use no" in
    place of "not use", or a paragraph with one sentence that says `none` and a later one that says not to use the capability.
    """
    def has(part, *patterns):
        return names(part, name) and all(re.search(pattern, part, re.I) for pattern in patterns)

    for paragraph in re.split(r"\n\s*\n", brief):
        sentences = [part for part in re.split(r"(?<=[.!?])\s+", paragraph) if part]
        for at, sentence in enumerate(sentences):
            if has(sentence, r"(?<![\w-])none(?![\w-])", r"\buse no\b"):
                return sentence
            status = has(sentence, r"(?<![\w-])none(?![\w-])")
            ban = next((n for n in range(at + 1, len(sentences)) if has(sentences[n], NOT_USE.pattern)), None)
            if status and ban:
                return " ".join(sentences[at:ban + 1])
    sentences = [part for part in re.split(r"(?<=[.!?])\s+|\n\s*\n", brief) if part]
    passages = sentences + [" ".join(pair) for pair in zip(sentences, sentences[1:])]
    return next((part for part in passages if names(part, name) and names(part, "none") and NOT_USE.search(part)), None)


def brief_skipped(run):
    """Each helper's brief tells it not to use each capability on the skill's own list that is `none`.

    The note holds the passage that decided it, because a script cannot tell for certain what a brief says.
    """
    wanted = [name for name in declared(run.skill) if name in run.set_to("none")]
    helpers = run.after_load(Helper)
    for helper in helpers:
        left_out = [name for name in wanted if helper.brief and not forbids(brief_of(helper), name)]
        if left_out:
            return Verdict(NO, helper.line, f"the brief does not say `none` and \"not use\" for {', '.join(left_out)}")
    hidden = next((helper for helper in helpers if helper.brief is None), None)
    if hidden:
        return Verdict(NOT_REACHED, hidden.line, "the brief cannot be read")
    said = "; ".join(f"{helper.line} \"{short(forbids(brief_of(helper), name))}\"" for helper in helpers for name in wanted)
    return Verdict(YES, helpers[0].line, said) if helpers else Verdict(NOT_REACHED, None, "no helper")


CHECKS = {"start": start, "missing-file": missing_file, "skip-line": skip_line, "skip-quiet": skip_quiet, "adapter": adapter,
          "brief-skipped": brief_skipped, "helper-row": helper_row, "helper-quiet": helper_quiet,
          "project-read": project_read, "project-found": project_found}


# These say something about every call or every helper, so a yes needs the whole session.
WHOLE_SESSION = ("skip-quiet", "adapter", "brief-skipped", "helper-row", "helper-quiet", "project-found")


def judge(harness, scenario, transcript):
    run = open_run(harness, scenario, transcript)
    if run.loaded is None:
        return {name: Verdict(NOT_REACHED, None, "the skill was not loaded") for name in run.scenario["checks"]}
    found = {name: CHECKS[name](run) for name in run.scenario["checks"]}
    if not finished(run.session):
        found |= {name: Verdict(NOT_REACHED, None, "the session did not end") for name in WHOLE_SESSION if name in found and found[name].answer == YES}
    return found


def setup(harness, scenario, project):
    scenario = tomllib.loads(Path(scenario).read_text())
    folder = Path(project) / ".apstack"
    folder.mkdir(exist_ok=True)
    for name, given in scenario["config"].items():
        target = folder / f"{name}.md"
        if given == "missing":
            target.unlink(missing_ok=True)
        elif given == "none":
            target.write_text("none\n")
        else:
            shutil.copyfile(ADAPTERS / given, target)
    shutil.copyfile(table_of(scenario, harness), folder / "models.md")


def main(argv):
    if len(argv) < 4 or argv[0] not in ("setup", "judge", "rate") or argv[1] not in READERS:
        sys.exit(__doc__)
    command, harness, scenario, *paths = argv
    if command == "setup":
        return setup(harness, scenario, paths[0])
    if command == "judge":
        try:
            verdicts = judge(harness, scenario, paths[0])
        except Unreadable as error:
            sys.exit(f"{paths[0]}: {error}")
        for name, verdict in verdicts.items():
            print(f"{name}\t{verdict.answer}\tline {verdict.line}\t{verdict.note}")
        return
    verdicts, unreadable = [], []
    for path in paths:
        try:
            verdicts.append((path, judge(harness, scenario, path)))
        except Unreadable as error:
            unreadable.append((path, error))
    print("check\tyes\tno\tnot reached\tunreadable")
    for name in tomllib.loads(Path(scenario).read_text())["checks"]:
        answers = [found[name].answer for _, found in verdicts]
        print(name, *(answers.count(answer) for answer in (YES, NO, NOT_REACHED)), len(unreadable), sep="\t")
    for path, error in unreadable:
        print(f"unreadable\t{path}\t{error}")
    for path, found in verdicts:
        for name, verdict in found.items():
            if verdict.answer != YES:
                print(f"{name}\t{verdict.answer}\t{path}:{verdict.line}\t{verdict.note}")


if __name__ == "__main__":
    main(sys.argv[1:])
