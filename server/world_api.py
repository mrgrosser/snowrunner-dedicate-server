"""Authenticated per-enrollment world selection and revisioned native vehicle checkpoints."""
import hashlib
import json
import re
import secrets
import time

import campaign_descriptors
import canonical_campaign
import entry_descriptor
from checkpoint import validate_target
from session_codes import SessionCodes
from world_store import dispatch
from world_snapshot import PROTOCOL_VERSIONS, player_id


ROUTES = {"/worlds":"GET", "/world-session":"POST", "/world-session/leave":"POST",
          "/vehicles/unbind":"POST", "/vehicles/register":"POST", "/vehicles/checkpoint":"GET POST", "/peers":"GET",
          "/world-snapshot":"GET", "/persistent-world":"GET", "/vehicles":"GET", "/campaign-entry-map":"GET",
          "/campaign/catalog":"GET POST", "/vehicles/descriptor":"POST", "/vehicles/descriptor/retire":"POST",
          "/campaign/state":"POST", "/campaign/commit":"POST",
          "/world-session/switch":"POST", "/world-session/code":"POST"}


class Conflict(ValueError):
    pass


class StaleSession(ValueError):
    pass


def fields(body, expected):
    if not isinstance(body, dict) or set(body) != set(expected):
        raise ValueError("Unexpected request fields")


