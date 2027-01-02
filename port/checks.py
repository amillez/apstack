#!/usr/bin/env python3
"""apstack port checks. Run from anywhere in the repo.

  python3 port/checks.py          runs checks A, B and C
  python3 port/checks.py a c      runs only the named checks
  python3 port/checks.py report   prints the policy rows this branch adds, changes or drops. Never fails.

The checks read the Git index, so stage your changes before you run them.

A  banned names: a core file whose status is ported, verbatim or added is UTF-8 text and
   names no banned tool, product or bot. A match of a ban does not count when a rule in
   port/allowed-names.tsv for that ban matches a span of the line that covers it.
   Each row of port/name-exceptions.tsv lets one line hold the one name the row allows. A file
   is core unless port/adapters-and-sheets.tsv declares it or it is repo metadata. The user
   docs, README.md, docs/guide/ and skills/poteto-help/, tell a person what to type. So the
   two bans on a skill's name, in backticks or in bold, do not apply to them. All others do.
   The golden test files of statechart, the .out files under skills/statechart/scripts/test/, may
   hold the name pstack while their status is verbatim, because check B then holds them equal to vendor.
   A file under skills/ whose status is added, an adapter or a sheet too, holds no word of a
   proof status and no date. Agents read these files, and port/proofs.tsv holds the status.
B  1:1 diff: a file that came from vendor keeps its vendor mode. Its vendor source is its
   own path, or the source of an approved move in port/moves.tsv. An unported or verbatim
   file equals its vendor source. A ported file differs from it in text hunks. In each hunk,
   every removed nonblank vendor line holds a banned name, and the hunk adds as many nonblank
   lines as it removes, unless port/hunk-exceptions.tsv records that exact hunk. A replacement
   line holds a letter or a digit, and a hunk opens no more HTML comments than it removes, so
   filler does not stand in for a deleted line. A deleted line needs a row with its reason.
   Where a removed line holds a banned name, each of its sentences that holds none is in the
   hunk's new text word for word, unless port/sentence-exceptions.tsv records the sentence with a
   reason. A sentence ends at the end of a line or a table cell, and at . ! or ?, with any closing
   marks, before a space. The check knows the abbreviations "e.g." and "i.e.", and no others. A
   clause after a colon or a dash belongs to its sentence. The check misses two cases, an end before
   a closing HTML tag and a cell in a table row with no leading pipe. The vendor snapshot has neither.
   Outside the recorded exceptions and these two cases, check B proves that only lines and sentences
   with a banned name changed and that no line vanished. It cannot prove that a replacement keeps the
   instruction, that an added sentence belongs there, or that the lines and sentences of one hunk keep
   their order. Review of the word diff covers that.
   The comparison leaves out a SKILL.md's capabilities declaration, `  apstack-capabilities:
   <names>` under `metadata:` in the frontmatter, and the start check, the START_CHECK line that
   opens the body of a SKILL.md with a declaration, right under its title, with a blank line
   after it. No other line of a core file is START_CHECK. The declared names are sorted and
   equal the ones that the skill's core files name as "the `<name>` capability". Each has a
   section in skills/setup-apstack/references/capabilities.md.
   A file named in port/copied-text.tsv holds text from a source that is not in vendor. All of it below
   the first `---` line, or the whole file when it has none, has the row's number of lines and its
   digest, so the copied text stays as its source wrote it.
C  ledger completeness: every file on main and every vendor file is accounted for exactly
   once, every file on main is a regular file, a vendor file that an approved move covers is
   not removed, every declared adapter or sheet is on main, and only the areas DESIGN.md
   defers are deferred. A new file that git pairs with a vendor file prints a note.

The vendor snapshot is the commit named in port/vendor-snapshot. It must be on the vendor
branch and in the history of HEAD, so vendor syncs land as merge commits. During a merge,
the history of MERGE_HEAD counts too, so a resolved merge can be checked before its commit.
"""
import csv
import hashlib
import io
import os
import re
import subprocess
import sys
from collections import Counter, namedtuple

LEDGER = "port/ledger.tsv"
MOVES = "port/moves.tsv"
DECLARED = "port/adapters-and-sheets.tsv"
HUNK_EXCEPTIONS = "port/hunk-exceptions.tsv"
NAME_EXCEPTIONS = "port/name-exceptions.tsv"
SENTENCE_EXCEPTIONS = "port/sentence-exceptions.tsv"
COPIED = "port/copied-text.tsv"
BANNED = "port/banned-names.tsv"
ALLOWED = "port/allowed-names.tsv"
PROOFS = "port/proofs.tsv"
SNAPSHOT = "port/vendor-snapshot"
CAPABILITIES = "skills/setup-apstack/references/capabilities.md"
VENDOR_REFS = ["origin/vendor", "vendor"]
MAIN_REFS = ["origin/main", "main"]

# status: (file is on main, file came from vendor)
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

