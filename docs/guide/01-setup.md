# Set up apstack

In this page you install the skills, pick which tools and models apstack uses, and run your first task. Setup is one command plus a short conversation.

## Install the skills

In a terminal, run:

```text
npx skills add amillez/apstack --skill '*' -g
```

The installer asks how to install, then lists each skill it installed.

It puts every skill in `~/.agents/skills/`. If your harness, the tool that runs your agent, reads another folder, the installer links them from there. Take them all, because the skills read each other. Leave out `-g` to install into one project, which also leaves a `skills-lock.json` there. In your own terminal, the installer can show a list of agents to choose from, and saves your choice outside the project, by default in `~/.agents/.skill-lock.json`. It can also ask whether to install into the project or globally when you leave out `-g`, and after the install, whether to install the skill `find-skills` globally. To update, run the same command again. This guide writes a skill's name as `/setup-apstack`. Type it the way your harness calls a skill by name.

## Pick your tools and models

Run:

```text
/setup-apstack
```

[`/setup-apstack`](../../skills/setup-apstack/SKILL.md) shows you each capability, such as `forge` for pull requests or `drive-ui` for using an app, and asks which tool you want behind it. Then it detects the models you have access to, asks for a reasoning budget, shows you each role (code delegates, judgment, the review panels), and asks what you want. Answer the questions. It writes `~/.config/apstack/`, a small folder some apstack skills read. A file in a project's `.apstack/` replaces the one of the same name there.

The defaults are the same as the `large` budget. Code, prose, and judgment run on your main coding model at `xhigh` reasoning, and the review panels and swarm workers run at `high`. No role runs above `xhigh`. Outside a review panel, the `escalation` role runs only when you name it for a task or after two runs of the same brief on the role's own model fail their check. `medium` lowers each role one level and `small` lowers it two, and both spend fewer tokens.

You only override what you care about. A role with no row in `models.md` runs on the model of your chat. To restore a default, delete that role's row and run `/setup-apstack` again. A rerun keeps every row you have, so when a default changes, your table still pins the old one until you do that. To drop a pin, delete that role's row or the file first.

You might be wondering what happens if you don't want to pin a model. Set a role to `session`, so the subagent runs on the model of the chat that starts it. `session` is not a model slug. For a panel role the value is a list of rows, and one subagent runs per entry, so the list length sets the panel size. Setup also configures `swarm workers`, the default model for every `/swarm` worker unless a race names a model for each arm.

## Accept the verification offers, or don't

At the end of setup, `/setup-apstack` looks for a way to prove app behavior in your project, either a `verify-*` skill or an existing harness. If it finds neither, it offers once to generate one with [`/create-verification-skill`](../../skills/create-verification-skill/SKILL.md).

Say yes and it writes `.agents/skills/verify-<app>/`, a project-local skill that teaches agents to drive your app the way a user does. It proves the skill works once before handing it over. Say no and setup moves on. You can run `/create-verification-skill` yourself any time. [Verify and ship](./06-verify-and-ship.md#create-a-project-verification-skill) covers it in depth.

If you're new to apstack, say yes. An agent that can check its own work keeps going until the check passes. An agent that can't hands every result back to you to check by hand. Of everything in this guide, the verification skill pays off the most.

Then setup offers once to generate a formal verification skill with [`/create-formal-verification-skill`](../../skills/create-formal-verification-skill/SKILL.md), unless the project already has one. Tests check the cases someone thought to write. A formal verification skill checks one key property of your code, such as "a job never runs twice at once", in every case within a stated scope. Say yes when your code has concurrency, retries, a state machine, or a parser, where a bug is costly and tests rarely reach the case that breaks. Otherwise say no, and run it later if that changes. [Verify and ship](./06-verify-and-ship.md#prove-a-property-with-a-formal-verification-skill) covers it.

After setup, you don't need a new chat. Each apstack skill that reads the folder does so from its next run.

## Keep the cost in check

apstack spends extra tokens on subagents and review panels. That's the price of the rigor. To spend fewer:

- Rerun `/setup-apstack` and pick a smaller reasoning budget or cheaper models. A strong model in the main chat with cheaper, faster models in the code roles is a good split.
- Set a role to `session` so it runs on the chat's own model.
- Shorten a panel list. Each entry runs one subagent.
- Save `/poteto-mode` for work that needs rigor. A small, obvious edit doesn't.

## Run your first task

Pick something real but small, and describe it the way you'd describe it to a colleague:

```text
/poteto-mode add a --json flag to this command. text output stays byte-identical. verify both.
```

Watch the task list. Its first items are the matched playbook's steps copied in, the Feature playbook for this prompt.

From here you can type normal follow-ups. To keep `/poteto-mode` on for the whole chat, use your harness's own way to keep a skill on, if it has one. The skill then stays in context on every turn until you turn it off. Otherwise, start each new task with `/poteto-mode`. Typing it attaches the skill to one message, and it fades as the chat moves on.

Next: [Route work through `/poteto-mode`](./02-poteto-mode.md).
