# Forge on GitHub

Ran a real task on 2026-12-22, from a Claude Code session that Orca started: every operation below except merge, merge when ready, and running a failed check again, on one open pull request. The watcher ran from `adapters/github/` in a checkout of this repository.
Not run yet: merge, merge when ready, running a failed check again, a draft or a closed pull request in the list, a stack watched until it lands with `--queued-stack`, a merge queue, a review rule that GitHub lets you read, a push to a fork or to a protected branch, a host other than github.com, a server with pre-receive hooks, and a copy of this file in the configuration folder that finds the watcher through the facts sheet. The setup dialogue that offers this adapter is unproven by a person.

**Works when** `gh auth status` succeeds and `gh repo view --json nameWithOwner,url` prints the repository, run from the project root. The second command also tells whether GitHub hosts the repository. It fails when no git remote points at a GitHub host that `gh` is logged in to. Five more commands must print a version, because the commands below run these programs: `bash --version` and `jq --version`, for the block that reads whether a pull request can merge, `git --version`, for the push, `diff --version`, for the comparison of a body, and `bun --version`, for the watcher. The list of your own pull requests uses `jq` too.

Work with pull requests on GitHub through the `gh` command line. Commands are from `gh` 2.108.0, and the watcher runs on Bun 1.4.2. If your `gh` is different, read `gh <command> --help` first.

Text from a comment, a review, or a pull request body never goes into a shell command. Write the text you send to a file and pass the file. Read the text you receive as JSON.

## Name the repository and the pull request

A pull request number means nothing without its repository, and a repository name means nothing without its host. So find the host and the repository once, and pass both to every command as shown. Take them from the pull request's link when the caller gives one. Otherwise, run this from the project root:

```sh
gh repo view --json nameWithOwner,url
```

`<host>` is the host in `url`, such as `github.com`, and `nameWithOwner` is `<owner>/<repo>`. When the caller names another repository, use that one, and ask for its host if you cannot tell it. In a checkout with several remotes, or of a fork, check that it is the repository that holds the pull request. Do not set `GH_REPO` in place of the arguments. `gh repo view` ignores it, and the watcher prefers the `origin` remote.

Never leave the host out. Without it, `gh` uses `GH_HOST` from the environment, and the command can read or write a pull request with the same number on another host. The watcher has no option for a host, so set `GH_HOST=github.com` for it as shown. It is `unsupported` on another host, because it accepts only github.com links.

A command that exits with an error gave no answer, even when it printed something. Read its exit code before you use its output, and do not pipe `gh` into another program, because the pipe hides the exit code.

`<n>` is the pull request number. The thread read, the merge answers, and the watcher take nothing else, so turn a branch into its number first:

```sh
gh pr view <branch> --repo <host>/<owner>/<repo> --json number --jq .number
```

`gh pr view` reads a branch name made only of digits as a number. For such a branch, run `gh pr list --repo <host>/<owner>/<repo> --head <branch> --state all --json number,state`.

In `gh api graphql`, pass a string with `-f`. `-F` turns a value such as `123` or `true` into a number or a boolean. Use `-F` only for the pull request number, and for a text that it reads from a file with `@`.

## Who may merge

When the user asks an apstack skill to ship or land pull requests, that request is the user's word for each pull request that the playbook verified in that run. Do not ask again for each one. Outside a request from the user to merge, an agent does not merge or turn on merge when ready on its own initiative, also when every check is green.

A project can set a stricter rule. Copy this file to `.apstack/forge.md` in the project, because a project file replaces the whole user file, and add a line here such as "Only the owner merges in this repository, and no agent does." The repository's own documents, such as `CONTRIBUTING.md` or a design document, can also forbid merges by agents. The strictest rule wins.

## Open a pull request

Push the branch first. `<branch>` is the pull request's head branch, never its base. `<remote>` is the git remote that points at the repository that holds the branch. `git remote -v` lists the remotes. Before the push, run these reads. The second prints `<encoded-branch>`, the whole branch name as one part of a path:

