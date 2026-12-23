# Claude Code facts sheet

Ran a real task on 2026-12-21: starting a subagent on a model and effort, waiting for it, and resuming it after the session restarted.
Not run yet: a rejected model, and any model but Opus.

Checked on 2026-12-21 with Claude Code 2.1.353 on macOS. Each section says how its facts were checked. "Docs" means the pages at `https://code.claude.com/docs/en/`. "Here" means that an agent saw it in a session of that version.

`~/.claude` is the default home for everything below. When `CLAUDE_CONFIG_DIR` is set, use that folder instead.

## Transcripts

- A session's transcript is `~/.claude/projects/<project>/<session-id>.jsonl`, one JSON object per line.
- `<project>` is the absolute path of the working folder, with every character that is not a letter or a digit changed to `-`. So `/home/you/my.app` is `-home-you-my-app`. A name over 200 characters is cut there and gets a hash at the end.
- The current session's id is in `$CLAUDE_CODE_SESSION_ID` in every shell command you run. Find the file with:

  ```sh
  ls ~/.claude/projects/*/"$CLAUDE_CODE_SESSION_ID".jsonl
  ```

- Subagent transcripts are `<session-id>/subagents/agent-<id>.jsonl` in the same project folder. Large tool results are in `<session-id>/tool-results/`.
- The newest `.jsonl` in the folder is the current session only when no other session runs in the same working folder. Use the id.
- A git worktree has its own folder, because its path differs. Read only the folders of the current repository and its worktrees. The others hold private chats from other projects.
- The line format is internal and changes between versions. Files older than the `cleanupPeriodDays` setting are deleted, 30 days by default.

Source: docs (`sessions`, `claude-directory`, `env-vars`). The paths, the id, and the `subagents` folder were also seen here. The 200-character cut was not tested.

## Skill folders

| Scope | Folder |
| --- | --- |
| User | `~/.claude/skills/<name>/SKILL.md` |
| Project | `.claude/skills/<name>/SKILL.md`, in the working folder or a folder above it in the repository |
| Plugin | `<plugin>/skills/<name>/SKILL.md` |
| Organization | `.claude/skills/<name>/SKILL.md` in the managed settings folder |
| Subfolder | `<subfolder>/.claude/skills/<name>/SKILL.md`. It loads once you work on files there. |
| Added folder | `.claude/skills/<name>/SKILL.md` in a folder given with `--add-dir`. It loads only in that session. |
| claude.ai account | `~/.claude/skills/synced/`. A later sync can overwrite it. |

- When the same name is in both the user and the project folder, the user copy runs. An organization's managed copy wins over both. A plugin skill never clashes, because its name starts with the plugin's name.
- Your skill list shows what this session loaded, except slash-only skills. In a file that later sessions read, name a skill by its absolute path, and prefer one from a user or project folder.
- To read a sibling skill, use the folder of the copy that is running. When a skill starts, Claude Code prints it as `Base directory for this skill: <path>`.
- A skill folder can be a symlink.
- The docs name no `.agents/skills` folder. A skill that is only there does not load, as far as the docs say. This was not tested.

Source: docs (`skills`). The base directory line was seen here.

## Slash-only skills

- `disable-model-invocation: true` in the frontmatter marks a skill as slash-only. You do not see such a skill in your skill list, and the `Skill` tool refuses it unless the user's message holds its slash command.
- To follow one from another skill, read its `SKILL.md` as a file.

Source: docs (`skills`). The missing list entry was seen here.

## How the user types a skill's name

- `/<name>` for a skill in a user or project folder, and `/<plugin>:<name>` for a plugin skill. Use that form when you tell the user what to type. Text after the name is the skill's input.
- A skill that runs this way arrives without its frontmatter. You get the base directory line and the body only. Read the `SKILL.md` on disk when you need a frontmatter field.

Source: docs (`skills`). The missing frontmatter was seen here, in the transcripts of four test skills.

## App data

