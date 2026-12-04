"""Manage one private campaign, vehicle and server session through game launch and exit."""
import contextlib
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import re
import secrets
import time

from association import associated_identity, valid_receipt
from campaign import BLACK_RIVER, scoped_record
from join_world import install as stage_world, slot_files
from manager import (ServiceError, game_closed, replace, request, settings, validated,
                     verify_game, write_config)
from parked_truck import body_frames, candidates, orientation_at, translate


def json_bytes(value):
    return json.dumps(value, separators=(",", ":"), allow_nan=False).encode()


@contextlib.contextmanager
def manager_lock(home):
    import msvcrt
    with (home / "world-manager.lock").open("a+b") as stream:
        stream.seek(0)
        try:
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise ValueError("A world connection manager is already open for this Windows user.") from exc
        try:
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


def choose_world(worlds, desired, default):
    for index, entry in enumerate(worlds, 1):
        print(f"{index}. {entry['world']}  {entry['level']}  revision {entry['revision']}")
    if not worlds:
        raise ValueError("This enrollment has no available worlds.")
    names = [entry["world"] for entry in worlds]
    if desired is None:
        default = default if default in names else names[0]
        desired = input(f"Select a world by number or name [{default}]: ").strip() or default
        if desired.isdecimal() and desired not in names and 1 <= int(desired) <= len(names):
            desired = names[int(desired)-1]
    if desired not in names:
        raise ValueError("World is absent from the authenticated server list.")
    return desired


def steam_save_folder(steam, active_user, *, allow_empty=False):
    userdata = steam / "userdata"
    if active_user:
        path = userdata / str(active_user) / "1465360" / "remote"
        if not allow_empty and not any(path.glob("CompleteSave*.cfg")):
            raise ValueError("The signed-in Steam account has no local SnowRunner campaign to copy. "
                             "Save a campaign in SnowRunner, then close the game and retry.")
        return path
    roots = [p for p in userdata.glob("*/1465360/remote") if any(p.glob("CompleteSave*.cfg"))]
    if len(roots) != 1:
        raise ValueError("Sign in to the intended Steam account or use connect --remote <1465360/remote>.")
    return roots[0]


def remote_folder(supplied, *, require_active=False, allow_empty=False):
    if supplied is None:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            steam = Path(winreg.QueryValueEx(key, "SteamPath")[0])
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam\ActiveProcess") as key:
                active_user, kind = winreg.QueryValueEx(key, "ActiveUser")
                if kind != winreg.REG_DWORD:
                    raise ValueError("Unexpected Steam account registry value.")
        except FileNotFoundError:
            active_user = None
        if require_active and not active_user:
            raise ValueError("Sign in to the intended Steam account before backing up slot 4.")
        supplied = steam_save_folder(steam, active_user, allow_empty=allow_empty)
    path = supplied.resolve(strict=not allow_empty)
    if path.name.lower() != "remote" or path.parent.name != "1465360":
        raise ValueError("Expected the Steam account's 1465360/remote directory.")
    return path


def vacant(remote, slot):
    return not slot_files(remote, slot)


def saved_target(raw, identity, level):
    frames = candidates(raw)[identity]
    anchor = body_frames(frames)[0]
    return {"map": level, "identity": identity, "anchor": anchor, "position": list(frames[anchor]),
            "orientation": orientation_at(raw, identity, anchor)}


def same_pose(a, b):
    return (isinstance(a, dict) and isinstance(b, dict) and
            all(a.get(k) == b.get(k) for k in ("identity", "map", "anchor")) and
            math.dist(a["position"], b["position"]) < 0.001 and
            math.dist(a["orientation"], b["orientation"]) < 0.001)


def restore_closed_checkpoint(home, map_file, raw, local, target):
    if any(target[k] != local[k] for k in ("identity", "map", "anchor")):
        raise ValueError("Server pose refers to another truck or anchor.")
    updated, _ = translate(raw, local["identity"], local["anchor"], target["position"], target["orientation"])
    backup = home / "backups" / (map_file.name + "-" + hashlib.sha256(raw).hexdigest() + ".bak")
    backup.parent.mkdir(parents=True, exist_ok=True)
    if not backup.exists():
        with backup.open("xb") as f:
            f.write(raw)
    game_closed()
    if backup.read_bytes() != raw or map_file.read_bytes() != raw:
        raise ValueError("Local map changed during restore.")
    replace(map_file, updated)
    if not same_pose(saved_target(map_file.read_bytes(), target["identity"], target["map"]), target):
        raise ValueError("Independent restored pose check failed; original file is retained in backups.")


