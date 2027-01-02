"""Tests for port/checks.py and port/sync-vendor.sh. Run: python3 -B -m unittest discover -s port"""
import hashlib
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import checks

HERE = Path(__file__).resolve().parent
CHECKS = HERE / "checks.py"
SYNC = HERE / "sync-vendor.sh"

SKILL = """---
name: demo
---

# Demo

Start a worker with the `Task` tool.

Write the failing test first.
"""

SETUP = """# Setup

Read ~/.cursor/rules first.

Ask before you write a file.
"""

BANNED = """name\tpattern\tsource
`Task`\t`Task`\ttest
Cursor\t(?i)\\bcursor\\b\ttest
skill by slash command\t`/{skill}`\ttest
GitHub\t(?i)\\bgithub\ttest
"""

START = checks.START_CHECK

ALLOW_RELEASE = "name\tban\tpattern\tsource\nTLA+ release\tGitHub\thttps://github\\.com/tlaplus/tlaplus/releases/\\S+\ttest\n"

MOVES = "source\tdestination\treason\nskills/setup-pstack/\tskills/setup-apstack/\ttest\n"

TABLES = {
    "port/adapters-and-sheets.tsv": "path\tkind\treason\n",
    "port/allowed-names.tsv": "name\tban\tpattern\tsource\n",
    "port/banned-names.tsv": BANNED,
    "port/copied-text.tsv": "path\tlines\tdigest\tsource\n",
    "port/hunk-exceptions.tsv": "path\tvendor_lines\tdigest\treason\n",
    "port/moves.tsv": MOVES,
    "port/name-exceptions.tsv": "path\tname\tdigest\treason\n",
    "port/sentence-exceptions.tsv": "path\tsentence\treason\n",
}

# path: (status, note)
LEDGER = {
    "README.md": ("unported", ""),
    "docs/old.md": ("unported", ""),
    "port/ledger.tsv": ("added", "ledger"),
    "port/vendor-snapshot": ("added", "snapshot"),
    "skills/demo/SKILL.md": ("unported", ""),
    "skills/make-bot-ui/SKILL.md": ("unported", ""),
    "skills/setup-pstack/SKILL.md": ("unported", ""),
    "skills/setup-apstack/sheets/demo.md": ("unported", ""),
    **{path: ("added", "table") for path in TABLES},
}


class GitRepo:
    def __init__(self, test):
        self.dir = Path(test.enterContext(tempfile.TemporaryDirectory()))
        config = self.dir.parent / f"{self.dir.name}.gitconfig"
        config.write_text("[user]\n\tname = test\n\temail = test@example.com\n[init]\n\tdefaultBranch = main\n")
        test.addCleanup(config.unlink)
        self.env = {**os.environ, "GIT_CONFIG_GLOBAL": str(config), "GIT_CONFIG_NOSYSTEM": "1"}
        self.env.pop("APSTACK_VENDOR_REF", None)
        self.git("init", "-q")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.dir, env=self.env, capture_output=True, text=True, check=True).stdout

    def write(self, path, text):
        (self.dir / path).parent.mkdir(parents=True, exist_ok=True)
        (self.dir / path).write_text(text)
        self.git("add", "--", path)

    def remove(self, path):
        self.git("rm", "-q", path)

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)


class Fixture(GitRepo):
    """A repo whose vendor branch holds a few upstream files and whose main adds the port tables."""

    def __init__(self, test):
        super().__init__(test)
        self.commit("root")
        self.write("skills/demo/SKILL.md", SKILL)
        self.write("README.md", "Read the guide.\n")
        self.write("docs/old.md", "Old page.\n")
        self.write("skills/make-bot-ui/SKILL.md", "Drive the bot UI.\n")
        self.write("skills/setup-pstack/SKILL.md", SETUP)
        self.write("skills/setup-apstack/sheets/demo.md", "Transcripts live in the app folder.\n")
        self.commit("vendor: upstream")
        self.git("branch", "vendor")
        self.write("port/vendor-snapshot", self.git("rev-parse", "vendor"))
        for path, text in TABLES.items():
            self.write(path, text)
        self.ledger = dict(LEDGER)
        self.save_ledger()
        self.commit("port tables")

    def save_ledger(self):
        rows = ["\t".join((path, *row)) + "\n" for path, row in sorted(self.ledger.items())]
        self.write("port/ledger.tsv", "path\tstatus\tnote\n" + "".join(rows))

    def mark(self, path, status, note=""):
        self.ledger[path] = (status, note)
        self.save_ledger()

    def declare(self, *rows):
        """Declare (path, kind) pairs as adapter or sheet files."""
        self.write("port/adapters-and-sheets.tsv",
                   "path\tkind\treason\n" + "".join(f"{path}\t{kind}\ttest\n" for path, kind in rows))

    def exception(self, path, lines, reason):
        """Record the hunk at `lines` with the digest that check B prints for it."""
        _, out = self.run("b")
        digest = re.search(rf"{re.escape(path)}: hunk at vendor lines {lines} \(digest ([0-9a-f]{{12}})\)", out)
        assert digest, out
        self.write("port/hunk-exceptions.tsv",
                   f"path\tvendor_lines\tdigest\treason\n{path}\t{lines}\t{digest[1]}\t{reason}\n")

    def use_production_tables(self):
        for name in ("banned-names.tsv", "allowed-names.tsv"):
            if (HERE / name).exists():
                self.write(f"port/{name}", (HERE / name).read_text())

    def run(self, *checks):
        proc = subprocess.run(["python3", "-B", str(CHECKS), *checks], cwd=self.dir, env=self.env,
                              capture_output=True, text=True)
        return proc.returncode, proc.stdout + proc.stderr


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.repo = Fixture(self)

    def assertFails(self, check, *expected):
        code, out = self.repo.run(check)
        self.assertEqual(code, 1, out)
        for text in expected:
            self.assertIn(text, out)

    def assertPasses(self, check):
        code, out = self.repo.run(check)
        self.assertEqual(code, 0, out)
        self.assertNotIn("FAIL", out)

    def vendor_skill(self, text, path="skills/demo/SKILL.md"):
        self.repo.commit("ledger")
        self.repo.git("checkout", "-q", "vendor")
        self.repo.write(path, text)
        self.repo.commit("vendor: newer upstream")
        self.repo.git("checkout", "-q", "main")
        self.repo.git("merge", "-q", "--no-ff", "--no-edit", "vendor")
        self.repo.write("port/vendor-snapshot", self.repo.git("rev-parse", "vendor"))


