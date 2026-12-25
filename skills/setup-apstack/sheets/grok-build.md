# Grok Build facts sheet

`~/.grok` is the default home for everything below. When `GROK_HOME` is set, use that folder instead. This sheet is for Grok Build 2, where `grok --version` starts with `grok 2.`.

## Transcripts

- A session's transcript is `~/.grok/agent-host/projects/<project>/agent-transcripts/<session-id>/<session-id>.jsonl`. `<project>` is the absolute path of the working folder, with each `/` as `-` and without the first one. So `/home/you/app` is `home-you-app`.
- The current session's id is in `$GROK_SESSION_ID` in every shell command you run. Find the transcript with:

  ```sh
  ls ~/.grok/agent-host/projects/*/agent-transcripts/"$GROK_SESSION_ID"/"$GROK_SESSION_ID".jsonl
  ```

- Each line is one JSON object with a `role`, `user` or `assistant`, and a `message`. `message.content` is a list of `text` blocks and `tool_use` blocks. A call has a `name` and its `input`. For `CallDynamicTool`, the real tool is in `input.toolName` and its fields are in `input.arguments`.
- The user's own text is inside `<user_query>`. After a background agent ends, Grok Build adds a `user` line of its own, which has only a `<timestamp>` or starts with "Perform any necessary follow-up actions".
- The transcript has no tool results and no model. They are in the session's database, `~/.grok/agent-host/sessions/<session-id>/session.sqlite`. This prints the tool results, one JSON object per line:

  ```sh
  sqlite3 "file:$HOME/.grok/agent-host/sessions/<session-id>/session.sqlite?mode=ro" "select cast(value as text) from cursorDiskKV where cast(value as text) like '{\"role\":\"tool\"%'"
  ```

- A subagent's transcript is `subagents/<agent-id>.jsonl` in the folder of the session that started it. Its last line has the type `turn_ended` and the `status`, with the `error` when it failed.
- `grok export <session-id>` prints a session as Markdown, and `grok sessions list` prints the ids for the current folder. Sessions from version 1 are in `~/.grok/sessions/`.
- A git worktree has its own project folder, because its path differs. Read only the folders of the current repository and its worktrees. The others hold private chats from other projects.

## Skill folders

| Scope | Folders, the first one wins |
| --- | --- |
| Project | `.grok/skills/`, `.agents/skills/`, `.claude/skills/`, `.cursor/skills/` in the working folder, then the same four in each folder above it, up to the root of the repository |
| User | `~/.grok/skills/`, `~/.agents/skills/`, `~/.claude/skills/`, `~/.cursor/skills/` |
| Added | The `paths` under `[skills]` in `~/.grok/config.toml` |
| Plugin | `<plugin>/skills/` |

- When the same name is in both the project and a user folder, the project copy runs. When it is in two user folders, the copy in the earlier one runs. A plugin skill never clashes, because its name starts with the plugin's name.
- When a step names the user skill folder, look in all four user folders.
- Project skills load only in a folder that the user trusts. `grok inspect --json` prints `projectTrusted`, and each skill that Grok Build found with its path.
- Your skill list shows the path of each skill that this session loaded, except slash-only skills. In a file that later sessions read, name a skill by its absolute path.
- To read a sibling skill, use the folder of the copy that is running.
- To install skills into one project, pass `-a grok` to `npx skills add`. They go to `.grok/skills/`.

## Slash-only skills

- `disable-model-invocation: true` in the frontmatter marks a skill as slash-only. You do not see such a skill in your skill list.
- To follow one from another skill, read its `SKILL.md` as a file.

## How the user types a skill's name

- `/<name>`, and `/<plugin>:<name>` for a plugin skill. When a built-in command has the same name, it is `/user:<name>` for a user skill, `/local:<name>` for one in the working folder, and `/repo:<name>` for one in a folder above it. Text after the name is the skill's input.
- A skill that runs this way arrives without its frontmatter. Read the `SKILL.md` on disk when you need a frontmatter field.

## App data

- `~/.grok/agent-host/` holds the transcripts and the sessions, `~/.grok/sessions/` the sessions from version 1, `~/.grok/worktrees/` the worktrees that Grok Build made, and `~/.grok/logs/` the logs. `grok du` prints the size of each folder.
- `~/.grok/memory-v2/` holds the user's saved memory. When memory is on, all worktrees of a repository share one memory, Grok Build adds to it on its own, and its index is in your opening context. A fact from memory can come from another worktree, so check it against the files in your folder, which win. `GROK_MEMORY=0` in the environment, or `grok --no-memory`, turns memory off for one process.
- No command clears one project. `grok sessions list` prints the sessions of the current folder, and `grok sessions delete <session-id>` deletes one for good. Show the user the list first.
- For worktrees, run `grok worktree list`, then `grok worktree rm --dry-run <id>`. Run it again without `--dry-run` after the user agrees. It refuses a worktree with unsaved work.

## Subagents

