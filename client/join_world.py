"""Download a server checkpoint and stage it in an unused SnowRunner save slot."""
import argparse
import configparser
import hashlib
import hmac
import json
import os
from pathlib import Path
import subprocess
import tempfile
import uuid


def slot_files(remote, slot):
    if slot not in (2, 3, 4):
        raise ValueError("Choose slot 2, 3 or 4.")
    index = slot - 1
    campaign = remote / f"CompleteSave{index}.cfg"
    return ([campaign] if os.path.lexists(campaign) else []) + sorted(remote.glob(f"{index}_*"))


def install(remote, payload, slot):
    index = slot - 1
    name = f"CompleteSave{index}" if index else "CompleteSave"
    prefix = f"{index}_" if index else ""
    if slot_files(remote, slot):
        raise ValueError("The selected destination must be a completely unused slot (2, 3 or 4)")
    sources = sorted(remote.glob("CompleteSave*.cfg"))
    if not sources:
        raise ValueError("No local player campaign found")
    source = sources[0]
    raw = source.read_bytes()
    doc = json.loads(raw.rstrip(b"\0"))
    entry = doc.pop(source.stem)
    save = entry["SslValue"]
    manifest = json.loads(payload)
    if (set(manifest) != {"world", "revision", "level", "hour"} or
            manifest["level"] not in ("level_us_01_01", "level_us_02_01") or
            type(manifest["hour"]) is not int or not 0 <= manifest["hour"] < 24):
        raise ValueError("Unsupported world manifest")
    level = manifest["level"]
    save["lastLoadedLevel"] = level
    save["gameTime"] = float(manifest["hour"])
    save["saveId"] = slot
    if level not in save["garagesData"]:
        slots = [f"garage_interior_slot_{n}" for n in range(1, 7)]
        save["garagesData"][level] = {"selectedSlot": slots[0], "slotsDatas":
            {k: {"garageSlotZoneId": k, "truckDesc": None} for k in slots}}
    doc[name] = entry
    data = json.dumps(doc, separators=(",", ":"), allow_nan=False).encode() + raw[len(raw.rstrip(b"\0")):]
    # Level state stays local. A visited map may have both fog and entity data.
    source_index = source.stem.removeprefix("CompleteSave")
    src_prefix = source_index + "_" if source_index else ""
    files = []
    for kind in ("fog", "sts"):
        basename = f"{kind}_{level}.cfg"
        asset = remote / (src_prefix + basename)
        if asset.is_file():
            files.append((prefix + basename, asset.read_bytes()))
    files.append((name + ".cfg", data))
    created = []
    with tempfile.TemporaryDirectory(dir=remote.parent) as tmp:
        try:
            # Publish the world first and campaign last. A hard link fails if
            # another installer or Steam has already created the destination.
            for filename, content in files:
                staged = Path(tmp) / filename
                staged.write_bytes(content)
                dest = remote / filename
                os.link(staged, dest)
                created.append((staged, dest))
        except Exception:
            for staged, dest in reversed(created):
                if dest.exists() and dest.samefile(staged):
                    dest.unlink()
            raise
    return manifest


def apply_clock(remote, payload, slot, expected_hash, backup_dir):
    if slot not in (2, 3, 4):
        raise ValueError("Select the dedicated test campaign")
    name = f"CompleteSave{slot - 1}"
    path = remote / (name + ".cfg")
    original = path.read_bytes()
    if hashlib.sha256(original).hexdigest() != expected_hash:
        raise ValueError("Campaign changed since selection")
    state = json.loads(payload)
    hour = state["hour"]
    doc = json.loads(original.rstrip(b"\0"))
    save = doc[name]["SslValue"]
    if type(hour) is not int or not 0 <= hour < 24 or state["level"] != save["lastLoadedLevel"]:
        raise ValueError("Expected a valid server hour and a matching loaded map")
    save["gameTime"] = float(hour)
    write_campaign(path, original, doc, backup_dir)
    return state


def apply_discovery(remote, payload, slot, expected_hash, backup_dir):
    if slot not in (2, 3, 4):
        raise ValueError("Select a dedicated test campaign")
    path = remote / f"CompleteSave{slot - 1}.cfg"
    original = path.read_bytes()
    if hashlib.sha256(original).hexdigest() != expected_hash:
        raise ValueError("Campaign changed since selection")
    record = json.loads(payload)
    doc = json.loads(original.rstrip(b"\0"))
    save = doc[path.stem]["SslValue"]
    level = record["level"]
    if level != "level_us_01_01" or level != save["lastLoadedLevel"]:
        raise ValueError("Expected an active Black River campaign")
    flags = save["watchPointsData"]["data"][level]
    changed = []
    for tower in record["towers"]:
        if tower not in flags or type(flags[tower]) is not bool:
            raise ValueError("Unknown tower in campaign")
        if not flags[tower]:
            flags[tower] = True
            changed.append(tower)
    if changed:
        write_campaign(path, original, doc, backup_dir)
    return record["revision"], changed