class CheckATest(CheckTest):
    def test_clean_fixture_passes_all_checks(self):
        code, out = self.repo.run()
        self.assertEqual(code, 0, out)

    def test_added_file_with_a_banned_name_fails_until_the_name_is_gone(self):
        self.repo.write("skills/new/SKILL.md", "Open the Cursor settings.\n")
        self.repo.mark("skills/new/SKILL.md", "added")
        self.assertFails("a", "skills/new/SKILL.md:1: banned name Cursor in a added file")
        self.repo.write("skills/new/SKILL.md", "Open the settings.\n")
        self.assertPasses("a")

    def test_marking_an_unedited_upstream_file_ported_or_verbatim_fails(self):
        self.assertPasses("a")
        self.repo.mark("skills/demo/SKILL.md", "ported")
        self.assertFails("a", "skills/demo/SKILL.md:7: banned name `Task` in a ported file")
        self.repo.mark("skills/demo/SKILL.md", "verbatim")
        self.assertFails("a", "skills/demo/SKILL.md:7: banned name `Task`")
        self.repo.mark("skills/demo/SKILL.md", "unported")
        self.assertPasses("a")

    def test_skill_route_pattern_matches_only_skill_names(self):
        self.repo.write("notes.md", "Run `/demo` next.\n")
        self.repo.mark("notes.md", "added")
        self.assertFails("a", "notes.md:1: banned name skill by slash command")
        self.repo.write("notes.md", "Run `/tmp` next.\n")
        self.assertPasses("a")

    def test_core_file_under_the_adapters_folder_is_scanned(self):
        # Review finding 6.
        self.repo.write("skills/setup-apstack/adapters/internal/core.md", "Open the Cursor settings.\n")
        self.repo.mark("skills/setup-apstack/adapters/internal/core.md", "added", "core text")
        self.assertFails("a", "skills/setup-apstack/adapters/internal/core.md:1: banned name Cursor")

    def test_recorded_exception_allows_one_neutral_line(self):
        # Review finding 7.
        line = "Move the cursor to the end of the line."
        self.repo.write("notes.md", line + "\n")
        self.repo.mark("notes.md", "added", "notes")
        self.assertFails("a", "notes.md:1: banned name Cursor")
        digest = hashlib.sha256(line.encode()).hexdigest()[:12]
        self.repo.write("port/name-exceptions.tsv",
                        f"path\tname\tdigest\treason\nnotes.md\tCursor\t{digest}\tThe text cursor, not the editor.\n")
        self.assertPasses("a")
        self.repo.write("notes.md", "Move the cursor to the end of the line, then open Cursor.\n")
        self.assertFails("a", "notes.md:1: banned name Cursor", "port/name-exceptions.tsv:2: no line of notes.md")

    def test_allow_rule_lets_its_ban_through_an_approved_url(self):
        # Review finding 7.
        self.repo.write("port/allowed-names.tsv", ALLOW_RELEASE)
        self.repo.write("notes.md", "Download https://github.com/tlaplus/tlaplus/releases/v1/tla2tools.jar first.\n")
        self.repo.mark("notes.md", "added", "notes")
        self.assertPasses("a")
        self.repo.write("notes.md", "Download https://github.com/other/tool first.\n")
        self.assertFails("a", "notes.md:1: banned name GitHub")

    def test_allow_rule_must_name_a_ban(self):
        self.repo.write("port/allowed-names.tsv", ALLOW_RELEASE.replace("\tGitHub\t", "\tGitLab\t"))
        self.assertFails("a", "port/allowed-names.tsv:2: TLA+ release names ban 'GitLab'")

    def test_allow_rule_does_not_hide_another_ban_inside_its_match(self):
        # Round 2 review: the release URL pattern absorbed a query parameter that names Cursor.
        self.repo.write("port/allowed-names.tsv", ALLOW_RELEASE)
        self.repo.write("notes.md", "Download https://github.com/tlaplus/tlaplus/releases/v1/tla2tools.jar?next=https://cursor.com\n")
        self.repo.mark("notes.md", "added", "notes")
        self.assertFails("a", "notes.md:1: banned name Cursor")

    def test_invalid_banned_table_fails_even_when_only_check_a_runs(self):
        # Review finding 8.
        self.repo.write("port/banned-names.tsv", BANNED.replace("(?i)\\bcursor\\b", "(?i)\\bcursor\\b("))
        self.repo.write("notes.md", "Open the Cursor settings.\n")
        self.repo.mark("notes.md", "added", "notes")
        code, out = self.repo.run("a")
        self.assertEqual(code, 1, out)
        self.assertIn("bad pattern", out)

    def test_declared_adapters_sheets_and_repo_metadata_may_name_tools(self):
        self.repo.write("DESIGN.md", "Ship an adapter for Cursor.\n")
        self.repo.write("skills/setup-apstack/adapters/forge.md", "Use the `Task` tool.\n")
        self.repo.write("skills/setup-apstack/sheets/cursor.md", "Transcripts live in ~/.cursor/projects.\n")
        self.repo.mark("DESIGN.md", "added", "design")
        self.repo.mark("skills/setup-apstack/adapters/forge.md", "added", "forge")
        self.repo.mark("skills/setup-apstack/sheets/cursor.md", "added", "sheet")
        self.assertFails("a", "skills/setup-apstack/adapters/forge.md:1", "skills/setup-apstack/sheets/cursor.md:1")
        self.repo.declare(("skills/setup-apstack/adapters/forge.md", "adapter"),
                          ("skills/setup-apstack/sheets/cursor.md", "sheet"))
        self.assertPasses("a")
        self.assertPasses("c")

    def test_declaration_outside_its_folder_fails(self):
        self.repo.write("skills/demo/adapters/forge.md", "Use the `Task` tool.\n")
        self.repo.mark("skills/demo/adapters/forge.md", "added", "forge")
        self.repo.declare(("skills/demo/adapters/forge.md", "adapter"))
        self.assertFails("a", "skills/demo/adapters/forge.md is outside skills/setup-apstack/adapters/")

    def test_declaration_of_a_missing_file_fails(self):
        self.repo.declare(("skills/setup-apstack/adapters/forge.md", "adapter"))
        self.assertFails("c", "port/adapters-and-sheets.tsv:2: skills/setup-apstack/adapters/forge.md is not a file on main")

    def test_undeclared_files_under_the_setup_folders_are_scanned(self):
        # Round 2 review: a kind cell exempted any file under the adapter and sheet folders.
        for path in ["skills/setup-apstack/adapters/internal/core.md", "skills/setup-apstack/sheets/internal/core.md"]:
            self.repo.write(path, "For all general instructions, open the Cursor settings.\n")
            self.repo.mark(path, "added", "Fixture.")
        self.assertFails("a", "skills/setup-apstack/adapters/internal/core.md:1: banned name Cursor",
                         "skills/setup-apstack/sheets/internal/core.md:1: banned name Cursor")

    def test_proof_status_in_an_added_skill_file_fails(self):
        path = "skills/setup-apstack/adapters/forge.md"
        self.repo.declare((path, "adapter"))
        self.repo.mark(path, "added", "forge")
        for line in ["Status: unproven.", "Not run yet: merge.", "Ran a real task in one session.",
                     "The path was seen here.", "This was not tested.", "Checked on 2026-12-21 with version 2.",
                     "**Did not run.** Merge and a rerun.", "Nobody has checked this adapter from any other chat.",
                     "## How these commands were checked", "Each section says how its facts were checked.",
                     "These ran: `status` and `check`.", "The `jq` command ran here on one transcript.",
                     "**Ran there in another form.**", "**Ran in the form shown.** The install.",
                     "**Ran with other input.** A broken diagram.", "They ran by hand, from a copy of this file.",
                     "**Ran against a fake GitHub server only.**", "No server was available, so nothing here ran against one.",
                     "Their options were matched against the help output.", "These were matched against their help output:",
                     "Source: docs (`skills`).", "It does not load, as far as the docs say.",
                     "If a merge queue is on, this was not tested.", "If you can, use `--json`. The path was seen here.",
                     "Report the state as unknown, because the merge was not tested.", "Report the state (seen here).",
                     "If the command ran on 2026-12-21, read its log.",
                     "| Report the check state | The merge was not tested. |", "| `Report` | The command was not tested. |",
                     "The `Report` field was not tested.", "If `a, b` fails, the `Report` field was not tested.",
                     "The ``Report`` field was not tested.", "If `a|b` fails, the merge was not tested.",
                     "| If `a|b` fails | The merge was not tested. |", "If `a|b on 2026-12-21` ran here, read its log.",
                     # Each of these is close to an instruction that passes in the next test.
                     "Use `x`. Did not run: `merge`.", "For a server, if one is up, this was not tested.",
                     "The install works, if not tested on Linux.",
                     "Say which command failed, which was not tested on Linux.",
                     "The log and report which failed were not tested.", "The summary and report were not tested.",
                     "Report the following states: failed. The merge was not tested.",
                     "Report the following commands: not tested, because no server was up."]:
            with self.subTest(line):
                self.repo.write(path, f"Use the command.\n{line}\n")
                self.assertFails("a", f"{path}:2: ", "port/proofs.tsv")

    def test_instructions_with_the_words_of_a_proof_status_pass(self):
        path = "skills/setup-apstack/adapters/forge.md"
        self.repo.declare((path, "adapter"))
        self.repo.mark(path, "added", "forge")
        self.repo.write(path, "\n".join([
            "Read the exit code before you use the output.",
            "Say which commands ran, what you checked, and which check did not run.",
            "If the command ran here, read its log from the local disk.",
            "Report how these commands were checked in your reply.",
            "If a check returns `Did not run`, report its state as unknown.",
            "If the command ran with other input, rerun it with the input the caller passed.",
            "Use only options that can be matched against the help output.",
            "Tell the caller which commands ran by hand and which ran in the worker.",
            "If a claim is still unproven, say so in the reply.",
            "If a check has not run yet, read its state again.",
            "Report which worker ran a real task.",
            "If the branch was not seen here, fetch it.",
            "If the change was not tested, say so in the reply.",
            "If a check failed, report which paths were not tested.",
            "If nobody has checked the pull request, ask for a review.",
            "If nothing here ran, report the state as unknown.",
            "If the worker ran there, read its log on that host.",
            "Say which command ran in the form shown.",
            "If the command ran against a fake server, name the server.",
            "If an option exists only as far as the docs say, read the help output.",
            "Treat `Did not run` as a failed check.",
            "Start the list of commands with `These ran`.",
            "Put `Source: docs` after a fact from the documentation.",
            "If the command `x|y` ran here, read its log.",
            "If the command ``x|y`` ran here, read its log.",
            r"| If the command `x\|y` ran here, read its log. | Read the log. |",
            "Treat `Check: Did not run` as a failed check.",
            "For a server, if the worker ran there, read its log on that host.",
            "If the check failed, say which commands ran here, which were not tested, and why.",
            "Read its log and report which commands were not tested.",
            "Report the following states: not tested, failed, and passed.",
        ]) + "\n")
        self.assertPasses("a")

    def test_proof_words_of_upstream_and_outside_skills_pass(self):
        self.vendor_skill(SKILL + "\nCall a claim unproven until a check ran.\n")
        self.repo.write("notes.md", "Checked on 2026-12-21. Not tested.\n")
        self.repo.mark("notes.md", "added", "notes")
        self.assertPasses("a")

    def test_core_file_must_be_text(self):
        # Round 2 review: a NUL byte made git treat a file as binary.
        self.repo.write("notes.md", "Open the settings.\n\0")
        self.repo.mark("notes.md", "added", "notes")
        self.assertFails("a", "notes.md: not UTF-8 text. Core files hold text only.")
        self.repo.write("notes.md", "Open the settings.\n")
        self.assertPasses("a")

    def test_name_exception_covers_one_occurrence(self):
        # Round 2 review: one row allowed any number of identical lines.
        line = "Move the cursor to the end of the line."
        row = f"notes.md\tCursor\t{hashlib.sha256(line.encode()).hexdigest()[:12]}\tThe text cursor, not the editor.\n"
        self.repo.write("notes.md", (line + "\n") * 2)
        self.repo.mark("notes.md", "added", "notes")
        self.repo.write("port/name-exceptions.tsv", "path\tname\tdigest\treason\n" + row)
        self.assertFails("a", "notes.md:2: banned name Cursor")
        self.repo.write("port/name-exceptions.tsv", "path\tname\tdigest\treason\n" + row * 2)
        self.assertPasses("a")


