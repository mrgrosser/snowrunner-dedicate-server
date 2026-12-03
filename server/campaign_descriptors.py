"""Durable, enrollment-owned parked descriptors for closed-game map preparation."""
import hashlib
import json
import math
import re
import time

from checkpoint import BLACK_RIVER, validate_target
from world_snapshot import player_id
from world_store import dispatch

# V1 reconstructs one observed stock layout from receiver-local game data.
CONFIG_V1 = "393b38ab8f5ba12bb256cd3f2c003e539d9dd24c8f2dbf8724ecb3b78433f58e"
SEED_V1 = "df119f0597f82f7e5688baf8b2c959ca0b5a40235899ff4f255df208d3697f29"


def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS automatic_vehicle_descriptors (
        vehicle TEXT PRIMARY KEY, version INTEGER NOT NULL, revision INTEGER NOT NULL,
        digest TEXT NOT NULL, descriptor TEXT, state TEXT NOT NULL, live_baseline TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS campaign_read_grants (
        enrollment TEXT NOT NULL, world TEXT NOT NULL, invitation BLOB NOT NULL,
        PRIMARY KEY(enrollment,world)) WITHOUT ROWID""")


def remember_code(runtime, player, world, code_digest):
    runtime.db.execute("""INSERT INTO campaign_read_grants VALUES(?,?,?)
        ON CONFLICT(enrollment,world) DO UPDATE SET invitation=excluded.invitation""",
        (runtime.enrollment(player), world, bytes.fromhex(code_digest)))


def check_permission(runtime, player, world, code_digest=None):
    # Permission ends on code expiry, operator revocation, or enrollment rotation.
    enrollment = runtime.enrollment(player)
    if code_digest is not None:
        row = runtime.db.execute("""SELECT 1 FROM project_session_codes WHERE digest=? AND world=?
            AND expires_at>? AND (enrollment IS NULL OR enrollment=?)""",
            (bytes.fromhex(code_digest),world,int(time.time()),enrollment)).fetchone()
    else:
        row = runtime.db.execute("""SELECT c.digest FROM campaign_read_grants g
        JOIN project_session_codes c ON c.digest=g.invitation AND c.world=g.world
        WHERE g.enrollment=? AND g.world=? AND c.expires_at>?
        AND (c.enrollment IS NULL OR c.enrollment=?)""",
            (enrollment, world, int(time.time()), enrollment)).fetchone()
    if row is None:
        raise PermissionError("A current invitation is required")


def guid_identity(guid):
    if not isinstance(guid, str) or not re.fullmatch(
            r"\{[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}\}", guid):
        raise ValueError("Invalid native truck ID")
    return hashlib.sha256((guid+"\0").encode("ascii")).hexdigest()[:16]


def _digest(value):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def _validate(descriptor, saved, identity, digest):
    if (not isinstance(descriptor, dict) or set(descriptor) !=
            {"version","model","guid","seed_sha256","config_sha256","position","orientation","anchor"}):
        raise ValueError("Unsupported parked descriptor")
    if (type(descriptor["version"]) is not int or descriptor["version"] != 1
            or descriptor["model"] != "chevrolet_ck1500" or descriptor["anchor"] != "1472"
            or guid_identity(descriptor["guid"]) != identity
            or descriptor["seed_sha256"] != SEED_V1 or descriptor["config_sha256"] != CONFIG_V1):
        raise ValueError("Unsupported parked truck binding")
    target = dict(map=BLACK_RIVER, identity=identity, anchor=descriptor["anchor"],
                  position=descriptor["position"], orientation=descriptor["orientation"])
    validate_target(target, pose=True)
    if target != saved:
        raise ValueError("Descriptor does not match its accepted checkpoint")
    raw = json.dumps(descriptor, sort_keys=True, separators=(",", ":"), allow_nan=False)
    if hashlib.sha256(raw.encode("ascii")).hexdigest() != digest:
        raise ValueError("Incorrect parked descriptor digest")
    return raw


def publish(api, world, player, key, vehicle, body, retiring, conflict):
    r = api.runtime
    expected = {"checkpoint_revision","descriptor_sha256"} | ({"reason","guid"} if retiring else {"descriptor"})
    if not isinstance(body, dict) or set(body) != expected:
        raise ValueError("Invalid publication fields")
    revision, digest = body["checkpoint_revision"], body["descriptor_sha256"]
    if type(revision) is not int or revision < 1 or not _digest(digest):
        raise ValueError("Invalid descriptor revision or digest")
    row = r.db.execute("""SELECT identity,level,revision,checkpoint,pose,model FROM registered_vehicles
        WHERE world=? AND owner=? AND vehicle=?""", (world, r.enrollment(player), vehicle)).fetchone()
    if not row:
        raise PermissionError("Vehicle is outside the enrollment")
    identity, level, current, saved, live, model = row
    if (current != revision or not saved or level != BLACK_RIVER or
            dispatch(r.db, {"op":"get", "world":world})["state"]["active_map"] != level):
        raise conflict("stale_checkpoint")
    prior = r.db.execute("SELECT revision,digest,state FROM automatic_vehicle_descriptors WHERE vehicle=?",
                         (vehicle,)).fetchone()
    owner_id = player_id(player,key)
    if retiring:
        if guid_identity(body["guid"]) != identity or body["reason"] not in ("storage","unavailable"):
            raise ValueError("Invalid descriptor retirement")
        state = "stored" if body["reason"] == "storage" else "unknown"
        if prior is None or prior[1] != digest or prior[0] > revision:
            raise conflict("obsolete_descriptor")
        if prior[2] != "parked" and prior != (revision, digest, state):
            raise conflict("descriptor_already_retired")
        encoded = None
    else:
        # Only structured scalars validated here cross the application boundary.
        # The client independently checks its native layout before reconstructing a truck.
        if model and model != "chevrolet_ck1500":
            raise ValueError("Registered vehicle model differs")
        encoded = _validate(body["descriptor"], json.loads(saved), identity, digest)
        state = "parked"
        if prior and prior[0] == revision and prior[1:] != (digest, state):
            raise conflict("descriptor_revision_conflict")
    if prior != (revision, digest, state):
        with r.db:
            records = r.db.execute("SELECT vehicle FROM registered_vehicles WHERE world=? AND identity=?",
                                   (world, identity)).fetchall()
            if records != [(vehicle,)]:
                raise conflict("ambiguous_native_identity")
            r.db.execute("""INSERT INTO campaign_entry_bindings VALUES(?,?,?)
                ON CONFLICT(world,identity) DO NOTHING""", (world, identity, vehicle))
            if r.db.execute("SELECT vehicle FROM campaign_entry_bindings WHERE world=? AND identity=?",
                            (world, identity)).fetchone() != (vehicle,):
                raise conflict("native_identity_reserved")
            r.db.execute("""INSERT INTO automatic_vehicle_descriptors VALUES(?,1,?,?,?,?,?)
                ON CONFLICT(vehicle) DO UPDATE SET version=excluded.version,revision=excluded.revision,
                digest=excluded.digest,descriptor=excluded.descriptor,state=excluded.state,
                live_baseline=excluded.live_baseline""", (vehicle,revision,digest,encoded,state,live))
            api.advance(world, vehicle, int(time.time()*1000))
    return dict(world=world, vehicle_id=vehicle, owner_id=owner_id, identity=identity,
                checkpoint_revision=revision, descriptor_version=1, descriptor_sha256=digest, state=state)


def _moved(live, baseline):
    if not live or live == baseline:
        return False
    if not baseline:
        return True
    now, old = json.loads(live), json.loads(baseline)
    return (math.dist(now["position_mm"],old["position_mm"]) > 100 or
            math.dist(now["basis_millionths"],old["basis_millionths"]) > 50000)


def catalog(api, player, key, world, conflict):
    r = api.runtime
    r.expire(time.time())
    level = dispatch(r.db, {"op":"get", "world":world})["state"]["active_map"]
    # Never truncate a replacement snapshot: omitted vehicles would look removed.
    rows = r.db.execute("""SELECT v.vehicle,v.owner,v.player,v.public_owner,v.identity,v.level,
        v.revision,v.pose,a.revision,a.digest,a.descriptor,a.state,a.live_baseline
        FROM registered_vehicles v LEFT JOIN automatic_vehicle_descriptors a ON a.vehicle=v.vehicle
        WHERE v.world=? AND v.level=? ORDER BY v.vehicle LIMIT 65""",(world,level)).fetchall()
    if len(rows) > 64:
        raise conflict("catalog_capacity")
    reader = r.enrollment(player)
    vehicles = []
    for vehicle,owner,name,public,identity,map_name,revision,live,published,digest,encoded,state,baseline in rows:
        descriptor = None
        grant = api.selected.get(name,{})
        presence = r.sessions.get(name,{})
        online = ((grant.get("world") == world and "code_digest" in grant.get("startup_request", {}))
                  or (presence.get("world") == world and presence.get("managed")))
        if r.enrollment(name) != owner:
            online = False
            state = "unknown"
        elif published != revision and published is not None:
            state = "stale"
        elif state == "parked" and _moved(live, baseline):
            state = "stale"
        elif state == "parked" and online and owner != reader:
            state = "online"
        elif state == "parked":
            descriptor = json.loads(encoded)
        vehicles.append(dict(vehicle_id=vehicle,owner_id=public,owner_online=bool(online),
            identity=identity if owner==reader or published is not None else None,level=map_name,
            state=state or "unknown",checkpoint_revision=revision,
            descriptor_sha256=digest if descriptor else None,descriptor=descriptor))
    row = r.db.execute("SELECT revision FROM vehicle_registry_revisions WHERE world=?", (world,)).fetchone()
    result = dict(world=world,level=level,full=True,boot_id=api.boot_id,revision=row[0] if row else 0,
                  owner_id=player_id(player,key),vehicles=vehicles)
    if len(json.dumps(result).encode()) > 65536:
        raise conflict("catalog_capacity")
    return result
