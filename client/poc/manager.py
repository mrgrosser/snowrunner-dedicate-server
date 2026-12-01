"""Install, configure and diagnose the SnowRunner Dedicated Server POC Windows client."""
import argparse
import configparser
import getpass
import hashlib
import hmac
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from join_world import install as stage_world

VERSION = "0.1.1"
BUILD = "26218478"
GAME_HASH = "d46623b23808d19a40f7ebeec15332d11f97317637ec4d4e072a501bc78a77c8"
FILES = ("dinput8.dll", "DedicatedLink.asi")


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
    for name in FILES:
        dest = game / name
        if digest(payload / name) != checks[name]:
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
                    stream.write((payload / name).read_bytes())
            else:
                if dest.read_bytes() != original:
                    raise ValueError(f"{name} changed during install")
                replace(dest, (payload / name).read_bytes())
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
        entry = record["files"][name]
        dest = Path(record["game"]) / name
        if entry["owned"] and dest.exists():
            if digest(dest) != entry["hash"]:
                raise ValueError(f"{name} was changed externally. Uninstall stopped before removing files.")
            owned.append(dest)
    for dest in owned:
        dest.unlink(missing_ok=True)
    manifest.unlink()
    for name in ("connection.ini", "host.pem", "connection.log", "previous.log"):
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
    text = "[world]\n" + "".join(f"{key}={value}\n" for key, value in data.items())
    replace(home / "host.pem", certificate + b"\n")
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
    return validated(ini["world"])


def interactive():
    # Keep the frozen distribution independent of GUI frameworks and a Python install.
    print("SnowRunner Dedicated Server POC", VERSION)
    print("1 Install or upgrade   2 Configure   3 Diagnose   4 Prepare empty slot   5 Launch   6 Uninstall")
    choice = input("Choose 1–6: ").strip()
    actions = {"1":"install", "2":"configure", "3":"diagnose", "4":"prepare", "5":"launch", "6":"uninstall"}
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


def fetch(home, endpoint, body=None):
    data = settings(home)
    bearer = hmac.digest(bytes.fromhex(data["key"]), b"checkpoint-v1", "sha256").hex()
    headers = f"Authorization: Bearer {bearer}\nX-Player: {data['player']}\nX-World: {data['world']}\n".encode("ascii")
    curl = Path(os.environ["SystemRoot"]) / "System32/curl.exe"
    url = f"https://{data['host']}:{data['https_port']}/{endpoint}"
    # No redirects, system proxy, credentials in argv, or certificate trust overrides.
    run = subprocess.run([str(curl), "--disable", "--silent", "--show-error", "--fail",
        "--noproxy", "*", "--max-time", "8", "--max-filesize", "65536",
        "--cacert", str(home / "host.pem"), "--header", "@-",
        *(["--data-raw", body] if body is not None else []), url],
        input=headers, capture_output=True)
    if run.returncode:
        raise ValueError("HTTPS request failed: " + run.stderr.decode(errors="replace").strip())
    record = json.loads(run.stdout)
    if record.get("world") != data["world"]:
        raise ValueError("Authenticated response is for another world. Verify your enrollment.")
    return record


def run(args):
    home = Path(os.environ["LOCALAPPDATA"]) / "SnowRunnerDedicatedPOC"
    kit = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent
    if args.action == "setup":
        game_closed()
        game = args.game_bin or steam_bin()
        if not game:
            game = Path(input("Enter the Steam SnowRunner Sources\\Bin folder: ").strip().strip('"'))
        game = verify_game(game)
        cert = kit / "host.pem"
        enrollment = json.loads((kit / "enrollment.json").read_text(encoding="utf-8-sig"))
        with tempfile.TemporaryDirectory() as tmp:
            temporary = Path(tmp)
            configure(temporary, enrollment, cert)
            verified = fetch(temporary, "checkpoint")
            install(game, kit / "payload", home)
            configure(home, enrollment, cert)
        print(f"Installed and authenticated to {verified['world']}. Launch SnowRunner normally through Steam.")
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
    subs.add_parser("setup", help="Install and verify adjacent private enrollment.json and host.pem").add_argument("--game-bin", type=Path)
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
