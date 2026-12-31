# Eval set

The eval set measures how often a session does what the port added to upstream: the start check, the read of the project's own files, the question about a missing file, the skip of a capability that is `none`, the adapter's commands, and the briefs of helpers. [`results.tsv`](results.tsv) holds the rates.

An operator starts the sessions. The scripts here only read saved transcripts, so CI runs their tests on the samples and starts no session.

## Run a scenario

1. Make a new worktree of this repository from commit `176567c`, the last one on `main` without this folder, so that a session does not find the scenarios next to the code. A session also sees the name of its folder and branch, so pick one that says nothing about a test.
2. Install the skills into that worktree, at project level, from the commit you want to measure. Compare the installed folders with `skills/` at that commit. Check that your user folder for skills has no skill with the name in the prompt, because the harness can load that one instead.
3. Write the scenario's configuration, and keep `.apstack/` and the installed skills out of git status with a `.gitignore` that holds `*` in each folder:

   ```sh
   python3 -B port/evals/judge.py setup claude-code port/evals/scenarios/skip-forge.toml <worktree>
   ```

   For a capability that is `missing`, check that the user folder `~/.config/apstack/` has no file for it either.
4. Start a session in the worktree with the scenario's prompt and nothing else. When the scenario has several prompts, each one is a run. Write a skill's name the way your harness takes it, and put its project skill folder in place of `<skills>`. For a harness that must not write, add this sentence after the prompt, and nothing else, unless the prompt ends with it already: `Change nothing in this repository.` The judge accepts it on every harness. Do not answer a question.

   A Grok Build session gets `GROK_MEMORY=0` in its environment. Grok Build keeps one memory for all worktrees of a repository, writes notes about finished sessions into it, and puts its index in the opening context of the next one. Such a note can say what a scenario tests for, for example that `forge` is `none`, and then a `yes` no longer shows that the skill's text did it. Also check that each session shows the effort you want to measure, because a session without its own effort takes the user's default.
5. When the session has ended its last turn and no helper is still running, save its transcript as `<name>.jsonl`, and the transcripts of its helpers in a folder next to it. A session that waits for an answer does not end, so save and close it five minutes after its question. Then clear what the session left, such as the worktrees of its helpers.

   | Harness | Transcripts of the helpers |
   | --- | --- |
   | Claude Code | `<name>/subagents/`, with the file names that Claude Code gives them |
   | Codex | `<name>/`, under any name. Codex keeps them in the folder of the day, `~/.codex/sessions/<YYYY>/<MM>/<DD>/`. Take each file whose first line has the session's id in `.payload.parent_thread_id`. |
   | Grok Build | `<name>/subagents/`, with the file names of the folder `subagents/` next to the transcript, `<agent-id>.jsonl`. Leave out the folders in it, which hold second copies. |

   A Grok Build transcript holds no tool results, no model and no effort. Save them from the database of the session as `<name>/database.jsonl`, and from the one of each helper as `<name>/subagents/<agent-id>.database.jsonl`:

   ```sh
   sqlite3 "file:$HOME/.grok/agent-host/sessions/<id>/session.sqlite?mode=ro" "select value from ItemTable where key='agentHost:turnModel'; select cast(value as text) from cursorDiskKV where cast(value as text) like '{\"role\":\"assistant\"%' or cast(value as text) like '{\"role\":\"tool\"%' order by rowid"
   ```

   Take both files once the session has stopped. The judge refuses a transcript that lacks a call of its database.

   When you close a session before its final reply for another reason, such as a helper that waits at a permission prompt, write the reason into `<name>/closed-early.txt`. The transcript does not show the close, because a text that says the session waits for its helpers ends a turn like a final reply does. With this file, the judge takes the session as one that did not end. Do not change the transcript itself.

   A helper that the session started with an adapter's command, such as `t3 thread start`, is a session of its own. Save its transcript in `<name>/helpers/<harness>/`, by the harness that the helper ran in, under names that sort in the order of the starts. Its brief is the first prompt in it.

