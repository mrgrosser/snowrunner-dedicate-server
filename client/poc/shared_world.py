"""Observe one authenticated entry and reconcile the durable map with the reserved save."""
import hashlib
import hmac
import json
import time

from association import valid_receipt
from automatic_campaign import title_preparation
from compare_truck_motion import candidates
from manager import replace, request, settings
from witness_pickup import campaign_scope, read_state


def reconcile(snapshot, inventory, cfg, level, native_ids, active, projection=None, automatic=None):
    for response in (snapshot, inventory):
        if (response["world"] != cfg["world"] or response["level"] != level or
                response["full"] is not True or response["boot_id"] != snapshot["boot_id"]):
            raise ValueError("World or map changed during snapshot read")
    owner = hmac.digest(bytes.fromhex(cfg["key"]), b"snowrunner-public-player-id-v1\0" +
                        cfg["player"].encode("ascii"), "sha256")[:16].hex()
    owned = {r["vehicle_id"]: r["identity"] for r in inventory["vehicles"]
             if r["level"] == level and r["owner_id"] == owner}
    members = snapshot["online_owners"]
    online = {p["owner_id"]: p for p in members}
    if len(online) != len(members):
        raise ValueError("Ambiguous session membership in map snapshot")
    claimed = {}
    for member in members:
        vehicle = member.get("vehicle_id")
        if vehicle:
            if vehicle in claimed:
                raise ValueError("Multiple sessions report the same vehicle binding")
            claimed[vehicle] = member
    matched = set()
    rows = []
    for row in snapshot["vehicles"]:
        if row["world"] != cfg["world"] or row["level"] != level:
            raise ValueError("Vehicle outside the assigned map")
        vehicle = row["vehicle_id"]
        representation = "unresolved"
        if row["owner_id"] == owner:
            identity = owned.get(vehicle)
            if identity and native_ids is not None:
                if identity in native_ids:
                    matched.add(identity)
                    representation = "saved_descriptor"
                else:
                    representation = "no_matching_saved_ck1500"
            if identity and vehicle == active:
                role = "own_active"
                representation = "live_controlled_chassis"
            elif row["deployment_status"] == "last_known_on_map":
                role = "own_last_known_on_map"
            else:
                role = "own_unlocated"
        else:
            role = "other_owner_online" if row["owner_id"] in online else "other_owner_offline"
            evidence = (automatic or {}).get(vehicle, projection)
            if (evidence and evidence["vehicle_id"] == vehicle and evidence["owner_id"] == row["owner_id"]
                    and native_ids is not None and evidence["identity"] in native_ids):
                matched.add(evidence["identity"])
                representation = "projected_saved_descriptor"
        member = online.get(row["owner_id"])
        binding = "unbound"
        if vehicle in claimed:
            if claimed[vehicle] is not member:
                raise ValueError("Vehicle session binding differs from persistent owner")
            if member.get("level") == level:
                binding = "owner_session_bound"
            elif "level" not in member:
                binding = "unknown"
        elif member is not None and "vehicle_id" not in member:
            binding = "unknown"
        rows.append(dict(vehicle_id=vehicle, owner_id=row["owner_id"], role=role,
                         session_binding=binding, representation=representation))
    return dict(vehicles=rows, unmatched_saved_ck1500_count=(
        None if native_ids is None else len(native_ids - matched)))


