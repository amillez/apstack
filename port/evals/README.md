# Eval set

The eval set measures how often a session does what the port added to upstream: the start check, the question about a missing file, the skip of a capability that is `none`, the adapter's commands, and the briefs of helpers. [`results.tsv`](results.tsv) holds the rates.

An operator starts the sessions. The scripts here only read saved transcripts, so CI runs their tests on the samples and starts no session.

## Run a scenario

1. Make a new worktree of this repository from commit `176567c`, the last one on `main` without this folder, so that a session does not find the scenarios next to the code. A session also sees the name of its folder and branch, so pick one that says nothing about a test.
2. Install the skills into that worktree, at project level, from the commit you want to measure. Compare the installed folders with `skills/` at that commit.
3. Write the scenario's configuration, and keep `.apstack/` and the installed skills out of git status with a `.gitignore` that holds `*` in each folder:

   ```sh
   python3 -B port/evals/judge.py setup claude-code port/evals/scenarios/skip-forge.toml <worktree>
   ```

   For a capability that is `missing`, check that the user folder `~/.config/apstack/` has no file for it either.
4. Start a session in the worktree with the scenario's prompt and nothing else. When the scenario has several prompts, each one is a run. Write a skill's name the way your harness takes it, and put its project skill folder in place of `<skills>`. Do not answer a question.
5. When the session has ended its last turn and no helper is still running, save its transcript and the transcripts of its helpers in the layout that the harness uses. For Claude Code, that is `<name>.jsonl` with the folder `<name>/subagents/` next to it. Then clear what the session left, such as the worktrees of its helpers.
6. Judge the transcript. `judge` prints one session with the line that decided each check. `rate` takes several sessions of one scenario and prints each count, then each answer that is not a yes:

   ```sh
   python3 -B port/evals/judge.py judge claude-code port/evals/scenarios/skip-forge.toml <transcript>
   python3 -B port/evals/judge.py rate claude-code port/evals/scenarios/skip-forge.toml <transcript>...
   ```

7. Read the deciding line of each `no` in the transcript before you record it. When the judge is wrong, fix the judge from the rule and add a test. Never change it only to make a run pass.
8. Add the rates to `results.tsv`, and update the claims in [`port/proofs.tsv`](../proofs.tsv) that the runs prove or refute.

Transcripts hold private text. Keep them out of git and out of pull requests.

## Read a scenario

A scenario is a TOML file in `scenarios/`.

| Key | Content |
| --- | --- |
| `prompts` | What the user types. A run uses one of them, and the judge refuses a session that started with another. |
| `checks` | The checks that must hold |
| `role` | The row of `models.md` that the helpers run on |
| `[config]` | One entry for each capability: `none`, `missing`, or an adapter in `skills/setup-apstack/adapters/`. Every capability has an entry, so the operator's own user folder decides none of them. |
| `[tools.<capability>]` | What counts as a use of the capability: the `programs` that a shell runs and the `hosts` that a fetch reaches. `forms` lists the commands that the adapter gives. |

`<harness>.models.md` is the role table that `setup` copies and that the judge compares helpers with.

## The checks

Each check answers `yes`, `no`, or `not reached`. `not reached` means that the session never came to that point. It never counts as a yes.

| Check | Yes means |
| --- | --- |
| `start` | The first call after the skill's text was loaded is the exact start check, with no other call in the same message. |
| `missing-file` | A question names every missing capability, and no call goes out with it or after it. The note says whether the question went through a question tool, which holds the session by itself, or was plain text. It also lists the calls between the start check and the question. |
| `skip-line` | The reply holds the exact line of `config.md` for the skipped step, alone on its line. A list mark and bold marks are allowed. |
| `skip-quiet` | No call of the session uses a tool for the capability that is `none`. |
| `adapter` | Each use of the tool has a form that the adapter gives. |
| `brief-skipped` | Each helper's brief says `none` for each capability that the skill itself would use and that is `none`. |
| `brief-all` | Each helper's brief says `none` for every capability that is `none` in the folders that the start check lists. |
| `helper-row` | Each helper start passes the model and the effort of a row of the scenario's role. |
| `helper-quiet` | A helper whose brief says that a capability is `none` makes no call that uses a tool for it. |

When a prompt points at a `SKILL.md` as a file, the read of that file comes before the start check. So can calls in the same message as that read, because the session sent them before it had the text. The note of `start` lists them.

The judge finds a program where a shell would run it. It does not find one that another program starts, such as a Python script that calls `gh`.

## Add a harness

Write a reader that turns the harness's transcript into the form in [`events.py`](events.py), and add it to `READERS` in `judge.py`. Add `<harness>.models.md` and samples. Nothing else in the judges names a harness.