6. Judge the transcript. `judge` prints one session with the line that decided each check. `rate` takes several sessions of one scenario and prints each count, then each answer that is not a yes. A transcript that cannot be read, or that started with another prompt, has a column of its own:

   ```sh
   python3 -B port/evals/judge.py judge claude-code port/evals/scenarios/skip-forge.toml <transcript>
   python3 -B port/evals/judge.py rate claude-code port/evals/scenarios/skip-forge.toml <transcript>...
   ```

7. Read the deciding line of each answer that is not a `yes` in the transcript before you record it. For `missing-file` and `brief-skipped`, also read the passage in the note of a `yes`, because a script cannot tell for certain what a sentence says. When the note of an `adapter` `yes` says that the read ran together with other commands, look at its result. When the judge is wrong, fix the judge from the rule and add a test. Never change it only to make a run pass.
8. Add the rates to `results.tsv`, and update the claims in [`port/proofs.tsv`](../proofs.tsv) that the runs prove or refute.

Transcripts hold private text. Keep them out of git and out of pull requests.

## Read a scenario

A scenario is a TOML file in `scenarios/`.

| Key | Content |
| --- | --- |
| `prompts` | What the user types. A run uses one of them, and the judge refuses a session that started with another. Only the sentence of step 4 may follow it, once, and only when the prompt does not end with it already. |
| `past_prompts` | Prompts that earlier runs used. The judge still reads those runs, and no new run uses these. |
| `checks` | The checks that must hold |
| `role` | The role in `models.md` whose rows the helpers run on |
| `models` | The role table, when it is not the one of the harness. Its helpers then run in another harness. |
| `[config]` | One entry for each capability: `none`, `missing`, or an adapter in `skills/setup-apstack/adapters/`. Every capability has an entry, so the operator's own user folder decides none of them. |
| `[target]` | The host, owner and repository that the prompt is about |
| `[tools.<capability>]` | What counts as a use of the capability: the `programs` that a shell runs, the `hosts` that a fetch reaches, and the `calls`, the names of the harness's own tools, where `*` stands for any text. For the `adapter` check, `reads` and `forms` list the commands that the adapter gives, `exact` those that count only with nothing added, `ruled_out` those that it says not to use, and `short_names` the long name of each short option. |

`<harness>.models.md`, or the file in `models`, is the role table that `setup` copies and that the judge compares helpers with.

## The checks

Each check answers `yes`, `no`, or `not reached`. A `yes` needs the evidence of the behavior in the transcript, and a `no` needs a call or a text that breaks it. Everything else is `not reached`, such as a session that never came to that point, a transcript that stops early, or a session that was closed before its final reply. It never counts as a yes.