def write_campaign(path, original, doc, backup_dir):
    backup_dir.mkdir(exist_ok=True, parents=True)
    with (backup_dir / (path.stem + "-" + uuid.uuid4().hex + ".bak")).open("xb") as f:
        f.write(original)
    encoded = json.dumps(doc, separators=(",", ":"), allow_nan=False).encode()
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        f.write(encoded + original[len(original.rstrip(b"\0")):])
    try:
        if path.read_bytes() != original:
            raise ValueError("Campaign changed during preparation")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def checkpoint_credentials(kit):
    import ipaddress
    import re
    cfg = configparser.ConfigParser()
    cfg.read(kit / "SnowLoader/world.ini", encoding="ascii")
    conf = cfg["world"]
    host = ipaddress.IPv4Address(conf["host"])
    player = conf["player"]
    if not re.fullmatch(r"[a-z0-9_-]{1,32}", player):
        raise ValueError("Invalid player setting")
    bearer = hmac.digest(bytes.fromhex(conf["key"]), b"checkpoint-v1", hashlib.sha256).hex()
    return host, player, bearer


def fetch_checkpoint(kit, endpoint="checkpoint", tower=None):
    host, player, bearer = checkpoint_credentials(kit)
    headers = f"Authorization: Bearer {bearer}\nX-Player: {player}\n".encode("ascii")
    curl = Path(os.environ["SystemRoot"]) / "System32" / "curl.exe"
    return subprocess.run(
        [str(curl), "--disable", "--fail", "--silent", "--show-error",
         "--noproxy", "*", "--max-time", "10", "--max-filesize", "4096",
         "--cacert", str(kit / "host.pem"), "--header", "@-",
         *(["--data-raw", tower] if tower is not None else []),
         f"https://{host}:37623/{endpoint}"],
        input=headers, stdout=subprocess.PIPE, check=True,
    ).stdout


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--kit", type=Path, default=Path.cwd())
    p.add_argument("--remote", type=Path, help="Steam userdata account's 1465360/remote folder")
    p.add_argument("--slot", type=int, choices=(2, 3, 4), default=4)
    p.add_argument("--clock-test-sha256", help="Apply only the world hour to this exact disposable campaign")
    p.add_argument("--report-discovery", action="store_true", help="Report newly activated Black River towers from the reserved test slot")
    p.add_argument("--discovery-test-sha256", help="Merge server tower flags into this exact disposable campaign")
    a = p.parse_args()
    if a.report_discovery:
        remote = Path((a.kit / "reserved-slot-three.txt").read_text(encoding="utf-8-sig").strip())
        name = "CompleteSave2"
        def active(path):
            value = json.loads(path.read_bytes().rstrip(b"\0"))[name]["SslValue"]
            if value["lastLoadedLevel"] != "level_us_01_01":
                raise ValueError("Expected the Black River test campaign")
            flags = value["watchPointsData"]["data"]["level_us_01_01"]
            return {k for k in (f"US_01_01_W{i}" for i in (1,3,4,5,6,7,8,9)) if flags.get(k) is True}
        backups = sorted((a.kit / "local-backups").glob(name + "-*.bak"), key=lambda path: path.stat().st_mtime_ns)
        if not backups:
            p.error("Expected the pre-clock backup from this test")
        changed = active(remote / (name + ".cfg")) - active(backups[0])
        if not changed:
            p.error("No new saved watchtower discovery yet")
        for tower in sorted(changed):
            result = json.loads(fetch_checkpoint(a.kit, "discovery", tower))
            print(f"Server recorded {tower} at revision {result['revision']}.")
        return
    processes = subprocess.check_output(["tasklist", "/FI", "IMAGENAME eq SnowRunner.exe", "/FO", "CSV", "/NH"])
    if b"snowrunner.exe" in processes.lower():
        p.error("Close SnowRunner before staging a new campaign")
    if a.remote is None:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as reg:
            steam = Path(winreg.QueryValueEx(reg, "SteamPath")[0])
        roots = [d for d in (steam / "userdata").glob("*/1465360/remote") if any(d.glob("CompleteSave*.cfg"))]
        if len(roots) != 1:
            p.error("Select the player save directory explicitly with --remote")
        a.remote = roots[0]
    if a.discovery_test_sha256:
        rev, changed = apply_discovery(a.remote, fetch_checkpoint(a.kit, "discovery"), a.slot,
                                       a.discovery_test_sha256, a.kit / "local-backups")
        print(f"Server revision {rev}. Updated towers: {changed}")
        return
    data = fetch_checkpoint(a.kit)
    if a.clock_test_sha256:
        result = apply_clock(a.remote, data, a.slot, a.clock_test_sha256, a.kit / "local-backups")
        print(f"Test slot {a.slot} prepared with server hour {result['hour']} at revision {result['revision']}.")
        return
    result = install(a.remote, data, a.slot)
    print(f"World {result['world']}, revision {result['revision']}, staged in Load Game slot {a.slot}.")


if __name__ == "__main__":
    main()
