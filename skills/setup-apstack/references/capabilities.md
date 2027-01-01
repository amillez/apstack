# Capability contracts

A capability is something a skill needs from a tool that the user chooses. This file has one section per capability, and the section's name is also the name of its configuration file. An adapter is the content of that file. It tells an agent how one tool meets the contract.

Setup reads this file before it wraps one of the user's own skills. It compares that skill with the contract, then writes an adapter that covers each point under "The adapter says". When the tool cannot meet a point, the adapter says so on that point, so the caller does not assume it.

An adapter starts with what must be true for it to work in this session, and how to check that. Setup makes that check before it suggests the adapter.

## `subagent`

Start an agent that works for this one and reports back.

**The caller passes:**

- The brief. It stands alone and gives absolute paths instead of pasted files.
- The model, effort, and fast setting from the role's row, or `session`.
- Whether the agent is read-only or may write, and the folder it works in.
- Whether the caller waits or the agent runs in the background.

**What comes back:** an id at the start, a notice when the agent ends, and its final report. A rejected model comes back as an error, not as a run on another model.

**The adapter says:**

- How to pass each field above, and which fields the tool lacks.
- How to start several agents at once, and the limit.
- What read-only blocks, and which tools the agent loses with it.
- How to list the available models and the effort levels of each, and how to check which model and effort an agent ran on.
- How to wait for a result when the tool runs agents only in the background.
- How to check on, message, and stop a running agent.
- How to resume an agent that has ended, or that the tool cannot.
- Whether an agent can start agents of its own.

## `isolated-worker`

Start an agent on its own machine or in its own checkout, so it can run the app and push a branch without touching the user's files.

**The caller passes:**

- Everything the section above lists for a subagent.
- The repository, and the pushed branch or commit to start from.

**What comes back:** an id or a link, a report, and a pushed branch when the worker changed code. The caller can read the worker's state while it runs.

**The adapter says:**

- Everything that the `subagent` section asks of its adapter, such as how to list the models.
- Where the worker runs, and whether it keeps running when the user's computer is off.
- What must be pushed first, and how to name the starting branch.
- Which credentials, services, and local files the worker can reach.
- How a worker on another machine gets a file that exists only here, such as the rules file that its brief names.
- How the worker learns the location of the `store`, and whether it can reach it.
- What is lost when its machine dies.
- How to use a local git worktree when no other host is available.
- How to clean up after it.

## `store`

Keep a coordinator's records where a replacement can find them after the coordinator or a worker dies.

**The caller passes:** a file name and its text. The records are decision trails, and each agent's id, state, and expected runtime.

**What comes back:** a location that the coordinator, its workers, and a replacement can all read.

**The adapter says:**

- The path or the command to read, write, and list records.
- Who can write, including workers on other machines.
- Whether two agents can write to the same record safely. If not, each agent writes its own.
- How long records last, and who else can read them.

## `wake-up`

Start a new turn in this chat later, without the user.

**The caller passes:**

- The prompt for that turn, with the files to read again.
- A fixed interval, or an event to watch for with a long interval as the fallback.
- The condition that ends the wake-ups.

**What comes back:** a new turn with that prompt each time, and a way to cancel it.

**The adapter says:**

- How to start, list, and cancel a wake-up.
- The shortest and longest interval.
- How the end of a background watcher wakes the chat.
- Whether a wake-up survives the end of the session or a sleeping computer.

## `forge`

Work with pull requests on the service that hosts the repository.

**The caller passes:** the repository and what the operation needs, such as a pull request number, a branch, a commit, or search words and a count. Text to post goes in a file. Text from comments never goes into a shell command.

**What comes back:** the pull request's link, and its state as read back from the service after each write.

**The adapter says how to do each of these:**

- Tell whether this service hosts the repository.
- Open a pull request that is ready for review, with a title, a body from a file, and a base branch.
- Read its state, head, base, author, and merge time.
- Read whether it conflicts with its base, whether it is behind its base, and whether a required approval is still missing. Each answer is yes, no, or unknown. The caller never reads unknown as no.
- Read its description, its commits, and its diff.
- List the user's own pull requests in every state, with one command that prints a JSON array such as `[{"number": 1, "state": "open", "head": "<branch>"}]`. `state` is exactly `open`, `draft`, `closed`, or `merged`, in lowercase, and an open draft is `draft`. The adapter turns the values of its service into these.
- Find the pull requests that a commit belongs to.
- List pull requests of any author, by words in their text or the latest ones.
- Edit its title, body, or base branch.
- Read review threads and comments, reply in a thread from a file, and resolve a thread.
- Post a comment on the pull request itself, from a file.
- Read the checks once, watch them until they finish, and run a failed check again.
- Watch one pull request, or a stack while it lands.
- Merge one pull request, and turn on merge when ready.

When the service cannot do one of these, the adapter says `unsupported` for it.

It also says whether a merge takes other pull requests with it, whether a merge queue can delay it, and which approvals the service enforces.

## `drive-ui`

Use a running app the way a user does, and bring back evidence.

**The caller passes:** the app or address to drive, the steps, and what to capture.

**What comes back:** what the screen showed after each step, and the paths of the captured files.

**The adapter says:**

- Which kinds of app it drives, such as a web page, a desktop app, or a phone app.
- How to start the app or attach to a running one.
- How to click, type, scroll, and wait for a state.
- How to take a screenshot or a recording, and compare two images.
- How to run code in the app, and capture a CPU profile, a heap snapshot, or a trace.
- How to close what it opened.

## `drive-cli`

Use a command-line or full-screen terminal program the way a user does, and bring back evidence.

**The caller passes:** the command, its folder and environment, the keys to send, and what to capture.

**What comes back:** the output or the screen text after each step, the exit code, and the paths of the captured files.

**The adapter says:**

- How to start the program in a real terminal of a set size.
- How to send text and special keys, and wait for a state.
- How to read the screen, the full output, and the exit code.
- How to capture a recording or a CPU profile.
- How to stop the program and what it started.

## `code-cleanup`

Remove needless code from a diff before it is committed.

**The caller passes:** the diff or the files, and the base branch.

**What comes back:** edits in the working tree that keep the behavior, and a short list of what changed.

**The adapter says:**

- What to run, and how to limit it to the diff.
- Whether it edits the files or only reports.
- What it removes, and what it leaves alone.

## `render-visual`

Turn a text diagram or a set of numbers into a picture.

**The caller passes:** the diagram source or the data, the kind of picture, and the output path.

**What comes back:** an image file, or a picture shown in the reply. On failure, the error comes back and the caller shows the source text instead.

**The adapter says:**

- Which inputs and output formats it takes.
- Its size limits, and how to raise them for a large diagram.
- How to set colors, including a dark theme.
- How to show the result to the user.

## `generate-image`

Draw a picture from a description, for an idea that a text diagram cannot show.

**The caller passes:** what to draw, the style, a few short labels, and the earlier picture when this one adds to it.

**What comes back:** an image file, or a picture shown in the reply.

**The adapter says:**

- How to ask for a picture, and how to build on an earlier one.
- The output formats and sizes.
- How much label text it draws reliably.
- How to show the result to the user.

## `show-video`

Show the user a video file that the agent made.

**The caller passes:** the path of a finished video file.

**What comes back:** a video the user can play from the reply.

**The adapter says:**

- How to put the video in the reply.
- The formats it plays, and the limits on size and length.
- The size at which the user sees it.
- What to give the user when it cannot play, such as the path.