The tool is `Task`. When it is not among your direct tools, get its fields with `GetDynamicTools`, and call it with `CallDynamicTool`, both with the namespace `cursor`. Agents run inside this session and share its permission mode.

| To set | Field |
| --- | --- |
| The brief | `prompt`, with a short `description` |
| An agent that can write | `subagent_type: "generalPurpose"` |
| A read-only agent | No field. See Read-only. |
| The model and the effort | `model`, one name for both. See Models. |
| Background | `run_in_background`. See Results for how to wait. |

- **When you may set a model.** The tool asks for a request from the user. The user's role table is that request.
- **Fast.** There is no field for it.
- **Read-only.** The brief is the only limit, and the agent keeps all its tools. When `subagent_type` offers a read-only agent from `.grok/agents/` or `~/.grok/agents/`, use that one, and pass `model` too. It has only the tools that its `tools` line names. Without `model`, it runs on the model in its file, and a name without an effort there, such as `grok-4.7`, turns fast on.
- **Results.** A background agent's report arrives in a later turn. When your next step needs it, end your turn and go on when it arrives. With `run_in_background: false`, the report is the tool's result.
- **No questions.** A subagent cannot ask the user.
- **Several at once.** Put the calls in one message. The limit is 32 running agents, unless `max_concurrent` under `[subagents]` in `~/.grok/config.toml` sets another.
- **Check on.** Read the agent's transcript. See Transcripts.
- **Message.** `SendToAgent` with the agent's id in `agent_id` and the text in `message`. It is not there when the user turned agent messages off.
- **Stop.** There is no stop tool. Call `Task` with the agent's id in `resume`, `interrupt: true`, and a prompt that tells it to stop.
- **Resume.** Call `Task` with the ended agent's id in `resume`, and leave `model` out. It keeps its history, its model, and its id.
- **After the session ends.** Running agents stop. The user runs `grok --resume <session-id>`, and you resume the agent by its id.
- **Agents that start agents.** An agent can, up to five levels below this chat, unless `max_depth` under `[subagents]` sets another limit.
- **Folder.** Agents start in the folder of this chat. The tool ignores `cwd` without an error. Give absolute paths.
- **Worktree.** There is no worktree option, so make the worktree yourself. The tool ignores `isolation` without an error, and the agent then works in the shared folder. It refuses the type `best-of-n-runner`, although its description names it.

## Models

The names that `model` takes are in `<available_subagent_models>` at the start of this chat. Most end in the effort, so `grok-4.7` at `high` is `grok-4.7-high`. The tool refuses a name that is not in the list, such as `grok-4.7` alone. `grok models` prints the names without the effort.

| Row's model | Vendor | Effort levels |
| --- | --- | --- |
| `grok-4.7` | xai | `low`, `medium`, `high`, `xhigh` |

- **Other vendors.** The list also has models from `anthropic`, `openai`, `google`, and others. The vendor is the company that made the model, and not xAI. Some names have more in them, such as `claude-haiku-5-5-thinking-high`, so copy the name from the list.
- **Not in the user's plan.** The list does not say which models the plan includes. An agent on one that it does not include starts, and then ends with an error that says so. Treat that model as rejected.
- **`session`.** Leave `model` out. The agent then runs on the model and the effort of this chat.
- **Overrides.** `[subagents.models]` in `~/.grok/config.toml` sets a model for one type of agent. `GROK_SUBAGENTS=0`, or `enabled = false` under `[subagents]`, takes the tool away.
- **Which model and effort ran.** Read both from the agent's database. The name in `modelId` ends in the effort. It also shows for an agent that failed, so check the agent's last line too.

  ```sh
  sqlite3 "file:$HOME/.grok/agent-host/sessions/<agent-id>/session.sqlite?mode=ro" "select value from ItemTable where key='agentHost:turnModel'"
  ```

## Suggested role table

These are the defaults at the `large` budget.

| role | model | effort | vendor | fast |
| --- | --- | --- | --- | --- |
| feature, refactoring | grok-4.7 | xhigh | xai | no |
| bug-fix | grok-4.7 | xhigh | xai | no |
| perf-issue | grok-4.7 | xhigh | xai | no |
| hillclimb | grok-4.7 | xhigh | xai | no |
| judgment and prose | grok-4.7 | xhigh | xai | no |
| arena runners | grok-4.7 | high | xai | no |
| arena runners | session | | | no |
| arena runners | session | | | no |
| arena cross-judge pool | grok-4.7 | high | xai | no |
| swarm workers | grok-4.7 | high | xai | no |
| interrogate reviewers | grok-4.7 | high | xai | no |
| interrogate reviewers | session | | | no |
| interrogate reviewers | session | | | no |
| escalation | session | | | no |

The `session` rows are the seats that upstream gives to another model family or to another vendor's model. Ask the user which other models of the list their plan includes. Suggest one from another vendor at `xhigh` for the last seat of `arena runners` and of `interrogate reviewers`, and add a row for it to `arena cross-judge pool`. Without one, the pool has no judge from another vendor, so Arena skips the judge.
