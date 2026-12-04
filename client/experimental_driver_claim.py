"""Resolve a Docker driver claim to an existing truck in the licensed QA receiver.

Standalone experiment, outside the packaged client. No game writes. An independent
lab witness can read the world using its own grant while the retail receiver keeps
its grant inside the game. Neither grant is a native multiplayer peer identity.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "client/poc"), str(ROOT / "tools")]
from automatic_campaign import _catalog
from association import associated_identity
from auto_lifecycle import catalog
from canonical_client import active, launch_scope
from capture_retail_lifecycle import SurveyTimeline
from compare_truck_motion import candidates
from identify_handoff_baseline import baseline_rows, parked_pair
from managed_slot import _lease_path
from manager import digest, request, settings, validated
from observe_backend_log import CHUNK, MAX_BYTES, FreshLog
from survey_proving_trucks import survey
from witness_pickup import read_state


def read(path):
    return json.loads(path.read_bytes())


def claim_target(cfg, certificate, ledger, snapshot, catalog_reply):
    """Validate a full service view and resolve exactly one lab target."""
    owner, catalog_rows = _catalog(cfg, catalog_reply)
    scope = ledger["scope"]
    level = scope["level"]
    if (level != "level_us_01_01" or scope["player"] != cfg["player"]
            or scope["world"] != cfg["world"] or scope["server_cert"] != certificate
            or ledger["owner_id"] != owner or len(ledger["vehicles"]) != 1):
        raise ValueError("Wrong receiving enrollment or projection")
    item, = ledger["vehicles"]
    vehicle = item["vehicle_id"]
    source = catalog_rows.get(vehicle)
    if (not source or source["owner_id"] == owner or source["owner_id"] != item["owner_id"]
            or source["identity"] != item["identity"] or item["local_identity"] != item["identity"]
            or item["world"] != cfg["world"] or item["level"] != level
            or source["checkpoint_revision"] != item["checkpoint_revision"]
            or ledger["revision"] > catalog_reply["revision"]):
        raise ValueError("The projected vehicle differs from the enrolled catalog")
    if (snapshot["world"] != cfg["world"] or snapshot["level"] != level or snapshot["full"] is not True
            or not re.fullmatch("[0-9a-f]{32}", snapshot["boot_id"])
            or snapshot["boot_id"] != catalog_reply["boot_id"]):
        raise ValueError("Inconsistent service snapshot")
    rows = [r for r in snapshot["vehicles"] if r["vehicle_id"] == vehicle]
    if len(rows) != 1 or (rows[0]["owner_id"], rows[0]["world"], rows[0]["level"]) != (
            item["owner_id"], cfg["world"], level):
        raise ValueError("Durable vehicle missing, ambiguous or reassigned")
    members = snapshot["online_owners"]
    owners = [m["owner_id"] for m in members]
    seats = [m["vehicle_id"] for m in members if m["vehicle_id"] is not None]
    if len(set(owners)) != len(owners) or len(set(seats)) != len(seats):
        raise ValueError("Ambiguous driver membership")
    if not any(m["owner_id"] == owner and m["level"] == level for m in members):
        raise ValueError("Receiving enrollment is absent from this map")
    driver = next((m for m in members if m["vehicle_id"] == vehicle), None)
    if driver and (driver["owner_id"] != source["owner_id"] or driver["level"] != level
                   or source["owner_online"] is not True):
        raise ValueError("Claim differs from authorized owner or map")
    return (snapshot["boot_id"], owner, source["owner_id"], vehicle, item["identity"], bool(driver))


def resolve_chassis(raw, ledger, baseline, first, last):
    if first != last:
        raise ValueError("Driver or service changed during chassis resolution")
    if not first[-1]:
        return {"stage": "no_bound_driver"}
    _, target = parked_pair(raw, ledger)
    rows = baseline_rows([baseline])
    matched = []
    for row in rows:
        pose = {"position_m": row["xyz"], "orientation": row["basis"]}
        if associated_identity(raw, pose) == target:
            matched.append(row)
    if len(matched) != 1:
        raise ValueError("No unique physical match for the projected truck")
    parked, = matched
    if type(parked["registered"]) is not bool or type(parked["in_player_world"]) is not bool:
        raise ValueError("Unknown physical world or listener state")
    if parked["player"]:
        stage = "receiver_already_drives_target"
    elif not (parked["registered"] and parked["in_player_world"]):
        stage = "parked_chassis_outside_active_physics"
    else:
        stage = "native_peer_and_entity_unresolved"
    return dict(stage=stage, actor=parked["actor"],
                in_local_physics_world=parked["in_player_world"], listener_registered=parked["registered"])


class StockTruckLookup:
    """Look for this exact saved GUID in fresh, game-authored entity lifecycle events."""

    def __init__(self, path, raw, identity):
        self.log = FreshLog(correlate_trucks=True)
        self.path = path
        self.identity = identity
        self.log.read(path)  # Seek past every existing log record.
        self.file_id = self.log.identity
        guids = {}
        candidates(raw, guids=guids)
        guid = guids[identity]
        forms = {guid.lower(), guid.upper(), guid}
        forms |= {value.strip(b"{}") for value in forms}
        self.aliases = {hashlib.blake2s(v, key=self.log.truck_key, digest_size=12).hexdigest() for v in forms}

    def finish(self):
        if self.file_id is None:
            return "log_unavailable"
        events = []
        while self.log.total < MAX_BYTES:
            before = self.log.total
            self.log.read(self.path)
            if self.log.resets or self.log.identity != self.file_id or not self.path.is_file():
                return "log_changed"
            events.extend(r["event"] for r in self.log.truck_events if r["log_truck_alias"] in self.aliases)
            if self.log.total - before < CHUNK:
                break
        else:
            return "log_limit"
        # An unload invalidates every earlier observation for the matching identity.
        if "unloaded" in events:
            events = events[len(events) - events[::-1].index("unloaded"):]
        if "replicated" in events and "loaded" in events:
            return "matching_replication_and_load"
        return "matching_partial_event" if events else "no_matching_fresh_event"


def run(args, grant, *, lookup=None):
    record = active(args.home)
    if not record or launch_scope(args.home) != record["scope"]:
        raise ValueError("A mounted managed campaign is required")
    runtime = args.home / "canonical" / record["scope"] / "runtime"
    cfg = settings(runtime)
    witness = validated(read(args.witness / "enrollment.json"))
    pin = digest(runtime / "host.pem")
    if (any(cfg[k] != witness[k] for k in ("host", "port", "https_port", "world"))
            or digest(args.witness / "host.pem") != pin or not re.fullmatch("[0-9a-f]{32}", grant)):
        raise ValueError("Witness grant must be scoped to this isolated service")
    witness["session"] = grant
    raw, ledger = args.map.read_bytes(), read(args.ledger)
    slot = record["slot"]
    map_name = f"{slot-1}_sts_level_us_01_01.cfg"
    lease_file = _lease_path(Path(record["remote"]), slot)
    lease = read(lease_file)
    if (slot != ledger["scope"]["slot"] or lease["managed"].get(map_name) != ledger["mapSha256"]
            or hashlib.sha256(raw).hexdigest() != ledger["mapSha256"]):
        raise ValueError("Prelaunch projection does not match the mounted map")

    def service():
        view = request(args.witness, witness, "persistent-world")
        return claim_target(cfg, pin, ledger, view, catalog(runtime, cfg))

    def game_entry():
        state = read_state(runtime / "native-state.json")
        if (state["authenticated"] is not True or state["world"] != cfg["world"] or state["player"] != cfg["player"]
                or not re.fullmatch("[a-f0-9]{32}", state["entry_session"])
                or state["level"] != ledger["scope"]["level"] or state["assigned_level"] != state["level"]
                or not 0 <= time.time_ns() // 1_000_000 - state["captured_at_ms"] <= 3000):
            raise ValueError("No fresh authenticated receiver on the assigned map")
        return state["game_pid"], state["entry_session"]

    entry = game_entry()
    before = service()
    log_path = getattr(args, "backend_log", None)
    if lookup is not None:
        if lookup.path != log_path or lookup.identity != before[4]:
            raise ValueError("Prearmed stock lookup is for another truck or log")
    elif log_path and before[-1]:
        lookup = StockTruckLookup(log_path, raw, before[4])
    native = survey(args.reader_dir) if before[-1] else None
    stock = lookup.finish() if lookup else "unobserved"
    after = service()
    if (game_entry() != entry or native and native["pid"] != entry[0] or active(args.home) != record
            or read(lease_file) != lease or launch_scope(args.home) != record["scope"]):
        raise ValueError("Receiving game or mounted campaign changed")
    frame = None if native is None else dict(source="chassis", events=SurveyTimeline().sample(native))
    result = resolve_chassis(raw, ledger, frame, before, after)
    if native is not None:
        result["stock_entity_lookup"] = stock
        if stock == "matching_replication_and_load" and result["stage"] == "native_peer_and_entity_unresolved":
            result["stage"] = "matching_stock_entity_events_native_peer_unresolved"
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("home", "witness", "map", "ledger", "reader-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--backend-log", type=Path, help="Stock log from the same licensed installation")
    args = parser.parse_args()
    try:
        result = run(args, sys.stdin.readline(35).strip())
    except (OSError, KeyError, ValueError, RuntimeError) as error:
        parser.exit(2, f"Driver claim stopped: {error}\n")
    print(json.dumps(result))
