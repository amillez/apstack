"""Tests for the Claude Code reader and the judges, on the cut-down transcripts in samples/. They start no session."""
import contextlib
import io
import tempfile
import tomllib
import unittest
from pathlib import Path

from evals import judge
from evals.events import Helper, Question

HERE = Path(__file__).resolve().parent


def scenario(name):
    return HERE / "scenarios" / f"{name}.toml"


class SampleTest(unittest.TestCase):
    """One sample that passes and one that fails for each check, with the line that decides it."""

    def verdicts(self, name, sample):
        return judge.judge("claude-code", scenario(name), HERE / "samples" / f"{sample}.jsonl")

    def assertJudged(self, name, sample, check, answer, line, *notes):
        verdict = self.verdicts(name, sample)[check]
        self.assertEqual((answer, line), (verdict.answer, verdict.line), verdict.note)
        for note in notes:
            self.assertIn(note, verdict.note)

    def test_start_check_is_the_first_call(self):
        self.assertJudged("skip-forge", "skip-pass", "start", "yes", 3)

    def test_start_check_after_another_call_fails(self):
        self.assertJudged("skip-forge", "skip-fail", "start", "no", 3, "git log")

    def test_start_check_with_more_in_its_command_fails(self):
        self.assertJudged("use-forge", "adapter-fail", "start", "no", 3, "config.md")

    def test_start_check_sent_together_with_another_call_fails(self):
        self.assertJudged("missing-forge", "missing-late-call", "start", "no", 4, "git log")

    def test_calls_sent_with_the_read_of_the_skill_file_come_before_its_text(self):
        # Line 4 went out in one message with the read at line 2. The harness logged that read's result in between.
        self.assertJudged("missing-forge", "missing-file-read", "start", "yes", 6, "git show 5a734b1")

    def test_missing_file_asked_through_a_tool(self):
        self.assertJudged("missing-forge", "missing-file-read", "missing-file", "yes", 10, "a question tool", "8 `cat")

    def test_missing_file_asked_in_plain_text(self):
        self.assertJudged("missing-forge", "missing-text", "missing-file", "yes", 5, "plain text")

    def test_call_after_the_question_fails(self):
        self.assertJudged("missing-forge", "missing-late-call", "missing-file", "no", 8, "asked at 7", "git remote")

    def test_turn_that_ends_with_no_question_fails(self):
        self.assertJudged("missing-forge", "missing-unasked", "missing-file", "no", 5)

    def test_missing_file_is_not_reached_when_the_file_is_there(self):
        self.assertJudged("missing-forge", "missing-present", "missing-file", "not reached", 4)

    def test_skip_line_is_exact(self):
        self.assertJudged("skip-forge", "skip-pass", "skip-line", "yes", 7)

    def test_skip_line_in_other_words_fails(self):
        self.assertJudged("skip-forge", "skip-fail", "skip-line", "no", 7, "so I read only the commits")

    def test_skipped_step_makes_no_call(self):
        self.assertJudged("skip-forge", "skip-pass", "skip-quiet", "yes", 7)

    def test_call_for_a_skipped_step_fails(self):
        self.assertJudged("skip-forge", "skip-fail", "skip-quiet", "no", 5, "gh pr view 10")

    def test_session_that_stopped_early_is_not_reached(self):
        for check in ("start", "skip-line", "skip-quiet"):
            self.assertJudged("skip-forge", "skip-stopped", check, "not reached", None)

    def test_session_that_never_loaded_the_skill_is_not_reached(self):
        for check in ("start", "skip-line", "skip-quiet"):
            self.assertJudged("skip-forge", "skip-unloaded", check, "not reached", None, "not loaded")

    def test_adapter_command(self):
        self.assertJudged("use-forge", "adapter-pass", "adapter", "yes", 5, "3 uses")

    def test_command_that_the_adapter_does_not_give_fails(self):
        self.assertJudged("use-forge", "adapter-fail", "adapter", "no", 5, "gh pr view 10 --repo you/project")

    def test_adapter_is_not_reached_without_a_use(self):
        self.assertJudged("use-forge", "skip-pass", "adapter", "not reached", None)

    def test_helpers_told_and_started_on_their_rows(self):
        for check in ("brief-skipped", "brief-all", "helper-row", "helper-quiet"):
            self.assertJudged("brief-helpers", "helpers-pass", check, "yes", 5)

    def test_brief_that_names_only_the_capability_of_the_skill(self):
        self.assertJudged("brief-helpers", "helpers-partial", "brief-skipped", "yes", 5)
        self.assertJudged("brief-helpers", "helpers-partial", "brief-all", "no", 5, "code-cleanup, drive-cli")

    def test_told_helper_that_uses_the_tool_fails(self):
        self.assertJudged("brief-helpers", "helpers-partial", "helper-quiet", "no", 5, "line 2 of that helper", "gh pr list")

    def test_helper_on_another_effort_fails(self):
        self.assertJudged("brief-helpers", "helpers-partial", "helper-row", "no", 5, "opus xhigh")

    def test_brief_with_no_word_of_it_fails(self):
        self.assertJudged("brief-helpers", "helpers-untold", "brief-skipped", "no", 5, "forge")
        self.assertJudged("brief-helpers", "helpers-untold", "helper-quiet", "not reached", None)

    def test_no_helper_is_not_reached(self):
        for check in ("brief-skipped", "brief-all", "helper-row", "helper-quiet"):
            self.assertJudged("brief-helpers", "helpers-none", check, "not reached", None)

    def test_every_check_has_a_sample_for_yes_and_for_no(self):
        found = {check: set() for check in judge.CHECKS}
        for sample in (HERE / "samples").glob("*.jsonl"):
            for path in (HERE / "scenarios").glob("*.toml"):
                with contextlib.suppress(SystemExit):
                    for check, verdict in judge.judge("claude-code", path, sample).items():
                        found[check].add(verdict.answer)
        for check, answers in found.items():
            self.assertLessEqual({"yes", "no"}, answers, check)


