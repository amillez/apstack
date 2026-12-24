# Codex facts sheet

`~/.codex` is the default home for everything below. When `CODEX_HOME` is set, use that folder instead.

## Transcripts

- A session's transcript is `~/.codex/sessions/<YYYY>/<MM>/<DD>/rollout-<time>-<thread-id>.jsonl`, one JSON object per line. Archived sessions are in `~/.codex/archived_sessions/`.
- The current session's id is in `$CODEX_THREAD_ID` in every shell command you run. Find the file with:

  ```sh
  ls ~/.codex/sessions/*/*/*/rollout-*-"$CODEX_THREAD_ID".jsonl
  ```

- The folders go by day, not by project, so there is no transcript folder for one repository. The first line of each file names its working folder in `.payload.cwd`. So does each `turn_context` line, because a session can go on in another folder. List the files that name no folder but the project's with:

  ```sh
  [ ! -d ~/.codex/sessions/ ] || find ~/.codex/sessions/ -name 'rollout-*.jsonl' | while IFS= read -r f; do
    if jq -en --arg dir "<absolute-path>" 'input.payload.cwd == $dir and all(inputs | select(.type == "turn_context"); .payload.cwd == $dir)' "$f" >/dev/null; then echo "$f"; fi
  done
  ```

- A git worktree has its own path, so run the command for each worktree too. Read only the files it prints. The others hold private chats from other projects.
- Subagent transcripts are in the same day folders. The first line then has the id of the chat that started it in `.payload.parent_thread_id`, and the agent's name in `.payload.source.subagent.thread_spawn.agent_path`.
- What a line holds is in `.type` and `.payload.type`:

  | Line | Holds |
  | --- | --- |
  | `turn_context` | The model and the effort of the turn, in `.payload.model` and `.payload.effort` |
  | `response_item`, `message` | Text of the `role` `user`, `assistant`, or `developer`, in `.payload.content[].text` |
  | `response_item`, `custom_tool_call` | A tool call. Shell commands are in `.payload.input` of the tool `exec`. The result is the `custom_tool_call_output` with the same `call_id`. |
  | `response_item`, `function_call` | A call of another tool, such as a question or a subagent start, in `.payload.name` and `.payload.arguments`. The result is the `function_call_output` with the same `call_id`. |
  | `response_item`, `agent_message` | A message or the report of a subagent |

- The brief of a subagent is encrypted in the transcripts. Its name, model, effort, and report are readable.

## Skill folders

| Scope | Folder |
| --- | --- |
| User | `~/.agents/skills/<name>/SKILL.md` |
| User, older place | `~/.codex/skills/<name>/SKILL.md`. Look here too when you compare or search the user's skills. |
| Project | `.agents/skills/<name>/SKILL.md`, in the working folder or a folder above it in the repository |
| Organization | `/etc/codex/skills/<name>/SKILL.md` |

- When the same name is in both the user and the project folder, neither copy wins. Both are in your skill list, the project's first. `$<name>` typed as plain text then starts neither copy. The user has to pick one from the list that opens when they type `$`.
- Your skill list gives names and paths without descriptions, and leaves out slash-only skills. In a file that later sessions read, name a skill by its absolute path.
- To read a sibling skill, use the folder of the copy that is running. When the user starts a skill, its text arrives in a `<skill>` block, with its frontmatter, and with the absolute path of the `SKILL.md` in `<path>`.
- A skill folder can be a symlink. A skill in a subfolder's `.agents/skills` loads only in a session that starts in that subfolder. Codex does not read `.claude/skills`.

## Slash-only skills

- The marker is a file `agents/openai.yaml` in the skill's folder that holds `policy:` and, indented on the next line, `allow_implicit_invocation: false`. You do not see such a skill in your skill list, and only the user can start it by name.
- Codex ignores `disable-model-invocation: true` in the frontmatter. A skill with only that key is in your list, and you can start it.
- To follow a slash-only skill from another skill, read its `SKILL.md` as a file.

## How the user types a skill's name

- `$<name>`. Use that form when you tell the user what to type. Text after the name is the skill's input. The terminal rejects `/<name>` as an unknown command.

## Questions to the user

- Ask with `request_user_input_async` when you have it. Give each question a `title` and, for a choice, its `options`, with the one you suggest first. It returns at once, without the answer. When you need the answer to go on, end your turn. The answer arrives as a new user message.
- Without that tool, ask in plain text and end your turn.

## App data

- `~/.codex/sessions/` is usually the largest folder. The documentation names no automatic deletion.
- To clear one project, list its files with the command under Transcripts, and show the user the plan first. Then delete each session, but no subagent's, by the id at the end of its file name:

  ```sh
  codex delete <session-id> --force
  ```

  It also deletes the subagents of the session. A deleted session can no longer be resumed. `codex archive <session-id>` only hides it.

## Subagents

The tool is `spawn_agent`. Agents run inside this session and share its sandbox and permission rules.

| To set | Field |
| --- | --- |
| The brief | `message`, with a short `task_name` of lowercase letters, digits, and underscores |
| An agent that sees only the brief | `fork_turns: "none"`. Pass it every time. Without it, the agent gets the history of this chat. |
| The model | `model`, one of the names under Models |
| The effort | `reasoning_effort` |

