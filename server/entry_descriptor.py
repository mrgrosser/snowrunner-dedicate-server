"""Private, administrator-provisioned parked-truck descriptor for one Black River world."""
import base64
import hashlib
import json
import math
import re
import struct

from checkpoint import BLACK_RIVER, validate_target


def _hex(value, length):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{%d}" % length, value) is not None


def _unique_fields(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Ambiguous campaign entry manifest")
    return data


def _read(path, limit):
    try:
        with path.open("rb") as source:
            raw = source.read(limit + 1)
    except FileNotFoundError:
        return None
    except OSError as error:
        raise ValueError("Unreadable campaign entry artifact") from error
    if not 1 <= len(raw) <= limit:
        raise ValueError("Unexpected campaign entry artifact size")
    return raw


def _matches_checkpoint(descriptor, target):
    # Version 1 covers the one observed Black River stock pickup layout.
    # The 32-byte map lineage and the auxiliary table entry are checked again
    # by the client against its local map before it prepares the reserved slot.
    header = b"\x11\x00chevrolet_ck1500\x00"
    marker = header + b"\x01\x00\x00\x27\x00"
    if (len(descriptor) != 4639 or descriptor[:8] != b"SRBRPK1\x00"
            or not descriptor.startswith(marker, 40)):
        return False
    guid = descriptor[40 + len(marker):40 + len(marker) + 39]
    if (not re.fullmatch(rb"\{[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}\}\x00", guid)
            or hashlib.sha256(guid).hexdigest()[:16] != target["identity"]):
        return False
    offset = 40 + len(header) + int(target["anchor"])
    if offset + 64 > 40 + 4468:
        return False
    frame = struct.unpack_from("<16f", descriptor, offset)
    axes = [v for start in (0,4,8) for v in frame[start:start+3]]
    return (frame[3:12:4] == (0,0,0) and abs(frame[15]-1) <= .00001
            and math.dist(frame[12:15], target["position"]) < .001
            and math.dist(axes, target["orientation"]) < .001)


def manifest(data, world):
    if not re.fullmatch(r"[a-z0-9_-]{1,32}", world):
        raise ValueError("Invalid campaign entry world")
    path = data / "campaign-entry" / world / "manifest.json"
    raw = _read(path, 8192)
    if raw is None:
        return None
    record = json.loads(raw, object_pairs_hook=_unique_fields)
    keys = {"world", "level", "source_sha256", "descriptor_sha256", "recipients", "bindings"}
    if not isinstance(record, dict) or record.keys() != keys:
        raise ValueError("Invalid campaign entry manifest")
    audience, bindings = record["recipients"], record["bindings"]
    if (record["world"] != world or record["level"] != BLACK_RIVER
            or not all(_hex(record[k], 64) for k in ("source_sha256", "descriptor_sha256"))
            or not isinstance(audience, list) or not 1 <= len(audience) <= 16
            or not all(_hex(owner, 32) for owner in audience) or len(set(audience)) != len(audience)
            or not isinstance(bindings, list) or len(bindings) != 1):
        raise ValueError("Invalid campaign entry scope")
    ref = bindings[0]
    if (not isinstance(ref, dict) or ref.keys() != {"vehicle_id", "owner_id", "identity", "checkpoint_revision"}
            or not _hex(ref["vehicle_id"], 32) or not _hex(ref["owner_id"], 32) or not _hex(ref["identity"], 16)
            or type(ref["checkpoint_revision"]) is not int or ref["checkpoint_revision"] < 1):
        raise ValueError("Invalid campaign entry vehicle binding")
    return record


def entry(runtime, world, level, recipient):
    record = manifest(runtime.cfg.data, world)
    if record is None or record["level"] != level:
        raise LookupError("No campaign entry for the assigned map")
    if recipient not in record["recipients"]:
        raise PermissionError("Enrollment is outside this campaign entry")
    ref = record["bindings"][0]
    if any(s["world"] == world and s["managed"] and s["player_id"] == ref["owner_id"]
           for s in runtime.sessions.values()):
        raise ValueError("Parked vehicle owner is online")
    rows = runtime.db.execute("""SELECT vehicle, public_owner, level, anchor, revision, checkpoint, player, owner
        FROM registered_vehicles WHERE world=? AND identity=?""", (world, ref["identity"])).fetchall()
    if len(rows) != 1:
        raise ValueError("Missing or ambiguous campaign vehicle")
    vehicle, owner, saved_level, anchor, revision, raw, player, enrollment = rows[0]
    if runtime.enrollment(player) != enrollment:
        raise PermissionError("Source enrollment was revoked")
    if ((vehicle, owner, saved_level, revision) !=
            (ref["vehicle_id"], ref["owner_id"], level, ref["checkpoint_revision"]) or not raw):
        raise ValueError("Campaign checkpoint has changed")
    target = json.loads(raw)
    validate_target(target, pose=True, level=level)
    if target["identity"] != ref["identity"] or target["anchor"] != anchor:
        raise ValueError("Campaign checkpoint binding differs from the saved vehicle")
    digest = record["descriptor_sha256"]
    path = runtime.cfg.data / "campaign-entry" / world / (digest + ".bin")
    descriptor = _read(path, 16384)
    if (descriptor is None or hashlib.sha256(descriptor).hexdigest() != digest
            or not _matches_checkpoint(descriptor, target)):
        raise ValueError("Campaign entry descriptor is missing or has changed")
    # The recipient may keep the representation after the operator retires
    # this artifact. Reserve the identity before any bytes leave the server.
    with runtime.db:
        runtime.db.execute("""INSERT INTO campaign_entry_bindings(world,identity,vehicle)
            VALUES (?,?,?) ON CONFLICT(world,identity) DO NOTHING""", (world, ref["identity"], vehicle))
        if runtime.db.execute("SELECT vehicle FROM campaign_entry_bindings WHERE world=? AND identity=?",
                              (world, ref["identity"])).fetchone() != (vehicle,):
            raise ValueError("Conflicting campaign entry reservation")
    binding = dict(ref, anchor=anchor, position=target["position"], orientation=target["orientation"])
    return dict(world=world, level=level, source_sha256=record["source_sha256"], descriptor_sha256=digest,
                descriptor_b64=base64.b64encode(descriptor).decode("ascii"), bindings=[binding])


def can_register(runtime, world, owner, identity):
    saved = runtime.db.execute("SELECT vehicle FROM campaign_entry_bindings WHERE world=? AND identity=?",
                               (world, identity)).fetchone()
    record = manifest(runtime.cfg.data, world)
    ref = record["bindings"][0] if record else None
    expected = set(saved or ())
    if ref and ref["identity"] == identity:
        expected.add(ref["vehicle_id"])
    if not expected:
        return True
    rows = runtime.db.execute("SELECT vehicle,owner,public_owner FROM registered_vehicles WHERE world=? AND identity=?",
                              (world, identity)).fetchall()
    if len(rows) != 1:
        return False
    vehicle, actual, public = rows[0]
    return (expected == {vehicle} and actual == owner
            and (not ref or ref["identity"] != identity or public == ref["owner_id"]))