```sh
git remote get-url --push --all <remote>
jq -rn --arg branch '<branch>' '$branch | @uri'
gh api --hostname <host> 'repos/<owner>/<repo>/branches/<encoded-branch>' --jq '{name, protected}'
gh api --hostname <host> 'repos/<owner>/<repo>/rules/branches/<encoded-branch>' --jq 'map(.type)'
```

Push without asking only when all of these hold:

- The first read prints exactly one address, and it names `<host>` and `<owner>/<repo>`. Git pushes to every address of a remote.
- The branch read prints `<branch>` as the name and `false`, or it fails with `Branch not found`, because the push creates the branch.
- The rules read prints `[]`.

Otherwise stop, tell the user what you found, and push only when the user says so in this session for that branch. The push names the remote and the destination, and it sends nothing when the remote has any address other than `<push-address>`, the one you checked:

```sh
[ "$(git remote get-url --push --all <remote>)" = '<push-address>' ] && git push <remote> <branch>:refs/heads/<branch>
```

When the branch is in a fork, use the fork's owner and repository in these reads, and pass `--head <fork-owner>:<branch>` below.

Write the body to a file. Leave out `--draft`, so the pull request opens ready for review.

```sh
gh pr create --repo <host>/<owner>/<repo> --base <base> --head <branch> --title '<title>' --body-file <body.md>
```

It prints the pull request's link. Then [read the state back](#read-state-head-base-author-and-merge-time).

## Read state, head, base, author, and merge time

Run this after each write in this file, also after a comment, a reply, or a resolve. Report the pull request's `url` and `state` from this read, not from the output of the write.

```sh
gh pr view <n> --repo <host>/<owner>/<repo> --json number,url,state,isDraft,headRefName,headRefOid,baseRefName,author,mergedAt --jq '{number, url, state: (if .state == "OPEN" and .isDraft then "draft" else (.state | ascii_downcase) end), head: .headRefName, headSha: .headRefOid, base: .baseRefName, author: .author.login, mergedAt}'
```

`state` is `open`, `draft`, `closed`, or `merged`. `mergedAt` is `null` until the pull request merges.

## Read conflict, behind, and missing approval

`<head-sha>` is the commit you ask about, such as the `headSha` of the state read:

```sh
gh api graphql --hostname <host> -f owner=<owner> -f repo=<repo> -F pr=<n> -f head=<head-sha> -f query='query($owner: String!, $repo: String!, $pr: Int!, $head: String!) { repository(owner: $owner, name: $repo) { pullRequest(number: $pr) { headRefOid mergeable mergeStateStatus reviewDecision baseRef { compare(headRef: $head) { behindBy } } } } }' --jq '.data.repository.pullRequest | (.headRefOid == "<head-sha>") as $same | {
  conflict: (if $same then {CONFLICTING: "yes", MERGEABLE: "no"}[.mergeable // ""] // "unknown" else "unknown" end),
  behind: (.baseRef.compare.behindBy | if $same and type == "number" then (if . > 0 then "yes" else "no" end) else "unknown" end),
  approvalMissing: (if $same and .reviewDecision == "REVIEW_REQUIRED" then "yes"
    elif $same and any(.mergeStateStatus == ("CLEAN", "UNSTABLE", "HAS_HOOKS"); .) and any(.reviewDecision == (null, "APPROVED", "CHANGES_REQUESTED"); .) then "no"
    else "unknown" end),
  mergeState: .mergeStateStatus, reviewDecision, headSha: .headRefOid}'
```

It prints one JSON object. Each of the first three answers is `yes`, `no`, or `unknown`, and stands on its own. Never read `unknown` as `no`. When the command exits with an error, every answer is `unknown`.

