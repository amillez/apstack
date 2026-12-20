"""Tests for port/checks.py and port/sync-vendor.sh. Run: python3 -B -m unittest discover -s port"""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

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

BANNED = """name\tpattern\tsource
`Task`\t`Task`\ttest
Cursor\t(?i)\\bcursor\\b\ttest
skill by slash command\t`/{skill}`\ttest
"""

LEDGER = {
    "README.md": ("unported", ""),
    "docs/old.md": ("unported", ""),
    "port/banned-names.tsv": ("added", "list"),
    "port/exceptions.tsv": ("added", "exceptions"),
    "port/ledger.tsv": ("added", "ledger"),
    "skills/demo/SKILL.md": ("unported", ""),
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
        self.git("add", "-A")

    def remove(self, path):
        self.git("rm", "-q", path)

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)


class Fixture(GitRepo):
    """A repo whose vendor branch holds two upstream files and whose main adds the port tables."""

    def __init__(self, test):
        super().__init__(test)
        self.commit("root")
        self.write("skills/demo/SKILL.md", SKILL)
        self.write("README.md", "Read the guide.\n")
        self.write("docs/old.md", "Old page.\n")
        self.commit("vendor: upstream")
        self.git("branch", "vendor")
        self.ledger = dict(LEDGER)
        self.write("port/banned-names.tsv", BANNED)
        self.write("port/exceptions.tsv", "path\tvendor_lines\treason\n")
        self.save_ledger()
        self.commit("port tables")

    def save_ledger(self):
        rows = [f"{path}\t{status}\t{note}\n" for path, (status, note) in sorted(self.ledger.items())]
        self.write("port/ledger.tsv", "path\tstatus\tnote\n" + "".join(rows))

    def mark(self, path, status, note=""):
        self.ledger[path] = (status, note)
        self.save_ledger()

    def exception(self, path, lines, reason):
        self.write("port/exceptions.tsv", f"path\tvendor_lines\treason\n{path}\t{lines}\t{reason}\n")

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

    def test_exempt_files_may_name_tools(self):
        self.repo.write("DESIGN.md", "Ship an adapter for Cursor.\n")
        self.repo.write("skills/setup-apstack/adapters/forge.md", "Use the `Task` tool.\n")
        self.repo.mark("DESIGN.md", "added")
        self.repo.mark("skills/setup-apstack/adapters/forge.md", "added")
        self.assertPasses("a")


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
        self.assertFails("b", "skills/demo/SKILL.md: hunk at vendor lines 9,1 touches no line with a banned name")
        self.port(task=task)
        self.assertPasses("b")

    def test_inserted_line_fails_until_removed(self):
        task = ("Start a worker with the `Task` tool.", "Start a subagent.")
        self.port(task=task, extra=("first.\n", "first.\n\nNew advice.\n"))
        self.assertFails("b", "hunk at vendor lines 9,0 touches no line with a banned name")
        self.port(task=task)
        self.assertPasses("b")

    def test_exception_accepts_its_hunk_and_fails_once_stale(self):
        task = ("Start a worker with the `Task` tool.", "Start a subagent.")
        self.port(task=task, other=("Write the failing test first.", "Write tests."))
        self.repo.exception("skills/demo/SKILL.md", "9,1", "Upstream wording names a tool on the next line.")
        self.assertPasses("b")
        self.port(task=task)
        self.assertFails("b", "port/exceptions.tsv:2: no hunk of skills/demo/SKILL.md at vendor lines 9,1")

    def test_ported_file_equal_to_vendor_fails(self):
        self.assertFails("b", "skills/demo/SKILL.md: ported but equal to vendor. Mark it verbatim.")
        self.repo.mark("skills/demo/SKILL.md", "unported")
        self.assertPasses("b")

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


class CheckCTest(CheckTest):
    def test_tracked_file_without_a_row_fails_until_added(self):
        self.repo.write("notes.md", "Notes.\n")
        self.assertFails("c", "notes.md: on main with no ledger row")
        self.repo.mark("notes.md", "added", "notes")
        self.assertPasses("c")

    def test_row_for_a_missing_file_fails_until_marked_deferred_with_a_note(self):
        self.repo.remove("docs/old.md")
        self.assertFails("c", "docs/old.md is unported but not a tracked file on main")
        self.repo.mark("docs/old.md", "deferred")
        self.assertFails("c", "docs/old.md is deferred and needs a note with the reason")
        self.repo.mark("docs/old.md", "deferred", "Later step.")
        self.assertPasses("c")

    def test_deferred_file_still_on_main_fails_until_removed(self):
        self.repo.mark("docs/old.md", "deferred", "Later step.")
        self.assertFails("c", "docs/old.md is deferred but still on main")
        self.repo.remove("docs/old.md")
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

    def test_added_row_for_a_vendor_path_fails(self):
        self.repo.mark("README.md", "added", "new readme")
        self.assertFails("c", "README.md is added but exists in vendor")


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

    def sync(self, sha):
        proc = subprocess.run([str(SYNC), sha, f"file://{self.upstream.dir}"], cwd=self.repo.dir,
                              env=self.repo.env, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc.stdout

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


if __name__ == "__main__":
    unittest.main()
