# Isolated worker in a local git worktree

Status: unproven.

Run the worker as a subagent of your own harness, in its own git worktree on this machine. Use this adapter when no other host is available.

**Works when** the project is a git repository, your harness's facts sheet has a **Subagents** section, and you have the tool it names in this session.

The **Subagents** and **Models** sections of your harness's facts sheet name the tool, its fields, and the models it takes. The "Facts sheet" section of the `setup-apstack` skill's `references/config.md` says where the sheet is.

## What the worker shares

- It runs on this machine, only while the machine is awake and this session is open.
- It has the user's credentials, tools, and network. It can read any file here by its absolute path, such as a rules file or the `store`. Give those paths in the brief.
- Its worktree holds only tracked files. Installed packages and ignored files, such as `.env`, are missing. Say in the brief how to get what it needs.
- It shares ports, databases, simulators, and the repository's branches with every other checkout. Give each worker its own port, branch, and data.

## Start a worker

1. Choose the start commit, and check it with `git rev-parse <branch-or-commit>`. If it is on a remote, run `git fetch` first. Nothing has to be pushed, because the worktree shares this repository. Uncommitted changes do not come along, so commit what the worker needs.

2. Create the worktree on a new branch. Put it in the folder that `worktree-root.md` names. When that file says `none`, use a folder next to the repository.

   ```sh
   git worktree add -b <new-branch> <worktree-root>/<name> <start-commit>
   ```

3. Start a subagent with the brief as its prompt. Pass the model and the effort from the role's row in the fields that the sheet names. When the row has no effort, leave that field out. For `session`, pass what the sheet says, so that it runs on the model of this chat. When the sheet says that you cannot pass a model here, as under a forced model, leave the model field out for every row, `session` included, and check which model ran. If the sheet names no fast field, ignore `fast`, and say so once in your reply when the row says `yes`. Run it in the background when you have other work to do. When your next step needs its result, wait the way that the sheet says.
4. The worker sees only the brief. Give the goal, the limits, the worktree's absolute path, and the branch. Tell it to do all of these:
   - Change files and run project commands only in that folder. It may read what the brief names outside it, such as the rules, the configuration, and the `store`, and write its own records to the `store`. Its shell can start in another one, so each command starts with `cd <worktree>` or uses `git -C <worktree>`.
   - Report what it ran.
   - If it may write, commit, push the branch if the repository has a remote, and report the branch and the last commit.
   - If it is read-only, change no files, branches, or remotes.

For a read-only worker, also use the read-only form that the sheet names. The sheet says which tools it loses. When it ends, check that `git -C <worktree> status --short` prints nothing and that `git -C <worktree> rev-parse HEAD` is still the start commit.

To start several workers, give each one its own worktree and branch, and start them in one message. The sheet gives the limit. It also says whether a worker can start agents of its own.

## Use the harness's own worktree option

Use it when your harness blocks writes outside the project folder and its sheet names such an option. The harness makes the worktree when the worker starts, so skip step 2 and leave the folder and the branch out of the brief. Tell the worker to do these instead:

- Work in the folder it starts in. Move to the start commit first, the way that the sheet says, and check it with `git rev-parse HEAD`.
- Report the folder from `git rev-parse --show-toplevel`, the branch, the last commit, and the output of `git status --short`.

The harness may delete a worktree with no changes when the worker ends. Then you have only the report to check, and the next task needs a new worker.

## Models

The sheet lists the names that the tool takes, their effort levels, and how to check which model and effort ran, and which settings override yours. The tool starts no other vendor's agent.

When the tool cannot run the row's model, or the check shows another model, the row's model is rejected. Do not pick another one here. Follow the fallback rule of the skill you are running. If it has none, report the rejected model and stop. A worker that runs on `session` after a rejection never counts as the judge from another vendor. When the check shows another effort, say so in your reply.

## Follow the worker

- Read its state from git: `git -C <worktree> status --short` and `git -C <worktree> log --oneline <start-commit>..`.
- Message, stop, or resume it with the tools that the sheet names. If the harness cannot resume it, start a new subagent in the same worktree with the first brief and the earlier report.
- The report comes back to this chat as the subagent's last message. Check the branch itself before you trust it.

When the machine or the session dies, the worker stops. Its files and commits stay in the worktree, and a command may be half done. Look at them first. The sheet says whether you can resume the worker after that.

## Clean up

1. Check that the work is safe. `git -C <worktree> status --short` prints nothing, and the commits are pushed or merged.
2. Stop the servers and other processes that the worker started.
3. Remove the worktree. Git refuses when it holds changes. Look at them before you use `--force`.

   ```sh
   git worktree remove <worktree>
   ```

4. Delete the branch only when it is merged, with `git branch -d <new-branch>`.
