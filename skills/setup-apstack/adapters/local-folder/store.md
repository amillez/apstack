# Store in a folder on this machine

**Works when** `d=~/.local/state/apstack; until [ -e "$d" ] || [ -L "$d" ]; do d=$(dirname "$d"); done; [ -d "$d" ] && [ -w "$d" ] && [ -x "$d" ]` succeeds. It creates nothing, and tests the last part of that path that exists. The store needs no other tool.

The records are plain files under the user's home folder, so they stay when a git worktree is removed. If a folder on that path is a link, they are where it leads.

## Find the folder

Each project has one folder, and each run has its own folder in it: `~/.local/state/apstack/<project>/<run>/`. This prints the project's folder, and prints the same one in every git worktree of the project:

```sh
root=$(unset GIT_DIR GIT_COMMON_DIR GIT_WORK_TREE; git worktree list --porcelain 2>/dev/null | sed -n '1s/^worktree //p'); root=${root:-$PWD}
echo "$HOME/.local/state/apstack/$(basename "$root" | tr -c 'A-Za-z0-9\n' '-')-$(printf %s "$root" | cksum | cut -d ' ' -f 1)"
```

- **You start a run.** Name it for the day and the task, such as `<YYYY-MM-DD>-convert-callers`. Run `mkdir -p <project folder>`, then `mkdir <project folder>/<run>`. If the second command says that the folder exists, pick another name.
- **You take over a run.** `ls -lt <project folder>` lists the runs, the newest first. Read the one that fits the task with `tail -n +1 <project folder>/<run>/*`. Another clone of the repository has another folder, and so does a project that moved. If you find no run, look in the other folders of `~/.local/state/apstack/`.
- **You work for a coordinator.** Use the run folder that your brief names.

## Write and read

Each agent writes only its own files and reads all of them, because two agents that write to one file can lose each other's text. Start the file name with the agent's name, then say what it holds. So `root-decisions.tsv` is the decision trail of the coordinator, and `root-agents.tsv` has one row for each agent that it started, with the id, the state, and the expected runtime. An agent that takes over reads the old files and writes new ones under a name of its own, such as `root-2`.

Write with your file tool or the shell. `ls -lt <run folder>` lists the records, and `tail -n +1 <run folder>/*` prints them.

## Who can reach it

- **Agents on this machine** can, when their sandbox and the permissions of the folders let them. Give each one the absolute path of the run folder and its name for the files in its brief.
- **Agents on another machine cannot.** Have each one send its records in its report, and write them to a file with that agent's name yourself.
- **Other readers.** The same holds for every other program that the user runs, and for other users of this machine.

## How long it lasts

The records outlast the session and a restart of the machine. There is no second copy. Nothing removes them on its own, so name the run folder in your last reply, and the user deletes it when nobody needs it. Delete one yourself only when the user asks.
