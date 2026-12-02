"""Issue one development-only stock placement in the isolated Docker world store.

Run on stdin in the code-lab container over its host-key-pinned SSH channel.
The two arguments identify the waiting retail receiver. The lab fixes the action
and destination. Stdout contains the committed grant, without credentials.
"""
import json
from pathlib import Path
import re
import sqlite3
import sys
import time
from contextlib import closing


WORLD = "pg_spawn_trial"
LEVEL = "level_ru_test_polygon"


def issue(db, dispatch, challenge, pid, now):
    if not re.fullmatch("[0-9a-f]{32}", challenge) or not 0 < pid <= 0xffffffff:
        raise ValueError("Invalid receiver challenge or process ID")
    record = dispatch(db, {"op": "get", "world": WORLD})
    revision = record.get("revision", 0)
    state = record.get("state", {"active_map": LEVEL, "clock_hour": 12,
                                 "maps": {LEVEL: {"region": LEVEL, "discovery": {}}},
                                 "missions": {}, "entities": {}, "players": {}, "stock_spawn_grants": {}})
    if state["active_map"] != LEVEL or "stock_spawn_grants" not in state:
        raise ValueError("World is already in use for another purpose")
    history = state["stock_spawn_grants"]
    if challenge in history:
        previous = history[challenge]
        if previous["game_pid"] != pid or now >= previous["expires_ms"]:
            raise ValueError("Challenge expired or belongs to another process")
        return previous
    if any(item["expires_ms"] > now for item in history.values()):
        raise ValueError("Another placement is pending")
    grant = dict(version=1, operation="spawn_ck1500", world=WORLD, challenge=challenge, game_pid=pid,
                 build=26218478, target_mm=[91829, 31968, 14339], issued_ms=now,
                 expires_ms=now + 120000, revision=revision + 1)
    history[challenge] = grant
    result = dispatch(db, {"op": "commit", "world": WORLD, "expected_revision": revision, "state": state})
    if result.get("revision") != grant["revision"]:
        raise RuntimeError("Lab world changed during placement issue")
    return grant


if __name__ == "__main__":
    sys.path.insert(0, "/app/server")
    from world_store import dispatch

    challenge, pid = sys.argv[1:]
    uri = Path("/srv/data/world.sqlite").as_uri() + "?mode=rw"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        print(json.dumps(issue(db, dispatch, challenge, int(pid), time.time_ns() // 1_000_000),
                         separators=(",", ":"), sort_keys=True))