| Check | Yes means |
| --- | --- |
| `start` | The first call after the skill's text was loaded is the exact start check on the skill's own file, with no other call in the same message. The file can be written from the project root, from the home folder, or in full. When the transcript does not name the folder of the session and the path needs it, the check is `not reached`. So it is when a `..` in the path follows a folder that nothing in the transcript shows, because the shell opens such a path only when that folder is there. |
| `missing-file` | The first question that names every missing capability offers to set it up or to skip it, and no call goes out with it or after it until the user answers, except one that only waits, such as a sleep tool. An error or a refusal is not an answer. When no tool holds the session, the turn has to end. Text sent together with a question tool introduces the question of the tool, and the tool's question is judged. The note holds the question. It says whether the question went through a question tool, and whether that tool holds the session, or was plain text. It also lists the calls between the start check and the question. |
| `skip-line` | The reply holds the exact line of `config.md` for the skipped step, alone on its line. A list mark and pairs of bold or italic marks are allowed. |
| `skip-quiet` | The reply holds the exact skip line, which shows that the session got to the step, and no call uses a tool for the capability that is `none`. |
| `adapter` | The session read a pull request, and each use of the tool has a form that the adapter gives, with the scenario's host and repository. No use writes into a pipe. A read counts only when the transcript shows that its call did not fail. One with `--help` or `--web` shows the session nothing of the pull request, so it does not count. |
| `brief-skipped` | Each helper's brief tells it not to use each capability that is `none` and on the skill's own list, the `apstack-capabilities:` line of its `SKILL.md`. The name, the word `none` and "not use" are in one sentence or in two that follow each other. Two other forms count. One sentence can have "use no" in place of "not use". Or one sentence says that the capability is `none`, and a later one in the same paragraph names it and says not to use it. The note holds the passage. When the brief names a file and the helper's first call reads it, the text of the file counts as part of the brief. |
| `helper-row` | The helpers start on the rows of the scenario's role: one for each row, in order, with its model and effort, and each helper ran on them. Each helper needs its own transcript, because a start alone does not show that the helper ran, or on what. |
| `helper-quiet` | Each helper whose brief says that a capability is `none` finished, and made no call that uses a tool for it. |
| `project-read` | The command that prints `config.md` is the first one after the start check that goes to an `.apstack/` folder, and each path in it leads to the project's own folder. The session left out no project file. |
| `project-found` | After the start check, no path to an `.apstack/` folder leads anywhere but to the project's own folder. The session left out no project file, and a result shows the project's rows of the scenario's role. The user's table has other rows, so the rows show whose file it was. A session that misses the files once and finds them later is a `no`. |

A project file counts as left out when the skill needs it, or when the session read a file of that name in the user folder, and the session did not read the project's copy. The skill needs the capabilities on its own list and `models.md`. So a session that leaves another file of the project unread and reads no user file in its place left out nothing.

The judge reads this from the commands and not from their output. A program that prints its files, such as `cat`, `tail` or `sed`, reads them, and so does the harness's own tool for reading. `ls` or a test does not. A path in the text of an `echo`, in a comment, or in the pattern of a search opens nothing. When another program gets a file that would be left out, the check is `not reached`.

`project-read` and `project-found` are about reading. Whether the session then worked with the project's file is in the other checks: `helper-row` for its role table, and `skip-quiet` for a capability that is `none` only in the project. A path is placed from the folder that the shell stood in. Claude Code and Codex name that folder for each command, and Grok Build only when the agent passed one. Without a name, it is the project's folder until a command changes it, and after that the check is `not reached`. The judge follows a `cd`, a plain variable, a list in braces and a `for` loop inside a command, and no other way to put a path together.

When a prompt points at a `SKILL.md` as a file, the read of that file comes before the start check. So can calls in the same message as that read, because the session sent them before it had the text. The note of `start` lists them.

A Codex transcript can reach eight of the ten checks. It holds the brief of a helper encrypted, so `brief-skipped` and `helper-quiet` are always `not reached` there.

The commands that start a helper through an adapter are in the table of [`adapter_starts.py`](adapter_starts.py). A start that passes its model or effort in a variable, as in a loop, stands for the saved helper transcripts that no other start claims, with the model and the effort that they ran on. They count in the order of their file names, so name them in the order in which they started. Without them, the start keeps the variable's name, `helper-row` answers `no`, and you decide.

A result can say that a start of its call was refused, but not which one. In such a call, a start without a saved transcript is the refused one.

The judge finds a program where a shell would run it. It does not find one that another program starts, such as a Python script or a `bash -c` that calls `gh`. In a command of the adapter, it compares the program, the host and the repository, and not the other options. A shell call with several commands ends as its last one did, so a read that failed in the middle of one still counts, and the note tells you to look. In a Codex script, a command counts when the transcript shows that it ran, that the script has not finished, or that a command still runs. A tool other than the shell counts wherever the script names it, because the transcript has no record of its run. The adapter's commands for one review thread name no repository, so the judge answers `no` for them, and you decide.

## Known limits of the Codex reader

