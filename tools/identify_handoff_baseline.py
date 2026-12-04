"""Identify the two CK1500s in the first survey of a prepared Black River control."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "client/poc"), str(ROOT / "client")]
from association import associated_identity, vector
from black_river_projection import local_pickups


def parked_pair(raw, ledger):
    if hashlib.sha256(raw).hexdigest() != ledger["mapSha256"]:
        raise ValueError("The copied map differs from the prelaunch parking ledger")
    driver, deployed, _ = local_pickups(raw)
    records = ledger["vehicles"]
    if len(records) != 1:
        raise ValueError("The control requires exactly one foreign parked pickup")
    row = records[0]
    target = row["local_identity"]
    if (row["identity"] != target or target == driver or not driver or deployed != {driver, target}
            or row["world"] != ledger["scope"]["world"] or row["level"] != "level_us_01_01"
            or not all(isinstance(k, str) and re.fullmatch("[a-f0-9]{32}", k)
                       for k in (row["vehicle_id"], row["owner_id"], ledger["owner_id"]))
            or row["owner_id"] == ledger["owner_id"]):
        raise ValueError("Expected one distinct enrolled parked truck and its local driver")
    return driver, target


def baseline_rows(records):
    first = next((r for r in records if r.get("source") in ("chassis", "survey_error", "stopped")), None)
    if not first or first["source"] != "chassis":
        raise ValueError("Missing complete first survey")
    rows = first["events"]
    aliases = [r["actor"] for r in rows]
    if (not rows or any(r["kind"] != "baseline" or type(r["player"]) is not bool
                        or not vector(r["xyz"], 3) or not vector(r["basis"], 9) for r in rows)
            or any(type(k) != int or k <= 0 for k in aliases) or len(aliases) != len(set(aliases))
            or sum(r["player"] for r in rows) != 1):
        raise ValueError("Incomplete or ambiguous first survey")
    return rows


def identify(raw, ledger, records):
    driver, target = parked_pair(raw, ledger)
    rows = baseline_rows(records)
    matches = {driver: [], target: []}
    for row in rows:
        identity = associated_identity(raw, {"position_m": row["xyz"], "orientation": row["basis"]})
        if identity in matches:
            matches[identity].append(row)
    if any(len(rows) != 1 for rows in matches.values()):
        raise ValueError("The saved poses did not uniquely identify both chassis in the first survey")
    observer, parked = matches[driver][0], matches[target][0]
    if not observer["player"] or parked["player"]:
        raise ValueError("Observed local driver differs from the prepared campaign")
    return dict(local_actor=observer["actor"], baseline_actor=parked["actor"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--map", type=Path, required=True, help="Private prelaunch map copy")
    parser.add_argument("--ledger", type=Path, required=True, help="Matching automatic-map.json")
    parser.add_argument("--capture", type=Path, required=True, help="Private observer JSONL")
    args = parser.parse_args()
    try:
        with args.capture.open(encoding="utf-8-sig") as stream:
            result = identify(args.map.read_bytes(), json.loads(args.ledger.read_bytes()),
                              (json.loads(line) for line in stream if line.strip()))
    except (OSError, ValueError, KeyError, TypeError) as err:
        parser.exit(1, f"Baseline identification stopped: {err}\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
