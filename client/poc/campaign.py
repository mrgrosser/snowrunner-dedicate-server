"""Explicit checkpoint operations restricted to this kit's staged disposable campaign."""
import hashlib
import json
from pathlib import Path
import re

from join_world import apply_clock, apply_discovery
from parked_truck import body_frames, candidates, orientation_at, translate

BLACK_RIVER = "level_us_01_01"


def scoped_record(settings, home, remote, slot):
    return {"remote": str(remote), "slot": slot, "world": settings["world"], "player": settings["player"],
            "server_cert": hashlib.sha256((home/"host.pem").read_bytes()).hexdigest()}


def operate(args, home, cfg, fetch, replace):
    registered = json.loads((home / "disposable.json").read_text())
    remote = Path(registered["remote"]).resolve(strict=True)
    slot = registered["slot"]
    if (remote.name.lower() != "remote" or remote.parent.name != "1465360" or slot not in (2, 3, 4)
            or registered != scoped_record(cfg, home, remote, slot)):
        raise ValueError("Player, world, certificate or disposable campaign registration has changed.")
    path = remote / f"CompleteSave{slot-1}.cfg"
    campaign = path.read_bytes()
    save = json.loads(campaign.rstrip(b"\0"))[path.stem]["SslValue"]
    if save.get("saveId") != slot:
        raise ValueError("The registered slot no longer contains the staged campaign.")
    level = save["lastLoadedLevel"]
    campaign_hash = hashlib.sha256(campaign).hexdigest()
    verb = args.operation
    backup = home / "backups"
    if verb == "inspect":
        print(f"Registered disposable slot {slot}, map {level}, campaign SHA256 {campaign_hash}.")
    else:
        checkpoint = fetch(home, "checkpoint")
        if level != checkpoint["level"]:
            raise ValueError("The server and disposable campaign are on different maps.")
    if verb in ("clock-apply", "discovery-apply"):
        if args.expected != campaign_hash:
            raise ValueError("Run campaign inspect, then pass its current campaign SHA256 with --expected.")
        if verb == "clock-apply":
            result = apply_clock(remote, json.dumps(checkpoint).encode(), slot, args.expected, backup)
            print(f"Applied server hour at revision {result['revision']}; pre-change campaign retained.")
        else:
            record = fetch(home, "discovery")
            revision, added = apply_discovery(remote, json.dumps(record).encode(), slot, args.expected, backup)
            print(f"Discovery revision {revision}; {len(added)} newly applied towers.")
        return
    if verb == "discovery-report":
        if level != BLACK_RIVER:
            raise ValueError("Discovery reporting currently supports Black River.")
        flags = save["watchPointsData"]["data"][level]
        server = fetch(home, "discovery")
        valid = {f"US_01_01_W{n}" for n in (1,3,4,5,6,7,8,9)}
        added = sorted({t for t in valid if flags.get(t) is True} - set(server["towers"]))
        for tower in added:
            fetch(home, "discovery", tower)
        print(f"Uploaded {len(added)} locally discovered towers.")
        return
    map_path = remote / f"{slot-1}_sts_level_us_01_01.cfg"
    if level != BLACK_RIVER or not map_path.exists():
        if verb == "inspect":
            print("No supported Black River truck map in this slot.")
            return
        raise ValueError("Park a supported CK1500 in the reserved Black River campaign and exit SnowRunner.")
    raw = map_path.read_bytes()
    map_hash = hashlib.sha256(raw).hexdigest()
    if verb == "inspect":
        print("Map SHA256", map_hash)
        print("Saved CK1500 identities:", ", ".join(sorted(candidates(raw))) or "none")
        return
    if not args.truck or not re.fullmatch(r"[a-f0-9]{16}", args.truck):
        raise ValueError("Pass the saved CK1500 identity from campaign inspect with --truck.")
    if verb == "pose-capture":
        frames = candidates(raw)[args.truck]
        anchor = body_frames(frames)[0]
        target = {"identity": args.truck, "map": level, "anchor": anchor, "position": frames[anchor],
                  "orientation": orientation_at(raw, args.truck, anchor)}
        result = fetch(home, "pose", json.dumps(target))
        print(f"Server reserved the saved CK1500 pose at revision {result['revision']}.")
        return
    if args.expected != map_hash:
        raise ValueError("Pass the current map SHA256 from campaign inspect with --expected.")
    target = fetch(home, "pose")["target"]
    if target["map"] != level or target["identity"] != args.truck:
        raise ValueError("Server reservation does not match the selected truck and map.")
    updated, count = translate(raw, args.truck, target["anchor"], target["position"], target["orientation"])
    backup.mkdir(exist_ok=True)
    original = backup / f"{map_path.name}-{map_hash}.bak"
    if not original.exists():
        with original.open("xb") as handle:
            handle.write(raw)
    if original.read_bytes() != raw or map_path.read_bytes() != raw:
        raise ValueError("Backup or source map changed during verification.")
    replace(map_path, updated)
    print(f"Restored reserved position and orientation across {count} saved body frames. Original map retained.")
