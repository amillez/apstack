# Isolated worker through T3 Code

Start the worker as a T3 Code thread in a new git worktree that T3 Code creates, on this machine or on one that the user linked to it. A thread is a full agent session, so it can run another vendor's model. Commands are from T3 Code 0.1.17. If yours is different, read `t3 thread <command> --help` first.

**Works when** `t3 thread list` succeeds in your repository, on the machine that runs the T3 Code server, and the project is that git repository. T3 Code does not have to have started this chat. When `t3 thread list` answers that no project matches, ask the user before you run `t3 project add <repository-root>`. When the server has a data folder of its own, add `--base-dir <folder>` to every `t3` command.

## Where the worker runs

- By default it runs on this machine, only while the machine is awake and the T3 Code server runs. This is already the local git worktree. The rest of this list and the sections below are about this machine. For another one, see "Use a linked machine".
- It has the user's credentials, tools, and network. It can read any file here by its absolute path, such as a rules file or the `store`, so give those paths in the brief.
- Its worktree holds only tracked files. Installed packages and ignored files, such as `.env`, are missing unless a setup action of the project in T3 Code adds them. The agent can start before that action ends.
- It shares ports, databases, simulators, and the repository's branches with every other checkout.

## Choose the provider and the model

- `--provider` takes the id of a provider that is set up in T3 Code. The usual ids are `claudeAgent` for Anthropic models and `codex` for OpenAI models. The user sees the others in the app, in Settings → Providers. T3 Code refuses a provider that is unknown or turned off.
- Pass the row's model as `--model`. `--provider` and `--model` go together.
- Pass the row's effort as `--option effort=<level>` for Claude, and as `--option reasoningEffort=<level>` for Codex. Another provider has option ids of its own, and the message of a refused option names them. When the row has no effort, as in a `session` row, leave the option out, unless the skill you are running sets one.
- For `session`, pass the id of the model you run on, and the provider that runs it. Without both flags, the thread runs on the project's default model, which can be a different one.
- No command lists the providers, the models, or their effort levels. When you need the list, ask the user. If T3 Code started this chat, which `echo "$T3CODE_THREAD_ID"` shows by printing a value, your `orchestrator_capabilities` tool lists some of them, and finds the others with `search`.
- T3 Code refuses a model that the provider does not list, and starts no thread. The model is then rejected. Do not pick another one here. Follow the fallback rule of the skill you are running. If it has none, report the rejected model and stop. A worker that runs on `session` after a rejection never counts as the judge from another vendor.
- T3 Code also refuses an effort that is not in the model's list, and the message names the levels. Without a list of models or options it checks nothing. The thread then starts, and a refusal by the provider comes back as a failed run.
- Pass the row's `fast` too, also when it is `no`, because a provider that the user set to fast can stay fast without it. For `no`, add `--option fastMode=false` for Claude, or `--option serviceTier=default` for Codex. For `yes`, add `--option fastMode=true` for Claude, or `--option serviceTier=priority` for Codex. T3 Code refuses the option for a model that it knows no fast setting for. Then start without it, and say once in your reply that the row's `fast` could not be passed, and that the thread ran on the provider's own default.

## Start a worker

1. Choose the start commit, and get its id with `git rev-parse <branch-or-commit>`. If it is on a remote, run `git fetch` first. Nothing has to be pushed. Pass the id and not the branch's name. With a name, T3 Code starts from the remote's copy if there is one, without your unpushed commits, unless a project setting turns that off. Uncommitted changes never come along.
2. Write the brief to a file. It stands alone. Tell a worker that may write to commit, to push its branch if the repository has a remote, and to report the branch, the last commit, and what it ran. Tell a read-only worker to change no files, branches, or remotes.
3. Start it, with the brief on stdin and `-` as the message. `--branch` names the new branch, which must not exist yet.

   ```sh
   t3 thread start <project-folder> - --title '<title>' --worktree <commit-id> --branch <new-branch> --provider <provider> --model <id> <options> --wait < <brief.md>
   ```

   `<options>` depends on the provider:

   - Claude: `--option effort=<level> --option fastMode=<true-or-false>`
   - Codex: `--option reasoningEffort=<level> --option serviceTier=<priority-or-default>`

It prints `Thread <id>` at once, and the worker's last message when the worker ends. Keep the id, because every later command takes it.

In a project that tracks other repositories, a start can also make a branch and a worktree in each of them, and no flag leaves one out. Remove those worktrees too, and name those branches in your reply.

T3 Code has no read-only flag, so a read-only worker keeps all its tools. When it ends, check that `git -C <worktree> status --short` prints nothing and that `git -C <worktree> rev-parse HEAD` is still the start commit.

T3 Code sets no limit on workers at once. Start up to about four, each with its own command in the background, then more as those return.

`t3 thread configure <id>`, with no other flag, prints the model and the effort that the thread is set to. No command prints the model that a run used.

## Get the result

With `--wait`, the command ends when the worker ends. Run it in the background of your shell tool when you have other work to do, and in the foreground when your next step needs the result. Its exit code says what happened:

- `0`: the run completed. The worker's last message is the report, which can be empty.
- `1`: the run failed or was stopped, T3 Code refused the start, or the command itself failed after the start. The error output says which.
- `2`: the worker waits for an answer. See the next section.

