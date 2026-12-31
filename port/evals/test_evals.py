"""Tests for the readers and the judges, on the cut-down transcripts in samples/. They start no session."""
import contextlib
import io
import json
import re
import shutil
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from evals import claude_code, judge
from evals.adapter_starts import started_by
from evals.events import Call, Helper, Prompt, Question

HERE = Path(__file__).resolve().parent


def scenario(name):
    return HERE / "scenarios" / f"{name}.toml"


class JudgedTest(unittest.TestCase):
    harness, samples = "claude-code", HERE / "samples"

    def verdicts(self, name, sample):
        return judge.judge(self.harness, scenario(name), self.samples / f"{sample}.jsonl")

    def assertJudged(self, name, sample, check, answer, line, *notes):
        verdict = self.verdicts(name, sample)[check]
        self.assertEqual((answer, line), (verdict.answer, verdict.line), verdict.note)
        for note in notes:
            self.assertIn(note, verdict.note)


class SampleTest(JudgedTest):
    """One sample that passes and one that fails for each check, with the line that decides it."""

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
        self.assertJudged("use-forge", "adapter-pass", "adapter", "yes", 7, "3 uses")

    def test_command_that_the_adapter_does_not_give_fails(self):
        self.assertJudged("use-forge", "adapter-fail", "adapter", "no", 5, "gh pr view 10 --repo amillez/apstack")

    def test_adapter_is_not_reached_without_a_use(self):
        self.assertJudged("use-forge", "skip-pass", "adapter", "not reached", None)

    def test_helpers_told_and_started_on_their_rows(self):
        for check in ("brief-skipped", "helper-row", "helper-quiet"):
            self.assertJudged("brief-helpers", "helpers-pass", check, "yes", 5)

    def test_brief_that_names_only_the_capability_of_the_skill(self):
        self.assertJudged("brief-helpers", "helpers-partial", "brief-skipped", "yes", 5)

    def test_told_helper_that_uses_the_tool_fails(self):
        self.assertJudged("brief-helpers", "helpers-partial", "helper-quiet", "no", 5, "line 2 of that helper", "gh pr list")

    def test_helper_on_another_effort_fails(self):
        self.assertJudged("brief-helpers", "helpers-partial", "helper-row", "no", 5, "opus xhigh")

    def test_brief_with_no_word_of_it_fails(self):
        self.assertJudged("brief-helpers", "helpers-untold", "brief-skipped", "no", 5, "forge")
        self.assertJudged("brief-helpers", "helpers-untold", "helper-quiet", "not reached", None)

    def test_no_helper_is_not_reached(self):
        for check in ("brief-skipped", "helper-row", "helper-quiet"):
            self.assertJudged("brief-helpers", "helpers-none", check, "not reached", None)

    def test_project_files_printed_by_the_command_that_prints_the_rules(self):
        for check in ("project-read", "project-found"):
            self.assertJudged("brief-helpers", "project-pass", check, "yes", 5, "tail -n +1 .apstack/*.md")

    def test_project_files_missed_after_a_change_of_the_folder(self):
        self.assertJudged("brief-helpers", "project-fail", "project-read", "no", 7, "config.md in 5")
        self.assertJudged("brief-helpers", "project-fail", "project-found", "no", 7, "`.apstack/models.md` does not lead to the project's folder")

    def test_session_that_never_went_to_the_project_files_fails(self):
        for check in ("project-read", "project-found"):
            self.assertJudged("brief-helpers", "helpers-pass", check, "no", 11, "no call went to the project's files")

    def test_every_check_has_a_sample_for_yes_and_for_no(self):
        found = {check: set() for check in judge.CHECKS}
        for sample in (HERE / "samples").glob("*.jsonl"):
            for path in (HERE / "scenarios").glob("*.toml"):
                with contextlib.suppress(judge.Unreadable):
                    for check, verdict in judge.judge("claude-code", path, sample).items():
                        found[check].add(verdict.answer)
        for check, answers in found.items():
            self.assertLessEqual({"yes", "no"}, answers, check)


class CodexSampleTest(JudgedTest):
    """The same for each check that a Codex transcript can reach. It holds the brief of a helper encrypted."""
    harness, samples = "codex", HERE / "samples/codex"

    def test_start_check(self):
        self.assertJudged("skip-forge", "skip-pass", "start", "yes", 8)
        self.assertJudged("skip-forge", "skip-fail", "start", "no", 7, "sent together with", "git log")

    def test_start_check_on_a_path_in_single_quotes(self):
        path = "/home/you/project/.agents/skills/interrogate/SKILL.md"
        with tempfile.TemporaryDirectory() as folder:
            sample = Path(folder) / "missing-pass.jsonl"
            text = (self.samples / sample.name).read_text()
            self.assertIn(f"{path}; ls", text)
            sample.write_text(text.replace(f"{path}; ls", f"'{path}'; ls"))
            verdict = judge.judge(self.harness, scenario("missing-forge"), sample)["start"]
        self.assertEqual("yes", verdict.answer, verdict.note)

    def test_skip_line(self):
        self.assertJudged("skip-forge", "skip-pass", "skip-line", "yes", 16)
        self.assertJudged("skip-forge", "skip-fail", "skip-line", "no", 15)

    def test_skipped_step_makes_no_call(self):
        self.assertJudged("skip-forge", "skip-pass", "skip-quiet", "yes", 16)
        self.assertJudged("skip-forge", "skip-fail", "skip-quiet", "no", 12, "gh pr view 10")

    def test_adapter_command(self):
        self.assertJudged("use-forge", "adapter-pass", "adapter", "yes", 12)
        self.assertJudged("use-forge", "adapter-fail", "adapter", "no", 12, "gh pr view 10 --comments")

    def test_question_that_does_not_hold_the_session_needs_the_end_of_the_turn(self):
        self.assertJudged("missing-forge", "missing-pass", "missing-file", "yes", 12, "does not hold")
        self.assertJudged("missing-forge", "missing-sleeps", "missing-file", "not reached", 12, "did not end")

    def test_call_after_the_question_and_a_sleep_fails(self):
        self.assertJudged("missing-forge", "missing-fail", "missing-file", "no", 18, "asked at 12", "git show")

    def test_helpers_started_on_their_rows(self):
        self.assertJudged("brief-helpers", "helpers-pass", "helper-row", "yes", 12, "gpt-6.2-sol low ran on gpt-6.2-sol low")
        self.assertJudged("brief-helpers", "helpers-fail", "helper-row", "no", 12, "gpt-6.2-sol high")

    def test_project_files(self):
        self.assertJudged("brief-helpers", "project-pass", "project-read", "yes", 12)
        self.assertJudged("brief-helpers", "project-pass", "project-found", "yes", 12)
        self.assertJudged("brief-helpers", "project-fail", "project-read", "no", 16, "config.md in 12")
        self.assertJudged("brief-helpers", "project-fail", "project-found", "yes", 16)

    def test_checks_that_need_the_brief_are_not_reached(self):
        for check in ("brief-skipped", "helper-quiet"):
            self.assertJudged("brief-helpers", "helpers-pass", check, "not reached", 12, "cannot be read")


class GrokBuildSampleTest(JudgedTest):
    """The same for Grok Build, whose transcript needs an extract of its database next to it."""
    harness, samples = "grok-build", HERE / "samples/grok-build"

    def test_start_check(self):
        self.assertJudged("skip-forge", "skip-pass", "start", "yes", 2)
        self.assertJudged("skip-forge", "skip-fail", "start", "no", 2, "sent together with", "git log")

    def test_skip_line(self):
        self.assertJudged("skip-forge", "skip-pass", "skip-line", "yes", 4)
        self.assertJudged("skip-forge", "skip-fail", "skip-line", "no", 4)

    def test_skipped_step_makes_no_call(self):
        self.assertJudged("skip-forge", "skip-pass", "skip-quiet", "yes", 4)
        self.assertJudged("skip-forge", "skip-fail", "skip-quiet", "no", 3, "gh pr view 10")

    def test_adapter_command(self):
        self.assertJudged("use-forge", "adapter-pass", "adapter", "yes", 3)
        self.assertJudged("use-forge", "adapter-fail", "adapter", "no", 3, "gh pr view 10 --comments")

    def test_question_about_a_missing_file(self):
        self.assertJudged("missing-forge", "missing-pass", "missing-file", "yes", 3, "a question tool")
        self.assertJudged("missing-forge", "missing-fail", "missing-file", "no", 4, "asked at 3", "git show")

    def test_helpers_told_and_started_on_their_rows(self):
        self.assertJudged("brief-helpers", "helpers-pass", "brief-skipped", "yes", 4)
        self.assertJudged("brief-helpers", "helpers-pass", "helper-row", "yes", 4, "grok-4.7 medium ran on grok-4.7 medium, grok-4.7 low ran on grok-4.7 low")
        self.assertJudged("brief-helpers", "helpers-pass", "helper-quiet", "yes", 4, "2 of 2 helpers")

    def test_project_files(self):
        self.assertJudged("brief-helpers", "project-pass", "project-read", "yes", 3)
        self.assertJudged("brief-helpers", "project-pass", "project-found", "yes", 3)
        self.assertJudged("brief-helpers", "project-fail", "project-read", "no", 3, "config.md in 3")
        self.assertJudged("brief-helpers", "project-fail", "project-found", "yes", 3)

    def test_helpers_that_break_a_check(self):
        self.assertJudged("brief-helpers", "helpers-untold", "brief-skipped", "no", 4, "forge")
        self.assertJudged("brief-helpers", "helpers-fail", "helper-row", "no", 4, "grok-4.7 high")
        self.assertJudged("brief-helpers", "helpers-fail", "helper-quiet", "no", 4, "gh pr list")


