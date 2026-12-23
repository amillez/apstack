# Antigravity CLI facts sheet

`~/.gemini/antigravity-cli` is the home of the CLI's own data. The command is `agy`.

## Transcripts

- A conversation's transcript is `~/.gemini/antigravity-cli/brain/<conversation-id>/.system_generated/logs/transcript.jsonl`, one JSON object per line. The documentation does not describe the lines, so read a few first.
- The documentation names no variable that holds the current conversation's id. This prints the id of the conversation that was active last in a working folder:

  ```sh
  jq -r --arg dir "$PWD" '.[$dir]' ~/.gemini/antigravity-cli/cache/last_conversations.json
  ```

  It is the current conversation only when no other one runs in the same folder. Check that the transcript holds the user's last message.
- `brain/` holds the conversations of all projects, so there is no transcript folder for one repository. Read only the ids that the command prints for the repository and its worktrees. For an older conversation, ask the user for its id from `/resume`. The others are private chats from other projects.
- A subagent is a conversation of its own, with its own id and transcript in the same place.

## Skill folders

| Scope | Folder |
| --- | --- |
| CLI only | `~/.gemini/antigravity-cli/skills/<name>/SKILL.md` and `~/.gemini/skills/<name>/SKILL.md` |
| Project | `.agents/skills/<name>/SKILL.md`, in the working folder or a folder above it in the repository |
| User | `~/.gemini/config/skills/<name>/SKILL.md` |
| User, shared with other tools | `~/.agents/skills/<name>/SKILL.md` |
| Plugin | `~/.gemini/config/plugins/<plugin>/skills/<name>/SKILL.md` |

- When the same name is in several folders, one copy runs, and the first folder in this table that has it wins. So a project's copy wins over both user folders, and a CLI-only copy wins over the project's. When you compare or search the user's skills, look in all four folders outside the project. A plugin skill never clashes, because its name starts with the plugin's name.
- A repository can name one more folder for each user, in `personal_customization_dir` in `.gemini/config.json`. The skills are in `.agents/skills/` inside it. It comes after the CLI-only folders and before the project's.
- Your skill list gives names and descriptions. When it is too long, the longest entries lose their description. In a file that later sessions read, name a skill by its absolute path.
- To read a sibling skill, use the folder of the copy that is running.
- Only the folders directly under `skills/` load, and packages with versions, in `skills/<package>/<version>/SKILL.md`, where `<version>` is a SemVer name such as `1.0.0`. One version of a package loads: `stable` when the package has it, or else the highest SemVer version.
- A `skills.json` next to `skills/` can name other folders to load. Its `exclude` list hides a skill in every folder except the CLI-only ones.
- One read returns at most 800 lines or 45 KiB. Read a longer file in parts.

## Slash-only skills

- There is no marker. You see every skill in your list and can start each one, so a skill cannot be kept for the user alone.
- `disable-slash-command: true` in the frontmatter does the opposite. It takes the skill away from the user's `/` menu and leaves it to you.

## How the user types a skill's name

- `/<name>`, and `/<plugin>:<name>` for a plugin skill. Use that form when you tell the user what to type.
- After a skill was added or changed, `/skills reload` loads it into the open session.

## App data

- The documentation does not say which folder is the largest. `agy conversations list --limit 0` lists every saved conversation with its size, the largest first.
- No filter picks one project. To clear one, ask the user for the ids from `/resume`, show them the plan first, then run the command without `--dry-run`:

  ```sh
  agy conversations clean <conversation-id>... --dry-run
  ```

  It deletes those conversations and their subagents. Add `--yes` when the shell cannot answer its question.

## Subagents

The tool is `invoke_subagent`. Agents run inside this conversation and share its permission rules and sandbox. Its field `Subagents` is a list with one entry per agent.

| To set | Field of an entry |
| --- | --- |
| The brief | `Prompt`, with a short `Role` |
| An agent that can write | `TypeName: "self"`, a copy of you with your instructions and tools |
| A read-only agent | `TypeName: "research"` |
| The model and the effort | No field. See Models. |
| Its own worktree | `Workspace: "branch"`. The default, `inherit`, is the folder of this chat. |

- **Fast.** There is no field for it.
- **Read-only.** `research` is made to read and search code. The documentation does not list the tools it loses, so check `git status` when it ends.
- **Results.** Agents always run in the background. When your next step needs a result, end your turn. The agent sends you a message when it is done, and that starts your next turn.
- **Questions.** An agent can ask the user, and the question shows in this session. The agent waits for the answer.
- **Several at once.** Put one entry per agent in one call. The documentation names no limit.
- **Message or resume.** `send_message` with the agent's conversation id as `Recipient`. It also wakes an agent that has finished, with its history.
- **After the session ends.** The user runs `agy --conversation <conversation-id>` to go on with this chat. The documentation does not say whether its agents can still be woken, so start a new one.
- **Stop.** `manage_subagents` with `Action: "kill"` and the ids in `ConversationIds`. A killed agent cannot be woken, and its worktree is deleted, so check first that its work is committed. `Action: "list"` shows the active agents. The user sees them with `/agents`.
- **Agents that start agents.** An agent can, up to 10 levels below this chat.
- **Shell folder.** Give absolute paths.
- **Worktree start.** `Workspace: "branch"` starts from the last commit of this checkout and brings its uncommitted changes along. It takes no branch name or start commit. To start elsewhere, commit your changes first, and make the first command of the brief `git switch -c <new-branch> <start-commit>`, or `git switch --detach <start-commit>` for a read-only agent.
- **Worktree place.** The worktree is under `worktrees/` in `~/.gemini/antigravity-cli`. Ask the agent for its path.

## Models

You cannot pass a model or an effort to a subagent. Leave them out for every row.

- **`session`.** This is the only value that a role can have here. A `self` agent is a copy of you, on the model of this chat. The documentation does not say which model `research` runs on.
- **What the user can choose.** `agy models` lists the names for the user's account. The user sets the chat's model with `/model` and its effort with `/effort`, before you start an agent.
- **Vendors.** Most models are from `google`. On paid plans, Claude models from `anthropic` are in the list too.
- **Overrides.** A custom agent, in `.agents/agents/` or `~/.gemini/config/agents/`, can set `model` to `flash` or `pro`. It applies only when you pass that agent's name as `TypeName`.
- **Which model and effort ran.** The documentation gives you no way to read them. The user sees both in `/agents`, in the detail view of the agent.

## Suggested role table

The table is the same at every budget, because a `session` row has no effort.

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
| escalation | session | | | no |

`arena cross-judge pool` has no row, because a `session` row never judges, so Arena skips the judge. When the user's `subagent.md` can start agents on other models, suggest those models for the rows, and add a row for one from another vendor to `arena cross-judge pool`.
