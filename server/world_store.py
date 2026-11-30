"""Local authoritative world store. Serve JSON lines over standard input/output."""
import argparse
import json
import math
import sqlite3
import sys
from contextlib import closing


def encode(value):
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))


def identifier(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 256:
        raise ValueError("Expected a nonempty identifier of at most 256 characters")
    return value


def vector(value, length):
    if not isinstance(value, list) or len(value) != length or not all(
        type(n) in (int, float) and math.isfinite(n) for n in value
    ):
        raise ValueError(f"Expected a finite {length}-component vector")


def validate(state):
    if not isinstance(state, dict):
        raise ValueError("Expected world state")
    for field in ("maps", "players", "entities", "missions"):
        if not isinstance(state.get(field), dict):
            raise ValueError(f"Expected a mapping for {field}")
        for key in state[field]:
            identifier(key)
    for details in state["maps"].values():
        identifier(details["region"])
        if not isinstance(details["discovery"], dict):
            raise ValueError("Expected map discovery data")
    for entity in state["entities"].values():
        if entity["kind"] not in ("vehicle", "trailer"):
            raise ValueError("Unknown entity kind")
        identifier(entity["model"])
        owner = entity["owner"]
        if owner is not None and owner not in state["players"]:
            raise ValueError("Unknown entity owner")
        if entity["map"] not in state["maps"]:
            raise ValueError("Unknown entity map")
        if entity["location"] not in ("world", "garage", "storage"):
            raise ValueError("Unknown inventory location")
        if entity["location"] == "world":
            vector(entity["position"], 3)
            vector(entity["orientation"], 4)
        if type(entity["fuel"]) not in (float, int) or entity["fuel"] < 0:
            raise ValueError("Invalid fuel")
        if not isinstance(entity["damage"], dict) or (entity["cargo"] is not None
                                                     and not isinstance(entity["cargo"], list)):
            raise ValueError("Expected damage and cargo data")


def migrate(db):
    db.execute("BEGIN IMMEDIATE")
    with db:
        version, = db.execute("PRAGMA user_version").fetchone()
        if version == 0:
            db.execute("""CREATE TABLE worlds (
                id TEXT PRIMARY KEY, revision INTEGER NOT NULL CHECK(revision >= 1),
                state TEXT NOT NULL)""")
            db.execute("PRAGMA user_version=1")
        elif version != 1:
            raise ValueError(f"Unsupported database schema {version}")


def dispatch(db, request):
    world = identifier(request["world"])
    if request["op"] == "get":
        row = db.execute("SELECT revision, state FROM worlds WHERE id=?", (world,)).fetchone()
        if row is None:
            return {"error": "unknown_world"}
        return {"world": world, "revision": row[0], "state": json.loads(row[1])}
    if request["op"] != "commit":
        raise ValueError("Expected get or commit")
    expected = request["expected_revision"]
    if type(expected) is not int or expected < 0:
        raise ValueError("Invalid expected_revision")
    state = request["state"]
    validate(state)
    payload = encode(state)
    db.execute("BEGIN IMMEDIATE")
    with db:
        row = db.execute("SELECT revision FROM worlds WHERE id=?", (world,)).fetchone()
        revision = row[0] if row else 0
        if expected != revision:
            return {"error": "revision_conflict", "revision": revision}
        db.execute("""INSERT INTO worlds(id, revision, state) VALUES (?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET revision=excluded.revision, state=excluded.state""",
                   (world, revision + 1, payload))
    return {"world": world, "revision": revision + 1}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", help="Path to the persistent SQLite database")
    args = parser.parse_args()
    with closing(sqlite3.connect(args.database, timeout=10)) as db:
        db.execute("PRAGMA synchronous=FULL")
        migrate(db)
        for line in sys.stdin:
            try:
                response = dispatch(db, json.loads(line))
            except (KeyError, ValueError, TypeError, OverflowError) as exc:
                response = {"error": "invalid_request", "detail": str(exc)}
            print(encode(response), flush=True)


if __name__ == "__main__":
    main()
