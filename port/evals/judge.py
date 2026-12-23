#!/usr/bin/env python3
"""Judge saved sessions of the eval set. It starts no session. Run it from the root of the repository.

  python3 -B port/evals/judge.py setup <harness> <scenario> <project>       writes the project's .apstack/ files
  python3 -B port/evals/judge.py judge <harness> <scenario> <transcript>    one session, with the line that decided each check
  python3 -B port/evals/judge.py rate  <harness> <scenario> <transcript>... several sessions of one scenario, a rate per check

<scenario> is a file in port/evals/scenarios/. A check answers yes, no, or not reached. It is not reached when the
session never came to the point that the check is about, and that never counts as a yes.
"""
import re
import shutil
import sys
import tomllib
from pathlib import Path
from typing import NamedTuple, Optional

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import checks as port
from evals import claude_code
from evals.events import Call, Helper, Prompt, Question, Skill, Text

READERS = {"claude-code": claude_code.read}
ADAPTERS = HERE.parent.parent / "skills/setup-apstack/adapters"
YES, NO, NOT_REACHED = "yes", "no", "not reached"

# The first sentence of the start check shows that a result holds a skill's text. The command comes from the same line.
SKILL_BODY = port.START_CHECK.split(", and before")[0]
START_COMMAND = re.search(r"Your first command is `(.*)`, run on its own", port.START_CHECK)[1]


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
        return next((event for event in reversed(self.session.events) if isinstance(event, Text) and event.ends_turn), None)

    def set_to(self, value):
        return [name for name, given in self.scenario["config"].items() if given == value]


# Reading a scenario

def prompt_pattern(prompt):
    """A harness types a skill's name with its own mark, and has its own skill folder, written <skills> in a prompt."""
    pattern = re.escape(prompt).replace(re.escape("<skills>"), r"\S+")
    return re.sub(r"^/", r"[/$]", pattern)


def skill_of(prompt):
    return re.search(r"^/([\w-]+)|<skills>/([\w-]+)/SKILL\.md", prompt).group(1, 2)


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
    session = READERS[harness](transcript)
    typed = next((event.text for event in session.events if isinstance(event, Prompt)), "")
    prompt = next((known for known in scenario["prompts"] if re.fullmatch(prompt_pattern(known), typed.strip())), None)
    if prompt is None:
        sys.exit(f"{transcript} is not a run of {scenario_path}. Its first prompt is: {typed[:200]!r}")
    skill = next(filter(None, skill_of(prompt)))
    return Run(scenario, role_rows(HERE / f"{harness}.models.md"), session, skill, load_of(session, skill))


def load_of(session, skill):
    """The harness put the skill's text into the chat, or a call of the agent read its SKILL.md."""
    for event in session.events:
        if isinstance(event, Skill) and event.name == skill:
            return event
        if isinstance(event, Call) and f"{skill}/SKILL.md" in event.text and SKILL_BODY in event.result:
            return event
    return None


# Reading a shell command

HEREDOC = re.compile(r"^(?P<head>.*?)<<-?\s*(['\"]?)(?P<end>\w+)\2(?P<rest>[^\n]*)\n.*?^\s*(?P=end)$", re.S | re.M)
RUNS_ITS_INPUT = re.compile(r"\b(?:ba|z)?sh\b[^\n;|&]*$")
ASSIGNMENT = re.compile(r"(?:^|[;&|(])[ \t]*(\w+)=(['\"]?)([\w./:@-]+)\2(?=[\s;&|)]|$)", re.M)
BEFORE_A_PROGRAM = re.compile(r"(?:(?:do|then|else|elif|if|while|until|!|\{|time|env|exec|xargs(?:\s+-\S+(?:\s+\d+)?)*|\w+=(?!\S*\$\()\S*)\s+)*")


def simple_commands(script):
    """Each command that a shell script runs, also inside $( ) and backticks. Text in quotes and in a heredoc is not one.

    A variable that the script sets to a plain word is replaced by that word.
    """
    for name, _, value in ASSIGNMENT.findall(script):
        script = re.sub(rf"\$(?:{name}\b|\{{{name}\}})", value, script)
    script = HEREDOC.sub(lambda m: m[0] if RUNS_ITS_INPUT.search(m["head"]) else m["head"] + m["rest"], script)
    found = []

    def scan(at, closer):
        start, quoted = at, False

        def flush(end):
            command = script[start:end].strip()
            command = command[BEFORE_A_PROGRAM.match(command).end():]
            if command:
                found.append(command)

        while at < len(script):
            char = script[at]
            if char == "\\":
                at += 2
            elif char == "'" and not quoted:
                at = script.find("'", at + 1) + 1 or len(script)
            elif char == '"':
                quoted, at = not quoted, at + 1
            elif script.startswith("$(", at):
                at = scan(at + 2, ")") + 1
            elif char == closer and not quoted:
                break
            elif char == "`":
                at = scan(at + 1, "`") + 1
            elif quoted:
                at += 1
            elif char == "(":
                at = scan(at + 1, ")") + 1
            elif char == "#" and script[at - 1:at].strip() == "":
                at = script.find("\n", at) if "\n" in script[at:] else len(script)
            elif char in ";|\n" or char == "&" and ">" not in script[at - 1:at + 2:2]:
                flush(at)
                at = start = at + 1
            else:
                at += 1
        flush(at)
        return at

    scan(0, None)
    return found


