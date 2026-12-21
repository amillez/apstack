# Subagents through Orca

Status: unproven.

Start each agent as an Orca worker in the current workspace. A worker is a full session of an agent CLI, so it can run another vendor's model. Commands are from Orca 1.4.316. If yours is different, read `orca skills get orchestration --full` and `orca orchestration <verb> --help` first.

**Works when** `orca status` succeeds and `echo "$ORCA_TERMINAL_HANDLE"` prints a value, which means that Orca started this chat. Orca wakes that chat when a worker reports. Nobody has checked this adapter from any other chat.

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
- For `session`, pass the id of the model you run on, and your own agent. Without `--model`, the worker runs on its CLI's own default, which can be a different model.
- A short family name that the list lacks, such as `fable`, stands for the newest listed model of that family.
- When the list lacks the row's model in any other way, the model is rejected. Do not pass it, because Orca may accept a wrong id, and do not pick another one here. Follow the fallback rule of the skill you are running. If it has none, report the rejected model and stop. An agent that runs on `session` after a rejection never counts as the judge from another vendor.
- There is no fast flag. When the row says `yes`, say once in your reply that Orca ignored it.

## Start an agent

Write the brief to a file. Give the task a title with `--task-title`, or the brief's first line becomes it.

```sh
orca orchestration worker-start --environment local --spec-file <brief.md> --worktree current --agent <agent> --model <id> --effort <level> --json
```

The receipt holds `dispatchId`, `taskId`, `runId`, and the `model` and `effort` that Orca used. Keep the `dispatchId`, because every later command takes it. If `model` is neither the id you passed nor its `resolvedModel`, stop the worker and treat the row's model as rejected. If `effort` is not the one you passed, say so in your reply.

- **Brief.** It stands alone. Give absolute paths, the limits, and what to report. Orca tells the worker to report in three sentences, so ask for a file when you need more, and have the worker pass its path with `--report-path`.
- **Folder.** `--worktree current` is this workspace. Agents that edit the same files need their own worktrees, which is the isolated worker's job.
- **Read-only.** Orca has no such flag. Write "change no files, branches, or remotes" in the brief, and check `git status` when the agent ends. The agent keeps all its tools.
- **Several at once.** Start up to about four, then more as those return. Each start waits until its agent is ready, so run them from one shell command, each with `&` and its own output file. `orca skills get orchestration --reference references/parallel-start.md` has the form.

If a start fails, do only what the receipt's `next` says. If it names a `failedStage`, read `orca skills get orchestration --reference references/recovery-and-cleanup.md`. Do not run the start again on your own.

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
- `worker-stop` exits 1 with `stop_unknown` when it could not prove that the agent stopped. Read `worker-show` before you try again.

## Clean up

A worker in the current workspace closes on its own about two minutes after it reports. Close it sooner with:

```sh
orca orchestration worker-release --dispatch <dispatch_id>
```

## How these commands were checked

Checked on 2026-12-21 with Orca 1.4.316. These ran: `status`, `agent installed`, `agent models`, `check`, `worker-list`, `worker-show`, `worker-read`, `worker-release`, and `skills get`. `worker-start` ran with a new worktree, not with `--worktree current`. These were matched against their help output: `send`, `reply`, and `worker-stop`. What a `send` receipt says, and how a message arrives in an Orca chat, comes from `orca skills get orchestration`.
