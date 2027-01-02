# Isolated worker through Orca

Start the worker as an Orca worker in a git worktree that Orca creates, on this machine or on a paired server. A worker is a full session of an agent CLI, so it can run another vendor's model. Commands are from Orca 1.4.316. If yours is different, read `orca skills get orchestration --full` and `orca orchestration <verb> --help` first.

**Works when** `orca status` succeeds and `echo "$ORCA_TERMINAL_HANDLE"` prints a value, which means that Orca started this chat. Orca wakes that chat when a worker reports.

If you are an Orca worker yourself, your brief says whether you may start helpers. Orca also limits how deep they nest.

## Where the worker runs

- **This machine** is the default. The worker has the user's credentials, tools, and network, and it runs only while the machine is awake. It can read any file here by its absolute path, such as a rules file or the `store`, so give those paths in the brief. Its worktree holds only tracked files. Installed packages and ignored files, such as `.env`, are missing unless the project's Orca setup script adds them. It shares ports, databases, and simulators with every other checkout.
- **A paired server** keeps running when the user's computer is off. The worker has that server's checkout, credentials, and agents. It cannot read a file that exists only here, so copy the text of each one it needs into the brief. Give it the location of the `store` only if `store.md` says that other machines can reach it. If not, have it send its records in its report, and write them yourself. Use one only when the user named it. If you are an Orca worker yourself, ask your coordinator to place the worker.

```sh
orca repo list --json
orca host list --json
orca project setups --environment <server-id> --json
```

The repository must be in the list of the machine that runs the worker. If `orca repo list` lacks it on this machine, ask the user before you run `orca repo add --path <absolute-path>`.

## Choose the agent and the model

```sh
orca agent installed
orca agent models
orca agent models --agent <agent> --json
```

- `<agent>` is the CLI that runs the model. Take the one that lists the model in `orca agent models`. For example, `claude` runs Anthropic models, `codex` runs OpenAI models, and `grok` runs xAI models. For a server, add `--environment <server-id>`.
- The JSON form gives each model's effort levels in `efforts`, and the full id behind a short name in `resolvedModel`.
- Pass the row's model as `--model` and its effort as `--effort`. `--effort` needs `--model`. When the row has no effort, as in a `session` row, leave `--effort` out, unless the skill you are running sets one.
- A row that `grok` runs starts in another way, because Grok Build 2 can save the `--effort` of a start as the user's default. See "Start Grok Build" below. Never pass `--effort` with `--agent grok`.
- For `session`, pass the id of the model you run on, and your own agent. Without `--model`, the worker runs on its CLI's own default, which can be a different model.
- A short family name that the list lacks, such as `fable`, stands for the newest listed model of that family.
- When the list lacks the row's model in any other way, the model is rejected. Do not pass it, because Orca may accept a wrong id, and do not pick another one here. Follow the fallback rule of the skill you are running. If it has none, report the rejected model and stop. A worker that runs on `session` after a rejection never counts as the judge from another vendor.
- There is no fast flag. When the row says `yes`, say once in your reply that Orca ignored it.

## Start a worker

1. Make the start commit reachable. A worker on this machine can start from any local branch or commit. A worker on a server needs it pushed. Uncommitted changes never come along.
2. Write the brief to a file. Give the task a title with `--task-title`, or the brief's first line becomes it. Tell a worker that may write to commit, to push its branch if the repository has a remote, and to report the branch, the last commit, and what it ran. Tell a read-only worker to change no files, branches, or remotes. Orca tells the worker to report in three sentences, so ask for a file when you need more, and have the worker pass its path with `--report-path`.
3. Start it. `--base-branch` takes the branch or ref to start from, such as `origin/<branch>`. Without it, Orca uses the repository's default base. Without an effort, drop `--effort <level>` from the command.

   On this machine:

   ```sh
   orca orchestration worker-start --environment local --spec-file <brief.md> --worktree new-child --name <short-name> --base-branch <ref> --agent <agent> --model <id> --effort <level> --json
   ```

   Without `--repo`, Orca uses the project of this chat. Add `--repo id:<id>`, with the `id` from `orca repo list --json`, when the worker's repository is another one or when this workspace is a folder that holds several.

   On a paired server, with the `repoId` that `orca project setups` printed for it:

   ```sh
   orca orchestration worker-start --on <server> --repo id:<repoId> --spec-file <brief.md> --worktree new-child --name <short-name> --base-branch <ref> --agent <agent> --model <id> --effort <level> --json
   ```

The receipt holds `dispatchId`, `taskId`, `runId`, the `workspace` that Orca created, and the `model` and `effort` that it used. Keep the `dispatchId` and the workspace. If `model` is neither the id you passed nor its `resolvedModel`, stop the worker and treat the row's model as rejected. If the row or the skill sets an effort and `effort` is another one, say so in your reply. Orca names the new branch from `--name` and may add the user's prefix, so take the branch from the worker's report or from `orca worktree show --worktree id:<workspace> --json`. For a server, add `--environment <server-id>`.