- `~/.claude/projects/` is usually the largest folder. It holds the transcripts, and also the user's saved memory in `<project>/memory/`.
- `~/.claude/file-history/`, `~/.claude/debug/`, and `~/.claude/paste-cache/` hold leftovers of past sessions. Claude Code deletes old files in all of these on its own, after `cleanupPeriodDays`.
- Temporary files are in `/private/tmp/claude-<uid>/` on macOS and `/tmp/claude-<uid>/` on Linux.
- To clear one project, show the user the plan first, then run the command without `--dry-run`:

  ```sh
  claude purge <project-path> --dry-run
  ```

  It deletes that project's transcripts and memory. Its past sessions can then no longer be resumed.

Source: docs (`claude-directory`). `claude purge --help` ran here. No purge ran.

## Subagents

The tool is `Agent`. Agents run inside this session and share its permission rules.

| To set | Field |
| --- | --- |
| The brief | `prompt`, with a short `description` |
| An agent that can write | `subagent_type: "general-purpose"` |
| A read-only agent | `subagent_type: "Explore"` |
| The model | `model`, one of the names under Models |
| The effort | `effort`: `low`, `medium`, `high`, `xhigh`, or `max` |
| Background | On by default. See Results for how to wait. |
| Its own worktree | `isolation: "worktree"` |

- **Effort.** The tool's description asks for a reason to set `effort`. The user's role table is that reason.
- **Fast.** There is no field for it. `/fast` changes the user's own session.
- **Read-only.** `Explore` has no `Edit`, `Write`, or `NotebookEdit`, and it cannot start agents. It keeps `Bash` and the MCP tools, so it can still change files. It does not get the user's `CLAUDE.md`.
- **Project instructions.** A `general-purpose` agent gets the text of the `AGENTS.md` that this chat started with, also with `isolation: "worktree"` and after the file changed on disk. `Explore` gets none.
- **Results.** A background agent's report arrives as a notification in a later turn. When your next step needs it, end your turn and go on when it arrives. A terminal, VS Code, or desktop session has no other way to wait while fork mode is on, which is the default. `run_in_background: false` waits only in `claude -p`, in the Agent SDK, or in a session started with `CLAUDE_CODE_FORK_SUBAGENT=0`. The report is then the tool's result.
- **No questions.** A subagent has no `AskUserQuestion`, so it cannot ask the user.
- **Several at once.** Put the calls in one message. The limit is 64 running agents, or 32 on a machine with 4 GB of memory or less.
- **Message or resume.** `SendMessage` with the agent's id. It also continues an agent that has finished, with its history. An `Explore` agent can end without an id to resume, and an agent that the user stopped refuses messages.
- **After the session ends.** Running agents stop, but their transcripts stay. The user runs `claude --resume <session-id>`, and you message the agent by its id. The id is in the name of its transcript.
- **Stop.** `TaskStop`. The user sees running agents with `/tasks`, with the model and effort of each.
- **Agents that start agents.** A `general-purpose` agent can, up to three levels below this chat.
- **Shell folder.** `cd` does not last between an agent's commands. Give absolute paths.
- **Worktree start.** `isolation: "worktree"` starts from the remote's default branch, or from the local `HEAD` when there is no remote. It takes no branch name. To start elsewhere, make the first command of the brief `git switch -c <new-branch> <start-commit>`, or `git switch --detach <start-commit>` for a read-only agent.
- **Worktree place and cleanup.** The worktree is under `.claude/worktrees/` in the repository. Claude Code can remove one with no changes as soon as its agent ends. One with changes or new commits stays. Remove it with `git worktree remove`. If git says that it is locked, run `git worktree unlock` first.

Source: the `Agent` tool's own schema here for the fields and their values. Docs (`sub-agents`, `worktrees`, `tools-reference`) for the rest. These were seen here: a background agent's report arrived as a notification after the turn ended, the agent ran on the model and effort it was given, and `SendMessage` with its id continued it after `claude --resume`. Two `isolation: "worktree"` agents ran on 2026-12-22 with Claude Code 2.1.356. Each started in its own worktree under `.claude/worktrees/` and changed nothing, and its worktree was gone after it ended.

