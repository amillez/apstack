---
name: swarm
description: "Fan out N parallel workers, drain them, and return one report. Use for /swarm, 'swarm this', or parallel coverage, races, gauntlets, and exploration."
disable-model-invocation: true
metadata:
  apstack-capabilities: isolated-worker subagent
---

# Swarm

Run the start check before anything below, and before you open a playbook or read the project. Your first command is `grep -m1 '^  apstack-capabilities:' <this file>; ls ~/.config/apstack .apstack`, run on its own from the project root. A capability on that list with no file in either folder is missing. The user chooses the tool behind each capability (rules in [config.md](../setup-apstack/references/config.md)). Read those rules next, with the project's files in the same command, also run from the project root: `cat <config.md>; tail -n +1 .apstack/*.md`. Then ask the user about every missing file before any other work.

## Start

Open your task list with one entry per phase before launching anything.

1. Frame
2. Fan out
3. Aggregate
4. Report

## Phase A: Frame

1. State the done predicate and the artifact or report the swarm must return.
2. Choose the shape. Partition into slices, race N workers on identical briefs, or mix both. For a race or mixed shape, declare `first pass`, `rank all`, or `best-of` before spawning.
3. Pick the worker model from the `swarm workers` row of `models.md` in the configuration folder. With no row, or a row of `session`, the workers run on the model of the chat that starts them. If a model is rejected, never pass it again. Use the next model on this list that was not rejected, and say so: the row's model, the model of the chat that starts the workers, then the other available models of the chat model's family, closest first. Step 3 of the sibling `arena/SKILL.md` defines a family. When the list has no model left, stop. Tell the user which models were rejected and which are available, so they can change the `swarm workers` row. For a model race, name each arm's model up front. Pick each subagent's reasoning level for the job, per the Subagents section of the sibling `poteto-mode/SKILL.md`.
4. Give each worker its own writable output when it writes. When workers verify or measure commits, each brief names the exact SHAs. A measurement brief also names the method (sample count, what one sample is, order). The worker records both in its result.

## Phase B: Fan out

Spawn all N workers in one message with the `isolated-worker` capability, in the background and able to write, on the step 3 model. Use the `subagent` capability instead only when the worker needs access to something on the user's computer.

When a worker must start from a non-default pushed branch, pass that branch as the starting branch, the way the adapter says.

Every brief stands alone. Include the goal, scope, exact slice or race arm, how to verify, and what to report. Reports use `PASS`, `ISSUES`, or `BLOCKED` with evidence. A worker that can prove a defect reports `ISSUES` and lists every issue it can prove, not only the first.

If a worker drops out, proceed with N-1 and note it.

## Phase C: Aggregate

Read the terminal results. Drop a result that does not record the SHAs and method its brief names, and respawn that worker once. After a second miss, record a gap. A gap does not count as a pass. For coverage, every required slice needs a result. For a race, apply the selection rule declared up front. Use first pass, rank all, or best-of. Do not paste raw worker dumps.

## Phase D: Report

Return one consolidated in-chat report with a result table, issue one-liners, gaps or dropouts, and the race rule when used.