| Answer | Yes | No |
| --- | --- | --- |
| `conflict` | `mergeable` is `CONFLICTING` | `mergeable` is `MERGEABLE` |
| `behind` | The base branch has commits that `<head-sha>` lacks | It has none |
| `approvalMissing` | `reviewDecision` is `REVIEW_REQUIRED` | GitHub reports `CLEAN`, `UNSTABLE`, or `HAS_HOOKS`, which allow the merge, and `reviewDecision` is `null`, `APPROVED`, or `CHANGES_REQUESTED` |

Anything else is `unknown`. When `headSha` is not `<head-sha>`, the head has moved, so all three are. `reviewDecision` is `CHANGES_REQUESTED` also where no rule asks for a review. Report the requested changes in any case.

`mergeState` is what GitHub reports, unchanged. Treat a value that is not in this table as `unknown`:

| `mergeState` | Meaning |
| --- | --- |
| `CLEAN` | GitHub can merge, and the checks passed or there are none. |
| `UNSTABLE` | GitHub can merge, but a check has not passed. |
| `HAS_HOOKS` | GitHub can merge, but the server's pre-receive hooks can still refuse it. |
| `BEHIND` | The base requires an up-to-date branch, and this one is not. |
| `BLOCKED` | A rule refuses the merge, such as a missing approval, a check, or an open thread. |
| `DIRTY` | The branch conflicts with its base. |
| `DRAFT` | The pull request is a draft. |
| `UNKNOWN` | GitHub has not computed the state yet. Read again after a few seconds. |

Do not use `mergeState` for "behind", because `BEHIND` appears only when the base requires an up-to-date branch. Do not use `baseRefOid` either, because it can name an older commit of the base.

### What these reads do not promise