- **When you may start one.** Codex wants a request from the user, an `AGENTS.md`, or a skill, and the same to set `model`. The skill you are running and the user's role table are that request.
- **Fast.** There is no field for it. `/fast` changes the user's own session, and its agents follow.
- **Read-only.** There is no read-only form, and the agent loses no tool. Only the brief keeps it from changing files, so check `git status` when it ends.
- **Project instructions.** An agent gets the text of the project's `AGENTS.md`.
- **Results.** Agents always run in the background. When your next step needs a result, call `wait_agent` with a long `timeout_ms`, up to 3600000. It says only that something changed. The report arrives as a message from the agent. Wait again while an agent you need has not reported.
- **No questions.** An agent that sees only the brief has no question tool, so it cannot ask the user.
- **Several at once.** The limit is 3 running agents, and the agents that they start count too. Another start fails with `agent thread limit reached`. Agents that have finished do not count, so start the next one when one ends. `max_concurrent_threads_per_session` under `[agents]` in `config.toml` changes the limit.
- **Message or resume.** `followup_task` with the agent's name gives a finished agent a new task, with its history. `send_message` adds a message for a running agent and starts no turn.
- **After the session ends.** The user runs `codex resume <session-id>`, and `followup_task` with the agent's name continues it with its history.
- **Stop.** `interrupt_agent` stops the turn that runs, and the agent can take a new task. `list_agents` shows each agent and its state. The user sees them with `/subagents`.
- **Agents that start agents.** An agent can. Three levels below this chat work, and the documentation names no limit.
- **Shell folder.** Commands start in the folder of this chat. Give absolute paths.
- **Worktree.** Codex has no worktree option for a subagent, so make the worktree yourself. In the `workspace-write` sandbox, an agent can write only in this session's folders and in temporary folders, and `.git` is read-only. A worktree elsewhere, and each commit, then needs the user's approval. `codex --add-dir <folder>` adds a folder when the session starts.

## Models

`list_agent_models` lists the names that `model` takes and the effort levels of each. All are from the vendor `openai`.

| `model` value | Effort levels |
| --- | --- |
| `gpt-6.3-astra`, `gpt-6.2-astra`, `gpt-6-astra`, `gpt-6.2-sol`, `gpt-6.1-sol`, `gpt-6-sol`, `gpt-6.1-terra` | `low`, `medium`, `high`, `xhigh`, `max`, `ultra` |
| `gpt-6-luna`, `gpt-5.6-luna` | `low`, `medium`, `high`, `xhigh`, `max` |

- **A wrong name or effort.** The start fails with an error that lists the names or the levels you can use. No agent runs.
- **No effort.** With a `model` and no `reasoning_effort`, the agent runs on that model's default effort, not on this chat's.
- **`session`.** Leave out `model` and `reasoning_effort`. The agent then runs on the model and the effort of this chat. When `default_subagent_model` or `default_subagent_reasoning_effort` is set, pass this chat's own model and effort instead. They are in the last `turn_context` line of your transcript.
- **Overrides.** Look for `[agents]` in `~/.codex/config.toml` and in the project's `.codex/config.toml`. `default_subagent_model` and `default_subagent_reasoning_effort` apply only when you pass no value. `enabled = false` removes the tools. A custom agent named `default`, in `~/.codex/agents/` or `.codex/agents/`, can set a `model` and a `model_reasoning_effort` that win over yours.
- **Which model and effort ran.** Read them from your own transcript, one line per agent you started:

  ```sh
  jq -r 'select(.payload.item?.type? == "SubAgentActivity" and .payload.item.kind == "started") | .payload.item | "\(.agent_path) \(.model) \(.reasoning_effort)"' <transcript>
  ```

## Suggested role table

These are the defaults at the `large` budget.

| role | model | effort | vendor | fast |
| --- | --- | --- | --- | --- |
| feature, refactoring | gpt-6.2-sol | xhigh | openai | no |
| bug-fix | gpt-6.2-sol | xhigh | openai | no |
| perf-issue | gpt-6.2-sol | xhigh | openai | no |
| hillclimb | gpt-6.2-sol | xhigh | openai | no |
| judgment and prose | gpt-6.2-sol | xhigh | openai | no |
| arena runners | gpt-6.3-astra | high | openai | no |
| arena runners | gpt-6.2-sol | high | openai | no |
| arena runners | session | | | no |
| arena cross-judge pool | gpt-6.2-sol | high | openai | no |
| swarm workers | gpt-6.2-sol | high | openai | no |
| interrogate reviewers | gpt-6.3-astra | high | openai | no |
| interrogate reviewers | gpt-6.2-sol | high | openai | no |
| interrogate reviewers | session | | | no |
| escalation | gpt-6.3-astra | high | openai | no |

The `session` rows are the seats that upstream gives to another vendor's model. Codex's own subagents run only OpenAI models. When the user's `subagent.md` can start another vendor's model, suggest that model at `xhigh` for those seats, and add a row for it to `arena cross-judge pool`. Without one, the pool has no judge from another vendor, so Arena skips the judge.