class WorldAPI:
    def __init__(self, runtime):
        self.runtime = runtime
        self.boot_id = secrets.token_hex(16)
        self.selected = {}
        self.codes = SessionCodes(runtime)
        with runtime.db:
            runtime.db.execute("""CREATE TABLE IF NOT EXISTS registered_vehicles (
                vehicle TEXT PRIMARY KEY, world TEXT NOT NULL, owner TEXT NOT NULL, player TEXT NOT NULL,
                identity TEXT NOT NULL, level TEXT NOT NULL, anchor TEXT NOT NULL,
                revision INTEGER NOT NULL DEFAULT 0, checkpoint TEXT,
                UNIQUE(world,owner,identity))""")
            runtime.db.execute("""CREATE TABLE IF NOT EXISTS accepted_startup_requests (
                enrollment TEXT NOT NULL, request_digest BLOB NOT NULL,
                PRIMARY KEY(enrollment,request_digest)) WITHOUT ROWID""")
            runtime.db.execute("""CREATE TABLE IF NOT EXISTS vehicle_registry_revisions
                (world TEXT PRIMARY KEY, revision INTEGER NOT NULL)""")
            runtime.db.execute("""CREATE TABLE IF NOT EXISTS campaign_entry_bindings (
                world TEXT NOT NULL, identity TEXT NOT NULL, vehicle TEXT NOT NULL,
                PRIMARY KEY(world,identity)) WITHOUT ROWID""")
            campaign_descriptors.schema(runtime.db)
            canonical_campaign.schema(runtime.db)
            columns = {row[1] for row in runtime.db.execute("PRAGMA table_info(registered_vehicles)")}
            for column, definition in (
                ("world_revision", "INTEGER NOT NULL DEFAULT 0"),
                ("updated_at_ms", "INTEGER"), ("checkpoint_at_ms", "INTEGER"),
                ("pose", "TEXT"), ("model", "TEXT"), ("public_owner", "TEXT"),
            ):
                if column not in columns:
                    runtime.db.execute(f"ALTER TABLE registered_vehicles ADD COLUMN {column} {definition}")
            runtime.db.execute("""CREATE INDEX IF NOT EXISTS registered_vehicle_map_revision
                ON registered_vehicles(world,level,world_revision)""")
            for vehicle, world, owner, name in runtime.db.execute(
                "SELECT vehicle,world,owner,player FROM registered_vehicles WHERE world_revision=0 ORDER BY vehicle"
            ).fetchall():
                public_owner = (player_id(name, runtime.keys[name]) if runtime.enrollment(name) == owner
                                else hashlib.sha256(("retired-vehicle-owner:" + owner).encode()).hexdigest()[:32])
                runtime.db.execute("UPDATE registered_vehicles SET public_owner=? WHERE vehicle=?",
                                   (public_owner, vehicle))
                self.advance(world, vehicle)

    def advance(self, world, vehicle, stamp=None):
        """Assign a durable revision in the caller's SQLite transaction."""
        r = self.runtime
        r.db.execute("""INSERT INTO vehicle_registry_revisions VALUES (?,1)
            ON CONFLICT(world) DO UPDATE SET revision=revision+1""", (world,))
        r.db.execute("""UPDATE registered_vehicles SET
            world_revision=(SELECT revision FROM vehicle_registry_revisions WHERE world=?),
            updated_at_ms=COALESCE(?,updated_at_ms) WHERE vehicle=? AND world=?""",
            (world, stamp, vehicle, world))

    def record_pose(self, world, player, binding, session, pose, stamp):
        """Persist only the full transform authenticated for the selected vehicle."""
        r = self.runtime
        model = binding.get("reported_model")
        updated = r.db.execute("""UPDATE registered_vehicles SET pose=?, model=COALESCE(?,model)
            WHERE world=? AND vehicle=? AND owner=? AND level=?
            AND (pose IS NULL OR json_extract(pose,'$.sample_time_ms') < ?)""",
            (json.dumps(pose), model, world, binding["vehicle"], r.enrollment(player), session["level"],
             pose["sample_time_ms"]))
        if updated.rowcount:
            self.advance(world, binding["vehicle"], stamp)

    def registry(self, world, headers, *, owner=None):
        r = self.runtime
        record = dispatch(r.db, {"op":"get", "world":world})
        level = record["state"]["active_map"]
        revision_row = r.db.execute(
            "SELECT revision FROM vehicle_registry_revisions WHERE world=?", (world,)).fetchone()
        revision = revision_row[0] if revision_row else 0
        cursors = headers.get_all("X-After-Revision") or []
        maps = headers.get_all("X-Registry-Map") or []
        if cursors and (owner is not None or len(cursors) != 1 or not re.fullmatch(r"[0-9]{1,19}", cursors[0])
                        or len(maps) != 1):
            raise ValueError("A registry delta requires one revision and map")
        if cursors and (maps[0] != level or int(cursors[0]) > revision):
            raise Conflict("registry_snapshot_required")
        after = int(cursors[0]) if cursors else 0
        filter_column, filter_value = ("owner", owner) if owner is not None else ("level", level)
        presence = [session for session in r.sessions.values() if session["managed"] and session["world"] == world]
        vehicles = []
        for row in r.db.execute(f"""SELECT vehicle,identity,level,anchor,revision,checkpoint,
            world_revision,updated_at_ms,checkpoint_at_ms,pose,model,public_owner
            FROM registered_vehicles WHERE world=? AND {filter_column}=? AND world_revision>?
            ORDER BY world_revision""", (world, filter_value, after)):
            (vehicle, identity, map_name, anchor, checkpoint_revision, checkpoint,
             changed, updated, checkpoint_at, pose, model, public_owner) = row
            saved = json.loads(checkpoint) if checkpoint else None
            live = json.loads(pose) if pose else None
            if live and (checkpoint_at is None or live["received_at_ms"] > checkpoint_at):
                position = [value / 1000 for value in live["position_mm"]]
                orientation = [value / 1_000_000 for value in live["basis_millionths"]]
                source = "bound_client_pose"
            elif saved:
                position, orientation, source = saved["position"], saved["orientation"], "client_checkpoint"
            else:
                position = orientation = source = None
            entry = dict(vehicle_id=vehicle, owner_id=public_owner, world=world, level=map_name,
                         model=model, position=position, orientation=orientation, pose_source=source,
                         fuel=None, damage=None, upgrades=None, addons=None, cargo=None, trailer_id=None,
                         updated_at_ms=updated, world_revision=changed,
                         deployment_status="last_known_on_map" if source else "unknown",
                         field_sources={"model":"client_report"} if model else {})
            if owner is not None:
                entry.update(identity=identity, anchor=anchor, checkpoint=saved,
                             checkpoint_revision=checkpoint_revision)
            vehicles.append(entry)
        # Presence is a complete replacement even in a durable delta.
        online = [dict(owner_id=session["player_id"], vehicle_id=session["vehicle_id"], level=session["level"])
                  for session in presence]
        return dict(world=world, level=level, revision=revision, world_state_revision=record["revision"],
                    hour=record["state"]["clock_hour"], full=not cursors, vehicles=vehicles,
                    online_owners=online, boot_id=self.boot_id)

    def resolve(self, player, session):
        with self.runtime.lock:
            self.runtime.expire(time.time())
            binding = self.selected.get(player)
            if not binding or not secrets.compare_digest(binding["session"].encode(), session.encode("utf8")):
                raise StaleSession("stale_session")
            return binding["world"]

    def close(self, player):
        self.runtime.forget_session(player)
        self.selected.pop(player, None)
        if player in self.runtime.keys:
            self.runtime.wire_keys[player] = self.runtime.keys[player]
        else:
            self.runtime.wire_keys.pop(player, None)

    def startup_retry(self, player, request_id, body):
        """Return only the current receipt. Never resurrect a previously accepted request."""
        r = self.runtime
        r.expire(time.time())
        active = self.selected.get(player)
        if active and active.get("startup_request", {}).get("request_id") == request_id:
            if "switched_from" in active:
                # Only switch() can retry this receipt after checking its predecessor.
                raise Conflict("session_occupied")
            if active["startup_request"] != body:
                raise Conflict("request_conflict")
            return active["startup_receipt"]
        used = r.db.execute("SELECT 1 FROM accepted_startup_requests WHERE enrollment=? AND request_digest=?",
                            (r.enrollment(player), hashlib.sha256(request_id.encode()).digest())).fetchone()
        if used:
            raise Conflict("request_retired")
        if active or player in r.sessions:
            raise Conflict("session_occupied")
        return None

    def grant(self, player, key, record, protocol, negotiated, startup):
        name = record["world"]
        r = self.runtime
        session = secrets.token_hex(16)
        wire_key = secrets.token_bytes(32)
        receipt = dict(world=name, revision=record["revision"], level=record["state"]["active_map"],
                       hour=record["state"]["clock_hour"], session=session, udp_key=wire_key.hex(),
                       boot_id=self.boot_id)
        binding = dict(world=name, session=session, protocol_version=protocol)
        if negotiated:
            receipt.update(protocol_version=protocol, player_id=player_id(player, key))
        if startup:
            digest = hashlib.sha256(startup["request_id"].encode()).digest()
            with r.db:
                inserted = r.db.execute("INSERT OR IGNORE INTO accepted_startup_requests VALUES (?,?)",
                                        (r.enrollment(player),digest))
                if inserted.rowcount != 1:
                    raise Conflict("request_retired")
                if "code_digest" in startup:
                    campaign_descriptors.remember_code(r, player, name, startup["code_digest"])
            binding.update(startup_request=startup, startup_receipt=receipt, startup_expires_at=time.time()+30)
        self.close(player)
        self.selected[player] = binding
        r.wire_keys[player] = wire_key
        return receipt

    def switch(self, player, key, headers, body):
        target, nonce = body["world"], body["request_id"]
        if (not isinstance(target,str) or not re.fullmatch("[a-z0-9_-]{1,32}",target)
                or not isinstance(nonce,str) or not re.fullmatch("[0-9a-f]{32}",nonce)):
            raise ValueError("Invalid world switch")
        source = headers.get_all("X-World") or []
        session = headers.get_all("X-Session") or []
        if len(source) != 1 or len(session) != 1:
            raise StaleSession("stale_session")
        r = self.runtime
        r.expire(time.time())
        binding = self.selected.get(player, {})
        predecessor = (source[0], session[0])
        if binding.get("switched_from") == predecessor and binding.get("startup_request") == body:
            return binding["startup_receipt"]
        if self.resolve(player, session[0]) != source[0]:
            raise Conflict("wrong_world")
        presence = r.sessions.get(player, {})
        if ("startup_request" not in binding or binding["protocol_version"] != 2
                or not presence.get("managed") or presence.get("world") != source[0]
                or not re.fullmatch(r"level_main_menu(?:_[a-z0-9]+)*", presence["level"])):
            raise Conflict("switch_requires_title_session")
        if target == source[0] and "code_digest" not in body:
            raise Conflict("already_selected")
        record = dispatch(r.db, {"op":"get","world":target})
        if "error" in record:
            raise LookupError("World not found")
        receipt = self.grant(player, key, record, 2, True, body)
        self.selected[player]["switched_from"] = predecessor
        return receipt

    def handle(self, path, method, player, key, headers, body):
        r = self.runtime
        with r.lock:
            if r.credential(player) != key:
                raise PermissionError("Enrollment changed")
            if method not in ROUTES[path].split():
                raise ValueError("Unsupported method")
            if path == "/worlds":
                worlds = []
                for name, rev, raw in r.db.execute("SELECT id,revision,state FROM worlds ORDER BY id"):
                    state = json.loads(raw)
                    worlds.append(dict(world=name, revision=rev, level=state["active_map"], hour=state["clock_hour"]))
                return {"worlds":worlds, "boot_id":self.boot_id, "protocol_versions":list(PROTOCOL_VERSIONS),
                        "capabilities":["title_world_switch_v1", "project_session_codes_v1", "persistent_registry_v1",
                                        "automatic_parked_descriptors_v1", "canonical_black_river_v1"]}
            if path in ("/campaign/state", "/campaign/commit"):
                if (not isinstance(body,dict) or not isinstance(body.get("world"),str)
                        or not re.fullmatch(r"[a-z0-9_-]{1,32}",body["world"])
                        or any(headers.get_all(k) for k in ("X-World","X-Session","X-Vehicle"))):
                    raise ValueError("Expected a closed-game campaign request")
                world = body["world"]
                campaign_descriptors.check_permission(r, player, world)
                owner = r.enrollment(player)
                try:
                    if path == "/campaign/state":
                        fields(body, {"world"})
                        return canonical_campaign.state(r.db,world,owner)
                    return canonical_campaign.commit(r.db,owner,body)
                except canonical_campaign.CampaignConflict as exc:
                    raise Conflict(str(exc)) from exc
            if path == "/campaign/catalog" and method == "POST":
                if (not isinstance(body,dict) or set(body) not in ({"world"}, {"world","code"})
                        or not isinstance(body["world"],str) or not re.fullmatch("[a-z0-9_-]{1,32}",body["world"])
                        or any(headers.get_all(k) for k in ("X-World","X-Session","X-Vehicle"))):
                    raise ValueError("Invalid closed-game catalog request")
                world = body["world"]
                if "code" in body:
                    issued_world,digest = self.codes.redeem(body["code"],player)
                    if issued_world != world:
                        raise PermissionError("Invitation world differs")
                    with r.db:
                        campaign_descriptors.remember_code(r, player, world, digest)
                campaign_descriptors.check_permission(r, player, world)
                return campaign_descriptors.catalog(self,player,key,world,Conflict)
            if path == "/world-session/code":
                fields(body, {"code", "request_id"})
                nonce = body["request_id"]
                if not isinstance(nonce, str) or not re.fullmatch("[0-9a-f]{32}", nonce):
                    raise ValueError("Invalid project code request")
                world, digest = self.codes.redeem(body["code"], player)
                startup = dict(world=world, request_id=nonce, code_digest=digest)
                if headers.get_all("X-Session") or headers.get_all("X-World"):
                    return self.switch(player, key, headers, startup)
                prior = self.startup_retry(player, nonce, startup)
                if prior is not None:
                    return prior
                record = dispatch(r.db, {"op":"get", "world":world})
                if "error" in record:
                    raise LookupError("World not found")
                return self.grant(player, key, record, 2, True, startup)
            if path == "/world-session/switch":
                fields(body, {"world","request_id"})
                return self.switch(player, key, headers, body)
            if path == "/world-session":
                renewing = isinstance(body, dict) and "after_restart" in body
                negotiate = isinstance(body, dict) and "protocol_versions" in body
                conditional = isinstance(body, dict) and "if_idle" in body
                fields(body, {"world"} | ({"after_restart"} if renewing else set()) |
                       ({"protocol_versions"} if negotiate else set()) |
                       ({"if_idle", "request_id"} if conditional else set()))
                if conditional and (renewing or body["if_idle"] is not True or
                        not isinstance(body["request_id"], str) or not re.fullmatch("[0-9a-f]{32}",body["request_id"])):
                    raise ValueError("Invalid conditional startup request")
                protocol = 1
                if negotiate:
                    offered = body["protocol_versions"]
                    if (not isinstance(offered, list) or not 1 <= len(offered) <= 16 or
                            any(type(v) is not int or not 1 <= v <= 65535 for v in offered)):
                        raise ValueError("Invalid protocol version list")
                    protocol = next((v for v in PROTOCOL_VERSIONS if v in offered), None)
                    if protocol is None:
                        raise Conflict("unsupported_protocol")
                if renewing:
                    previous = body["after_restart"]
                    if not isinstance(previous, str) or not re.fullmatch(r"[0-9a-f]{32}", previous):
                        raise ValueError("Invalid previous boot identifier")
                    if previous == self.boot_id or player in self.selected:
                        raise Conflict("Another session is already active or the server has not restarted")
                name = body["world"]
                if not isinstance(name,str) or not re.fullmatch(r"[a-z0-9_-]{1,32}", name):
                    raise ValueError("Invalid world name")
                if headers.get_all("X-World") not in (None,[name]):
                    raise Conflict("Wrong world")
                if conditional:
                    prior = self.startup_retry(player, body["request_id"], body)
                    if prior is not None:
                        return prior
                record = dispatch(r.db, {"op":"get","world":name})
                if "error" in record:
                    raise LookupError("World not found")
                return self.grant(player, key, record, protocol, negotiate, body if conditional else None)
            world = self.resolve(player, headers.get("X-Session",""))
            if headers.get_all("X-World") != [world]:
                raise Conflict("Wrong world")
            if path in ("/campaign/catalog","/vehicles/descriptor","/vehicles/descriptor/retire"):
                grant = self.selected[player]
                code_digest = grant.get("startup_request",{}).get("code_digest")
                if grant["protocol_version"] != 2 or code_digest is None:
                    raise PermissionError("Automatic sharing requires a project code")
                campaign_descriptors.check_permission(r, player, world, code_digest)
                if path == "/campaign/catalog":
                    return campaign_descriptors.catalog(self,player,key,world,Conflict)
                vehicles = headers.get_all("X-Vehicle") or []
                if (len(vehicles) != 1 or not re.fullmatch(r"[a-f0-9]{32}",vehicles[0])
                        or grant.get("vehicle") not in (None,vehicles[0])):
                    raise Conflict("Different vehicle binding")
                return campaign_descriptors.publish(self,world,player,key,vehicles[0],body,
                    path=="/vehicles/descriptor/retire",Conflict)
            if path == "/campaign-entry-map":
                grant = self.selected[player]
                if grant["protocol_version"] != 2 or "code_digest" not in grant.get("startup_request", {}):
                    raise PermissionError("Campaign entry requires project-code admission")
                level = dispatch(r.db, {"op":"get","world":world})["state"]["active_map"]
                return entry_descriptor.entry(r, world, level, player_id(player, key))
            if path in ("/persistent-world", "/vehicles"):
                if self.selected[player]["protocol_version"] != 2:
                    raise Conflict("registry_requires_protocol_2")
                return self.registry(world, headers, owner=r.enrollment(player) if path == "/vehicles" else None)
            if path == "/world-snapshot":
                if self.selected[player]["protocol_version"] != 2:
                    raise Conflict("snapshot_requires_protocol_2")
                now = time.time()
                r.expire(now)
                record = dispatch(r.db, {"op":"get","world":world})
                return r.snapshots.collect(record, r.sessions, self.selected, r.keys, self.boot_id, int(now*1000))
            if path == "/world-session/leave":
                fields(body, [])
                self.close(player)
                return {"world":world}
            if path == "/peers":
                r.expire(time.time())
                return {"world":world,"players":sorted(p for p,s in r.sessions.items()
                        if p != player and s["world"] == world and s["managed"])}
            if path == "/vehicles/unbind":
                fields(body, [])
                self.selected[player].pop("vehicle", None)
                self.selected[player].pop("vehicle_level", None)
                self.selected[player].pop("reported_model", None)
                r.endpoint_for(world, True).live_poses.pop(player.encode(), None)
                r.snapshots.forget(player)
                if player in r.sessions:
                    r.sessions[player]["vehicle_id"] = None
                return {"world":world}
            owner = r.enrollment(player)
            if path == "/vehicles/register":
                vehicle = self.register(world, owner, player, body)
            else:
                vehicle = headers.get("X-Vehicle", "")
                if self.selected[player].get("vehicle") != vehicle:
                    raise Conflict("Register this vehicle in this session first")
            return self.checkpoint(world, owner, vehicle, body, update=method == "POST" and path == "/vehicles/checkpoint")

    def register(self, world, owner, player, body):
        r = self.runtime
        fields(body, ["identity","map","anchor"])
        identity, level, anchor = (body[k] for k in ("identity","map","anchor"))
        if not (isinstance(identity,str) and re.fullmatch(r"[0-9a-f]{16}", identity)
                and isinstance(anchor,str) and re.fullmatch(r"[0-9]{1,4}",anchor)
                and isinstance(level,str) and re.fullmatch(r"(?:mod_)?level_[a-z0-9_]{1,64}",level)):
            raise ValueError("Invalid native vehicle binding")
        if dispatch(r.db, {"op":"get","world":world})["state"]["active_map"] != level:
            raise Conflict("Vehicle belongs to another map")
        automatic = (level == "level_us_01_01" and anchor == "1472"
                     and "code_digest" in self.selected[player].get("startup_request",{}))
        with r.db:
            if not entry_descriptor.can_register(r, world, owner, identity):
                raise Conflict("Projected vehicle belongs to another enrollment")
            if automatic and r.db.execute("""SELECT 1 FROM registered_vehicles
                    WHERE world=? AND identity=? AND owner<>? LIMIT 1""",(world,identity,owner)).fetchone():
                raise Conflict("Native vehicle is already registered to another enrollment")
            vehicle = secrets.token_hex(16)
            inserted = r.db.execute("""INSERT INTO registered_vehicles
                (vehicle,world,owner,player,identity,level,anchor,public_owner)
                VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(world,owner,identity) DO NOTHING""",
                (vehicle,world,owner,player,identity,level,anchor,player_id(player,r.keys[player])))
            if inserted.rowcount:
                self.advance(world, vehicle, int(time.time()*1000))
            if automatic:
                # Protect first registration before its initial checkpoint/publication arrives.
                r.db.execute("""INSERT INTO campaign_entry_bindings(world,identity,vehicle)
                    SELECT world,identity,vehicle FROM registered_vehicles
                    WHERE world=? AND owner=? AND identity=? AND level=? AND anchor=?
                    ON CONFLICT(world,identity) DO NOTHING""",(world,owner,identity,level,anchor))
        vehicle, stored_level, stored_anchor = r.db.execute("""SELECT vehicle,level,anchor
            FROM registered_vehicles WHERE world=? AND owner=? AND identity=?""",
            (world,owner,identity)).fetchone()
        if (level,anchor) != (stored_level,stored_anchor):
            raise Conflict("Native vehicle binding changed")
        if self.selected[player].get("vehicle") != vehicle:
            self.selected[player].pop("reported_model", None)
            r.endpoint_for(world, True).live_poses.pop(player.encode(), None)
            r.snapshots.forget(player)
        self.selected[player].update(vehicle=vehicle, vehicle_level=level)
        if player in r.sessions:
            r.sessions[player]["vehicle_id"] = vehicle
        return vehicle

    def checkpoint(self, world, owner, vehicle, body, *, update):
        r = self.runtime
        record = r.db.execute("""SELECT identity,level,anchor,revision,checkpoint FROM registered_vehicles
            WHERE world=? AND owner=? AND vehicle=?""", (world,owner,vehicle)).fetchone()
        if record is None:
            raise LookupError("Vehicle not registered")
        identity,level,anchor,revision,raw = record
        saved = json.loads(raw) if raw else None
        if update:
            fields(body, ["expected_revision","target"])
            target = body["target"]
            expected = body["expected_revision"]
            if type(expected) is not int or expected < 0:
                raise ValueError("Invalid expected revision")
            validate_target(target, pose=True, level=level)
            if target["identity"] != identity or target["anchor"] != anchor:
                raise Conflict("Native vehicle binding changed")
            if expected != revision and not (target == saved and expected == revision-1):
                raise Conflict("Stale checkpoint revision")
            if target != saved:
                with r.db:
                    now = int(time.time()*1000)
                    updated = r.db.execute("""UPDATE registered_vehicles
                        SET checkpoint=?,revision=revision+1,checkpoint_at_ms=?
                        WHERE vehicle=? AND revision=?""", (json.dumps(target, allow_nan=False), now, vehicle,expected))
                    if updated.rowcount != 1:
                        raise Conflict("Stale checkpoint revision")
                    self.advance(world, vehicle, now)
                revision += 1
                saved = target
        return dict(world=world,vehicle=vehicle,revision=revision,checkpoint=saved)