# A file is core text unless it is declared an adapter or a sheet, or it is repo metadata.
# Check A scans only core files.
DECLARED_KINDS = {"adapter": "skills/setup-apstack/adapters/", "sheet": "skills/setup-apstack/sheets/"}
META = ["CREDITS.md", "DESIGN.md", "port/", ".github/"]
USER_DOCS = ["README.md", "docs/guide/", "skills/poteto-help/"]
SKILL_NAME_BANS = {"skill by bold name", "skill by slash command"}
DEFERRABLE = ["skills/make-bot-ui/", "automations/benny/"]
REGULAR_MODES = {"100644", "100755"}
MODE_NAMES = {"120000": "symlink", "160000": "submodule"}

# The saved TLC output of the statechart tests holds upstream's own paths. DESIGN.md exempts it from this one ban.
GOLDEN_FILE = re.compile(r"skills/statechart/scripts/test/.+\.out")
GOLDEN_BAN = "pstack"

# "Did not run" and "These ran" count only with a capital letter, because an instruction can say "a check that did not run".
# "Can be matched" does not say that anything was matched.
PROOF_STATUS = re.compile(r"(?i)\b(?:unproven|not run yet|ran a real task|seen here|not tested|20\d\d-\d\d-\d\d"
                          r"|(?-i:Did not run|These ran)|source: docs"
                          r"|nobody has checked|nothing here ran|how (?:these commands|its facts) were checked"
                          r"|(?<!be )matched against (?:the|their) help output"
                          r"|ran (?:here|there|by hand|in the form shown|with other input|against a fake)|as far as the docs say)\b")
# In a code span, these are text to read or write.
SPAN_TEXT = re.compile(r"\b(?:Did not run|These ran|(?i:source: docs))\b")
# A condition, or an order to report, does not state what was tested. It ends at a comma, a semicolon, an opening
# parenthesis, a pipe outside a code span, or the end of the sentence, so a status after it still counts. It also ends at a
# date, which always counts. The first group matches a whole code span and keeps it, so a word in the span starts no
# condition or order. A code span opens and closes with backtick runs of one length.
# Three forms are narrow, because a proof note comes close to each. "If not tested" can be a claim. "Report" can be a noun,
# as in "the log and report which failed were not tested". Only "and why" shows that ", which" goes on with the order.
NO_CLAIM_END = r"(?!20\d\d-\d\d-\d\d|[.!?:]\W)"
NO_CLAIM_TEXT = rf"(?:{NO_CLAIM_END}[^,;(|`])*"
NO_CLAIM_SPAN = rf"(?P<run>`+)(?:{NO_CLAIM_END}[^,;(`])+(?P=run)(?!`)"
NO_CLAIM = re.compile(r"(?P<span>(?<!`)(?P<ticks>`+)(?!`).+?(?<!`)(?P=ticks)(?!`))"
                      r"|\bReport the following states: not tested(?=,)"
                      r"|(?:\b(?:If|Say|Tell|Report)|, (?:if(?! not\b)|say|tell|report)|\band report which [a-z]+s(?= were\b))\b"
                      rf"{NO_CLAIM_TEXT}(?:{NO_CLAIM_SPAN}{NO_CLAIM_TEXT})*(?:, which {NO_CLAIM_TEXT}(?=, and why\b))?")

SKILL_FILE = re.compile(r"skills/[^/]+/SKILL\.md")
CAPABILITY_SECTION = re.compile(r"^## `([a-z-]+)`$", re.M)
# A code span opens and closes with backtick runs of one length. All the text of the span before the word
# capability is a name, except the placeholder `<name>`, so a misspelled name fails as unknown.
CAPABILITY_USE = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)(\s+capability\b)?")
DECLARATION_KEY = "apstack-capabilities:"
# The start check's grep matches only the declaration line, the one line that read_declaration accepts.
START_CHECK = ("Run the start check before anything below, and before you open a playbook or read the project. "
               f"Your first command is `grep -m1 '^  {DECLARATION_KEY}' <this file>; ls ~/.config/apstack .apstack`, "
               "run on its own from the project root. A capability on that list with no file in either folder is missing. "
               "The user chooses the tool behind each capability (rules in [config.md](../setup-apstack/references/config.md)). "
               "Read those rules next, with the project's files in the same command, also run from the project root: "
               "`cat <config.md>; tail -n +1 .apstack/*.md`. Then ask the user about every missing file before any other work.")
DECLARATION = re.compile(rf"  {DECLARATION_KEY} ([\w-]+(?: [\w-]+)*)")
SETEXT_H1 = re.compile(r" {0,3}=+[ \t]*")

WORD = re.compile(r"[^\W_]")
LETTER = re.compile(r"[^\W\d_]")
LIST_MARKER = re.compile(r"\s*(?:(?:[-*+>]|#+|\d+\.)\s+)*")
CELL_END = re.compile(r"(?<!\\)\|")
# A sentence ends at . ! or ?, with any closing marks, but not at "e.g." or "i.e.".
SENTENCE_END = re.compile(r"""(?<=[.!?])(?<!\be\.g\.)(?<!\bi\.e\.)(["'”’)\]*_`]*)\s+""")
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@")
VENDOR_LINES = re.compile(r"^\d+,\d+$")
DIGEST = re.compile(r"^[0-9a-f]{12}$")
COMMIT = re.compile(r"^[0-9a-f]{40}$")

