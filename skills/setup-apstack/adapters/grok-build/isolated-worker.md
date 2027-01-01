# Isolated worker through Grok Build

Start the worker as a Grok Build cloud agent with the `grok` command. When the cloud cannot be used, run it in a local git worktree. Use this adapter in a chat of any harness. Commands are from Grok Build 2.x. If yours rejects a command or a flag, read the help of that command, with `grok <command> --help` or `grok cloud <command> --help`.

**Works when** `grok --version` prints a line that starts with `grok 2.`, and then `grok whoami` does not print `Not logged in`. Run them in that order. Version 1 has no `whoami` and no `cloud` command, so it takes the words as a prompt and starts an agent. These two checks are enough for the local worktree below. For the cloud, `grok cloud list --format text` must also succeed, the repository needs an `origin` remote, and the user's Grok Build account needs access to it and a plan with cloud agents.

## Where the worker runs

- **In the cloud** it runs on a machine of its own, and keeps running when the user's computer is off. It has a clone of the repository and what the user set up for cloud agents: the environment, its secrets, and its network access. It has no file, credential, or service of this machine.
- A file that exists only here does not reach it. Copy the text of each one it needs, such as a rules file, into the brief.
- Give it the location of the `store` only if `store.md` says that other machines can reach it. If not, have it send its records in its report, and write them yourself.
- When its machine dies, the commits it did not push are lost. Tell it to push early.

## Choose the model

```sh
grok models
```

- Pass the row's model with `--model`. Cloud agents run a part of this list only. When the worker starts on another model, stop using its result for this row and treat the row's model as rejected.
- For `session`, pass the model you run on when the list has it. When it does not, this adapter cannot run the row, so the model is rejected. Without `--model`, the cloud picks one.
- When the list lacks the row's model, the model is rejected. Do not pass it, and do not pick another one here. Follow the fallback rule of the skill you are running. If it has none, report the rejected model and stop. A worker that runs on `session` after a rejection never counts as the judge from another vendor.
- `grok cloud send` has no effort flag and no fast flag. When the row sets one, say once in your reply that the cloud ignored it.

## Start a worker

The worker starts from the branch that is checked out where you run the command. The command also pushes the uncommitted changes and untracked files of that folder to a temporary branch on `origin`. So start from a clean worktree and not from the user's folder.

1. Make a worktree on a new branch at the start commit. The first command prints `<new-branch>`, which ends with a random part so that two starts do not pick the same name. `<random-part>` is what follows `<name>-` in it. It alone names the worktree's folder, because a long branch name can be too long for a folder. Put that folder in the one that `worktree-root.md` names, or next to the repository when that file says `none`. The steps below call the folder `<worktree>`.

   ```sh
   id=$(uuidgen) && echo "<name>-$id"
   git worktree add -b <new-branch> <worktree-root>/<random-part> <start-commit>
   ```

2. Write the brief to a file. It stands alone. Tell a worker that may write to commit, to push its branch, and to report the branch, the last commit, and what it ran. Say whether it may open a pull request, because a cloud agent can. There is no read-only flag, so tell a read-only worker to change no files, branches, or remotes.
3. Start it from the worktree. `--push` puts the new branch on `origin`.

   ```sh
   cd <worktree> && grok cloud send --push --model <model> --format json -m "$(cat <brief.md>)"
   ```

Keep what it prints. `bcId` is the id, `url` is the link, and `branch` is the branch that the worker starts on. That is the temporary branch when the folder had changes. If the command says that the start failed but that the agent may exist, run `grok cloud list --format text` before you try again.

To start several workers, run the command once for each, from a worktree of its own. A worker can start subagents of its own.

## Get the result

```sh
grok cloud get <id> --format text
grok cloud transcript <id> --stdout
```

- Nothing tells this chat when the worker ends. Run `grok cloud get` again every few minutes while the status is `CREATING` or `RUNNING`. `FINISHED` means that the worker completed. After any other status, treat the run as failed, and do not take its last message as the report.
- `grok cloud get` prints the status, the model, and the link of a pull request. The model can be the one you asked for, so it does not prove which one ran. The branch and the changes can be empty although the worker pushed. The transcript is one JSON object per line, and its last message is the report. For a read-only worker, check that it pushed nothing.
- Check the branch itself before you trust the report. Run `git fetch` first.

## Check on, message, stop, and resume

`grok cloud get` and `grok cloud transcript` also work while the worker runs. No command sends it a message, stops it, or resumes it. The user can do that on the page behind the link. To go on without the user, start a new worker from the first one's branch. Give it the first brief, everything you added later, and the earlier report.

## Use a local worktree

Do this when the cloud cannot be used. In a chat of Grok Build itself, run the worker with `adapters/harness/isolated-worker.md`, but follow "Clean up" below and not the one there, so that no branch is deleted. In another chat, go on here. The worker runs on this machine, only while it is awake. It has the user's credentials, tools, and network. It can read any file here by its absolute path, such as a rules file or the `store`, so give those paths in the brief. Its worktree holds only tracked files, so installed packages and ignored files, such as `.env`, are missing. It shares ports, databases, and simulators with every other checkout.

Make the worktree as in step 1, and write the brief as in step 2. The start commit does not have to be pushed. Without an `origin` remote, tell the worker not to push. Then follow `adapters/grok-build/subagent.md` in the `setup-apstack` skill's folder, with `<worktree>` as `--cwd`, and name that folder in the brief too. It also says how to pass the effort, and how to wait, check on, stop, and resume. When the machine dies, the files and commits stay in the worktree.

## Clean up

1. Check that the work is safe. The commits are pushed or merged, and `git -C <worktree> status --short` prints nothing.
2. After a local worker, stop the servers and other processes that it started.
3. Remove the worktree. Look at what is there before you use `--force`.

   ```sh
   git worktree remove <worktree>
   ```

4. Leave every branch in place, here and on `origin`. In your reply, name `<new-branch>`, the temporary one if the start printed another `branch`, and any other that the worker reported, so that the user can delete them.