If the command fails itself or is cut off, the worker goes on. Do not start it again. On `1` with an id, or after a cut, read the state with `t3 thread show <id>`.

Check the branch itself before you trust the report.

## Check on, message, stop, and resume

```sh
t3 thread list
t3 thread show <id> --messages 3
t3 thread send <id> - --wait < <message.md>
```

- `show` prints the state, the branch that the thread has recorded, the worktree's path, and the latest messages.
- `send` reaches a busy worker as its next turn. It interrupts nothing.
- When the worker waits on a question, `send` answers it. It refuses several questions at once. The user answers those in the app, or you do with your `t3_pending_request` tool if T3 Code started this chat. A permission needs the user, in the app.
- `send` to a worker that has ended resumes it in the same worktree, with its conversation.
- No command stops a worker. Ask the user to press Stop on the thread in the app. If T3 Code started this chat, your `t3_thread_interrupt` tool stops it when you pass `stop: true`. Without that, only the current turn ends.

A worker can start agents of its own. It has the subagents of its harness, and the `delegate_task` tool of T3 Code.

When the machine dies, the worker's unpushed commits and changed files are on that machine only. Tell the worker to push early.

## Use a linked machine

A user can link the T3 Code of another machine to this one. Then a worker can run there, and keeps running when this computer is off. Use a linked machine only when the user named it.

```sh
t3 environment list
```

It prints each linked machine with its id, the access that the link gives, and whether it answers now. No `t3 thread` command reaches a linked machine. The tools that T3 Code gives its agents do, so you need a chat that T3 Code started. If the machine is not in the list, or you lack the tools, tell the user, and do not make a link yourself.

Pass the machine's id as `environmentId` to each of these tools:

- **Before the start.** `t3_project_list` gives the id of the repository's project there. `orchestrator_capabilities` lists the providers, the models, and their options there. Choose the start commit and get its id, as in step 1 of "Start a worker". It has to be in the checkout there, or on its remote. Do not push anything to get it there.
- **Start.** `t3_thread_launch`, with `projectId`, `title`, the brief as `message`, `notifyOnCompletion: true`, and these two:

  ```json
  {
    "modelSelection": {"instanceId": "<provider>", "model": "<id>", "options": <options>},
    "workspaceStrategy": {"type": "worktree", "baseRef": "<commit-id>", "branch": "<new-branch>", "startFromOrigin": false}
  }
  ```

  `<options>` has the same ids and values as `--option`. `fastMode` is a JSON boolean, and `serviceTier` is a string. For a row that says `no`:

  - Claude: `[{"id": "effort", "value": "<level>"}, {"id": "fastMode", "value": false}]`
  - Codex: `[{"id": "reasoningEffort", "value": "<level>"}, {"id": "serviceTier", "value": "default"}]`

  For `yes`, the values are `true` and `"priority"`. It returns the thread's id, and refuses a model or a start commit that the other machine does not have. Do not use `delegate_task` for this. It starts from the default branch of the project there, and does not say so.
- **When the start commit is missing there.** T3 Code says that the id does not resolve to a commit, and creates no thread. Then have the commit fetched there. `git branch -r --contains <commit-id>` lists the remote branches that hold it. Start a thread there with `"workspaceStrategy": {"type": "root"}`, and a brief to run only `git fetch origin <branch>` and `git cat-file -e <commit-id>^{commit}`, and to report whether the second one succeeded. If it did, start the worker again with the same id. If it did not, or no remote branch holds the commit, tell the user that the commit is not on that machine, and ask before you push anything. A user who names a machine has not said yes to a push.
- **Get the result.** T3 Code wakes this chat once when the worker ends. Then read the report with `t3_thread_read`.
- **Check on, message, stop, and resume.** `t3_thread_read`, `t3_thread_send`, and `t3_thread_interrupt` with `stop: true`.
- **What it reaches.** The worker has the checkout, credentials, and tools of that machine. It cannot read a file that exists only here, so copy the text of each one it needs into the brief. Give it the location of the `store` only if `store.md` says that other machines can reach it. If not, have it send its records in its report, and write them yourself. When the link gives less than full access, the worker can wait for approvals, and the project's setup action does not run.
- **Clean up.** The worktree is on that machine, so the commands below do not reach it. When the work is safe, start one more thread there with the steps below as its brief, and with `"workspaceStrategy": {"type": "root"}`, so that it works in the project's folder. Without it, the project's default can put the thread in a new worktree.

## Clean up

The worktree and the branch stay until somebody removes them. First take the worktree's path from `t3 thread show <id>`, and the branch from the worker's report. When the report has none, take the branch that the thread has recorded, which `show` prints. Another one can be checked out by then. T3 Code can change the name that you passed.

1. Check that the work is safe. `git -C <worktree> status --short` prints nothing, and the commits are pushed or merged.
2. Stop the servers and other processes that the worker started.
3. Remove the worktree. Git refuses when it holds changes. Look at them before you use `--force`.

   ```sh
   git -C <project-folder> worktree remove <worktree>
   ```

4. Leave every branch in place, here and on `origin`. Name the worker's branch in your reply, so that the user can delete it.

The thread stays in the user's list. No command archives or deletes one.