Entry = namedtuple("Entry", "mode blob")
Hunk = namedtuple("Hunk", "lines digest removed added")
Declaration = namedtuple("Declaration", "names rest problem")


def git(*args, ok_codes=(0,), raw=False, stdin=b""):
    """Run git. Output is decoded by hand, because text mode would turn a carriage return into a newline."""
    proc = subprocess.run(["git", *args], capture_output=True, input=stdin)
    if proc.returncode not in ok_codes:
        sys.exit(f"git {' '.join(args)} failed: {proc.stderr.decode('utf-8', 'replace').strip()}")
    if not raw:
        proc.stdout = proc.stdout.decode("utf-8", "replace")
    return proc


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def lines_of(text):
    lines = text.split("\n")
    return lines[:-1] if lines and lines[-1] == "" else lines


def sentences(line):
    """The sentences of a line that hold a letter, without its list marker. A table cell ends a sentence too."""
    text = line[LIST_MARKER.match(line).end():]
    cells = CELL_END.split(text) if text.startswith("|") else [text]
    return [part.strip() for cell in cells for part in SENTENCE_END.sub(r"\1\n", cell).split("\n") if LETTER.search(part)]


def frontmatter(text):
    lines = text.split("\n")
    return lines[1:lines.index("---", 1)] if lines[0] == "---" and "---" in lines[1:] else []


def opening(lines):
    """The index of the body's first nonblank line after its title, or None."""
    start = lines.index("---", 1) + 1 if lines[:1] == ["---"] and "---" in lines[1:] else 0
    filled = [i for i in range(start, len(lines)) if lines[i].strip()]
    if filled and lines[filled[0]].startswith("# "):
        filled = filled[1:]
    elif len(filled) > 1 and filled[1] == filled[0] + 1 and SETEXT_H1.fullmatch(lines[filled[1]]):
        filled = filled[2:]
    return filled[0] if filled else None


def read_declaration(text, vendor_text):
    """Split the capabilities declaration and the start check from the text of a SKILL.md. A malformed one stays in `rest`."""
    lines = text.split("\n")
    marked = [i for i, line in enumerate(lines) if line.strip().startswith(DECLARATION_KEY)]
    if not marked:
        return Declaration([], text, None)
    at, front = marked[0], frontmatter(text)
    vendor_has_metadata = any(line.startswith("metadata:") for line in frontmatter(vendor_text))
    names = DECLARATION.fullmatch(lines[at])
    if (names and len(marked) == 1 and at <= len(front) and lines[at - 1] == "metadata:"
            and [line for line in front if line.startswith("metadata:")] == ["metadata:"]
            and (vendor_has_metadata or at == len(front))):
        start = at if vendor_has_metadata else at - 1
        rest = lines[:start] + lines[at + 1:]
        first = opening(rest)
        if first is None or rest[first] != START_CHECK or first + 1 == len(rest) or rest[first + 1].strip():
            return Declaration(names[1].split(" "), "\n".join(rest),
                               f"declares capabilities, so its body must open with the start check, right under its title, "
                               f"followed by a blank line. Write this line there: {START_CHECK}")
        return Declaration(names[1].split(" "), "\n".join(rest[:first] + rest[first + 2:]), None)
    form = (f"one line, `  {DECLARATION_KEY} <names>`, directly under the `metadata:` line that vendor has" if vendor_has_metadata
            else f"the last two lines of the frontmatter, `metadata:` and `  {DECLARATION_KEY} <names>`, with nothing between or after them")
    return Declaration([], text, f"write the declaration as {form}. Separate the names with one space.")


def under(path, prefix):
    return path == prefix or (prefix.endswith("/") and path.startswith(prefix))


def ancestor(older, newer):
    return git("merge-base", "--is-ancestor", older, newer, ok_codes=(0, 1)).returncode == 0


