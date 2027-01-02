# Port a file

The checks in `port/checks.py` hold each port to the rules in [`DESIGN.md`](../DESIGN.md#upkeep). Follow these steps to port one file and record any change the checks do not accept on their own.

1. Edit the file. Change only the lines that name a tool, product, or bot, and the lines that [delegate in plain words](../DESIGN.md#lines-that-delegate-in-plain-words). One upstream line is often a whole paragraph. On a line that you change, keep each sentence that names no tool byte for byte, unless a rule in `DESIGN.md` asks to change it. A command that the agent runs itself, and that no capability covers, stays as upstream wrote it. Add its name to the list in [`DESIGN.md`](../DESIGN.md#names-that-stay-in-core). A line that you delete with no replacement needs a row with the reason, as in step 5. A comment, or a line with no letter or digit, is not a replacement. In the [user docs](../DESIGN.md#user-docs), which are `README.md`, `docs/guide/`, and `skills/poteto-help/`, a skill's name in backticks or in bold stays as upstream wrote it. The checks skip those two bans there, and no others.
2. Set the file's row in `port/ledger.tsv` to `ported`.
3. Stage your changes. The checks read the Git index.
4. Run `python3 -B port/checks.py`.
5. For each hunk that check B rejects and that you mean to keep, add a row to `port/hunk-exceptions.tsv`. Copy the path, the vendor lines, and the digest from the failure, and write the reason. A changed line that delegates in plain words needs a row even when check B accepts its hunk. [This script](#get-the-digest-of-an-accepted-hunk) prints the vendor lines and the digest of such a hunk.
6. For each sentence that check B prints as reworded or dropped, put upstream's sentence back. If a rule in `DESIGN.md` asks for the change, keep only the words that the rule changes, and add a row to `port/sentence-exceptions.tsv`. Copy the path and the sentence from the failure. The reason names the rule or the section and accounts for every changed word. That a sentence reads better, or means the same, is not a reason.
7. Stage the tables and run the checks again.
8. Run `python3 -B port/checks.py report`. Check that it lists only the rows you meant to add.

## Example: port the `how` skill

This example port of `skills/how/SKILL.md` makes four changes. The real port makes only the first three, and keeps the replaced line in one paragraph:

- It declares the capability that the skill uses, in the last two lines of the frontmatter.
- It opens the body with the start check, right under the title.
- It replaces the line that names the `Task` tool with the fixed wording from [`DESIGN.md`](../DESIGN.md#fixed-wording).
- It splits the replaced sentence into two paragraphs, which no rule allows on its own.

```diff
@@ -4,0 +5,2 @@ disable-model-invocation: true
+metadata:
+  apstack-capabilities: subagent
@@ -8,0 +11,2 @@ disable-model-invocation: true
+Run the start check before anything below, and before you open a playbook or read the project. Your first command is `grep -m1 '^  apstack-capabilities:' <this file>; ls ~/.config/apstack .apstack`, run on its own from the project root. A capability on that list with no file in either folder is missing. The user chooses the tool behind each capability (rules in [config.md](../setup-apstack/references/config.md)). Read those rules next, with the project's files in the same command, also run from the project root: `cat <config.md>; tail -n +1 .apstack/*.md`. Then ask the user about every missing file before any other work.
+
@@ -15 +19,3 @@ If the scope is ambiguous, state your interpretation and explore. The user can r
-Spawn one Task subagent with `subagent_type: generalPurpose` and `readonly: true` that explores and explains in one pass. Give it the user's question and this brief:
+Use the `subagent` capability to start one read-only subagent that explores and explains in one pass.
+
+Give it the user's question and this brief:
```

The declaration and the start check need no exception. Check B accepts them when all of these hold:

- The declaration is the last two lines of the frontmatter. If the vendor frontmatter already has `metadata:`, add only the second line, directly under it, above the vendor's fields.
- The names are sorted, with one space between them, and each one has a section in [`capabilities.md`](../skills/setup-apstack/references/capabilities.md).
- The names are the same ones that the skill's core files use in the words "the `<name>` capability".
- The body of the `SKILL.md` opens with this exact line, right under the title, followed by a blank line. A body with no title opens with it. Copy it from here. Check B fails a declaring `SKILL.md` without it. It fails a second copy, and the line in any other core file, even when the copy replaces a tool line.

  ```
  Run the start check before anything below, and before you open a playbook or read the project. Your first command is `grep -m1 '^  apstack-capabilities:' <this file>; ls ~/.config/apstack .apstack`, run on its own from the project root. A capability on that list with no file in either folder is missing. The user chooses the tool behind each capability (rules in [config.md](../setup-apstack/references/config.md)). Read those rules next, with the project's files in the same command, also run from the project root: `cat <config.md>; tail -n +1 .apstack/*.md`. Then ask the user about every missing file before any other work.
  ```

Check B rejects the last hunk, because it adds more nonblank lines than it removes:

```
FAIL check B (1:1 diff): skills/how/SKILL.md: hunk at vendor lines 15,1 (digest 70f80173e756) adds 2 nonblank line(s) for 1 removed. ...
```

The port PR adds one row to `port/hunk-exceptions.tsv`:

```
skills/how/SKILL.md	15,1	70f80173e756	Separate how the subagent starts from what it receives.
```

With the row staged, checks A, B, and C pass, and the report lists it for the owner. A row covers only that exact hunk. If a later edit changes the hunk, its digest changes, and check B fails again.

Outside the recorded exceptions and [two cases that it misses](#example-keep-a-reworded-sentence), check B proves that only lines and sentences with a banned name changed, and that no line vanished. It cannot prove that a replacement keeps the instruction, that a sentence which the port adds belongs there, or that the lines and sentences of one rewritten hunk keep their order. The owner reviews the word diff for that, as in `git diff --word-diff vendor -- <file>`.

## Example: keep a reworded sentence

The port of `skills/interrogate/SKILL.md` changes a line that names a tool. The same line holds a sentence that names none, and the port changes one word of it. Check B prints upstream's sentence at the end of the failure:

```
FAIL check B (1:1 diff): skills/interrogate/SKILL.md: hunk at vendor lines 17,1 (digest b8f15ee1d75a) rewords or drops a sentence with no banned name. Put it back word for word, or record it in port/sentence-exceptions.tsv with a reason: Read the `interrogate reviewers` line in place of `arena runners`.
```

`DESIGN.md` moves the roles from lines in a rule file to rows in `models.md`, so the sentence stays changed, with this row:

```
skills/interrogate/SKILL.md	Read the `interrogate reviewers` line in place of `arena runners`.	DESIGN.md, "Configuration": the reviewers are rows of `models.md`, so "line" becomes "rows". No other word changes.
```

Check B ends a sentence at the end of a line or a table cell, and at a period, a question mark, or an exclamation mark, with any closing marks, before a space. It knows the abbreviations "e.g." and "i.e.", and no others. A clause after a colon or a dash belongs to its sentence. The check misses two cases, an end before a closing HTML tag and a cell in a table row with no leading pipe. The vendor snapshot has neither.

A row covers one place in its file. If the file rewords the same sentence in a second place, record that hunk in `port/hunk-exceptions.tsv`. A sentence in a hunk that has a row there needs no row of its own.

## Get the digest of an accepted hunk

Check B prints a digest only for a hunk that it rejects. To list every hunk of a staged file, run this from the root of the repository, with the file's path on the first line:

```sh
python3 -B - <path> <<'PY'
import sys
sys.path.insert(0, "port")
import checks
repo, path = checks.Repo(), sys.argv[1]
mine = checks.git("hash-object", "-w", "--stdin", stdin=repo.declaration(path).rest.encode()).stdout.strip()
for hunk in repo.hunks(repo.vendor[repo.source(path)].blob, mine):
    print(hunk.lines, hunk.digest, hunk.added)
PY
```

## Pick the table for a change

| Change | Table |
| --- | --- |
| A hunk that check B rejects, a deleted line included | `port/hunk-exceptions.tsv`, one row per hunk |
| A changed line that delegates in plain words | `port/hunk-exceptions.tsv`, one row for its hunk |
| A sentence with no banned name that a rule asks to change, on a line that names a tool | `port/sentence-exceptions.tsv`, one row per sentence |
| One line of core text that must keep a banned name | `port/name-exceptions.tsv`, one row per line |
| A file that moves to a new path | `port/moves.tsv`, one row per file or folder |
| A new adapter or facts-sheet file | `port/adapters-and-sheets.tsv`, one row per file |
| A pattern that one ban must let through everywhere | `port/allowed-names.tsv`, one row per ban |
| Text that an adapter copies from a source that is not in `vendor` | `port/copied-text.tsv`, one row per file |
| A claim in a file that apstack added under `skills/`, and what shows it | `port/proofs.tsv`, one row per claim |

A row of `port/copied-text.tsv` is for everything below the file's first `---` line, or for the whole file when it has none. It says how many lines that is, and holds the first 12 characters of their SHA-256 digest. Check B fails when those lines change, or when the `---` line goes, moves, or is there twice. The lines above it are apstack's own. To compare a row with its source, run this on the adapter and on the source file at the commit in the row. Both print the row's digest:

```sh
tail -n <lines> <file> | shasum -a 256 | cut -c 1-12
```

The [eval set](evals/README.md) measures how often a session follows the text that the port added.

In `port/proofs.tsv`, `proven` is `yes` when a run showed the claim. It is `read` when only documentation, help output, or source code says it, and `no` when nothing has shown it yet. "Docs" in a row about the Claude Code sheet are the pages at `https://code.claude.com/docs/en/`.

The golden `.out` files of the `statechart` tests need no row for the upstream `pstack` paths in them. Check A lets that one name through while their ledger status is `verbatim`.

The owner reviews every row in these tables.
