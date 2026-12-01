#!/bin/sh
# Boot a private backup using volatile filesystems and no external network.
set -eu
image=${1:?supply a local server image}
snapshot=${2:?supply the private snapshot directory}
cd "$snapshot"
sha256sum -c SHA256SUMS
if docker info >/dev/null 2>&1; then
    engine() { docker "$@"; }
else
    engine() { sudo -n docker "$@"; }
fi
engine image inspect "$image" >/dev/null
tar -cf - world.sqlite config.tar SHA256SUMS | engine run --pull=never --rm -i \
    --network none --read-only --cap-drop ALL --security-opt no-new-privileges \
    --tmpfs /srv/data:uid=10001,gid=10001,mode=0700 \
    --tmpfs /srv/config:uid=10001,gid=10001,mode=0700 \
    --tmpfs /tmp:uid=10001,gid=10001,mode=0700 \
    --entrypoint sh "$image" -ec '
        cd /srv/data
        tar -xf -
        sha256sum -c SHA256SUMS
        tar -C /srv/config -xf config.tar
        cd /app
        python server/runtime.py >/tmp/runtime.log 2>&1 &
        pid=$!
        trap "kill -TERM $pid 2>/dev/null || true" EXIT
        for check in 1 2 3 4 5 6 7 8 9 10; do
            kill -0 "$pid"
            if python deployment/healthcheck.py >/dev/null 2>&1; then
                python -c "import sqlite3; db=sqlite3.connect(\"file:/srv/data/world.sqlite?mode=ro\",uri=True); assert db.execute(\"PRAGMA quick_check\").fetchall()==[(\"ok\",)]"
                echo "Restored instance healthy at revision $SR_GIT_REVISION"
                kill -TERM "$pid"
                wait "$pid"
                trap - EXIT
                exit 0
            fi
            sleep 1
        done
        echo "Restored instance did not become healthy" >&2
        exit 1
    '