class Repo:
    """The index, the vendor snapshot and the port tables. Table problems go to `problems`."""

    def __init__(self):
        os.chdir(git("rev-parse", "--show-toplevel").stdout.strip())
        self.problems = []
        self.main = self._index()
        self.ledger = self._table(LEDGER, ["path", "status", "note"])
        self.moves = self._table(MOVES, ["source", "destination", "reason"])
        self.declared = self._table(DECLARED, ["path", "kind", "reason"])
        self.hunk_exceptions = self._table(HUNK_EXCEPTIONS, ["path", "vendor_lines", "digest", "reason"])
        self.name_exceptions = self._table(NAME_EXCEPTIONS, ["path", "name", "digest", "reason"])
        self.sentence_exceptions = self._table(SENTENCE_EXCEPTIONS, ["path", "sentence", "reason"])
        self.copied = self._table(COPIED, ["path", "lines", "digest", "source"])
        self.base = self._snapshot()
        self.vendor = self._tree(self.base) if self.base else {}
        self.banned = [(row.name, row.pattern) for row in self._patterns(BANNED, ["name", "pattern", "source"])]
        self.allowed = {}
        for row in self._patterns(ALLOWED, ["name", "ban", "pattern", "source"]):
            if row.ban not in dict(self.banned):
                self.problems.append(f"{ALLOWED}:{row.number}: {row.name} names ban {row.ban!r}, which is not in {BANNED}")
            self.allowed.setdefault(row.ban, []).append(row.pattern)
        self.moved = self._moves()
        self.covered = {source: destination for destination, source in self.moved.items()}
        self.kinds = self._kinds()
        self.notes = []
        self._validate()

    def _index(self):
        entries = {}
        for record in filter(None, git("ls-files", "-s", "-z").stdout.split("\0")):
            info, path = record.split("\t", 1)
            mode, blob, stage = info.split()
            if stage != "0":
                self.problems.append(f"{path}: unresolved merge conflict in the index")
            entries[path] = Entry(mode, blob)
        return entries

    def _tree(self, commit):
        entries = {}
        for record in filter(None, git("ls-tree", "-r", "-z", commit).stdout.split("\0")):
            info, path = record.split("\t", 1)
            mode, _, blob = info.split()
            entries[path] = Entry(mode, blob)
        return entries

    def text(self, blob):
        return git("cat-file", "blob", blob).stdout

    def is_text(self, blob):
        data = git("cat-file", "blob", blob, raw=True).stdout
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            return False
        return b"\0" not in data

    def _table(self, path, columns):
        if path not in self.main:
            self.problems.append(f"{path} is not in the index")
            return []
        lines = list(csv.reader(io.StringIO(self.text(self.main[path].blob)), delimiter="\t", quoting=csv.QUOTE_NONE))
        if not lines or lines[0] != columns:
            self.problems.append(f"{path}:1: header must be {chr(9).join(columns)!r}")
            return []
        Row = namedtuple("Row", ["number", *columns])
        rows = []
        for number, fields in enumerate(lines[1:], start=2):
            if len(fields) != len(columns):
                self.problems.append(f"{path}:{number}: expected {len(columns)} tab-separated fields, got {len(fields)}")
                continue
            rows.append(Row(number, *fields))
        return rows

    def _patterns(self, path, columns):
        """The rows of a name table, with `pattern` compiled and {skill} standing for any skill name."""
        skills = sorted({p.split("/")[1] for p in {*self.main, *self.vendor}
                         if SKILL_FILE.fullmatch(p)})
        skill = "(?:" + "|".join(map(re.escape, skills)) + ")"
        rows = []
        for row in self._table(path, columns):
            try:
                rows.append(row._replace(pattern=re.compile(row.pattern.replace("{skill}", skill))))
            except re.error as error:
                self.problems.append(f"{path}:{row.number}: bad pattern for {row.name}: {error}")
        return rows

    def _snapshot(self):
        if SNAPSHOT not in self.main:
            self.problems.append(f"{SNAPSHOT} is not in the index")
            return None
        snapshot = self.text(self.main[SNAPSHOT].blob).strip()
        if not COMMIT.match(snapshot) or git("cat-file", "-e", f"{snapshot}^{{commit}}", ok_codes=(0, 1, 128)).returncode:
            self.problems.append(f"{SNAPSHOT} must hold the full id of a vendor commit present here. Fetch vendor first.")
            return None
        ref = next((r for r in VENDOR_REFS if git("rev-parse", "--verify", "--quiet", r, ok_codes=(0, 1)).returncode == 0), None)
        if ref is None:
            self.problems.append(f"no vendor branch found (tried {', '.join(VENDOR_REFS)}). Fetch it first.")
            return None
        if not ancestor(snapshot, ref):
            self.problems.append(f"{SNAPSHOT} names {snapshot}, which is not on {ref}.")
            return None
        # A merge in progress counts as merged, so a resolved index can be checked before its commit.
        heads = ["HEAD"] + [h for h in ["MERGE_HEAD"] if git("rev-parse", "-q", "--verify", h, ok_codes=(0, 1)).returncode == 0]
        if not any(ancestor(snapshot, head) for head in heads):
            self.problems.append(f"vendor snapshot {snapshot} is not in the history of {' or '.join(heads)}. A vendor sync "
                                 f"must land as a merge commit. A squash or rebase merge drops the vendor parent.")
            return None
        bases = [git("merge-base", head, ref).stdout.strip() for head in heads]
        merged = next((b for b in bases if all(ancestor(other, b) for other in bases)), None)
        if merged != snapshot:
            self.problems.append(f"{' and '.join(heads)} merge{'s' if len(heads) == 1 else ''} vendor {merged}, but {SNAPSHOT} names {snapshot}. "
                                 f"Write {merged} to it.")
            return None
        return snapshot

    def _moves(self):
        """Map each destination of an approved move to its vendor source."""
        moved = {}
        if not self.vendor:
            return moved
        for row in self.moves:
            where = f"{MOVES}:{row.number}"
            if row.source.endswith("/") != row.destination.endswith("/"):
                self.problems.append(f"{where}: source and destination must both be folders ending in / or both be files")
                continue
            if not row.reason.strip():
                self.problems.append(f"{where}: a move needs a reason")
            sources = [path for path in self.vendor if under(path, row.source)]
            if not sources:
                self.problems.append(f"{where}: vendor has no {row.source}")
            for source in sources:
                destination = row.destination + source[len(row.source):]
                if destination in self.vendor:
                    self.problems.append(f"{where}: {destination} is a vendor path, so it is compared with itself")
                elif destination in moved or source in moved.values():
                    self.problems.append(f"{where}: {source} to {destination} overlaps another move")
                else:
                    moved[destination] = source
        return moved

    def _kinds(self):
        kinds = {}
        for row in self.declared:
            where = f"{DECLARED}:{row.number}"
            folder = DECLARED_KINDS.get(row.kind)
            if folder is None:
                self.problems.append(f"{where}: unknown kind {row.kind!r}. Use {' or '.join(DECLARED_KINDS)}.")
            elif not row.path.startswith(folder):
                self.problems.append(f"{where}: {row.path} is outside {folder}, where every {row.kind} lives")
            if row.path in kinds:
                self.problems.append(f"{where}: {row.path} is declared twice")
            if not row.reason.strip():
                self.problems.append(f"{where}: a declaration needs a reason")
            kinds[row.path] = row.kind
        return kinds

    def kind(self, path):
        return self.kinds.get(path) or ("meta" if any(under(path, prefix) for prefix in META) else "core")

    def source(self, path):
        """The vendor path a file on main is compared with, or None for a new file."""
        return self.moved.get(path, path if path in self.vendor else None)

    def _validate(self):
        previous = None
        for row in self.ledger:
            if previous is not None and row.path <= previous:
                self.problems.append(f"{LEDGER}:{row.number}: {row.path} is a duplicate or out of order. Keep rows sorted by path.")
            previous = row.path
            if row.status not in STATUSES:
                self.problems.append(f"{LEDGER}:{row.number}: unknown status {row.status!r}")
        names = {name for name, _ in self.banned}
        for path, rows, anchor, valid in [
            (HUNK_EXCEPTIONS, self.hunk_exceptions, "vendor_lines", VENDOR_LINES.match),
            (NAME_EXCEPTIONS, self.name_exceptions, "name", names.__contains__),
        ]:
            seen = set()
            for row in rows:
                key = (row.path, getattr(row, anchor), row.digest)
                if key in seen and path == HUNK_EXCEPTIONS:
                    self.problems.append(f"{path}:{row.number}: duplicate exception")
                seen.add(key)
                if not valid(getattr(row, anchor)):
                    self.problems.append(f"{path}:{row.number}: bad {anchor} {getattr(row, anchor)!r}")
                if not DIGEST.match(row.digest):
                    self.problems.append(f"{path}:{row.number}: digest must be the 12 hex characters the check prints")
                if not row.reason.strip():
                    self.problems.append(f"{path}:{row.number}: exception needs a reason")
        seen = set()
        for row in self.sentence_exceptions:
            if (row.path, row.sentence) in seen:
                self.problems.append(f"{SENTENCE_EXCEPTIONS}:{row.number}: duplicate exception")
            seen.add((row.path, row.sentence))
            if not row.reason.strip():
                self.problems.append(f"{SENTENCE_EXCEPTIONS}:{row.number}: exception needs a reason")

    def names_in(self, line, path):
        """Bans that apply to `path` with a match in `line` that no allow rule for that ban covers."""
        user_docs = any(under(path, prefix) for prefix in USER_DOCS)
        found = []
        for name, pattern in self.banned:
            if user_docs and name in SKILL_NAME_BANS:
                continue
            allowed = [match.span() for rule in self.allowed.get(name, []) for match in rule.finditer(line)]
            if any(not any(start <= match.start() and match.end() <= end for start, end in allowed)
                   for match in pattern.finditer(line)):
                found.append(name)
        return found

    def declaration(self, path):
        """The capabilities declaration of a SKILL.md on main. Any other file has none."""
        entry, vendor = self.main.get(path), self.vendor.get(self.source(path))
        text = self.text(entry.blob) if entry else ""
        if not SKILL_FILE.fullmatch(path):
            return Declaration([], text, None)
        return read_declaration(text, self.text(vendor.blob) if vendor else "")

    def capabilities_in_use(self):
        """Map each skill's SKILL.md path to the capabilities that the skill's scanned core files name."""
        used = {}
        for row in self.ledger:
            entry, parts = self.main.get(row.path), row.path.split("/")
            if parts[0] != "skills" or len(parts) < 3 or row.status not in SCANNED or self.kind(row.path) != "core":
                continue
            if entry and entry.mode in REGULAR_MODES:
                names = used.setdefault(f"skills/{parts[1]}/SKILL.md", set())
                names.update(span[1] for span in CAPABILITY_USE.findall(self.text(entry.blob)) if span[2] and span[1] != "<name>")
        return used

    def hunks(self, old_blob, new_blob):
        diff = git("diff", "-U0", "--no-color", "--no-ext-diff", "--diff-algorithm=myers", old_blob, new_blob).stdout
        found = []
        for line in lines_of(diff):
            match = HUNK.match(line)
            if match:
                found.append((f"{match[1]},{match[2] if match[2] is not None else 1}", []))
            elif found and line.startswith(("-", "+", "\\")):
                found[-1][1].append(line)
        return [Hunk(lines, digest("\n".join(body)), [b[1:] for b in body if b[0] == "-"],
                     [b[1:] for b in body if b[0] == "+"]) for lines, body in found]