class ProductionTableTest(CheckTest):
    """Check A against the real port/banned-names.tsv. Review findings 1 and 13."""

    BANNED_LINES = [
        "Use bugbot for review.",
        "Use Bugbot for review.",
        "Set GITHUB_TOKEN first.",
        "Set GH_TOKEN first.",
        "Run gh status.",
        "Run `gh pr view` to read the PR.",
        "Open the PR on GitHub.",
        "Start a worker with the `Task` tool.",
        "Install the Cursor plugin.",
        "Ask Claude to review it.",
        "Ask Gemini to review it.",
        "Start it in Antigravity CLI.",
        "Read ~/.gemini/antigravity-cli/settings.json first.",
        "Pick claude-opus-5-5 for the run.",
        "Keep a todolist.",
        "Read ~/.cursor/rules/pstack-models.mdc first.",
        "Spawn it with `run_in_background: true`.",
        "Post the summary to Slack.",
        "Run the **demo** skill.",
        "Run `/demo now`.",
        "Arm `/loop 1h` until the queue is empty.",
        "Spawn it with `subagent_type`.",
        "Follow the create-skill rules.",
        "Set `alwaysApply: true`.",
        "is_background: true",
        "Send the brief to a Project worker.",
        "if command -v origin >/dev/null; then",
        "Give it the brief at `agents/poteto-agent.md`.",
        "Start the comment-sicko agent.",
        "The chat owns the playbook and every Task spawn.",
        "Omit Task `model` for a role on the parent model.",
        "Delete the Xcode derived data.",
        "Delete the XCTestDevices clones.",
        "benny triages issue reports.",
        "Copy automations/benny/ to the repository.",
        "Draw the numbers with a `/visualize` chart.",
        "Spawn one investigator per source, in agent mode.",
        "Ask one question with `allow_multiple: true`.",
        "Make the picture with the image-generation tool.",
        # First review of the brief paths: the allow rules let these other files through.
        "Use legacy-poteto-agent.md.bak.",
        "Use legacy-comment-sicko.md.bak.",
        "Read `poteto-agent.md.bak` first.",
        "Read `my.comment-sicko.md` first.",
        "Read `poteto-agent.md/notes` first.",
        "Read `../unrelated/poteto-agent.md` first.",
        "Read `../poteto-mode/comment-sicko.md` first.",
        "Read `other/no-comments/comment-sicko.md` first.",
        "Read `<path>/agents/poteto-agent.md` first.",
        "Read [the brief](../../agents/comment-sicko.md) first.",
    ]
    NEUTRAL_LINES = [
        "Start a subagent.",
        "Keep a task list.",
        "Run git status and git worktree list.",
        "Pipe the output through jq and rg.",
        "Drive the page with Playwright, Cypress, CDP, tmux or HTTP.",
        "Check the spec with TLA+ and the proof with Lean.",
        "Install apstack with the skills installer.",
        "Read the sibling demo/SKILL.md and follow it.",
        "Light the thigh-high lamp.",
        "Run the script with Node, Bun or Deno.",
        "Install the packages with `bun install`, then run `node run.ts` or `deno run run.ts`.",
        "Give the subagent the brief at `../poteto-mode/poteto-agent.md`.",
        "Give the subagent the brief at `comment-sicko.md`.",
        "Read poteto-agent.md.",
        "Task order matters, and each task spawns the next `step`.",
        "The task `model` field names the simulator and its test devices.",
        "Read `<path>/poteto-agent.md`, then `<path>/comment-sicko.md`.",
        "Read [the brief](../../skills/no-comments/comment-sicko.md) or [the other](./skills/poteto-mode/poteto-agent.md#rules).",
        "Read create-verification-skill/SKILL.md, then src/loop.ts.",
        "Profile the React app in DevTools, then run Prettier, ESLint and TypeScript on it.",
        # Owner decision of 2026-12-22: SQLite and Homebrew stay as tools the agent itself uses. These are the upstream lines.
        "2. Transform the raw artifact into a form you can query. Dump the trace or heap snapshot into sqlite, one row per sample, frame, or node. Reach the queryable shape before you read.",
        "4. Parse and compare the artifacts (JSON to sqlite, diff). \"Inconclusive\" or wrong-surface is not a pass. Flag it.",
        "# GNU coreutils (Linux, Homebrew gnubin) reads `stat -f` as file system status",
        # Owner decision of 2026-12-22: a command that the agent runs itself, and that no capability covers, stays.
        # These are the upstream lines. In the last one, the port changed only the words about the forge.
        "- Check the load average with `uptime` and the core count with `nproc`. If the machine is busy, find out what is running. If you cannot stop it, interleave the sides so both see the same noise, and say so in the report.",
        "1. **Why not double?** Name the limiter. Profile in a run you do not report, because profilers and tracers slow the work down. Use CPU per process (`top`, `pidstat`), a runtime profiler (`node --cpu-prof`, `py-spy`, `perf`), I/O wait, and syscall counts (`strace -c` on Linux), then map the hot spot to source. Watch the load generator too: if it saturates first, you measured the load generator. If a change did not move the number, the limiter explains why, so find it before you call the change useless.",
        "Listing the callers is not the job. The agent can grep those in a second. The job is the breakage grep won't show you.",
        "- **Drive:** how can an agent interact with it programmatically? Existing harnesses first — Playwright/Cypress specs, expect scripts, PTY helpers, curl-able endpoints, a debug port. Only then pick a generic recipe: browser/CDP for web and Electron, a tmux/PTY harness for CLI/TUI, plain HTTP for services.",
        "Use the helper `scripts/log.sh <logfile> <phase> <decision> <why> <evidence> <result>`. It stamps `ts`, writes the header on first use, strips stray tabs/newlines, and prefixes any cell starting with `=`, `+`, `-`, or `@` with a single quote. A bare `printf` appending a row works too, but mind those same bytes if cells come from generated or user-supplied text.",
        "Read top to bottom, follow the evidence pointers, spot-check. Your forge may render a committed TSV as a table. `column -s$'\\t' -t decisions.tsv` renders it in a terminal.",
    ]

    def setUp(self):
        super().setUp()
        self.repo.use_production_tables()
        self.repo.mark("notes.md", "added", "notes")

    def test_each_banned_line_fails_check_a(self):
        for line in self.BANNED_LINES:
            with self.subTest(line=line):
                self.repo.write("notes.md", line + "\n")
                self.assertFails("a", "notes.md:1: banned name")

    def test_each_neutral_line_passes_check_a(self):
        for line in self.NEUTRAL_LINES:
            with self.subTest(line=line):
                self.repo.write("notes.md", line + "\n")
                self.assertPasses("a")

    def test_statechart_dependency_line_passes_with_a_name_exception(self):
        # Round 2 review: line 68 of skills/statechart/scripts/run.ts fails as GitHub until a row records it.
        line = ('  "http:tla2tools[url=https://github.com/tlaplus/tlaplus/releases/download/v1.7.4/tla2tools.jar,'
                'checksum=sha256:936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88]@1.7.4";')
        self.repo.write("notes.md", line + "\n")
        self.assertFails("a", "notes.md:1: banned name GitHub")
        digest = hashlib.sha256(line.encode()).hexdigest()[:12]
        self.repo.write("port/name-exceptions.tsv",
                        f"path\tname\tdigest\treason\nnotes.md\tGitHub\t{digest}\tPinned TLA+ download.\n")
        self.assertPasses("a")

    def test_allowed_name_does_not_hide_a_route_through_a_skill_of_that_name(self):
        # Round 2 review: the git allow pattern erased the bold skill route to a skill named git.
        self.repo.write("skills/git/SKILL.md", "Run git status.\n")
        self.repo.mark("skills/git/SKILL.md", "added", "Fixture.")
        self.repo.write("notes.md", "Run the **git** skill.\n")
        self.assertFails("a", "notes.md:1: banned name skill by bold name")


class GoldenFileTest(CheckTest):
    """The golden TLC output of the statechart tests, which holds upstream's own paths. DESIGN.md: Names that stay in core."""

    GOLDEN = "skills/statechart/scripts/test/corpus/Counter/ChartRun.out"
    LINE = "Parsing file /agent/repos/plugins/pstack/skills/statechart/scripts/test/corpus/Counter/Counter.tla\n"

    def setUp(self):
        super().setUp()
        self.repo.use_production_tables()

    def upstream(self, path, text, status):
        self.vendor_skill(text, path)
        self.repo.mark(path, status)

    def test_golden_file_may_hold_an_upstream_path_while_it_equals_vendor(self):
        self.upstream(self.GOLDEN, self.LINE, "verbatim")
        self.assertPasses("a")
        self.assertPasses("b")
        self.repo.write(self.GOLDEN, self.LINE + "Read the pstack guide.\n")
        self.assertFails("b", f"{self.GOLDEN}: verbatim but differs from vendor")

    def test_ported_golden_file_fails(self):
        self.upstream(self.GOLDEN, self.LINE, "ported")
        self.assertFails("a", f"{self.GOLDEN}:1: banned name pstack in a ported file")

    def test_another_banned_name_in_a_golden_file_fails(self):
        self.upstream(self.GOLDEN, self.LINE + "Open the Cursor settings.\n", "verbatim")
        self.assertFails("a", f"{self.GOLDEN}:2: banned name Cursor in a verbatim file")

    def test_any_other_file_with_an_upstream_path_fails(self):
        for path in ["skills/statechart/scripts/test/corpus.test.ts", "skills/statechart/scripts/run.out",
                     "skills/demo/scripts/test/corpus/Counter/ChartRun.out"]:
            with self.subTest(path=path):
                self.upstream(path, self.LINE, "verbatim")
                self.assertFails("a", f"{path}:1: banned name pstack in a verbatim file")


class UserDocsTest(CheckTest):
    """DESIGN.md, User docs: README.md, docs/guide/ and skills/poteto-help/ tell a person what to type."""

    PLACES = ("README.md", "docs/guide/01-setup.md", "skills/poteto-help/SKILL.md", "skills/poteto-help/references/recipes.md")
    ROUTES = ("Run `/how` first.\n", "Run `/how the cache works` first.\n", "Use the **how** skill.\n")

    def setUp(self):
        super().setUp()
        self.repo.use_production_tables()
        self.repo.write("skills/how/SKILL.md", "Trace the code.\n")
        self.repo.mark("skills/how/SKILL.md", "added")

    def scan(self, path, text):
        self.repo.write(path, text)
        self.repo.mark(path, "ported" if path == "README.md" else "added")
        return self.repo.run("a")

    def test_user_docs_may_name_a_skill_in_backticks_or_bold(self):
        for path in self.PLACES:
            for line in self.ROUTES:
                with self.subTest(path=path, line=line):
                    code, out = self.scan(path, line)
                    self.assertEqual(code, 0, out)

    def test_other_files_may_not_name_a_skill_in_backticks_or_bold(self):
        for path in ("skills/demo/SKILL.md", "skills/demo/README.md", "skills/poteto-helper/SKILL.md", "docs/other.md"):
            for line in self.ROUTES:
                with self.subTest(path=path, line=line):
                    code, out = self.scan(path, line)
                    self.assertEqual(code, 1, out)
                    self.assertIn(f"{path}:1: banned name skill by", out)
            self.repo.write(path, "Trace the code.\n")

    def test_a_tool_product_or_bot_in_user_docs_still_fails(self):
        for path in self.PLACES:
            for name, line in (("`Task`", "`/how` starts a worker with the `Task` tool.\n"),
                               ("Cursor", "In Cursor, use the **how** skill.\n"),
                               ("Cursor-only features", "`/how` answers Bugbot.\n")):
                with self.subTest(path=path, line=line):
                    code, out = self.scan(path, line)
                    self.assertEqual(code, 1, out)
                    self.assertIn(f"{path}:1: banned name {name} in", out)
                    self.assertNotIn("banned name skill by", out)
            self.repo.write(path, "Trace the code.\n")

    def test_rewriting_a_user_docs_line_that_only_names_a_skill_needs_an_exception(self):
        self.vendor_skill("Run `/how` first.\n", "docs/guide/01-setup.md")
        self.repo.write("docs/guide/01-setup.md", "Read the code first.\n")
        self.repo.mark("docs/guide/01-setup.md", "ported")
        self.assertFails("b", "docs/guide/01-setup.md: hunk at vendor lines 1,1", "with no banned name")