class Connection:
    def __init__(self, home, cfg, args, checkpoint):
        self.home, self.cfg, self.args = home, cfg, args
        self.level = checkpoint["level"]
        subject = b"snowrunner-public-player-id-v1\0" + cfg["player"].encode("ascii")
        self.owner_id = hmac.digest(bytes.fromhex(cfg["key"]), subject, "sha256")[:16].hex()
        scope = [cfg["player"], cfg["world"], hashlib.sha256((home/"host.pem").read_bytes()).hexdigest()]
        self.ledger = home / "worlds" / (hashlib.sha256(json_bytes(scope)).hexdigest() + ".json")
        self.state = json.loads(self.ledger.read_text()) if self.ledger.is_file() else {}
        self.cached = None
        self.last_file_hash = None
        self.proof = None
        self.active = None
        self.last_generation = None
        self.started_ns = time.time_ns()
        self.cfg["observation_id"] = secrets.token_hex(16)
        self.cfg.pop("vehicle", None)
        if self.state:
            if self.state.get("owner_id", self.owner_id) != self.owner_id:
                raise ValueError("This disposable campaign belongs to a different player enrollment.")
            if any(self.state.get(k) != cfg[k] for k in ("world", "player")) or self.state.get("server_cert") != scope[-1]:
                raise ValueError("Disposable slot ledger belongs to another world, player or server.")
            self.remote = remote_folder(Path(self.state["remote"]))
            self.slot = self.state["slot"]
            if (args.remote and self.remote != remote_folder(args.remote)) or (args.slot and args.slot != self.slot):
                raise ValueError("This world already has a different registered disposable slot.")
        else:
            registered = home / "disposable.json"
            previous = json.loads(registered.read_text()) if registered.is_file() else {}
            if (previous.get("player") == cfg["player"] and previous.get("world") == cfg["world"]
                    and previous.get("server_cert") == scope[-1]):
                self.remote = remote_folder(Path(previous["remote"]))
                self.slot = previous["slot"]
                if (args.remote and self.remote != remote_folder(args.remote)) or (args.slot and args.slot != self.slot):
                    raise ValueError("This world already has a different staged slot.")
            else:
                self.remote = remote_folder(args.remote)
                if args.reserve_existing:
                    if not args.remote or not args.slot:
                        raise ValueError("Explicitly select --remote and --slot to dedicate a test campaign.")
                    self.slot = args.slot
                    source = self.remote / f"CompleteSave{self.slot-1}.cfg"
                    raw = source.read_bytes()
                    if hashlib.sha256(raw).hexdigest() != args.reserve_existing:
                        raise ValueError("Selected campaign changed or its approval hash does not match.")
                    value = json.loads(raw.rstrip(b"\0"))[source.stem]["SslValue"]
                    if value["lastLoadedLevel"] != self.level:
                        raise ValueError("Existing test campaign is on another map.")
                else:
                    reserved = set()
                    for ledger in self.ledger.parent.glob("*.json"):
                        other = json.loads(ledger.read_bytes())
                        if Path(other["remote"]).resolve() == self.remote:
                            reserved.add(other["slot"])
                    allowed = (args.slot,) if args.slot else (2,3,4)
                    self.slot = next((s for s in allowed if s not in reserved and vacant(self.remote, s)), None)
                    if not self.slot:
                        raise ValueError("No empty slot available. Existing personal campaigns were preserved.")
                    stage_world(self.remote, json_bytes({k:checkpoint[k] for k in ("world","revision","level","hour")}), self.slot)
            self.state = scoped_record(cfg, home, self.remote, self.slot)
            self.state["owner_id"] = self.owner_id
            for older in self.ledger.parent.glob("*.json"):
                other = json.loads(older.read_text())
                if Path(other["remote"]).resolve() == self.remote and other.get("slot") == self.slot:
                    raise ValueError("This slot is already registered to another world or player.")
            self.save()
        if self.slot not in (2,3,4) or self.state["server_cert"] != scope[-1]:
            raise ValueError("Invalid disposable slot registration.")
        self.campaign = self.remote / f"CompleteSave{self.slot-1}.cfg"
        self.map_file = self.remote / f"{self.slot-1}_sts_{self.level}.cfg"
        digest = self.verify_campaign()
        if self.state.get("campaign_hash", digest) != digest and args.reserve_existing != digest:
            raise ValueError("The dedicated campaign changed outside a witnessed session. No restore was performed. "
                             "To rededicate this same test slot, inspect it and supply --reserve-existing with its current SHA256.")
        if self.state.get("campaign_hash", digest) != digest:
            self.archive_binding()
        self.state["campaign_hash"] = digest
        self.save()
        # Let the existing manual operations work only on the currently selected world.
        replace(home / "disposable.json", json_bytes(scoped_record(cfg, home, self.remote, self.slot)))

    def save(self):
        replace(self.ledger, json_bytes(self.state))

    def verify_campaign(self):
        raw = self.campaign.read_bytes()
        entry = json.loads(raw.rstrip(b"\0"))[self.campaign.stem]["SslValue"]
        if entry.get("lastLoadedLevel") != self.level:
            raise ValueError("The dedicated slot no longer matches this world/map. Its contents were preserved.")
        return hashlib.sha256(raw).hexdigest()

    def api(self, route, body=None):
        return request(self.home, self.cfg, route, None if body is None else json_bytes(body).decode("ascii"))

    def stable_bytes(self):
        if self.level != BLACK_RIVER or not self.map_file.is_file():
            return None
        before = self.map_file.stat()
        raw = self.map_file.read_bytes()
        time.sleep(.12)
        after = self.map_file.stat()
        if (before.st_mtime_ns, before.st_size) != (after.st_mtime_ns, after.st_size) or self.map_file.read_bytes() != raw:
            return None
        self.snapshot_ns = after.st_mtime_ns
        return raw

    def archive_binding(self):
        if self.state.get("identity") or self.state.get("pending"):
            raw = json_bytes(self.state)
            backup = self.home / "backups" / ("binding-" + hashlib.sha256(raw).hexdigest() + ".json")
            replace(backup, raw)
        for key in ("identity", "vehicle", "anchor", "last_capture", "pending", "revision", "association_version"):
            self.state.pop(key, None)
        self.save()

    def detach(self):
        if self.cfg.get("vehicle"):
            self.api("vehicles/unbind", {})
            self.cfg.pop("vehicle")
            self.cfg.pop("verified_pid", None)
            self.cfg.pop("verified_binding", None)
            write_config(self.home, self.cfg)
        self.active = self.cached = self.last_file_hash = None

    def register(self, raw, identity):
        if identity not in candidates(raw):
            raise ValueError("The registered truck is absent from this save.")
        target = saved_target(raw, identity, self.level)
        reply = self.api("vehicles/register", {k:target[k] for k in ("identity","map","anchor")})
        vehicle = reply["vehicle"]
        if not re.fullmatch(r"[0-9a-f]{32}", vehicle) or self.state.get("vehicle", vehicle) != vehicle:
            raise ValueError("The server vehicle does not match its existing local registration.")
        self.cfg["vehicle"] = vehicle
        self.state.update(owner_id=self.owner_id, identity=identity, vehicle=vehicle, anchor=target["anchor"])
        self.save()
        write_config(self.home, self.cfg)
        self.cached = self.api("vehicles/checkpoint")
        return target

    def renew(self, previous_boot):
        listing = request(self.home, self.cfg, "worlds", scoped=False)
        if listing.get("boot_id") == previous_boot:
            raise ValueError("This session was replaced or ended. Close the game and explicitly reconnect.")
        if not re.fullmatch(r"[0-9a-f]{32}", listing.get("boot_id","")):
            raise ValueError("Server restart could not be authenticated.")
        session = request(self.home, self.cfg, "world-session",
                          json.dumps({"world":self.cfg["world"], "after_restart":previous_boot}), scoped=False)
        if (session.get("world") != self.cfg["world"] or session.get("level") != self.level
                or session["boot_id"] != listing["boot_id"] or not re.fullmatch(r"[0-9a-f]{32}", session["session"])
                or not re.fullmatch(r"[0-9a-f]{64}", session["udp_key"])):
            raise ValueError("Restarted server has a different map or invalid session.")
        self.cfg.update(session=session["session"], udp_key=session["udp_key"])
        if self.active and self.state.get("vehicle"):
            registered = self.api("vehicles/register", {"identity":self.state["identity"], "map":self.level,
                                                        "anchor":self.state["anchor"]})
            if registered["vehicle"] != self.state["vehicle"]:
                raise ValueError("Restarted server has a different vehicle registration.")
            if (self.cached and registered["revision"] != self.cached["revision"] and
                    not same_pose(registered["checkpoint"], self.state.get("pending",{}).get("target"))):
                raise ValueError("Server checkpoint advanced independently. Local and server copies were preserved.")
            self.cached = registered
        write_config(self.home, self.cfg)
        print("Reauthenticated after server restart.", flush=True)
        return session["boot_id"]

    def publish(self, target):
        action = self.state.get("pending")
        remote = self.cached
        if not action:
            action = {"expected_revision": remote["revision"], "target": target}
            self.state["pending"] = action
            self.save()
        if not same_pose(remote.get("checkpoint"), action["target"]):
            if remote["revision"] != action["expected_revision"]:
                raise ValueError("A newer conflicting vehicle checkpoint exists. Both copies were preserved.")
            remote = self.api("vehicles/checkpoint", action)
        if not same_pose(remote.get("checkpoint"), action["target"]):
            raise ValueError("Server checkpoint readback differs from the proposed pose.")
        self.cached = remote
        self.state["revision"] = remote["revision"]
        self.state.pop("pending", None)
        self.save()

    def enter(self):
        if self.state.get("association_version") != 1:
            self.archive_binding()
            return
        if (self.state.get("awaiting_rebind") or
                (self.args.truck and self.args.truck != self.state.get("identity"))):
            return
        raw = self.stable_bytes()
        if raw is None:
            raise ValueError("The registered map or vehicle save is unavailable for safe restore.")
        local = self.register(raw, self.state["identity"])
        if self.state.get("pending"):
            self.publish(self.state["pending"]["target"])
        server = self.cached
        target = server.get("checkpoint")
        if target and not same_pose(local, target):
            if (self.state.get("last_capture") and server["revision"] != self.state.get("revision")
                    and not same_pose(local, self.state["last_capture"])):
                raise ValueError("The saved truck and server checkpoint both changed. Both copies were preserved.")
            restore_closed_checkpoint(self.home, self.map_file, raw, local, target)
            print(f"Restored verified vehicle checkpoint at revision {server['revision']}.")
        self.state.update(last_capture=self.cached["checkpoint"], revision=self.cached["revision"], running=False)
        self.detach()
        self.save()

    def capture(self):
        try:
            campaign_hash = self.verify_campaign()
        except (OSError, KeyError, ValueError):
            self.proof = None
            self.detach()
            raise
        raw = self.stable_bytes()
        if raw is None:
            self.proof = None
            self.detach()
            return
        try:
            receipt = json.loads((self.home/"native-state.json").read_bytes())
        except (FileNotFoundError, ValueError):
            receipt = None
        if not valid_receipt(receipt, self.cfg, self.level, self.started_ns//1000000, time.time_ns()//1000000):
            self.proof = None
            self.detach()
            return
        generation = (receipt["game_pid"], receipt["binding"])
        if self.last_generation and self.last_generation != generation:
            self.state["awaiting_rebind"] = True
            self.save()
            self.proof = None
            self.detach()
        self.last_generation = generation
        if (self.snapshot_ns <= self.started_ns or
                abs(receipt["captured_at_ms"] - self.snapshot_ns//1000000) > 10000):
            return
        identity = associated_identity(raw, receipt)
        if not identity or (self.args.truck and self.args.truck != identity):
            self.proof = None
            self.detach()
            return
        key = (*generation, identity)
        stamp = receipt["captured_at_ms"]
        digest = hashlib.sha256(raw).digest()
        campaign_changed = self.state.get("campaign_hash") != campaign_hash
        if self.active != key or campaign_changed:
            self.detach()
            proof_key = (key, digest, campaign_hash)
            if not self.proof or self.proof[0] != proof_key or stamp - self.proof[1] > 10000:
                self.proof = (proof_key, stamp)
                return
            if stamp - self.proof[1] < 500:
                return
            if self.state.get("identity") != identity:
                self.archive_binding()
            self.cfg.update(verified_pid=str(generation[0]), verified_binding=str(generation[1]))
            self.register(raw, identity)
            self.state.pop("awaiting_rebind", None)
            self.state["association_version"] = 1
            self.save()
            self.active = key
            print(f"Verified parked CK1500 {identity} from this slot's save and live chassis.", flush=True)
        if digest == self.last_file_hash and not self.state.get("pending") and self.cached.get("checkpoint"):
            return
        target = saved_target(raw, identity, self.level)
        if self.state.get("pending"):
            # Read again after a lost reply; the previous CAS may already have committed.
            self.cached = self.api("vehicles/checkpoint")
            self.publish(self.state["pending"]["target"])
        if not same_pose(target, self.cached.get("checkpoint")):
            prior = self.state.get("revision")
            if prior is not None and self.cached["revision"] != prior:
                raise ValueError("The vehicle checkpoint advanced independently. Both copies were preserved.")
            self.publish(target)
        self.state.update(last_capture=target, revision=self.cached["revision"], campaign_hash=campaign_hash)
        self.save()
        self.last_file_hash = digest


def running():
    try:
        game_closed()
    except ValueError:
        return True
    return False


def connect(args, home):
    cfg = validated(settings(home))
    if args.host:
        cfg = validated(dict(cfg, host=args.host))
    worlds = request(home, cfg, "worlds", scoped=False)["worlds"]
    if args.action == "worlds":
        for item in worlds:
            print(f"{item['world']}  {item['level']}  revision {item['revision']}")
        return
    desired = choose_world(worlds, args.world, cfg["world"])
    with manager_lock(home):
        game_closed()
        installation = json.loads((home/"install.json").read_text())
        verify_game(Path(installation["game"]))
        cfg["world"] = desired
        session = request(home, cfg, "world-session", json.dumps({"world": desired}), scoped=False)
        if (session.get("world") != desired or not re.fullmatch(r"[0-9a-f]{32}", session.get("session",""))
                or not re.fullmatch(r"[0-9a-f]{64}", session.get("udp_key",""))):
            raise ValueError("Server returned an invalid world session.")
        cfg.update(session=session["session"], udp_key=session["udp_key"], require_session="1")
        try:
            if not re.fullmatch(r"(?:mod_)?level_[a-z0-9_]{1,64}", session["level"]):
                raise ValueError("Unsupported server map identifier.")
            conn = Connection(home, cfg, args, session)
            conn.enter()
            write_config(home, cfg)
            print(f"Connected to {desired}, {conn.level}, revision {session['revision']}. "
                  f"In SnowRunner choose Load Game, slot {conn.slot}.", flush=True)
            if args.prepare_only:
                return
            conn.started_ns = time.time_ns()
            conn.state["running"] = True
            conn.save()
            os.startfile("steam://rungameid/1465360")
            deadline = time.monotonic()+120
            while not running():
                if time.monotonic() > deadline:
                    raise ValueError("Steam did not launch SnowRunner in two minutes.")
                time.sleep(1)
            print("Leave this window open. Park the pickup in the designated slot and wait for an autosave to verify its identity.", flush=True)
            prior_error = None
            next_probe = 0
            boot = session["boot_id"]
            while running():
                try:
                    if time.monotonic() >= next_probe:
                        conn.api("peers")
                        next_probe = time.monotonic() + 10
                    conn.capture()
                    prior_error = None
                except (OSError, ValueError, KeyError) as exc:
                    if isinstance(exc, ServiceError):
                        if exc.status == 401:
                            boot = conn.renew(boot)
                            continue
                        if exc.status in (403,409):
                            raise
                    msg = str(exc)
                    if msg != prior_error:
                        print("Checkpoint capture waiting:", msg, flush=True)
                    prior_error = msg
                time.sleep(3)
            conn.capture()
            conn.state["running"] = False
            conn.save()
            print("SnowRunner exited. Final saved checkpoint checked.")
        finally:
            try:
                request(home, cfg, "world-session/leave", "{}")
            except (ValueError, OSError):
                print("Server session close was unavailable. Local session credentials were cleared.")
            finally:
                write_config(home, dict(validated(cfg), require_session="1"))