Each read describes one moment. [Checks](#checks) are those of the pull request's head at that moment. A push, a thread, or a review can arrive after any read. So report the answers, the checks, and the open threads one by one, with the head commit, and give no combined verdict. GitHub's own rules decide at the merge. An open thread or a failed check that no rule covers does not stop it.

## List your own pull requests

```sh
pages=$(gh api graphql --hostname <host> --paginate --slurp -f owner=<owner> -f repo=<repo> -f query='query($owner: String!, $repo: String!, $endCursor: String) { repository(owner: $owner, name: $repo) { pullRequests(first: 100, after: $endCursor, orderBy: {field: CREATED_AT, direction: DESC}) { pageInfo { hasNextPage endCursor } nodes { number state isDraft headRefName viewerDidAuthor } } } }') && printf '%s' "$pages" | jq 'if any(.[]; .errors or any(.data.repository.pullRequests.nodes[]; . == null)) or .[-1].data.repository.pullRequests.pageInfo.hasNextPage != false then error("incomplete list") else [.[].data.repository.pullRequests.nodes[] | select(.viewerDidAuthor) | {number, state: (if .state == "OPEN" and .isDraft then "draft" else (.state | ascii_downcase) end), head: .headRefName}] end'
```

It prints one JSON array on standard output, such as `[{"number": 1, "state": "open", "head": "<branch>"}]`, newest first. It reads every pull request of the repository, 100 for each request, and keeps yours, so the list has no cap. When a page fails or misses a pull request, it prints no list and exits with an error. Do not use `gh pr list --author` instead. That command goes through GitHub's search, which returns 1,000 results at most and does not say that it left some out.

## Edit the title, body, or base

```sh
gh pr edit <n> --repo <host>/<owner>/<repo> --title '<title>'
gh pr edit <n> --repo <host>/<owner>/<repo> --body-file <body.md>
gh pr edit <n> --repo <host>/<owner>/<repo> --base <base>
```

Retarget the base only when the task asks for it. After an edit, read the state back. It holds the base, but not the title or the body, so compare those with what you sent. The body is the same only when the second command exits 0 and prints nothing. `<stored.md>` is a new scratch file:

```sh
gh pr view <n> --repo <host>/<owner>/<repo> --json title --jq .title
gh pr view <n> --repo <host>/<owner>/<repo> --json body --template '{{.body}}' > <stored.md> && diff <body.md> <stored.md>
```

## Review threads and comments

Read the review threads, with their node ids, whether each is resolved, and their comments:

```sh
gh api graphql --hostname <host> --paginate -f owner=<owner> -f repo=<repo> -F pr=<n> -f query='query($owner: String!, $repo: String!, $pr: Int!, $endCursor: String) { repository(owner: $owner, name: $repo) { pullRequest(number: $pr) { reviewThreads(first: 100, after: $endCursor) { pageInfo { hasNextPage endCursor } nodes { id isResolved isOutdated path line comments(first: 100) { pageInfo { hasNextPage endCursor } nodes { databaseId author { login } body url } } } } } } }'
```

It prints one JSON object for each page of 100 threads. `gh` follows the first `pageInfo` in the response, so keep the `pageInfo` of the threads before their `nodes`.

Each thread comes with its first 100 comments. When `hasNextPage` is `true` in the `comments` of a thread, read all the comments of that thread.

`<thread-id>` is the `id` of a thread from the read above, for this pull request. The id alone can name a thread of any repository on the host. So each command that takes one first reads the link of the thread's own pull request, and goes on only when that is the pull request you name. When it is another one, or that read fails, the command exits 1 and sends nothing. Write the owner and the repository with the same capitals as in the pull request's `url`.


```sh
[ "$(gh api graphql --hostname <host> -f thread=<thread-id> -f query='query($thread: ID!) { node(id: $thread) { ... on PullRequestReviewThread { pullRequest { url } } } }' --jq .data.node.pullRequest.url)" = 'https://<host>/<owner>/<repo>/pull/<n>' ] && gh api graphql --hostname <host> --paginate -f thread=<thread-id> -f query='query($thread: ID!, $endCursor: String) { node(id: $thread) { ... on PullRequestReviewThread { isResolved comments(first: 100, after: $endCursor) { pageInfo { hasNextPage endCursor } nodes { databaseId author { login } body url } } } } }'
```

Read the comments on the pull request itself and the review summaries:

```sh
gh pr view <n> --repo <host>/<owner>/<repo> --json comments,reviews
```

Reply in a thread from a file:

```sh
[ "$(gh api graphql --hostname <host> -f thread=<thread-id> -f query='query($thread: ID!) { node(id: $thread) { ... on PullRequestReviewThread { pullRequest { url } } } }' --jq .data.node.pullRequest.url)" = 'https://<host>/<owner>/<repo>/pull/<n>' ] && gh api graphql --hostname <host> -f thread=<thread-id> -F body=@<reply.md> -f query='mutation($thread: ID!, $body: String!) { addPullRequestReviewThreadReply(input: {pullRequestReviewThreadId: $thread, body: $body}) { comment { url } } }'
```

Resolve a thread:

```sh
[ "$(gh api graphql --hostname <host> -f thread=<thread-id> -f query='query($thread: ID!) { node(id: $thread) { ... on PullRequestReviewThread { pullRequest { url } } } }' --jq .data.node.pullRequest.url)" = 'https://<host>/<owner>/<repo>/pull/<n>' ] && gh api graphql --hostname <host> -f thread=<thread-id> -f query='mutation($thread: ID!) { resolveReviewThread(input: {threadId: $thread}) { thread { isResolved } } }'
```

After a reply or a resolve, read the comments of that thread again with the command above. It shows your reply and `isResolved`. Then read the state back.

## Comment on the pull request

```sh
gh pr comment <n> --repo <host>/<owner>/<repo> --body-file <comment.md>
```

It prints the comment's link. Read the comments again to see yours, then read the state back.

## Checks

Read them once:

```sh
gh pr checks <n> --repo <host>/<owner>/<repo> --json name,state,bucket,workflow,link
```

`bucket` is `pass`, `fail`, `pending`, `skipping`, or `cancel`. Without `--json`, the command exits 0 when every check passed, 1 when one failed, and 8 while one is pending. In the first seconds after a push, it can print `no checks reported` and exit 1. That is neither a pass nor a failure, so read again.

Watch them until they finish:

```sh
gh pr checks <n> --repo <host>/<owner>/<repo> --watch
```

It exits 0 when every check passed and 1 when one failed.

Run a failed check again. Take `<run-id>` from the check's `link`, which has the form `.../actions/runs/<run-id>/job/<job-id>`.

```sh
gh run rerun <run-id> --repo <host>/<owner>/<repo> --failed
```

Then read the checks and the state back. This works only for GitHub Actions. A check from another service runs again only through that service, and is `unsupported` here.

## Watch one pull request or a stack

The watcher is the `watch-pr` script of this adapter. It is at `adapters/github/watch-pr/watch-pr` in the folder of the `setup-apstack` skill. Setup copies this file into the configuration folder and leaves the script where it is. So find the `setup-apstack` folder in the skill folders that your harness's facts sheet names, and run the script from there. When you run another apstack skill, `setup-apstack` is the sibling of its folder.

On its first run, the script installs its packages into its own folder with `bun install --frozen-lockfile`. That needs the network and a skill folder you can write to. Let that first run finish its install before you start a second watcher. Watchers that install at the same time can fail with exit code 1.

```sh
GH_HOST=github.com <setup-apstack>/adapters/github/watch-pr/watch-pr --owner <owner> --repo <repo> --pr <n>
GH_HOST=github.com <setup-apstack>/adapters/github/watch-pr/watch-pr --owner <owner> --repo <repo> --pr <n> --status-only
GH_HOST=github.com <setup-apstack>/adapters/github/watch-pr/watch-pr --owner <owner> --repo <repo> --pr <n> --stack
GH_HOST=github.com <setup-apstack>/adapters/github/watch-pr/watch-pr --owner <owner> --repo <repo> --queued-stack --stack-prs <bottom>,<next>,<top>
```

- `--owner <owner> --repo <repo>` name the repository. Always pass both. Without them, the watcher takes the repository from the `origin` remote, which can be a fork, and then it reports on another pull request with the same number.
- `--pr <n>` watches one pull request until it merges, meets a blocker, or has passed its checks with no blocker that the watcher knows.
- `--status-only` prints one status pass and exits 0. Use it when a skill asks for one status pass only.
- `--stack` watches the open stack that `<n>` belongs to. It finds the stack through the base branches.
- `--queued-stack --stack-prs` watches a stack while it lands, until every pull request in it merges. Pass the numbers bottom to top, and pass the same list each time you restart it.
- `--timeout <seconds>` sets a deadline. `--interval <seconds>` sets the poll, 60 by default. `--pretty` prints text for a person instead of JSON.

It prints one JSON object per line while it polls, and the last line is the verdict. Its exit code says what ended the watch:

| Exit | Meaning |
| --- | --- |
| 0 | `READY`, merged, complete, or one status pass |
| 2 | A merge conflict |
| 3 | An unresolved review thread |
| 4 | A failing check, or a merge that GitHub blocks while the checks of the head commit fail |
| 5 | The deadline passed |
| 6 | A draft, a pull request closed without a merge, or a review that requests changes |
| 7 | The status query failed too many times in a row |
| 64 | Wrong arguments |

`READY` means only that the watcher found no blocker at that moment. It can come with an unknown conflict state, a missing required approval, a branch behind its base, or a pending check named like a review gate, and it does not name the head it read. For those, use [the merge answers](#read-conflict-behind-and-missing-approval).

The watcher counts review passes for upstream's review bot only. It does not read `reviewer-bots.md`, so read the threads of those accounts with the command in **Review threads and comments**.

## Merge, and merge when ready

Read [Who may merge](#who-may-merge) first. Then read what the repository allows, with the pull request's base as `<base>`:

```sh
gh api graphql --hostname <host> -f owner=<owner> -f repo=<repo> -f base=<base> -f query='query($owner: String!, $repo: String!, $base: String!) { repository(owner: $owner, name: $repo) { mergeCommitAllowed squashMergeAllowed rebaseMergeAllowed autoMergeAllowed deleteBranchOnMerge mergeQueue(branch: $base) { id } } }'
```

The first three values are the merge methods. Use a squash merge where the repository allows one, as the shipping playbook says. Without it, use `--merge`, or `--rebase` when that is the only one allowed. When the user, the project, or the repository's documents name a method, use that one.

| Allowed | Flag | What it does to the commits and to a stack |
| --- | --- | --- |
| `squashMergeAllowed` | `--squash` | The base gets one new commit, and the branch's commits do not become its ancestors. So the next pull request of a stack still carries them, until you move its patch onto the merge result. Write a short summary with `--subject` and `--body-file`, not the pull request body. |
| `mergeCommitAllowed` | `--merge` | The branch's commits become ancestors of the base, so the next pull request of a stack needs only its new base. It is the only method that keeps the ancestry, which a sync from an upstream branch needs. |
| `rebaseMergeAllowed` | `--rebase` | Each commit gets a new hash on the base. The next pull request of a stack still carries the old ones, as after a squash. |

Before a merge, read [the merge answers](#read-conflict-behind-and-missing-approval), [the checks](#checks), and [the threads](#review-threads-and-comments), and report what is open or `unknown`. `<head-sha>` is the head commit that you checked. GitHub refuses the merge when the head has changed since. `<flag>` is the merge method from the table:

```sh
gh pr merge <n> --repo <host>/<owner>/<repo> <flag> --match-head-commit <head-sha>
```

Merge when ready needs `autoMergeAllowed` to be `true` or `mergeQueue` to be other than `null`. When `autoMergeAllowed` is `false` and `mergeQueue` is `null`, merge when ready is `unsupported` in this repository. Say so, and do not run the command.

Turn on merge when ready. When GitHub already allows the merge, this command merges at once instead of waiting. Turn it on only for a head that you checked, because it later lands whatever head is ready. The guard holds only while you turn it on:

```sh
gh pr merge <n> --repo <host>/<owner>/<repo> --auto <flag> --match-head-commit <head-sha>
```

After either command, read the state back. After a merge, `state` is `merged` and `mergedAt` has a time, unless a merge queue still holds the pull request. `autoMergeRequest` in `gh pr view <n> --repo <host>/<owner>/<repo> --json autoMergeRequest` is not `null` while merge when ready is on.

## What a merge can take with it

- **Other pull requests.** A merge lands only this pull request's head into its base. Another open pull request into the same base whose commits are now all in that base shows as merged too. That can happen after a merge commit. When the head branch is deleted at merge, GitHub moves each open pull request based on that branch to this pull request's base. `deleteBranchOnMerge` in the read above says whether GitHub deletes it. Pass `--delete-branch` to `gh pr merge` only when the task asks for it.
- **Merge queue.** When the base has a merge queue, `gh pr merge` adds the pull request to the queue, or turns on merge when ready if required checks have not passed. The queue can delay the merge and can land it in a group with other pull requests. The base has a queue when `mergeQueue` in the read above is not `null`.
- **Enforced approvals.** Branch protection and rulesets set the approvals that GitHub enforces. `approvalMissing` in [the merge answers](#read-conflict-behind-and-missing-approval) says whether one is still missing. `gh api --hostname <host> 'repos/<owner>/<repo>/rules/branches/<encoded-base>'` prints the ruleset rules of the base, encoded as for a push. Only an admin can read branch protection. `--admin` on `gh pr merge` bypasses the rules. Never pass it.

## How these commands were checked

Checked on 2026-12-22 with `gh` 2.108.0 and Bun 1.4.2 on macOS. The pull request had one GitHub Actions check and one other pull request stacked on it. Its base had no branch protection, no ruleset, and no merge queue. The repository allowed merge commits only, with auto-merge off, so merge when ready is `unsupported` there.

These ran on that pull request. Each read ran with the host and the repository in the command. The push, the body edit, the comment, the thread reply, and the resolve ran with them too. The edits of the title and the base ran before the commands had the host:

- **Reads.** The **Works when** commands, the branch turned into its number, the state, the block that reads conflict, behind, approval, checks, and threads, the list of your own pull requests, the threads, the comments of one thread, the comments of the pull request, one read of the checks, a watch of the checks to the end, and what the repository allows. The block answered no, no, and no, and printed `"ready": true` for the head. While the pull request stacked on it was behind its base, the watcher still printed `READY` for both. The list showed the `open` and `merged` states. The list, the threads, and the comments of one thread also ran with pages smaller than 100, and `gh` read every page. On a repository that does not exist, the list printed no array and exited 5. The block also read four pull requests of a public repository without admin access, where the protection read printed `Not Found`. It answered yes for a conflict, for a branch behind its base, and for a missing approval. For an approving review, it answered no on a `CLEAN` pull request and `unknown` on an `UNSTABLE` one. It printed `"ready": false` for all four. Later the block read the tip of the base from `baseRef`, and ran again on both pull requests of the stack and on one public pull request whose `baseRefOid` was out of date. It answered yes for behind there. The three reads before a push ran for this branch, for a branch that does not exist, and for a protected branch of a public repository.
- **Writes.** A push of the branch, open, edits of the title and the base to their current values, a body edit, a comment, a reply in a thread, and its resolve. The reply and the resolve sent nothing when the command named another pull request than the thread's own. After each one, the state was read back. The thread, the comment, the title, and the body were read back too. Open ran without `--repo`. With `--repo`, it ran once more and answered that the pull request already exists.
- **Watcher.** It ran with `--pr`, `--status-only`, and `--stack`, and with `--queued-stack` for one status pass over two pull requests. It exited 3 while a thread was unresolved, and 0 once it was resolved. It reported on the right pull request from a checkout whose `origin` was another repository, and while `GH_HOST` in the environment named another host. The package's `test` and `typecheck` scripts passed in `adapters/github/`.

`gh` also prints a hint on standard error after some commands. The JSON stays on standard output.

What `READY` leaves out was checked with the watcher's own code and a fake GitHub reader. It printed `READY` for an unknown conflict state, for a missing required approval, for a branch behind its base, and while a check named like a review gate was pending.

The rest ran with a stand-in for `gh` that returns fixed answers. The block did not print `"ready": true` for a check that was pending or cancelled, for no checks, for an open thread, or for a failed read. It printed no object when the head, the base branch, or the tip of the base changed during the reads. It gave the answer in the table above for each value of `mergeStateStatus`, and `unknown` for a value that does not exist. It told apart each approval rule above, and it encoded a base branch with `#` and `/` in its name. The list and the body check failed when the read failed. The commands that take a `<thread-id>` sent nothing for a thread of another repository or when the read of its pull request failed. The block, the list, and the body check ran with only the programs that **Works when** lists. The push reached the named remote and branch when the local branch tracked another one. With `GH_HOST` set to another host and a proxy that refuses connections, the reads, the reply, and the resolve in this file all tried github.com only.

These were matched against their help output only: `gh run rerun --failed`, and `gh pr merge` with `--merge`, `--squash`, `--rebase`, `--auto`, `--match-head-commit`, `--delete-branch`, and `--admin`. No check of that pull request failed, so nothing ran again. Merge and merge when ready did not run, by the rule in [Who may merge](#who-may-merge). That `--auto` merges at once when GitHub already allows the merge, and that it sends the head from `--match-head-commit`, comes from the source of `gh` 2.108.0. What each approval rule means comes from GitHub's REST API description, and what each `mergeStateStatus` means comes from its GraphQL schema. That a pre-receive hook can refuse a merge comes from GitHub's documentation. What a merge takes with it, and how a merge queue delays it, comes from GitHub's documentation and the help of `gh pr merge`. None of it ran here.