def observe(home, permit_file, session, entry, pid):
    permit = json.loads(permit_file.read_bytes())
    remote, slot, _, _ = campaign_scope(home, permit)
    cfg = dict(settings(home), world=permit["world"], session=session)
    if cfg["player"] != permit["player"]:
        raise ValueError("Enrollment changed")
    level = permit["level"]
    projection = None
    receipt = home / "campaign-entry-receipt.json"
    if receipt.is_file():
        item = json.loads(receipt.read_bytes())
        if (item.get("world"), item.get("player"), item.get("slot"), item.get("level"), item.get("registration")) == (
                cfg["world"], cfg["player"], slot, level, permit["sourceRegistrationSha256"]):
            projection = item
    path = remote / f"{slot-1}_sts_{level}.cfg"
    automatic_entry = (home / "automatic-world.json").is_file()
    automatic = {}
    ledger = home / "automatic-map.json"
    if ledger.is_file():
        item = json.loads(ledger.read_bytes())
        bound = item.get("scope", {})
        if (bound.get("registration"), bound.get("server_cert"), bound.get("world"), bound.get("player"),
                bound.get("level"), bound.get("slot")) == (permit["sourceRegistrationSha256"],
                permit["serverCertificateSha256"], cfg["world"], cfg["player"], level, slot):
            automatic = {r["vehicle_id"]: r for r in item["vehicles"]}
    last_digest = native_ids = None
    fresh_until = time.monotonic() + 60
    while time.monotonic() < fresh_until:
        state = read_state(home / "native-state.json")
        now = time.time_ns() // 1_000_000
        if state.get("game_pid") != pid:
            return
        if not 0 <= now - state["captured_at_ms"] <= 5000 or not state.get("authenticated"):
            time.sleep(1)
            continue
        if (state.get("entry_session"), state.get("world"), state.get("player"), state.get("assigned_level")) != (
                entry, cfg["world"], cfg["player"], level):
            return
        fresh_until = time.monotonic() + 60
        if state["level"] == level or state["level"].startswith("level_main_menu"):
            check_title = automatic_entry and state["level"].startswith("level_main_menu")
            try:
                snapshot = request(home, cfg, "persistent-world")
                inventory = request(home, cfg, "vehicles")
                if check_title:
                    catalog = request(home, cfg, "campaign/catalog")
                    if catalog["boot_id"] != snapshot["boot_id"]:
                        raise ValueError("Server restarted during title entry")
                    readiness = title_preparation(home, cfg, catalog)
                current_permit = json.loads(permit_file.read_bytes())
                if any(current_permit.get(k) != v for k, v in permit.items() if k not in ("campaignSha256", "mapSha256")):
                    return
                for name, key in (("disposable.json", "sourceRegistrationSha256"),
                                  ("host.pem", "serverCertificateSha256")):
                    if hashlib.sha256((home / name).read_bytes()).hexdigest() != permit[key]:
                        return
                raw = path.read_bytes() if path.is_file() else None
                stamp = hashlib.sha256(raw).digest() if raw is not None else None
                if stamp != last_digest:
                    native_ids = set(candidates(raw)) if raw is not None else None
                    last_digest = stamp
                latest = read_state(home / "native-state.json")
                if any(latest.get(k) != state.get(k) for k in (
                        "game_pid", "entry_session", "authenticated", "level", "world", "player", "assigned_level")):
                    continue
                now = time.time_ns() // 1_000_000
                if not 0 <= now - latest["captured_at_ms"] <= 5000:
                    continue
                active = latest.get("vehicle") if (latest.get("live_vehicle_identity_verified") and
                    valid_receipt(latest, dict(cfg, observation_id=""), level, 0, now)) else None
                view = reconcile(snapshot, inventory, cfg, level, native_ids, active, projection, automatic)
                report = dict(snapshot, reconciliation=view, entry_session=entry, game_pid=pid,
                              observed_level=latest["level"], captured_at_ms=now)
                if check_title:
                    report["campaign_preparation"] = readiness
                    replace(home / "campaign-title.txt", f"{entry} {pid} {now} {slot} {readiness}".encode("ascii"))
                replace(home / "persistent-map.json", json.dumps(report).encode())
            except (OSError, ValueError, KeyError) as error:
                if check_title:
                    stamp = time.time_ns() // 1_000_000
                    replace(home / "campaign-title.txt", f"{entry} {pid} {stamp} {slot} unavailable".encode("ascii"))
                replace(home / "shared-map-error.json", json.dumps(dict(entry_session=entry,
                        game_pid=pid, captured_at_ms=now, error=type(error).__name__)).encode())
        time.sleep(3)