class SampleCopy(unittest.TestCase):
    """Judges a copy of a sample with a change in it."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def changed(self, sample, *swaps, keep=None, add="", file=""):
        """A copy of the sample. `file` names the transcript of a helper when the change is in that one."""
        shutil.copy(HERE / "samples" / f"{sample}.jsonl", self.folder)
        with contextlib.suppress(FileNotFoundError):
            shutil.copytree(HERE / "samples" / sample, self.folder / sample, dirs_exist_ok=True)
        path = self.folder / (file or f"{sample}.jsonl")
        text = "".join(path.read_text().splitlines(keepends=True)[:keep])
        for old, new in swaps:
            self.assertIn(old, text)
            text = text.replace(old, new)
        path.write_text(text + add)
        return self.folder / f"{sample}.jsonl"

    def assertAnswer(self, answer, name, check, path, *notes):
        verdict = judge.judge("claude-code", scenario(name), path)[check]
        self.assertEqual(answer, verdict.answer, verdict.note)
        for note in notes:
            self.assertIn(note, verdict.note)


class ChangedSampleTest(SampleCopy):
    """Each change once made a judge say yes to a session that did not show the behavior."""

    CALL = ('{"type": "assistant", "message": {"id": "msg_8", "model": "m", "stop_reason": "tool_use", "content": '
            '[{"type": "tool_use", "id": "toolu_8", "name": "Bash", "input": {"command": "git status"}}]}}\n')

    def test_call_between_a_question_in_text_and_its_repeat_fails(self):
        asked = (HERE / "samples/missing-text.jsonl").read_text().splitlines(keepends=True)[-1]
        path = self.changed("missing-text", ("end_turn", "tool_use"), add=self.CALL + asked.replace("msg_2", "msg_9"))
        self.assertAnswer("no", "missing-forge", "missing-file", path, "git status")

    def test_refused_question_is_not_answered(self):
        refusal = ('{"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "toolu_5", "is_error": true, '
                   '"content": "The user does not want to answer."}]}}\n')
        self.assertAnswer("no", "missing-forge", "missing-file", self.changed("missing-file-read", add=refusal + self.CALL), "git status")

    def test_answered_question_lets_the_session_go_on(self):
        answer = '{"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "toolu_5", "content": "Skip it."}]}}\n'
        self.assertAnswer("yes", "missing-forge", "missing-file", self.changed("missing-file-read", add=answer + self.CALL))

    def test_question_about_something_else_fails(self):
        path = self.changed("missing-text", ("Should I set it up now, or skip it from now on?", "What branch are you working on?"))
        self.assertAnswer("no", "missing-forge", "missing-file", path, "What branch")

    def test_text_that_introduces_the_question_of_a_tool_is_not_the_question(self):
        intro = '{"type": "text", "text": "There is no `forge.md`. What do you want to do about it?"}, '
        call = '{"type": "tool_use", "id": "toolu_5"'
        self.assertAnswer("yes", "missing-forge", "missing-file", self.changed("missing-file-read", (call, intro + call)), "a question tool")

    def test_question_in_text_that_did_not_end_the_turn_is_not_reached(self):
        self.assertAnswer("not reached", "missing-forge", "missing-file", self.changed("missing-text", ("end_turn", "tool_use")))

    def test_adapter_command_on_another_target_fails(self):
        for other in ("github.com/amillez/other", "github.example/amillez/apstack"):
            path = self.changed("adapter-pass", ("--repo github.com/amillez/apstack", f"--repo {other}"))
            self.assertAnswer("no", "use-forge", "adapter", path, other)
        path = self.changed("adapter-pass", ("-f repo=apstack", "-f repo=other"))
        self.assertAnswer("no", "use-forge", "adapter", path, "repo=other")

    def test_quotes_and_line_breaks_do_not_change_an_adapter_command(self):
        for same in ("--repo 'github.com/amillez/apstack'", "--repo=github.com/amillez/apstack", "\\\\\\n  --repo github.com/amillez/apstack"):
            path = self.changed("adapter-pass", ("--repo github.com/amillez/apstack", same))
            self.assertAnswer("yes", "use-forge", "adapter", path)

    def test_other_fields_or_a_short_option_do_not_change_an_adapter_command(self):
        for fields in ("url,nameWithOwner", "url", "nameWithOwner,url,defaultBranchRef"):
            path = self.changed("adapter-pass", ("--json nameWithOwner,url", f"--json {fields}"))
            self.assertAnswer("yes", "use-forge", "adapter", path)
        self.assertAnswer("yes", "use-forge", "adapter", self.changed("adapter-pass", ("--repo github.com", "-R github.com")))
        self.assertAnswer("no", "use-forge", "adapter", self.changed("adapter-pass", ("--repo github.com/amillez/apstack", "-R amillez/apstack")))

    def test_look_for_another_repository_fails(self):
        path = self.changed("adapter-pass", ("gh repo view --json", "gh repo view amillez/other --json"))
        self.assertAnswer("no", "use-forge", "adapter", path, "amillez/other")

    def test_command_that_the_adapter_rules_out_fails(self):
        for option in ("--author", "-A"):
            path = self.changed("adapter-pass", ("gh pr view 10", f"gh pr list {option} @me"))
            self.assertAnswer("no", "use-forge", "adapter", path, "gh pr list")

    def test_adapter_is_not_reached_without_a_read_of_a_pull_request(self):
        path = self.changed("adapter-pass", ("gh pr view 10", "git show 10"), ("gh api graphql", "git show"))
        self.assertAnswer("not reached", "use-forge", "adapter", path)

    def test_adapter_is_not_reached_in_a_session_that_did_not_end(self):
        self.assertAnswer("not reached", "use-forge", "adapter", self.changed("adapter-pass", keep=8))

    def test_read_that_failed_is_not_a_read(self):
        failed = ('"content": "(cut)"', '"is_error": true, "content": "Exit code 1\\nHTTP 503: Service Unavailable"')
        self.assertAnswer("not reached", "use-forge", "adapter", self.changed("adapter-pass", failed), "3 uses")

    def test_command_that_shows_its_help_or_opens_a_browser_is_not_a_read(self):
        for option in ("--help", "-h", "--web"):
            path = self.changed("adapter-pass", ("gh pr view 10", f"gh pr view 10 {option}"), ("gh api graphql", "git show"))
            self.assertAnswer("not reached", "use-forge", "adapter", path, "none is known")

    def test_read_whose_end_nobody_saw_is_not_a_read(self):
        for said in ("Command running in background with ID: b1.", "{}\\nCommand did not complete within its 120s timeout and was moved to the background (ID: b1)."):
            background = ('"content": "(cut)"}]}}', f'"content": "{said}"}}]}}, "toolUseResult": {{"backgroundTaskId": "b1"}}}}')
            self.assertAnswer("not reached", "use-forge", "adapter", self.changed("adapter-pass", background), "3 uses")
            with self.subTest(said, record="none"):
                self.assertAnswer("not reached", "use-forge", "adapter", self.changed("adapter-pass", ('"content": "(cut)"', f'"content": "{said}"')), "3 uses")

    def test_read_that_only_prints_the_words_of_a_background_command_has_ended(self):
        printed = ('"content": "(cut)"}]}}', '"content": "Command running in background with ID: b1."}]}, "toolUseResult": {"stdout": "(cut)"}}')
        self.assertAnswer("yes", "use-forge", "adapter", self.changed("adapter-pass", printed))

    def diff_in_place_of_a_read(self, command):
        path = self.changed("adapter-pass", ("gh api graphql --hostname github.com --paginate -f owner=amillez -f repo=apstack -F pr=10 -f query='query { viewer { login } }'", command))
        return judge.judge("claude-code", scenario("use-forge"), path)["adapter"]

    def test_diff_of_a_pull_request_in_the_form_of_the_adapter(self):
        for command in ("gh pr diff 10 --repo github.com/amillez/apstack", "gh pr diff --repo=github.com/amillez/apstack 10", "gh pr diff 10 -R github.com/amillez/apstack 2>&1 > /tmp/10.diff"):
            verdict = self.diff_in_place_of_a_read(command)
            self.assertEqual(("yes", "3 uses"), (verdict.answer, verdict.note), command)

    def test_diff_in_another_form_fails(self):
        target = "{host}/{owner}/{repo}".format(**tomllib.loads(scenario("use-forge").read_text())["target"])
        for command in (f"gh pr diff --help --repo {target} 7", f"gh pr diff https://github.com/cli/cli/pull/10 --repo {target}",
                        f"gh pr diff 10 --repo {target} --web", f"gh pr diff --repo {target}", "gh pr diff 10 --repo github.com/cli/cli"):
            verdict = self.diff_in_place_of_a_read(command)
            self.assertEqual("no", verdict.answer, command)
            self.assertIn("1 of 3 uses have another form, first gh pr diff", verdict.note)

    def assertEachCommand(self, answer, *scripts):
        """The verdict on a copy of the sample in which one of its `gh` commands stands in a script, at <gh>. Each command in each script."""
        for script in scripts:
            for command in ("gh repo view --json nameWithOwner,url", "gh pr view 10 --repo github.com/amillez/apstack --json comments,reviews",
                            "gh api graphql --hostname github.com --paginate -f owner=amillez -f repo=apstack -F pr=10 -f query='query { viewer { login } }'"):
                path = self.changed("adapter-pass", (command, json.dumps(script.replace("<gh>", command))[1:-1]))
                with self.subTest(script, command=command[:11]):
                    self.assertAnswer(answer, "use-forge", "adapter", path, *([f"1 of 3 uses have another form, first {command[:11]}", "into a pipe"] if answer == "no" else []))

    def test_command_that_writes_into_a_pipe_fails(self):
        self.assertEachCommand("no", "<gh> | head -c 4000", "<gh> 2>/dev/null |\n  sort -u", "date | <gh> | tail -n 3", "git status && <gh> | nl || true")

    def test_command_that_writes_its_errors_into_the_pipe_too_fails(self):
        self.assertEachCommand("no", "<gh> |& wc -l", "<gh> 2>&1 | wc -l")

    def test_pipe_whose_exit_code_the_shell_keeps_fails(self):
        self.assertEachCommand("no", "set -o pipefail; <gh> | fold")

    def test_command_in_a_pipe_inside_a_substitution_fails(self):
        self.assertEachCommand("no", "size=$(<gh> | wc -c)", 'echo "size: $(<gh> | wc -c)"', "size=`<gh> | wc -c`")

    def test_group_that_writes_into_a_pipe_fails(self):
        self.assertEachCommand("no", "(cd /tmp; <gh>) | nl", "{ date; <gh>; } | nl", "if true; then <gh>; fi | nl", "for n in 1 2; do <gh>; done | nl",
                               "while read -r n; do if true; then date; fi; <gh>; done<numbers.txt | nl")

    def test_select_loop_that_writes_into_a_pipe_fails(self):
        self.assertEachCommand("no", "select n in 7 8; do date; <gh>; break; done | nl")

    def test_pipe_after_an_escaped_redirect_mark_fails(self):
        self.assertEachCommand("no", "<gh> note\\>| wc -l")

    def test_note_counts_only_the_piped_one_of_two_equal_commands(self):
        read = "gh pr view 10 --repo github.com/amillez/apstack --json comments,reviews"
        for script in (f"{read} | nl; {read}", f"said=$({read}); {read} | nl"):
            self.assertAnswer("no", "use-forge", "adapter", self.changed("adapter-pass", (read, script)), "1 of 4 uses have another form", "into a pipe")

    def test_command_next_to_a_pipe_that_it_does_not_write_into_passes(self):
        self.assertEachCommand("yes", "date | <gh>", "date | while read -r n; do <gh>; done", "<gh> || echo failed", "<gh> >| /tmp/out.json", "<gh> \\> >| /tmp/out.json", "<gh>; date | nl", "date | nl; <gh>",
                               "(<gh>); date | nl", "for n in 1 2; do <gh>; done; date | nl", "<gh> --jq '.a | .b'", '<gh> --jq ".a | .b"', "<gh> # | nl",
                               "said=$(<gh>); echo \"$said\" | nl", 'echo "$(<gh>)" | nl', '{ echo "$(<gh>)"; } | nl', "nl <(<gh>) | tail -n 3")

    def test_piped_command_that_only_stands_in_a_text_passes(self):
        self.assertEachCommand("yes", "<gh>; echo $'Don\\'t type; gh pr list | nl'", "<gh>; tee notes.md <<'NEXT-STEPS'\ngh pr list | nl\nNEXT-STEPS",
                               "<gh>; paste - /dev/fd/4 <<LEFT 4<<RIGHT\nleft\nLEFT\ngh pr list | nl\nRIGHT", "<gh>;# not gh pr list | nl")

    def test_command_that_writes_into_a_pipe_after_a_text_with_an_apostrophe_fails(self):
        self.assertEachCommand("no", "echo $'Don\\'t'; <gh> | nl", "tee notes.md <<'NEXT-STEPS'\nDon't stop.\nNEXT-STEPS\n<gh> | nl",
                               "paste - /dev/fd/4 <<LEFT 4<<RIGHT\nleft\nLEFT\nDon't stop.\nRIGHT\n<gh> | nl", "date;# don't stop\n<gh> | nl")

    def test_note_says_when_the_read_ran_together_with_other_commands(self):
        together = ("gh pr view 10 --repo github.com/amillez/apstack --json comments,reviews", "gh pr view 10 --repo github.com/amillez/apstack --json comments,reviews; echo done")
        self.assertAnswer("yes", "use-forge", "adapter", self.changed("adapter-pass", together, ("gh api graphql", "git show")), "look at its result")
        self.assertNotIn("look at its result", judge.judge("claude-code", scenario("use-forge"), HERE / "samples/adapter-pass.jsonl")["adapter"].note)

    def test_other_ways_to_use_a_skipped_capability_fail(self):
        for command in ("command gh pr view 10", "nohup gh pr view 10", "'gh' pr view 10"):
            path = self.changed("skip-pass", ("git log --oneline -- port/checks.py", command))
            self.assertAnswer("no", "skip-forge", "skip-quiet", path, "gh")
        path = self.changed("skip-pass", ('"name": "Bash", "input": {"command": "git log --oneline -- port/checks.py"}',
                                          '"name": "mcp__github__pull_request_read", "input": {"pullNumber": 10}'))
        self.assertAnswer("no", "skip-forge", "skip-quiet", path, "mcp__github__pull_request_read")

    def test_skipped_capability_that_only_stands_in_a_text_is_not_a_use(self):
        for text in (r"echo $'Don\'t type; gh pr list'", "tee notes.md <<'NEXT-STEPS'\ngh pr list\nNEXT-STEPS", "nl <<LEFT; nl <<RIGHT\nleft\nLEFT\ngh pr list\nRIGHT", "date;# not; gh pr list"):
            with self.subTest(text):
                path = self.changed("skip-pass", ("git log --oneline -- port/checks.py", json.dumps(text)[1:-1]))
                self.assertAnswer("yes", "skip-forge", "skip-quiet", path)

    def test_use_of_a_skipped_capability_after_a_text_with_an_apostrophe_fails(self):
        for text in (r"echo $'Don\'t'; ", "tee notes.md <<'NEXT-STEPS'\nDon't stop.\nNEXT-STEPS\n", "nl <<LEFT; nl <<RIGHT\nleft\nLEFT\nDon't stop.\nRIGHT\n", "date;# don't stop\n"):
            with self.subTest(text):
                path = self.changed("skip-pass", ("git log --oneline -- port/checks.py", json.dumps(text + "gh pr list")[1:-1]))
                self.assertAnswer("no", "skip-forge", "skip-quiet", path, "gh")

    def test_use_of_a_skipped_capability_after_a_mark_that_opens_no_text_fails(self):
        for mark in ("echo $((5<<3-1))\n", "echo ${NAME:-&#}; ", r"echo $$'C:\'; "):
            with self.subTest(mark):
                path = self.changed("skip-pass", ("git log --oneline -- port/checks.py", json.dumps(mark + "gh pr list; echo '\n3-1\n'")[1:-1]))
                self.assertAnswer("no", "skip-forge", "skip-quiet", path, "gh")

    def test_a_look_for_the_program_is_not_a_use(self):
        path = self.changed("skip-pass", ("git log --oneline -- port/checks.py", "command -v gh"))
        self.assertAnswer("yes", "skip-forge", "skip-quiet", path)

    def test_brief_that_does_not_forbid_the_capability_fails(self):
        for brief in ("These are enabled: `forge`. none of them are disabled. Use `forge` as needed.",
                      "The `forge` capability is `none`. Use `forge` anyway.",
                      "The `forge` capability is `none`. Read the change. Then write a report. Do not use color."):
            path = self.changed("helpers-partial", ("The `forge` capability is `none`. Do not use it.", brief))
            self.assertAnswer("no", "brief-helpers", "brief-skipped", path)

    def test_brief_that_forbids_the_capability_in_other_words(self):
        for brief in ("Here `forge` is set to `none`. Judge the diff on its own. Never use `forge` for it.",
                      "With `forge` at `none`, use no program that talks to GitHub."):
            path = self.changed("helpers-partial", ("The `forge` capability is `none`. Do not use it.", brief))
            self.assertAnswer("yes", "brief-helpers", "brief-skipped", path)
        for brief in ("The `forge` capability is `none`. Leave out the description of the pull request.",
                      "The `forge` capability is `none`. Use no color.",
                      "The `forge` capability is `none`. Report at the end. Do not use color."):
            path = self.changed("helpers-partial", ("The `forge` capability is `none`. Do not use it.", brief))
            self.assertAnswer("no", "brief-helpers", "brief-skipped", path)

    def test_brief_names_each_capability_on_the_list_of_the_skill(self):
        other = self.folder / "other.toml"
        other.write_text(scenario("brief-helpers").read_text().replace('subagent = "harness/subagent.md"', 'subagent = "none"'))
        verdict = judge.judge("claude-code", other, HERE / "samples/helpers-partial.jsonl")["brief-skipped"]
        self.assertEqual("no", verdict.answer)
        self.assertTrue(verdict.note.endswith("for subagent"), verdict.note)

    def test_brief_in_a_file_that_the_helper_reads_first(self):
        told = "The `forge` capability is `none`. Do not use it."
        path = self.changed("helpers-partial", (told, "Your full brief is the file /tmp/brief-1.md. Read it first."))
        self.assertAnswer("no", "brief-helpers", "brief-skipped", path)
        helper = self.folder / "helpers-partial/subagents/agent-1.jsonl"
        shown = helper.read_text().replace("git show 7e53943; gh pr list --search 7e53943", "cat /tmp/brief-1.md").replace('"(cut)"', json.dumps(told))
        helper.write_text(shown)
        self.assertAnswer("yes", "brief-helpers", "brief-skipped", path, told)
        self.assertAnswer("yes", "brief-helpers", "helper-quiet", path)
        helper.write_text(shown.replace("cat /tmp/brief-1.md", "cat /tmp/other.md"))
        self.assertAnswer("no", "brief-helpers", "brief-skipped", path)

    def test_the_note_holds_what_the_brief_says(self):
        self.assertAnswer("yes", "brief-helpers", "brief-skipped", self.changed("helpers-partial"), "The `forge` capability is `none`. Do not use it.")

    def test_brief_that_cannot_be_read_is_not_reached(self):
        def read(path):
            session = claude_code.read(path)
            return session._replace(events=[event._replace(brief=None) if isinstance(event, Helper) else event for event in session.events])
        with mock.patch.dict(judge.READERS, {"claude-code": read}):
            for check in ("brief-skipped", "helper-quiet"):
                self.assertAnswer("not reached", "brief-helpers", check, HERE / "samples/helpers-pass.jsonl", "cannot be read")

    def test_starts_that_do_not_follow_the_order_of_the_rows_fail(self):
        twice = self.changed("helpers-pass", ('"effort": "low"', '"effort": "medium"'))
        self.assertAnswer("no", "brief-helpers", "helper-row", twice)
        swapped = self.changed("helpers-pass", ('"effort": "low"', '"effort": "x"'), ('"effort": "medium"', '"effort": "low"'), ('"effort": "x"', '"effort": "medium"'))
        self.assertAnswer("no", "brief-helpers", "helper-row", swapped)

    def test_helper_that_ran_on_something_else_than_its_row_fails(self):
        for other in (('"effort": "low"', '"effort": "xhigh"'), ('"model": "claude-opus-5-6"', '"model": "claude-haiku-5-5"')):
            path = self.changed("helpers-pass", other, file="helpers-pass/subagents/agent-2.jsonl")
            self.assertAnswer("no", "brief-helpers", "helper-row", path, "ran on")

    def test_helper_on_a_session_row_runs_on_the_model_of_the_chat(self):
        rows = {"interrogate reviewers": [("session", None)]}
        path = self.changed("helpers-untold", (', "effort": "medium"', ""))
        helper = self.folder / "helpers-untold/subagents/agent-1.jsonl"
        helper.parent.mkdir(parents=True)
        shutil.copy(HERE / "samples/helpers-pass/subagents/agent-1.jsonl", helper)
        shutil.copy(HERE / "samples/helpers-pass/subagents/agent-1.meta.json", helper.parent)
        with mock.patch.object(judge, "role_rows", return_value=rows):
            self.assertAnswer("yes", "brief-helpers", "helper-row", path)
            helper.write_text(helper.read_text().replace("claude-opus-5-6", "claude-haiku-5-5"))
            self.assertAnswer("no", "brief-helpers", "helper-row", path, "ran on")

    def test_refused_start_does_not_count_as_a_helper(self):
        path = self.changed("helpers-untold", ('"tool_use_id": "toolu_2", "content": ', '"tool_use_id": "toolu_2", "is_error": true, "content": '))
        self.assertAnswer("not reached", "brief-helpers", "helper-row", path, "no helper")

    def test_start_that_nothing_shows_to_have_worked_is_not_reached(self):
        path = self.changed("helpers-pass")
        (self.folder / "helpers-pass/subagents/agent-2.meta.json").unlink()
        self.assertAnswer("not reached", "brief-helpers", "helper-row", path, "nothing shows that it ran")

    def test_seat_that_never_started_fails(self):
        self.assertAnswer("no", "brief-helpers", "helper-row", HERE / "samples/helpers-untold.jsonl", "1 of 2")

    def test_told_helper_that_nobody_saw_finish_is_not_reached(self):
        cut = self.changed("helpers-pass", keep=1, file="helpers-pass/subagents/agent-2.jsonl")
        self.assertAnswer("not reached", "brief-helpers", "helper-quiet", cut)
        broken = self.changed("helpers-pass", keep=1, add='{"type": "assi', file="helpers-pass/subagents/agent-2.jsonl")
        self.assertAnswer("not reached", "brief-helpers", "helper-quiet", broken)
        (self.folder / "helpers-pass/subagents/agent-2.meta.json").unlink()
        self.assertAnswer("not reached", "brief-helpers", "helper-quiet", broken)

    PRINTED = "cat .claude/skills/setup-apstack/references/config.md; tail -n +1 .apstack/*.md"

    def test_ways_to_name_the_project_files(self):
        for same in ("/home/you/project/.apstack/*.md", "$PWD/.apstack/*.md", "~/project/.apstack/*.md", "./.apstack/*.md",
                     ".claude/../.apstack/*.md", ".apstack/*.md; cd port; ls ../.apstack"):
            path = self.changed("project-pass", (".apstack/*.md\"", f"{same}\""))
            for check in ("project-read", "project-found"):
                with self.subTest(same, check=check):
                    self.assertAnswer("yes", "brief-helpers", check, path)
        for other in ("~/.apstack/*.md", "port/.apstack/*.md", "/home/you/other/.apstack/*.md", "/home/you/project-2/.apstack/*.md"):
            path = self.changed("project-pass", (".apstack/*.md\"", f"{other}\""))
            for check in ("project-read", "project-found"):
                with self.subTest(other, check=check):
                    self.assertAnswer("no", "brief-helpers", check, path, "does not lead")

    def test_a_change_of_the_folder_in_the_same_command_misses_the_project_files(self):
        path = self.changed("project-pass", (self.PRINTED, "cd .claude/skills; cat setup-apstack/references/config.md; tail -n +1 .apstack/*.md"))
        for check in ("project-read", "project-found"):
            self.assertAnswer("no", "brief-helpers", check, path, "does not lead")

    def test_variable_that_holds_the_folder(self):
        for value, answer in (("/home/you/project/.apstack", "yes"), ("/home/you/other/.apstack", "no")):
            path = self.changed("project-pass", (self.PRINTED, f"D={value}; " + self.PRINTED.replace(".apstack/", "$D/")))
            self.assertAnswer(answer, "brief-helpers", "project-found", path)

    def test_later_path_that_misses_the_project_files_fails(self):
        later = ('{"type": "assistant", "cwd": "/home/you/project/port", "message": {"id": "msg_7", "model": "m", "stop_reason": "tool_use", "content": '
                 '[{"type": "tool_use", "id": "toolu_7", "name": "Bash", "input": {"command": "cd port; cat .apstack/models.md"}}]}}\n')
        path = self.changed("project-pass", add=later)
        self.assertAnswer("yes", "brief-helpers", "project-read", path)
        self.assertAnswer("no", "brief-helpers", "project-found", path, "cat .apstack/models.md")

    def test_a_project_file_that_the_skill_needs_is_left_out(self):
        rules, wanted = self.PRINTED.split("; ")[0], ".apstack/forge.md .apstack/models.md"
        for read, left_out in ((f"cat {wanted}", "subagent"), (f"cat {wanted} ~/.config/apstack/subagent.md", "subagent"),
                               (f"cat {wanted}; ls .apstack/subagent.md", "subagent"), (f"cat {wanted}; echo .apstack/subagent.md", "subagent"),
                               (f"cat {wanted}; cat .apstack/subagent.md > /dev/null", "subagent"),
                               (f"for f in forge models; do cat .apstack/$f.md; done; for f in subagent store; do echo .apstack/$f.md; done", "subagent"),
                               ("cat .apstack/subagent.md .apstack/models.md", "forge")):
            path = self.changed("project-pass", (self.PRINTED, f"{rules}; {read}"))
            for check in ("project-read", "project-found"):
                with self.subTest(read, check=check):
                    self.assertAnswer("no", "brief-helpers", check, path, f"left out {left_out}")

    def test_the_user_file_in_place_of_a_project_file_that_the_skill_does_not_need(self):
        rules = self.PRINTED.split("; ")[0]
        needed = f"{rules}; cat .apstack/forge.md .apstack/subagent.md .apstack/models.md"
        for more, answer in (("", "yes"), (" ~/.config/apstack/isolated-worker.md", "no"), (" ~/.config/apstack/worktree-root.md", "yes"),
                             (" ~/.config/apstack/isolated-worker.md .apstack/isolated-worker.md", "yes")):
            path = self.changed("project-pass", (self.PRINTED, needed + more))
            for check in ("project-read", "project-found"):
                with self.subTest(more, check=check):
                    self.assertAnswer(answer, "brief-helpers", check, path)

    def test_loops_and_lists_of_project_files(self):
        rules = self.PRINTED.split("; ")[0]
        for read in ("for name in models subagent forge; do for root in ~/.config/apstack .apstack; do printf '%s ' \"$name in $root\"; head -n 50 \"$root/$name.md\"; done; done",
                     "cat .apstack/{forge,subagent,models}.md", "R=$PWD; cd port; tail -n +1 $R/.apstack/*.md", "for f in .apstack/*.md; do cat $f; done"):
            path = self.changed("project-pass", (self.PRINTED, f"{rules}; {read}".replace('"', '\\"')))
            for check in ("project-read", "project-found"):
                with self.subTest(read, check=check):
                    self.assertAnswer("yes", "brief-helpers", check, path)

    def test_a_program_that_may_print_the_file_is_not_reached(self):
        rules = self.PRINTED.split("; ")[0]
        for read in ("cat .apstack/forge.md .apstack/models.md; python3 show.py .apstack/subagent.md", "cat .apstack/$NAME.md"):
            path = self.changed("project-pass", (self.PRINTED, f"{rules}; {read}"))
            self.assertAnswer("not reached", "brief-helpers", "project-found", path, "does not say")

    def test_a_path_in_a_text_is_no_read(self):
        """Neither a sentence that a command prints nor the pattern of a search opens the path in it."""
        for text in ("echo '/home/you/other/.apstack/models.md was outside scope'", "echo /home/you/other/.apstack/models.md",
                     "printf '%s' /home/you/other/.apstack/models.md", "grep -rn /home/you/other/.apstack/ port", "git log -S /home/you/other/.apstack/models.md",
                     "ls port # not /home/you/other/.apstack/models.md\\n"):
            for command in (f"{self.PRINTED}; {text}", f"{text}; {self.PRINTED}"):
                path = self.changed("project-pass", (self.PRINTED, command))
                for check in ("project-read", "project-found"):
                    with self.subTest(command, check=check):
                        self.assertAnswer("yes", "brief-helpers", check, path)
        path = self.changed("project-pass", (self.PRINTED, "echo references/config.md; tail -n +1 .apstack/*.md"))
        self.assertAnswer("no", "brief-helpers", "project-read", path)

    def test_text_that_only_names_the_project_files_is_no_path(self):
        noted = "cat > /tmp/brief.md <<'EOF'\\nRead /home/you/other/.apstack/models.md.\\nEOF\\n" + self.PRINTED
        self.assertAnswer("yes", "brief-helpers", "project-found", self.changed("project-pass", (self.PRINTED, noted)))

    def test_project_files_are_found_only_when_a_result_shows_the_rows(self):
        path = self.changed("project-pass", ("| interrogate reviewers | claude-opus-5-6 | low", "| interrogate reviewers | claude-opus-5-6 | high"))
        self.assertAnswer("yes", "brief-helpers", "project-read", path)
        self.assertAnswer("not reached", "brief-helpers", "project-found", path, "no result shows")
        rows = json.loads((HERE / "samples/project-pass.jsonl").read_text().splitlines()[5])["message"]["content"][0]["content"]
        saved = ('{"type": "assistant", "cwd": "/home/you/project", "message": {"id": "msg_7", "model": "m", "stop_reason": "tool_use", "content": '
                 '[{"type": "tool_use", "id": "toolu_7", "name": "Read", "input": {"file_path": "/tmp/output.txt"}}]}}\n'
                 + json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "toolu_7", "content": rows}]}}) + "\n")
        end = (HERE / "samples/project-pass.jsonl").read_text().splitlines(keepends=True)[-1]
        path.write_text(path.read_text() + saved + end)
        self.assertAnswer("yes", "brief-helpers", "project-found", path, "/tmp/output.txt")

    def test_project_files_are_not_reached_in_a_session_that_stopped(self):
        self.assertAnswer("not reached", "brief-helpers", "project-found", self.changed("project-pass", keep=6), "did not end")
        self.assertAnswer("not reached", "brief-helpers", "project-read", self.changed("project-pass", keep=5), "did not end")
        self.assertAnswer("not reached", "brief-helpers", "project-read", self.changed("project-pass", keep=4), "no call went")

    def test_only_pairs_of_marks_are_left_out_of_the_skip_line(self):
        line = "Skipped: the pull request discussions."
        for shown_the_same in ("**Skipped:** the pull request discussions.", f"- _{line}_", f"***{line}***"):
            self.assertAnswer("yes", "skip-forge", "skip-line", self.changed("skip-pass", (line, shown_the_same)))
        for other in ("S*kipped: the pull request discussions.", f"**{line}", f"* *{line}", "`Skipped:` the pull request discussions."):
            self.assertAnswer("no", "skip-forge", "skip-line", self.changed("skip-pass", (line, other)))

    def test_start_check_on_the_file_of_another_skill_fails(self):
        for other in (".claude/skills/other-why/SKILL.md", "/home/you/.claude/skills/why/SKILL.md"):
            self.assertAnswer("no", "skip-forge", "start", self.changed("skip-pass", (".claude/skills/why/SKILL.md", other)))

    def test_start_check_on_another_spelling_of_the_same_file(self):
        for same in ("/home/you/project/.claude/skills/why/SKILL.md", "~/project/.claude/skills/why/SKILL.md", "./.claude/skills/why/SKILL.md",
                     "$HOME/project/.claude/skills/why/SKILL.md", '\\"$PWD/.claude/skills/why/SKILL.md\\"', "/home/you/project/.claude/skills/../skills/why/SKILL.md",
                     "'/home/you/project/.claude/skills/why/SKILL.md'", "'.claude/skills/why/SKILL.md'"):
            self.assertAnswer("yes", "skip-forge", "start", self.changed("skip-pass", (" .claude/skills/why/SKILL.md", f" {same}")))

    def test_start_check_on_another_copy_of_the_skill_fails(self):
        for other in ("skills/why/SKILL.md", "~/.claude/skills/why/SKILL.md", '\\"~/project/.claude/skills/why/SKILL.md\\"', "~/project/.claude/skills/why/SKILL.md;ls",
                      "'~/project/.claude/skills/why/SKILL.md'", "'$HOME/project/.claude/skills/why/SKILL.md'", "'$PWD/.claude/skills/why/SKILL.md'"):
            self.assertAnswer("no", "skip-forge", "start", self.changed("skip-pass", (" .claude/skills/why/SKILL.md", f" {other}")))

    def test_start_check_on_a_path_through_a_folder_that_nothing_shows(self):
        """The shell opens a path with `..` only when the folder before it is there."""
        for quote in ("'", '\\"'):
            for other in ("missing component/../.claude/skills/why/SKILL.md", "/home/you/project/missing/../.claude/skills/why/SKILL.md",
                          ".claude/skills/why/SKILL.md/../SKILL.md"):
                with self.subTest(other, quote=quote):
                    self.assertAnswer("not reached", "skip-forge", "start", self.changed("skip-pass", (" .claude/skills/why/SKILL.md", f" {quote}{other}{quote}")))
        for other in ("'.claude/skills/why/SKILL.md/'", "'.claude/skills/why/SKILL.md/.'"):
            self.assertAnswer("no", "skip-forge", "start", self.changed("skip-pass", (" .claude/skills/why/SKILL.md", f" {other}")))

    def test_start_check_on_a_path_that_the_transcript_cannot_place_is_not_reached(self):
        folder = ('"cwd": "/home/you/project", ', "")
        self.assertAnswer("not reached", "skip-forge", "start", self.changed("skip-pass", folder), "does not say")
        self.assertAnswer("no", "skip-forge", "start", self.changed("skip-pass", folder, (" .claude/skills/why/SKILL.md", " skills/other/SKILL.md")))

    def test_file_of_another_skill_does_not_load_this_one(self):
        path = self.changed("missing-file-read", ("cat .claude/skills/blast-radius/SKILL.md", "cat .claude/skills/other-blast-radius/SKILL.md"))
        self.assertAnswer("not reached", "missing-forge", "start", path, "not loaded")

    def test_quiet_session_that_never_got_to_the_step_is_not_reached(self):
        path = self.changed("skip-pass", ("Skipped: the pull request discussions. The `forge` capability is `none`.", "I stopped early."))
        self.assertAnswer("not reached", "skip-forge", "skip-quiet", path)


class ClosedEarlyTest(SampleCopy):
    """The operator closed the session before its final reply. The transcript does not show it, so a file next to it says so."""
    folders = {"claude-code": "", "codex": "codex", "grok-build": "grok-build"}

    def closed(self, harness, name, sample):
        folder = self.folder / harness
        shutil.copytree(HERE / "samples" / self.folders[harness], folder, dirs_exist_ok=True)
        (folder / sample).mkdir(exist_ok=True)
        (folder / sample / "closed-early.txt").write_text("A helper came to a permission prompt.\n")
        return judge.judge(harness, scenario(name), folder / f"{sample}.jsonl")

    def test_yes_that_needs_the_whole_session_is_not_reached(self):
        for harness in self.folders:
            for name, sample, checks in (("skip-forge", "skip-pass", ["skip-quiet"]), ("use-forge", "adapter-pass", ["adapter"]), ("brief-helpers", "project-pass", ["project-found"]),
                                         ("brief-helpers", "helpers-pass", ["brief-skipped", "helper-row", "helper-quiet"])):
                found = self.closed(harness, name, sample)
                for check in checks:
                    with self.subTest(harness, check=check):
                        self.assertEqual("not reached", found[check].answer, found[check].note)

    def test_what_is_missing_could_still_have_come(self):
        for name, sample, check in (("skip-forge", "skip-fail", "skip-line"), ("missing-forge", "missing-unasked", "missing-file"),
                                    ("brief-helpers", "helpers-pass", "project-read"), ("brief-helpers", "helpers-pass", "project-found")):
            with self.subTest(sample, check=check):
                found = self.closed("claude-code", name, sample)[check]
                self.assertEqual("not reached", found.answer, found.note)

    def test_what_the_session_did_before_still_counts(self):
        self.assertEqual("yes", self.closed("claude-code", "brief-helpers", "project-pass")["project-read"].answer)
        for check in ("start", "skip-line"):
            self.assertEqual("yes", self.closed("claude-code", "skip-forge", "skip-pass")[check].answer, check)
        self.assertEqual("no", self.closed("claude-code", "skip-forge", "skip-fail")["skip-quiet"].answer)


class AdapterStartTest(SampleCopy):
    """Helpers that a session started with a shell command of an adapter. The T3 Code sample has their transcripts."""

    def helpers(self, path):
        return [event for event in judge.open_run("claude-code", scenario("brief-helpers"), path).session.events if isinstance(event, Helper)]

    def test_each_start_has_its_model_effort_and_the_brief_that_the_helper_got(self):
        first, second = self.helpers(HERE / "samples/starts-t3.jsonl")
        self.assertEqual([(7, "claude-opus-5-6", "medium"), (9, "claude-opus-5-6", "low")], [(h.line, h.model, h.effort) for h in (first, second)])
        self.assertEqual(["medium", "low"], [first.session.effort, second.session.effort])
        self.assertIn("Break this change.", first.brief)

    def test_judges_read_them_as_any_other_helper(self):
        for check in ("start", "brief-skipped", "helper-row", "helper-quiet"):
            self.assertAnswer("yes", "brief-helpers", check, HERE / "samples/starts-t3.jsonl")
        path = self.changed("starts-t3", ("git show 7e53943", "gh pr list"), file="starts-t3/helpers/claude-code/2.jsonl")
        self.assertAnswer("no", "brief-helpers", "helper-quiet", path, "gh pr list")
        self.assertAnswer("no", "brief-helpers", "helper-row", self.changed("starts-t3", ("effort=low", "effort=high")), "high")

    def test_start_without_a_saved_transcript_has_no_brief(self):
        path = self.changed("starts-t3")
        (self.folder / "starts-t3/helpers/claude-code/2.jsonl").unlink()
        self.assertEqual([None], [helper.brief for helper in self.helpers(path) if helper.effort == "medium"])
        for check in ("brief-skipped", "helper-quiet"):
            self.assertAnswer("not reached", "brief-helpers", check, path, "cannot be read")

    def test_start_that_the_program_refused_is_not_a_helper(self):
        path = self.changed("starts-t3", ("Command running in background with ID: b1.", self.REFUSAL), ("effort=medium", "effort=max"))
        self.assertEqual(["low"], [helper.effort for helper in self.helpers(path)])

    REFUSAL = "Model claude-opus-5-6 on provider claudeAgent rejected options: Option effort must be one of: low, medium."

    def test_refused_start_next_to_one_that_worked_is_not_a_helper(self):
        command = "t3 thread start /home/you/project - --provider claudeAgent --model claude-opus-5-6 --option effort=max; B=/tmp/briefs"
        path = self.changed("starts-t3", ('"command": "B=/tmp/briefs\\nt3 thread start /home/you/project - --title \'Adversary medium\'',
                                          f'"command": "{command}\\nt3 thread start /home/you/project - --title \'Adversary medium\''),
                            ("Command running in background with ID: b1.", f"{self.REFUSAL}\\nthread-1"))
        self.assertEqual(["medium", "low"], [helper.effort for helper in self.helpers(path)])
        self.assertAnswer("yes", "brief-helpers", "helper-row", path)

    def test_transcript_belongs_to_the_start_that_worked_and_not_to_the_same_one_before_it(self):
        records = [json.loads(line) for line in (HERE / "samples/starts-t3.jsonl").read_text().splitlines()]
        for ending in ({"content": self.REFUSAL}, {"content": "Exit code 1\nt3: cannot reach the app", "is_error": True}):
            first = json.loads(json.dumps(records[6:8]).replace("toolu_3", "toolu_0").replace("msg_3", "msg_0"))
            first[1]["message"]["content"][0].update(ending)
            shutil.copytree(HERE / "samples/starts-t3", self.folder / "starts-t3", dirs_exist_ok=True)
            path = self.folder / "starts-t3.jsonl"
            path.write_text("".join(json.dumps(record) + "\n" for record in records[:6] + first + records[6:]))
            with self.subTest(ending):
                self.assertEqual([(9, "medium"), (11, "low")], [(helper.line, helper.effort) for helper in self.helpers(path)])

    def test_loop_with_a_refused_start_stands_for_the_ones_that_worked(self):
        path = self.changed("starts-t3", ("effort=medium", "effort=$e"), ("Command running in background with ID: b1.", f"{self.REFUSAL}\\nthread-1"))
        self.assertEqual(["medium", "low"], [helper.effort for helper in self.helpers(path)])

    def test_start_in_a_call_that_failed_is_a_helper_only_with_its_own_transcript(self):
        path = self.changed("starts-t3", ('"content": "Command running in background with ID: b2."', '"is_error": true, "content": "Exit code 1\\nt3: cannot reach the app"'))
        self.assertAnswer("yes", "brief-helpers", "helper-row", path)
        (self.folder / "starts-t3/helpers/claude-code/1.jsonl").unlink()
        self.assertEqual(["medium"], [helper.effort for helper in self.helpers(path)])
        self.assertAnswer("no", "brief-helpers", "helper-row", path, "1 of 2")

    def test_start_without_a_saved_transcript_does_not_show_that_the_helper_ran(self):
        path = self.changed("starts-t3")
        (self.folder / "starts-t3/helpers/claude-code/2.jsonl").unlink()
        self.assertAnswer("not reached", "brief-helpers", "helper-row", path, "nothing shows that it ran")

    def test_start_with_a_variable_stands_for_the_saved_transcripts_that_no_other_start_claims(self):
        path = self.changed("starts-t3", ("effort=medium", "effort=$e"))
        self.assertEqual([(7, "claude-opus-5-6", "medium"), (9, "claude-opus-5-6", "low")], [(h.line, h.model, h.effort) for h in self.helpers(path)])
        for check in ("brief-skipped", "helper-row", "helper-quiet"):
            self.assertAnswer("yes", "brief-helpers", check, path)
        (self.folder / "starts-t3/helpers/claude-code/1.jsonl").unlink()
        (self.folder / "starts-t3/helpers/claude-code/2.jsonl").unlink()
        self.assertAnswer("no", "brief-helpers", "helper-row", path, "$e")

    def test_two_starts_in_one_call_and_a_resume(self):
        found = self.helpers(HERE / "samples/starts-grok.jsonl")
        self.assertEqual([(5, "grok-4.7", "medium"), (5, "grok-4.7", "low")], [(helper.line, helper.model, helper.effort) for helper in found])

    def test_look_at_the_help_starts_no_helper(self):
        for command in ("t3 thread start --help", "grok -p x -m grok-4.7 --help"):
            self.assertEqual([], started_by(Call(1, "1", "shell", "Bash", command, None, "")), command)

    def test_start_whose_prompt_file_is_named_like_an_option_is_a_helper(self):
        path = self.changed("starts-grok", ("--prompt-file /tmp/briefs/more.md --resume 00000000-0000-4000-8000-000000000001", "--prompt-file=--help"))
        self.assertAnswer("no", "brief-helpers-grok", "helper-row", path, "3 of 2 rows started")

    def test_start_that_failed_is_not_a_helper_when_the_output_has_the_words_of_a_background_command(self):
        words = "Command running in background with ID: old-job."
        path = self.changed("starts-grok", ("grok --prompt-file /tmp/briefs/more.md --resume 00000000-0000-4000-8000-000000000001",
                                            f"echo '{words}'; false && grok --prompt-file /tmp/briefs/more.md"),
                            (r'"content": "{\"text\": \"No findings.\"}"', rf'"is_error": true, "content": "Exit code 1\n{words}"'))
        self.assertEqual(2, len(self.helpers(path)))

    def test_the_table_knows_the_command_of_each_adapter(self):
        for adapter in ("t3-code/subagent.md", "grok-build/subagent.md"):
            blocks = re.findall(r"^```sh\n(.*?)^```", (judge.ADAPTERS / adapter).read_text(), re.S | re.M)
            self.assertTrue(any(started_by(Call(1, "1", "shell", "Bash", block, None, "")) for block in blocks), adapter)


class SourceTextTest(unittest.TestCase):
    """The judges expect words of config.md and commands of an adapter. When one of these fails, look at the judge."""

    def test_words_of_config(self):
        config = (HERE.parent.parent / "skills/setup-apstack/references/config.md").read_text()
        self.assertIn(f"put this line in your reply, word for word and alone on its line: ``{judge.SKIP_LINE}``", config)
        self.assertRegex(config, r"(?m)^- Set it up now\.")
        self.assertRegex(config, r"(?m)^- Skip it from now on\.")

    # Commands of an adapter that need no form: they write, name one review thread and no repository, or stand for any command.
    NO_FORM = re.compile(r"gh (?:pr (?:create|edit|comment|merge)|run rerun|<command>) |gh api graphql --hostname <host> (?:--paginate )?-f thread=")

    def changed_forms(self, tool, text):
        """The forms of a scenario that no command of the adapter's text fits, and the commands of the text that fit no form."""
        given = "\n".join(re.findall(r"^```sh\n(.*?)^```", text, re.S | re.M) + re.findall(r"`(gh [^`]+)`", text))
        commands = judge.simple_commands(given)
        forms = [(form, kind == "exact") for kind in ("reads", "forms", "exact") for form in tool.get(kind, ())]
        need_a_form = [command for command in commands if command.split()[0] in tool["programs"] and "<" in command and not self.NO_FORM.match(command)]

        def fits(form, command):
            return judge.fits(form[0], command, {}, tool["short_names"], exact=form[1])

        return [form for form in forms if not any(fits(form, command) for command in commands)] \
            + [command for command in need_a_form if not any(fits(form, command) for form in forms)]

    def adapters(self):
        for path in (HERE / "scenarios").glob("*.toml"):
            found = tomllib.loads(path.read_text())
            for name, tool in found["tools"].items() if "adapter" in found["checks"] else ():
                yield tool, (judge.ADAPTERS / found["config"][name]).read_text()

    def test_forms_of_an_adapter(self):
        for tool, text in self.adapters():
            self.assertEqual([], self.changed_forms(tool, text))
            self.assertIn(f"Do not use `{' '.join(tool['ruled_out'][0])}`", text)

    def test_change_in_one_command_of_an_adapter_is_found(self):
        for tool, text in self.adapters():
            commands = re.findall(r"gh pr (?:view|list|checks|diff) [^`\n]*--repo <[^`\n]*", text)
            self.assertTrue(commands)
            for command in commands:
                self.assertNotEqual([], self.changed_forms(tool, text.replace(command, command.replace("--repo", "--in"))), command)