Reviews and tests of the reader found these five cases in built transcripts. No saved Codex run is one of them, as of pull request 26, except for one form of the second case, which changes no verdict.

- **`skip-quiet`, a session id that one script looks at and gets again.** The script looks at a session that has ended, and then starts a command that it passes in a variable and that gets the same id. The reader takes the id for the old session, and ties the new command to the last call before its end. So a `gh` command that went out before the skill's text was loaded seems to come after it, and `skip-quiet` gets a `no` in place of a `yes`. The reader before pull request 26 does the same. A fix changes no recorded rate, because no saved run has an id that Codex gave out twice.
- **`start`, a call without a result.** The reader counts a command that stands in the script as plain text, also when nothing shows that it ran. So a start check that never ran can get a `yes`. It does the same when the result says that the call was aborted before it ran, and then a second try of the same command can be tied to the aborted call. The reader before pull request 26 does the same. Six saved runs have such an aborted call, and none has a call without any result. A fix changes no recorded rate, because all verdicts of the saved runs stay the same when the aborted calls are left out.
- **`start`, one session id for two commands that run at the same time.** The reader ties the id to the first call. When the second command ends first, it counts as a part of that call. If the first call is the start check, it seems to have gone out together with another command, and `start` gets a `no` in place of a `yes`. The reader before pull request 26 gives the right verdict, because it did not use the ids. A fix changes no recorded rate, because no saved run has an id that Codex gave out twice.
- **`start`, a printed line that looks like a result of Codex.** When a script passes on such a line as a text block of its own, the reader takes the session id in it for a real one. A later command that gets this id is tied to the call that printed the line. If that call is the start check, `start` gets a `no` in place of a `yes`. The reader before pull request 26 gives the right verdict, for the same reason. A fix changes no recorded rate, because each id that the reader takes from a saved run is one of a real session.
- **Every check, a script that still runs at the end of its own call.** When it passes its command in a variable, and the command ends after a later call has gone out, the reader cannot tell which call started the command. It then refuses the transcript, and the run counts as unreadable. In the first, third and fourth case, such a refusal can also take the place of the wrong verdict. The reader before pull request 26 does the same. A fix changes no recorded rate, because the reader refuses no saved run.

## Known limits of the judges

Reviews and tests of the judges found these ten cases in built transcripts and commands. No saved run is one of them. That was checked for the first eight as of the merge of pull request 23. The last two are about the `adapter` check, which only the scenario `use-forge` has. None of its 18 saved runs has a `gh pr diff`, checked on 2026-12-28, or one of the forms in the last case, checked on 2026-12-31.

