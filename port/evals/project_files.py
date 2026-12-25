"""Finds the paths to an .apstack folder in a call, and where each one leads."""
import os
import re

from evals.shell import HEREDOC, RUNS_ITS_INPUT

VALUE = re.compile(r"(?:^|[;&\s])(\w+)=[\"']?([^\s;\"']+)")
# A change of the folder, or a word with .apstack in it. The user's folder is `apstack` and has no dot of its own.
STEP = re.compile(r"(?:^|[;&|(\n]\s*|\bdo\s+)cd\s+[\"']?(?P<folder>[^\s;&\"')]+)|(?P<path>[^\s\"'=;(]*\.apstack\b[^\s\"';)]*)")
PATH = re.compile(r"[\w./~$-]*\.apstack")
CHANGES_FOLDER = re.compile(r"(?:^|[;&|(\n]\s*)(?:cd|pushd|popd)\b")


def paths(text, folder, home):
    """(word, absolute path) for each path to an .apstack folder, in order. The path is None when nothing says which folder it
    starts from. A `cd` in the text counts from there on, and so does a variable that the text sets."""
    values = dict(VALUE.findall(text))
    script = HEREDOC.sub(lambda m: m[0] if RUNS_ITS_INPUT.search(m["head"]) else m["head"] + m["rest"], text)
    found = []

    def lead(word):
        word = re.sub(r"\$\{?(\w+)\}?", lambda name: {"PWD": folder, "HOME": home}.get(name[1]) or values.get(name[1], name[0]), word)
        if word == "~" or word.startswith("~/"):
            word = (home or "~") + word[1:]
        if os.path.isabs(word):
            return os.path.normpath(word)
        return os.path.normpath(os.path.join(folder, word)) if folder else None

    for step in STEP.finditer(script):
        if step["folder"]:
            folder = lead(step["folder"])
        elif PATH.match(step["path"]):
            found.append((step["path"], lead(step["path"])))
    return found
