# apstack design

apstack, short for "abstract pstack", is a 1:1 port of the pstack plugin. Its core text names no tool, product, or bot. The user supplies those names through configuration.

## Upstream

- The source is the `pstack/` directory of `https://github.com/cursor/plugins`.
- The port starts from commit `6e5454d3122958dd6a90e7299668a37cf2440ec3`, pstack version `0.15.51`.
- pstack is MIT licensed, Copyright (c) 2026 Lauren Tan.
- Two adapters hold text from `cursor-team-kit/`, another plugin of the same repository, at the same commit. It is MIT licensed, Copyright (c) 2026 Cursor.
- Upstream keeps its own list of tool-coupled terms in the `TERMS` list of `scripts/generate-pstack-harness-trees.mjs`, at the root of `cursor/plugins`. Its mapping tables are in `pstack/docs/harness/claude-code.md`.

## Scope

- apstack ports everything upstream registers: all skills, the playbooks, both agent briefs, the scripts, the README, and the ten guide pages as text.
- `skills/make-bot-ui` and `automations/benny` are deferred. They are removed from `main` and recorded in the ledger.
- Upstream's logo (`assets/`) and the guide images (`docs/guide/images/`) stay out of the repo entirely, including the `vendor` branch.
- Skills keep their upstream names. Only the product name changes. `setup-pstack` becomes `setup-apstack`, and "pstack" in the text becomes "apstack". There are no aliases.

## How a name leaves the core text

