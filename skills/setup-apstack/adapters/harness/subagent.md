# Subagents of your own harness

Ran a real task on 2026-12-21, in Claude Code: one subagent that wrote code in the background on its role's model and effort, and was resumed after the session restarted.
Not run yet: a read-only agent, several agents at once, a rejected model, a `session` row, and any model but Opus.

Start subagents with the tool that your harness gives you. **Works when** your harness's facts sheet has a **Subagents** section and you have the tool it names in this session.

The **Subagents** and **Models** sections of your harness's facts sheet name the tool, its fields, the models it takes, and its limits. Read both before the first start. The "Facts sheet" section of the `setup-apstack` skill's `references/config.md` says where the sheet is.

## Start an agent

1. Write the brief as the prompt. The agent sees only the brief, so give the goal, absolute paths, the limits, and what to report.
2. Pass the model and the effort from the role's row in the fields that the sheet names. When the row has no effort, leave that field out. For `session`, pass what the sheet says, so that it runs on the model of this chat. When the sheet says that you cannot pass a model here, as under a forced model, leave the model field out for every row, `session` included, and check which model ran.
3. If the sheet names no fast field, ignore `fast`. When the row says `yes`, say so once in your reply.
4. For a read-only agent, use the read-only form that the sheet names. Also write "change no files, branches, or remotes" in the brief, and check `git status` when the agent ends. The sheet says which tools the agent loses.
5. Name the folder to work in as an absolute path in the brief. The agent starts in the folder of this chat.
6. Run it in the background when you have other work to do. When your next step needs its result, wait the way that the sheet says.

To start several agents at once, make the calls in one message. The sheet gives the limit.

## Models

The sheet lists the names that the tool takes, their effort levels, and how to check which model and effort ran, and which settings override yours. The tool starts no other vendor's agent.

When the tool cannot run the row's model, or the check shows another model, the row's model is rejected. Do not pick another one here. Follow the fallback rule of the skill you are running. If it has none, report the rejected model and stop. An agent that runs on `session` after a rejection never counts as the judge from another vendor. When the check shows another effort, say so in your reply.

## Results

The agent's last message is its report, and it comes back to this chat. Ask for a file when the report is long. Read the diff yourself before you trust the report.

## Check on, message, stop, and resume

Use the tools that the sheet names for each. If the harness cannot resume an agent that has ended, start a new one. Give it the first brief, everything you added later, and the earlier report.

The agents stop when this session ends. The sheet says whether you can resume them after that. Check what a stopped agent had already done before you go on.

## Agents that start agents

The sheet says whether an agent can start its own, and how deep that goes.