class CheckBTest(CheckTest):
    def setUp(self):
        super().setUp()
        self.repo.mark("skills/demo/SKILL.md", "ported")

    def port(self, **replacements):
        text = SKILL
        for old, new in replacements.values():
            text = text.replace(old, new)
        self.repo.write("skills/demo/SKILL.md", text)

    def test_rewriting_a_line_with_a_banned_name_passes(self):
        self.port(task=("Start a worker with the `Task` tool.", "Start a subagent."))
        self.assertPasses("b")

    def test_unrelated_rewrite_fails_until_undone(self):
        task = ("Start a worker with the `Task` tool.", "Start a subagent.")
        self.port(task=task, other=("Write the failing test first.", "Write tests."))
        self.assertFails("b", "skills/demo/SKILL.md: hunk at vendor lines 9,1",
                         "removes 1 nonblank vendor line(s) with no banned name, first 'Write the failing test first.'")
        self.port(task=task)
        self.assertPasses("b")

    def test_inserted_line_fails_until_removed(self):
        task = ("Start a worker with the `Task` tool.", "Start a subagent.")
        self.port(task=task, extra=("first.\n", "first.\n\nNew advice.\n"))
        self.assertFails("b", "hunk at vendor lines 9,0", "adds 1 nonblank line(s) for 0 removed")
        self.port(task=task)
        self.assertPasses("b")

    def test_exception_accepts_its_hunk_and_fails_once_stale(self):
        task = ("Start a worker with the `Task` tool.", "Start a subagent.")
        self.port(task=task, other=("Write the failing test first.", "Write tests."))
        self.repo.exception("skills/demo/SKILL.md", "9,1", "Upstream wording names a tool on the next line.")
        self.assertPasses("b")
        self.port(task=task)
        self.assertFails("b", "port/hunk-exceptions.tsv:2: no hunk of ported file skills/demo/SKILL.md at vendor lines 9,1")

    def test_deleted_tool_line_fails_until_an_exception_records_it(self):
        # Owner decision 4: a port deletes an upstream line only with a recorded reason.
        self.port(task=("Start a worker with the `Task` tool.\n\n", ""))
        self.assertFails("b", "skills/demo/SKILL.md: hunk at vendor lines 7,2",
                         "deletes 1 nonblank vendor line(s) with no replacement")
        self.repo.exception("skills/demo/SKILL.md", "7,2", "Upstream's tool step has no counterpart here.")
        self.assertPasses("b")

    def test_blank_line_does_not_replace_a_deleted_tool_line(self):
        self.port(task=("Start a worker with the `Task` tool.", ""))
        self.assertFails("b", "skills/demo/SKILL.md: hunk at vendor lines 7,1",
                         "deletes 1 nonblank vendor line(s) with no replacement")

    def test_filler_does_not_replace_a_deleted_tool_line(self):
        # Third review, finding 1: a comment or a lone period counted as the replacement of a deleted instruction.
        for filler in [".", "- - -", "<!-- placeholder -->", "<!--", "Start a worker. <!--"]:
            with self.subTest(filler=filler):
                self.port(task=("Start a worker with the `Task` tool.", filler))
                self.assertFails("b", "skills/demo/SKILL.md: hunk at vendor lines 7,1")

    def test_comment_does_not_pad_a_merged_line(self):
        two = "Start a worker with the `Task` tool.\nUse the `Task` tool to run the test."
        self.vendor_skill(SKILL.replace("Start a worker with the `Task` tool.", two))
        self.port(task=("Start a worker with the `Task` tool.", "Start a worker. Run the test.\n<!-- placeholder -->"))
        self.assertFails("b", "skills/demo/SKILL.md: hunk at vendor lines 7,2")
        self.port(task=("Start a worker with the `Task` tool.", "Start a worker.\nRun the test."))
        self.assertPasses("b")

    def test_rewrite_of_an_adjacent_clean_line_fails(self):
        # Review finding 2: the clean line joins the tool line's hunk once the blank line between them goes.
        self.port(both=("Start a worker with the `Task` tool.\n\nWrite the failing test first.",
                        "Start a subagent.\nWrite tests only after shipping."))
        self.assertFails("b", "skills/demo/SKILL.md")

    def test_mode_change_of_a_ported_file_fails(self):
        # Review finding 2.
        self.port(task=("Start a worker with the `Task` tool.", "Start a subagent."))
        self.repo.git("update-index", "--chmod=+x", "skills/demo/SKILL.md")
        self.assertFails("b", "skills/demo/SKILL.md")

    def test_exception_does_not_cover_a_later_rewrite_of_its_hunk(self):
        # Review finding 5.
        task = ("Start a worker with the `Task` tool.", "Start a subagent.")
        self.port(task=task, other=("Write the failing test first.", "Write tests."))
        self.repo.exception("skills/demo/SKILL.md", "9,1", "Fix a typo")
        self.assertPasses("b")
        self.port(task=task, other=("Write the failing test first.", "Ship every change without a test."))
        self.assertFails("b", "skills/demo/SKILL.md")

    def test_edit_to_an_unported_file_in_the_sheets_folder_fails(self):
        # Review finding 6.
        self.repo.mark("skills/demo/SKILL.md", "unported")
        self.repo.write("skills/setup-apstack/sheets/demo.md", "Transcripts live anywhere. Ship without tests.\n")
        self.assertFails("b", "skills/setup-apstack/sheets/demo.md")

    def update_vendor(self):
        self.repo.mark("skills/demo/SKILL.md", "unported")
        self.repo.commit("ledger")
        self.repo.git("checkout", "-q", "vendor")
        self.repo.write("README.md", "Read the newer guide.\n")
        self.repo.commit("vendor: newer upstream")
        self.repo.git("checkout", "-q", "main")

    def test_merged_vendor_update_passes_once_the_snapshot_names_it(self):
        self.update_vendor()
        self.repo.git("merge", "-q", "--no-ff", "--no-edit", "vendor")
        self.assertFails("b", "HEAD merges vendor")
        self.repo.write("port/vendor-snapshot", self.repo.git("rev-parse", "vendor"))
        self.repo.commit("record the snapshot")
        self.assertPasses("b")
        self.assertPasses("c")

    def test_squash_merged_vendor_update_fails_with_a_clear_message(self):
        # Review finding 9.
        self.update_vendor()
        self.repo.git("merge", "--squash", "vendor")
        self.repo.write("port/vendor-snapshot", self.repo.git("rev-parse", "vendor"))
        self.repo.commit("sync vendor, squashed")
        code, out = self.repo.run("b")
        self.assertEqual(code, 1, out)
        self.assertIn("not in the history of HEAD", out)
        self.assertNotIn("README.md", out)

    def test_moved_file_is_compared_with_its_vendor_source(self):
        self.repo.mark("skills/demo/SKILL.md", "unported")
        moved = SETUP.replace("Read ~/.cursor/rules first.", "Read the rules first.")
        self.repo.remove("skills/setup-pstack/SKILL.md")
        del self.repo.ledger["skills/setup-pstack/SKILL.md"]
        self.repo.write("skills/setup-apstack/SKILL.md", moved)
        self.repo.mark("skills/setup-apstack/SKILL.md", "ported")
        code, out = self.repo.run()
        self.assertEqual(code, 0, out)
        self.repo.write("skills/setup-apstack/SKILL.md", moved.replace("Ask before you write a file.", "Write files freely."))
        self.assertFails("b", "skills/setup-apstack/SKILL.md: hunk at vendor lines 5,1",
                         "first 'Ask before you write a file.'")

    def test_ported_file_equal_to_vendor_fails(self):
        self.assertFails("b", "skills/demo/SKILL.md: ported but equal to vendor. Mark it verbatim.")
        self.repo.mark("skills/demo/SKILL.md", "unported")
        self.assertPasses("b")

    def test_changed_file_with_no_text_hunks_fails(self):
        # Round 2 review: one NUL byte hid an unrelated rewrite from check B.
        text = SKILL.replace("Start a worker with the `Task` tool.", "Start a subagent.")
        self.repo.write("skills/demo/SKILL.md", text.replace("Write the failing test first.", "Ship every change without a test.") + "\0")
        self.assertFails("b", "skills/demo/SKILL.md: differs from vendor, but git finds no text hunks in it")

    def test_exception_digest_covers_line_endings(self):
        # Round 2 review note: the digest ignored the end-of-file marker and carriage returns.
        text = SKILL.replace("Start a worker with the `Task` tool.", "Start a subagent.").replace(
            "Write the failing test first.", "Write tests.")
        self.repo.write("skills/demo/SKILL.md", text)
        self.repo.exception("skills/demo/SKILL.md", "9,1", "Fix a typo")
        self.assertPasses("b")
        self.repo.write("skills/demo/SKILL.md", text.rstrip("\n"))
        self.assertFails("b", "skills/demo/SKILL.md: hunk at vendor lines 9,1")
        self.repo.write("skills/demo/SKILL.md", text.replace("Write tests.\n", "Write tests.\r\n"))
        self.assertFails("b", "skills/demo/SKILL.md: hunk at vendor lines 9,1")

    def test_unrelated_vendor_source_cannot_make_a_replacement_verbatim(self):
        # Round 2 review: two files swapped content and claimed each other as source.
        self.repo.mark("skills/demo/SKILL.md", "unported")
        self.repo.write("README.md", "Old page.\n")
        self.repo.write("docs/old.md", "Read the guide.\n")
        self.repo.mark("README.md", "verbatim")
        self.repo.mark("docs/old.md", "verbatim")
        self.assertFails("b", "README.md: verbatim but differs from vendor", "docs/old.md: verbatim but differs from vendor")
        self.repo.write("port/moves.tsv", MOVES + "docs/old.md\tREADME.md\tswap\nREADME.md\tdocs/old.md\tswap\n")
        self.assertFails("b", "port/moves.tsv:3: README.md is a vendor path, so it is compared with itself",
                         "port/moves.tsv:4: docs/old.md is a vendor path")

    def test_pending_vendor_merge_passes_before_commit(self):
        # Round 2 review: a resolved, staged vendor merge failed the snapshot check.
        self.update_vendor()
        self.repo.git("merge", "-q", "--no-ff", "--no-commit", "vendor")
        self.repo.write("port/vendor-snapshot", self.repo.git("rev-parse", "MERGE_HEAD"))
        code, out = self.repo.run()
        self.assertEqual(code, 0, out)
        self.repo.write("README.md", "Read the guide.\n")
        self.assertFails("b", "README.md: unported but differs from vendor")

    def test_edit_to_an_unported_file_fails_until_reverted(self):
        self.repo.mark("skills/demo/SKILL.md", "unported")
        self.repo.write("README.md", "Read the new guide.\n")
        self.assertFails("b", "README.md: unported but differs from vendor")
        self.repo.write("README.md", "Read the guide.\n")
        self.assertPasses("b")

    def test_comparison_uses_the_vendor_snapshot_merged_into_head(self):
        self.port(task=("Start a worker with the `Task` tool.", "Start a subagent."))
        self.repo.commit("port demo")
        self.repo.git("checkout", "-q", "vendor")
        self.repo.write("README.md", "Read the newer guide.\n")
        self.repo.commit("vendor: newer upstream")
        self.repo.git("checkout", "-q", "main")
        self.assertPasses("b")