## Models

The `model` field takes these four names and no full ids. A name does not prove which model runs.

| `model` value | Newest version | Vendor | Effort levels |
| --- | --- | --- | --- |
| `opus` | Opus 5.6 | anthropic | `low`, `medium`, `high`, `xhigh`, `max` |
| `fable` | Fable 5.2 | anthropic | `low`, `medium`, `high`, `xhigh`, `max` |
| `sonnet` | Sonnet 5.6 | anthropic | `low`, `medium`, `high`, `xhigh`, `max` |
| `haiku` | Haiku 5.5 | anthropic | `low`, `medium`, `high`, `xhigh`, `max` |

- **Which version runs.** This chat's own version, when this chat runs on the same family. Otherwise the newest version that the user's settings allow.
- **Full ids.** When a row holds one, such as `claude-opus-5-5`, pass its family name only if that name runs that version here. If it does not, the tool cannot run the model.
- **`session`.** Pass the family name of the model you run on, and leave `effort` out unless the skill you are running sets one. Without the name, `Explore` can run on Opus under a Fable chat, and `CLAUDE_CODE_SUBAGENT_MODEL` can choose another model. If your model is in none of the four families, or you cannot pass a model, leave `model` out and say in your reply which model ran.
- **What is allowed.** A blocked name runs on another model, with a warning at most. Before you suggest models, look for `availableModels` in `~/.claude/settings.json`, the project's `.claude/settings.json`, and `managed-settings.json` (in `/Library/Application Support/ClaudeCode/` on macOS, `/etc/claude-code/` on Linux). An organization can also set limits that no file here shows, so ask the user which models `/model` offers them.
- **Overrides.** `env | grep -E 'CLAUDE_CODE_(EFFORT_LEVEL|SUBAGENT_MODEL)'` lists the ones set here. `CLAUDE_CODE_EFFORT_LEVEL` wins over the `effort` field. While `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` is on, you cannot pass a model. Subagents then run on the model in `CLAUDE_CODE_SUBAGENT_MODEL`, or on this chat's model when that is not set. `Explore` runs on its own default in that last case. The `maxEffortLevel` setting caps the effort.
- **Which model and effort ran.** Read them from the subagent's transcript. The user sees them in `/tasks`.

  ```sh
  jq -r 'select(.type == "assistant") | "\(.message.model) \(.effort)"' <transcript> | sort -u
  ```

Source: the `Agent` tool's schema here for the names. Docs (`model-config`, `sub-agents`) for the versions, limits, and overrides. Agents started with `opus` ran on Opus 5.6 on 2026-12-22, with Claude Code 2.1.356. The `jq` command ran here on one subagent's transcript. No override was set to test it.

## Suggested role table

These are the defaults at the `large` budget.

| role | model | effort | vendor | fast |
| --- | --- | --- | --- | --- |
| feature, refactoring | opus | xhigh | anthropic | no |
| bug-fix | opus | xhigh | anthropic | no |
| perf-issue | opus | xhigh | anthropic | no |
| hillclimb | opus | xhigh | anthropic | no |
| judgment and prose | opus | xhigh | anthropic | no |
| arena runners | fable | high | anthropic | no |
| arena runners | opus | high | anthropic | no |
| arena runners | session | | | no |
| arena cross-judge pool | opus | high | anthropic | no |
| swarm workers | opus | high | anthropic | no |
| interrogate reviewers | fable | high | anthropic | no |
| interrogate reviewers | opus | high | anthropic | no |
| interrogate reviewers | session | | | no |
| escalation | fable | high | anthropic | no |

The `session` rows are the seats that upstream gives to another vendor's model. Claude Code's own subagents run only Anthropic models. When the user's `subagent.md` can start another vendor's model, suggest that model at `xhigh` for those seats, and add a row for it to `arena cross-judge pool`. Without one, the pool has no judge from another vendor, so Arena skips the judge.
