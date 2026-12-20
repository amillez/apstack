#!/usr/bin/env bash
# Put pstack/ from an upstream commit at the root of the local `vendor` branch.
# Usage: port/sync-vendor.sh <full upstream commit sha> [upstream repo]
# The first run starts `vendor` on the repo's root commit. A run whose tree matches
# the `vendor` tip makes no commit. The script never pushes and never touches `main`.
set -euo pipefail

usage="usage: port/sync-vendor.sh <full upstream commit sha> [upstream repo]"
sha=${1:?$usage}
repo=${2:-https://github.com/cursor/plugins.git}
excluded=(assets docs/guide/images)

[[ $sha =~ ^[0-9a-f]{40}$ ]] || { echo "$usage" >&2; exit 2; }
cd "$(git rev-parse --show-toplevel)"

git fetch --quiet --no-tags --depth=1 "$repo" "$sha"
commit=$(git rev-parse --verify "FETCH_HEAD^{commit}")
[[ $commit == "$sha" ]] || { echo "fetched $commit, expected $sha" >&2; exit 1; }

version=$(git show "$commit:pstack/plugin.json" | sed -n 's/^[[:space:]]*"version":[[:space:]]*"\([^"]*\)".*/\1/p' | head -n 1)
[[ -n $version ]] || { echo "no version in pstack/plugin.json at $commit" >&2; exit 1; }

old=$(git rev-parse --verify --quiet refs/heads/vendor || true)
parent=${old:-$(git rev-parse --verify --quiet refs/remotes/origin/vendor || git rev-list --max-parents=0 HEAD)}

scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
export GIT_INDEX_FILE=$scratch/index
git read-tree "$commit:pstack"
git rm --cached -r -q --ignore-unmatch -- "${excluded[@]}"
tree=$(git write-tree)
unset GIT_INDEX_FILE

message="vendor: pstack $version @ $commit"
if [[ $(git rev-parse "$parent^{tree}") == "$tree" ]]; then
  [[ -n $old ]] || git update-ref refs/heads/vendor "$parent" ""
  echo "vendor already holds pstack $version @ $commit. No commit made."
  exit 0
fi

new=$(git commit-tree "$tree" -p "$parent" -m "$message")
git update-ref refs/heads/vendor "$new" "$old"
echo "$message"
echo "vendor is now $new. Push it with: git push origin vendor"
echo "Then merge it into a branch off main and open a PR."
