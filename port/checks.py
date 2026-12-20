#!/usr/bin/env python3
"""apstack port checks. Run from anywhere in the repo.

  python3 port/checks.py          runs checks A, B and C
  python3 port/checks.py a c      runs only the named checks

A  banned names: a ported, verbatim or added file names no banned tool, product or bot.
B  1:1 diff: unported and verbatim files equal vendor. Each hunk of a ported file
   touches a vendor line that held a banned name, or has a row in port/exceptions.tsv.
C  ledger completeness: every file on main and every vendor file has exactly one row.

The vendor snapshot is the merge base of HEAD and APSTACK_VENDOR_REF (default
origin/vendor, else vendor), so a sync pushed to vendor but not yet merged into
main does not fail checks on other branches.
"""
import csv
import os
import re
import subprocess
import sys
from fnmatch import fnmatch

LEDGER = "port/ledger.tsv"
EXCEPTIONS = "port/exceptions.tsv"
BANNED = "port/banned-names.tsv"

# status: (file is on main, file is in vendor)
STATUSES = {
    "unported": (True, True),
    "ported": (True, True),
    "verbatim": (True, True),
    "added": (True, False),
    "deferred": (False, True),
    "removed": (False, True),
}
NEEDS_NOTE = {"deferred", "removed"}
SCANNED = {"ported", "verbatim", "added"}
MUST_EQUAL_VENDOR = {"unported", "verbatim"}

# Files that may name tools. Checks A and B skip them. `*` also matches `/`.
EXEMPT = [
    "LICENSE",
    "CREDITS.md",
    "DESIGN.md",
    "port/*",
    ".github/*",
    "skills/setup-apstack/adapters/*",
    "skills/setup-apstack/sheets/*",
]

HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@")
LINES = re.compile(r"^\d+,\d+$")


def git(*args, ok_codes=(0,)):
    proc = subprocess.run(["git", *args], capture_output=True, encoding="utf-8", errors="replace")
    if proc.returncode not in ok_codes:
        sys.exit(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc


def exempt(path):
    return any(fnmatch(path, pattern) for pattern in EXEMPT)


def read_tsv(path, columns, problems):
    """Rows as (line number, dict). Malformed rows go to `problems`."""
    if not os.path.exists(path):
        problems.append(f"{path} is missing")
        return []
    with open(path, newline="", encoding="utf-8") as f:
        lines = list(csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE))
    if not lines or lines[0] != columns:
        problems.append(f"{path}:1: header must be {chr(9).join(columns)!r}")
        return []
    rows = []
    for number, fields in enumerate(lines[1:], start=2):
        if len(fields) != len(columns):
            problems.append(f"{path}:{number}: expected {len(columns)} tab-separated fields, got {len(fields)}")
            continue
        rows.append((number, dict(zip(columns, fields))))
    return rows


class Repo:
    def __init__(self):
        os.chdir(git("rev-parse", "--show-toplevel").stdout.strip())
        self.base = self._vendor_base()
        self.main_files = {p for p in git("ls-files", "-z").stdout.split("\0") if p and os.path.lexists(p)}
        self.vendor_files = set(filter(None, git("ls-tree", "-r", "-z", "--name-only", self.base).stdout.split("\0")))
        self.parse_problems = []
        self.ledger = read_tsv(LEDGER, ["path", "status", "note"], self.parse_problems)
        self.exceptions = read_tsv(EXCEPTIONS, ["path", "vendor_lines", "reason"], self.parse_problems)
        self.status = {row["path"]: row["status"] for _, row in self.ledger}
        self.banned = self._banned()

    def _vendor_base(self):
        refs = [os.environ["APSTACK_VENDOR_REF"]] if os.environ.get("APSTACK_VENDOR_REF") else ["origin/vendor", "vendor"]
        for ref in refs:
            if git("rev-parse", "--verify", "--quiet", ref, ok_codes=(0, 1)).returncode == 0:
                return git("merge-base", "HEAD", ref).stdout.strip()
        sys.exit(f"no vendor branch found (tried {', '.join(refs)}). Fetch it first.")

    def _banned(self):
        skills = sorted({p.split("/")[1] for p in self.main_files | self.vendor_files
                         if re.fullmatch(r"skills/[^/]+/SKILL\.md", p)})
        skill = "(?:" + "|".join(map(re.escape, skills)) + ")"
        banned = []
        for number, row in read_tsv(BANNED, ["name", "pattern", "source"], self.parse_problems):
            try:
                banned.append((row["name"], re.compile(row["pattern"].replace("{skill}", skill))))
            except re.error as error:
                self.parse_problems.append(f"{BANNED}:{number}: bad pattern: {error}")
        return banned

    def names_in(self, line):
        return [name for name, pattern in self.banned if pattern.search(line)]