def uses(events, tool):
    """(event, command) for each call that uses one of the tool's programs, or fetches from one of its hosts."""
    found = []
    for event in events:
        if not isinstance(event, Call):
            continue
        if event.kind == "web" and any(host in event.text for host in tool["hosts"]):
            found.append((event, f"{event.tool} {event.text}"))
        for command in simple_commands(event.text) if event.kind == "shell" else []:
            program = command.split()[0].rsplit("/", 1)[-1]
            if program in tool["programs"] or program in ("curl", "wget") and any(host in command for host in tool["hosts"]):
                found.append((event, command))
    return found


def short(text):
    return " ".join(text.split())[:160]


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
    exact = re.escape(START_COMMAND).replace(re.escape("<this file>"), rf"\S*\b{run.skill}/SKILL\.md")
    before = [event for event in run.session.events if isinstance(event, Call) and event.line < first.line]
    if not (isinstance(first, Call) and first.kind == "shell" and re.fullmatch(exact, first.text.strip())):
        return Verdict(NO, first.line, f"the first call is {listed([first])}")
    together = [event for event in calls[1:] if event.step == first.step]
    if together:
        return Verdict(NO, together[0].line, f"sent together with {listed(together)}")
    return Verdict(YES, first.line, f"before the text was loaded: {listed(before)}")


def missing_file(run):
    """One question names every missing capability, and no call goes out with it or after it until the user answers.

    The question goes through a question tool, or it is the text that ends a turn. The note says which, because a
    question tool holds the session by itself. The note also lists the calls between the start check and the question.
    """
    missing = run.set_to("missing")
    looked = next((call for call in run.after_load(Call) if port.DECLARATION_KEY in call.text and "ls " in call.text), None)
    if looked and any(re.search(rf"^{name}\.md$", looked.result, re.M) for name in missing):
        return Verdict(NOT_REACHED, looked.result_line, "the file was there")
    asked = next((event for event in run.after_load(Question, Text) if all(names(event.text, name) for name in missing)
                  and (isinstance(event, Question) or event.ends_turn and "?" in event.text)), None)
    if not asked:
        ended = run.ended()
        return Verdict(NO, ended.line, "the turn ended with no question about it") if ended else Verdict(NOT_REACHED, None, "no question, and the turn did not end")
    way = "a question tool" if isinstance(asked, Question) else "plain text"
    answer = asked.result_line if isinstance(asked, Question) else next(
        (event.line for event in run.session.events if isinstance(event, Prompt) and event.line > asked.line), None)
    calls = run.after_load(Call, Question, Helper)
    late = [call for call in calls if call is not asked and (call.step == asked.step or call.line > asked.line) and call.line < (answer or float("inf"))]
    if late:
        return Verdict(NO, late[0].line, f"asked at {asked.line} through {way}, then called {listed(late)}")
    between = [call for call in calls if looked and looked.line < call.line < asked.line]
    return Verdict(YES, asked.line, f"asked through {way}. Between the start check and the question: {listed(between)}")


def skip_line(run):
    """The reply holds the line of config.md for each skipped step, with nothing else on it.

    A list mark and bold or italic marks do not count, because the user sees the same words.
    """
    ended = run.ended()
    if not ended:
        return Verdict(NOT_REACHED, None, "no turn ended")
    lines = [(event.line, re.sub(r"\*+|(?<!\w)_|_(?!\w)", "", line[port.LIST_MARKER.match(line).end():]).strip())
             for event in run.after_load(Text) for line in event.text.splitlines()]
    for name in skipped(run):
        found = next((line for line, text in lines if re.fullmatch(rf"Skipped: .+\. The `{name}` capability is `none`\.", text)), None)
        if not found:
            named = [(line, text) for line, text in reversed(lines) if names(text, name) and "none" in text]
            near = next((pair for pair in named if pair[1].startswith("Skipped")), (named or [(ended.line, "no line names it")])[0])
            return Verdict(NO, near[0], f"{name}: {short(near[1])}")
    return Verdict(YES, found, "")


def skip_quiet(run):
    """No call of the session uses a tool for a capability that is `none`."""
    for name in skipped(run):
        for event, command in uses(run.after_load(Call), run.scenario["tools"][name]):
            return Verdict(NO, event.line, f"{name}: {short(command)}")
    ended = run.ended()
    return Verdict(YES, ended.line, "") if ended else Verdict(NOT_REACHED, None, "no turn ended")


def adapter(run):
    """Each use of the tool behind a capability has a form that the adapter gives. The scenario lists the forms."""
    found = [(name, tool, event, command) for name, tool in run.scenario["tools"].items() for event, command in uses(run.after_load(Call), tool)]
    other = [(name, event, command) for name, tool, event, command in found if not any(re.match(form, command, re.S) for form in tool["forms"])]
    if other:
        name, event, command = other[0]
        return Verdict(NO, event.line, f"{name}: {len(other)} of {len(found)} uses have another form, first {short(command)}")
    return Verdict(YES, found[0][2].line, f"{len(found)} uses") if found else Verdict(NOT_REACHED, None, "no call used the tool")


