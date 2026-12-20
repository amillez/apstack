#!/usr/bin/env bash
# Put pstack/ from an upstream commit at the root of the local `vendor` branch.
# Usage: port/sync-vendor.sh <full upstream commit sha> [upstream repo]
# The first run starts `vendor` on the repo's root commit. A run whose tree equals
# the `vendor` tip makes no new vendor commit, though the fetch may still add objects
# and shallow metadata. The script writes only refs/heads/vendor. It leaves HEAD,
# the index, the working tree, FETCH_HEAD and every other ref alone, and never pushes.
set -euo pipefail

usage="usage: port/sync-vendor.sh <full upstream commit sha> [upstream repo]"
sha=${1:?$usage}
repo=${2:-https://github.com/cursor/plugins.git}
excluded=(assets docs/guide/images)

[[ $sha =~ ^[0-9a-f]{40}$ ]] || { echo "$usage" >&2; exit 2; }
cd "$(git rev-parse --show-toplevel)"

if git symbolic-ref -q refs/heads/vendor >/dev/null; then
  echo "refs/heads/vendor is a symbolic ref. Delete it or point it at a commit first." >&2
  exit 1
fi
if git worktree list --porcelain | grep -qx 'branch refs/heads/vendor'; then
  echo "vendor is checked out in a worktree. Switch that worktree to another branch first." >&2
  exit 1
fi

git fetch --quiet --no-tags --no-write-fetch-head --depth=1 "$repo" "$sha"
git cat-file -e "$sha^{commit}"

version=$(git show "$sha:pstack/plugin.json" | python3 -c '
import json, sys
try:
    data = json.load(sys.stdin)
except ValueError as error:
    sys.exit(f"pstack/plugin.json is not valid JSON: {error}")
version = data.get("version") if isinstance(data, dict) else None
if not isinstance(version, str) or not version.strip():
    sys.exit("pstack/plugin.json has no nonempty version string")
print(version)')

old=$(git rev-parse --verify --quiet refs/heads/vendor || true)
parent=${old:-$(git rev-parse --verify --quiet refs/remotes/origin/vendor || git rev-list --max-parents=0 HEAD)}

scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
export GIT_INDEX_FILE=$scratch/index
git read-tree "$sha:pstack"
git rm --cached -r -f -q --ignore-unmatch -- "${excluded[@]}"
tree=$(git write-tree)
unset GIT_INDEX_FILE

message="vendor: pstack $version @ $sha"
if [[ $(git rev-parse "$parent^{tree}") == "$tree" ]]; then
  [[ -n $old ]] || git update-ref --no-deref refs/heads/vendor "$parent" ""
  echo "vendor already holds pstack $version @ $sha. No commit made."
  exit 0
fi

new=$(git commit-tree "$tree" -p "$parent" -m "$message")
git update-ref --no-deref refs/heads/vendor "$new" "$old"
echo "$message"
echo "vendor is now $new. Push it with: git push origin vendor"
echo "Then, on a branch off main, run git merge --no-ff vendor, write $new to port/vendor-snapshot,"
echo "and open a PR. Land that PR with a merge commit. A squash or rebase merge drops the vendor"
echo "parent, and check B then fails because the snapshot is not in the history of main."