def without_instructions(line):
    """The line without its conditions, its orders to report, and the text to read or write in its code spans."""
    return NO_CLAIM.sub(lambda m: SPAN_TEXT.sub("", m["span"] or "") + " ", line)


def check_proof_status(repo):
    added = [row.path for row in repo.ledger if row.status == "added" and row.path.startswith("skills/") and row.path in repo.main]
    return [f"{path}:{number}: {found[0]!r} is a proof status or a date in a file that agents read. Put it in {PROOFS}."
            for path in added for number, line in enumerate(lines_of(repo.text(repo.main[path].blob)), start=1)
            if (found := PROOF_STATUS.search(without_instructions(line)))]


def check_a(repo):
    problems = check_proof_status(repo)
    unused = {}
    for row in repo.name_exceptions:
        unused.setdefault((row.path, row.name, row.digest), []).append(row)
    for row in repo.ledger:
        entry = repo.main.get(row.path)
        if row.status not in SCANNED or repo.kind(row.path) != "core" or entry is None or entry.mode not in REGULAR_MODES:
            continue
        if not repo.is_text(entry.blob):
            problems.append(f"{row.path}: not UTF-8 text. Core files hold text only.")
        golden = row.status == "verbatim" and GOLDEN_FILE.fullmatch(row.path)
        for number, line in enumerate(lines_of(repo.text(entry.blob)), start=1):
            for name in repo.names_in(line, row.path):
                if golden and name == GOLDEN_BAN:
                    continue
                key = (row.path, name, digest(line))
                if unused.get(key):
                    unused[key].pop(0)
                else:
                    problems.append(f"{row.path}:{number}: banned name {name} in a {row.status} file (line digest {key[2]})")
    for row in (row for rows in unused.values() for row in rows):
        problems.append(f"{NAME_EXCEPTIONS}:{row.number}: no line of {row.path} with digest {row.digest} "
                        f"names {row.name} in a scanned core file, beyond the lines earlier rows cover")
    return problems