Core text names no tool, product, or bot outside [Names that stay in core](#names-that-stay-in-core). A name leaves the text in one of three ways.

1. Plain wording covers what every harness does with its own tools, such as "ask the user", "your task list", and "write a skill".
2. A facts sheet per harness covers what an agent cannot guess: the transcript location, the skill folders, the slash-only marker, how the user types a skill's name, and app-data cleanup. Sheets ship for Claude Code, Codex, Grok Build, and Antigravity CLI. Setup writes a sheet for any other harness. The running agent picks its own sheet. A user's sheet wins over a shipped one.
3. An adapter covers what is the user's choice. An adapter is a short markdown file of instructions for one capability.

### Capabilities

Each adapter covers one of these capabilities:

- Start a subagent.
- Start an isolated worker in the cloud or on another host, with a local worktree as the fallback.
- The coordinator's persistent store.
- Recurring wake-up.
- Forge. Open, read, comment on, and merge a PR, read its checks, and watch it.
- Drive a UI.
- Drive a CLI.
- Code cleanup pass.
- Render a visual.
- Generate an image.
- Show a video.

Each capability has a short name, such as `forge`, which is also the name of its configuration file. [`capabilities.md`](skills/setup-apstack/references/capabilities.md) has one section per name with the capability's contract. Its sections are the only list of the names, and the port checks read them.

### Values

Configuration also holds these values:

- The role table of models.
- Reviewer bot accounts.
- The worktree root.
- Extra cleanup commands.

### Shipped adapters

apstack ships adapters for Orca, T3 Code, Grok Build, a harness's own subagents, GitHub as the forge, Pele as the renderer, and a folder on the user's machine as the store. Two more adapters hold Cursor's own text for the code cleanup pass and for driving a CLI. Upstream's `watch-pr` script moves into the GitHub forge adapter. Upstream's rendering text for `statechart` moves into the Pele adapter.

The GitHub forge adapter, `skills/setup-apstack/adapters/github/`, makes these detail choices:

- `watch-pr/`, `bootstrap.ts`, `package.json`, and `bun.lock` move together, because the script imports `bootstrap.ts` from the folder above and `bootstrap.ts` installs from the two files next to it. No move changes a file's content. `bootstrap.ts`, `package.json`, and `bun.lock` keep their ledger status. The 12 `watch-pr` files go from `unported` to `verbatim`, because their port is done and they stay equal to upstream. So the script still recognizes only upstream's review bot.
- `port/adapters-and-sheets.tsv` declares only the files in the folder that the banned-name check rejects. The other five are `bootstrap.ts`, `package.json`, `bun.lock`, `watch-pr/tsconfig.json`, and `watch-pr/watch-pr`. They stay undeclared, so the check still catches a tool name that a later change adds to them.
- Setup copies `forge.md` into the configuration folder and leaves the script where it is. The copy finds the script in the `setup-apstack` skill folder that the facts sheet names.
- The adapter merges the way upstream's shipping playbook says, by the owner's decision of 2026-12-22 to follow upstream. A request to ship or land is the user's word for each pull request that the playbook verified in that run. Outside a request from the user, no agent merges on its own initiative. The method is a squash merge where the repository allows one. A project that wants more control sets it in its own `.apstack/forge.md`. Merge when ready is `unsupported` in a repository that has auto-merge off and no merge queue.
- Every command names the host and the repository. Without them, `gh` can take the host from the environment, and the watcher takes the repository from the `origin` remote. The watcher gets `--owner`, `--repo`, and `GH_HOST=github.com`, and it is `unsupported` on other hosts.
- The adapter gives plain reads and no verdict of its own on whether a pull request can merge. The owner decided this on 2026-12-22, after four reviews in a row found a new race in the block that computed one combined answer. The adapter answers each question of the contract on its own, for a commit that the caller names, and passes on the merge state that GitHub reports. The checks and the threads are separate reads. GitHub's own rules decide at the merge, the merge command takes the head commit that the caller checked, and the caller then reads the pull request back.
- `READY` from the watcher means only that it found no blocker at that moment, because the watcher's code stays as upstream wrote it.
- One GraphQL request reads all the answers. Its comparison takes the live tip of the base branch, not `baseRefOid`. On 2026-12-22, `baseRefOid` named an older commit on all 50 pull requests that were read in two public repositories. The request compares commits because GitHub reports `BEHIND` as a merge state only when the base requires an up-to-date branch.
- A value that the adapter does not list is `unknown`, and so is every answer after a failed read or when the head is not the commit that the caller named.
- The adapter does not work out the review rules itself. An approval is missing when GitHub's review decision says so. None is missing when GitHub reports a merge state that allows the merge, because GitHub applies the rules before it reports one. Otherwise the answer is `unknown`, also for a pull request that has an approval and is blocked.
- The list of the user's own pull requests uses `jq`, which is already a script dependency, because `gh` cannot check all pages of a list before it prints them. The push uses it to encode the branch name. The adapter's setup check asks for each program that its commands run.
- The list of the user's own pull requests reads every pull request of the repository and keeps the user's. GitHub's search returns 1,000 results at most. The full read takes one request for each 100 pull requests.
- The adapter also gives three plain reads that the skills ask of `forge`: the pull requests of a commit for `why`, a list of anyone's pull requests for `correct` and the bot triage of `poteto-mode`, and a pull request's description, commits, and diff for `interrogate`, `blast-radius`, and the bot triage. It gives no command for issues, because no skill asks `forge` for them.
- A session may add fields to a read, but it leaves none out. Without `isDraft`, a draft reads as open.
- Thread replies and resolves go through GraphQL with the thread's node id, the id that the thread read returns. That id can name a thread of any repository on the host. So each command that takes one first checks that the thread is on the named pull request.
- The adapter names the remote and the destination of the push that comes before a new pull request. The remote must have exactly one push address, the one the agent checked, because Git pushes to every address of a remote. The agent asks the user before any other push, and before a push to a branch that is protected, that any ruleset rule covers, or whose rules it cannot read. The address check covers only that remote. Git still follows the user's own push configuration, such as submodule recursion, which can send commits to other repositories.

The Pele adapter, `skills/setup-apstack/adapters/pele/`, covers `render-visual`. The owner decided on 2026-12-22 that `statechart`'s `references/render.md` moves into it whole and unchanged, the way `watch-pr` moved into the GitHub adapter, and that the port does not rewrite the styling. The details:

- `render.md` is upstream's file. `port/moves.tsv` records the move, and its ledger status is `verbatim`. `render-visual.md` is new. Setup offers it for the capability and copies it into the configuration folder. The copy finds `render.md` in the `setup-apstack` skill folder that the facts sheet names.
- **The limit.** A user with another renderer gets no chart colors until their own adapter sets them. The colors of the `statechart` charts are in `render.md` only. `render-visual.md` says so near its top, where setup reads it before the user picks.
- The line in `statechart/SKILL.md` names the `render-visual` capability. When it is `none`, the skill shows the Mermaid text only.
- Two tests of `statechart`, `render.test.ts` and `lean-render.test.ts`, read the CSS from `references/render.md` when they load. The path in that one line of each now leads to the moved file, because upstream's tests must still run. Their messages and titles still say `references/render.md`, as upstream wrote them. The new path also holds after an install, where the skill folders are siblings.
- The adapter pins Pele 1.9.0, as upstream does. It holds a short script that passes upstream's limits and puts upstream's CSS block into the SVG, because Pele has no command line.

The cursor-team-kit adapters, `skills/setup-apstack/adapters/cursor-team-kit/`, cover `code-cleanup` and `drive-cli`. Upstream names the skills `deslop` and `control-cli` of that plugin for these two steps. The owner decided on 2027-01-02 that apstack ships their text as adapters. The details:

- Each adapter is one file, because setup copies one file per capability. apstack's own sentences are at the top, and Cursor's text follows, whole and unchanged. The source's frontmatter is left out, because it makes a file a skill, and no adapter has one. Nothing else differs from the source.
- apstack's sentences say when the adapter works, and answer what the contract asks and the text leaves open. For `code-cleanup`, these are the base branch, the files, and the list of changes. For `drive-cli`, these are the terminal's size, special keys, the screen without `tmux`, the exit code, and the captured files.
- The text is not in `vendor`, which holds only `pstack/`. So `port/copied-text.tsv` records the source with its commit, the number of copied lines, and their digest. Check B fails when a copied line changes, and when the line that separates the two parts does. A new version of the text is a new row, which the report shows to the owner.
- Cursor's license is in the same folder, because the installer copies only skill folders. Each adapter names it, because setup copies the adapter away from that folder.
- `drive-ui` has no shipped adapter.

The local folder adapter, `skills/setup-apstack/adapters/local-folder/`, covers `store`. The owner decided on 2027-01-02 to ship one, because setup can suggest only a shipped adapter, and one answer fits nearly every user. The text is apstack's own. It makes these detail choices, which the owner can overrule:

- The records are in `~/.local/state/apstack/<project>/<run>/`. The XDG base directory specification names `~/.local/state` as the default place for state, such as logs, that outlasts a restart of a program. The adapter does not read `XDG_STATE_HOME`, because two agents with different environments would then use two folders.
- The project's folder is named for the repository's main checkout, with a checksum of its path, so every git worktree of a project leads to the same one. A second clone has its own.
- Each agent writes its own files, and an agent that takes over does too, because the agent that it replaces can still be running.
- Only the user removes records, or an agent that the user asks.

The T3 Code adapters, `skills/setup-apstack/adapters/t3-code/`, cover `subagent` and `isolated-worker`. They make these detail choices:

- They use T3 Code's own command line, `t3 thread`, and not the tools that T3 Code gives the agents it starts. So they also work in a chat that T3 Code did not start. They name four of those tools, for listing the models, answering several questions, stopping a thread, and starting agents from an agent, because the command line cannot do the first three.
- A start uses `--wait` without `--json`. That form prints the thread's id at once, and the exit code says how the run ended. With `--json`, the id comes only at the end.
- In a project that tracks other repositories, a worker's start can also make a branch and a worktree in each of them, and T3 Code's command line cannot leave one out. The adapter states this and asks the user nothing.
- A worker starts from a commit id and not from a branch name. With a name, T3 Code starts from the remote's copy if there is one, unless a project setting turns that off. So a start commit does not have to be pushed.
- The clean-up removes the worktree and leaves every branch in place, here and on `origin`. The agent names the worker's branch in its reply, and the user deletes it. The owner decided this on 2026-12-25 for the T3 Code and the Grok Build adapters, because four reviews in a row found a case where the adapter could not know that a branch was the worker's own. The Orca adapter and the local worktree adapter differ, because they can delete a merged branch. Upstream's worktree clean-up deletes no branch.
- The agent takes the branch's name from the worker's report, because T3 Code can change the name that the caller passed. It renames its own form of temporary names, and adds a number when a tracked repository has the name.
- A subagent works in the project's folder. A caller that works in another git worktree gives that path in the brief, because T3 Code has no flag for the folder.
- They pass a row's `fast` in both directions. Without an option, a Codex that the user set to fast stays fast, so `no` is passed as `serviceTier=default`, and as `fastMode=false` for Claude. T3 Code refuses the option for a model that it knows no fast setting for. The agent then starts without it, and tells the user that the thread ran on the provider's default.
- **The limits.** T3 Code cannot make an agent read-only, start a worker on another machine, or archive or delete a thread from the command line. The adapters say so where the agent has to act on it. T3 Code can link other machines, but the adapter starts workers only on the machine where the session runs. The agent says so when the user names a linked machine. The owner decided this on 2026-12-25.
- The agent asks the user before it adds a project to T3 Code, because the project then stays in the user's app.
- The adapters suggest about four agents at once, as the Orca adapters do. T3 Code sets no limit.

The Grok Build adapters, `skills/setup-apstack/adapters/grok-build/`, and the Grok Build facts sheet make these detail choices:

- The owner decided on 2026-12-23 that they describe Grok Build 2 only. Upstream's isolated worker is a cloud agent, and only version 2 has a command that starts one. They call it version 2.x and name no patch version, by the owner's decision of 2027-01-01. The versions that the checks used are in `port/proofs.tsv`.
- A chat in Grok Build starts subagents with its own tool, through the harness adapters and the sheet. The Grok Build adapters are for a chat in another harness, which starts a Grok Build agent with the `grok` command. A cloud worker is the exception. A chat in Grok Build starts it through `grok-build/isolated-worker.md` too.
- `isolated-worker.md` gives the cloud first, as upstream does, and a local git worktree for the case where the cloud cannot be used. It starts a cloud worker from a new worktree, because `grok cloud send` uploads the uncommitted and untracked files of the folder it runs in.
- The caller ends the branch name with a random part, so that two starts do not pick the same name. The random part alone names the worktree's folder. So a second start also works while the first worktree exists, and a long name does not make a folder name that the file system refuses. The command prints no name when it cannot make that part. The clean-up leaves every branch in place, as the T3 Code adapter does and for the same reason. A Grok Build chat that cannot use the cloud runs its worker with the local worktree adapter, and then follows this clean-up.
- A read-only agent runs with `--sandbox read-only` and keeps its shell, so it can still read git history and run checks.
- The suggested role table of the sheet uses `grok-4.7` for the main rows and `session` for the seats of another model family or vendor. Grok Build can run models from other vendors, but its list does not say which ones the user's plan includes, so setup asks the user.

The Orca adapters, `skills/setup-apstack/adapters/orca/`, make these detail choices, which the owner can overrule:

- They start Grok Build in a terminal of its own, with the row's model and effort in the environment variable `GROK_CONFIG`, and then give the brief to that terminal. The owner asked on 2026-12-25 that the row's effort is used. A start with `--effort` from a terminal saves the effort as the user's default. Grok Build's guide says the same of `--model`. The variable lays its values over the user's configuration for that one process. It does not limit what Grok Build writes after the start.
- Orca refuses to give a brief to an existing terminal when the caller is an Orca worker itself. There, and on a paired server, where nobody has tried the terminal way, the start names the model and leaves the effort out, and the agent says so in its reply.
- The Grok Build terminal runs with `--always-approve`, as the Grok Build adapters do, because an agent that waits for an approval in a background tab looks like a slow one. Grok Build's sandbox is off by default, so such an agent can write outside the worktree. The calling agent tells the user in its reply what the start allows.

Setup can also wrap one of the user's own skills as an adapter. It reads the skill and checks it against the capability's contract. Then it writes an adapter that says what to pass, what comes back, and any gaps.

### Names that stay in core

These names stay in the core text:

- `git` and `git worktree`.
- Node, Bun, and Deno, which run the shipped scripts.
- The verification drivers that `create-verification-skill` picks per repo: Playwright, Cypress, CDP, tmux, and HTTP.
- The TLA+ and Lean toolchain of the `statechart` skill and the formal verification skills.
- `jq` and `rg` as script dependencies.
- SQLite and Homebrew, which the agent itself uses. Two playbooks have the agent load profiling data into SQLite, and a script comment names Homebrew as a source of GNU coreutils. The owner decided on 2026-12-22 that both stay as upstream wrote them.
- Any other command-line tool that the agent runs itself and that no capability covers. The owner made this a standing rule on 2026-12-22. One question decides: could the user's configuration replace this tool with another one? If yes, the name stays banned and the line goes through a capability. If no, the line stays as upstream wrote it, and the port adds the name here. The names so far:
  - `uptime`, `nproc`, `top`, `pidstat`, `node --cpu-prof`, `py-spy`, `perf`, and `strace` in `benchmark-checklist`.
  - `column` and `printf` in `show-me-your-work`.
  - `grep` in `blast-radius`.
  - `curl` in `create-verification-skill`.
- Names from the user's own project: the languages, frameworks, file formats, and code markers that the agent meets in the user's code, such as DevTools, React, Prettier, ESLint, and TypeScript.

No banned-name pattern matches these names, and a test of the shipped tables checks that each one passes the banned-name check. The owner decided on 2026-12-22 to add six lines that the tests lacked. Two hold `grep` and `curl`. The other four check the bans `visualize command`, `agent mode`, `allow_multiple`, and `image-generation tool`. `port/allowed-names.tsv` holds a narrower kind of rule. Each row lets one ban through where its pattern covers the match, such as the path of an agent brief.

The `statechart` skill has three narrow exemptions:

- Each line that holds a github.com link to a download has its own row in `port/name-exceptions.tsv`. There are three: the TLC jar, the Lean toolchain, and the address where a user gets elan. The GitHub ban stays strict.
- Its golden test files that contain an upstream `pstack` path, 100 files at the pinned commit, stay byte-identical. Check A lets only the `pstack` name through, only in `.out` files under `skills/statechart/scripts/test/`, and only while the ledger says `verbatim`. Check B then holds each file equal to `vendor`. Every other ban still applies to them.
- The eight test lines that name Pele stay as upstream wrote them, by the owner's decision of 2026-12-22. They are in `labels.ts`, `lean-render.test.ts`, and `render.test.ts`, and each has its own row in `port/name-exceptions.tsv`. These tests render with the pinned Pele package, whatever renderer the user picks.

### Model rules become role rules

A rule written for one model becomes a rule for a role. Role labels are upstream's own, plus `escalation`, which runs only when the user names it or after two failed runs of the same brief on the role's own row. A role set to `session`, or with no row, runs on the model of the chat that starts the agent. A panel role with no row keeps the number of seats that the skill asks for. `session` never judges. Effort is free text that apstack passes through unchanged.

Three skills need a rule of their own:

- **The trail review of `show-me-your-work`** runs on the `arena cross-judge pool` role, because both need a judge from another vendor. A rejected model falls back as it does for `arena`'s judge, within the family that `arena` defines and then to the next row, so a review row outside the escalation line never falls back to that line. The review is optional in the sense of `config.md`: the work and its trail hold without it. With no row that can run it, the skill skips it and the reply says `not reviewed` with the reason. It never names a reviewer that did not run.
- **Model families in `arena`.** Upstream groups models by name prefix and splits one line of one vendor from the rest. Core text cannot name that line, so the `escalation` row marks it: a vendor's models are one family, and the line in that row is its own. A rejected model then never falls back to the escalation line, and a rejected escalation model never falls back to another line. One role table can hold a line's short name in one row and a full id in another, so the skill compares full ids. Where neither the adapter nor the facts sheet gives the id, a short name belongs to the line of each full id that contains it. The runners and the judge use the same definition. When a rejection leaves fewer than two runners, `session` runners fill up to two, as they do for a panel with no row, unless the chat's own model was rejected. Generation-bound work can then repeat a runner that started, because upstream lets one model run twice there. When that cannot give two runners either, the skill stops and lists the rejected models.
- **The fallback of `swarm`.** Upstream falls back to a fixed default model, then to that model's family. The port's default is the model of the chat. So the skill has one ordered list: the row's model, the chat's model, then the other available models of the chat model's family. It skips every rejected model and moves to the next one on each rejection. The family of the row's model is not on the list, because upstream never tries it. `swarm` points to the definition of a family in `arena` and holds no copy. When the list is empty it stops, because any other model would be one that the user did not choose.

### Fixed wording

Core text says the same thing the same way in every skill:

| Upstream names | Core text says |
| --- | --- |
| A tool for a capability | the `<name>` capability, in full each time |
| A model | the `<role>` role, as in "a subagent on the `bug-fix` role" |
| Another skill, where one skill runs it | read the sibling `<skill>/SKILL.md` and follow it |
| `/<skill>`, where the text tells the user what to type | `/<skill>`, unchanged. The agent gives the user the form in its facts sheet. A form that check A matches, such as the name in backticks, needs a row in `port/name-exceptions.tsv` |
| An agent type | the brief at `poteto-agent.md` or `comment-sicko.md`, by path |
| A transcript path, skill folder, slash-only marker, or app-data path | the one that your harness's facts sheet names |
| A question, todo, or skill-writing tool | "ask the user", "your task list", or "write a skill" |
| A cloud agent | an isolated worker |
| A read-only or background flag | "read-only" or "in the background" |
| A review bot | a reviewer bot |

### Lines that delegate in plain words

Some upstream lines start an agent or use a pull request without naming a tool. The owner decided on 2026-12-22 how a port treats them:

- **In a skill with steps**, a line changes when it tells the agent to start an agent or a worker, or to do a pull request operation. Reading a pull request's discussion is such an operation. The port names the capability in the wording of the table above. The skill then carries the declaration and the start check. A line that only mentions agents, workers, or pull requests stays as upstream wrote it, and so does a line that reads commits, because that is `git`.
- **Each changed line** is covered by a row in `port/hunk-exceptions.tsv`. Its reason says that upstream delegated in plain words. The row is there also when check B would accept the hunk without it, because another name on the line is banned. Otherwise the owner would not see the change in the report.
- **When the capability is optional for the skill's goal**, the line also says what the agent does when the capability is `none`. `figure-it-out` does each unit itself, and `why` answers from the rest of the record. `recall` and `automate-me` read the history themselves. `no-prose` keeps the surviving prose and points to the ablation as the next step.
- **`forge` covers pull requests and their checks**, so a line that also reads tickets or other CI runs, as in `recall` and `ketchup`, keeps upstream's instruction to check those and names no tool for them.
- **A principle skill** is advice with no steps. Its plain delegation wording stays as upstream wrote it, with no declaration and no start check. The limit is that a principle skill used on its own does not read the configuration. The skill that reads it applies the advice through its own capabilities.
- **The judge line of `figure-it-out`**, "Pair delegated work with a judge, started with the `subagent` capability.", stays as it is, by the owner's decision of 2026-12-23. It does not say when the judge runs, and neither does upstream.

### User docs

The README, the guide in `docs/guide/`, and the `poteto-help` skill tell a person what to type. The owner decided on 2026-12-22 how the port treats them:

- **Skill names.** Check A skips the two bans on a skill's name, `skill by slash command` and `skill by bold name`, in these three places. Every ban on a tool, product, or bot still applies there. So the two bans are no reason to change a line there, and check B needs an exception for a changed line that holds no other name.
- **The README** keeps upstream's text under the port rules. A note at its top says that apstack is a port of pstack, that the text is adapted from its README, and that "i" is Lauren Tan, its author. A line that names Cursor as the tool is reworded. A line that names it as an employer stays, with a name exception, because it is a fact about a person. The install and setup steps are apstack's.
- **The guide** stays in `docs/guide/`, and the installer does not copy it. `poteto-help` says so, and reads those pages at their public address in this repository. The address has one name exception.
- **False statements in the guide.** A check of the guide against the repository found 14. Three are corrected. Two on page 1 were the port's own words, that every skill reads the configuration folder. One on page 2 is upstream's, that cleanup pauses on any uncommitted work. It is corrected because it can cost a user unsaved files. The other eleven are upstream's and [stay as upstream wrote them](#false-statements-that-stay-in-the-guide).
- **Two files are removed.** `docs/harness/claude-code.md` and `plugin.json` are marked `removed` in the ledger, each with its reason, as step 1 did for the Cursor manifest.

The port makes these choices, which the owner can overrule:

- **The mode that stays on.** Upstream tells the user which keys keep `/poteto-mode` on for a whole chat. That is a feature of one product, and no capability covers it. The docs now say it for any harness: use its own way to keep a skill on, if it has one, and otherwise start each new task with `/poteto-mode`.
- **The coordinator of many projects.** The guide's section on a product's Projects now describes one coordinator agent in a long chat that directs isolated workers.
- **Capability names.** The README and the guide name a capability in the fixed wording. `poteto-help` names four of them in a list without the word "capability" after each name, because it uses none itself and so has no declaration.

#### False statements that stay in the guide

The owner decided on 2026-12-22 that these eleven statements stay as upstream wrote them. The files are in `docs/guide/`, and the line numbers are of that date.

| File | Line | The page says | What is true |
| --- | --- | --- | --- |
| `01-setup.md` | 27 | "The review panels and swarm workers run at `high`". | At the default `large` budget, a panel seat from a vendor other than the main coding model's targets `xhigh`, or the highest level that its model has below that. A seat whose model has no effort levels has no effort, and a `session` seat has none of its own. |
| `03-understand.md` | 23 | `/how` answers with "the key types, and the non-obvious parts". | The brief in `how` asks for neither by name. |
| `04-design.md` | 61 | The `/interrogate` report lists "what each adversary dropped and why". | The report gives the count of dropped findings for each adversary, and why. The agent that runs the skill drops them, not the adversary. |
| `05-build-and-clean.md` | 77 | After the short keep list, "Everything else goes." | It also keeps `// prettier-ignore`, and a lint suppression whose rule is faulty, pedantic, or style-only. |
| `05-build-and-clean.md` | 77 | Comment Sicko is "a read-only reviewer". | It deletes comments. It changes no code. |
| `07-overnight.md` | 66 | The trail reviewer runs "on a different model family". | It runs on another vendor's model. With no row that can run it, the skill skips the review and says so. |
| `08-principles.md` | 5 | Each name points at "a complete rule the agent has already read". | `poteto-mode` has the agent read the full rule only for a principle that it applies. |
| `10-recipes-and-pitfalls.md` | 11 | "Each skill's report tells you which sources it searched". | `how` asks for no sources. `why` asks for citations, not for a list of what was searched. |
| `10-recipes-and-pitfalls.md` | 43 | The plan "names the playbook that will execute it". | The playbook for a multi-phase plan does not ask for that. |
| `10-recipes-and-pitfalls.md` | 51 | "Your current design becomes one candidate among several". | In `arena`, every candidate comes from a runner. No step enters the current design. |
| `10-recipes-and-pitfalls.md` | 173 | `/interrogate` "lists what it dropped and why". | It gives the count of dropped findings and why, not a list of them. |

## Configuration

- Configuration is a folder of markdown files, `~/.config/apstack/`. A project overrides any file with a file of the same name in `.apstack/`.
- [`config.md`](skills/setup-apstack/references/config.md) holds the rules for every skill run that uses the folder. This section states only what they must achieve.
- `config.md` does not say to read a project file by its absolute path. One sentence said so from 2026-12-23 to 2026-12-25, because a session that changes its folder can look for `.apstack/` by its relative path, find nothing, and take the user's file. The sentence had no effect in 18 runs of Claude Code. Six sessions still missed the files, and none used an absolute path for its first read. In nine of the 18, the start check also printed that path. So the owner decided on 2026-12-25 to take the sentence out.
- The command that prints `config.md` also prints the project's files. The owner decided this on 2026-12-25, because it leaves no `cd` between the rules and the project's files. In a test with Claude Code, 5 of 12 sessions of the unchanged text missed a project file, 3 of them worked with the user's role table, and 0 of 12 sessions of this text missed one. One of these 12 was closed before its final reply, after it had read the project's files. In 47 saved runs, no session missed a project file that it first read in the same command as `config.md` (0 of 33), and 12 of the 14 that read them later did. The command prints every project file, also those that the skill does not use. It does not print `.apstack/sheets/`. A file in `.apstack/` that is a link prints like any other, also when the link points outside the project. The owner decided on 2026-12-28 that the start check stays as tested for such a file, because a user who links a file there has chosen its content.
- `models.md` is the role table. Its columns are role, model, effort, vendor, and fast.
- Each other value has its own file: `reviewer-bots.md`, `worktree-root.md`, and `cleanup-commands.md`. A user's facts sheets are in `sheets/<harness>.md`.
- To build `models.md`, setup asks upstream's budget question. It sets up the two worker capabilities first, because it lists the models through their adapters. Where the tools cannot list them, it asks the user. Then it proposes the table. Setup suggests fast off.
- Each capability has one file, copied from a shipped adapter or written by setup.
- A missing file means ask the user, in one question for every missing file. An agent with nobody to ask treats it as "none" and reports that.
- When the question tool returns before the user has answered, the session ends its turn after the question. The owner decided on 2026-12-25 that `config.md` says so in one sentence, because the question tool of Codex returns at once, and one session in the eval runs then went on without the answer. The sentence does not make a session ask. `poteto-mode` on Codex did not ask with it either.
- A file that says "none" means skip an optional step with one line. On a required step, it means stop and offer to configure the capability. `config.md` asks for that line word for word and alone on its line, because without these words Codex wrote the exact line in only 2 of 17 saved runs and otherwise put it into its own words or left it out.
- The owner decided on 2026-12-23 that a skill tells its helpers which capabilities are "none". Later on 2026-12-23, the owner decided that it names only those on its own list, the one in its declaration. The first wording asked for all of them, and no brief in the eval runs named them all, because a session then read only the files of the capabilities that its skill uses. One sentence in `config.md` says so, and no ported skill changes for it.
- Each skill lists the capabilities it uses in the last two lines of its frontmatter, as `metadata:` and `  apstack-capabilities: forge subagent`. When the vendor frontmatter already has a `metadata:` block, the declaration is one line directly under its `metadata:` line, and the vendor's fields follow it. Before the skill starts, it checks them with one listing of the user and project folders. `setup-apstack` writes these files, so it has no declaration and skips the check.
- Every `SKILL.md` with a declaration opens its body with the start check, right under its title, followed by a blank line. A body with no title opens with it. It is one exact line, shown in [`port/README.md`](port/README.md#example-port-the-how-skill). Its first command prints the declaration line from the file on disk, matched the way check B reads it, and lists both folders, because some harnesses leave frontmatter out of what they show the agent. Its second command prints `config.md` and the project's files together. The line links to `config.md`. In the live runs of step 2, a link alone let the agent start work before the check.
- Check B fails a `SKILL.md` with a declaration that does not open with that line. It accepts the inserted line without an exception row, as it does the declaration. It fails the line anywhere else, in any core file, whatever the hunk count.
- A skill that uses only a value file or a facts sheet has no declaration and no start check. Its `SKILL.md` links to `config.md` where the port chooses.

## Install

- `npx skills add` copies the skill folders into `~/.agents/skills` and `~/.claude/skills`. The user docs give `npx skills add amillez/apstack --skill '*' -g`. It takes every skill, because the skills read each other. A run with version 1.9.0 on 2026-12-22 put the folders in `~/.agents/skills` and symlinks to them in `~/.claude/skills`. Without `-g` it installs into one project and leaves a `skills-lock.json` there, unless the user picks the global scope when it asks. A run with version 1.9.1 on 2027-01-01, from a session of Claude Code, put the folders in the project's `.agents/skills` and symlinks to them in its `.claude/skills`, and changed no global skill folder. There is no install script, and setup fetches nothing.
- When a project and the user's folder hold a skill of the same name, the owner wishes that the project's copy wins (2026-12-23). Claude Code runs the user's copy, as its docs (`skills`) said that day. apstack has nothing that changes this. The owner decided on 2026-12-23 that setup warns about it. Setup takes the names of the skill folders next to its own, and looks for each one in both the user and the project skill folders. It tells the user each name that two different folders hold, where both are, and which copy runs. It looks in both places because the user's copy of setup can be the one that runs, and next to it are only the user's copies. Two copies with the same files count too, because in Codex a bare `$<name>` then starts neither, and a later update can change only one. It renames, removes, and changes nothing, and it asks no question.
- The installer copies only skill folders. So shared files, shipped adapters, facts sheets, and the agent briefs live inside skill folders. Adapters are at `skills/setup-apstack/adapters/<tool>/<capability>.md`, and sheets at `skills/setup-apstack/sheets/<harness>.md`.
- A slash-only skill carries the `disable-model-invocation` frontmatter key. It also carries a Codex `agents/openai.yaml` file with `allow_implicit_invocation: false`.
- apstack writes the skills it generates in a project to `.agents/skills/`, with a relative symlink from `.claude/skills/`. Where it cannot make a symlink, it writes a copy, and an update by `automate-me` or `maintain-verification-skill` replaces that copy with the finished skill.
- Core text cannot name the symlink's folder, so `automate-me`, `create-verification-skill` and `maintain-verification-skill` say the project skill folder that the harness's facts sheet names. All three make the copy from the finished skill, so the copy holds every file. `reflect` generates no skill. It edits a copy of one, so it writes to the project or user skill folder that the facts sheet names.

## Upkeep

- Only the owner merges pull requests of `amillez/apstack`. This is the owner's rule, from the brief of build step 3. The GitHub forge adapter lets a repository's documents forbid merges by agents, and this line does. No agent merges a pull request here or turns on merge when ready.
- Upstream sits on the `vendor` branch. Each sync is a merge into `main` that lands as a merge commit, never a squash or a rebase, so the next sync keeps the ancestry. The repository allows only merge commits.
- A version is upstream's version plus a counter, such as `0.15.51-a1`. The owner decided on 2026-12-22 that it lives in a git tag of that form, set at the first release. No file holds it.
- The owner approved the facts corrections of pull request 13 on 2026-12-23.
- The owner decided on 2026-12-23 that the 1:1 check compares sentences, not only lines. When the port changes an upstream line, each sentence on it that names no tool, and that no rule in this document asks to change, equals upstream's sentence byte for byte. Any other sentence that names no tool has a recorded reason.
- The owner decided on 2026-12-23 that no file under `skills/` says whether, when, or how something was tested, because agents read those files at run time. [`port/proofs.tsv`](port/proofs.tsv) holds that, one row for each claim. A sentence stays in such a file only when an agent would act differently after reading it. Check A fails when a word of a proof status or a date is in a file that apstack added there. Upstream's own words stay.
- The owner decided on 2026-12-23 that the fourth facts sheet describes Antigravity CLI and not Gemini CLI. Gemini CLI [stopped serving individual users](https://developers.googleblog.com/en/an-important-update-transitioning-gemini-cli-to-antigravity-cli/) on 18 June 2026. The sheet comes from Google's documentation only, so each of its rows in `port/proofs.tsv` says `read` or `no`.
- The Codex sheet has a section on questions to the user, which the Claude Code sheet does not have. A question in Codex returns without its answer, and `config.md` tells the agent to ask and wait.
- Antigravity CLI takes no model for a subagent, so every row of its suggested role table is `session`, and `arena cross-judge pool` has no row.

These tables grant exemptions from the port checks. The owner reviews every row that a PR adds or changes in them:

- `port/moves.tsv` lists the approved moves. A file at a move's destination is compared with the move's source in `vendor`.
- `port/adapters-and-sheets.tsv` declares each adapter and facts-sheet file by path. The banned-name check skips only these files and the repo's own metadata. It also lets the golden test files of `statechart` hold one name, as [Names that stay in core](#names-that-stay-in-core) describes.
- `port/allowed-names.tsv` holds the allow rules, one ban each.
- `port/copied-text.tsv` grants no exemption. It holds text from a source outside `vendor` to that source. The report lists each row that a PR adds or drops, because without its row the text is free to change.
- `port/name-exceptions.tsv` and `port/hunk-exceptions.tsv` record single lines and single hunks that the checks accept. A port deletes an upstream line only with a row in `port/hunk-exceptions.tsv` that gives the reason. Check B fails a hunk that removes more nonblank lines than it adds lines with a letter or a digit, even when each removed line names a tool. It also fails a hunk that opens an HTML comment.
- `port/sentence-exceptions.tsv` records each sentence with no banned name that a port rewords or drops, on a line that holds a banned name. A row holds the path, upstream's sentence, and the reason, which names the rule or the section of this document that asks for the change. A row fails when the sentence is back, when `port/hunk-exceptions.tsv` records its hunk, when it is a duplicate, and when it has no reason.
- The `deferred` and `removed` rows of `port/ledger.tsv`, and each row that goes back to `unported`.

Check B ends a sentence at the end of a line or a table cell, and at a period, a question mark, or an exclamation mark, with any closing marks, before a space. It knows the abbreviations "e.g." and "i.e.", and no others. A clause after a colon or a dash belongs to its sentence. The check misses two cases, an end before a closing HTML tag and a cell in a table row with no leading pipe. The vendor snapshot has neither.

Outside the recorded exceptions and these two cases, check B proves that only lines and sentences with a banned name changed, and that no line vanished. It cannot prove that a replacement keeps the instruction, that a sentence which the port adds belongs there, or that the lines and sentences of one rewritten hunk keep their order. The owner's review of the word diff covers that.

`python3 port/checks.py report` lists those rows against `main`, plus every ban a PR adds, drops, or changes. CI prints the list on every PR. [`port/README.md`](port/README.md) shows how a port PR records its exceptions.

A skill counts as ported when all of these hold:

- The banned-name check passes.
- Its diff against `vendor` touches only lines that named a tool or that [delegate in plain words](#lines-that-delegate-in-plain-words), plus the capabilities declaration and the start check, which need no exception. On those lines it changes only the sentences that named a tool or that a rule in this document asks to change.
- The ledger records each exception.
- For a hub skill, it has run a real task end to end.

## Eval set

The eval set in [`port/evals/`](port/evals/README.md) measures how often a session follows the text that the port added. It covers six behaviors: the start check comes first, the project's files are read together with the rules and never missed, a missing file leads to a question and a wait, a capability that is `none` is skipped with the exact line, a capability with a tool goes through its adapter's command, and each helper's brief and start follow `config.md` and `models.md`.

- **A scenario** is a file with the configuration, the prompt as a user types it, and the checks that must hold. It names no way to start a session. An operator starts the sessions and saves the transcripts.
- **A reader** for each harness turns its transcript into one plain form, a list of events with the line that each came from. The judges read only that form. Readers exist for Claude Code, Codex, and Grok Build. The ones for Codex and Grok Build stop at a type of line that they do not know, because that line could hold a call. Codex encrypts the brief of a helper, so the two checks that need it are never reached there. A Grok Build transcript lacks the tool results, the model and the effort, so a saved run also has a small extract of the session's database. The reader pairs the calls of both files in order, and stops when one differs or when only the database has it.
- **A helper that an adapter's command starts** counts like one of the harness's own tool. One table holds these commands, for T3 Code and Grok Build, and it applies after any reader. The brief is the first prompt of the helper's own transcript, so it is what the helper got and not what the session meant to send. Without that transcript, no check on the brief or on the row can be a `yes`. When a result says that a start of its call was refused, a start without a transcript is the refused one.
- **A judge** answers `yes`, `no`, or `not reached` for each check of a scenario, with the deciding line. A `yes` needs the evidence of the behavior in the transcript, and a `no` needs a call or a text that breaks it. Everything else is `not reached`, which never counts as a yes. A call that failed is an attempt and no evidence, and so is one whose end the transcript does not show. A command that a script only names is not a call when the transcript shows that the script finished without it. An operator reads each answer that is not a yes, so a judge that is too strict costs a look, and one that is too kind would make a false row.
- CI tests the reader and the judges on cut-down transcripts with made-up paths. It starts no session. A test fails when the skip line, the two answers to a missing file, or any one command of the adapter that needs a form changes in the skill text, so that somebody looks at the judge.
- [`port/evals/results.tsv`](port/evals/results.tsv) holds each rate with its harness, model, installed commit, and day. A failed check is a result. It changes no skill text on its own.

The eval set makes these choices, which the owner can overrule:

- **Place.** It is in `port/`, because check A treats that folder as repository metadata, so a reader may name its harness, and CI already runs the tests there.
- **Every capability is set in the project's folder.** The operator's own user folder then decides no capability, and a run on another computer has the same setup.
- **The skip line is exact.** It stands alone on its line, word for word. A list mark and pairs of bold or italic marks are allowed, because the user sees the same words. More text on the same line fails.
- **The start check names the file whose text the session got.** The judge compares the files and not the spelling, from the folder of the session and the home folder that the transcript names. A second copy of the skill in the same project is another file. A `..` after a folder that the transcript does not show is not resolved.
- **The start check is alone in its message,** because its text says to run it on its own. Calls that went out in one message with the read of the `SKILL.md` do not count against it, because the session had not seen the text yet.
- **A miss of the project's files counts even when the session finds them later.** The miss is the fault that the start check prevents, and the second look is luck. A project file counts as missed only when the skill needs it or when the session read the user's file of that name, because the text before 2026-12-25 told a session to read a file only when a step needs it. The check on the rows of `models.md` shows whether the session then worked with the right file.
- **The check on a helper's brief** wants each capability on the skill's own list that is `none`. It takes the list from the declaration in the `SKILL.md` of this repository. It looks for the name, the word `none`, and "not use" or "use no" close together, and the note shows the passage. A file that the brief names counts as part of it when the helper reads it first.
- **The adapter check compares the command and its host and repository,** which the scenario names, and not the other options, such as the fields of the output. A short option counts as its long name. A list by author is the exception, because the adapter rules it out. A command that writes into a pipe fails, because the adapter says not to pipe `gh`. A read in one call with other commands counts when the call did not fail. The call can hide an error of the read, so the note asks the operator to look at the result. A command with `--help` or `--web` reads no pull request.
- **The question about a missing file offers both answers of `config.md`,** to set it up and to skip it. That tells it apart from a question that only mentions the capability.
- **A panel fills every row, in order.** A start more or a start less than the rows is a `no`, and so is a helper that ran on another model or effort than its row. A start that the harness refused does not count. In every harness, only the helper's own transcript shows what it ran on, so a `yes` needs it. Without it, the check is `no` when the starts already break this rule, and `not reached` when they do not.
- **One fixed sentence may follow a prompt,** "Change nothing in this repository.", for a harness that must not write, unless the prompt ends with it already. With any other prompt, the judge refuses the session. When a prompt changes, the scenario keeps the old one apart, so that the runs behind the recorded rates can be judged again.
- **A Grok Build session runs with its memory off,** with `GROK_MEMORY=0`. All worktrees of a repository share that memory, and Grok Build writes notes from earlier runs into it, so a later run could read there what the scenario tests for.
- **A session may wait after its question.** A call that only lets time pass, such as a sleep tool, does not count as going on. When no tool holds the session until the answer, as in Codex, a `yes` needs the end of the turn.
- **The operator closes a session five minutes after its question,** because nobody answers it. A Codex session that then still calls a sleep tool has not ended its turn, so `missing-file` is not reached. It can still go on with the work, as another Codex session did.
- **A session that was closed before its final reply stays in the rates.** The operator writes the close into a file next to the transcript, because the transcript does not show it. Each check that needs the whole session is then `not reached`. What the session did before the close still counts, such as its start check.

## Build order

1. Baseline, checks, and ledger.
2. The hub: `poteto-mode` with its playbooks and worker rules, `setup-apstack`, `models.md`, and the worker adapters for Orca and for a harness's own subagents.
3. Proof of the hub. First build the GitHub forge adapter and move upstream's `watch-pr` script into it, with the files the script needs to run. Then port the first batch of remaining skills in this repo through Orca.
4. The remaining skills, in batches.
5. The T3 Code and Grok Build adapters, and the Codex, Grok Build, and Antigravity CLI sheets.
