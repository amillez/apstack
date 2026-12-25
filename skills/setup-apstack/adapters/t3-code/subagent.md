# Subagents through T3 Code

Start each agent as a T3 Code thread in the project's folder. A thread is a full agent session, so it can run another vendor's model. Commands are from T3 Code 0.1.17. If yours is different, read `t3 thread <command> --help` first.

**Works when** `t3 thread list` succeeds in your repository, on the machine that runs the T3 Code server. T3 Code does not have to have started this chat. When `t3 thread list` answers that no project matches, ask the user before you run `t3 project add <repository-root>`. When the server has a data folder of its own, add `--base-dir <folder>` to every `t3` command.

## Choose the provider and the model

- `--provider` takes the id of a provider that is set up in T3 Code. The usual ids are `claudeAgent` for Anthropic models and `codex` for OpenAI models. The user sees the others in the app, in Settings → Providers. T3 Code refuses a provider that is unknown or turned off.
- Pass the row's model as `--model`. `--provider` and `--model` go together.
- Pass the row's effort as `--option effort=<level>` for Claude, and as `--option reasoningEffort=<level>` for Codex. Another provider has option ids of its own, and the message of a refused option names them. When the row has no effort, as in a `session` row, leave the option out, unless the skill you are running sets one.
- For `session`, pass the id of the model you run on, and the provider that runs it. Without both flags, the thread runs on the project's default model, which can be a different one.
- No command lists the providers, the models, or their effort levels. When you need the list, ask the user. If T3 Code started this chat, which `echo "$T3CODE_THREAD_ID"` shows by printing a value, your `orchestrator_capabilities` tool lists some of them, and finds the others with `search`.
- T3 Code refuses a model that the provider does not list, and starts no thread. The model is then rejected. Do not pick another one here. Follow the fallback rule of the skill you are running. If it has none, report the rejected model and stop. An agent that runs on `session` after a rejection never counts as the judge from another vendor.
- T3 Code also refuses an effort that is not in the model's list, and the message names the levels. Without a list of models or options it checks nothing. The thread then starts, and a refusal by the provider comes back as a failed run.
- Pass the row's `fast` too, also when it is `no`, because a provider that the user set to fast can stay fast without it. For `no`, add `--option fastMode=false` for Claude, or `--option serviceTier=default` for Codex. For `yes`, add `--option fastMode=true` for Claude, or `--option serviceTier=priority` for Codex. T3 Code refuses the option for a model that it knows no fast setting for. Then start without it, and say once in your reply that the row's `fast` could not be passed, and that the thread ran on the provider's own default.

## Start an agent

Write the brief to a file, and pass it on stdin with `-` as the message:

```sh
t3 thread start <project-folder> - --title '<title>' --provider <provider> --model <id> <options> --wait < <brief.md>
```

`<options>` depends on the provider:

- Claude: `--option effort=<level> --option fastMode=<true-or-false>`
- Codex: `--option reasoningEffort=<level> --option serviceTier=<priority-or-default>`

It prints `Thread <id>` at once, and the agent's last message when the agent ends. Keep the id, because every later command takes it.

- **Brief.** It stands alone. Give absolute paths, the limits, and what to report.
- **Folder.** The thread works in the project's folder. That also holds when you pass a path in another git worktree of the same repository. If this chat works in such a worktree, give its absolute path in the brief, and tell the agent to work only there. The user can set new threads to start in a worktree of their own, which can also make one in each repository that the project tracks. `t3 thread show <id>` then prints a branch and a path under the thread's id. Agents that edit the same files need their own worktrees, which is the isolated worker's job.
- **Read-only.** T3 Code has no such flag. Write "change no files, branches, or remotes" in the brief, and check `git status` when the agent ends. The agent keeps all its tools.
- **Several at once.** T3 Code sets no limit. Start up to about four, each with its own command in the background, then more as those return.

`t3 thread configure <id>`, with no other flag, prints the model and the effort that the thread is set to. No command prints the model that a run used.

## Get the result

With `--wait`, the command ends when the agent ends. Run it in the background of your shell tool when you have other work to do, and in the foreground when your next step needs the result. Its exit code says what happened:

- `0`: the run completed. The agent's last message is the report, which can be empty.
- `1`: the run failed or was stopped, T3 Code refused the start, or the command itself failed after the start. The error output says which.
- `2`: the agent waits for an answer. See the next section.

If the command fails itself or is cut off, the agent goes on. Do not start it again. On `1` with an id, or after a cut, read the state with `t3 thread show <id>`.

## Check on, message, stop, and resume

```sh
t3 thread list
t3 thread show <id> --messages 3
t3 thread send <id> - --wait < <message.md>
```

- `show` prints the state and the latest messages.
- `send` reaches a busy agent as its next turn. It interrupts nothing.
- When the agent waits on a question, `send` answers it. It refuses several questions at once. The user answers those in the app, or you do with your `t3_pending_request` tool if T3 Code started this chat. A permission needs the user, in the app.
- `send` to an agent that has ended resumes it, with its conversation.
- No command stops an agent. Ask the user to press Stop on the thread in the app. If T3 Code started this chat, your `t3_thread_interrupt` tool stops it when you pass `stop: true`. Without that, only the current turn ends.

## Agents that start agents

An agent can start its own. It has the subagents of its harness, and the `delegate_task` tool of T3 Code.

## Clean up

The thread stays in the user's list. No command archives or deletes one.
