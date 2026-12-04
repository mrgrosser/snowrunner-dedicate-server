"""Prepare the reserved map before Steam starts the licensed game."""
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from campaign import scoped_record
from manager import digest, game_closed, replace, request, settings, verify_game
from witness_pickup import campaign_scope


def scope(permit):
    return dict(world=permit["world"], player=permit["player"],
                registration=permit["sourceRegistrationSha256"], server_cert=permit["serverCertificateSha256"])


def enabled(home, permit):
    marker = home / "automatic-world.json"
    return marker.is_file() and json.loads(marker.read_bytes()) == scope(permit)


@contextmanager
def exclude_game(executable):
    """Deny other opens, including image creation, for the complete map transaction."""
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    api.CreateFileW.restype = wintypes.HANDLE
    api.CloseHandle.argtypes = (wintypes.HANDLE,)
    game_closed()
    handle = api.CreateFileW(str(executable), 0x80000000, 0, None, 3, 0x80, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        game_closed()
        yield
    finally:
        api.CloseHandle(handle)


def catalog(home, cfg, code=None):
    body = {"world": cfg["world"]}
    if code is not None:
        body["code"] = code
    result = request(home, cfg, "campaign/catalog", json.dumps(body), scoped=False)
    if result["world"] != cfg["world"] or result["level"] != "level_us_01_01" or result["full"] is not True:
        raise ValueError("Incomplete or different Black River catalog")
    return result


def enable(home, cfg, executable, code):
    from automatic_campaign import reconcile, TemplateRequired
    permit_path = home / "pickup-permit.json"
    with exclude_game(executable):
        permit = json.loads(permit_path.read_bytes())
        remote, slot, _, _ = campaign_scope(home, permit)
        if json.loads((home / "disposable.json").read_bytes()) != scoped_record(cfg, home, remote, slot):
            raise ValueError("Enrollment differs from the reserved campaign")
        current = catalog(home, cfg, code)
        path = remote / f"{slot-1}_sts_{permit['level']}.cfg"
        if not enabled(home, permit):
            permit["mapSha256"] = digest(path) if path.is_file() else None
            replace(permit_path, json.dumps(permit).encode())
            replace(home / "automatic-world.json", json.dumps(scope(permit)).encode())
        if current["vehicles"]:
            try:
                reconcile(home, cfg, current, permit["mapSha256"], check_catalog=lambda: catalog(home, cfg))
            except TemplateRequired:
                print("Deploy your first stock CK1500 in this slot to enable parked truck preparation.")
    print("Automatic sharing enabled for the reserved slot.")
    print("In Steam, open SnowRunner Properties > General and set Launch Options to:")
    print(f'"{executable.parent / "PickupWitness.exe"}" prepare-steam %command%')


def prepare_and_launch(home, command):
    from automatic_campaign import reconcile, TemplateRequired
    install = json.loads((home / "install.json").read_bytes())
    game = Path(install["game"]).resolve(strict=True)
    executable = game / "SnowRunner.exe"
    if (not command or Path(command[0]).resolve(strict=True) != executable or
            os.environ.get("SteamAppId") != "1465360"):
        raise ValueError("Use the launch option printed by Setup in SnowRunner's Steam properties.")
    from canonical_client import launch_scope
    managed = launch_scope(home)
    if (home / "ordinary-play").exists():
        if managed:
            raise ValueError("Restore the mounted campaign before ordinary play.")
        return launch_game(executable, command, ordinary=True)
    verify_game(game)
    if managed:
        return launch_game(executable, command, managed)
    if not (home / "automatic-world.json").exists() and not (home / "pickup-permit.json").exists():
        return launch_game(executable, command)
    cfg = settings(home)
    permit = json.loads((home / "pickup-permit.json").read_bytes())
    if not enabled(home, permit) or cfg["world"] != permit["world"] or cfg["player"] != permit["player"]:
        raise ValueError("The installed client has no matching automatic-world enrollment.")
    with exclude_game(executable):
        current = catalog(home, cfg)
        try:
            result = reconcile(home, cfg, current, permit.get("mapSha256"), check_catalog=lambda: catalog(home, cfg))
            status = "steam_refresh_required" if result["changed"] else "prepared"
        except TemplateRequired:
            status = "deploy_local_pickup"
        replace(home / "steam-preparation.json", json.dumps(dict(status=status, world=cfg["world"],
                player=cfg["player"], revision=current["revision"], time_ms=time.time_ns()//1000000)).encode())
    if status == "steam_refresh_required":
        # Steam may have already indexed the old file size. A fresh app launch
        # lets Steam discover the new bytes before SnowRunner reads its map.
        ctypes.windll.user32.MessageBoxW(None,
            "Your parked trucks are ready. Click OK, wait for Steam to show Play again, "
            "then click Play to open the updated campaign.", "SnowRunner shared campaign", 0x40)
        return 0
    return launch_game(executable, command)


def launch_game(executable, command, managed=None, *, ordinary=False):
    # Restore the normal Windows DLL search path for Steam's child game.
    if not ctypes.windll.kernel32.SetDllDirectoryW(None):
        raise ctypes.WinError()
    # PyInstaller prepends its extraction directory to the environment. The
    # game and future witness are independent processes with their own lifetime.
    env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
    env.pop("SNOWRUNNER_CANONICAL_SCOPE", None)
    env.pop("SNOWRUNNER_ORDINARY_PLAY", None)
    if ordinary:
        env["SNOWRUNNER_ORDINARY_PLAY"] = "1"
    if managed:
        env["SNOWRUNNER_CANONICAL_SCOPE"] = managed
    return subprocess.run([str(executable), *command[1:]], cwd=Path.cwd(), env=env).returncode
