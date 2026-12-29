"""Reads a Codex transcript, rollout-<time>-<thread-id>.jsonl, into the form of events.py.

Codex keeps the transcripts of helpers next to it, for every session of the day. The reader looks for them in a
folder with the name of the saved transcript, <name>/, under any file name, and knows each by the id in its first
line. The format is internal to Codex and was read from version 0.180.0. A type of line that is not listed here
stops the reader, because it could hold a call.
"""
import json
import re
from pathlib import Path

from evals.events import Call, Helper, Prompt, Question, Session, Skill, Text

LINES = {"session_meta", "turn_context", "event_msg", "response_item", "token_usage_record", "world_state", "inter_agent_communication_metadata"}
ITEMS = {"message", "agent_message", "reasoning", "additional_tools", "function_call", "function_call_output", "custom_tool_call", "custom_tool_call_output"}
SKILL_BLOCK = re.compile(r"<skill>\n<name>(.*?)</name>\n<path>(.*?)</path>\n")
WAITS = {"sleep", "wait", "wait_agent"}

# An `exec` call holds JavaScript, which calls the other tools. A command that the script puts together is not a literal.
NESTED_TOOL = re.compile(r"\btools\.(\w+)\s*\(")
LITERAL_COMMAND = re.compile(r"""\bcmd["']?\s*:\s*("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|`(?:[^`\\$]|\\.|\$(?!\{))*`)\s*[,}]""", re.S)
STILL_RUNS = re.compile(r"\bsession_id\W+(\d+)")
ESCAPE = re.compile(r"\\(?:u\{([0-9a-fA-F]+)\}|u([0-9a-fA-F]{4})|x([0-9a-fA-F]{2})|(.))", re.S)
ESCAPED = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v", "0": "\0", "\n": ""}


def literal_commands(script):
    def character(found):
        code = found[1] or found[2] or found[3]
        return chr(int(code, 16)) if code else ESCAPED.get(found[4], found[4])
    return [ESCAPE.sub(character, literal[1:-1]) for literal in LITERAL_COMMAND.findall(script)]


def plain(content):
    return content if isinstance(content, str) else "\n".join(block.get("text", "") for block in content or [])


def own_records(records):
    """A helper that was started with the history of the chat has a copy of that history before its first task."""
    if not {"parent_thread_id", "forked_from_id"} <= records[0][1]["payload"].keys():
        return records
    first = next((at for at, (_, record) in enumerate(records) if record["payload"].get("type") == "task_started"
                  and record["payload"]["turn_attribution"]["initiating_agent_path"]), len(records))
    return records[first:]


def finished(output):
    """The script has completed, and its output names no command that still runs."""
    return output.startswith("Script completed") and not STILL_RUNS.search(output)


def running(output):
    """The session ids of the commands that still run, from the results that Codex gave the script.

    What a command printed is one string in its result, so an id in it does not count.
    """
    found, values = [], []
    for block in output if isinstance(output, list) else []:
        try:
            values.append(json.loads(block.get("text", "")))
        except ValueError:
            pass  # not a result
    while values:
        value = values.pop()
        if isinstance(value, dict) and {"chunk_id", "session_id"} <= value.keys():
            found.append(str(value["session_id"]))
        values += value.values() if isinstance(value, dict) else value if isinstance(value, list) else []
    return found


def shell_commands(records):
    """[command, line of its end, output, whether it failed, its folder] for each command, by the line of the `exec` call that ran it.

    Codex logs a command when it ends, with no id of the call. So a command belongs to the call whose output gave its
    process as a session that still runs, or else to the oldest call that names it and still waits for it, or else to the
    last call before it. A call that starts no command, or whose script names the session, only looks at it. When the
    process has ended, Codex can give out the id again. A finished script waits for none. What it names and did not run
    was in a part that it did not reach.
    """
    calls, numbers, scripts, sessions, ended = {}, {}, {}, {}, {}
    for number, record in records:
        payload = record["payload"]
        if payload.get("type") == "custom_tool_call" and payload["name"] == "exec":
            calls[number] = [[command, None, "", None, None] for command in literal_commands(payload["input"])]
            numbers[payload["call_id"]], scripts[number] = number, payload["input"]
        elif payload.get("type") == "custom_tool_call_output" and payload["call_id"] in numbers:
            call = numbers[payload["call_id"]]
            starts, looks_at = "exec_command" in NESTED_TOOL.findall(scripts[call]), STILL_RUNS.findall(scripts[call])
            for session in running(payload["output"]):
                if starts and session not in looks_at and ended.get(session, 0) < call:
                    sessions.setdefault(session, call)
            if finished(plain(payload["output"])):
                calls[call] = [command for command in calls[call] if command[1]]
        elif payload.get("type") == "item_completed" and payload["item"]["type"] == "CommandExecution":
            text = payload["item"]["command"][-1]
            process = payload["item"].get("process_id")
            call, ended[process] = sessions.pop(process, None), number
            waiting = calls.values() if call is None else [calls[call]]
            ran = next((command for commands in waiting for command in commands if command[0] == text and command[1] is None), None)
            if ran is None:
                ran = [text, None, "", None, None]
                calls[max(calls) if call is None else call].append(ran)
            code = payload["item"].get("exit_code")
            ran[1:] = number, payload["item"]["aggregated_output"], None if code is None else code != 0, payload["item"].get("cwd", "").removeprefix("file://") or None
    return calls