The project's Orca setup script runs in a new worktree when the project runs it by default. Orca skips a script from a shared `orca.yaml` until the user approves it for the repository, and the receipt then holds a `warning`. A `.apstack/` folder that is not in git then does not reach the worker. Pass `--setup skip` to leave it out.

Orca has no read-only flag, so a read-only worker keeps all its tools. When it ends, check in its worktree that `git status --short` prints nothing and that `git rev-parse HEAD` is still the start commit. For a server, have the worker report both.

To start several workers, use up to about four at once, then more as those return. Each start waits until its agent is ready, so run them from one shell command, each with `&` and its own output file. `orca skills get orchestration --reference references/parallel-start.md` has the form.

If a start fails, do only what the receipt's `next` says. If it names a `failedStage`, read `orca skills get orchestration --reference references/recovery-and-cleanup.md`. Do not run the start again on your own.

## Start Grok Build

On this machine, make the worktree first:

```sh
orca worktree create --environment local --name <short-name> --base-branch <ref> --json
```

Add `--repo` and `--setup` as for `worker-start` above. The full id is in `result.worktree.id`. Keep it as the workspace. Then follow the section "Start Grok Build" of `adapters/orca/subagent.md` in the `setup-apstack` skill's folder, with `--worktree id:<workspace>` in place of `--worktree current` in its first command.

Do this only on this machine, and only when you are not an Orca worker yourself, because Orca then refuses `--terminal`. In the other cases, use the commands above with `--agent grok` and `--model`, and without `--effort`. If the row has an effort, say in your reply that Orca could not pass it, and that the worker ran on the default effort of the machine's user.

## Get the result

Every worker runs in the background. End your turn, also when your next step needs the result. Orca wakes this chat when the worker reports. In a terminal, the wake is only a pointer: it names an `orca orchestration check` command. Run that command as it is given. It prints the `worker_done` message, which holds the outcome, a summary, and the report's path. In an Orca chat, the whole message arrives instead. Do not run `check` before the wake, because it takes the message that Orca would wake you for. A report's path on a server is not readable here, so have a server worker put the report in its branch or its message.

Check the branch itself before you trust the report.

## Check on, message, and stop

```sh
orca orchestration worker-list --include-remote
orca orchestration worker-show --dispatch <dispatch_id>
orca orchestration worker-read --dispatch <dispatch_id>
orca orchestration send --to dispatch:<dispatch_id> --type handoff --subject '<title>' --body-file <message.md>
orca orchestration reply --id <message_id> --body-file <answer.md>
orca orchestration worker-stop --dispatch <dispatch_id>
```

- `worker-show` prints the model and effort the worker runs on, and `waitingOnHuman` when it can tell.
- `--type handoff` asks the worker to act. `send` reaches a busy worker when its turn ends. Add `--interrupt` to stop that turn first.
- `send` can also give new work to a worker that has finished or closed. The receipt says what happened: `follow_up` and `reopened` keep its conversation, and `started_fresh` is a new agent with the earlier context. If `send` refuses, do what the refusal says next. Start a new worker only when `worker-show` prints `"liveness": "exited"` and `orca worktree show --worktree id:<workspace>` still finds the workspace. Otherwise the first agent may still be running, or its files are gone, so stop and report it. Start the new one with `--worktree id:<workspace>` and no `--name`, `--repo`, or `--base-branch` (on a server, add `--on <server>`). Give it the first brief, everything you added later, and the earlier report.
- `reply` answers a question that a worker sent you.
- `worker-stop` exits 1 with `stop_unknown` when it could not prove that the agent stopped. Read `worker-show` before you try again. It never deletes the worktree. It does not stop an agent in a terminal that you created. Close that terminal instead.

When the worker's machine dies, its unpushed commits and changed files are on that machine only. Tell the worker to push early.

## Clean up

1. Check that the work is safe. The worktree has no changes, and the commits are pushed or merged.
2. Stop the servers and other processes that the worker started. On a paired server, have the worker do it, with `send` as above, before you close it.
3. Close the worker. It stays open until you do when the receipt says `"keptOpen": true`, as it does for a worker in a new worktree.

   ```sh
   orca orchestration worker-release --dispatch <dispatch_id>
   ```

   Orca does not close a terminal that you created for Grok Build. Close it with `orca terminal close --environment local --terminal <handle> --tab`.

4. Remove the worktree. `<workspace>` is the full id from the receipt. Orca refuses `current`, and it refuses a worktree that fails its git checks. Look at what is there before you use `--force`. For a server, add `--environment <server-id>`. For a worktree that you created for Grok Build, add `--environment local`.

   ```sh
   orca worktree rm --worktree id:<workspace> --json
   ```

   The local branch stays. Add `--delete-branch` to delete it when Orca can prove that it is merged.
