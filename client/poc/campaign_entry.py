"""Prepare one explicitly enrolled Black River test campaign while the game is closed."""
import base64
import json
import re
import secrets

from black_river_projection import project_descriptor
from campaign import BLACK_RIVER, scoped_record
from compare_truck_motion import candidates
from manager import game_closed, replace, request
from witness_pickup import campaign_scope, digest
from world_connection import same_pose, saved_target


def prepare(home, cfg, code, approved_source, approved_descriptor):
    if not all(isinstance(v, str) and re.fullmatch(r"[a-f0-9]{64}", v)
               for v in (approved_source, approved_descriptor)):
        raise ValueError("Invalid approved map or descriptor digest")
    game_closed()
    permit_file = home / "pickup-permit.json"
    permit_raw = permit_file.read_bytes()
    permit = json.loads(permit_raw)
    remote, slot, _, _ = campaign_scope(home, permit)
    if (json.loads((home / "disposable.json").read_bytes()) != scoped_record(cfg, home, remote, slot)
            or permit["player"] != cfg["player"] or permit["world"] != cfg["world"]):
        raise ValueError("Different reserved campaign or enrollment")
    map_file = remote / f"{slot-1}_sts_{BLACK_RIVER}.cfg"
    grant = request(home, cfg, "world-session/code", json.dumps(dict(code=code,
                    request_id=secrets.token_hex(16))), scoped=False)
    session = dict(cfg, world=grant["world"], session=grant["session"])
    try:
        if (grant["world"] != cfg["world"] or grant["level"] != BLACK_RIVER or grant["protocol_version"] != 2):
            raise ValueError("Invitation is for a different campaign")
        plan = request(home, session, "campaign-entry-map")
        snapshot = request(home, session, "persistent-world")
        inventory = request(home, session, "vehicles")
        if (plan["source_sha256"] != approved_source or plan["descriptor_sha256"] != approved_descriptor
                or plan["level"] != BLACK_RIVER
                or any(r["boot_id"] != grant["boot_id"] or r["level"] != BLACK_RIVER or r["full"] is not True
                       for r in (snapshot, inventory))):
            raise ValueError("Deployment plan or server snapshot changed")
        binding, = plan["bindings"]
        identity = binding["identity"]
        if (binding["owner_id"] == grant["player_id"] or any(
                p["owner_id"] == binding["owner_id"] for p in snapshot["online_owners"])):
            raise ValueError("Expected a different offline owner")
        foreign, = [r for r in snapshot["vehicles"] if r["vehicle_id"] == binding["vehicle_id"]
                    and r["owner_id"] == binding["owner_id"] and r["level"] == BLACK_RIVER]
        owned, = [r for r in inventory["vehicles"] if r["owner_id"] == grant["player_id"]
                  and r["level"] == BLACK_RIVER and r["checkpoint"]]
        if owned["identity"] == identity or foreign["vehicle_id"] == owned["vehicle_id"]:
            raise ValueError("Truck identities collide")
        target = {k:binding[k] for k in ("identity", "anchor", "position", "orientation")}
        target["map"] = BLACK_RIVER
        if not same_pose(target, dict(target, position=foreign["position"], orientation=foreign["orientation"])):
            raise ValueError("A newer world pose differs from the approved parking checkpoint")
        descriptor = base64.b64decode(plan["descriptor_b64"], validate=True)
        if len(descriptor) > 16384 or digest(descriptor) != plan["descriptor_sha256"]:
            raise ValueError("Invalid descriptor digest or length")
        raw = map_file.read_bytes()
        receipt = dict(world=cfg["world"], level=BLACK_RIVER, player=cfg["player"], slot=slot,
                       registration=permit["sourceRegistrationSha256"], source=approved_source,
                       owner_id=binding["owner_id"], vehicle_id=binding["vehicle_id"], identity=identity,
                       descriptor_sha256=plan["descriptor_sha256"], checkpoint_revision=binding["checkpoint_revision"])
        receipt_file = home / "campaign-entry-receipt.json"
        if digest(raw) != approved_source:
            if (receipt_file.exists() and json.loads(receipt_file.read_bytes()) == receipt
                    and identity in candidates(raw) and same_pose(saved_target(raw, identity, BLACK_RIVER), target)
                    and owned["identity"] in candidates(raw)):
                return
            raise ValueError("Receiving map differs from the approved original")
        if not same_pose(saved_target(raw, owned["identity"], BLACK_RIVER), owned["checkpoint"]):
            raise ValueError("Receiving player's truck differs from the registered checkpoint")
        projected = project_descriptor(raw, descriptor, identity)
        if (set(candidates(projected)) != set(candidates(raw)) | {identity}
                or not same_pose(saved_target(projected, identity, BLACK_RIVER), target)
                or not same_pose(saved_target(projected, owned["identity"], BLACK_RIVER), owned["checkpoint"])):
            raise ValueError("Projected trucks differ from the registered checkpoints")
        backup = home / "backups" / (map_file.name + "-" + approved_source + ".bak")
        backup.parent.mkdir(parents=True, exist_ok=True)
        if not backup.exists():
            with backup.open("xb") as stream:
                stream.write(raw)
        if request(home, session, "campaign-entry-map") != plan:
            raise ValueError("Offline checkpoint changed during preparation")
        game_closed()
        campaign_scope(home, permit)
        if (map_file.read_bytes() != raw or backup.read_bytes() != raw or permit_file.read_bytes() != permit_raw):
            raise ValueError("Campaign changed during preparation")
        replace(receipt_file, json.dumps(receipt).encode())
        replace(map_file, projected)
        if map_file.read_bytes() != projected:
            raise ValueError("Projected map could not be verified. Original retained in backups.")
    finally:
        request(home, session, "world-session/leave", "{}")
