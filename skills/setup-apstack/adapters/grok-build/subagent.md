# Subagents through Grok Build

Start each agent as one run of the `grok` command on this machine. Use this adapter in a chat of another harness. In a chat of Grok Build itself, use `adapters/harness/subagent.md` with the Grok Build facts sheet. Commands are from Grok Build 2.x. If yours rejects a command or a flag, read the help of that command, with `grok --help` or `grok <command> --help`.

**Works when** `grok --version` prints a line that starts with `grok 2.`, and then `grok whoami` does not print `Not logged in`. Run them in that order. Version 1 has no `whoami` and no `cloud` command, so it takes the words as a prompt and starts an agent.

## Choose the model

```sh
grok models
```

- Pass the row's model with `-m` and its effort with `--reasoning-effort`. When the row has no effort, leave that flag out, unless the skill you are running sets one.
- `grok-4.7` takes the efforts `low`, `medium`, `high`, and `xhigh`. The vendor is `xai`. The list can also hold models from other vendors, depending on the user's plan. It shows no effort levels, and no command prints those of the other models.
- For `session`, pass the model you run on when the list has it. When it does not, this adapter cannot run the row, so the model is rejected.
- When the list lacks the row's model, the model is rejected. Do not pass it, and do not pick another one here. Follow the fallback rule of the skill you are running. If it has none, report the rejected model and stop. An agent that runs on `session` after a rejection never counts as the judge from another vendor.
- There is no fast flag. When the row says `yes`, pass the model as `-m '<model>[fast=true]'`. If Grok Build refuses that, start without it, and say so once in your reply.

## Start an agent

Write the brief to a file, and make an id for the run with `uuidgen | tr A-Z a-z`. `grok export` does not find an id in capitals. The id is how you follow, resume, and check the agent.

```sh
grok --prompt-file <brief.md> --session-id <uuid> --cwd <folder> -m <model> --reasoning-effort <level> --always-approve --output-format json > <result.json> 2> <errors.txt>
```

- **Brief.** It stands alone. Give absolute paths, the limits, and what to report. The agent cannot ask a question.
- **Folder.** `--cwd` takes an absolute path. Agents that edit the same files need their own worktrees, which is the isolated worker's job.
- **Permissions.** The run cannot ask for an approval. Without `--always-approve`, it refuses each call that needs one, goes on, and still exits 0.
- **Read-only.** Add `--sandbox read-only`. The agent keeps all its tools, but it can write only to `~/.grok` and the temporary folders, so it cannot edit or commit. On macOS a command can still reach the network. Also write "change no files, branches, or remotes" in the brief, and check `git status` when the agent ends.
- **Several at once.** Start one command per agent, each with its own id and result file. Grok Build names no limit.
- **Agents that start agents.** The agent can start subagents of its own. Add `--no-subagents` to stop that.

## Get the result

The command ends when the agent ends. When you have other work to do, run it as a background command of your harness, which tells you when it ends. When your next step needs the result, wait for the command.

```sh
jq -r '.text' <result.json>
jq '.modelUsage' <result.json>
sqlite3 "file:${GROK_HOME:-$HOME/.grok}/agent-host/sessions/<uuid>/session.sqlite?mode=ro" "select value from ItemTable where key='agentHost:turnModel'"
```

- `.text` is the report. Ask for a file when it is long, and read the diff yourself before you trust the report.
- `.modelUsage` names the models that ran, also those of the agent's own subagents. The last command prints the agent's own model in `modelId` and its effort in `reasoning_effort`, also for a run that failed. When one of the two lacks the row's model, treat it as rejected. When the effort is another one, say so in your reply.
- Exit code 1 means an error. The result file then holds `"type":"error"` with the reason in `.message`, and `.text` is missing or unfinished. When the message says that the user's plan does not include the model, treat the model as rejected. `grok models` lists such models too. The run also exits 1 when work that the agent left in the background is still going ten minutes after its last turn.

## Check on, message, stop, and resume

- **Check on.** `grok export <uuid>` prints the conversation so far.
- **Message.** No command reaches a running agent. Stop it and resume it with the new text, or wait for its end.
- **Stop.** Stop the background command, or send its process a `SIGTERM`. It exits 143 and leaves the result file empty. Files it changed stay changed, so look at them.
- **Resume.** An agent that has ended goes on with its history. Use the first command with `--resume <uuid>` in place of `--session-id <uuid>`, and put the new text in the prompt file. This also works in a later chat.

Nothing has to be cleaned up. `grok sessions delete <uuid>` deletes the conversation for good, and then it cannot be resumed.
