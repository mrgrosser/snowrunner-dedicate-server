"""Manage an enrolled player's detached campaign and its temporary Steam slot."""
import hashlib
import hmac
import json
from pathlib import Path
import re

from auto_lifecycle import catalog, exclude_game
from managed_slot import edit_working, import_slot, launch_slot, mount, restore, scan, status
from managed_steam_guard import require_launch_option
from manager import (VERSION, configure, digest, enable_steam_start, replace, request,
                     settings, shared_invitation, validated, verify_game)
import world_connection
from world_connection import manager_lock


def enrollment(home, kit, workspace=None):
    if kit:
        identity = validated(json.loads((kit / "enrollment.json").read_text(encoding="utf-8-sig")))
        certificate = kit / "host.pem"
    else:
        identity = validated(settings(home))
        certificate = home / "host.pem"
    fields = [identity[k] for k in ("host", "https_port", "port", "world", "player")]
    fields.append(digest(certificate))
    if workspace is not None:
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,31}", workspace):
            raise ValueError("Use a 1–32 character workspace name containing letters, digits, hyphens or underscores.")
        fields.append(workspace)
    key = hashlib.sha256(json.dumps(fields).encode()).hexdigest()
    root = home / "canonical" / key
    runtime = root / "runtime"
    if (not (runtime / "connection.ini").is_file() or not (runtime / "host.pem").is_file()
            or validated(settings(runtime)) != identity or digest(runtime / "host.pem") != digest(certificate)):
        configure(runtime, identity, certificate)
    return root, identity


def active(home):
    path = home / "canonical-active.json"
    if not path.exists():
        return None
    data = json.loads(path.read_bytes())
    required = {"scope", "remote", "slot"}
    if (not isinstance(data, dict) or set(data) not in (required, required | {"ticket"})
            or not re.fullmatch("[a-f0-9]{64}", data["scope"])
            or ("ticket" in data and not re.fullmatch("[a-f0-9]{32}", data["ticket"]))
            or type(data["slot"]) != int or not 1 <= data["slot"] <= 4):
        raise ValueError("Invalid managed campaign recovery record")
    return data


def launch_scope(home):
    """Return the native runtime scope only for a fully mounted, matching account lease."""
    record = active(home)
    remote = world_connection.remote_folder(None, require_active=True, allow_empty=True)
    slot = launch_slot(remote, ticket=record["ticket"]) if record and record.get("ticket") else launch_slot(remote)
    if record is None and slot is None:
        return None
    if (not record or not record.get("ticket") or slot != record["slot"] or remote != Path(record["remote"])
            or status(home / "canonical" / record["scope"], remote, slot) != "mounted"):
        raise ValueError("Managed slot needs recovery. Exit Steam and run canonical restore for the selected slot.")
    return record["scope"]


