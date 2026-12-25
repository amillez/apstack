"""Finds the commands that a shell script runs, and the words of each."""
import re
import shlex

HEREDOC = re.compile(r"^(?P<head>.*?)<<-?\s*(['\"]?)(?P<end>\w+)\2(?P<rest>[^\n]*)\n.*?^\s*(?P=end)$", re.S | re.M)
RUNS_ITS_INPUT = re.compile(r"\b(?:ba|z)?sh\b[^\n;|&]*$")
ASSIGNMENT = re.compile(r"(?:^|[;&|(])[ \t]*(\w+)=(['\"]?)([\w./:@-]+)\2(?=[\s;&|)]|$)", re.M)
BEFORE_A_PROGRAM = re.compile(r"(?:(?:do|then|else|elif|if|while|until|!|\{|command(?!\s+-[vV])|builtin|\w+=(?!\S*\$\()\S*"
                              r"|(?:time|env|exec|nohup|nice|sudo|timeout|xargs)(?:\s+(?:-\S+|\d+\w?|\{\}))*)\s+)*")


def simple_commands(script):
    """Each command that a shell script runs, also inside $( ) and backticks. Text in quotes and in a heredoc is not one.

    A variable that the script sets once, to a plain word, is replaced by that word.
    """
    values = ASSIGNMENT.findall(script)
    for name, _, value in values:
        if [other for other, _, _ in values].count(name) > 1:
            continue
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


def words(command):
    """The words that the shell passes on, without their quotes. A blank inside a word becomes `_`, and `--a=b` becomes two words.
    `--a=--b` stays one, because `--b` is a value there and not an option."""
    try:
        found = shlex.split(command.replace("\\\n", " "))
    except ValueError:
        found = command.split()
    return " ".join(re.sub(r"^(--[\w-]+)=(?!-)", r"\1 ", re.sub(r"\s", "_", word)) for word in found)
