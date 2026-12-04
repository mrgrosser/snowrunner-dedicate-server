"""Install, configure and diagnose the SnowRunner Dedicated Server POC Windows client."""
import argparse
import configparser
from contextlib import nullcontext
import getpass
import hashlib
import hmac
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

from join_world import install as stage_world, slot_files

VERSION = "0.3.3"
BUILD = "26218478"
GAME_HASH = "d46623b23808d19a40f7ebeec15332d11f97317637ec4d4e072a501bc78a77c8"
FILES = ("dinput8.dll", "DedicatedLink.asi", "PickupWitness.exe")


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def replace(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        stream.write(data)
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def verify_game(game):
    game = game.resolve(strict=True)
    if digest(game / "SnowRunner.exe") != GAME_HASH:
        raise ValueError(f"Unsupported game executable. Supported Steam build is {BUILD}.")
    return game


def game_closed():
    import ctypes
    from ctypes import wintypes
    class Process(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
                    ("heap", ctypes.c_size_t), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                    ("parent", wintypes.DWORD), ("priority", wintypes.LONG), ("flags", wintypes.DWORD),
                    ("exe", ctypes.c_wchar * 260)]
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snapshot = api.CreateToolhelp32Snapshot(2, 0)
    if snapshot == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    handle = wintypes.HANDLE(snapshot)
    try:
        row = Process()
        row.size = ctypes.sizeof(row)
        if not api.Process32FirstW(handle, ctypes.byref(row)):
            raise ctypes.WinError(ctypes.get_last_error())
        while True:
            if row.exe.lower() == "snowrunner.exe":
                raise ValueError("Close SnowRunner before changing the installation or staging a campaign.")
            if not api.Process32NextW(handle, ctypes.byref(row)):
                if ctypes.get_last_error() != 18:
                    raise ctypes.WinError(ctypes.get_last_error())
                break
    finally:
        api.CloseHandle(handle)


def install(game, payload, home):
    """Only adopt a matching shared loader. All other ownership is recorded."""
    home.mkdir(parents=True, exist_ok=True)
    manifest = home / "install.json"
    old = json.loads(manifest.read_text()) if manifest.exists() else {}
    if old and Path(old["game"]) != game:
        raise ValueError("Uninstall the recorded installation before changing game directories.")
    checks = json.loads((payload / "files.json").read_text())
    if set(checks) != set(FILES):
        raise ValueError("Invalid package manifest.")
    record, previous = {}, {}
    sources = {name: payload / name for name in FILES}
    sources["PickupWitness.exe"] = payload.parent / "SnowRunnerClient.exe"
    for name in FILES:
        dest = game / name
        if digest(sources[name]) != checks[name]:
            raise ValueError(f"Damaged package file: {name}")
        current = digest(dest) if dest.exists() else None
        entry = old.get("files", {}).get(name, {})
        if current and current != checks[name] and (not entry.get("owned") or current != entry["hash"]):
            raise ValueError(f"Existing {name} belongs to another installation or has changed. Left intact.")
        record[name] = {"hash": checks[name], "owned": current is None or entry.get("owned", False)}
        if current != checks[name]:
            previous[name] = dest.read_bytes() if current else None
    changed = []
    try:
        for name in previous:
            dest = game / name
            original = previous[name]
            if original is None:
                # Exclusive creation also protects an existing loader installed during setup.
                with dest.open("xb") as stream:
                    changed.append(name)
                    stream.write(sources[name].read_bytes())
            else:
                if dest.read_bytes() != original:
                    raise ValueError(f"{name} changed during install")
                replace(dest, sources[name].read_bytes())
                changed.append(name)
        replace(manifest, json.dumps({"version": VERSION, "game": str(game), "files": record}).encode())
    except Exception:
        for name in reversed(changed):
            dest = game / name
            if previous[name] is None:
                dest.unlink(missing_ok=True)
            else:
                replace(dest, previous[name])
        raise


def uninstall(home):
    manifest = home / "install.json"
    record = json.loads(manifest.read_text())
    owned = []
    for name in FILES:
        entry = record["files"].get(name)
        if entry is None:
            continue
        dest = Path(record["game"]) / name
        if entry["owned"] and dest.exists():
            if digest(dest) != entry["hash"]:
                raise ValueError(f"{name} was changed externally. Uninstall stopped before removing files.")
            owned.append(dest)
    for dest in owned:
        dest.unlink(missing_ok=True)
    manifest.unlink()
    for name in ("connection.ini", "host.pem", "connection.log", "previous.log", "steam-start.ini",
                 "pickup-permit.json", "pickup-title.json", "pickup-witness.txt", "automatic-world.json", "ordinary-play"):
        (home / name).unlink(missing_ok=True)


def validated(enrollment):
    data = {k: str(enrollment[k]).strip() for k in ("host", "port", "https_port", "world", "player", "key")}
    if (not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}", data["host"])
            or not re.fullmatch(r"[a-z0-9_-]{1,32}", data["player"])
            or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", data["world"])
            or not re.fullmatch(r"[0-9a-f]{64}", data["key"])):
        raise ValueError("Invalid enrollment address, player, world or credential.")
    if any(not data[k].isascii() or not data[k].isdigit() or not 1 <= int(data[k]) <= 65535 for k in ("port", "https_port")):
        raise ValueError("Invalid UDP or HTTPS port.")
    return data


