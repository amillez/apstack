"""Reads a Claude Code transcript, <session-id>.jsonl, into the form of events.py.

The helpers' transcripts are in <session-id>/subagents/, next to the file. The format is internal to Claude Code
and was read from versions 2.1.356 and 2.1.357.
"""
import json
import re
from pathlib import Path

from evals.events import Call, Helper, Prompt, Question, Session, Skill, Text

SKILL_TEXT = re.compile(r"Base directory for this skill: (\S*?([^/\s]+))\n")
TYPED_SKILL = re.compile(r"<command-name>(.*?)</command-name>(?:\s*<command-args>(.*?)</command-args>)?", re.S)
WEB_TOOLS = {"WebFetch", "WebSearch"}
IN_BACKGROUND = re.compile(r"^Command (?:running in background with ID: |.*moved to the background \(ID: )", re.M)


def blocks(content):
    return [{"type": "text", "text": content}] if isinstance(content, str) else content


def plain(content):
    return "\n".join(block.get("text", "") for block in blocks(content or ""))


def in_the_background(record, block):
    """A command can start in the background or move there later. The record of the result says it, and so does the text. A command
    can also print those words, so the text decides only when there is no record and the result is no error."""
    if "toolUseResult" in record:
        return isinstance(record["toolUseResult"], dict) and record["toolUseResult"].get("backgroundTaskId")
    return not block.get("is_error") and IN_BACKGROUND.search(plain(block.get("content")))


def helper_transcripts(path):
    """The transcript of each helper, by the id of the call that started it."""
    folder = path.with_suffix("") / "subagents"
    return {json.loads(meta.read_text())["toolUseId"]: meta.with_name(meta.name.replace(".meta.json", ".jsonl"))
            for meta in folder.glob("*.meta.json")}


def read_helper(path):
    try:
        return read(path) if path else None
    except (OSError, ValueError):
        return None


def read(path):
    path = Path(path)
    records = [(number, json.loads(line)) for number, line in enumerate(path.read_text().splitlines(), 1)]
    records = [(number, record) for number, record in records if record.get("type") in ("user", "assistant")]
    answers = [(number, block) for number, record in records for block in blocks(record["message"]["content"]) if block["type"] == "tool_result"]
    results = {block["tool_use_id"]: (number, plain(block.get("content"))) for number, block in answers}
    errors = {block["tool_use_id"] for _, block in answers if block.get("is_error")}
    in_background = {block["tool_use_id"] for _, record in records for block in blocks(record["message"]["content"])
                     if block["type"] == "tool_result" and in_the_background(record, block)}
    helpers = helper_transcripts(path)
    model = effort = None
    folder = at = next((record["cwd"] for _, record in records if "cwd" in record), None)
    events = []
    for number, record in records:
        message = record["message"]
        if record["type"] == "user":
            text = "\n".join(block["text"] for block in blocks(message["content"]) if block["type"] == "text")
            skill, typed = SKILL_TEXT.match(text), TYPED_SKILL.search(text)
            if record.get("isMeta"):
                if skill:
                    events.append(Skill(number, skill[2], f"{skill[1]}/SKILL.md"))
            elif text and (record.get("origin") or {}).get("kind", "human") == "human":
                events.append(Prompt(number, " ".join(part for part in typed.groups() if part) if typed else text))
            continue
        model, effort, step = message.get("model"), record.get("effort"), message["id"]
        for block in message["content"]:
            if block["type"] == "text":
                events.append(Text(number, step, block["text"], message.get("stop_reason") == "end_turn"))
            if block["type"] != "tool_use":
                continue
            tool, given = block["name"], block["input"]
            result_line, result = results.get(block["id"], (None, ""))
            failed = None if result_line is None or block["id"] in in_background else block["id"] in errors
            if tool == "AskUserQuestion":
                events.append(Question(number, step, json.dumps(given, ensure_ascii=False), None if block["id"] in errors else result_line, holds=True))
            elif tool == "Agent" and block["id"] not in errors:
                own = helpers.get(block["id"])
                events.append(Helper(number, step, given["prompt"], given.get("model"), given.get("effort"), read_helper(own)))
            elif tool == "Bash":
                events.append(Call(number, step, "shell", tool, given["command"], result_line, result, failed, at))
                at = record.get("cwd", at)  # Claude Code writes the record of a call when the command has ended, with the folder that it left the shell in.
            else:
                kind = "web" if tool in WEB_TOOLS else "other"
                events.append(Call(number, step, kind, tool, json.dumps(given, ensure_ascii=False), result_line, result, failed))
    return Session(model, effort, events, folder)
