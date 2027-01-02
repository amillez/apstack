# Drive a command-line program with Cursor's `control-cli` text

**Works when** the project has a harness of its own that drives the program, or when `tmux`, Python, Expect, or Node with a PTY library can open a terminal in this session. `python3 -c 'import pty; pty.openpty()'` opens one and closes it again, and fails where Python cannot. That `tmux` prints a version does not show that it can.

Follow the text below the line with the command, the folder, the environment, and the keys that the caller passes. Return the screen after each step, the exit code, and the paths of the captured files. Keep those files when you clean up. The text leaves these points open:

- **Size.** With tmux, add `-x 120 -y 40` to `new-session`. In a PTY script, run `stty rows 40 cols 120` on the terminal before the program starts, such as `subprocess.run(["stty", "rows", "40", "cols", "120"], stdin=slave_fd)`.
- **Special keys.** tmux takes names, such as `Enter`, `Up`, `Escape`, and `C-c`. A PTY script writes codes: `\r` for Enter, `\x1b` for Escape, and `\x1b[A`, `\x1b[B`, `\x1b[C`, and `\x1b[D` for the up, down, right, and left arrows. After the program prints `\x1b[?1h`, the arrows are `\x1bOA` to `\x1bOD`. Ctrl-C is `\x03`. It interrupts only a program that has this terminal as its controlling terminal. `pty.fork()` starts the program that way, and the `Popen` call below does not.
- **Screen.** A PTY script reads the raw output, which is not the screen of a full-screen program. Feed it to a terminal emulator library, such as `pyte` for Python, installed outside the project, and return the text that the library shows. Without one, say that you return raw output.
- **Exit code.** With tmux, end the `new-session` command with `\; set-option -t "$SESSION:" remain-on-exit on`. When the program has ended, `tmux display-message -pt "$SESSION:" '#{pane_dead_status}'` prints the code. It prints nothing after a signal, and `'#{pane_dead_signal}'` then prints which one. In a PTY script, `proc.wait()` returns the code after `Popen`, and `os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])` after `pty.fork()`. Both are negative after a signal.

The text is the skill `control-cli` of Cursor's plugin `cursor-team-kit`, without its frontmatter. Copyright (c) 2026 Cursor, under the MIT License in `adapters/cursor-team-kit/LICENSE` of the `setup-apstack` skill's folder.

---

# Control CLI

Use a repeatable local harness to exercise an interactive CLI instead of poking at it manually. First reuse the repo's own test/demo harness if it exists; otherwise assemble a temporary harness from standard local tools.

## What It Is Used For

- Reproducing CLI/TUI bugs with deterministic input.
- Verifying keyboard flows, prompts, interrupts, resize behavior, and terminal layout.
- Capturing before/after transcripts for bug fixes.
- Profiling startup time, slow operations, hangs, or memory growth.
- Recording a short terminal demo when output is easier to show than explain.

## Harness Loop

1. Identify the command under test and the smallest reproducible workspace.
2. Discover existing local harnesses: package scripts, e2e tests, demo recorders, expect scripts, or PTY helpers.
3. If no harness exists, launch the CLI in an isolated terminal session with deterministic env vars.
4. Capture the current screen before interacting.
5. Send one action at a time: text, Enter, arrows, Escape, Ctrl-C, resize.
6. Wait for a concrete screen pattern or prompt before the next action.
7. Save the transcript and any profile artifacts.
8. Kill the session cleanly.

## Harness Options

- Repo-native harness: prefer checked-in scripts because they know the app's startup, env, and prompts.
- `tmux`: managed sessions, `capture-pane`, `send-keys`, attach/detach.
- PTY probe: use a short Python, Node, or Expect script when tmux is unavailable.
- Runtime inspector: use Node or Bun inspector for CPU profiles, heap snapshots, and live evaluation.
- Terminal recorder: use repo-local demo tools or asciinema-compatible tools when the user asks for a demo.

## Minimal tmux Harness

```bash
SESSION="cli-harness-$(date +%s)"
tmux new-session -d -s "$SESSION" -- <command-under-test>
tmux capture-pane -pt "$SESSION"
tmux send-keys -t "$SESSION" "help" Enter
tmux capture-pane -pt "$SESSION"
tmux kill-session -t "$SESSION"
```

For Node CLIs:

```bash
NODE_OPTIONS="--inspect=127.0.0.1:0" tmux new-session -d -s "$SESSION" -- <node-cli-command>
```

Read the terminal output to find the inspector URL, then use Chrome DevTools-compatible tooling if profiling is needed.

## Minimal PTY Harness

Use a PTY script when you need deterministic waits in a repo that does not have tmux or a demo harness. Keep it temporary unless the user asks to add a reusable test.

```python
import os
import pty
import select
import subprocess
import time

master_fd, slave_fd = pty.openpty()
proc = subprocess.Popen(
    ["<command>", "<arg>"],
    stdin=slave_fd,
    stdout=slave_fd,
    stderr=slave_fd,
    close_fds=True,
)
os.close(slave_fd)

deadline = time.time() + 30
buffer = b""
while time.time() < deadline:
    ready, _, _ = select.select([master_fd], [], [], 0.25)
    if not ready:
        continue
    chunk = os.read(master_fd, 4096)
    buffer += chunk
    if b"<ready text>" in buffer:
        os.write(master_fd, b"help\n")
        break

print(buffer.decode(errors="replace"))
proc.terminate()
os.close(master_fd)
```

If the CLI needs richer terminal control, use `pty.fork()` or an existing PTY library.

## Profiling Recipes

- Startup regression: capture baseline and treatment startup timings under the same machine, env, and command.
- Slow operation: start a CPU profile, perform the operation, stop the profile, and compare top self-time functions.
- Memory leak: force GC if available, take a heap snapshot, perform the operation repeatedly, force GC again, and take another snapshot.
- Hang: capture the screen, active handles/resources, and a stack/CPU sample before interrupting.

## Guardrails

- Prefer deterministic waits over sleeps. If you must sleep, explain why.
- Do not send credentials or destructive commands into a controlled session.
- Keep the harness in `/tmp` unless the repo already has a testing/demo harness.
- Do not hard-code paths from another repository. Adapt commands to the current repo's scripts and runtime.
- Clean up tmux sessions, temp dirs, inspector processes, and demo artifacts unless the user asks to keep them.