def check_declarations(repo):
    problems = []
    for row in repo.ledger:
        entry = repo.main.get(row.path)
        if row.status not in SCANNED or repo.kind(row.path) != "core" or entry is None or entry.mode not in REGULAR_MODES:
            continue
        count = lines_of(repo.text(entry.blob)).count(START_CHECK)
        if count > (1 if repo.declaration(row.path).names else 0):
            problems.append(f"{row.path}: holds the start check {count} time{'s' if count > 1 else ''}. Only a SKILL.md with a "
                            f"capabilities declaration holds it, once, as the first line of its body.")
    known = set(CAPABILITY_SECTION.findall(repo.text(repo.main[CAPABILITIES].blob))) if CAPABILITIES in repo.main else set()
    for path, used in sorted(repo.capabilities_in_use().items()):
        names, _, problem = repo.declaration(path)
        if problem:
            problems.append(f"{path}: {problem}")
            continue
        for name in sorted((used | set(names)) - known):
            problems.append(f"{path}: `{name}` is not a known capability. Use a name that has a `##` section in {CAPABILITIES}.")
        if names != sorted(set(names)):
            problems.append(f"{path}: declares names out of order or twice. Write `  {DECLARATION_KEY} {' '.join(sorted(set(names)))}`.")
        for name in sorted(set(names) & known - used):
            problems.append(f"{path}: declares `{name}`, but no core file of the skill names it as the `{name}` capability. "
                            f"Remove it from the declaration, or use that wording where the skill needs it.")
        for name in sorted(used & known - set(names)):
            problems.append(f"{path}: the skill names the `{name}` capability, but does not declare it. "
                            f"Add it to `{DECLARATION_KEY}` in the frontmatter.")
    return problems


def check_copied_text(repo):
    problems = []
    for row in repo.copied:
        where = f"{COPIED}:{row.number}: {row.path}"
        if row.path not in repo.main:
            problems.append(f"{where} is not a file on main")
        elif not re.fullmatch(r"[1-9]\d*", row.lines):
            problems.append(f"{where} has bad lines {row.lines!r}")
        elif not row.source.strip():
            problems.append(f"{where} needs its source")
        else:
            text = repo.text(repo.main[row.path].blob)
            _, divider, below = text.partition("\n---\n")
            copied = below if divider else text
            if digest(copied) != row.digest or copied.count("\n") != int(row.lines):
                problems.append(f"{row.path}: the text below its first `---` line is not the {row.lines} lines copied from "
                                f"{row.source} (digest {digest(copied)}, not {row.digest}). Put that text back.")
    return problems