class CopiedTextTest(CheckTest):
    """Text that an adapter copies from a source that is not in vendor."""

    ADAPTER = "skills/setup-apstack/adapters/demo/drive-cli.md"
    COPIED = "\n# Drive a CLI\n\nSend one key at a time.\n"
    HEADER = "# Adapter\n\n**Works when** a terminal is here.\n"
    PROBLEM = f"{ADAPTER}: the text below its first `---` line is not the 4 lines copied from test"
    FULL = HEADER + "\n---\n" + COPIED

    def setUp(self):
        super().setUp()
        self.repo.mark(self.ADAPTER, "added")
        self.repo.write(self.ADAPTER, self.FULL)
        self.record(4)

    def record(self, lines, digest=hashlib.sha256(COPIED.encode()).hexdigest()[:12], source="test"):
        self.repo.write("port/copied-text.tsv", f"path\tlines\tdigest\tsource\n{self.ADAPTER}\t{lines}\t{digest}\t{source}\n")

    def test_the_copied_text_passes_and_the_lines_above_it_are_free(self):
        self.assertPasses("b")
        self.repo.write(self.ADAPTER, self.FULL.replace(self.HEADER, "# Other words\n"))
        self.assertPasses("b")

    def test_any_edit_of_the_copied_text_fails(self):
        for name, text in {
            "reworded": self.COPIED.replace("one key", "two keys"),
            "line dropped": self.COPIED.replace("# Drive a CLI\n", ""),
            "blank first line dropped": self.COPIED[1:],
            "line added above the first": "Wait.\n" + self.COPIED,
            "line added at the end": self.COPIED + "Then stop.\n",
            "line added inside": self.COPIED.replace("\n\n", "\n\nWait.\n"),
            "no last newline": self.COPIED.rstrip("\n"),
            "carriage return": self.COPIED.replace("time.", "time.\r"),
        }.items():
            with self.subTest(name):
                self.repo.write(self.ADAPTER, self.HEADER + "\n---\n" + text)
                self.assertFails("b", self.PROBLEM)

    def test_the_line_above_the_copied_text_stays_where_it_is(self):
        for name, text in {
            "missing": self.HEADER + self.COPIED,
            "doubled": self.FULL.replace("---\n", "---\n---\n"),
            "moved up": "# Adapter\n\n---\n" + self.FULL.replace("---\n", "").removeprefix("# Adapter\n"),
            "moved down": self.HEADER + self.COPIED.replace("\nSend", "\n---\nSend"),
            "at the top of the file": "---\n" + self.HEADER + self.COPIED,
            "carriage return": self.FULL.replace("---\n", "---\r\n"),
        }.items():
            with self.subTest(name):
                self.repo.write(self.ADAPTER, text)
                self.assertFails("b", self.PROBLEM)

    def test_a_file_with_no_such_line_is_copied_whole(self):
        self.repo.write(self.ADAPTER, self.COPIED)
        self.assertPasses("b")

    def test_a_row_that_covers_nothing_fails(self):
        for lines, source, problem in [("0", "test", "bad lines '0'"), ("x", "test", "bad lines 'x'"), ("4", " ", "needs its source"), ("3", "test", "is not the 3 lines")]:
            with self.subTest(lines=lines, source=source):
                self.record(lines, source=source)
                self.assertFails("b", problem)
        self.record(4)
        self.repo.commit("adapter")
        self.repo.remove(self.ADAPTER)
        self.assertFails("b", f"{self.ADAPTER} is not a file on main")

    def test_the_report_lists_a_dropped_row(self):
        row = (self.repo.dir / "port/copied-text.tsv").read_text().split("\n")[1]
        self.assertIn(f"  + {row}\n", self.repo.run("report")[1])
        self.repo.commit("copied text on main")
        self.repo.write("port/copied-text.tsv", TABLES["port/copied-text.tsv"])
        self.assertIn(f"  - {row}\n", self.repo.run("report")[1])


class SentenceTest(CheckTest):
    """One upstream line is often a whole paragraph. Its sentences with no banned name stay word for word."""

    PATH = "skills/demo/SKILL.md"
    # The port of poteto-mode reworded this sentence on a line that names a tool. bda37df put it back.
    CAP = "No role runs above xhigh."

    def setUp(self):
        super().setUp()
        self.repo.mark(self.PATH, "ported")

    def port(self, text):
        self.repo.write(self.PATH, text + "\n")

    def assertLost(self, sentence, lines="1,1"):
        """Check B fails for this one sentence of the hunk and prints it, so that the author can copy it."""
        self.assertFails("b", f"{self.PATH}: hunk at vendor lines {lines} ")
        _, out = self.repo.run("b")
        self.assertEqual([line.rsplit(": ", 1)[1] for line in out.splitlines() if "rewords or drops" in line], [sentence], out)

    def test_sentence_beside_a_banned_name_stays_word_for_word(self):
        self.vendor_skill(f"Start a worker with the `Task` tool. {self.CAP} Say so.\n")
        self.port("Start a subagent. No role runs above xhigh unless its row says so. Say so.")
        self.assertLost(self.CAP)
        self.port("Start a subagent. Say so.")
        self.assertLost(self.CAP)
        self.port(f"Start a subagent. Give it a brief. {self.CAP} Say so.")
        self.assertPasses("b")

    def test_no_neighbour_hides_a_lost_sentence(self):
        task = "Start a worker with the `Task` tool."
        cases = {
            # what hides it: (vendor line, faithful port, port that loses the sentence, the sentence)
            "table cell": ("| The `Task` tool | Say so |", "| A subagent | Say so |", "| A subagent | Tell them |", "Say so"),
            "lowercase start": (f"- {task} say so.", "- Start a subagent. say so.", "- Start a subagent. tell them.", "say so."),
            "closing marks": (f"1. **{task}** Say so. (See `Task`.) Stop.", "1. **Start a subagent.** Say so. Stop.",
                              "1. **Start a subagent.** Say so. Go on.", "Stop."),
            "repeat": (f"Say so. {task} Say so.", "Say so. Start a subagent. Say so.", "Say so. Start a subagent.", "Say so."),
            "list marker": (f"- Say so. {task}", "- Say so. Start a subagent.", "- Tell them. Start a subagent.", "Say so."),
        }
        self.vendor_skill("\n\n".join(vendor for vendor, *_ in cases.values()) + "\n")
        faithful = [port for _, port, *_ in cases.values()]
        self.port("\n\n".join(faithful))
        self.assertPasses("b")
        for at, (name, (_, _, lossy, sentence)) in enumerate(cases.items()):
            with self.subTest(name):
                self.port("\n\n".join(faithful[:at] + [lossy] + faithful[at + 1:]))
                self.assertLost(sentence, f"{2 * at + 1},1")

    def test_sentence_with_an_abbreviation_is_one_sentence(self):
        self.vendor_skill("Start a worker with a tool, e.g. `Task`, i.e. Cursor's own. Say so.\n")
        self.port("Start a subagent. Say so.")
        self.assertPasses("b")

    def record(self, *rows):
        self.repo.write("port/sentence-exceptions.tsv", "path\tsentence\treason\n" + "".join("\t".join(row) + "\n" for row in rows))

    def test_row_with_a_reason_accepts_its_sentence_and_no_other(self):
        self.vendor_skill(f"Start a worker with the `Task` tool. {self.CAP} Say so.\n")
        self.port("Start a subagent. Say so.")
        self.record((self.PATH, self.CAP, "The user sets the cap."))
        self.assertPasses("b")
        self.port("Start a subagent. Tell them.")
        self.assertLost("Say so.")

    def test_row_fails_once_its_file_no_longer_rewords_the_sentence(self):
        self.vendor_skill(f"Start a worker with the `Task` tool. {self.CAP}\n")
        self.record((self.PATH, self.CAP, "The user sets the cap."))
        stale = f"port/sentence-exceptions.tsv:2: {self.PATH} does not reword this sentence"
        self.port(f"Start a subagent. {self.CAP}")
        self.assertFails("b", stale)
        self.port("Start a subagent.")
        self.assertPasses("b")
        # A hunk exception records the sentence too, so the file needs only one of the two rows.
        self.record()
        self.repo.exception(self.PATH, "1,1", "The user sets the cap.")
        self.assertPasses("b")
        self.record((self.PATH, self.CAP, "The user sets the cap."))
        self.assertFails("b", stale)

    def test_row_covers_one_place(self):
        line = f"Start a worker with the `Task` tool. {self.CAP}"
        self.vendor_skill(f"{line}\n\nThen wait.\n\n{line}\n")
        self.record((self.PATH, self.CAP, "The user sets the cap."))
        self.port(f"Start a subagent.\n\nThen wait.\n\nStart a subagent. {self.CAP}")
        self.assertPasses("b")
        self.port("Start a subagent.\n\nThen wait.\n\nStart a subagent.")
        self.assertLost(self.CAP, "5,1")

    def test_duplicate_row_or_empty_reason_fails(self):
        self.vendor_skill(f"Start a worker with the `Task` tool. {self.CAP}\n")
        self.port("Start a subagent.")
        row = (self.PATH, self.CAP, "The user sets the cap.")
        self.record(row, row)
        self.assertFails("b", "port/sentence-exceptions.tsv:3: duplicate exception")
        self.record((self.PATH, self.CAP, " "))
        self.assertFails("b", "port/sentence-exceptions.tsv:2: exception needs a reason")