def check_a(repo):
    problems = []
    for _, row in repo.ledger:
        path = row["path"]
        if row["status"] not in SCANNED or exempt(path) or not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="replace") as f:
            for number, line in enumerate(f, start=1):
                for name in repo.names_in(line):
                    problems.append(f"{path}:{number}: banned name {name} in a {row['status']} file")
    return problems


def hunks(repo, path):
    """(vendor_lines, removed lines) for each hunk of `path` against the vendor snapshot."""
    diff = git("diff", "-U0", "--no-color", "--no-ext-diff", "--no-renames", "--diff-algorithm=myers",
               repo.base, "--", path).stdout
    found = []
    for line in diff.splitlines():
        match = HUNK.match(line)
        if match:
            found.append((f"{match[1]},{match[2] if match[2] is not None else 1}", []))
        elif found and line.startswith("-"):
            found[-1][1].append(line[1:])
    return found


def check_b(repo):
    problems = []
    excepted = {(row["path"], row["vendor_lines"]) for _, row in repo.exceptions}
    used = set()
    for _, row in repo.ledger:
        path, status = row["path"], row["status"]
        if exempt(path) or not os.path.isfile(path):
            continue
        if status in MUST_EQUAL_VENDOR:
            if git("diff", "--quiet", repo.base, "--", path, ok_codes=(0, 1)).returncode:
                problems.append(f"{path}: {status} but differs from vendor. Restore it or mark it ported.")
        elif status == "ported":
            found = hunks(repo, path)
            if not found:
                problems.append(f"{path}: ported but equal to vendor. Mark it verbatim.")
            for lines, removed in found:
                if (path, lines) in excepted:
                    used.add((path, lines))
                elif not any(repo.names_in(line) for line in removed):
                    problems.append(f"{path}: hunk at vendor lines {lines} touches no line with a banned name. "
                                    f"Undo it, or add a row to {EXCEPTIONS} with a reason.")
    for number, row in repo.exceptions:
        if (row["path"], row["vendor_lines"]) not in used:
            problems.append(f"{EXCEPTIONS}:{number}: no hunk of {row['path']} at vendor lines {row['vendor_lines']}")
    return problems


def check_c(repo):
    problems = list(repo.parse_problems)
    paths = [row["path"] for _, row in repo.ledger]
    for (number, row), previous in zip(repo.ledger[1:], paths):
        if row["path"] <= previous:
            problems.append(f"{LEDGER}:{number}: {row['path']} is a duplicate or out of order. Keep rows sorted by path.")
    for number, row in repo.ledger:
        path, status = row["path"], row["status"]
        if status not in STATUSES:
            problems.append(f"{LEDGER}:{number}: unknown status {status!r}")
            continue
        on_main, in_vendor = STATUSES[status]
        if on_main and path not in repo.main_files:
            problems.append(f"{LEDGER}:{number}: {path} is {status} but not a tracked file on main")
        if not on_main and path in repo.main_files:
            problems.append(f"{LEDGER}:{number}: {path} is {status} but still on main")
        if in_vendor and path not in repo.vendor_files:
            problems.append(f"{LEDGER}:{number}: {path} is {status} but not in vendor")
        if not in_vendor and path in repo.vendor_files:
            problems.append(f"{LEDGER}:{number}: {path} is {status} but exists in vendor")
        if status in NEEDS_NOTE and not row["note"].strip():
            problems.append(f"{LEDGER}:{number}: {path} is {status} and needs a note with the reason")
    for path in sorted(repo.main_files - set(paths)):
        problems.append(f"{path}: on main with no ledger row")
    for path in sorted(repo.vendor_files - set(paths)):
        problems.append(f"{path}: in vendor with no ledger row")
    seen = set()
    for number, row in repo.exceptions:
        key = (row["path"], row["vendor_lines"])
        if key in seen:
            problems.append(f"{EXCEPTIONS}:{number}: duplicate exception")
        seen.add(key)
        if repo.status.get(row["path"]) != "ported":
            problems.append(f"{EXCEPTIONS}:{number}: {row['path']} is not a ported file")
        if not LINES.match(row["vendor_lines"]):
            problems.append(f"{EXCEPTIONS}:{number}: vendor_lines must be start,count as in the hunk header")
        if not row["reason"].strip():
            problems.append(f"{EXCEPTIONS}:{number}: exception needs a reason")
    return problems


CHECKS = {"a": ("banned names", check_a), "b": ("1:1 diff", check_b), "c": ("ledger completeness", check_c)}


def main(argv):
    selected = argv or list(CHECKS)
    unknown = [name for name in selected if name not in CHECKS]
    if unknown:
        sys.exit(f"unknown check {', '.join(unknown)}. Use a, b or c.")
    repo = Repo()
    failed = False
    for key in selected:
        title, check = CHECKS[key]
        problems = check(repo)
        for problem in problems:
            print(f"FAIL check {key.upper()} ({title}): {problem}")
        if not problems:
            print(f"ok   check {key.upper()} ({title})")
        failed = failed or bool(problems)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