def check_b(repo):
    problems = check_declarations(repo) + check_copied_text(repo)
    excepted = {(row.path, row.vendor_lines, row.digest): row for row in repo.hunk_exceptions}
    recorded = {(row.path, row.sentence): row for row in repo.sentence_exceptions}
    used = set()
    for row in repo.ledger:
        on_main, from_vendor = STATUSES[row.status]
        source = repo.source(row.path)
        vendor = "vendor" if source == row.path else f"vendor {source}"
        mine, theirs = repo.main.get(row.path), repo.vendor.get(source)
        if not (on_main and from_vendor) or mine is None or theirs is None:
            continue
        if mine.mode != theirs.mode:
            problems.append(f"{row.path}: mode {mine.mode}, but {vendor} has mode {theirs.mode}")
        if mine.mode not in REGULAR_MODES:
            continue
        if row.status in MUST_EQUAL_VENDOR:
            if mine.blob != theirs.blob:
                problems.append(f"{row.path}: {row.status} but differs from {vendor}. Restore it or mark it ported.")
            continue
        if mine.blob == theirs.blob:
            problems.append(f"{row.path}: ported but equal to {vendor}. Mark it verbatim.")
            continue
        rest = repo.declaration(row.path).rest
        compared = mine.blob
        if rest != repo.text(mine.blob):
            compared = git("hash-object", "-w", "--stdin", stdin=rest.encode("utf-8")).stdout.strip()
        hunks = repo.hunks(theirs.blob, compared)
        if not hunks and compared != theirs.blob:
            problems.append(f"{row.path}: differs from {vendor}, but git finds no text hunks in it. Check for binary content.")
        for hunk in hunks:
            key = (row.path, hunk.lines, hunk.digest)
            if key in excepted:
                used.add(key)
                continue
            removed = [line for line in hunk.removed if line.strip()]
            added = [line for line in hunk.added if line.strip()]
            worded = [line for line in added if WORD.search(line)]
            clean = [line for line in removed if not repo.names_in(line, row.path)]
            reasons = []
            if clean:
                reasons.append(f"removes {len(clean)} nonblank vendor line(s) with no banned name, first {clean[0][:60]!r}")
            if len(added) > len(removed):
                reasons.append(f"adds {len(added)} nonblank line(s) for {len(removed)} removed")
            if len(worded) < len(removed):
                reasons.append(f"deletes {len(removed) - len(worded)} nonblank vendor line(s) with no replacement that holds a letter or digit")
            if sum(line.count("<!--") for line in added) > sum(line.count("<!--") for line in removed):
                reasons.append("opens an HTML comment, which hides text from the rendered page")
            if reasons:
                problems.append(f"{row.path}: hunk at vendor lines {hunk.lines} (digest {hunk.digest}) {' and '.join(reasons)}. "
                                f"Undo it, or record it in {HUNK_EXCEPTIONS} with a reason.")
            kept = Counter(sentence for line in added for sentence in sentences(line))
            due = Counter(sentence for line in removed if line not in clean for sentence in sentences(line)
                          if not repo.names_in(sentence, row.path))
            for sentence in (due - kept).elements():
                # A row covers one place, so its reason is never taken for a second one.
                if recorded.pop((row.path, sentence), None) is None:
                    problems.append(f"{row.path}: hunk at vendor lines {hunk.lines} (digest {hunk.digest}) rewords or drops a sentence "
                                    f"with no banned name. Put it back word for word, or record it in {SENTENCE_EXCEPTIONS} "
                                    f"with a reason: {sentence}")
    for key, row in excepted.items():
        if key not in used:
            problems.append(f"{HUNK_EXCEPTIONS}:{row.number}: no hunk of ported file {row.path} at vendor lines "
                            f"{row.vendor_lines} with digest {row.digest}")
    for row in recorded.values():
        problems.append(f"{SENTENCE_EXCEPTIONS}:{row.number}: {row.path} does not reword this sentence, "
                        f"or {HUNK_EXCEPTIONS} already records its hunk. Delete the row.")
    return problems


