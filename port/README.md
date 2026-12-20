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

The port of `skills/how/SKILL.md` replaces one line that names the `Task` tool. It also makes two changes that no rule allows on its own:

- It adds the capabilities line to the frontmatter, as `DESIGN.md` asks.
- It splits the replaced sentence into two paragraphs.

```diff
@@ -4,0 +5 @@ disable-model-invocation: true
+capabilities: [subagent]
@@ -15 +16,3 @@
-Spawn one Task subagent with `subagent_type: generalPurpose` and `readonly: true` that explores and explains in one pass. Give it the user's question and this brief:
+Use the subagent adapter to start one read-only worker that explores and explains in one pass.
+
+Give it the user's question and this brief:
```

Check B rejects both hunks, because each one adds more nonblank lines than it removes:

```
FAIL check B (1:1 diff): skills/how/SKILL.md: hunk at vendor lines 4,0 (digest 8e19e7926485) adds 1 nonblank line(s) for 0 removed. ...
FAIL check B (1:1 diff): skills/how/SKILL.md: hunk at vendor lines 15,1 (digest 76c56a8702ce) adds 2 nonblank line(s) for 1 removed. ...
```

The port PR adds two rows to `port/hunk-exceptions.tsv`:

```
skills/how/SKILL.md	4,0	8e19e7926485	Declare the required subagent capability per DESIGN.md.
skills/how/SKILL.md	15,1	76c56a8702ce	Separate the adapter invocation from what the worker receives.
```

With the rows staged, checks A, B, and C pass, and the report lists the two rows for the owner. A row covers only that exact hunk. If a later edit changes the hunk, its digest changes, and check B fails again.

## Pick the table for a change

| Change | Table |
| --- | --- |
| A hunk that check B rejects | `port/hunk-exceptions.tsv`, one row per hunk |
| One line of core text that must keep a banned name | `port/name-exceptions.tsv`, one row per line |
| A file that moves to a new path | `port/moves.tsv`, one row per file or folder |
| A new adapter or facts-sheet file | `port/adapters-and-sheets.tsv`, one row per file |
| A pattern that one ban must let through everywhere | `port/allowed-names.tsv`, one row per ban |

The owner reviews every row in these tables.
