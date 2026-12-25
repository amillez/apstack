---
name: arena
description: "Spawn N parallel candidates at the same task, pick a base, graft the strongest parts of the losers into it. Use for /arena, 'arena this', 'throw it in the arena', or when one attempt at a non-trivial artifact would lock in the wrong shape."
disable-model-invocation: true
metadata:
  apstack-capabilities: subagent
---

# Arena

Run the start check before anything below, and before you open a playbook or read the project. Your first command is `grep -m1 '^  apstack-capabilities:' <this file>; ls ~/.config/apstack .apstack`, run on its own from the project root. A capability on that list with no file in either folder is missing. The user chooses the tool behind each capability (rules in [config.md](../setup-apstack/references/config.md)). Read those rules next, with the project's files in the same command, also run from the project root: `cat <config.md>; tail -n +1 .apstack/*.md`. Then ask the user about every missing file before any other work.

Open your task list with one entry per phase (Frame, Fan out, Cross-judge, Pick, Graft, Verify) before launching anything.

## Phase A: Frame

Every candidate gets the same prompt, so the prompt is the contract.

1. State the artifact each candidate is producing.
2. Derive the rubric, 3-6 concrete gradeable criteria for what success looks like on *this* task. It is the picker's tool in Phase D. Candidates only see the task.
3. Pick the runners from the `arena runners` rows of `models.md` in the configuration folder, one runner per row, in order. With no row, use three runners on `session`. A `session` runner runs on the model of the chat that starts it. If the `subagent` capability rejects a model, never pass it again. Use the closest available model of the same family or drop the seat, keep at least two runners, and say so. All models of one vendor are one family, except that the line of the model in the `escalation` row is a family of its own. A model's line is its full id up to the version number, after dropping a prefix that names a harness. For a short name, use the full id that the adapter or your harness's facts sheet gives for it. If neither gives one, the short name is of the same line as every full id that contains it. If fewer than two runners are left, add runners on `session` until there are two, unless the model of this chat was rejected. If there are still fewer than two and the work is generation-bound, repeat a runner that started until there are two. Otherwise, or if no runner started, stop and tell the user which models were rejected. Spawn more for multiple design directions, and repeat one model when the work is generation-bound, not judgment-sensitive. Pick each subagent's reasoning level per the Subagents section of the sibling `poteto-mode/SKILL.md`.
4. Give each candidate its own output location (a git worktree where possible, otherwise `/tmp/arena-<slug>/candidate-<n>/`), per the **separate-before-serializing-shared-state** principle skill.

## Phase B: Fan out

Spawn all N subagents in one message with the `subagent` capability, in the background and able to write, each with the task, the path to the shared grounding, its own output path, and instructions to produce the artifact and a short rationale naming the alternatives it considered and what it rejected.

If a candidate produces no output, proceed with N-1 and note the dropout.

## Phase C: Cross-judge

After all Phase B candidates complete, use the `subagent` capability to spawn one read-only judge from the `arena cross-judge pool` rows of `models.md`. The judge is never from the vendor of the model that this chat runs on, and two model families of one company are one vendor for that check, so use the first row whose `vendor` is another one. A `session` row never judges. If you do not know the parent's model, use the first real slug and say that the vendor check did not run. If a model is rejected, use the closest available model of the same family, as step 3 of Phase A defines it, then the next such row. If no row can judge, skip the judge. Say so in each of these cases. While you read in Phase D, the judge scores each candidate, by path label, on each rubric criterion and recommends a base.

## Phase D: Pick a base

Read every candidate end to end before picking. Score each against the rubric criterion by criterion, not on holistic feel, and compare with the cross-judge when Phase C ran one. Agreement on the base confirms the pick. Disagreement means one of you is biased or the rubric was ambiguous. Read both rationales before deciding.

Pick the base a future maintainer can extend most easily without breaking invariants. When two feel tied, prefer the cleaner boundary or smaller API, per the Laziness Protocol.

## Phase E: Graft

Walk each losing candidate once more for what is worth porting into the base, usually one or two things per candidate, not most of it. Fold each graft in by hand, per the **redesign-from-first-principles** principle skill, so the result stays coherent under one mental model. Don't paste mechanically.

If the candidates converge on one shape, that is strong agreement. Note it and ship the consensus shape. No graft is needed. If they wildly diverge, Phase A was under-specified. Reframe and re-run rather than averaging the divergence.

## Phase F: Verify

Verify the synthesized artifact like any other output, per the **prove-it-works** principle skill. If verification finds a problem the arena missed, either Phase A was wrong (re-frame and re-run) or a candidate caught it and you missed the graft (go back to Phase E). Don't paper over it.

## Outputs

One synthesized artifact, with a short synthesis note alongside naming the base and why, the cross-judge's verdict or that Phase C skipped the judge, each graft with its source candidate, what was rejected and why, any convergence or dropouts, and the verification result.
