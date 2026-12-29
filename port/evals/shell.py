"""Finds the commands that a shell script runs, and the words of each."""
import re
import shlex

HEREDOC = re.compile(r"^(?P<head>.*?)<<-?\s*(['\"]?)(?P<end>\w+)\2(?P<rest>[^\n]*)\n.*?^\s*(?P=end)$", re.S | re.M)
RUNS_ITS_INPUT = re.compile(r"\b(?:ba|z)?sh\b[^\n;|&]*$")
ASSIGNMENT = re.compile(r"(?:^|[;&|(])[ \t]*(\w+)=(['\"]?)([\w./:@-]+)\2(?=[\s;&|)]|$)", re.M)
BEFORE_A_PROGRAM = re.compile(r"(?:(?:do|then|else|elif|if|while|until|!|\{|command(?!\s+-[vV])|builtin|\w+=(?!\S*\$\()\S*"
                              r"|(?:time|env|exec|nohup|nice|sudo|timeout|xargs)(?:\s+(?:-\S+|\d+\w?|\{\}))*)\s+)*")

# The words at the start of a command that the shell reads as its own. After any other word, such as `command`, they name a program.
SHELL_WORDS = re.compile(r"(?:(?:do|then|else|elif|if|while|until|!|\{|time(?:\s+-p)?)\s+)*(?:(?:for|select)\s)?")
OPENS_A_GROUP = re.compile(r"(?<!\S)(?:\{|if|while|until|for|select)(?=\s)")
CLOSES_A_GROUP = re.compile(r"(?:\}|fi|done)(?=[\s<>]|$)")


def simple_commands(script, piped=False):
    """Each command that a shell script runs, also inside $( ) and backticks. Text in quotes and in a heredoc is not one.

    A variable that the script sets once, to a plain word, is replaced by that word. With `piped`, only the commands that write
    into a pipe, alone or with the group that they stand in. The output of $( ) goes to the command around it and not into its pipe.
    """
    values = ASSIGNMENT.findall(script)
    for name, _, value in values:
        if [other for other, _, _ in values].count(name) > 1:
            continue
        script = re.sub(rf"\$(?:{name}\b|\{{{name}\}})", value, script)
    script = HEREDOC.sub(lambda m: m[0] if RUNS_ITS_INPUT.search(m["head"]) else m["head"] + m["rest"], script)
    found = []  # [command, how many substitutions it stands in, whether it writes into a pipe]

    def scan(at, closer, depth):
        start, quoted, open_groups, group, after_escape = at, False, [], None, None

        def flush(end, into_pipe=False):
            nonlocal group
            text = script[start:end].strip()
            command = text[BEFORE_A_PROGRAM.match(text).end():]
            first = len(found) if group is None else group
            if CLOSES_A_GROUP.match(text) and open_groups:
                first = open_groups.pop()
            open_groups.extend(len(found) for _ in OPENS_A_GROUP.finditer(SHELL_WORDS.match(text + " ")[0]))
            if command:
                found.append([command, depth, False])
            for each in found[first:] if into_pipe else []:
                each[2] = each[2] or each[1] == depth
            group = None

        while at < len(script):
            char = script[at]
            if char == "\\":
                at = after_escape = at + 2
            elif char == "'" and not quoted:
                at = script.find("'", at + 1) + 1 or len(script)
            elif char == '"':
                quoted, at = not quoted, at + 1
            elif script.startswith("$(", at):
                at = scan(at + 2, ")", depth + 1) + 1
            elif char == closer and not quoted:
                break
            elif char == "`":
                at = scan(at + 1, "`", depth + 1) + 1
            elif quoted:
                at += 1
            elif char == "(":
                substitution = script[at - 1:at] in ("<", ">")
                group = group if substitution else len(found)
                at = scan(at + 1, ")", depth + substitution) + 1
            elif char == "#" and script[at - 1:at].strip() == "":
                at = script.find("\n", at) if "\n" in script[at:] else len(script)
            elif char in ";|\n" or char == "&" and ">" not in script[at - 1:at + 2:2]:
                flush(at, char == "|" and script[at + 1:at + 2] != "|" and (script[at - 1:at] != ">" or at == after_escape))
                at = start = at + 1
            else:
                at += 1
        flush(at)
        return at

    scan(0, None, 0)
    return [command for command, _, into_pipe in found if into_pipe or not piped]


def words(command):
    """The words that the shell passes on, without their quotes. A blank inside a word becomes `_`, and `--a=b` becomes two words.
    `--a=--b` stays one, because `--b` is a value there and not an option."""
    try:
        found = shlex.split(command.replace("\\\n", " "))
    except ValueError:
        found = command.split()
    return " ".join(re.sub(r"^(--[\w-]+)=(?!-)", r"\1 ", re.sub(r"\s", "_", word)) for word in found)
