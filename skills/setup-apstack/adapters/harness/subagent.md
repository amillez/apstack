# Subagents of your own harness

Status: unproven.

Start subagents with the tool that your harness gives you. There is nothing to install. The **Subagents** and **Models** sections of your harness's facts sheet name the tool, its fields, the models it takes, and its limits. Read both before the first start. The "Facts sheet" section of the `setup-apstack` skill's `references/config.md` says where the sheet is.

## Start an agent

1. Write the brief as the prompt. The agent sees only the brief, so give the goal, absolute paths, the limits, and what to report.
2. Pass the model and the effort from the role's row in the fields that the sheet names. For `session`, leave the model out. The agent then runs on the model of this chat.
3. If the sheet names no fast field, ignore `fast`. When the row says `yes`, say so once in your reply.
4. For a read-only agent, use the read-only form that the sheet names. Also write "do not edit files" in the brief, and check `git status` when the agent ends. The sheet says which tools the agent loses.
5. Name the folder to work in as an absolute path in the brief. The agent starts in the folder of this chat.
6. Run it in the background when you have other work to do. Wait for it when your next step needs its result.

To start several agents at once, make the calls in one message. The sheet gives the limit.

## Models

The models and their effort levels are the ones in the sheet. The tool runs no others, and it starts no other vendor's agent. When a row names a model that the tool cannot take, do not pass it. Run the agent on `session`, and say so in your reply.

## Results

The agent's last message is its report, and it comes back to this chat. Ask for a file when the report is long. Read the diff yourself before you trust the report.

## Check on, message, stop, and resume

Use the tools that the sheet names for each. If the harness cannot resume an agent that has ended, start a new one. Give it the first brief, everything you added later, and the earlier report.

The agents belong to this session. When it ends, they end.

## Agents that start agents

The sheet says whether an agent can start its own, and how deep that goes.
