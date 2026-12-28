---
name: how
description: "Use for \"how does X work\", code walkthroughs before changing something, and placement / ownership / layering questions (\"where should this live\", \"which package owns this\", \"is this the right layer\"). Explains subsystem architecture, runtime flow, onboarding mental models. Use why for motivation."
disable-model-invocation: true
metadata:
  apstack-capabilities: subagent
---

# How

Run the start check before anything below, and before you open a playbook or read the project. Your first command is `grep -m1 '^  apstack-capabilities:' <this file>; ls ~/.config/apstack .apstack`, run on its own from the project root. A capability on that list with no file in either folder is missing. The user chooses the tool behind each capability (rules in [config.md](../setup-apstack/references/config.md)). Read those rules next, with the project's files in the same command, also run from the project root: `cat <config.md>; tail -n +1 .apstack/*.md`. Then ask the user about every missing file before any other work.

Explore the codebase to answer "how does X work?" questions.

If the scope is ambiguous, state your interpretation and explore. The user can redirect.

## 1. Explain

Use the `subagent` capability to start one read-only subagent that explores and explains in one pass. Give it the user's question and this brief:

> You are writing an architectural explanation for a senior engineer. Explore the codebase and write an explanation that a senior engineer unfamiliar with this area could read and walk away with a solid mental model. They should understand the architecture well enough to start working in it confidently. You have read-only access to the codebase.

## 2. Present

Present the subagent's output. Light edits for clarity or context from the conversation are fine. Do not substantially rewrite it.