def run(args, home):
    from canonical_sync import inspect_source, sync

    home.mkdir(parents=True, exist_ok=True)
    with manager_lock(home):
        op, slot = args.operation, args.slot
        if op == "mount" and (home / "ordinary-play").exists():
            raise ValueError("Select play-mode managed before mounting a campaign.")
        if (op == "attest") != bool(getattr(args, "manifest", None)):
            raise ValueError("Use attest with --manifest and the retained hashes from the accepted gameplay capture.")
        pending = active(home)
        if op == "restore":
            if not pending or pending["slot"] != slot:
                raise ValueError("Select the slot named in the active managed campaign record")
            root = home / "canonical" / pending["scope"]
            remote = world_connection.remote_folder(Path(pending["remote"]))
            # Recovery stays available with Steam offline or an expired enrollment.
            account = restore(root, remote, slot, args.confirm)
            (home / "canonical-active.json").unlink()
            print(f"Restored and verified personal slot {slot}. Gameplay files are in the detached copy.")
            if account["status"] == "changed":
                affected = sorted(set(account["changed"] + account["added"] + account["removed"]))
                print("Steam account files changed during this mount: " + ", ".join(affected))
                print("Private recovery copies are available. Compare these with Steam Cloud before enabling sync.")
            elif account["status"] == "baseline_unavailable":
                print("Account-wide baseline unavailable for this lease. Check Steam Cloud before enabling sync.")
            else:
                print("The four monitored account-wide files matched this lease's starting state.")
            return
        if op == "slots":
            remote = world_connection.remote_folder(args.remote)
            for row in scan(remote):
                print(f"Slot {row['slot']}  {row['state']}  {row['level'] or row['reason'] or ''}")
            return
        if not slot:
            raise ValueError("Select a source with --slot 1, 2, 3 or 4.")
        root, cfg = enrollment(home, args.kit, args.workspace)
        location = root / "source-folder.json"
        if args.remote:
            remote = world_connection.remote_folder(args.remote)
        elif location.is_file():
            remote = world_connection.remote_folder(Path(json.loads(location.read_bytes())))
        else:
            remote = world_connection.remote_folder(None, require_active=True)
        if op == "status":
            print(f"Slot {slot}  {status(root, remote, slot)}")
            return
        record = dict(scope=root.name, slot=slot, remote=str(remote))
        if pending and (any(pending[k] != v for k, v in record.items()) or op != "mount"):
            raise ValueError(f"Restore managed slot {pending['slot']} before continuing.")
        if op == "copy":
            game = verify_game(Path(json.loads((home / "install.json").read_bytes())["game"]))
            with exclude_game(game / "SnowRunner.exe"):
                import_slot(root, remote, slot)
            with edit_working(root, remote, slot) as working:
                result = inspect_source(working, slot)
            replace(location, json.dumps(str(remote)).encode())
            print(f"Verified the slot {slot} backup. Campaign source SHA256 {result['source_sha256']}")
            return
        runtime = root / "runtime"
        if op == "mount" and args.confirm != f"MOUNT {slot}":
            raise ValueError(f"Temporarily replacing this slot requires --confirm \"MOUNT {slot}\".")
        if op == "mount":
            install = json.loads((home / "install.json").read_bytes())
            if install["version"] != VERSION:
                raise ValueError("Install this version of the client before mounting a personal campaign.")
            require_launch_option(remote, Path(install["game"]))
        if op == "mount" and pending:
            if not pending.get("ticket"):
                raise ValueError("Restore the earlier working copy before mounting with this version.")
            mount(root, remote, slot, args.confirm, ticket=pending["ticket"])
            print(f"Managed slot {slot} mounted. Keep Steam Cloud disabled.")
            return
        if op in ("import", "seed") and args.kit:
            catalog(runtime, cfg, shared_invitation(args.kit))

        def exchange(endpoint, payload):
            response = request(runtime, cfg, endpoint, json.dumps(payload), scoped=False)
            if response.get("world") != cfg["world"]:
                raise ValueError("The service replied for another world")
            return response

        with edit_working(root, remote, slot) as working:
            owner = hmac.digest(bytes.fromhex(cfg["key"]), b"canonical-working-copy-owner-v1", "sha256").hex()
            proof = {"trusted_manifest": args.manifest} if op == "attest" else {}
            state = sync(working, working.parent / "canonical-sync.json", slot, op,
                         cfg["world"], exchange, enrollment=owner, **proof)
            if op == "mount" and inspect_source(working, slot)["level"] != "level_us_01_01":
                raise ValueError("Gameplay mounting requires a verified Black River working campaign.")
        if op == "mount":
            enable_steam_start(runtime, cfg)
            record["ticket"] = state["mount_ticket"]
            replace(home / "canonical-active.json", json.dumps(record).encode())
            try:
                mount(root, remote, slot, args.confirm, ticket=record["ticket"])
            except (OSError, ValueError):
                # A failed offline/Cloud check precedes the durable disk lease.
                # Keep the routing record when any file exchange may have begun.
                if status(root, remote, slot) == "detached":
                    (home / "canonical-active.json").unlink(missing_ok=True)
                raise
            print(f"Managed slot {slot} mounted. Keep Steam Cloud disabled. Use Steam Play and Load Game, slot {slot}.")
        else:
            print(f"World revision {state['revision']}, personal revision {state['profile_revision']}.")