def configure(home, enrollment, cert):
    data = validated(enrollment)
    certificate = cert.read_bytes().strip()
    if not re.fullmatch(rb"-----BEGIN CERTIFICATE-----\s+[a-zA-Z0-9+/=\s]+-----END CERTIFICATE-----", certificate):
        raise ValueError("Select the server's public PEM certificate supplied by the administrator.")
    replace(home / "host.pem", certificate + b"\n")
    write_config(home, data)


def write_config(home, data):
    text = "[world]\n" + "".join(f"{key}={value}\n" for key, value in data.items())
    replace(home / "connection.ini", text.encode("ascii"))


def steam_bin():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as steam_key:
            steam, _ = winreg.QueryValueEx(steam_key, "SteamPath")
    except OSError:
        return None
    roots = {Path(steam)}
    libraries = Path(steam) / "steamapps/libraryfolders.vdf"
    if libraries.exists():
        for path in re.findall(r'"path"\s*"([^"\r\n]+)"', libraries.read_text(encoding="utf-8-sig")):
            roots.add(Path(path.replace("\\\\", "\\")))
    games = {r / "steamapps/common/SnowRunner/Sources/Bin" for r in roots}
    installed = [g for g in games if (g / "SnowRunner.exe").is_file()]
    return installed[0] if len(installed) == 1 else None


def settings(home):
    ini = configparser.ConfigParser()
    ini.read(home / "connection.ini", encoding="ascii")
    if not ini.has_section("world"):
        raise ValueError("Configure an enrolled player first.")
    stored = ini["world"]
    result = validated(stored)
    for key, pattern in (("require_session","1"), ("session", "[0-9a-f]{32}"),
                         ("udp_key", "[0-9a-f]{64}"), ("vehicle", "[0-9a-f]{32}")):
        if key in stored and re.fullmatch(pattern, stored[key]):
            result[key] = stored[key]
    return result


def interactive():
    # Keep the frozen distribution independent of GUI frameworks and a Python install.
    print("SnowRunner Dedicated Server POC", VERSION)
    print("1 Install or upgrade   2 Configure   3 Diagnose   4 Prepare empty slot   5 Launch   6 Uninstall   7 Connect to world")
    print("8 Ordinary play (single-player or stock co-op)   9 Managed campaign play")
    choice = input("Choose 1–9: ").strip()
    if choice in ("8", "9"):
        return argparse.Namespace(action="play-mode", mode="ordinary" if choice == "8" else "managed")
    actions = {"1":"install", "2":"configure", "3":"diagnose", "4":"prepare", "5":"launch", "6":"uninstall"}
    if choice == "7":
        return argparse.Namespace(action="connect", host=None, world=None, remote=None, slot=None,
                                  truck=None, prepare_only=False, reserve_existing=None)
    if choice not in actions:
        raise ValueError("Choose one listed action.")
    args = argparse.Namespace(action=actions[choice])
    def path(prompt):
        return Path(input(prompt + ": ").strip().strip('"'))
    if args.action == "install":
        args.game_bin = path("SnowRunner Sources\\Bin folder")
    if args.action == "configure":
        filename = input("Enrollment JSON path (Enter for manual settings): ").strip().strip('"')
        args.enrollment = Path(filename) if filename else None
        args.cert = path("Server public certificate PEM path")
    if args.action == "prepare":
        args.remote = path("Steam account's 1465360\\remote folder")
        args.slot = int(input("Completely empty slot (2, 3 or 4): "))
    return args


