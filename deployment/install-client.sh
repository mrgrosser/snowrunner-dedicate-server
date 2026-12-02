#!/bin/sh
# Publish a generic kit to the admin portal. Personal enrollments are separate.
set -eu
archive=$(realpath "${1:?supply the generic Windows client ZIP}")
expected=${2:?supply its trusted SHA256}
cd "$(dirname "$0")/.."
. ./deployment/compose.sh
compose exec -T server python -c "$(cat deployment/receive_client.py)" "$expected" < "$archive"
