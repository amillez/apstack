# Port a file

The checks in `port/checks.py` hold each port to the rules in [`DESIGN.md`](../DESIGN.md#upkeep). Follow these steps to port one file and record any change the checks do not accept on their own.

1. Edit the file. Change only the lines that name a tool, product, or bot.
2. Set the file's row in `port/ledger.tsv` to `ported`.
3. Stage your changes. The checks read the Git index.
4. Run `python3 -B port/checks.py`.
5. For each hunk that check B rejects and that you mean to keep, add a row to `port/hunk-exceptions.tsv`. Copy the path, the vendor lines, and the digest from the failure, and write the reason.
6. Stage the table and run the checks again.
7. Run `python3 -B port/checks.py report`. Check that it lists only the rows you meant to add.

## Example: port the `how` skill

The port of `skills/how/SKILL.md` makes three changes:

- It declares the capability that the skill uses, in the last two lines of the frontmatter.
- It replaces the line that names the `Task` tool with the fixed wording from [`DESIGN.md`](../DESIGN.md#fixed-wording).
- It splits the replaced sentence into two paragraphs, which no rule allows on its own.

```diff
@@ -4,0 +5,2 @@ disable-model-invocation: true
+metadata:
+  apstack-capabilities: subagent
@@ -15 +17,3 @@
-Spawn one Task subagent with `subagent_type: generalPurpose` and `readonly: true` that explores and explains in one pass. Give it the user's question and this brief:
+Use the `subagent` capability (rules in [config.md](../setup-apstack/references/config.md)) to start one read-only subagent that explores and explains in one pass.
+
+Give it the user's question and this brief:
```

The declaration needs no exception. Check B accepts those two lines when all of these hold:

- They are the last two lines of the frontmatter. If the vendor frontmatter already has `metadata:`, add only the second line, directly under it.
- The names are sorted, with one space between them, and each one has a section in [`capabilities.md`](../skills/setup-apstack/references/capabilities.md).
- They are the same names that the skill's core files use in the words "the `<name>` capability".
- The body of the `SKILL.md` links to `../setup-apstack/references/config.md`. Put the link at the first capability the body names. If it names none, put the link where it fits.

Check B rejects the second hunk, because it adds more nonblank lines than it removes:

```
FAIL check B (1:1 diff): skills/how/SKILL.md: hunk at vendor lines 15,1 (digest d0572d059f30) adds 2 nonblank line(s) for 1 removed. ...
```

The port PR adds one row to `port/hunk-exceptions.tsv`:

```
skills/how/SKILL.md	15,1	d0572d059f30	Separate how the subagent starts from what it receives.
```

With the row staged, checks A, B, and C pass, and the report lists it for the owner. A row covers only that exact hunk. If a later edit changes the hunk, its digest changes, and check B fails again.

## Pick the table for a change

| Change | Table |
| --- | --- |
| A hunk that check B rejects | `port/hunk-exceptions.tsv`, one row per hunk |
| One line of core text that must keep a banned name | `port/name-exceptions.tsv`, one row per line |
| A file that moves to a new path | `port/moves.tsv`, one row per file or folder |
| A new adapter or facts-sheet file | `port/adapters-and-sheets.tsv`, one row per file |
| A pattern that one ban must let through everywhere | `port/allowed-names.tsv`, one row per ban |

The owner reviews every row in these tables.