def check_c(repo):
    problems = []
    rows = {row.path: row for row in repo.ledger}
    claims = Counter()
    for row in repo.ledger:
        where = f"{LEDGER}:{row.number}: {row.path}"
        on_main, from_vendor = STATUSES[row.status]
        entry = repo.main.get(row.path)
        if on_main and entry is None:
            problems.append(f"{where} is {row.status} but not a tracked file on main")
        if not on_main and entry is not None:
            problems.append(f"{where} is {row.status} but still on main")
        if entry is not None and entry.mode not in REGULAR_MODES:
            problems.append(f"{where} is a {MODE_NAMES.get(entry.mode, 'mode ' + entry.mode)} in the index. "
                            f"The port has no rule for that, so make it a regular file.")
        source = repo.source(row.path) if on_main else (row.path if row.path in repo.vendor else None)
        if from_vendor and source is None:
            problems.append(f"{where} is {row.status}, but vendor has no {row.path} and no move in {MOVES} leads to it")
        elif from_vendor:
            claims[source] += 1
        elif source == row.path:
            problems.append(f"{where} is {row.status} but exists in vendor")
        elif source is not None:
            problems.append(f"{where} is {row.status}, but {MOVES} moves vendor {source} here. "
                            f"Mark it unported, ported or verbatim.")
        if not on_main and row.path in repo.covered:
            problems.append(f"{where} moves to {repo.covered[row.path]} by {MOVES}, so it cannot be {row.status}. "
                            f"Port it at {repo.covered[row.path]}.")
        if row.status == "deferred" and not any(row.path.startswith(area) for area in DEFERRABLE):
            problems.append(f"{where} is deferred, but DESIGN.md defers only {' and '.join(DEFERRABLE)}")
        if row.status in NEEDS_NOTE and not row.note.strip():
            problems.append(f"{where} is {row.status} and needs a note with the reason")
    for path in sorted(set(repo.main) - set(rows)):
        problems.append(f"{path}: on main with no ledger row")
    for path in sorted(repo.vendor):
        if claims[path] == 0:
            problems.append(f"{path}: in vendor with no ledger row")
        elif claims[path] > 1:
            problems.append(f"{path}: in vendor and claimed by {claims[path]} ledger rows")
    for row in repo.declared:
        if row.path not in repo.main:
            problems.append(f"{DECLARED}:{row.number}: {row.path} is not a file on main")
    renames = git("diff", "--cached", "-M", "--name-status", "-z", "--diff-filter=R", repo.base).stdout.split("\0")
    for score, old, new in zip(renames[0::3], renames[1::3], renames[2::3]):
        row = rows.get(new)
        if row is not None and row.status == "added":
            repo.notes.append(f"git pairs {new} with vendor {old} ({score[1:].lstrip('0')}% similar). "
                              f"If it is a move, add the pair to {MOVES}.")
    return problems


CHECKS = {"a": ("banned names", check_a), "b": ("1:1 diff", check_b), "c": ("ledger completeness", check_c)}

# The report lists rows with sign + that are new or changed since main, since each grants an exemption,
# and rows with sign - that are gone or changed since main, since losing one loosens check A.
# A new ban counts too, because check B accepts the removal of any vendor line that a ban matches.
POLICY = [
    (MOVES, "approved moves", "+"),
    (DECLARED, "adapter and sheet files that check A skips", "+"),
    (ALLOWED, "allow rules", "+"),
    (NAME_EXCEPTIONS, "name exceptions", "+"),
    (HUNK_EXCEPTIONS, "hunk exceptions", "+"),
    (SENTENCE_EXCEPTIONS, "sentence exceptions", "+"),
    (COPIED, "text copied from outside vendor", "+-"),
    (LEDGER, "files deferred, removed or back to unported", "+"),
    (BANNED, "bans", "+-"),
]


def table_rows(text):
    return Counter(tuple(line.split("\t")) for line in lines_of(text)[1:])


def report(repo, base=None):
    base = base or next((r for r in MAIN_REFS if git("rev-parse", "-q", "--verify", r, ok_codes=(0, 1)).returncode == 0), None)
    fork = base and git("merge-base", "HEAD", base, ok_codes=(0, 1)).stdout.strip()
    if not fork:
        print(f"policy report: no merge base with {base or ' or '.join(MAIN_REFS)}, so nothing to compare.")
        return 0
    print(f"Policy rows that this change adds, changes or drops, compared with {base} at {fork[:12]}.")
    for path, grants, signs in POLICY:
        now = table_rows(repo.text(repo.main[path].blob)) if path in repo.main else Counter()
        then = table_rows(git("show", f"{fork}:{path}", ok_codes=(0, 128)).stdout)
        changed = {"+": now - then, "-": then - now}
        rows = [(sign, row) for sign in signs for row in sorted(changed[sign])]
        if path == LEDGER:
            # A row with no status is malformed. The checks reject it, and the report goes on without it.
            scanned = {row[0] for row in then if len(row) > 1 and row[1] in SCANNED}
            rows = [(sign, row) for sign, row in rows if len(row) > 1]
            rows = [(sign, row) for sign, row in rows
                    if row[1] in NEEDS_NOTE or (row[1] == "unported" and row[0] in scanned)]
        print(f"{path}, {grants}: {len(rows)} {'new or changed' if signs == '+' else 'new, dropped or changed'}")
        for sign, row in rows:
            print(f"  {sign} {chr(9).join(row)}")
    return 0


def main(argv):
    if argv[:1] == ["report"]:
        return report(Repo(), *argv[1:2])
    selected = argv or list(CHECKS)
    unknown = [name for name in selected if name not in CHECKS]
    if unknown:
        sys.exit(f"unknown check {', '.join(unknown)}. Use a, b or c.")
    repo = Repo()
    if git("diff", "--quiet", ok_codes=(0, 1)).returncode:
        print("note: the checks read the index, and the working tree has unstaged changes.", file=sys.stderr)
    if repo.problems:
        for problem in repo.problems:
            print(f"FAIL tables: {problem}")
        return 1
    failed = False
    for key in selected:
        title, check = CHECKS[key]
        problems = check(repo)
        for problem in problems:
            print(f"FAIL check {key.upper()} ({title}): {problem}")
        if not problems:
            print(f"ok   check {key.upper()} ({title})")
        failed = failed or bool(problems)
    for note in repo.notes:
        print(f"note: {note}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
