"""Reads a Grok Build transcript, <session-id>.jsonl, into the form of events.py.

The transcript holds no tool results, no model and no effort, and the one of a helper has no ids for its calls. The
database of the session has all of them. The README has the command that writes them to a file: <name>/database.jsonl for
the session, and <name>/subagents/<agent-id>.database.jsonl next to the transcript of a helper. Its first line is the
model, and the others are the messages with calls and the results. The format is internal to Grok Build and was read from
version 2.0.25. A type of line or block that is not listed here stops the reader, because it could hold a call.
"""
import json
import re
from pathlib import Path

from evals.events import Call, Helper, Prompt, Question, Session, Skill, Text

TYPED = re.compile(r"<user_query>\n?(.*?)\n?</user_query>", re.S)
ATTACHED_SKILL = re.compile(r"^Skill Name: (.*)\nPath: (.*)$", re.M)
HARNESS_WROTE = "Perform any necessary follow-up actions"
MODEL_WITH_EFFORT = re.compile(r"(.+)-(low|medium|high|xhigh)")
AGENT_ID = re.compile(r"^Agent ID: ([\w-]+)", re.M)
WAITS = {"AwaitShell", "Await"}
WEB_TOOLS = {"WebFetch", "WebSearch"}
EXIT_CODE = re.compile(r"exit: (\d+)")


def split_model(name):
    """A helper's model and effort are one name, such as grok-4.7-low."""
    found = MODEL_WITH_EFFORT.fullmatch(name or "")
    return found.groups() if found else (name, None)


def read_database(path):
    """The model and the effort that the session ran on, and (input, text of the result, is an error) for each call, in order.

    The text is None when the call has no result."""
    model, *messages = [json.loads(line) for line in path.read_text().splitlines()]
    given = {parameter["id"]: parameter["value"] for parameter in model.get("parameters", [])}
    name, effort = (model["modelId"], given["reasoning_effort"]) if "reasoning_effort" in given else split_model(model["modelId"])
    if given.get("fast") == "true":
        name += "-fast"
    sent = [block for message in messages if message["role"] == "assistant" and isinstance(message["content"], list)
            for block in message["content"] if block["type"] == "tool-call"]
    results = {block["toolCallId"]: (block["result"], failed(message)) for message in messages if message["role"] == "tool" for block in message["content"]}
    return name, effort, [(block["args"], *results.get(block["toolCallId"], (None, False))) for block in sent]


def failed(message):
    return message.get("providerOptions", {}).get("cursor", {}).get("highLevelToolCallResult", {}).get("isError", False)


def read_helper(folder, result):
    found = AGENT_ID.search(result)
    try:
        return read_session(folder / f"{found[1]}.jsonl", folder / f"{found[1]}.database.jsonl", folder) if found else None
    except (OSError, ValueError):
        return None


def read(path):
    folder = Path(path).with_suffix("")
    return read_session(Path(path), folder / "database.jsonl", folder / "subagents")


def read_session(path, database, helpers):
    model, effort, answered = read_database(database)
    answered = iter(answered)
    events = []
    for number, line in enumerate(path.read_text().splitlines(), 1):
        record = json.loads(line)
        if record.get("type") == "turn_ended":
            if record["status"] != "success" and events and isinstance(events[-1], Text):
                events[-1] = events[-1]._replace(ends_turn=False)
            continue
        if record.get("role") not in ("user", "assistant") or any(block["type"] not in ("text", "tool_use") for block in record["message"]["content"]):
            raise ValueError(f"line {number} has a type that the reader does not know")
        blocks = record["message"]["content"]
        if record["role"] == "user":
            text = "\n".join(block["text"] for block in blocks)
            typed = TYPED.search(text)
            if typed and not typed[1].startswith(HARNESS_WROTE):
                events.append(Prompt(number, typed[1]))
                events += [Skill(number, *found) for found in ATTACHED_SKILL.findall(text[typed.end():])]
            continue
        calls = [block for block in blocks if block["type"] == "tool_use"]
        for block in blocks:
            if block["type"] == "text":
                events.append(Text(number, str(number), block["text"], not calls))
                continue
            tool, given = block["name"], block["input"]
            if tool == "CallDynamicTool":
                space, tool, given = given["namespace"], given["toolName"], given.get("arguments", {})
                tool = tool if space == "cursor" else f"{space}__{tool}"
            same, result, error = next(answered, (block["input"], None, False))
            if same != block["input"]:
                raise ValueError(f"line {number} has a call that is not the next one in the database")
            # A line is one message, and the agent sent the next one with every result of this one in the chat.
            result_line, result = (None, "") if result is None else (number + 1, result)
            text = json.dumps(given, ensure_ascii=False)
            if tool == "AskQuestion":
                events.append(Question(number, str(number), text, None if error else result_line, holds=True))
            elif tool == "Task" and not error and "resume" not in given:
                events.append(Helper(number, str(number), given["prompt"], *split_model(given.get("model")), read_helper(helpers, result)))
            elif tool == "Shell":
                code = EXIT_CODE.match(result)
                events.append(Call(number, str(number), "shell", tool, given["command"], result_line, result, error or (code and code[1] != "0"), given.get("working_directory")))
            else:
                kind = "wait" if tool in WAITS else "web" if tool in WEB_TOOLS else "other"
                events.append(Call(number, str(number), kind, tool, text, result_line, result, None if result_line is None else error))
    if next(answered, None):
        raise ValueError("the database has a call that the transcript does not have")
    return Session(model, effort, events)