class ServiceError(ValueError):
    def __init__(self, status, message):
        self.status = status
        super().__init__(message)


def choose_setup_slot(remote):
    available = []
    fourth = []
    for slot in (2, 3, 4):
        files = slot_files(remote, slot)
        if files:
            if slot == 4:
                fourth = files
            campaign = f"CompleteSave{slot-1}.cfg"
            label = "campaign file present" if files[0].name == campaign else "slot files present without a campaign"
            print(f"Slot {slot}: {label} ({', '.join(p.name for p in files[:3])}"
                  + (f", plus {len(files)-3} more" if len(files) > 3 else "") + ")")
        else:
            available.append(str(slot))
            print(f"Slot {slot}: available")
    can_archive = bool(fourth) and all(re.fullmatch(r"CompleteSave3\.cfg|3_(?:fog|sts)_level_[a-zA-Z0-9_]+\.cfg", p.name)
                                       and p.is_file() and not p.is_symlink() for p in fourth)
    if not available and not can_archive:
        raise ValueError("No unused slot in this Steam save folder. If Load Game shows an empty slot, "
                         "report its slot line above. Existing files have been preserved.")
    choices = ", ".join(available)
    if can_archive:
        print("Slot 4 files to back up:")
        fourth_hashes = {}
        for p in fourth:
            fourth_hashes[p.name] = digest(p)
            print(f"  {p.name} ({p.stat().st_size:,} bytes)")
        print("If Load Game shows slot 4 as empty and you want to replace its disk files, type BACK UP 4. "
              "Setup will verify a private backup and use slot 4 for the shared campaign.")
    while True:
        prompt = f"Available slots: {choices}. " if available else ""
        answer = input(prompt + "Enter your choice, or press Enter to cancel: ").strip()
        if not answer:
            raise ValueError("Slot selection canceled.")
        if answer in available:
            return int(answer), None
        if can_archive and answer == "BACK UP 4":
            return 4, fourth_hashes
        print("Choose a listed option.")