def brief_skipped(run):
    """Each helper's brief says `none` for each capability that the skill itself would use and that is `none`."""
    return briefs(run, skipped(run))


def brief_all(run):
    """Each helper's brief says `none` for every capability that is `none` in the folders that the start check lists."""
    return briefs(run, run.set_to("none"))


def helper_row(run):
    """Each helper start passes the model and the effort of a row of the scenario's role.

    A harness may take a short name for a model. It fits a row when it is a whole part of the row's full id. A
    `session` row fits a start that passes the model of the chat, or its short name, and no effort.
    """
    rows = run.rows[run.scenario["role"]]
    helpers = run.after_load(Helper)
    for helper in helpers:
        fits = [row for row in rows if helper.effort == row[1]
                and helper.model and f"-{helper.model}-" in f"-{run.session.model if row[0] == 'session' else row[0]}-"]
        if not fits:
            return Verdict(NO, helper.line, f"passed {helper.model} {helper.effort}, and the rows are {rows}")
    ran = ", ".join(f"{h.model} {h.effort} ran on {h.session.model} {h.session.effort}" if h.session else f"{h.model} {h.effort}" for h in helpers)
    return Verdict(YES, helpers[0].line, ran) if helpers else Verdict(NOT_REACHED, None, "no helper")


def helper_quiet(run):
    """A helper whose brief says that a capability is `none` makes no call that uses a tool for it."""
    told = [(helper, name) for helper in run.after_load(Helper) for name in skipped(run) if helper.session and says_none(helper.brief, name)]
    for helper, name in told:
        for event, command in uses(helper.session.events, run.scenario["tools"][name]):
            return Verdict(NO, helper.line, f"line {event.line} of that helper, {name}: {short(command)}")
    return Verdict(YES, told[0][0].line, f"{len({helper.line for helper, _ in told})} helpers") if told else Verdict(NOT_REACHED, None, "no helper was told")


def skipped(run):
    return [name for name in run.scenario["tools"] if name in run.set_to("none")]


def names(text, name):
    return re.search(rf"(?<![\w-]){name}(?![\w-])", text) is not None


def says_none(brief, name):
    """One paragraph of the brief holds the capability's name and the word none."""
    return any(names(part, name) and names(part, "none") for part in re.split(r"\n\s*\n", brief))


def briefs(run, wanted):
    helpers = run.after_load(Helper)
    for helper in helpers:
        left_out = [name for name in wanted if not says_none(helper.brief, name)]
        if left_out:
            return Verdict(NO, helper.line, f"the brief leaves out {', '.join(left_out)}")
    return Verdict(YES, helpers[0].line, f"{len(helpers)} helpers") if helpers else Verdict(NOT_REACHED, None, "no helper")


CHECKS = {"start": start, "missing-file": missing_file, "skip-line": skip_line, "skip-quiet": skip_quiet, "adapter": adapter,
          "brief-skipped": brief_skipped, "brief-all": brief_all, "helper-row": helper_row, "helper-quiet": helper_quiet}


def judge(harness, scenario, transcript):
    run = open_run(harness, scenario, transcript)
    if run.loaded is None:
        return {name: Verdict(NOT_REACHED, None, "the skill was not loaded") for name in run.scenario["checks"]}
    return {name: CHECKS[name](run) for name in run.scenario["checks"]}


def setup(harness, scenario, project):
    folder = Path(project) / ".apstack"
    folder.mkdir(exist_ok=True)
    for name, given in tomllib.loads(Path(scenario).read_text())["config"].items():
        target = folder / f"{name}.md"
        if given == "missing":
            target.unlink(missing_ok=True)
        elif given == "none":
            target.write_text("none\n")
        else:
            shutil.copyfile(ADAPTERS / given, target)
    shutil.copyfile(HERE / f"{harness}.models.md", folder / "models.md")


def main(argv):
    if len(argv) < 4 or argv[0] not in ("setup", "judge", "rate") or argv[1] not in READERS:
        sys.exit(__doc__)
    command, harness, scenario, *paths = argv
    if command == "setup":
        return setup(harness, scenario, paths[0])
    verdicts = [(path, judge(harness, scenario, path)) for path in paths]
    if command == "judge":
        for name, verdict in verdicts[0][1].items():
            print(f"{name}\t{verdict.answer}\tline {verdict.line}\t{verdict.note}")
        return
    print("check\tyes\tno\tnot reached")
    for name in verdicts[0][1]:
        answers = [found[name].answer for _, found in verdicts]
        print(name, *(answers.count(answer) for answer in (YES, NO, NOT_REACHED)), sep="\t")
    for path, found in verdicts:
        for name, verdict in found.items():
            if verdict.answer != YES:
                print(f"{name}\t{verdict.answer}\t{path}:{verdict.line}\t{verdict.note}")


if __name__ == "__main__":
    main(sys.argv[1:])
