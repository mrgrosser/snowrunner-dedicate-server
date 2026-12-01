"""Issue one bounded movement request for the development yard via the local world store."""
import argparse
from contextlib import closing
import json
import math
from pathlib import Path
import re
import sqlite3
import time

from world_store import dispatch


LEVEL = "level_sr_center_yard"
ENTITY = "yard_replica"
BUILD = 26218478
START_MM = (-3657, 20709, 1000)
WINDOW_MS = 15000


def issue(db, world, player, binding, request_id, origin_mm, now_ms):
    if not re.fullmatch(r"[a-z0-9_-]{1,32}", player):
        raise ValueError("Invalid receiving player")
    if not all(re.fullmatch(r"[0-9a-f]{32}", token) for token in (binding, request_id)):
        raise ValueError("Expected 32 lowercase hex digits for the binding and request IDs")
    if len(origin_mm) != 3 or any(type(v) is not int for v in origin_mm):
        raise ValueError("Expected three integer millimetre coordinates")
    # Two consecutive one-metre trials fit between the replica and the stationary player.
    second_start = (START_MM[0] + 1000, *START_MM[1:])
    if min(math.dist(origin_mm, p) for p in (START_MM, second_start)) > 100:
        raise ValueError("Origin outside the surveyed replica test positions")
    x, y, z = origin_mm
    parameters = dict(id=request_id, player=player, binding=binding, level=LEVEL,
                      entity=ENTITY, build=BUILD, origin_mm=[x, y, z], target_mm=[x + 1000, y, z])
    for _ in range(5):
        record = dispatch(db, {"op": "get", "world": world})
        state = record.get("state", {})
        if state.get("active_map") != LEVEL:
            raise ValueError("Initialize a separate development world on the centred yard")
        commands = state.setdefault("yard_moves", {})
        if request_id in commands:
            saved = commands[request_id]
            if any(saved[k] != v for k, v in parameters.items()):
                raise ValueError("Request ID already used for different parameters")
            return saved
        if any(now_ms < c["expires_ms"] for c in commands.values()):
            raise ValueError("Another yard move is pending")
        command = dict(parameters, issued_ms=now_ms, expires_ms=now_ms + WINDOW_MS)
        commands[request_id] = command
        result = dispatch(db, {"op": "commit", "world": world, "state": state,
                               "expected_revision": record["revision"]})
        if "error" not in result:
            return command
    raise ValueError("Concurrent world updates prevented issue; retry with the same request ID")


def pending(db, world, player, binding, now_ms):
    state = dispatch(db, {"op": "get", "world": world}).get("state", {})
    if state.get("active_map") == LEVEL:
        for command in state.get("yard_moves", {}).values():
            if (command["player"] == player and command["binding"] == binding
                    and command["issued_ms"] <= now_ms < command["expires_ms"]):
                return command


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", required=True, type=Path)
    parser.add_argument("--world", required=True)
    parser.add_argument("--player", required=True)
    parser.add_argument("--binding", required=True, help="Receiver nonce for this live chassis binding")
    parser.add_argument("--request-id", required=True, help="Fresh 32-digit hex ID; reuse for issuer retries")
    parser.add_argument("--origin-mm", required=True, nargs=3, type=int, metavar=("X", "Y", "Z"))
    args = parser.parse_args()
    path = (args.directory / "world.sqlite").resolve()
    with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True)) as db:
        command = issue(db, args.world, args.player, args.binding, args.request_id,
                        args.origin_mm, time.time_ns() // 1_000_000)
    print(json.dumps(command))


if __name__ == "__main__":
    main()