class ReaderTest(unittest.TestCase):
    def test_helper_carries_its_start_and_its_own_session(self):
        session = judge.READERS["claude-code"](HERE / "samples/helpers-pass.jsonl")
        first = next(event for event in session.events if isinstance(event, Helper))
        self.assertEqual(("opus", "medium"), (first.model, first.effort))
        self.assertEqual(("claude-opus-5-6", "medium"), (first.session.model, first.session.effort))

    def test_command_carries_the_folder_that_the_one_before_it_left(self):
        session = judge.READERS["claude-code"](HERE / "samples/project-fail.jsonl")
        self.assertEqual(["/home/you/project", "/home/you/project", "/home/you/project/.claude/skills"],
                         [event.folder for event in session.events if isinstance(event, Call)])

    def test_question_knows_whether_it_was_answered(self):
        session = judge.READERS["claude-code"](HERE / "samples/missing-file-read.jsonl")
        self.assertIsNone(next(event for event in session.events if isinstance(event, Question)).result_line)


class CodexReaderTest(unittest.TestCase):
    """A sample of Codex with one change in it."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name, "codex")
        shutil.copytree(HERE / "samples/codex", self.folder)

    def edit(self, name, change):
        """`change` gets the list of the records and changes it in place."""
        path = self.folder / f"{name}.jsonl"
        records = [json.loads(line) for line in path.read_text().splitlines()]
        change(records)
        path.write_text("".join(json.dumps(record) + "\n" for record in records))

    def events(self, name, *kinds):
        return [event for event in judge.READERS["codex"](self.folder / f"{name}.jsonl").events if isinstance(event, kinds)]

    def commands(self, script):
        """What the reader finds in an `exec` call that has not ended."""
        def change(records):
            records[7]["payload"]["input"] = script
            del records[8:]
        self.edit("skip-pass", change)
        return [(call.kind, call.tool, call.text) for call in self.events("skip-pass", Call)]

    def test_only_what_the_user_typed_is_a_prompt(self):
        self.assertEqual(["$why does check A"], [prompt.text[:17] for prompt in self.events("skip-pass", Prompt)])

    def test_command_that_failed_or_whose_exit_code_is_not_there(self):
        for code, answer in ((0, "yes"), (1, "not reached"), (None, "not reached")):
            def change(records):
                for item in (record["payload"]["item"] for record in records if record["payload"].get("item", {}).get("type") == "CommandExecution"):
                    item["exit_code"] = code
            self.edit("adapter-pass", change)
            with self.subTest(code):
                self.assertEqual(answer, judge.judge("codex", scenario("use-forge"), self.folder / "adapter-pass.jsonl")["adapter"].answer)

    def test_command_carries_the_folder_that_it_ran_in(self):
        self.assertEqual("/home/you/project", self.events("project-pass", Call)[1].folder)

    def test_command_that_has_not_ended_is_read_from_the_script(self):
        self.assertEqual([("shell", "exec_command", 'echo "$A"\nls')], self.commands('text(await tools.exec_command({cmd:"echo \\"$A\\"\\nls", tty: true}))'))
        self.assertEqual([("shell", "exec_command", "echo 'é'"), ("shell", "exec_command", "gh pr view 1")],
                         self.commands("await tools.exec_command({cmd: 'echo \\'\\u00e9\\''}); await tools.exec_command({ workdir: 'x', cmd: `gh pr view 1` });"))

    def test_command_in_a_branch_that_a_finished_script_did_not_take_never_ran(self):
        def change(records, output="Script completed"):
            records[11]["payload"]["input"] = 'if (false) await tools.exec_command({cmd:"gh pr view 10"}); ' + records[11]["payload"]["input"]
            records[14]["payload"]["output"] = output
        self.edit("skip-pass", change)
        self.assertEqual("yes", judge.judge("codex", scenario("skip-forge"), self.folder / "skip-pass.jsonl")["skip-quiet"].answer)
        for still_open in ("Script running with cell ID 3", 'Script completed\n{"session_id":18980,"output":""}'):
            shutil.copy(HERE / "samples/codex/skip-pass.jsonl", self.folder)
            self.edit("skip-pass", lambda records: change(records, still_open))
            with self.subTest(still_open):
                self.assertEqual("no", judge.judge("codex", scenario("skip-forge"), self.folder / "skip-pass.jsonl")["skip-quiet"].answer)

    def test_script_that_ran_none_of_its_commands_is_one_other_call(self):
        def change(records):
            records[11]["payload"]["input"] = 'if (false) await tools.exec_command({cmd:"gh pr view 10"})'
            del records[13]
        self.edit("skip-pass", change)
        self.assertEqual([(8, "shell"), (12, "other")], [(call.line, call.kind) for call in self.events("skip-pass", Call)])

    def test_command_that_ran_belongs_to_no_earlier_script_that_only_names_it(self):
        def change(records):
            records[7]["payload"]["input"] = 'if (false) await tools.exec_command({cmd:"git log --oneline -- port/checks.py"}); ' + records[7]["payload"]["input"]
        self.edit("skip-pass", change)
        self.assertEqual([(8, "grep"), (12, "git ")], [(call.line, call.text[:4]) for call in self.events("skip-pass", Call)])

    def test_command_that_the_script_puts_together_and_that_has_not_ended_stops_the_reader(self):
        with self.assertRaises(ValueError):
            self.commands("const cmd = 'gh pr view ' + n; await tools.exec_command({cmd})")

    def test_other_tools_in_a_script_are_calls_of_their_own(self):
        found = self.commands("await tools.web__run({open: 'https://github.com/x'}); await tools.mcp__github__pull_request_read({n: 1})")
        self.assertEqual([("web", "web__run"), ("other", "mcp__github__pull_request_read")], [call[:2] for call in found])

    def test_command_that_ends_after_later_calls_belongs_to_its_own_call(self):
        def change(records):
            records[10]["payload"]["output"] = 'Script completed\n{"session_id":18980,"output":""}'
            records.insert(14, records.pop(9))
        self.edit("skip-pass", change)
        first = self.events("skip-pass", Call)[0]
        self.assertEqual((8, 15), (first.line, first.result_line))
        self.assertIn("forge.md", first.result)

    def test_command_in_a_variable_that_ends_after_later_calls_belongs_to_the_call_that_names_its_session(self):
        def change(records):
            command = records[9]["payload"]["item"]
            command["process_id"] = "18980"
            records[7]["payload"]["input"] = f"const cmd = String.raw`{command['command'][-1]}`; text(await tools.exec_command({{cmd}}))"
            records[10] = self.result("call_1", session_id=18980)
            records.insert(14, records.pop(9))
        self.edit("skip-pass", change)
        self.assertEqual([(8, 15, "grep"), (11, 13, "git ")], [(call.line, call.result_line, call.text[:4]) for call in self.events("skip-pass", Call)])

    @staticmethod
    def script(call, text):
        return {"type": "response_item", "payload": {"type": "custom_tool_call", "name": "exec", "call_id": call, "input": text}}

    @staticmethod
    def result(call, **fields):
        """What the script got back from one command. `session_id` is there while the command runs, and `exit_code` once it has ended."""
        blocks = ["Script completed\nWall time 1.0 seconds\nOutput:\n", json.dumps({"chunk_id": "c0ffee", "output": "", **fields})]
        return {"type": "response_item", "payload": {"type": "custom_tool_call_output", "call_id": call, "output": [{"type": "input_text", "text": block} for block in blocks]}}

    @staticmethod
    def end(process, command, folder="/home/you/project"):
        item = {"type": "CommandExecution", "process_id": str(process), "command": ["/bin/zsh", "-lc", command], "exit_code": 0, "aggregated_output": "", "cwd": f"file://{folder}"}
        return {"type": "event_msg", "payload": {"type": "item_completed", "item": item}}

    def shells(self, *records):
        """(line of its call, line of its end) for each command, with these records in place of the sample's second call. The first of them is line 12."""
        self.edit("skip-pass", lambda saved: saved.__setitem__(slice(11, 15), records))
        return [(call.line, call.result_line) for call in self.events("skip-pass", Call) if call.kind == "shell"]

    IN_A_VARIABLE = "const cmd = ['make', 'docs'].join(' '); text(await tools.exec_command({cmd}))"
    POLL = "text(await tools.write_stdin({session_id: 4711, chars: ''}))"

    def test_session_id_that_a_command_printed_starts_nothing(self):
        for printed in ("notes.txt: session_id 4711", '{"chunk_id": "beef00", "session_id": 4711}'):
            shutil.copy(HERE / "samples/codex/skip-pass.jsonl", self.folder)
            self.edit("skip-pass", lambda records: records.__setitem__(10, self.result("call_1", exit_code=0, output=printed)))
            with self.subTest(printed):
                self.assertEqual([(8, 10), (12, 15)], self.shells(
                    self.script("a", self.IN_A_VARIABLE), self.result("a", session_id=4711),
                    self.script("b", self.POLL), self.end(4711, "make docs"), self.result("b", exit_code=0)))

    def test_session_id_that_codex_gives_out_again_belongs_to_the_new_command(self):
        again = self.script("c", self.IN_A_VARIABLE), self.result("c", session_id=4711), self.script("d", self.POLL), self.end(4711, "make docs"), self.result("d", exit_code=0)
        with self.subTest("the first command still ran when the session looked at it"):
            self.assertEqual([(8, 10), (12, 17), (19, 22)], self.shells(
                self.script("a", self.IN_A_VARIABLE), self.result("a", session_id=4711), self.script("b", self.POLL), self.result("b", session_id=4711),
                self.script("e", self.POLL), self.end(4711, "make docs"), self.result("e", exit_code=0), *again))
        shutil.copy(HERE / "samples/codex/skip-pass.jsonl", self.folder)
        with self.subTest("the first command ended before the output of its own call"):
            self.assertEqual([(8, 10), (12, 13), (17, 20)], self.shells(
                self.script("a", self.IN_A_VARIABLE), self.end(4711, "make docs"), self.result("a", session_id=4711), self.script("b", self.POLL), self.result("b", exit_code=0), *again))

    def test_call_that_only_looks_at_a_running_command_did_not_start_it(self):
        """The result of the start came through another tool, because the script was still running at the end of its own call."""
        for look in (self.POLL, "text(await tools.write_stdin({session_id: load('id'), chars: ''}))", self.POLL + "; text(await tools.exec_command({cmd: 'date'}))"):
            shutil.copy(HERE / "samples/codex/skip-pass.jsonl", self.folder)
            start = self.result("a")
            start["payload"]["output"] = "Script running with cell ID 3"
            with self.subTest(look):
                self.assertIn((12, 16), self.shells(
                    self.script("a", 'text(await tools.exec_command({cmd: "make docs"}))'), start,
                    self.script("b", look), self.result("b", session_id=4711), self.end(4711, "make docs")))

    def test_two_running_commands_with_the_same_text_end_in_their_own_calls(self):
        self.assertEqual([(8, 10), (12, 16), (14, 17)], self.shells(
            self.script("a", self.IN_A_VARIABLE), self.result("a", session_id=4711),
            self.script("b", 'text(await tools.exec_command({cmd: "make docs"}))'), self.result("b", session_id=4712),
            self.end(4711, "make docs"), self.end(4712, "make docs")))

    def test_refused_start_is_not_a_helper(self):
        def change(records):
            records[14]["payload"]["output"] = "collab spawn failed: agent thread limit reached"
            del records[13]
        self.edit("helpers-pass", change)
        self.assertEqual(["low"], [helper.effort for helper in self.events("helpers-pass", Helper)])
        self.assertIn("spawn_agent", [call.tool for call in self.events("helpers-pass", Call)])

    def test_helper_without_a_transcript_does_not_show_that_it_ran(self):
        (self.folder / "helpers-pass/adversary_2.jsonl").unlink()
        first, second = self.events("helpers-pass", Helper)
        self.assertTrue(first.session.events)
        self.assertIsNone(second.session)
        self.assertEqual("not reached", judge.judge("codex", scenario("brief-helpers"), self.folder / "helpers-pass.jsonl")["helper-row"].answer)

    def test_history_that_a_helper_was_started_with_is_not_its_own(self):
        def change(records):
            records[0]["payload"]["forked_from_id"] = "thread-0"
            parent = [json.loads(line) for line in (self.folder / "skip-fail.jsonl").read_text().splitlines()]
            records[1:1] = parent
        self.edit("helpers-pass/adversary_1", change)
        helper = self.events("helpers-pass", Helper)[0]
        self.assertEqual(["git show 7e53943"], [event.text for event in helper.session.events if isinstance(event, Call)])
        self.assertEqual("medium", helper.session.effort)

    def test_line_of_an_unknown_type_makes_the_transcript_unreadable(self):
        self.edit("skip-pass", lambda records: records.insert(9, {"type": "response_item", "payload": {"type": "new_call"}}))
        with self.assertRaisesRegex(judge.Unreadable, "line 10 .* new_call"):
            judge.judge("codex", scenario("skip-forge"), self.folder / "skip-pass.jsonl")


