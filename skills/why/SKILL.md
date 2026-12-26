---
name: why
description: "Use for 'why does X work this way', 'why we picked Y', design rationale, regressions, postmortems, or data-backed thresholds. Returns a cited read on decisions and tradeoffs. Use how for runtime behavior."
disable-model-invocation: true
metadata:
  apstack-capabilities: forge
---

# Why

Run the start check before anything below, and before you open a playbook or read the project. Your first command is `grep -m1 '^  apstack-capabilities:' <this file>; ls ~/.config/apstack .apstack`, run on its own from the project root. A capability on that list with no file in either folder is missing. The user chooses the tool behind each capability (rules in [config.md](../setup-apstack/references/config.md)). Read those rules next, with the project's files in the same command, also run from the project root: `cat <config.md>; tail -n +1 .apstack/*.md`. Then ask the user about every missing file before any other work.

Answer from the record, not the code: read the commits and, with the `forge` capability, the PR discussions that introduced the target and each later change, and other sources if the trail is thin. If the capability is `none`, skip the PR discussions and answer from the rest of the record. Cite what the authors wrote, mark your own inferences as inferences, and say what the record does not answer.