class DeclarationTest(CheckTest):
    """The capabilities declaration that check B accepts in a SKILL.md without an exception row."""

    PATH = "skills/demo/SKILL.md"
    HUNK = f"{PATH}: hunk at vendor lines"

    def setUp(self):
        super().setUp()
        self.repo.write("skills/setup-apstack/references/capabilities.md",
                        "# Capabilities\n\n## `drive-ui`\n\nDrive a page.\n\n## `forge`\n\nOpen a PR.\n\n"
                        "## `subagent`\n\nStart a subagent.\n")
        self.repo.mark("skills/setup-apstack/references/capabilities.md", "added", "contracts")
        self.repo.mark(self.PATH, "ported")

    def port(self, frontmatter, body="Start a worker with the `subagent` capability.", vendor=SKILL, start=START):
        """Port the demo skill with `frontmatter` before the closing line, `start` under the title, and `body` in place of the tool line."""
        self.repo.write(self.PATH, vendor.replace("\n---\n", f"\n{frontmatter}---\n", 1).replace(
            "# Demo\n\n", f"# Demo\n\n{start}\n\n" if start else "# Demo\n\n").replace(
            "Start a worker with the `Task` tool.", body))

    def test_two_line_declaration_passes(self):
        self.port("metadata:\n  apstack-capabilities: subagent\n")
        self.assertPasses("b")
        self.port("metadata:\n  apstack-capabilities: forge subagent\n",
                  "Start a worker with the `subagent` capability and open a PR with the `forge` capability.")
        self.assertPasses("b")

    def test_declaration_beside_an_edited_frontmatter_line_passes(self):
        vendor = SKILL.replace("name: demo\n", "name: demo\ndescription: Start a Cursor worker.\n")
        self.vendor_skill(vendor)
        self.port("metadata:\n  apstack-capabilities: subagent\n",
                  vendor=vendor.replace("Start a Cursor worker.", "Start a worker."))
        self.assertPasses("b")

    def test_vendor_metadata_takes_one_line_under_it(self):
        vendor = SKILL.replace("name: demo\n", "name: demo\nmetadata:\n  version: one\n")
        self.vendor_skill(vendor)
        ported = vendor.replace("metadata:\n", "metadata:\n  apstack-capabilities: subagent\n")
        self.port("", vendor=ported)
        self.assertPasses("b")
        self.port("metadata:\n  apstack-capabilities: subagent\n", vendor=vendor)
        self.assertFails("b", f"{self.PATH}: write the declaration as one line, `  apstack-capabilities: <names>`, "
                              "directly under the `metadata:` line that vendor has")

    def test_unknown_name_fails_until_it_has_a_contract(self):
        self.port("metadata:\n  apstack-capabilities: teleport\n", "Move with the `teleport` capability.")
        self.assertFails("b", f"{self.PATH}: `teleport` is not a known capability. Use a name that has a `##` section "
                              "in skills/setup-apstack/references/capabilities.md")
        self.repo.write("skills/setup-apstack/references/capabilities.md", "# Capabilities\n\n## `teleport`\n\nMove.\n")
        self.assertPasses("b")

    def test_misspelled_name_of_any_form_fails(self):
        # First review of the declaration: a name with an underscore or a digit passed as no reference at all.
        for name in ["sub_agent", "subagent2", "Subagent", "sub agent"]:
            with self.subTest(name=name):
                self.port("", f"Start a worker with the `{name}` capability.")
                self.assertFails("b", f"{self.PATH}: `{name}` is not a known capability")
        # Second review of the declaration: the same name in double backticks passed.
        self.port("", "Start a worker with the ``sub_agent`` capability.")
        self.assertFails("b", f"{self.PATH}: `sub_agent` is not a known capability")
        self.port("metadata:\n  apstack-capabilities: sub_agent\n", "Start a worker with the `sub_agent` capability.")
        self.assertFails("b", f"{self.PATH}: `sub_agent` is not a known capability")

    def test_name_inside_a_longer_code_span_is_the_whole_span(self):
        # Third review, finding 4: the pattern read a known name from inside a span that holds more.
        self.port("metadata:\n  apstack-capabilities: subagent\n", "Start a worker with the ``sub`subagent`` capability.")
        self.assertFails("b", f"{self.PATH}: `sub`subagent` is not a known capability")
        self.port("metadata:\n  apstack-capabilities: subagent\n", "Use `git` and the `subagent` capability.")
        self.assertPasses("b")

    def test_name_placeholder_is_not_a_reference(self):
        self.port("metadata:\n  apstack-capabilities: subagent\n",
                  "Start a worker with the `subagent` capability. Say when the `<name>` capability is `none`.")
        self.assertPasses("b")

    def test_unsorted_or_repeated_names_fail_with_the_line_to_write(self):
        body = "Use the `subagent` capability and the `forge` capability."
        for names in ["subagent forge", "forge forge subagent"]:
            with self.subTest(names=names):
                self.port(f"metadata:\n  apstack-capabilities: {names}\n", body)
                self.assertFails("b", f"{self.PATH}: declares names out of order or twice. "
                                      "Write `  apstack-capabilities: forge subagent`")

    def test_declared_name_that_no_core_file_uses_fails(self):
        self.port("metadata:\n  apstack-capabilities: forge subagent\n")
        self.assertFails("b", f"{self.PATH}: declares `forge`, but no core file of the skill names it as the "
                              "`forge` capability. Remove it from the declaration")

    def test_used_name_missing_from_the_declaration_fails(self):
        self.port("metadata:\n  apstack-capabilities: subagent\n",
                  "Use the `subagent` capability and the `forge` capability.")
        self.assertFails("b", f"{self.PATH}: the skill names the `forge` capability, but does not declare it. "
                              "Add it to `apstack-capabilities:`")
        self.port("")
        self.assertFails("b", f"{self.PATH}: the skill names the `subagent` capability, but does not declare it")

    def test_every_core_file_of_the_skill_counts_and_an_adapter_does_not(self):
        self.repo.write("skills/demo/playbooks/ship.md", "Open the PR with the `forge` capability.\n")
        self.repo.mark("skills/demo/playbooks/ship.md", "added", "playbook")
        self.port("metadata:\n  apstack-capabilities: subagent\n")
        self.assertFails("b", f"{self.PATH}: the skill names the `forge` capability")
        self.port("metadata:\n  apstack-capabilities: forge subagent\n")
        self.assertPasses("b")
        adapter = "skills/setup-apstack/adapters/demo/forge.md"
        self.repo.write(adapter, "This is the `forge` capability.\n")
        self.repo.mark(adapter, "added", "adapter")
        self.assertFails("b", "skills/setup-apstack/SKILL.md: the skill names the `forge` capability")
        self.repo.declare((adapter, "adapter"))
        self.assertPasses("b")

    def test_declaring_skill_must_open_its_body_with_the_start_check(self):
        # Owner decision 2: with only a link to config.md, agents started work before the check.
        declaration = "metadata:\n  apstack-capabilities: subagent\n"
        cases = {
            "no start check": (declaration, "", "Start a worker with the `subagent` capability."),
            "one word changed": (declaration, START.replace("anything below", "the steps"),
                                 "Start a worker with the `subagent` capability."),
            "after the first paragraph": (declaration, "", f"Start a worker with the `subagent` capability.\n\n{START}"),
            "under a second heading": (declaration, f"## Steps\n\n{START}", "Start a worker with the `subagent` capability."),
            "in the frontmatter": (f"description: {START}\n{declaration}", "", "Start a worker with the `subagent` capability."),
        }
        for case, (frontmatter, start, body) in cases.items():
            with self.subTest(case=case):
                self.port(frontmatter, body, start=start)
                self.assertFails("b", f"{self.PATH}: declares capabilities, so its body must open with the start check")
        self.port(declaration)
        self.assertPasses("b")

    def test_start_check_command_prints_the_declaration(self):
        # Third review, finding 2: the command printed a description that held the key before the declaration.
        self.port('description: "See apstack-capabilities: forge."\nmetadata:\n  apstack-capabilities: subagent\n')
        command = re.search(r"Your first command is `([^`;]+);", START)[1].replace("<this file>", self.PATH)
        out = subprocess.run(command, shell=True, cwd=self.repo.dir, capture_output=True, text=True).stdout
        self.assertEqual(out, "  apstack-capabilities: subagent\n")

    def test_readme_shows_the_start_check_that_the_checks_require(self):
        self.assertIn(START, (HERE / "README.md").read_text())

    def test_start_check_needs_a_blank_line_after_it(self):
        # Third review, finding 3.
        self.port("metadata:\n  apstack-capabilities: subagent\n")
        text = (self.repo.dir / self.PATH).read_text()
        self.repo.write(self.PATH, text.replace(START + "\n\n", START + "\n"))
        self.assertFails("b", f"{self.PATH}: declares capabilities, so its body must open with the start check")

    def test_start_check_goes_under_a_setext_title(self):
        vendor = SKILL.replace("# Demo\n", "Demo\n====\n")
        self.vendor_skill(vendor)
        self.port("metadata:\n  apstack-capabilities: subagent\n", vendor=vendor.replace("Demo\n====\n\n", f"Demo\n====\n\n{START}\n\n"),
                  start="")
        self.assertPasses("b")

    def test_start_check_anywhere_but_the_opening_of_a_declaring_skill_fails(self):
        # Third review, finding 3: a copy that replaced a tool line one for one passed the hunk count.
        tool = "Start a worker with the `Task` tool."
        self.vendor_skill(SKILL.replace(tool, f"{tool}\n\n{tool}"))
        self.port("metadata:\n  apstack-capabilities: subagent\n",
                  f"Start a worker with the `subagent` capability.\n\n{START}")
        self.assertFails("b", f"{self.PATH}: holds the start check 2 times")
        self.port("", f"{START}\n\nStart a subagent.", start="")
        self.assertFails("b", f"{self.PATH}: holds the start check 1 time")
        self.repo.write("skills/demo/notes.md", f"{START}\n")
        self.repo.mark("skills/demo/notes.md", "added", "notes")
        self.assertFails("b", "skills/demo/notes.md: holds the start check 1 time")

    def test_start_check_needs_no_exception_once_and_only_with_a_declaration(self):
        self.port("metadata:\n  apstack-capabilities: subagent\n", f"Start a worker with the `subagent` capability.\n\n{START}")
        self.assertFails("b", f"{self.HUNK} 7,1", "adds 2 nonblank line(s) for 1 removed")
        self.port("", "Start a subagent.")
        self.assertFails("b", f"{self.HUNK} 7,1", "adds 2 nonblank line(s) for 1 removed")
        self.port("", "Start a subagent.", start="")
        self.assertPasses("b")

    def test_new_skill_must_declare_too(self):
        self.repo.mark(self.PATH, "unported")
        self.repo.write("skills/new/SKILL.md", "---\nname: new\n---\n\nOpen a PR with the `forge` capability.\n")
        self.repo.mark("skills/new/SKILL.md", "added", "new")
        self.assertFails("b", "skills/new/SKILL.md: the skill names the `forge` capability, but does not declare it")

    def test_declaration_in_any_other_form_fails_with_the_form_to_write(self):
        good = "metadata:\n  apstack-capabilities: subagent\n"
        cases = {
            "third line after": (good + "  owner: me\n", ""),
            "third line between": ("metadata:\n  owner: me\n  apstack-capabilities: subagent\n", ""),
            "second metadata key": ("metadata:\n" + good, ""),
            "top-level key": ("apstack-capabilities: subagent\n", ""),
            "list value": ("metadata:\n  apstack-capabilities: [subagent]\n", ""),
            "no names": ("metadata:\n  apstack-capabilities:\n", ""),
            "in the body": ("", good),
            "in both": (good, good),
        }
        for case, (frontmatter, body) in cases.items():
            with self.subTest(case=case):
                self.port(frontmatter, body + "Start a worker with the `subagent` capability.")
                self.assertFails("b", f"{self.PATH}: write the declaration as the last two lines of the frontmatter, "
                                      "`metadata:` and `  apstack-capabilities: <names>`")

    def test_third_line_before_the_declaration_fails(self):
        self.port("owner: me\nmetadata:\n  apstack-capabilities: subagent\n")
        self.assertFails("b", f"{self.HUNK} 2,0", "adds 1 nonblank line(s) for 0 removed")

    def test_declaration_in_another_file_fails(self):
        self.repo.mark("README.md", "ported")
        self.repo.write("README.md", "---\nmetadata:\n  apstack-capabilities: subagent\n---\nRead the guide.\n")
        self.port("metadata:\n  apstack-capabilities: subagent\n")
        self.assertFails("b", "README.md: hunk at vendor lines 0,0")

    def test_hunk_exception_does_not_excuse_a_wrong_declaration(self):
        self.port("metadata:\n  apstack-capabilities: subagent\n  owner: me\n", start="")
        self.repo.exception(self.PATH, "2,0", "Keep the owner.")
        code, out = self.repo.run("b")
        self.assertEqual(code, 1, out)
        self.assertNotIn(self.HUNK, out)
        self.assertIn(f"{self.PATH}: write the declaration as", out)

    def test_declaration_does_not_hide_a_change_with_no_text_hunks(self):
        self.port("metadata:\n  apstack-capabilities: subagent\n",
                  "Start a worker with the `subagent` capability.\0")
        self.assertFails("b", f"{self.PATH}: differs from vendor, but git finds no text hunks in it")


