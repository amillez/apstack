"""Finds the helpers that a session started with a shell command of an adapter, for every harness.

A reader sees only the harness's own tool. This module adds a Helper after each Call whose command starts one. The operator
saves the helper's own transcript under <name>/helpers/<harness>/, by the harness that the helper ran in, under any file name.
Its first prompt is the brief, as the helper got it. Without that transcript the brief cannot be read, and a start that
was refused or that failed is no helper.
"""
import re
from typing import NamedTuple, Optional

from evals.events import Call, Helper, Prompt
from evals.shell import simple_commands, words


class Start(NamedTuple):
    """Patterns for the words of one command. `other` marks a command that starts no new helper. `refused` is what a result
    says for each start that the program refused, or None when it refuses none before the agent runs."""
    command: str
    other: str
    model: str
    effort: str
    refused: Optional[str]


STARTS = (
    # adapters/t3-code/subagent.md
    Start(r"^(?:\S*/)?t3 (?:\S+ )*?thread start ", r" (?:--help|-h) ", r" --model (\S+) ", r" --option (?:effort|reasoningEffort)=(\S+) ",
          r"is not advertised by provider|rejected options:|is disabled for project|No T3 Code project matches"),
    # adapters/grok-build/subagent.md
    Start(r"^(?:\S*/)?grok (?:\S+ )*?(?:(?:--prompt-file|--single)[ =]|-p )", r" (?:--help|-h|--resume|-r|--continue|-c) ", r" (?:-m|--model) (\S+) ",
          r" (?:--reasoning-effort|--effort) (\S+) ", None),
)


def started_by(call):
    """The (model, effort) that each start in a shell call passed."""
    found = []
    for command in simple_commands(call.text):
        text = f"{words(command)} "
        for start in STARTS:
            if re.search(start.command, text) and not re.search(start.other, text):
                model, effort = (re.search(pattern, text) for pattern in (start.model, start.effort))
                found.append((model and model[1], effort and effort[1]))
    return found


def refusals(call):
    return sum(len(re.findall(start.refused, call.result)) for start in STARTS if start.refused)


def saved_sessions(folder, readers):
    for harness, read in readers.items():
        for path in sorted((folder / harness).glob("*.jsonl")):
            try:
                yield read(path)
            except (OSError, ValueError, KeyError):
                continue


def with_started(session, folder, readers):
    """The session with a Helper for each start. A saved transcript belongs to the first start that passed what it ran on. A
    start that passed a variable, as in a loop, stands for the transcripts that no other start claims, by file name.

    A result does not say which start of its call was refused or failed. So a call with one claims its transcripts last, and
    a start that is left without one started no helper."""
    saved = list(saved_sessions(folder, readers))
    calls = [event for event in session.events if isinstance(event, Call) and event.kind == "shell"]
    starts = [(event, start) for event in sorted(calls, key=lambda call: bool(call.failed or refusals(call))) for start in started_by(event)]
    owned = []
    for event, (model, effort) in starts:
        own = next((one for one in saved if (one.model, one.effort) == (model, effort)), None)
        if own:
            saved.remove(own)
        owned.append((event, model, effort, own))
    helpers, refused = {}, {id(event): refusals(event) for event in calls}
    for event, model, effort, own in owned:
        several = saved if own is None and "$" in f"{model}{effort}" else []
        for ran in list(several) or [own]:
            if ran is None and (event.failed or refused[id(event)]):
                refused[id(event)] -= 1
                continue
            brief = next((prompt.text for prompt in ran.events if isinstance(prompt, Prompt)), None) if ran else None
            passed = (ran.model, ran.effort) if several else (model, effort)
            helpers.setdefault(id(event), []).append(Helper(event.line, event.step, brief, *passed, ran))
        if several:
            saved = []
    return session._replace(events=[each for event in session.events for each in (event, *helpers.get(id(event), ()))])