def stage_recovered_slot(home, remote, payload, expected):
    """Keep a verified copy before releasing each old name in the Steam folder."""
    files = slot_files(remote, 4)
    def inspect_files():
        current = {}
        for p in slot_files(remote, 4):
            if (not p.is_file() or p.is_symlink() or
                    getattr(p.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                raise ValueError("Slot 4 contains an unexpected file type.")
            current[p.name] = digest(p)
        return current
    if not expected or inspect_files() != expected:
        raise ValueError("Slot 4 changed since selection. Run Setup again.")
    parent = home / "backups"
    parent.mkdir(parents=True, exist_ok=True)
    backup = Path(tempfile.mkdtemp(prefix="slot-4-", dir=parent))
    for p in files:
        shutil.copy2(p, backup / p.name)
    if ({p.name: digest(backup / p.name) for p in files} != expected or inspect_files() != expected):
        raise ValueError("Slot 4 changed during backup. Existing slot files were preserved.")
    replace(backup / "manifest.json", json.dumps(dict(slot=4, remote=str(remote), files=expected)).encode())
    print(f"Verified backup of the original slot 4 files: {backup}", flush=True)
    # Rename the originals on the Steam volume. If staging fails, restore their
    # names without overwriting files that Steam might have recreated.
    holding = Path(tempfile.mkdtemp(prefix="slot-4-staging-", dir=remote.parent))
    moved = []
    try:
        for p in files:
            p.rename(holding / p.name)
            moved.append(p)
            if digest(holding / p.name) != expected[p.name]:
                raise ValueError("Slot 4 changed as Setup started.")
        stage_world(remote, payload, 4)
    except BaseException:
        for p in reversed(moved):
            if not os.path.lexists(p):
                if os.name == "nt":
                    (holding / p.name).rename(p)
                else:
                    os.link(holding / p.name, p)
                    (holding / p.name).unlink()
        raise
    else:
        for p in moved:
            (holding / p.name).unlink()
    finally:
        if not any(holding.iterdir()):
            holding.rmdir()


def shared_invitation(kit):
    path = kit / "INVITATION.txt"
    if path.is_file():
        code = path.read_text(encoding="utf-8-sig").strip()
        source = "INVITATION.txt"
    else:
        if sys.stdin.isatty():
            print("Paste the shared world invitation and press Enter (typing is visible): ", end="", flush=True)
        code = sys.stdin.readline().strip()
        source = "The entered invitation"
    if not re.fullmatch(r"SR(?:-[A-Z2-7]{4}){4}", code, re.IGNORECASE | re.ASCII):
        raise ValueError(f"{source} must contain one complete SR invitation with four groups of four characters.")
    return code.upper()


def request(home, data, endpoint, body=None, *, scoped=True):
    bearer = hmac.digest(bytes.fromhex(data["key"]), b"checkpoint-v1", "sha256").hex()
    headers = f"Authorization: Bearer {bearer}\nX-Player: {data['player']}\n"
    if scoped:
        headers += f"X-World: {data['world']}\n"
        for name, value in (("X-Session", data.get("session")), ("X-Vehicle", data.get("vehicle"))):
            if value:
                headers += f"{name}: {value}\n"
    curl = Path(os.environ["SystemRoot"]) / "System32/curl.exe"
    url = f"https://{data['host']}:{data['https_port']}/{endpoint}"
    # No redirects, system proxy, credentials in argv, or certificate trust overrides.
    config = "".join("header = " + json.dumps(line) + "\n" for line in headers.splitlines())
    if body is not None:
        config += "data-raw = " + json.dumps(body) + "\n"
    run = subprocess.run([str(curl), "--disable", "--silent", "--show-error", "--write-out", "\n%{http_code}",
        "--noproxy", "*", "--max-time", "8", "--max-filesize", "65536",
        "--cacert", str(home / "host.pem"), "--config", "-", url],
        input=config.encode("ascii"), capture_output=True)
    if run.returncode:
        raise ValueError("HTTPS request failed: " + run.stderr.decode(errors="replace").strip())
    payload, _, code = run.stdout.rpartition(b"\n")
    if code != b"200" and code != b"201":
        raise ServiceError(int(code), f"Server rejected {endpoint} (HTTP {code.decode()}).")
    record = json.loads(payload)
    if scoped and record.get("world") != data["world"]:
        raise ValueError("Authenticated response is for another world. Verify your enrollment.")
    return record


def fetch(home, endpoint, body=None):
    return request(home, settings(home), endpoint, body)


def enable_steam_start(home, cfg):
    scope = " ".join(["steam-start-opt-in-v1",*(cfg[k] for k in ("host","https_port","port","world","player"))])
    digest = hmac.digest(bytes.fromhex(cfg["key"]),scope.encode("ascii"),"sha256").hex()
    write_config(home,dict(cfg,require_session="1"))
    replace(home / "steam-start.ini", f"[steam]\nscope={digest}\n".encode("ascii"))
    print(f"Steam launch will request an idle session in {cfg['world']}. Choose your campaign in SnowRunner.")


def run(args):
    home = Path(os.environ["LOCALAPPDATA"]) / "SnowRunnerDedicatedPOC"
    kit = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent
    if args.action == "canonical":
        from canonical_client import run as canonical_run
        return canonical_run(args, home)
    if args.action == "play-mode":
        from auto_lifecycle import exclude_game
        from canonical_client import launch_scope
        from world_connection import manager_lock
        with manager_lock(home):
            install_record = json.loads((home / "install.json").read_bytes())
            game = Path(install_record["game"])
            if (install_record["version"] != VERSION or
                    any(digest(game / name) != install_record["files"][name]["hash"]
                        for name in ("DedicatedLink.asi", "PickupWitness.exe"))):
                raise ValueError("Install the matching client kit before switching play modes.")
            if args.mode == "managed":
                verify_game(game)
            with exclude_game(game / "SnowRunner.exe"):
                if launch_scope(home):
                    raise ValueError("Restore the mounted campaign before switching play modes.")
                marker = home / "ordinary-play"
                if args.mode == "ordinary":
                    replace(marker, b"ordinary\n")
                else:
                    marker.unlink(missing_ok=True)
        print(f"Steam play mode: {args.mode}. Launch SnowRunner using Steam Play.")
        return
    if (home / "canonical-active.json").exists() and args.action not in ("prepare-steam", "diagnose", "worlds"):
        raise ValueError("Restore the active managed campaign before running another client operation.")
    if args.action == "prepare-steam":
        from auto_lifecycle import prepare_and_launch
        try:
            result = prepare_and_launch(home, args.command)
        except (ValueError, OSError, KeyError) as error:
            notice = f"Shared campaign preparation stopped. {error}"
            replace(home / "steam-preparation-error.txt", notice.encode())
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, notice, "SnowRunner shared campaign", 0x10)
            raise
        raise SystemExit(result)
    if args.action == "watch-pickup":
        from threading import Thread
        from shared_world import observe
        from witness_pickup import witness, track_registry, entry_checkpoints
        session = sys.stdin.buffer.read(33).decode("ascii") if sys.stdin else ""
        if session and not re.fullmatch("[a-f0-9]{32}", session):
            raise ValueError("Invalid inherited session")
        permit_file = home / "pickup-permit.json"
        try:
            if session:
                Thread(target=observe, args=(home, permit_file, session, args.entry, args.pid),
                       name="shared-map", daemon=False).start()
            before_load = entry_checkpoints(home, permit_file, session) if session else {}
            identity = witness(home, permit_file, None if session else 240, args.entry, args.pid, session)
            if session:
                track_registry(home, permit_file, args.entry, args.pid, session, identity, before_load)
        except (ValueError, OSError, KeyError, TimeoutError) as error:
            replace(home / "pickup-error.json", json.dumps(dict(entry_session=args.entry, pid=args.pid,
                    error=type(error).__name__, reason=str(error)[:240])).encode())
            raise
    elif args.action in ("connect", "worlds"):
        from world_connection import connect
        connect(args, home)
    elif args.action == "steam-start":
        game_closed()
        marker = home / "steam-start.ini"
        if args.mode == "disable":
            marker.unlink(missing_ok=True)
            print("Automatic Steam connections disabled.")
            return
        cfg = validated(settings(home))
        verify_game(Path(json.loads((home/"install.json").read_text())["game"]))
        available = request(home,cfg,"worlds",scoped=False)["worlds"]
        if not any(item.get("world") == cfg["world"] for item in available):
            raise ValueError("The enrolled world is unavailable.")
        enable_steam_start(home, cfg)
    elif args.action == "setup":
        game_closed()
        game = args.game_bin or steam_bin()
        if not game:
            game = Path(input("Enter the Steam SnowRunner Sources\\Bin folder: ").strip().strip('"'))
        game = verify_game(game)
        cert = kit / "host.pem"
        receipt = kit / "enrollment.json"
        if cert.exists() != receipt.exists():
            raise ValueError("The extracted kit must contain both enrollment.json and host.pem, or neither.")
        if receipt.exists():
            enrollment = json.loads(receipt.read_text(encoding="utf-8-sig"))
        else:
            enrollment = validated(settings(home))
            cert = home / "host.pem"
        with tempfile.TemporaryDirectory() as tmp:
            temporary = Path(tmp)
            configure(temporary, enrollment, cert)
            profile = settings(temporary)
            available = request(temporary, profile, "worlds", scoped=False)["worlds"]
            if not any(item.get("world") == profile["world"] for item in available):
                raise ValueError("The enrolled world is absent from the authenticated server list.")
            automatic = kit / "automatic-world.json"
            code = None
            if automatic.exists():
                from auto_lifecycle import catalog
                if (json.loads(automatic.read_bytes()) != {"world": profile["world"], "version": 1}
                        or (kit / "campaign-entry.json").exists()):
                    raise ValueError("This shared-world kit does not match the enrollment")
                code = shared_invitation(kit)
                try:
                    catalog(temporary, profile, code)
                except ServiceError as error:
                    if error.status != 404:
                        raise
                    raise ValueError("The server could not find a current invitation for this enrollment. "
                                     "Check that the invitation and enrollment came from the same kit.") from error
                print("Shared world invitation accepted.")
            install(game, kit / "payload", home)
            if receipt.exists():
                configure(home, enrollment, cert)
        print(f"Installed and authenticated to {profile['world']}.")
        if args.pickup_permit or args.enable_pickup:
            from witness_pickup import enroll
            enroll(home, args.pickup_permit, profile, {item["world"] for item in available})
        if args.choose_launch:
            answer = input("Connect automatically to this world when you launch SnowRunner through Steam? "
                           "[Y enables, N disables, Enter keeps current setting] ").strip().lower()
            if answer in ("y","yes"):
                if args.persistent_slot:
                    from campaign import scoped_record
                    from world_connection import remote_folder
                    from witness_pickup import enroll
                    remote = remote_folder(None)
                    registration = home / "disposable.json"
                    prior = json.loads(registration.read_bytes()) if registration.exists() else {}
                    slot = prior.get("slot")
                    if slot not in (2,3,4) or prior != scoped_record(profile, home, remote, slot):
                        slot, archive = choose_setup_slot(remote)
                        record = (next(item for item in available if item["world"] == profile["world"])
                                  if code else request(home, profile, "checkpoint"))
                        if record["level"] != "level_us_01_01":
                            raise ValueError("Pickup persistence requires Black River.")
                        from auto_lifecycle import exclude_game
                        with exclude_game(game / "SnowRunner.exe") if code or archive else nullcontext():
                            payload = json.dumps(record).encode()
                            if archive:
                                if remote_folder(None, require_active=True) != remote:
                                    raise ValueError("The signed-in Steam account changed during slot selection.")
                                stage_recovered_slot(home, remote, payload, archive)
                            else:
                                stage_world(remote, payload, slot)
                            replace(registration, json.dumps(scoped_record(profile, home, remote, slot)).encode())
                    enroll(home,None,profile,{item["world"] for item in available})
                    print(f"Use Load Game, Black River slot {slot}, after joining by code.")
                enable_steam_start(home,profile)
            elif answer in ("n","no"):
                (home/"steam-start.ini").unlink(missing_ok=True)
                print("Automatic Steam connections disabled.")
            elif answer:
                raise ValueError("Expected Y, N, or Enter. The automatic launch setting was preserved.")
        entry = kit / "campaign-entry.json"
        if entry.exists():
            from campaign_entry import prepare as prepare_entry
            invitation = json.loads(entry.read_bytes())
            if set(invitation) != {"world", "source_sha256", "descriptor_sha256"} or invitation["world"] != profile["world"]:
                raise ValueError("Enrollment differs from the experimental campaign entry kit")
            code = (getpass.getpass("Shared campaign invitation: ") if sys.stdin.isatty()
                    else sys.stdin.readline()).strip()
            prepare_entry(home, profile, code, invitation["source_sha256"], invitation["descriptor_sha256"])
            print("Offline pickup prepared in the designated campaign. Join through Steam normally.")
        if automatic.exists():
            from auto_lifecycle import enable
            enable(home, profile, game / "SnowRunner.exe", code)
    elif args.action == "install":
        game_closed()
        install(verify_game(args.game_bin), kit / "payload", home)
        print(f"Client {VERSION} installed. Configure it with a player enrollment.")
    elif args.action == "uninstall":
        game_closed()
        uninstall(home)
        print("Client removed. Any staged campaign stays in Steam.")
    elif args.action == "configure":
        if args.enrollment:
            enrollment = json.loads(args.enrollment.read_text(encoding="utf-8-sig"))
        else:
            enrollment = {"host": input("Server hostname or IPv4: "), "port": input("UDP port [37622]: ") or 37622,
                "https_port": input("HTTPS port [37623]: ") or 37623, "world": input("World name: "),
                "player": input("Player ID: "), "key": getpass.getpass("Enrollment key (hidden): ")}
        configure(home, enrollment, args.cert)
        print("Configuration saved in your Windows user profile. Restart the game after configuration changes.")
    elif args.action == "diagnose":
        record = fetch(home, "checkpoint")
        print(f"Authenticated HTTPS. World {record['world']}, map {record['level']}, revision {record['revision']}.")
        recent = fetch(home, "vehicle-checkpoint")
        print("Last server vehicle checkpoint:", json.dumps(recent.get("telemetry")))
        log = home / "connection.log"
        if log.exists():
            print("Latest native client event:", log.read_text(errors="replace").splitlines()[-1])
        else:
            print("No native client event recorded yet. Launch through Steam and load a map.")
    elif args.action == "prepare":
        from campaign import scoped_record
        game_closed()
        record = fetch(home, "checkpoint")
        remote = args.remote.resolve(strict=True)
        if remote.name.lower() != "remote" or remote.parent.name != "1465360":
            raise ValueError("Select your Steam userdata account's 1465360/remote folder.")
        stage_world(remote, json.dumps(record).encode(), args.slot)
        replace(home / "disposable.json", json.dumps(scoped_record(settings(home), home, remote, args.slot)).encode())
        print(f"World prepared. In SnowRunner select Load Game, slot {args.slot}.")
    elif args.action == "campaign":
        from campaign import operate
        game_closed()
        operate(args, home, settings(home), fetch, replace)
    elif args.action == "launch":
        info = json.loads((home / "install.json").read_text())
        verify_game(Path(info["game"]))
        fetch(home, "checkpoint")
        os.startfile("steam://rungameid/1465360")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    subs.add_parser("play-mode", help="Choose ordinary retail play or managed campaign preparation").add_argument(
        "mode", choices=("ordinary", "managed"))
    preflight = subs.add_parser("prepare-steam", help="Prepare the enrolled map before Steam starts the game")
    preflight.add_argument("command", nargs=argparse.REMAINDER)
    canonical = subs.add_parser("canonical", help="Import and play a verified working copy of an existing campaign")
    canonical.add_argument("operation", choices=("slots", "copy", "seed", "import", "pull", "publish", "mount", "restore", "status", "attest"))
    canonical.add_argument("--slot", choices=range(1, 5), type=int)
    canonical.add_argument("--remote", type=Path, help="Source account's 1465360/remote directory")
    canonical.add_argument("--kit", type=Path, help="Directory with the private enrollment, certificate and invitation")
    canonical.add_argument("--workspace", help="Select a separate private working copy for this enrollment")
    canonical.add_argument("--manifest", type=Path, help="Independently retained complete manifest for a legacy attestation")
    canonical.add_argument("--confirm", help="Explicit MOUNT N or RESTORE N authorization")
    for name in ("connect", "worlds"):
        action = subs.add_parser(name, help="Choose and join a world" if name == "connect" else "List accessible worlds")
        action.add_argument("--host", help="Connect to this address using your enrolled certificate")
        if name == "connect":
            action.add_argument("--world")
            action.add_argument("--remote", type=Path, help="Steam account's 1465360/remote folder")
            action.add_argument("--slot", type=int, choices=(2,3,4), help="Empty slot to stage")
            action.add_argument("--truck", help="Choose a saved CK1500 identity if several are available")
            action.add_argument("--reserve-existing", metavar="CAMPAIGN_SHA256",
                help="Explicitly dedicate the existing --remote/--slot after checking its campaign SHA256")
            action.add_argument("--prepare-only", action="store_true", help="Register and restore, then leave without launching")
    subs.add_parser("steam-start", help="Opt into an idle session on normal Steam launch").add_argument("mode", choices=("enable","disable"))
    setup = subs.add_parser("setup", help="Install and verify adjacent private enrollment.json and host.pem")
    setup.add_argument("--game-bin", type=Path)
    setup.add_argument("--persistent-slot", action="store_true")
    permit = setup.add_mutually_exclusive_group()
    permit.add_argument("--pickup-permit", type=Path, help="Opt in with an explicit disposable campaign permit")
    permit.add_argument("--enable-pickup", action="store_true", help="Opt in with this enrollment's registered disposable campaign")
    watch = subs.add_parser("watch-pickup", help=argparse.SUPPRESS)
    watch.add_argument("--entry", required=True)
    watch.add_argument("--pid", required=True, type=int)
    setup.add_argument("--choose-launch", action="store_true", help="Ask whether to connect automatically on Steam launch")
    subs.add_parser("install", help="Install or upgrade").add_argument("--game-bin", required=True, type=Path)
    config = subs.add_parser("configure")
    config.add_argument("--enrollment", type=Path)
    config.add_argument("--cert", required=True, type=Path)
    prepare = subs.add_parser("prepare", help="Prepare a completely unused campaign slot")
    prepare.add_argument("--remote", required=True, type=Path)
    prepare.add_argument("--slot", required=True, type=int, choices=(2,3,4))
    campaign = subs.add_parser("campaign", help="Explicit operations on this kit's registered disposable slot")
    campaign.add_argument("operation", choices=("inspect", "clock-apply", "discovery-report", "discovery-apply", "pose-capture", "pose-apply"))
    campaign.add_argument("--expected", help="Current local SHA256 from inspect for writes")
    campaign.add_argument("--truck", help="Saved CK1500 identity from inspect")
    for name in ("diagnose", "launch", "uninstall"):
        subs.add_parser(name)
    try:
        run(parser.parse_args() if len(sys.argv) > 1 else interactive())
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as error:
        print(f"Client operation stopped. {error}", file=sys.stderr)
        if len(sys.argv) == 1:
            input("Press Enter to close.")
        raise SystemExit(1)
    if len(sys.argv) == 1:
        input("Press Enter to close.")


if __name__ == "__main__":
    main()