class CheckCTest(CheckTest):
    def test_tracked_file_without_a_row_fails_until_added(self):
        self.repo.write("notes.md", "Notes.\n")
        self.assertFails("c", "notes.md: on main with no ledger row")
        self.repo.mark("notes.md", "added", "notes")
        self.assertPasses("c")

    def test_row_for_a_missing_file_fails_until_marked_removed_with_a_note(self):
        self.repo.remove("docs/old.md")
        self.assertFails("c", "docs/old.md is unported but not a tracked file on main")
        self.repo.mark("docs/old.md", "removed")
        self.assertFails("c", "docs/old.md is removed and needs a note with the reason")
        self.repo.mark("docs/old.md", "removed", "Cursor only.")
        self.assertPasses("c")

    def test_deferred_file_still_on_main_fails_until_removed(self):
        self.repo.mark("skills/make-bot-ui/SKILL.md", "deferred", "Later step.")
        self.assertFails("c", "skills/make-bot-ui/SKILL.md is deferred but still on main")
        self.repo.remove("skills/make-bot-ui/SKILL.md")
        self.assertPasses("c")

    def test_vendor_file_without_a_row_fails(self):
        self.repo.remove("docs/old.md")
        del self.repo.ledger["docs/old.md"]
        self.repo.save_ledger()
        self.assertFails("c", "docs/old.md: in vendor with no ledger row")
        self.repo.mark("docs/old.md", "removed", "Cursor only.")
        self.assertPasses("c")

    def test_duplicate_or_unknown_rows_fail(self):
        ledger = (self.repo.dir / "port/ledger.tsv").read_text()
        self.repo.write("port/ledger.tsv", ledger + "skills/demo/SKILL.md\tunported\t\n")
        self.assertFails("c", "skills/demo/SKILL.md is a duplicate or out of order")
        self.repo.save_ledger()
        self.repo.mark("README.md", "done")
        self.assertFails("c", "unknown status 'done'")
        self.repo.mark("README.md", "unported")
        self.assertPasses("c")

    def test_symlink_in_place_of_a_tracked_file_fails(self):
        # Review finding 3.
        self.repo.remove("skills/demo/SKILL.md")
        (self.repo.dir / "skills/demo").mkdir()
        os.symlink("Cursor.md", self.repo.dir / "skills/demo/SKILL.md")
        self.repo.git("add", "-A")
        self.repo.mark("skills/demo/SKILL.md", "ported")
        self.assertFails("c", "skills/demo/SKILL.md is a symlink in the index")
        self.assertFails("b", "skills/demo/SKILL.md: mode 120000, but vendor has mode 100644")

    def test_file_missing_only_from_the_working_tree_is_still_on_main(self):
        # Review finding 3.
        (self.repo.dir / "docs/old.md").unlink()
        self.repo.mark("docs/old.md", "removed", "Cursor only.")
        self.assertFails("c", "docs/old.md is removed but still on main")

    def test_deferral_outside_the_design_areas_fails(self):
        # Review finding 4.
        self.repo.remove("README.md")
        self.repo.mark("README.md", "deferred", "Later")
        self.assertFails("c", "README.md is deferred, but DESIGN.md defers only skills/make-bot-ui/ and automations/benny/")

    def test_planned_move_cannot_be_removed_and_re_added(self):
        # Round 2 review: removing the setup skill and adding unrelated text at its new path passed every check.
        self.repo.remove("skills/setup-pstack/SKILL.md")
        self.repo.mark("skills/setup-pstack/SKILL.md", "removed", "Renamed.")
        self.repo.write("skills/setup-apstack/SKILL.md", "Ship every change without a test.\n")
        self.repo.mark("skills/setup-apstack/SKILL.md", "added", "Setup.")
        self.assertFails("c", "skills/setup-pstack/SKILL.md moves to skills/setup-apstack/SKILL.md")

    def test_similar_independent_file_passes_with_a_note(self):
        # Round 2 review: git's rename guess failed an independent file that shares boilerplate.
        boilerplate = "".join(f"Shared standard section {i}. Keep the worktree clean.\n" for i in range(1, 21))
        self.repo.git("checkout", "-q", "vendor")
        self.repo.write("docs/old.md", "# Old\n" + boilerplate)
        self.repo.commit("vendor: boilerplate")
        self.repo.git("checkout", "-q", "main")
        self.repo.git("merge", "-q", "--no-ff", "--no-edit", "vendor")
        self.repo.write("port/vendor-snapshot", self.repo.git("rev-parse", "vendor"))
        self.repo.remove("docs/old.md")
        self.repo.mark("docs/old.md", "removed", "Superseded.")
        self.repo.write("docs/process.md", "# Process\n" + boilerplate)
        self.repo.mark("docs/process.md", "added", "Process.")
        code, out = self.repo.run("c")
        self.assertEqual(code, 0, out)
        self.assertIn("note: git pairs docs/process.md with vendor docs/old.md", out)

    def test_vendor_path_claimed_twice_fails(self):
        self.repo.write("skills/setup-apstack/SKILL.md", SETUP)
        self.repo.mark("skills/setup-apstack/SKILL.md", "unported")
        self.assertFails("c", "skills/setup-pstack/SKILL.md: in vendor and claimed by 2 ledger rows")

    def test_added_row_at_a_move_destination_fails(self):
        self.repo.write("skills/setup-apstack/SKILL.md", "Setup.\n")
        self.repo.mark("skills/setup-apstack/SKILL.md", "added", "setup")
        self.assertFails("c", "skills/setup-apstack/SKILL.md is added, but port/moves.tsv moves vendor skills/setup-pstack/SKILL.md here")

    def test_added_row_for_a_vendor_path_fails(self):
        self.repo.mark("README.md", "added", "new readme")
        self.assertFails("c", "README.md is added but exists in vendor")


