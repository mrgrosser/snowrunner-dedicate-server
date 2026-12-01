#!/bin/sh
# Run inside the project's Linux clone as the Docker-authorized SSH user.
set -eu
cd "$(dirname "$0")/.."
rev=${1:?supply the full tested Git commit}
case "$rev" in *[!0-9a-f]*|'') echo "Invalid Git revision" >&2; exit 2;; esac
[ "${#rev}" -eq 40 ] || exit 2
[ -z "$(git status --porcelain --untracked-files=normal)" ] || { echo "Deployment checkout has local changes" >&2; exit 1; }
[ "$(git symbolic-ref --quiet --short HEAD)" = main ] || { echo "Expected deployment branch main" >&2; exit 1; }
git fetch origin main
git merge-base --is-ancestor "$rev" FETCH_HEAD || { echo "Revision absent from origin/main" >&2; exit 1; }
git merge-base --is-ancestor HEAD "$rev" || { echo "Deployment would rewind or diverge" >&2; exit 1; }
git merge --ff-only "$rev"
[ "$(git rev-parse HEAD)" = "$rev" ]
export SR_GIT_REVISION="$rev"
. ./deployment/compose.sh
compose config --quiet
compose build --build-arg "SR_GIT_REVISION=$rev" server
compose up -d --wait --wait-timeout 120 server
compose exec -T server python deployment/healthcheck.py
compose ps server