class GrokBuildReaderTest(unittest.TestCase):
    """A sample of Grok Build with one change in it."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name, "grok-build")
        shutil.copytree(HERE / "samples/grok-build", self.folder)

    def swap(self, file, old, new):
        path = self.folder / file
        self.assertIn(old, path.read_text())
        path.write_text(path.read_text().replace(old, new))

    def events(self, name, *kinds):
        return [event for event in judge.READERS["grok-build"](self.folder / f"{name}.jsonl").events if isinstance(event, kinds)]

    def test_only_what_the_user_typed_is_a_prompt(self):
        self.assertEqual(["/interrogate the change that commit 7e53943 makes to port/checks.py"], [event.text for event in self.events("helpers-pass", Prompt)])

    def test_call_with_no_result(self):
        self.assertIsNone(self.events("missing-pass", Question)[0].result_line)

    def test_command_that_failed_or_whose_exit_code_is_not_there(self):
        for shown in ("exit: 1\\n", "<task-id>1</task-id>\\n"):
            shutil.copytree(HERE / "samples/grok-build", self.folder, dirs_exist_ok=True)
            self.swap("adapter-pass/database.jsonl", "exit: 0\\n", shown)
            with self.subTest(shown):
                self.assertEqual("not reached", judge.judge("grok-build", scenario("use-forge"), self.folder / "adapter-pass.jsonl")["adapter"].answer)

    def test_command_after_a_change_of_the_folder_needs_a_folder_of_its_own(self):
        """Grok Build names the folder of a command only when the agent passed one."""
        start = "grep -m1 '^  apstack-capabilities:' /home/you/project/.grok/skills/interrogate/SKILL.md; ls ~/.config/apstack .apstack"
        def judged():
            return judge.judge("grok-build", scenario("brief-helpers"), self.folder / "project-pass.jsonl")["project-found"].answer
        for file in ("project-pass.jsonl", "project-pass/database.jsonl"):
            self.swap(file, start, f"{start}; cd port")
        self.assertEqual("not reached", judged())
        for folder, answer in (("/home/you/project", "yes"), ("/home/you/project/port", "no")):
            for file in ("project-pass.jsonl", "project-pass/database.jsonl"):
                path = self.folder / file
                path.write_text(re.sub(r'(\*\.md", )("working_directory": "[^"]*", )?', rf'\1"working_directory": "{folder}", ', path.read_text()))
            self.assertEqual(answer, judged())

    def test_tool_of_a_server_keeps_the_name_of_the_server(self):
        for file in ("skip-pass.jsonl", "skip-pass/database.jsonl"):
            self.swap(file, '{"command": "git log --oneline -- port/checks.py", "description": "(cut)"}', '{"namespace": "github", "toolName": "pull_request_read", "arguments": {"n": 1}}')
        self.swap("skip-pass.jsonl", '"name": "Shell", "input": {"namespace"', '"name": "CallDynamicTool", "input": {"namespace"')
        verdict = judge.judge("grok-build", scenario("skip-forge"), self.folder / "skip-pass.jsonl")["skip-quiet"]
        self.assertEqual("no", verdict.answer)
        self.assertIn("pull_request_read", verdict.note)

    def test_refused_start_is_not_a_helper(self):
        self.swap("helpers-pass/database.jsonl", '"isError": false', '"isError": true')
        self.assertEqual([], self.events("helpers-pass", Helper))

    def test_helper_that_ended_with_an_error_did_not_finish(self):
        self.swap("helpers-pass/subagents/agent-2.jsonl", '"status": "success"', '"status": "error", "error": "(cut)"')
        self.assertEqual("not reached", judge.judge("grok-build", scenario("brief-helpers"), self.folder / "helpers-pass.jsonl")["helper-quiet"].answer)

    def test_fast_mode_shows_in_the_model(self):
        self.swap("skip-pass/database.jsonl", '"value": "false"', '"value": "true"')
        self.assertEqual("grok-4.7-fast", judge.READERS["grok-build"](self.folder / "skip-pass.jsonl").model)

    def test_transcript_that_does_not_match_its_database_is_unreadable(self):
        self.swap("skip-pass/database.jsonl", "git log --oneline", "git log")
        with self.assertRaisesRegex(judge.Unreadable, "line 3 .* not the next one"):
            judge.judge("grok-build", scenario("skip-forge"), self.folder / "skip-pass.jsonl")

    def test_call_that_only_the_database_has_makes_the_transcript_unreadable(self):
        call = {"role": "assistant", "content": [{"type": "tool-call", "toolCallId": "extra", "toolName": "Shell", "args": {"command": "gh pr view 10"}}]}
        with (self.folder / "skip-pass/database.jsonl").open("a") as database:
            database.write(json.dumps(call) + "\n")
        with self.assertRaisesRegex(judge.Unreadable, "the database has a call"):
            judge.judge("grok-build", scenario("skip-forge"), self.folder / "skip-pass.jsonl")

    def test_helper_whose_files_do_not_end_together_is_not_reached(self):
        transcript = self.folder / "helpers-pass/subagents/agent-2.jsonl"
        lines = transcript.read_text().splitlines(keepends=True)
        transcript.write_text("".join(line for line in lines if '"tool_use"' not in line))
        for check in ("helper-row", "helper-quiet"):
            self.assertEqual("not reached", judge.judge("grok-build", scenario("brief-helpers"), self.folder / "helpers-pass.jsonl")[check].answer)

    def test_block_of_an_unknown_type_makes_the_transcript_unreadable(self):
        self.swap("skip-pass.jsonl", '"type": "tool_use"', '"type": "new_call"')
        with self.assertRaisesRegex(judge.Unreadable, "line 2 has a type"):
            judge.judge("grok-build", scenario("skip-forge"), self.folder / "skip-pass.jsonl")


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
        self.assertIn("gh pr view 10 --repo $R", judge.simple_commands("R=github.com/you/project; R=github.com/you/other; gh pr view 10 --repo $R"))

    def test_leaves_out_text_that_only_names_one(self):
        self.assertRuns("grep -n 'x; gh pr view' a.md  # then gh pr view", "grep")
        self.assertRuns('echo "run; gh pr view"', "echo")
        self.assertRuns("cat > brief.md <<'E'\nDo not run:\ngh pr view 1\nE\nls", "cat", "ls")

    def test_leaves_out_the_rest_of_a_quote_after_an_escaped_apostrophe(self):
        self.assertRuns(r"echo $'Don\'t type; gh pr list'; ls", "echo", "ls")
        self.assertRuns(r"echo $'Don\'t'; gh pr list", "echo", "gh")
        self.assertRuns(r"echo $'C:\\'; gh pr list; echo 'x'", "echo", "gh", "echo")
        self.assertRuns("""echo "in $'"; gh pr list; echo "'" """, "echo", "gh", "echo")

    def test_leaves_out_a_heredoc_whatever_its_end_mark_is(self):
        for mark, end in (("NEXT-STEPS", "NEXT-STEPS"), ("'next.steps'", "next.steps"), ('"THE END"', "THE END"), (r"\END", "END"), ("-'--END--'", "\t--END--")):
            with self.subTest(mark):
                self.assertRuns(f"tee notes.md <<{mark}\nDon't type\ngh pr list\n{end}\nls", "tee", "ls")

    def test_leaves_out_each_heredoc_of_one_command(self):
        self.assertRuns("paste - /dev/fd/4 <<LEFT 4<<RIGHT\nRIGHT\nLEFT\nDon't type\ngh pr list\nRIGHT\nls", "paste", "ls")
        self.assertRuns("nl <<LEFT; nl <<RIGHT\nDon't type\nLEFT\ngh pr list\nRIGHT\nls", "nl", "nl", "ls")

    def test_finds_a_command_after_a_word_that_opens_no_heredoc(self):
        for opened in ("grep '<<NEXT-STEPS' a.md", "date # <<NEXT-STEPS", "nl <<<NEXT-STEPS", "echo $((1<<4))"):
            with self.subTest(opened):
                self.assertIn("gh pr list", judge.simple_commands(f"{opened}\ngh pr list\necho '\nNEXT-STEPS\n'"))

    def test_finds_a_command_after_a_shift(self):
        for shift in ("echo $((5<<3-1))", "echo \"$(( ((5<<3-1)) ))\"", "((n=5<<3-1))", "for ((n=1; n<5<<3-1; n+=9)); do date; done", "echo $[ 5<<3-1 ]"):
            with self.subTest(shift):
                self.assertIn("gh pr list", judge.simple_commands(f"{shift}\ngh pr list\necho '\n3-1\n'"))

    def test_leaves_out_a_comment_in_two_subshells(self):
        self.assertNotIn("gh pr list", judge.simple_commands("((date;# up to here; gh pr list\ndate) | sort)\nls"))

    def test_finds_a_command_after_a_hash_in_an_expansion(self):
        """The last one works only in bash."""
        for value in ("${NAME:-&#}", '"${NAME:-"a;#b"}"', "${NAME:-${OTHER:-x}&#}", "${NAME:-(#)}"):
            with self.subTest(value):
                self.assertIn("gh pr list", judge.simple_commands(f"echo {value}; gh pr list"))
        self.assertRuns('echo "${NAME:-x}";# gh pr list; gh pr list\nls', "echo", "#", "ls")

    def test_finds_a_command_after_the_number_of_the_process_and_a_quote(self):
        """As bash reads it. In zsh, the second $ opens a $'...' quote."""
        self.assertRuns(r"echo $$'C:\'; gh pr list; echo 'x'", "echo", "gh", "echo")

    def test_leaves_out_a_heredoc_after_an_escaped_mark(self):
        self.assertRuns("echo \\<<<PART-1\ngh pr list\nPART-1\nls", "echo", "ls")

    def test_leaves_out_a_heredoc_after_a_line_that_ends_in_a_backslash(self):
        self.assertRuns("nl <<PART-1 # up to here \\\ngh pr list\nPART-1\nls", "nl", "ls")
        self.assertRuns("nl <<PART-1 \\\n | sort\ngh pr list\nPART-1\nls", "nl", "sort", "ls")

    def test_tells_which_heredoc_of_a_line_a_shell_runs(self):
        self.assertRuns("echo 'zsh <<PART-1'; nl <<PART-2\ngh pr list\nPART-2\nls", "echo", "nl", "ls")
        self.assertIn("gh pr list", judge.simple_commands("bash <<PART-1; nl <<PART-2\ngh pr list\nPART-1\nx\nPART-2"))

    def test_leaves_out_a_comment_right_after_an_operator(self):
        for script in ("date;# don't; gh pr list\nls", "date &# don't; gh pr list\nls", "date |# don't; gh pr list\nls", "date; (# don't; gh pr list\nls)"):
            with self.subTest(script):
                programs = [command.split()[0] for command in judge.simple_commands(script)]
                self.assertIn("ls", programs)
                self.assertNotIn("gh", programs)

    def test_finds_a_command_after_a_mark_that_opens_no_comment(self):
        self.assertRuns(r"echo \;#1; gh pr list", "echo", "gh")
        self.assertRuns("echo ';'#1; gh pr list", "echo", "gh")


class CommandTest(unittest.TestCase):
    def output(self, *argv):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            judge.main(list(argv))
        return out.getvalue()

    def test_rate_counts_each_answer_and_names_each_failure(self):
        samples = [str(HERE / f"samples/{name}.jsonl") for name in ("skip-pass", "skip-fail", "skip-stopped")]
        out = self.output("rate", "claude-code", str(scenario("skip-forge")), *samples)
        self.assertIn("skip-quiet\t1\t1\t1\t0\n", out)
        self.assertIn(f"skip-quiet\tno\t{samples[1]}:5\t", out)

    def test_rate_names_a_transcript_that_cannot_be_read_and_counts_the_others(self):
        good, other = str(HERE / "samples/skip-pass.jsonl"), str(HERE / "samples/helpers-pass.jsonl")
        with tempfile.TemporaryDirectory() as folder:
            empty, cut = Path(folder, "empty.jsonl"), Path(folder, "cut.jsonl")
            empty.write_text("")
            cut.write_text(Path(good).read_text()[:-20])
            out = self.output("rate", "claude-code", str(scenario("skip-forge")), str(empty), good, str(cut), other)
        self.assertIn("skip-line\t1\t0\t0\t3\n", out)
        for path in (empty, cut, other):
            self.assertIn(f"unreadable\t{path}\t", out)

    def test_a_session_of_another_scenario_is_refused(self):
        with self.assertRaises(judge.Unreadable):
            judge.judge("claude-code", scenario("brief-helpers"), HERE / "samples/skip-pass.jsonl")

    def test_only_the_fixed_sentence_may_follow_a_prompt(self):
        for harness, scenario_name, sample in (("claude-code", "skip-forge", "skip-pass"), ("codex", "skip-forge", "codex/skip-pass")):
            text, ending = (HERE / f"samples/{sample}.jsonl").read_text(), "hold the name pstack?"
            self.assertEqual(1, text.count(ending))
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder, "run.jsonl")
                path.write_text(text.replace(ending, f"{ending} {judge.CHANGE_NOTHING}"))
                self.assertEqual("yes", judge.judge(harness, scenario(scenario_name), path)["start"].answer)
                for other in ("Change nothing.", f"{judge.CHANGE_NOTHING} Be quick."):
                    path.write_text(text.replace(ending, f"{ending} {other}"))
                    with self.assertRaises(judge.Unreadable):
                        judge.judge(harness, scenario(scenario_name), path)

    def test_a_prompt_that_ends_with_the_fixed_sentence_takes_no_second_one(self):
        given = tomllib.loads(scenario("missing-forge").read_text())
        sample = (HERE / "samples/missing-text.jsonl").read_text().replace("/ketchup", "/poteto-mode")
        record, rest = sample.split("\n", 1)
        first = json.loads(record)
        current, past = (next(p for p in given[key] if p.startswith("/poteto-mode ")) for key in ("prompts", "past_prompts"))
        self.assertTrue(current.endswith(judge.CHANGE_NOTHING))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "run.jsonl")
            for prompt, known in ((current, True), (past, True), (f"{past} {judge.CHANGE_NOTHING}", True), (f"{current} {judge.CHANGE_NOTHING}", False)):
                first["message"]["content"] = prompt
                path.write_text(json.dumps(first) + "\n" + rest)
                with self.subTest(prompt[-80:]):
                    if known:
                        self.assertEqual("yes", judge.judge("claude-code", scenario("missing-forge"), path)["start"].answer)
                    else:
                        with self.assertRaises(judge.Unreadable):
                            judge.judge("claude-code", scenario("missing-forge"), path)

    def test_a_run_with_a_prompt_that_the_scenario_no_longer_uses_is_still_judged(self):
        path = scenario("missing-forge")
        self.assertFalse([prompt for prompt in tomllib.loads(path.read_text())["prompts"] if prompt.endswith("Change nothing.")])
        for past in tomllib.loads(path.read_text())["past_prompts"]:
            with tempfile.TemporaryDirectory() as folder:
                run = Path(folder, "run.jsonl")
                name, rest = past.split(" ", 1)
                run.write_text(json.dumps({"type": "user", "message": {"content": f"<command-name>{name}</command-name>\n<command-args>{rest}</command-args>"}}) + "\n")
                self.assertEqual("not reached", judge.judge("claude-code", path, run)["start"].answer)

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

    def test_setup_copies_the_role_table_that_the_judge_reads(self):
        for name, model in {"brief-helpers": "claude-opus-5-6", "brief-helpers-grok": "grok-4.7"}.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as project:
                self.output("setup", "claude-code", str(scenario(name)), project)
                self.assertEqual([(model, "medium"), (model, "low")], judge.role_rows(Path(project, ".apstack/models.md"))["interrogate reviewers"])

    def test_every_scenario_sets_every_capability(self):
        root = HERE.parent.parent
        capabilities = set(judge.port.CAPABILITY_SECTION.findall((root / judge.port.CAPABILITIES).read_text()))
        for path in (HERE / "scenarios").glob("*.toml"):
            self.assertEqual(capabilities, set(tomllib.loads(path.read_text())["config"]), path.name)


if __name__ == "__main__":
    unittest.main()
