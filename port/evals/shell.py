"""Finds the commands that a shell script runs, and the words of each."""
import re
import shlex

ANSI_QUOTE = re.compile(r"(?<!\$)\$'(?:[^'\\]|\\.)*'?", re.S)
ARITHMETIC = re.compile(r"\(\((?:[^()]|\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))*\)\)")
HEREDOC = re.compile(r"<<(-?)[ \t]*((?:'[^'\n]*'|\"[^\"\n]*\"|\\.|[^\s;|&<>()`'\"\\])+)")
RUNS_ITS_INPUT = re.compile(r"\b(?:ba|z)?sh\b[^\n;|&]*$")
ASSIGNMENT = re.compile(r"(?:^|[;&|(])[ \t]*(\w+)=(['\"]?)([\w./:@-]+)\2(?=[\s;&|)]|$)", re.M)
BEFORE_A_PROGRAM = re.compile(r"(?:(?:do|then|else|elif|if|while|until|!|\{|command(?!\s+-[vV])|builtin|\w+=(?!\S*\$\()\S*"
                              r"|(?:time|env|exec|nohup|nice|sudo|timeout|xargs)(?:\s+(?:-\S+|\d+\w?|\{\}))*)\s+)*")

OPENS_A_GROUP = re.compile(r"(?<!\S)(?:\{|if|while|until|for|select)(?=\s)")
CLOSES_A_GROUP = re.compile(r"(?:\}|fi|done)(?![\w-])")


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
    found = []  # [command, how many substitutions it stands in, whether it writes into a pipe]
    kept = -1  # the end of the last line that opens a heredoc whose text a shell runs

    def scan(at, closer, depth, expansions=()):
        """`expansions` has the end of each ${ }, $[ ] and (( )) around `at`, and whether it is in quotes. No comment or heredoc starts in one."""
        nonlocal script, kept
        start, quoted, open_groups, group, after_escape = at, False, [], None, None

        def flush(end, into_pipe=False):
            nonlocal group
            text = script[start:end].strip()
            command = text[BEFORE_A_PROGRAM.match(text).end():]
            first = len(found) if group is None else group
            if CLOSES_A_GROUP.match(command) and open_groups:
                first = open_groups.pop()
            before = text[:len(text) - len(command)] + command.partition(" ")[0] + " "
            open_groups.extend(len(found) for _ in OPENS_A_GROUP.finditer(before))
            if command:
                found.append([command, depth, False])
            for each in found[first:] if into_pipe else []:
                each[2] = each[2] or each[1] == depth
            group = None

        while at < len(script):
            char = script[at]
            if char == "\\":
                at = after_escape = at + 2
            elif script[at:at + 2] in ("${", "$["):
                expansions, at = (*expansions, ("}" if script[at + 1] == "{" else "]", quoted)), at + 2
            elif expansions and (char, quoted) == expansions[-1]:
                expansions, at = expansions[:-1], at + 1
            elif char == "$" and not quoted and (ansi := ANSI_QUOTE.match(script, at)):
                at = ansi.end()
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
                at = scan(at + 1, ")", depth + substitution, expansions or ("))",) * bool(ARITHMETIC.match(script, at - 1))) + 1
            elif script.startswith("<<<", at):
                at += 3
            elif char == "<" and not expansions and (here := HEREDOC.match(script, at)):
                mark = re.escape(re.sub(r"\\(.)|['\"]", r"\1", here[2]))
                text = re.compile(r"((?:\\.|[^\\\n])*?(?:(?<=[\s;|&()])#[^\n]*)?)\n(?:[^\n]*\n)*?" + r"\t*" * len(here[1]) + mark + r"(?=\n|\Z)", re.S).match(script, here.end())
                if text and RUNS_ITS_INPUT.search(script, 0, at):
                    kept = text.end(1)
                if text and at > kept:
                    script = script[:at] + text[1] + script[text.end():]
                else:
                    at = here.end()
            elif char == "#" and not expansions and (script[at - 1:at].strip() == "" or script[at - 1] in ";|&(" and at != after_escape):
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