def helper_transcripts(folder):
    """The transcript of each helper, by its thread id."""
    found = {}
    for path in folder.glob("*.jsonl"):
        with path.open() as lines:
            found[json.loads(lines.readline())["payload"]["id"]] = path
    return found


def read_helper(activity, helpers):
    try:
        return read(helpers[activity["agent_thread_id"]], helpers)
    except (OSError, ValueError, KeyError):
        return None


def read(path, helpers=None):
    path = Path(path)
    records = own_records([(number, json.loads(line)) for number, line in enumerate(path.read_text().splitlines(), 1)])
    for number, record in records:
        if record["type"] not in LINES or record["type"] == "response_item" and record["payload"]["type"] not in ITEMS:
            raise ValueError(f"line {number} has a type that the reader does not know: {record['type']} {record['payload'].get('type')}")
    if helpers is None:
        helpers = helper_transcripts(path.with_suffix(""))
    payloads = [(number, record["payload"]) for number, record in records]
    outputs = {payload["call_id"]: (number, plain(payload["output"])) for number, payload in payloads if payload.get("type") in ("function_call_output", "custom_tool_call_output")}
    started = {payload["item"]["agent_path"]: payload["item"] for _, payload in payloads
               if payload.get("type") == "item_completed" and payload["item"]["type"] == "SubAgentActivity" and payload["item"]["kind"] == "started"}
    commands = shell_commands(records)
    model = effort = None
    step, events = 0, []
    for number, record in records:
        payload = record["payload"]
        kind = payload.get("type")
        if record["type"] == "turn_context":
            model, effort = payload["model"], payload["effort"]
        elif record["type"] == "token_usage_record":
            step += 1  # Codex writes one at the end of each message of the model.
        elif kind == "task_complete":
            if events and isinstance(events[-1], Text) and not events[-1].ends_turn:
                events[-1] = events[-1]._replace(ends_turn=True)
            else:
                events.append(Text(number, str(step), "", True))
        elif kind == "message" and payload["role"] == "user":
            parts, text = payload["internal_chat_message_metadata_passthrough"]["content_item_kinds"], plain(payload["content"])
            if "user.text" in parts:
                events.append(Prompt(number, text))
            if "skills.selected_skill_instructions" in parts:
                events += [Skill(number, *found) for found in SKILL_BLOCK.findall(text)]
        elif kind == "message" and payload["role"] == "assistant":
            events.append(Text(number, str(step), plain(payload["content"]), False))
        elif kind in ("function_call", "custom_tool_call"):
            tool, given = payload["name"], payload.get("input") or payload.get("arguments") or ""
            result_line, result = outputs.get(payload["call_id"], (None, ""))
            if tool == "exec":
                ran, nested = commands[number], NESTED_TOOL.findall(given)
                if "exec_command" in nested and not ran and not finished(result):
                    raise ValueError(f"line {number} runs a command that the reader cannot see")
                others = [name for name in nested if name != "exec_command"]
                events += [Call(number, str(step), "shell", "exec_command", *command) for command in ran]
                events += [Call(number, str(step), "web" if name.startswith("web__") else "other", name, given, result_line, result) for name in others]
                if not ran and not others:
                    events.append(Call(number, str(step), "other", tool, given, result_line, result))
            elif tool == "request_user_input_async":
                events.append(Question(number, str(step), given, None, holds=False))
            elif tool == "spawn_agent" and (activity := started.get(started_path(result))):
                start = json.loads(given)
                events.append(Helper(number, str(step), None, start.get("model"), start.get("reasoning_effort"), read_helper(activity, helpers)))
            else:
                events.append(Call(number, str(step), "wait" if tool in WAITS else "other", tool, given, result_line, result))
    return Session(model, effort, events, next((payload["cwd"] for _, payload in payloads if "cwd" in payload), None))


def started_path(result):
    """The reply to a start is the helper's path, or a plain sentence when Codex refused it."""
    try:
        return json.loads(result)["task_name"]
    except ValueError:
        return None
