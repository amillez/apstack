"""Finds the files that a call opens, to tell a project's .apstack/ folder from the user's."""
import json
import os
import re
import shlex
from itertools import product
from typing import NamedTuple, Optional

from evals.shell import simple_commands

VALUE = re.compile(r"(?:^|[;&\s])(\w+)=[\"']?([^\s;\"'$`][^\s;\"'`]*)")
NAME = re.compile(r"\$\{?(\w+)\}?")
BRACES = re.compile(r"(.*?)\{([^{}]*,[^{}]*)\}(.*)")
CHANGES_FOLDER = re.compile(r"(?:^|[;&|(\n]\s*)(?:cd|pushd|popd)\b")

# What a program does with the files that it is given. Any other program may print them or not.
PRINTS = {"cat", "tail", "head", "sed", "awk", "nl", "less", "more", "bat"}
ONLY_LOOKS = {"ls", "test", "[", "[[", "stat", "file", "wc", "du", "tree", "touch", "mkdir", "rm", "cp", "mv", "ln", "realpath", "readlink", "basename", "dirname"}
# Their words are text, or files of a commit.
OPENS_NOTHING = {"echo", "printf", "git", "for", "case", "export", "local"}
# Their first word is a pattern or a script.
SCRIPT_FIRST = {"grep", "egrep", "fgrep", "rg", "sed", "awk"}
TOOL_PATHS = ("file_path", "path", "target_directory")


class File(NamedTuple):
    """`path` is absolute, or starts with ~ when the home folder is not known. It is None when nothing says which folder it starts
    from. It can still hold a glob or a variable. `printed` is None when nothing says whether the call shows the content."""
    word: str
    path: Optional[str]
    printed: Optional[bool]


def files(call, folder, home):
    """Each file or folder that a call opens, in order. A `cd` counts from there on, and so do a variable and a loop."""
    if call.kind == "shell":
        return in_script(call.text, folder, home)
    try:
        given = json.loads(call.text)
    except ValueError:
        return []
    given = given if isinstance(given, dict) else {}
    printed = call.tool == "Read" and call.failed is not True
    return [File(given[key], place(given[key], folder, home), printed) for key in TOOL_PATHS if isinstance(given.get(key), str)]


def place(word, folder, home):
    if word == "~" or word.startswith("~/"):
        return os.path.normpath((home or "~") + word[1:])
    if word.startswith("$"):
        return None
    return os.path.normpath(os.path.join(folder or "", word)) if folder or os.path.isabs(word) else None


def split(command):
    try:
        return shlex.split(command.replace("\\\n", " "), comments=True)
    except ValueError:
        return command.split()


def in_script(script, folder, home):
    # A value that no command of its own sets, such as the one in `A=x B=y`.
    values = {name: [value] for name, value in VALUE.findall(script)}
    found = []

    def expand(word):
        """Each word that the shell makes of one with braces and variables. An unknown variable stays."""
        braces = BRACES.fullmatch(word.replace("${", "$\0"))
        if braces:
            return [each for part in braces[2].split(",") for each in expand(f"{braces[1]}{part}{braces[3]}".replace("$\0", "${"))]
        known = {"PWD": [folder] if folder else None, "HOME": [home or "~"]} | values
        used = [name for name in dict.fromkeys(NAME.findall(word)) if known.get(name)]
        return [NAME.sub(lambda m: dict(zip(used, chosen)).get(m[1], m[0]), word) for chosen in product(*(known[name] for name in used))]

    for command in simple_commands(script):
        given = split(command)
        if not given:
            continue
        program = given[0].rsplit("/", 1)[-1]
        assigned = re.fullmatch(r"(\w+)=(.*)", given[0], re.S)
        if assigned:
            values[assigned[1]] = expand(assigned[2]) if len(given) == 1 and "$(" not in assigned[2] and "`" not in assigned[2] else None
            continue
        if program == "for" and given[2:3] == ["in"]:
            values[given[1]] = [each for word in given[3:] for each in expand(word)]
        if program in ("cd", "pushd"):
            folder = place((expand(given[1]) if len(given) > 1 else ["~"])[0], folder, home)
        if program in ("bash", "sh", "zsh") and len(given) > 2 and re.fullmatch(r"-\w*c", given[1]):
            found += in_script(given[2], folder, home)
        if program in OPENS_NOTHING | {"cd", "pushd", "bash", "sh", "zsh"}:
            continue
        only_names = program == "find" and not {"-exec", "-execdir"} & set(given) and "xargs" not in script or program == "rg" and "--files" in given
        printed = True if program in PRINTS else False if program in ONLY_LOOKS or only_names else None
        if any(re.match(r"1?>", word) for word in given):
            printed = False
        words = [word for at, word in enumerate(given[1:], 1) if not word.startswith("-") and not re.search(r"\d?>", word) and not re.fullmatch(r"\d?>>?", given[at - 1])]
        if program in SCRIPT_FIRST and not {"-e", "-f", "--files"} & set(given):
            words = words[1:]
        for word in words:
            if word.strip("<") and not re.search(r"\s", word):
                found += [File(each, place(each, folder, home), printed) for each in expand(word.lstrip("<").rstrip(")`"))]
    return found
