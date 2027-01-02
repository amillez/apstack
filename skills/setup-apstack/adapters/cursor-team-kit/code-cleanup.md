# Clean up code with Cursor's `deslop` text

**Works when** `git rev-parse --is-inside-work-tree` prints `true`, with Git 2.30 or later, and the repository has the base branch. The pass runs no other tool.

Do the pass yourself. Follow the text below the line, and edit the files in the working tree.

- Where the text says "main", use the base branch that the caller passes. `git diff --merge-base refs/heads/<base> --` prints the diff, with the changes that are not committed yet. For a branch that only the remote has, the name is `refs/remotes/<remote>/<base>`. `git status --short --untracked-files=all` also lists each new file that Git does not track.
- When the caller passes files, edit only those.
- In the final summary, name each thing that you changed.

The text is the skill `deslop` of Cursor's plugin `cursor-team-kit`, without its frontmatter. Copyright (c) 2026 Cursor, under the MIT License in `adapters/cursor-team-kit/LICENSE` of the `setup-apstack` skill's folder.

---

# Remove AI code slop

Check the diff against main and remove AI-generated slop introduced in the branch.

## Focus Areas

- Extra comments that are unnecessary or inconsistent with local style
- Defensive checks or try/catch blocks that are abnormal for trusted code paths
- Casts to `any` used only to bypass type issues
- Deeply nested code that should be simplified with early returns
- Other patterns inconsistent with the file and surrounding codebase

## Guardrails

- Keep behavior unchanged unless fixing a clear bug.
- Prefer minimal, focused edits over broad rewrites.
- Keep the final summary concise (1-3 sentences).
