# Configuration rules

apstack names no tool. The user's choice of tools, models, and paths lives in a configuration folder. Follow these rules in every skill that uses it.

## Folders

- The user folder is `~/.config/apstack/`.
- The project folder is `<project root>/.apstack/`, inside the project you work in. `~/.apstack/` is not a configuration folder. A project file replaces the whole user file of the same name.

| File | Content |
| --- | --- |
| `<capability>.md` | How to use the tool that the user chose for one capability |
| `models.md` | The model for each role |
| `reviewer-bots.md` | The accounts of reviewer bots |
| `worktree-root.md` | The folder that holds worktrees |
| `cleanup-commands.md` | Extra cleanup commands |
| `sheets/<harness>.md` | Facts about one harness |

## Start check

Do this check before any other work on the task. Do it before you read the project, run its tests, or open a playbook. `setup-apstack` writes these files, so it skips this check.

1. Open the skill's own `SKILL.md` on disk and read the frontmatter line that starts with two spaces and `apstack-capabilities:`. The start check's first command prints it. That is the list of capabilities the skill uses. Your harness may have left the frontmatter out of the text it gave you.
2. List both folders once. A file is missing when a capability on the list has no `<capability>.md` in either folder.
3. If a file is missing, apply the next section now, and wait for the answer before you go on.

The command that prints these rules also prints the project's files, so that no `cd` comes between. Use what it printed. Read a user file only when a step first uses it and the project has no file of that name. If a step needs a value file or a facts sheet that is missing, apply the next section then.

## A file is missing

Ask the user one question that covers every missing file. Ask even when you expect that no step will need the file, because the answer is saved for every later run. For each file, offer two answers:

- Set it up now. Read the sibling `setup-apstack/SKILL.md` and follow it for that file.
- Skip it from now on. Write the file in the user folder with the single line `none`.

If your question tool returns before the user has answered, end your turn after the question.

If you have nobody to ask, as in a subagent or an isolated worker, treat the file as `none` and do not write it. Put this line in your report, even when no step needed the file: ``Missing: the `<name>` capability has no file.``

## A file says `none`

A file says `none` when `none` is its first nonblank line. Decide whether the user's goal still holds without the step that needs the file:

- It holds. Skip the step and put this line in your reply, word for word and alone on its line: ``Skipped: <step>. The `<name>` capability is `none`.``
- It does not hold. Stop, and offer to configure the capability.

For example, opening a pull request is optional when the goal is the change itself. It is required when the user asked for a pull request.

When you write a brief for a `subagent` or an `isolated-worker`, list in it the capabilities on the skill's own list that are `none`, and tell the helper not to use them.

## Models

`models.md` holds a `Budget: <large|medium|small>` line and one table:

```
Budget: large

| role | model | effort | vendor | fast |
| --- | --- | --- | --- | --- |
| feature, refactoring | model-a | xhigh | vendor-a | no |
| swarm workers | model-a | high | vendor-a | no |
| arena runners | model-a | high | vendor-a | no |
| arena runners | model-b | xhigh | vendor-b | no |
| judgment and prose | session | | | no |
| escalation | model-c | high | vendor-a | no |
```

The roles are `feature, refactoring`, `bug-fix`, `perf-issue`, `hillclimb`, `judgment and prose`, `arena runners`, `arena cross-judge pool`, `swarm workers`, `interrogate reviewers`, and `escalation`.

- A panel role has one row per seat, in order. The panel roles are `arena runners`, `arena cross-judge pool`, and `interrogate reviewers`.
- `session` means the model of the chat that starts the agent.
- A role with no row runs on `session`. So does every role when `models.md` is `none`. Say so once in your reply.
- With no row, `arena runners` and `interrogate reviewers` have three seats, all on `session`, unless the skill asks for another number.
- `session` never judges. When `arena cross-judge pool` has no row that can judge, skip the judge and say so.
- `escalation` runs only when the user names it, or after two failed runs of the same brief on the role's own row.
- Pass the effort through unchanged, and leave it out when the row has none. When a skill raises or lowers it for a job, use the levels that the adapter lists for that model. If the adapter lists none, keep the row's effort. When the skill you run caps the effort, a row above the cap runs at the cap.
- When an agent runs on a model or an effort that differs from its row, say so in your reply.
- `fast` is `yes` or `no`.

## Facts sheet

A facts sheet says where your harness keeps transcripts and skills, how the user types a skill's name, how a skill is marked slash-only, and where app data lives. Use the first `sheets/<harness>.md` that exists for the harness you run in:

1. The project folder.
2. The user folder.
3. The `sheets/` folder of the sibling `setup-apstack` skill.

In the text of a skill, `/<skill>` is the general form. When you tell the user what to type, write the form that your facts sheet gives.
