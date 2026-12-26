"""The plain form of one session. A reader per harness writes it, and the judges read nothing else.

`line` is the 1-based line of the transcript that holds the event. Events are in the order that the agent
sent them, and several can share a line. `step` is equal for everything that the agent sent in one message,
before it saw any result. `result_line` is None while a call has no result, or a question no answer.
"""
from typing import NamedTuple, Optional


class Prompt(NamedTuple):
    """What the user typed. A report that comes back from a helper is not a prompt."""
    line: int
    text: str


class Skill(NamedTuple):
    """The harness put the text of a skill into the chat. `path` is its SKILL.md."""
    line: int
    name: str
    path: str


class Text(NamedTuple):
    """What the agent wrote to the user."""
    line: int
    step: str
    text: str
    ends_turn: bool


class Call(NamedTuple):
    """`kind` is shell, web, wait or other. A wait does nothing but let time pass, such as a sleep tool. `text` is the
    shell command as sent, or the input of another tool. `failed` is None when the transcript does not say how the call ended,
    such as a command that went on in the background. A shell call with several commands ends as its last one did.
    `folder` is where the shell stood when the command started, or None when the transcript does not say."""
    line: int
    step: str
    kind: str
    tool: str
    text: str
    result_line: Optional[int]
    result: str
    failed: Optional[bool] = None
    folder: Optional[str] = None


class Question(NamedTuple):
    """A question through a question tool. `holds` is whether the tool holds the session until the user answers. When it does
    not, the answer comes as a Prompt. An error or a refusal is not an answer."""
    line: int
    step: str
    text: str
    result_line: Optional[int]
    holds: bool


class Helper(NamedTuple):
    """The start of a helper, with the harness's own tool or with a command of an adapter. A start that was refused or that failed is a Call. `model` and `effort`
    are what the start passed.
    `brief` is None when the transcript holds it in a form that cannot be read, such as encrypted.
    `session` is the helper's own session, or None when its transcript is not there or cannot be read."""
    line: int
    step: str
    brief: Optional[str]
    model: Optional[str]
    effort: Optional[str]
    session: Optional["Session"]


class Session(NamedTuple):
    """`model` and `effort` are what the agent ran on. `folder` is where the session started, or None when the transcript
    does not say. `closed_early` is whether the operator closed the session before its final reply. No transcript says so."""
    model: Optional[str]
    effort: Optional[str]
    events: list
    folder: Optional[str] = None
    closed_early: bool = False
