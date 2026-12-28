---
name: setup-apstack
description: Configure which tools apstack uses per capability, and which models it uses per role and at what reasoning budget. Detects your available models and writes the configuration folder that some apstack skills read. Use for /setup-apstack, "configure apstack", "configure apstack models", "apstack budget", or changing apstack's tool or model choices.
---

# Setup apstack

Write `~/.config/apstack/`, the configuration folder that sets apstack's tool per capability and model per role. Read [config.md](references/config.md) for the files and the rules that every skill follows to read them. Skip their start check, because this skill writes the files that the check looks for. List the user folder and the project folder. A file that exists is the user's choice, so keep it. Ask only about what is missing, or what the user wants to change. Change a file in the folder where it is. Write a new one to the user folder, unless the user wants it for this project alone. If another skill sent you here for the files it is missing, follow only the parts that write those files.

## Tools and values

1. **Facts sheet.** You know which harness you run in, so do not ask. If the search in config.md finds no sheet for it, write `sheets/<harness>.md`, with the harness's name in lowercase and hyphens. Use the sections of a sheet in this skill's `sheets/` folder. Check each fact on this machine or in the harness's documentation, and tell the user each one you could not check. Then look for skills that are there twice. Resolve the symlinks of this skill's folder, and list the names of the skill folders next to it. Look for each name in both the user and the project skill folders that the facts sheet names, because the setup that runs can itself be the user's copy. When a name is in both and the two resolve to different folders, one copy shadows the other, also when they hold the same files. Tell the user each such name, the folders that hold the two copies, and what the facts sheet says runs. The project's copy should win, so say so when the sheet says that it does not. Only warn. Change nothing, and ask no question about it.
2. **Capabilities.** Read [capabilities.md](references/capabilities.md). Show the user one table with a row per capability that has no file: what it is for, the choices, and the one you suggest. Suggest an adapter only when its **Works when** line holds in this session, and check that first. When it holds only somewhere else, show the adapter with what it needs. Ask the user to accept the table or change rows. Ask about `subagent` and `isolated-worker` first, and write those two files before step 1, which lists models through them. The choices are:
   - Each shipped adapter, at `adapters/*/<capability>.md` in this skill's folder. If the user picks it, copy it to `<capability>.md`.
   - One of the user's own skills. Look in the skill folders that your facts sheet names, and in the list of skills loaded in this session. Compare the skill with the capability's contract, and tell the user what it does not cover. If the user picks it, write `<capability>.md` with the path of the skill, what to pass, what comes back, and each gap.
   - `none`. Write the file with the single line `none`. A step that needs the capability is then skipped, or stops when the goal depends on it.
   - Leave it open. Write no file. The next skill that needs the capability asks again.
3. **Values.** Ask the user for the content of each of these files that is missing. If there is nothing to put in it, write the single line `none`.
   - `reviewer-bots.md`: the account name of each bot that reviews the user's pull requests, one per line. Ask the user for the names, and do not look them up in the user's accounts.
   - `worktree-root.md`: the absolute path of the folder that holds worktrees.
   - `cleanup-commands.md`: each extra command to run when the user cleans up a machine, one per line, with what it removes.

## Steps

### 1. Detect available models

Enumerate the model slugs you can pass to a subagent in this session, the way the adapters in `subagent.md` and `isolated-worker.md` say. That is the dependable source. If an adapter also gives a command that lists the user's entitled models, prefer it for completeness. If an adapter cannot list models, ask the user to paste the slugs they have access to, with the vendor and effort levels of each. Those are then the detected set for that adapter. Never write a real slug you have not confirmed is available. The value `session` is always valid even though it is not a detected slug. Note each slug's vendor and effort levels, and which adapter lists it. A role can run through either adapter, so prefer a slug that both accept.

### 2. Load current state

The default role-to-model mapping is the suggested role table in your harness's facts sheet, in the shape shown in step 5 below. If `models.md` already exists, read it and treat its `Budget` line and its role rows as the current choices. Otherwise start from those defaults. A row whose role is not in step 5, such as `hardest tasks`, `architect runners`, `reflect tooling`, or `why investigators`, is from a retired role. Drop it.

Every value in an existing `models.md` is the user's choice and stays, including every `session` value.

### 3. Budget, map, and confirm

**(a) Ask for a budget.** Ask the user with options rather than free text. Offer these three options with these exact labels, and name the current budget when `models.md` records one. With no `models.md`, say that `large` matches the skill defaults.

- `large — xhigh reasoning`
- `medium — high reasoning`
- `small — medium reasoning`

