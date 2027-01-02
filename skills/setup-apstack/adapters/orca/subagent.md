# Subagents through Orca

Start each agent as an Orca worker in the current workspace. A worker is a full session of an agent CLI, so it can run another vendor's model. Commands are from Orca 1.4.316. If yours is different, read `orca skills get orchestration --full` and `orca orchestration <verb> --help` first.

**Works when** `orca status` succeeds and `echo "$ORCA_TERMINAL_HANDLE"` prints a value, which means that Orca started this chat. Orca wakes that chat when a worker reports.

If you are an Orca worker yourself, your brief says whether you may start helpers. Orca also limits how deep they nest.

## Choose the agent and the model

```sh
orca agent installed
orca agent models
orca agent models --agent <agent> --json
```

- `<agent>` is the CLI that runs the model. Take the one that lists the model in `orca agent models`. For example, `claude` runs Anthropic models, `codex` runs OpenAI models, and `grok` runs xAI models.
- The JSON form gives each model's effort levels in `efforts`, and the full id behind a short name in `resolvedModel`.
- Pass the row's model as `--model` and its effort as `--effort`. `--effort` needs `--model`. When the row has no effort, as in a `session` row, leave `--effort` out, unless the skill you are running sets one.
- A row that `grok` runs starts in another way, because Grok Build 2 can save the `--effort` of a start as the user's default. See "Start Grok Build" below. Never pass `--effort` with `--agent grok`.
- For `session`, pass the id of the model you run on, and your own agent. Without `--model`, the worker runs on its CLI's own default, which can be a different model.
- A short family name that the list lacks, such as `fable`, stands for the newest listed model of that family.
- When the list lacks the row's model in any other way, the model is rejected. Do not pass it, because Orca may accept a wrong id, and do not pick another one here. Follow the fallback rule of the skill you are running. If it has none, report the rejected model and stop. An agent that runs on `session` after a rejection never counts as the judge from another vendor.
- There is no fast flag. When the row says `yes`, say once in your reply that Orca ignored it.

## Start an agent

Write the brief to a file. Give the task a title with `--task-title`, or the brief's first line becomes it. Without an effort, drop `--effort <level>` from the command.

```sh
orca orchestration worker-start --environment local --spec-file <brief.md> --worktree current --agent <agent> --model <id> --effort <level> --json
```

The receipt holds `dispatchId`, `taskId`, `runId`, and the `model` and `effort` that Orca used. Keep the `dispatchId`, because every later command takes it. If `model` is neither the id you passed nor its `resolvedModel`, stop the worker and treat the row's model as rejected. If the row or the skill sets an effort and `effort` is another one, say so in your reply.

- **Brief.** It stands alone. Give absolute paths, the limits, and what to report. Orca tells the worker to report in three sentences, so ask for a file when you need more, and have the worker pass its path with `--report-path`.
- **Folder.** `--worktree current` is this workspace. Agents that edit the same files need their own worktrees, which is the isolated worker's job.
- **Read-only.** Orca has no such flag. Write "change no files, branches, or remotes" in the brief, and check `git status` when the agent ends. The agent keeps all its tools.
- **Several at once.** Start up to about four, then more as those return. Each start waits until its agent is ready, so run them from one shell command, each with `&` and its own output file. `orca skills get orchestration --reference references/parallel-start.md` has the form.

If a start fails, do only what the receipt's `next` says. If it names a `failedStage`, read `orca skills get orchestration --reference references/recovery-and-cleanup.md`. Do not run the start again on your own.

## Start Grok Build

Start `grok` in a terminal of its own, with the row's model and effort in `GROK_CONFIG`. It lays those values over the user's configuration for that one process. Then give the brief to that terminal.

```sh
orca terminal create --environment local --worktree current --title '<title>' --command "GROK_CONFIG='{\"models\":{\"default\":\"<id>\",\"default_reasoning_effort\":\"<level>\"}}' grok --always-approve" --json
orca terminal wait --environment local --terminal <handle> --for tui-idle --timeout-ms 60000 --json
orca terminal read --environment local --terminal <handle> --screen
orca orchestration worker-start --environment local --spec-file <brief.md> --task-title '<title>' --terminal <handle> --json
```

- The first command prints the handle in `result.terminal.handle`. Without an effort, leave `default_reasoning_effort` out.
- Before the last command, check the line under the prompt on the screen. It names the model and the effort, such as `Grok 4.7 (medium)`. If it names another model, close the terminal and treat the row's model as rejected. If it names another effort, say so in your reply. If the screen shows something else first, such as a sign-in or the question whether to trust the folder, ask the user to answer it in that terminal, and wait. Do not answer it yourself.
- `--always-approve` lets the agent run its tools without asking. Without it, the agent waits for the user at each approval. Tell the user in your reply what this start allows. Grok Build runs its tools without asking. Its sandbox is off unless the user's configuration turns it on, so it can write outside the worktree. The user's permission rules and hooks still apply.
- The receipt names no model and no effort. The rest works as for every other worker, except that Orca does not close this terminal. Close it yourself, as under "Clean up".
- Orca refuses `--terminal` when you are an Orca worker yourself. Then use the command of the section above with `--agent grok` and `--model`, and without `--effort`. If the row has an effort, say in your reply that Orca could not pass it, and that the agent ran on the user's own default effort.

## Get the result

Every worker runs in the background. End your turn, also when your next step needs the result. Orca wakes this chat when the worker reports. In a terminal, the wake is only a pointer: it names an `orca orchestration check` command. Run that command as it is given. It prints the `worker_done` message, which holds the outcome, a summary, and the report's path. In an Orca chat, the whole message arrives instead. Do not run `check` before the wake, because it takes the message that Orca would wake you for.

## Check on, message, and stop

```sh
orca orchestration worker-list
orca orchestration worker-show --dispatch <dispatch_id>
orca orchestration worker-read --dispatch <dispatch_id>
orca orchestration send --to dispatch:<dispatch_id> --type handoff --subject '<title>' --body-file <message.md>
orca orchestration reply --id <message_id> --body-file <answer.md>
orca orchestration worker-stop --dispatch <dispatch_id>
```

- `worker-show` prints the model and effort the worker runs on, and `waitingOnHuman` when it can tell.
- `--type handoff` asks the worker to act. `send` reaches a busy worker when its turn ends. Add `--interrupt` to stop that turn first.
- `send` can also give new work to a worker that has finished or closed. The receipt says what happened: `follow_up` and `reopened` keep its conversation, and `started_fresh` is a new agent with the earlier context. If `send` refuses, do what the refusal says next. Start a new worker only when `worker-show` prints `"liveness": "exited"` and the workspace is still there. Otherwise the first agent may still be running, so stop and report it. Start the new one with `--worktree current`, and give it the first brief, everything you added later, and the earlier report.
- `reply` answers a question that a worker sent you.
- `worker-stop` exits 1 with `stop_unknown` when it could not prove that the agent stopped. Read `worker-show` before you try again. It does not stop an agent in a terminal that you created. Close that terminal instead.

## Clean up

Stop the servers and other processes that the worker started.

A worker in the current workspace closes on its own about two minutes after it reports. Close it sooner with:

```sh
orca orchestration worker-release --dispatch <dispatch_id>
```

A terminal that you created for Grok Build stays open. Close it when the agent has reported:

```sh
orca terminal close --environment local --terminal <handle> --tab
```
