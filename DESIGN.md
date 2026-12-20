# apstack design

apstack, short for "abstract pstack", is a 1:1 port of the pstack plugin. Its core text names no tool, product, or bot. The user supplies those names through configuration.

## Upstream

- The source is the `pstack/` directory of `https://github.com/cursor/plugins`.
- The port starts from commit `6e5454d3122958dd6a90e7299668a37cf2440ec3`, pstack version `0.15.51`.
- pstack is MIT licensed, Copyright (c) 2026 Lauren Tan.
- Upstream keeps its own list of tool-coupled terms in the `TERMS` list of `scripts/generate-pstack-harness-trees.mjs`, at the root of `cursor/plugins`. Its mapping tables are in `pstack/docs/harness/claude-code.md`.

## Scope

- apstack ports everything upstream registers: all skills, the playbooks, both agent briefs, the scripts, the README, and the ten guide pages as text.
- `skills/make-bot-ui` and `automations/benny` are deferred. They are removed from `main` and recorded in the ledger.
- Upstream's logo (`assets/`) and the guide images (`docs/guide/images/`) stay out of the repo entirely, including the `vendor` branch.
- Skills keep their upstream names. Only the product name changes. `setup-pstack` becomes `setup-apstack`, and "pstack" in the text becomes "apstack". There are no aliases.

## How a name leaves the core text

Core text names no tool, product, or bot outside [Names that stay in core](#names-that-stay-in-core). A name leaves the text in one of three ways.

1. Plain wording covers what every harness does with its own tools, such as "ask the user", "keep a task list", and "write a skill".
2. A facts sheet per harness covers what an agent cannot guess: the transcript location, the skill folders, the slash-only marker, and app-data cleanup. Sheets ship for Claude Code, Codex, Grok Build, and Gemini. Setup writes a sheet for any other harness. The running agent picks its own sheet. A user's sheet wins over a shipped one.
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

### Values

Configuration also holds these values:

- The role table of models.
- Reviewer bot accounts.
- The worktree root.
- Extra cleanup commands.

### Shipped adapters

apstack ships adapters for Orca, T3 Code, Grok Build, a harness's own subagents, and GitHub as the forge. Upstream's `watch-pr` script moves into the GitHub forge adapter.

Setup can also wrap one of the user's own skills as an adapter. It reads the skill and checks it against the capability's contract. Then it writes an adapter that says what to pass, what comes back, and any gaps.

### Names that stay in core

These names stay in the core text:

- `git` and `git worktree`.
- The verification drivers that `create-verification-skill` picks per repo: Playwright, Cypress, CDP, tmux, and HTTP.
- The TLA+ and Lean toolchain of the `statechart` skill and the formal verification skills.
- `jq` and `rg` as script dependencies.

No banned-name pattern matches these names, and a test of the shipped tables checks that each one passes the banned-name check. `port/allowed-names.tsv` holds a narrower kind of rule. Each row lets one ban through where its pattern covers the match, such as an approved download URL for the GitHub ban.

### Model rules become role rules

A rule written for one model becomes a rule for a role. For example, an "escalation" role runs only when the user names it or after two failed default runs. Effort is free text that apstack passes through unchanged.

### One skill runs another

One skill runs another with one fixed wording: read the sibling `SKILL.md` and follow it.

## Configuration

- Configuration is a folder of markdown files, `~/.config/apstack/`. A project overrides any file with a file of the same name in `.apstack/`.
- `models.md` is the role table. Its columns are role, model, effort, vendor, and fast.
- To build `models.md`, setup asks upstream's budget question. It lists the models through the worker adapter where the tool can, and asks the user otherwise. Then it proposes the table. Setup suggests fast off.
- Each capability has one file, copied from a shipped adapter or written by setup.
- A missing file means ask the user.
- A file that says "none" means skip an optional step with one line. On a required step, it means stop and offer to configure the capability.
- Each skill lists the capabilities it uses in its frontmatter. Before the skill starts, it checks them with one listing of the configuration folder.

## Install

- `npx skills add` copies the skill folders into `~/.agents/skills` and `~/.claude/skills`. There is no install script, and setup fetches nothing.
- The installer copies only skill folders. So shared files, shipped adapters, facts sheets, and the agent briefs live inside skill folders. Adapters and sheets live under `skills/setup-apstack/`.
- A slash-only skill carries the `disable-model-invocation` frontmatter key. It also carries a Codex `agents/openai.yaml` file with `allow_implicit_invocation: false`.
- apstack writes the skills it generates in a project to `.agents/skills/`, with a relative symlink from `.claude/skills/`. Where it cannot make a symlink, it writes a copy.

## Upkeep

- Upstream sits on the `vendor` branch. Each sync is a merge into `main` that lands as a merge commit, never a squash or a rebase, so the next sync keeps the ancestry.
- A version is upstream's version plus a counter, such as `0.15.51-a1`.
- Presets and sheets carry the label "unproven" until each has run a real task.

These tables grant exemptions from the port checks. The owner reviews every row that a PR adds or changes in them:

- `port/moves.tsv` lists the approved moves. A file at a move's destination is compared with the move's source in `vendor`.
- `port/adapters-and-sheets.tsv` declares each adapter and facts-sheet file by path. The banned-name check skips only these files and the repo's own metadata.
- `port/allowed-names.tsv` holds the allow rules, one ban each.
- `port/name-exceptions.tsv` and `port/hunk-exceptions.tsv` record single lines and single hunks that the checks accept.
- The `deferred` and `removed` rows of `port/ledger.tsv`.

`python3 port/checks.py report` lists those rows against `main`, plus every ban a PR drops or changes. CI prints the list on every PR. [`port/README.md`](port/README.md) shows how a port PR records its exceptions.

A skill counts as ported when all of these hold:

- The banned-name check passes.
- Its diff against `vendor` touches only lines that named a tool.
- The ledger records each exception.
- For a hub skill, it has run a real task end to end.

## Build order

1. Baseline, checks, and ledger.
2. The hub: `poteto-mode` with its playbooks and worker rules, `setup-apstack`, `models.md`, and the worker adapters for Orca and for a harness's own subagents.
3. Proof of the hub. Port the first batch of remaining skills in this repo through Orca.
4. The remaining skills, in batches.
5. The T3 Code and Grok Build adapters, and the Codex, Grok Build, and Gemini sheets.