**(b) Apply it.** Build the working table from the skill defaults, and on a re-run keep every row the user has. Move its effort only when the budget changes. Each role has a target effort, which is its base effort moved by the budget. The base effort is `xhigh` for `feature, refactoring`, `bug-fix`, `perf-issue`, `hillclimb`, and `judgment and prose`, and `high` for the others. `large` keeps it, `medium` lowers it one step, and `small` lowers it two steps, on the ladder `xhigh` > `high` > `medium` > `low`. No role runs above `xhigh`, and a target at the bottom of the ladder stays there. Each budget label names where `xhigh` lands. In `arena runners`, `arena cross-judge pool`, and `interrogate reviewers`, a seat from a vendor other than the one behind `feature, refactoring` takes its own target, `xhigh` moved by the budget. Set the effort of every other real slug in the role, panel entries included, to the role's target. If the model has no levels, leave the effort empty. If it has levels but not this one, use its highest effort at or below the target, else mark the role as needing a choice. A `session` row does not change. So `medium` turns `xhigh` into `high` and `high` into `medium`, and `small` turns them into `medium` and `low`. Suggest `no` for `fast` in every row.

**(c) Show the roles and confirm.** Show every role with its model, effort, vendor, and `fast` value, marking any real slug not in the detected set as needing a choice. Also list each row step 2 dropped. Ask whether to accept as-is or change specific roles, offering the detected models at `xhigh` or below plus `session` (this role runs on the model of the chat that starts the agent) as the options. Ask the user with options rather than free text. For panel roles (arena runners, interrogate reviewers) the value is a list of rows, and one subagent runs per entry, `session` entries included, so the list length sets the count. `arena cross-judge pool` is also a list, but Arena runs one judge. It tries only values from a vendor other than the parent's, in list order, so order it by preference. Two model families of one company are one vendor. A `session` row never judges, so do not offer `session` there. `swarm workers` is the default model for every worker unless a race or comparison assigns another model per arm. `escalation` runs only when the user names it, or after two failed runs of the same brief on the role's own row.

### 4. Validate

Check the final rows, after the user's last change. Every real slug written must be in the detected set, with that effort level, and at `xhigh` or below. A slug with no levels takes an empty effort. Set each row's vendor from its final slug. When only one of `subagent.md` and `isolated-worker.md` can run a row, tell the user that the other will reject it. `session` always passes. Look for each override that your harness's facts sheet names. When one keeps a row from running as written, a `session` row included, tell the user which row and which override. If a chosen real slug or its effort is not available, stop and ask again.

### 5. Write the role table

Write `models.md` with a `Budget` line that names the chosen size, and one row per role or panel seat, using the same labels poteto-mode uses. Overwrite the whole file so re-runs stay idempotent. In the shape below, `model-a` is the main coding model, `model-b` is another model family, and `model-c` is from another vendor. A seat with no detected model for it is `session`, except in `arena cross-judge pool`, where you leave the row out. Shape:

```
Budget: large

| role | model | effort | vendor | fast |
| --- | --- | --- | --- | --- |
| feature, refactoring | model-a | xhigh | vendor-a | no |
| bug-fix | model-a | xhigh | vendor-a | no |
| perf-issue | model-a | xhigh | vendor-a | no |
| hillclimb | model-a | xhigh | vendor-a | no |
| judgment and prose | model-a | xhigh | vendor-a | no |
| arena runners | model-b | high | vendor-a | no |
| arena runners | model-a | high | vendor-a | no |
| arena runners | model-c | xhigh | vendor-b | no |
| arena cross-judge pool | model-a | high | vendor-a | no |
| arena cross-judge pool | model-c | xhigh | vendor-b | no |
| swarm workers | model-a | high | vendor-a | no |
| interrogate reviewers | model-b | high | vendor-a | no |
| interrogate reviewers | model-a | high | vendor-a | no |
| interrogate reviewers | model-c | xhigh | vendor-b | no |
| escalation | model-b | high | vendor-a | no |
```

### 6. Confirm

Tell the user which files were written, and that each apstack skill that reads them does so from its next run. Re-running this skill updates them.

### 7. Offer a verification skill (optional)

Check whether the project has a way to drive the real app for proof (a `verify-*` skill, or an existing harness). If not, offer once: "want a project-local verification skill, so agents can drive the app the way a user does and prove changes work? I can generate one with /create-verification-skill." On yes, read the sibling `create-verification-skill/SKILL.md` and follow it. On no, move on without pushing.

### 8. Offer a formal verification skill (optional)

Check whether the project already has a formal verification skill (a project skill that runs a model checker, a proof, or another verifier against the code). If not, offer once: "want a formal verification skill, so agents can prove a key property of your code holds in every case in scope, not only the cases tests reach? I can generate one with /create-formal-verification-skill." On yes, read the sibling `create-formal-verification-skill/SKILL.md` and follow it. On no, move on without pushing.
