"""Finds the helpers that a session started with a shell command of an adapter, for every harness.

A reader sees only the harness's own tool. This module adds a Helper after each Call whose command starts one. The operator
saves the helper's own transcript under <name>/helpers/<harness>/, by the harness that the helper ran in, under any file name.
Its first prompt is the brief, as the helper got it. Without that transcript the brief cannot be read.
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
    Start(r"^(?:\S*/)?grok (?:\S+ )*?(?:--prompt-file|-p|--single) ", r" (?:--resume|-r|--continue|-c) ", r" (?:-m|--model) (\S+) ",
          r" (?:--reasoning-effort|--effort) (\S+) ", None),
)


def started_by(call):
    """The (model, effort) that each start in a shell call passed. A call whose starts were all refused has none."""
    found, refusals = [], 0
    for command in simple_commands(call.text):
        text = f"{words(command)} "
        for start in STARTS:
            if re.search(start.command, text) and not re.search(start.other, text):
                model, effort = (re.search(pattern, text) for pattern in (start.model, start.effort))
                found.append((model and model[1], effort and effort[1]))
                refusals = len(re.findall(start.refused, call.result)) if start.refused else 0
    return found if refusals < len(found) else []


def saved_sessions(folder, readers):
    for harness, read in readers.items():
        for path in sorted((folder / harness).glob("*.jsonl")):
            try:
                yield read(path)
            except (OSError, ValueError, KeyError):
                continue


def with_started(session, folder, readers):
    """The session with a Helper for each start. A saved transcript belongs to the first start that passed what it ran on."""
    saved = list(saved_sessions(folder, readers))
    events = []
    for event in session.events:
        events.append(event)
        for model, effort in started_by(event) if isinstance(event, Call) and event.kind == "shell" else ():
            own = next((one for one in saved if (one.model, one.effort) == (model, effort)), None)
            if own:
                saved.remove(own)
            brief = next((prompt.text for prompt in own.events if isinstance(prompt, Prompt)), None) if own else None
            events.append(Helper(event.line, event.step, brief, model, effort, own))
    return session._replace(events=events)
