#!/bin/bash
# GitHub release of a shipped commit (default HEAD): the next v0.<minor>.<n> tag, the FiveM resource zipped from git.
# usage: tools/release.sh "<release notes, markdown>" [commit]
cd "$(dirname "$0")/.."
[ -n "$1" ] || { echo "usage: tools/release.sh <notes> [commit]"; exit 1; }
sha=$(git rev-parse "${2:-HEAD}") || exit 1
git fetch -q origin && git merge-base --is-ancestor "$sha" '@{u}' || { echo "$sha is not pushed: ship first"; exit 1; }
last=$(git tag -l "v*" | sort -V | tail -1)
tag=$(echo "${last:-v0.17.-1}" | awk -F. '{ $NF += 1 } 1' OFS=.)
z="$(mktemp -d)/bfkaddi-$tag.zip"
git archive --format=zip --prefix=bfkaddi/ -o "$z" "$sha:resource/bfkaddi" || exit 1
gh release create "$tag" "$z" --target "$sha" --title "BF Kaddi $tag" --notes "$1" && git fetch -q --tags