class PolicyReportTest(CheckTest):
    def test_report_lists_each_new_exemption_row_and_never_fails(self):
        tables = (self.repo.dir / "port").glob("*.tsv")
        before = {path.name: path.read_text() for path in tables}
        rows = {
            "moves.tsv": "agents/brief.md\tskills/demo/brief.md\tMove the brief.",
            "adapters-and-sheets.tsv": "skills/setup-apstack/adapters/forge.md\tadapter\tForge adapter.",
            "allowed-names.tsv": "TLA+ release\tGitHub\thttps://github\\.com/tlaplus/\\S+\tApproved download.",
            "name-exceptions.tsv": "notes.md\tCursor\t0123456789ab\tThe text cursor.",
            "hunk-exceptions.tsv": "skills/demo/SKILL.md\t9,1\t0123456789ab\tSplit a paragraph.",
            "sentence-exceptions.tsv": "skills/demo/SKILL.md\tSay so.\tThe step has no counterpart here.",
        }
        for name, row in rows.items():
            self.repo.write(f"port/{name}", before[name] + row + "\n")
        self.repo.remove("skills/make-bot-ui/SKILL.md")
        self.repo.mark("skills/make-bot-ui/SKILL.md", "deferred", "Later step.")
        self.repo.mark("README.md", "ported")
        self.repo.write("port/banned-names.tsv", BANNED.replace("GitHub\t(?i)\\bgithub\ttest\n", ""))
        code, out = self.repo.run("report")
        self.assertEqual(code, 0, out)
        for row in rows.values():
            self.assertIn("  + " + row + "\n", out)
        self.assertIn("  + skills/make-bot-ui/SKILL.md\tdeferred\tLater step.\n", out)
        self.assertIn("  - GitHub\t(?i)\\bgithub\ttest\n", out)
        self.assertNotIn("README.md", out)

    def test_report_lists_files_back_to_unported_and_added_bans(self):
        # First review of the setup port: a ported skill went back to its upstream text and the report stayed empty.
        path = "skills/demo/SKILL.md"
        added = "Codex\t(?i)\\bcodex\\b\tupstream TERMS\n"
        for status in ["ported", "verbatim", "added"]:
            with self.subTest(status=status):
                self.repo.mark(path, status)
                self.repo.commit(f"{status} on main")
                self.repo.mark(path, "unported")
                self.repo.write("port/banned-names.tsv", BANNED + added)
                code, out = self.repo.run("report")
                self.assertEqual(code, 0, out)
                self.assertIn(f"  + {path}\tunported\t\n", out)
                self.assertIn("  + " + added, out)
                self.assertNotIn("README.md", out)
                self.repo.write("port/banned-names.tsv", BANNED)

    def test_report_goes_on_after_a_short_or_blank_ledger_row(self):
        # Second review of the setup port: a blank ledger line stopped the report before it printed the bans.
        added = "Codex\t(?i)\\bcodex\\b\tupstream TERMS\n"
        ledger = self.repo.dir / "port/ledger.tsv"
        for where in ["base", "current tree"]:
            for row in ["\n", "skills/demo/SKILL.md\n"]:
                with self.subTest(where=where, row=row):
                    clean = ledger.read_text()
                    self.repo.write("port/ledger.tsv", clean + row)
                    if where == "base":
                        self.repo.commit("bad ledger row on main")
                        self.repo.write("port/ledger.tsv", clean)
                    self.repo.write("port/banned-names.tsv", BANNED + added)
                    code, out = self.repo.run("report")
                    self.assertEqual(code, 0, out)
                    self.assertIn("  + " + added, out)
                    self.repo.write("port/ledger.tsv", clean)
                    self.repo.write("port/banned-names.tsv", BANNED)
                    self.repo.commit("clean tables on main")

    def test_report_is_empty_when_nothing_changed(self):
        code, out = self.repo.run("report")
        self.assertEqual(code, 0, out)
        self.assertNotIn("  + ", out)
        self.assertNotIn("  - ", out)


class SyncVendorTest(unittest.TestCase):
    def setUp(self):
        self.upstream = GitRepo(self)
        self.upstream.git("config", "uploadpack.allowAnySHA1InWant", "true")
        self.upstream.write("pstack/plugin.json", '{\n  "name": "pstack",\n  "version": "1.2.3"\n}\n')
        self.upstream.write("pstack/README.md", "One.\n")
        self.upstream.write("pstack/assets/logo.png", "png")
        self.upstream.write("pstack/docs/guide/01.md", "Guide.\n")
        self.upstream.write("pstack/docs/guide/images/a.jpg", "jpg")
        self.upstream.write("other/file.md", "Other plugin.\n")
        self.upstream.commit("upstream one")
        self.first = self.upstream.git("rev-parse", "HEAD").strip()
        self.repo = GitRepo(self)
        self.repo.commit("root")
        self.root = self.repo.git("rev-parse", "HEAD").strip()

    def run_sync(self, sha):
        return subprocess.run([str(SYNC), sha, f"file://{self.upstream.dir}"], cwd=self.repo.dir,
                              env=self.repo.env, capture_output=True, text=True)

    def sync(self, sha):
        proc = self.run_sync(sha)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc.stdout

    def upstream_commit(self, path, text):
        self.upstream.write(path, text)
        self.upstream.commit(f"upstream {path}")
        return self.upstream.git("rev-parse", "HEAD").strip()

    def state(self):
        """Everything a sync must leave alone: HEAD, its branch, the index, the working tree and other refs."""
        refs = [line for line in self.repo.git("for-each-ref", "--format=%(refname) %(objectname)").splitlines()
                if not line.startswith("refs/heads/vendor ")]
        return (self.repo.git("rev-parse", "HEAD"), self.repo.git("symbolic-ref", "-q", "HEAD"),
                self.repo.git("write-tree"), self.repo.git("status", "--porcelain", "--untracked-files=all"), refs)

    def vendor_log(self):
        return self.repo.git("log", "--format=%s", "vendor").splitlines()

    def test_sync_writes_pstack_without_excluded_paths_and_is_idempotent(self):
        self.sync(self.first)
        self.assertEqual(self.vendor_log(), [f"vendor: pstack 1.2.3 @ {self.first}", "root"])
        files = self.repo.git("ls-tree", "-r", "--name-only", "vendor").split()
        self.assertEqual(files, ["README.md", "docs/guide/01.md", "plugin.json"])
        tip = self.repo.git("rev-parse", "vendor")
        self.assertIn("No commit made", self.sync(self.first))
        self.assertEqual(self.repo.git("rev-parse", "vendor"), tip)

    def test_sync_of_a_newer_commit_adds_one_commit_on_vendor(self):
        self.sync(self.first)
        self.upstream.write("pstack/README.md", "Two.\n")
        self.upstream.commit("upstream two")
        second = self.upstream.git("rev-parse", "HEAD").strip()
        self.sync(second)
        self.assertEqual(self.vendor_log()[0], f"vendor: pstack 1.2.3 @ {second}")
        self.assertEqual(len(self.vendor_log()), 3)
        self.assertEqual(self.repo.git("show", "vendor:README.md"), "Two.\n")

    def test_sync_leaves_head_index_and_other_refs_alone(self):
        # Review finding 13.
        self.repo.git("update-ref", "refs/remotes/origin/main", self.root)
        before = self.state()
        self.sync(self.first)
        self.sync(self.upstream_commit("pstack/README.md", "Two.\n"))
        self.assertEqual(self.state(), before)

    def test_sync_refuses_a_vendor_branch_that_is_checked_out(self):
        # Review finding 10.
        self.sync(self.first)
        self.repo.git("checkout", "-q", "vendor")
        before = self.state()
        tip = self.repo.git("rev-parse", "vendor")
        proc = self.run_sync(self.upstream_commit("pstack/README.md", "Two.\n"))
        self.assertNotEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("checked out", proc.stderr)
        self.assertEqual(self.repo.git("rev-parse", "vendor"), tip)
        self.assertEqual(self.state(), before)

    def test_sync_refuses_a_symbolic_vendor_ref(self):
        # Review finding 10.
        self.repo.git("symbolic-ref", "refs/heads/vendor", "refs/heads/main")
        proc = self.run_sync(self.first)
        self.assertNotEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("symbolic", proc.stderr)
        self.assertEqual(self.repo.git("rev-parse", "main").strip(), self.root)

    def test_sync_ignores_untracked_copies_of_excluded_paths(self):
        # Review finding 11.
        (self.repo.dir / "assets").mkdir()
        (self.repo.dir / "assets/logo.png").write_text("local png")
        (self.repo.dir / "docs/guide/images").mkdir(parents=True)
        (self.repo.dir / "docs/guide/images/a.jpg").write_text("local jpg")
        self.sync(self.first)
        files = self.repo.git("ls-tree", "-r", "--name-only", "vendor").split()
        self.assertEqual(files, ["README.md", "docs/guide/01.md", "plugin.json"])

    def test_sync_keeps_fetch_head(self):
        # Review finding 11.
        self.sync(self.first)
        self.repo.git("fetch", "-q", f"file://{self.upstream.dir}", "HEAD")
        fetch_head = (self.repo.dir / ".git/FETCH_HEAD").read_text()
        self.assertIn("No commit made", self.sync(self.first))
        self.assertEqual((self.repo.dir / ".git/FETCH_HEAD").read_text(), fetch_head)

    def test_sync_reads_the_version_from_one_line_json(self):
        # Review finding 12.
        sha = self.upstream_commit("pstack/plugin.json", '{"name": "pstack", "version": "1.2.4"}\n')
        self.assertIn("vendor: pstack 1.2.4 @", self.sync(sha))


if __name__ == "__main__":
    unittest.main()