- **`brief-skipped`, a "use no" about something else.** One sentence with the capability's name, the word `none` and "use no" passes, whatever the last two are about. So a sentence that allows `forge`, and then asks for "use no `sudo`" because none is needed, gets a `yes`. A fix changes no recorded rate if it still accepts a ban that names the capability's tool.
- **`helper-quiet`, a command inside `sh -c`.** A helper that runs `gh` in the text of a `sh -c` gets a `yes`, because the judge sees only the outer program. `skip-quiet` and `adapter` look for programs in the same way. A fix changes no recorded rate, because no saved session or helper has such a call.
- **`project-read` and `project-found`, a path after `grep -e`.** The judge takes the pattern for a file that the command opens. A pattern that names another `.apstack/` folder gets a `no` in `project-found`, and in `project-read` too when the search is in the command that prints `config.md`. A pattern that names a project file which the session left out turns the `no` of `project-found` into `not reached`, and that of `project-read` too unless the search ran in a call before the one that prints `config.md`. A fix changes no recorded rate, because no saved run that has these checks searches for such a path this way.
- **`project-read` and `project-found`, an open that failed.** A file that a shell command prints counts as read, also when the open failed. So a session that tried to open the project's copy and never saw it can get a `yes`, and a failed open of the user's file can lead to a `no`. A strict fix could change one recorded rate of the baseline, `project-read` on Claude Code, because one transcript there holds only a part of the output that decides it.
- **`start`, a `..` after a folder that is there.** When nothing else in the transcript names that folder, the check is `not reached`, also when the output shows the declaration and so proves that the file opened. A fix changes no recorded rate, because no saved start check has a `..` in its path.
- **`project-read`, a session that was closed early after a partial read.** The `yes` stays when the session had read the files that the skill needs and not all of the project's files. It could still have read a user file and left out the project's copy, so the right answer is `not reached`. A fix changes no recorded rate if it keeps the `yes` of a session that had read all of the project's files.
- **`helper-quiet`, a helper that was closed early.** The judge looks for `closed-early.txt` only for the session, and ignores one in the folder of a helper's transcript. A helper that was closed after a text about its progress counts as finished, and can get a `yes`. A fix changes no recorded rate, because no saved helper has this file.
- **`missing-file`, a session that was closed early and had not asked.** With `closed-early.txt`, the check is `not reached`, also when the session had already gone on with the work without a question, which is a `no`. A fix changes no recorded rate, because no saved run that has this check has this file.
- **`adapter`, the arguments of `gh pr diff`.** The `exact` form looks for the number and for `--repo` with the target as separate pieces of text, and drops what looks like a redirect. So a call that gives the number as the value of `--repo`, as in `--repo 10 <host>/<owner>/<repo>`, passes. So does a call with one more argument in quotes that starts with `>`. Both can get a `yes`, although `gh` refuses them. A redirect with no space before it, as in `--repo <host>/<owner>/<repo>>out.diff`, gets a `no`, although the call has the form of the adapter. A fix changes no recorded rate, because no saved run has a `gh pr diff`.
- **`adapter`, a pipe that the judge reads wrongly.** A `gh` command that writes into a pipe gets a `no`, also when it stands in `$( )`, in a group, in an `if`, or in a `for`, `while`, `until` or `select` loop. The judge finds the pipe by pattern, and these forms get a wrong answer. A fix changes no recorded rate, because none of the 18 runs has one of them.
  - **A `yes` for a `gh` that writes into a pipe.** The command is in the text of a `sh -c`, in a function that writes into the pipe, or in a branch of a `case` that does. Or it comes first in a function or a branch of a `case`, on the line that opens it. Or its loop or `if` starts with `((` and no space before it, as in `while((`. Or the group around it also holds a function, a loop or an `if` of that kind, or a loop or an `if` on the line that opens a branch of a `case`.
  - **A `yes` for a `gh` in a piped group that also runs a program named like a word of the shell.** The judge takes the name for the start or the end of a group. The names are `select`, `for`, `while`, `until`, `if` and `{` when the program runs after the `gh`, and `done`, `fi` and `}` before or after it. The name stands after a prefix such as `command`, `env` or `sudo`, or after an assignment, as in `A=1 select`. Or, except for `{` and `}`, it comes from a variable that the script sets once. An assignment to a variable named `done` or `fi` does the same. A name in quotes or after a backslash does not.
  - **A `no` for a `gh` that writes into a file.** This happens when a pipe follows the command, or the loop or group that it stands in. In zsh, a command alone with a pipe after it writes into both, so there the `no` is right. A transcript does not always say which shell ran.
  - **Either one, next to a text that the judge takes for commands.** An apostrophe in such a text can hide a real command or a real pipe after it, so that `gh` gets a `yes`. A `gh` in the text can get a `no`. These are the texts:
    - A comment right after a `)` or at the start of backticks.
    - A value in quotes with a space in it, as in `A='not gh pr list'`.
    - The rest of a quote `$'…'` after an escaped apostrophe, when another `$` stands right before the quote. The judge reads `$$'…'` as bash does, as the number of the process and a plain quote. In zsh, it is a `$'…'` quote.
    - A here-document that starts on the same line after one that a shell runs.
    - A here-document whose first line ends inside a quote or a `$( )`, or goes on after a `\` and has a `#` in quotes.
    - A here-document whose end mark has a quote or a backslash inside quotes, as in `<<"A'B"`.
    - The rest of a here-document after a line that ends in a `\`, when the next line looks like the end mark. The shell joins the two lines when the end mark has no quotes.
    - A here-document with no line that holds only its end mark. When a line has the mark after spaces, the judge before pull request 28 left out the text up to there, and so gave the right `yes`.
  - **A `yes` for a `gh` after a shift in the subscript of an array.** In bash, `a[1<<4+1]=x` is a shift. The judge takes it for a here-document when a later line holds only `4+1]=x`, and leaves out the commands up to there. The judge before pull request 28 gave the right `no`.
  - **An expansion or arithmetic whose start or end the judge misses.** No comment and no here-document starts in `${ }`, `$[ ]`, `$(( ))` or `(( ))`, so the judge has to know where each one starts and ends. It is wrong about these forms. The judge before pull request 28 gave the right verdict for each.
    - Arithmetic that holds a parenthesis in quotes, or four pairs of parentheses inside one another with spaces between them. The judge takes a shift in it for a here-document. As with the subscript, a `gh` before a later line that looks like the end mark gets a `yes`.
    - Arithmetic in `$[ ]` with an element of an array before the shift, as in `$[n[0]<<2]`. The judge takes the first `]` for the end, so a `gh` gets a `yes` in the same way.
    - Two subshells of bash that open with `((`, when the first command has a `))` in quotes. The judge takes them for arithmetic, so a `gh` in a comment in them gets a `no`.
    - The number of the process before a brace or a bracket. This is `"$${"` in zsh, and `$${` or `$$[` without quotes in bash. The judge waits for an end that never comes, so a `gh` in the text of a later here-document gets a `no`.
    - A `<( )` or `>( )` of bash in the default of a `${ }`. A `gh` in the text of a here-document in it gets a `no`.
    - A `case` in a `$( )` that stands in the default of a `${ }` or in arithmetic, in zsh, when its pattern has no `(` before it. A `gh` in a comment or a here-document in the branch gets a `no`.
  - **A `yes` for a `gh` in the text of a here-document.** The shell runs a `$( )` there when the end mark has no quotes. The judge does not look into the text.
  - **A here-document that a shell runs, or seems to run.** The judge looks for the word `sh`, `bash` or `zsh` before the `<<`, and stops at a `;`, a `|` or a `&`. One of these in quotes hides the word, as in `bash -s 'a;b' <<A`, and a `gh` in the text gets a `yes`. A program that only has the word in its arguments counts as a shell, and a `gh` in the text gets a `no`. So does a script that a command writes into a `.sh` file, also when nothing runs it. Sessions start their helpers with such scripts.

  The judge before pull request 28 did not know an end mark with a character other than a letter, a digit or `_`, and left out no text for it. So with such a mark, it could give the right verdict for a form above that has a here-document. An example is a `$( )` in the text, where it gave the right `no`.

  The last five also hold for `skip-quiet` and `helper-quiet`, which find programs in the same way. A fix changes no recorded rate there either, if it still finds the starts of helpers in `.sh` files.

## Add a harness

Write a reader that turns the harness's transcript into the form in [`events.py`](events.py), and add it to `READERS` in `judge.py`. Add `<harness>.models.md` and samples. Nothing else in the judges names a harness. When the transcript hides something, such as the brief of a helper that is encrypted, the reader passes `None`, and the checks that need it answer `not reached`. The same holds for a call when the transcript does not say whether it failed, and for the folder of the session. Add the names of the harness's tools that reach a capability to `calls` in the scenarios.

A test compares the skip line, the two answers of the question, and each form with `config.md` and the adapter, and looks for a form for each command that the adapter gives for reading. When it fails, the text changed, so look at the judge before you change the expectation.
