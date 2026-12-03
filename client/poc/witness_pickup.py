"""Development witness for a designated Black River slot after a normal title-screen join."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import time

sys.path[:0] = [str(Path(__file__).resolve().parents[2] / "tools"), str(Path(__file__).resolve().parents[1])]
from association import associated_identity, valid_receipt
from manager import replace
from world_connection import saved_target


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def read_state(path):
    # The game replaces this heartbeat twice a second. Windows can deny an
    # open during replacement even though both complete versions are readable.
    for attempt in range(8):
        try:
            return json.loads(path.read_bytes())
        except (PermissionError, FileNotFoundError):
            if attempt == 7:
                raise
            time.sleep(.025)


def campaign_scope(home, permit):
    registry = (home / "disposable.json").read_bytes()
    if (digest(registry) != permit["sourceRegistrationSha256"] or
            digest((home / "host.pem").read_bytes()) != permit["serverCertificateSha256"]):
        raise ValueError("Disposable registration or server certificate changed")
    registered = json.loads(registry)
    slot, level = registered["slot"], "level_us_01_01"
    remote = Path(registered["remote"]).resolve(strict=True)
    if slot != permit["slot"] or slot not in (2,3,4) or remote.name != "remote" or remote.parent.name != "1465360":
        raise ValueError("Unexpected disposable slot")
    stem = f"CompleteSave{slot-1}"
    campaign = remote / (stem + ".cfg")
    initial = campaign.read_bytes()
    def saved_level(raw):
        return json.loads(raw.rstrip(b"\0"))[stem]["SslValue"]["lastLoadedLevel"]
    if permit["level"] != level or digest(initial) != permit["campaignSha256"] or saved_level(initial) != level:
        raise ValueError("Campaign differs from designated Black River slot")
    return remote, slot, campaign, saved_level


def enroll(home, source, profile, accessible):
    if source:
        raw = source.read_bytes()
        permit = json.loads(raw)
    else:
        raw_registry = (home / "disposable.json").read_bytes()
        registered = json.loads(raw_registry)
        cert = digest((home / "host.pem").read_bytes())
        remote = Path(registered["remote"]).resolve(strict=True)
        slot = registered["slot"]
        if (registered["player"] != profile["player"] or registered["world"] != profile["world"]
                or registered["server_cert"] != cert or remote.name != "remote"
                or remote.parent.name != "1465360" or type(slot) != int or slot not in (2, 3, 4)):
            raise ValueError("Existing disposable registration differs from this enrollment")
        permit = {"world": registered["world"], "player": profile["player"], "slot": slot,
                  "level": "level_us_01_01", "sourceRegistrationSha256": digest(raw_registry),
                  "serverCertificateSha256": cert,
                  "campaignSha256": digest((remote / f"CompleteSave{slot-1}.cfg").read_bytes())}
        raw = json.dumps(permit).encode()
    if permit["player"] != profile["player"] or permit["world"] not in accessible:
        raise ValueError("Pickup permit does not match the authenticated enrollment")
    existing = home / "pickup-permit.json"
    if existing.is_file() and (home / "automatic-world.json").is_file():
        previous_raw = existing.read_bytes()
        previous = json.loads(previous_raw)
        if automatic(home, previous):
            scope_keys = ("world", "player", "slot", "level", "sourceRegistrationSha256", "serverCertificateSha256")
            if any(previous[k] != permit[k] for k in scope_keys):
                raise ValueError("Automatic-world registration differs from the requested enrollment")
            permit, raw = previous, previous_raw
    campaign_scope(home, permit)
    if not existing.is_file() or existing.read_bytes() != raw:
        replace(existing, raw)
    print(f"Automatic pickup witness enabled for designated disposable slot {permit['slot']}.")


def registration_is_unambiguous(identity, inventory, present, level):
    known = {row["identity"] for row in inventory if row["level"] == level}
    return identity in present and (identity in known or known.issubset(present))


def automatic(home, permit):
    if "mapSha256" not in permit or not (home / "automatic-world.json").is_file():
        return False
    from auto_lifecycle import enabled
    return enabled(home, permit)


def renew_permit(home, permit_file, permit, campaign, current, map_file, raw, *, witnessed):
    if (permit != json.loads(permit_file.read_bytes()) or campaign.read_bytes() != current or
            digest((home / "disposable.json").read_bytes()) != permit["sourceRegistrationSha256"] or
            digest((home / "host.pem").read_bytes()) != permit["serverCertificateSha256"]):
        raise ValueError("Campaign authorization changed during the save")
    updated = dict(permit, campaignSha256=digest(current))
    if automatic(home, permit):
        if map_file.read_bytes() != raw:
            raise ValueError("Map changed during the witnessed save")
        if not witnessed and permit["mapSha256"] != digest(raw):
            raise ValueError("Cannot renew authorization for an unattributed map change")
        updated["mapSha256"] = digest(raw)
    if updated != permit:
        replace(permit_file, json.dumps(updated).encode())
    return updated


def witness(home, permit_file, seconds, entry=None, pid=None, session=None):
    permit_raw = permit_file.read_bytes()
    permit = json.loads(permit_raw)
    remote, slot, campaign, saved_level = campaign_scope(home, permit)
    level = permit["level"]
    status = home / "native-state.json"
    title = json.loads(((home / "pickup-title.json") if entry else status).read_bytes())
    if entry is not None and (title.get("entry_session") != entry or title.get("game_pid") != pid):
        raise ValueError("Superseded title selection")
    now = time.time_ns() // 1_000_000
    start = title["captured_at_ms"]
    def scoped(s):
        return (s.get("authenticated") is True and s.get("world") == permit["world"] and
                s.get("player") == permit["player"] and s.get("assigned_level") == level)
    if (not scoped(title) or not re.fullmatch(r"level_main_menu(?:_[a-z0-9]+)*",title["level"]) or
            not re.fullmatch("[a-f0-9]{32}",title["entry_session"]) or
            not 0 <= now-start <= (15000 if entry else 3000)):
        raise ValueError("Start the witness after code confirmation, while still at the title")
    print("Watching the designated slot for an in-game Black River autosave.", flush=True)
    end = time.monotonic()+seconds if seconds is not None else math.inf
    map_file = remote / f"{slot-1}_sts_{level}.cfg"
    proof = None
    last_authenticated = time.monotonic()
    while time.monotonic() < end:
        time.sleep(.55)
        state = read_state(status)
        now = time.time_ns() // 1_000_000
        if state.get("game_pid") != title["game_pid"] or permit_file.read_bytes() != permit_raw:
            raise ValueError("Game process or pickup authorization changed")
        if state.get("authenticated") and (not scoped(state) or state.get("entry_session") != title["entry_session"]):
            raise ValueError("Authenticated world or grant changed")
        if not state.get("authenticated") or not 0 <= now-state["captured_at_ms"] <= 5000:
            proof = None
            if time.monotonic()-last_authenticated > 60:
                raise ValueError("No fresh authenticated heartbeat after the loading interval")
            continue
        last_authenticated = time.monotonic()
        cfg = dict(world=permit["world"], player=permit["player"], observation_id="")
        if not valid_receipt(state,cfg,level,start,now) or not map_file.is_file():
            proof = None
            continue
        stamp = map_file.stat().st_mtime_ns // 1_000_000
        if stamp < start or abs(stamp-state["captured_at_ms"]) > 10000:
            proof = None
            continue
        raw = map_file.read_bytes()
        current = campaign.read_bytes()
        if saved_level(current) != level:
            raise ValueError("Disposable campaign changed map")
        identity = associated_identity(raw,state)
        if not identity or stamp != map_file.stat().st_mtime_ns // 1_000_000:
            proof = None
            continue
        key = (state["binding"],identity,digest(raw),digest(current))
        when = state["captured_at_ms"]
        if proof and proof[0]==key and 500<=when-proof[1]<=10000:
            anchor = saved_target(raw,identity,level)["anchor"]
            if session:
                from compare_truck_motion import candidates
                from manager import request, settings
                cfg = dict(settings(home), world=permit["world"], session=session)
                if cfg["player"] != permit["player"]:
                    raise ValueError("Enrollment changed before registration")
                inventory = request(home, cfg, "vehicles")["vehicles"]
                if not registration_is_unambiguous(identity, inventory, set(candidates(raw)), level):
                    raise ValueError("A previously registered pickup is missing from the map. "
                                     "Garage identity continuity requires verification.")
            latest = read_state(status)
            if (any(latest.get(k) != state[k] for k in ("game_pid","entry_session","binding"))
                    or not scoped(latest) or latest.get("level") != level
                    or time.time_ns() // 1_000_000 - when > 3000
                    or map_file.read_bytes() != raw or campaign.read_bytes() != current
                    or permit_file.read_bytes() != permit_raw
                    or digest((home / "disposable.json").read_bytes()) != permit["sourceRegistrationSha256"]
                    or digest((home / "host.pem").read_bytes()) != permit["serverCertificateSha256"]):
                raise ValueError("Scope changed during verification")
            receipt = f'{state["entry_session"]} {state["game_pid"]} {state["binding"]} {when} {identity} {anchor}\n'
            replace(home / "pickup-witness.txt", receipt.encode("ascii"))
            if entry:
                renew_permit(home, permit_file, permit, campaign, current, map_file, raw, witnessed=True)
            print("Matched the active chassis to a unique saved CK1500 on two fresh readings.")
            return identity
        if not proof or proof[0]!=key or when-proof[1]>10000:
            proof = key,when
    raise TimeoutError("No contemporaneous saved CK1500 matched the active game vehicle")


def entry_checkpoints(home, permit_file, session):
    from manager import settings, request
    from world_connection import same_pose
    permit = json.loads(permit_file.read_bytes())
    remote, slot, _, _ = campaign_scope(home, permit)
    cfg = dict(settings(home), world=permit["world"], session=session)
    if cfg["player"] != permit["player"]:
        raise ValueError("Enrollment changed")
    rows = request(home, cfg, "vehicles")["vehicles"]
    if automatic(home, permit) and (home / "descriptor-publications.sqlite").is_file():
        from descriptor_publication import Publication
        for row in rows:
            if row["level"] == permit["level"] and row["checkpoint"]:
                publication = Publication(home, cfg, permit, row["vehicle_id"], row["identity"])
                publication.recover(row["checkpoint_revision"],row["checkpoint"])
                publication.flush(row["checkpoint_revision"],force=True)
    path = remote / f"{slot-1}_sts_{permit['level']}.cfg"
    if not path.is_file():
        return {}
    raw = path.read_bytes()
    matched = {}
    receipt_path = home / "registry-receipt.json"
    previous = json.loads(receipt_path.read_bytes()) if receipt_path.exists() else {}
    for row in rows:
        if row["level"] == permit["level"] and row["checkpoint"]:
            try:
                local = saved_target(raw, row["identity"], permit["level"])
            except KeyError:
                continue
            if same_pose(local, row["checkpoint"]):
                matched[row["vehicle_id"]] = (row["checkpoint_revision"], local)
            elif (row["pose_source"] == "bound_client_pose" and previous.get("vehicle_id") == row["vehicle_id"]
                  and previous.get("revision") == row["checkpoint_revision"]
                  and previous.get("position") == row["checkpoint"]["position"]
                  and previous.get("orientation") == row["checkpoint"]["orientation"]
                  and associated_identity(raw, dict(position_m=row["position"],
                                                    orientation=row["orientation"])) == row["identity"]):
                matched[row["vehicle_id"]] = (row["checkpoint_revision"], local)
    return matched


def track_registry(home, permit_file, entry, pid, session, identity, before_load):
    from manager import settings, request, game_closed
    from world_connection import same_pose, json_bytes
    permit = json.loads(permit_file.read_bytes())
    remote, slot, campaign, saved_level = campaign_scope(home, permit)
    level = permit["level"]
    map_file = remote / f"{slot-1}_sts_{level}.cfg"
    cfg = dict(settings(home), world=permit["world"], session=session)
    if cfg["player"] != permit["player"]:
        raise ValueError("Enrollment changed")
    def api(path, body=None):
        return request(home, cfg, path, json_bytes(body).decode() if body is not None else None)

    checkpoint = None
    last_map_hash = None
    vehicle = None
    restored = False
    deferred = None
    last_observation = None
    last_map_heartbeat = None
    checked_absence = None
    publication = None

    def send_checkpoint(raw, target, current):
        nonlocal permit
        if publication:
            campaign_raw = campaign.read_bytes()
            if saved_level(campaign_raw) != level:
                raise ValueError("Disposable campaign changed before checkpoint")
            permit = renew_permit(home,permit_file,permit,campaign,campaign_raw,map_file,raw,witnessed=True)
            publication.stage_checkpoint(raw,target,current["revision"]+1)
        result = api("vehicles/checkpoint", dict(expected_revision=current["revision"], target=target))
        if not same_pose(target,result["checkpoint"]):
            raise ValueError("Checkpoint readback differs")
        if publication:
            publication.recover(result["revision"],result["checkpoint"])
        return result

    def withdraw_if_absent(raw, stamp, now):
        from black_river_projection import local_pickups
        nonlocal permit
        if (last_map_heartbeat is None or abs(stamp-last_map_heartbeat) > 10000 or
                not 0 <= now-stamp <= 30000):
            return
        try:
            _, present, stock = local_pickups(raw)
        except ValueError:
            return
        current = campaign.read_bytes()
        if identity not in present | stock and saved_level(current) == level:
            permit = renew_permit(home,permit_file,permit,campaign,current,map_file,raw,witnessed=True)
            publication.retire(checkpoint["revision"],current,slot)
            publication.flush(checkpoint["revision"],force=True)

    while True:
        try:
            game_closed()
        except ValueError:
            pass
        else:
            break
        time.sleep(.5)
        state = read_state(home / "native-state.json")
        now = time.time_ns() // 1_000_000
        if state.get("game_pid") != pid or state.get("entry_session") != entry:
            return
        if (state.get("authenticated") is True and state.get("world") == cfg["world"]
                and state.get("player") == cfg["player"] and state.get("assigned_level") == level
                and state.get("level") == level and 0 <= now - state["captured_at_ms"] <= 3000):
            last_map_heartbeat = state["captured_at_ms"]
            if publication and (not state.get("live_vehicle_identity_verified") or
                                state.get("vehicle") != vehicle):
                stamp = map_file.stat().st_mtime_ns // 1_000_000
                if checked_absence != stamp:
                    withdraw_if_absent(map_file.read_bytes(),stamp,now)
                    checked_absence = stamp
        if not valid_receipt(state, dict(cfg, observation_id=""), level, 0, now):
            # During exit the engine releases the chassis as it writes the map.
            # Keep the last attributed sample only within the same world and vehicle.
            if (state.get("level") != level or state.get("vehicle") != vehicle
                    or state.get("player") != cfg["player"] or state.get("world") != cfg["world"]):
                last_observation = None
            continue
        if (not state.get("live_vehicle_identity_verified") or not state.get("vehicle") or
                state.get("assigned_level") != level):
            last_observation = None
            continue
        if vehicle and state["vehicle"] != vehicle:
            return
        last_observation = state
        if checkpoint is None:
            owner = api("vehicles")
            matches = [row for row in owner["vehicles"] if row["identity"] == identity and row["level"] == level]
            if len(matches) != 1 or matches[0]["vehicle_id"] != state["vehicle"]:
                raise ValueError("Registered truck differs from owner inventory")
            vehicle = cfg["vehicle"] = matches[0]["vehicle_id"]
            checkpoint = api("vehicles/checkpoint")
            if checkpoint["checkpoint"] != matches[0]["checkpoint"]:
                raise ValueError("Checkpoint changed during registration")
            if automatic(home, permit):
                from descriptor_publication import Publication
                publication = Publication(home, cfg, permit, vehicle, identity)
        raw = map_file.read_bytes()
        if publication:
            publication.flush(checkpoint["revision"])
        if digest(raw) == last_map_hash or associated_identity(raw, state) != identity:
            continue
        save_ms = map_file.stat().st_mtime_ns // 1_000_000
        if publication and abs(save_ms - state["captured_at_ms"]) > 10000:
            continue
        if (saved_level(campaign.read_bytes()) != level or
                digest((home / "disposable.json").read_bytes()) != permit["sourceRegistrationSha256"] or
                digest((home / "host.pem").read_bytes()) != permit["serverCertificateSha256"]):
            return
        target = saved_target(raw, identity, level)
        if target["anchor"] != matches[0]["anchor"]:
            return
        saved = checkpoint["checkpoint"]
        if last_map_hash is None and saved:
            if not same_pose(target, saved):
                baseline_revision, baseline = before_load.get(vehicle, (None, None))
                settled = (baseline_revision == checkpoint["revision"] and
                           math.dist(baseline["position"], target["position"]) <= .2 and
                           math.dist(baseline["orientation"], target["orientation"]) <= .1)
                if settled:
                    target = baseline
                else:
                    receipt_path = home / "registry-receipt.json"
                    prior = json.loads(receipt_path.read_bytes()) if receipt_path.exists() else {}
                    if (prior.get("vehicle_id") == vehicle and prior.get("revision", -1) < checkpoint["revision"]
                            and prior.get("position") == target["position"]
                            and prior.get("orientation") == target["orientation"]):
                        deferred = target
                    else:
                        return
                    while True:
                        try:
                            game_closed()
                            break
                        except ValueError:
                            time.sleep(.5)
                    break
            restored = True
        if not same_pose(target, saved):
            checkpoint = send_checkpoint(raw,target,checkpoint)
        last_map_hash = digest(raw)
        replace(home / "registry-receipt.json", json_bytes(dict(entry_session=entry, vehicle_id=vehicle,
                status="checkpoint_matched" if restored else "checkpoint_captured",
                revision=checkpoint["revision"], position=target["position"], orientation=target["orientation"])))
        current = campaign.read_bytes()
        if saved_level(current) == level and permit == json.loads(permit_file.read_bytes()):
            permit = renew_permit(home, permit_file, permit, campaign, current, map_file, raw, witnessed=True)
            if publication:
                publication.capture(raw,checkpoint)
                publication.flush(checkpoint["revision"],force=True)
    if vehicle and permit == json.loads(permit_file.read_bytes()) and saved_level(campaign.read_bytes()) == level:
        current_map = map_file.read_bytes()
        try:
            local = saved_target(current_map, identity, level)
        except KeyError:
            # Recovery through storage can replace the map GUID. Preserve the owner's checkpoint.
            if publication:
                stamp = map_file.stat().st_mtime_ns // 1_000_000
                withdraw_if_absent(current_map,stamp,time.time_ns() // 1_000_000)
            api("world-session/leave", {})
            return
        latest = api("vehicles/checkpoint")
        now = time.time_ns() // 1_000_000
        save_ms = map_file.stat().st_mtime_ns // 1_000_000
        if (not deferred and last_observation and latest == checkpoint and
                abs(save_ms - last_observation["captured_at_ms"]) <= 10000 and now - 30000 <= save_ms <= now and
                local["anchor"] == matches[0]["anchor"] and
                associated_identity(current_map, last_observation) == identity and
                not same_pose(local, latest["checkpoint"])):
            latest = send_checkpoint(current_map,local,latest)
        restored_closed = False
        if deferred and same_pose(local, deferred) and latest == checkpoint:
            from world_connection import restore_closed_checkpoint
            campaign_scope(home, permit)
            restore_closed_checkpoint(home, map_file, current_map, local, latest["checkpoint"])
            current_map = map_file.read_bytes()
            local = saved_target(current_map, identity, level)
            restored_closed = True
        if same_pose(local, latest["checkpoint"]):
            witnessed = bool(restored_closed or (last_observation and now - 30000 <= save_ms <= now and
                abs(save_ms - last_observation["captured_at_ms"]) <= 10000 and
                associated_identity(current_map, last_observation) == identity))
            renew_permit(home, permit_file, permit, campaign, campaign.read_bytes(), map_file,
                         current_map, witnessed=witnessed)
            if publication:
                publication.capture(current_map,latest)
                publication.flush(latest["revision"],force=True)
            replace(home / "registry-receipt.json", json_bytes(dict(entry_session=entry, vehicle_id=vehicle,
                    status="checkpoint_matched" if restored else "checkpoint_captured",
                    revision=latest["revision"], position=local["position"], orientation=local["orientation"])))
    api("world-session/leave", {})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile",type=Path)
    parser.add_argument("permit",type=Path)
    parser.add_argument("--seconds",type=int,default=240,choices=range(10,601),metavar="10..600")
    args = parser.parse_args()
    witness(args.profile,args.permit,args.seconds)
