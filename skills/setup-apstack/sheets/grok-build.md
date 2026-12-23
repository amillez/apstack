# Grok Build facts sheet

`~/.grok` is the default home for everything below. When `GROK_HOME` is set, use that folder instead. This sheet is for Grok Build 2, where `grok --version` starts with `grok 2.`.

## Transcripts

- A session is a folder, `~/.grok/sessions/<project>/<session-id>/`. `<project>` is the absolute path of the working folder, URL-encoded. So `/home/you/app` is `%2Fhome%2Fyou%2Fapp`. A name over 255 bytes is a short name with a hash instead, and a `.cwd` file in that folder holds the path.
- The current session's id is in `$GROK_SESSION_ID` in every shell command you run. Find the folder with:

  ```sh
  ls -d ~/.grok/sessions/*/"$GROK_SESSION_ID"
  ```

- `chat_history.jsonl` holds the messages, one JSON object per line. `type` is `system`, `user`, `assistant`, `reasoning`, or `tool_result`. An `assistant` line has the text in `content` and the calls in `tool_calls`, each with a `name` and its `arguments` as a JSON string. A `tool_result` line answers the call with the same `tool_call_id`.
- A `user` line with `synthetic_reason` comes from Grok Build and not from the user. The user's own text is inside `<user_query>`.
- `updates.jsonl` holds the events, such as `subagent_spawned` and `subagent_finished`.
- `subagents/<id>/meta.json` in the session's folder names each subagent, its status, and its model. The subagent's own transcript is a session folder with that id, under the project folder of the path it worked in.
- When the folder is not there, print the session as Markdown with `grok export <session-id>`. `grok sessions list` prints the ids for the current folder.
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

- `~/.grok/sessions/` holds the transcripts, `~/.grok/worktrees/` the worktrees that Grok Build made, and `~/.grok/logs/` the logs. `grok du` prints the size of each folder.
- `~/.grok/memory-v2/` holds the user's saved memory.
- No command clears one project. `grok sessions list` prints the sessions of the current folder, and `grok sessions delete <session-id>` deletes one for good. Show the user the list first.
- For worktrees, run `grok worktree list`, then `grok worktree rm --dry-run <id>`. Run it again without `--dry-run` after the user agrees. It refuses a worktree with unsaved work.

## Subagents

The tool is `Task`, which some sessions call `spawn_subagent`. Agents run inside this session and share its permission mode. When the tool in your session names a field differently, use the name it gives.

| To set | Field |
| --- | --- |
| The brief | `prompt`, with a short `description` |
| An agent that can write | Leave `subagent_type` out |
| A read-only agent | No field. See Read-only. |
| The model | `model`, one of the names in the field's description |
| The effort | No field. See Effort. |
| Background | `run_in_background`. See Results for how to wait. |
| The folder | `cwd`, an absolute path |
| Its own worktree | `isolation: "worktree"` |

- **Effort.** An agent runs at the effort of this chat. When the role's row has another one, say so once in your reply.
- **Fast.** There is no field for it.
- **Read-only.** The brief is the only limit, and the agent keeps all its tools. When `subagent_type` offers a read-only agent from `.grok/agents/` or `~/.grok/agents/`, use that one. It loses the tools that its `tools` line leaves out.
- **Results.** A background agent's report arrives in a later turn. When your next step needs it, end your turn and go on when it arrives. With `run_in_background: false`, the report is the tool's result.
- **No questions.** A subagent cannot ask the user.
- **Several at once.** Put the calls in one message. The limit is 32 running agents, unless `max_concurrent` under `[subagents]` in `~/.grok/config.toml` sets another.
- **Check on.** Read the agent's session folder. See Transcripts.
- **Message.** `SendToAgent` with the agent's id. It is not there when the user turned agent messages off.
- **Stop.** `kill_command_or_subagent` with the agent's id.
- **Resume.** Start an agent with the ended one's id in `resume_from`. It keeps the history and the folder, and it gets a new id. It works only for an agent of this session that is no longer running.
- **After the session ends.** Running agents stop. The user runs `grok --resume <session-id>`, and you resume the agent by its id.
- **Agents that start agents.** An agent can, up to five levels below this chat, unless `max_depth` under `[subagents]` sets another limit.
- **Worktree place and cleanup.** `isolation: "worktree"` takes no start commit. To start elsewhere, make the first command of the brief `git switch -c <new-branch> <start-commit>`, or `git switch --detach <start-commit>` for a read-only agent. The result names the worktree's path. When it names none, the agent worked in the shared folder. The worktree is under `~/.grok/worktrees/<repository>/` and stays there after the agent ends. Remove it with `grok worktree rm <id>`.

## Models

`grok models` lists the names, and so does `/model` for the user. The list depends on the user's plan.

| `model` value | Vendor | Effort levels |
| --- | --- | --- |
| `grok-4.7` | xai | `low`, `medium`, `high`, `xhigh` |

- **Other vendors.** The list can hold models from Anthropic, Google, OpenAI, and others. The vendor is the company that made the model, and not xAI.
- **`session`.** Leave `model` out. The agent then runs on the model of this chat.
- **Overrides.** `[subagents.models]` in `~/.grok/config.toml` sets a model for one type of agent. `GROK_SUBAGENTS=0`, or `enabled = false` under `[subagents]`, takes the tool away.
- **Which model and effort ran.** Read them from the subagent's session folder.

  ```sh
  jq -r '"\(.current_model_id) \(.reasoning_effort)"' ~/.grok/sessions/*/<agent-id>/summary.json
  ```

## Suggested role table

These are the defaults at the `large` budget.

| role | model | effort | vendor | fast |
| --- | --- | --- | --- | --- |
| feature, refactoring | session | | | no |
| bug-fix | session | | | no |
| perf-issue | session | | | no |
| hillclimb | session | | | no |
| judgment and prose | session | | | no |
| arena runners | session | | | no |
| arena runners | session | | | no |
| arena runners | session | | | no |
| swarm workers | session | | | no |
| interrogate reviewers | session | | | no |
| interrogate reviewers | session | | | no |
| interrogate reviewers | session | | | no |

A subagent takes no effort here, so `session` is the honest value for a Grok model. When `grok models` lists models from other vendors, suggest one from a different vendor for the second and the third row of `arena runners` and of `interrogate reviewers`, and add a row for each to `arena cross-judge pool`. Without one, the pool has no judge from another vendor, so Arena skips the judge. When the user's `subagent.md` can pass an effort, suggest `grok-4.7` at `xhigh` for the first five rows and at `high` for the others.
