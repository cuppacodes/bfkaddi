#!/bin/bash
# commit everything (message in $1), push the working branch to the private repo, install on the local dev server
# (work goes on the `modifying` branch until the user says to move back to main; tools/release.sh then publishes a
# GitHub release of it)
cd "$(dirname "$0")/.."
br=$(git branch --show-current); [ "$br" = main ] && { echo "refusing to ship from main: work on modifying"; exit 1; }
[ -f tools/local.sh ] && . tools/local.sh  # gitignored: export DEV_RES (and BF_TEMPLATE for build.py)
D="${DEV_RES:?set DEV_RES to the dev server resource folder for bfkaddi, e.g. in tools/local.sh}"
git add -A && git commit -qm "$1" && git push -q origin "$br" 2>&1 | tail -1
for d in data stream stream_enhanced audioconfig sfx livery; do rm -rf "${D:?}/${d:?}"; cp -r resource/bfkaddi/$d "$D/"; done
rm -f "$D"/*.lua; cp resource/bfkaddi/*.lua "$D/"  # vehicle_names.lua, fxmanifest.lua
diff -rq --strip-trailing-cr resource/bfkaddi "$D" && echo INSTALLED
git log --oneline -1