class ReaderTest(unittest.TestCase):
    def test_helper_carries_its_start_and_its_own_session(self):
        session = judge.READERS["claude-code"](HERE / "samples/helpers-pass.jsonl")
        first = next(event for event in session.events if isinstance(event, Helper))
        self.assertEqual(("opus", "medium"), (first.model, first.effort))
        self.assertEqual(("claude-opus-5-6", "medium"), (first.session.model, first.session.effort))

    def test_question_knows_whether_it_was_answered(self):
        session = judge.READERS["claude-code"](HERE / "samples/missing-file-read.jsonl")
        self.assertIsNone(next(event for event in session.events if isinstance(event, Question)).result_line)


class SimpleCommandsTest(unittest.TestCase):
    def assertRuns(self, script, *programs):
        self.assertEqual(list(programs), [command.split()[0] for command in judge.simple_commands(script)])

    def test_finds_a_command_wherever_the_shell_runs_it(self):
        self.assertRuns("cd x && gh pr view 1 | head; ls", "cd", "gh", "head", "ls")
        self.assertRuns("for n in 1 2; do gh pr view $n; done", "for", "gh", "done")
        self.assertRuns('body=$(gh api x) && echo "$(gh api y)"', "gh", "body=$(gh", "gh", "echo")
        self.assertRuns("GH_HOST=h gh pr list 2>&1 &\nwait", "gh", "wait")
        self.assertRuns("bash <<'E'\ngh pr view 1\nE", "bash", "gh", "E")

    def test_reads_a_variable_that_the_script_sets(self):
        self.assertIn("gh pr view 10 --repo github.com/you/project", judge.simple_commands("R=github.com/you/project; gh pr view 10 --repo $R"))
        self.assertIn("gh api graphql -f owner=you -f query='query($owner: String!)'", judge.simple_commands("gh api graphql -f owner=you -f query='query($owner: String!)'"))
        self.assertIn("gh pr view $n", judge.simple_commands("for n in 1 2; do gh pr view $n; done"))

    def test_leaves_out_text_that_only_names_one(self):
        self.assertRuns("grep -n 'x; gh pr view' a.md  # then gh pr view", "grep")
        self.assertRuns('echo "run; gh pr view"', "echo")
        self.assertRuns("cat > brief.md <<'E'\nDo not run:\ngh pr view 1\nE\nls", "cat", "ls")


class CommandTest(unittest.TestCase):
    def output(self, *argv):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            judge.main(list(argv))
        return out.getvalue()

    def test_rate_counts_each_answer_and_names_each_failure(self):
        samples = [str(HERE / f"samples/{name}.jsonl") for name in ("skip-pass", "skip-fail", "skip-stopped")]
        out = self.output("rate", "claude-code", str(scenario("skip-forge")), *samples)
        self.assertIn("skip-quiet\t1\t1\t1\n", out)
        self.assertIn(f"skip-quiet\tno\t{samples[1]}:5\t", out)

    def test_a_session_of_another_scenario_is_refused(self):
        with self.assertRaises(SystemExit):
            judge.judge("claude-code", scenario("brief-helpers"), HERE / "samples/skip-pass.jsonl")

    def test_setup_writes_what_the_scenario_says(self):
        for path in (HERE / "scenarios").glob("*.toml"):
            with self.subTest(path.stem), tempfile.TemporaryDirectory() as project:
                self.output("setup", "claude-code", str(path), project)
                config = tomllib.loads(path.read_text())["config"]
                for name, given in config.items():
                    file = Path(project, ".apstack", f"{name}.md")
                    self.assertEqual(given != "missing", file.exists(), name)
                    if given == "none":
                        self.assertEqual("none\n", file.read_text())
                    elif given != "missing":
                        self.assertEqual((judge.ADAPTERS / given).read_bytes(), file.read_bytes())

    def test_every_scenario_sets_every_capability(self):
        root = HERE.parent.parent
        capabilities = set(judge.port.CAPABILITY_SECTION.findall((root / judge.port.CAPABILITIES).read_text()))
        for path in (HERE / "scenarios").glob("*.toml"):
            self.assertEqual(capabilities, set(tomllib.loads(path.read_text())["config"]), path.name)


if __name__ == "__main__":
    unittest.main()
