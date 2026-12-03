"""Exclude retail and Steam writes while temporarily exchanging a personal slot."""
from contextlib import contextmanager
import csv
import os
from pathlib import Path
import re
import subprocess


def _app_values(config, store, name):
    target = (store, "software", "valve", "steam", "apps", "1465360", name)
    stack, found = [], []
    pending = None
    text = config.read_text(encoding="utf-8-sig")
    pos = 0
    token = re.compile(r'\s+|//[^\n]*|"(?:[^"\\]|\\.)*"|[{}]')
    while pos < len(text):
        match = token.match(text, pos)
        if not match:
            raise ValueError("Unrecognized Steam Cloud configuration")
        pos = match.end()
        value = match[0]
        if value.isspace() or value.startswith("//"):
            continue
        if value == "{":
            if pending is None:
                raise ValueError("Incomplete Steam Cloud section")
            stack.append(pending)
            pending = None
        elif value == "}":
            if pending is not None or not stack:
                raise ValueError("Unbalanced Steam Cloud configuration")
            stack.pop()
        elif pending is None:
            pending = value[1:-1].lower()
        else:
            if (*stack, pending) == target:
                found.append(value[1:-1])
            pending = None
    if pending is not None or stack:
        raise ValueError("Truncated Steam Cloud configuration")
    return found


def _cloud_disabled(config):
    return _app_values(config, "userroamingconfigstore", "cloudenabled") == ["0"]


def require_launch_option(remote, game):
    config = remote.parent.parent / "config/localconfig.vdf"
    options = _app_values(config, "userlocalconfigstore", "launchoptions")
    expected = f'"{game / "PickupWitness.exe"}" prepare-steam %command%'
    # Valve escapes quotes and backslashes inside the VDF string.
    decoded = [re.sub(r'\\(["\\\\])', r'\1', value) for value in options]
    if len(decoded) != 1 or decoded[0].strip().casefold() != expected.casefold():
        raise ValueError("Set SnowRunner's per-game Steam launch option to the installed PickupWitness.exe "
                         "followed by prepare-steam %command%, then exit Steam.")


def require_cloud_off(remote):
    config = remote.parent.parent / "7/remote/sharedconfig.vdf"
    if not config.is_file() or not _cloud_disabled(config):
        raise ValueError("Disable Steam Cloud for SnowRunner on this account before using its managed slot")


@contextmanager
def exclude_steam_and_game(remote):
    if os.name != "nt":
        raise ValueError("Personal-slot exchange requires the Windows Steam installation")
    import winreg
    from auto_lifecycle import exclude_game
    from manager import steam_bin, verify_game

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
        steam = Path(winreg.QueryValueEx(key, "SteamPath")[0]).resolve(strict=True)
    account = remote.parent.parent
    if (account.parent != steam / "userdata" or not account.name.isascii() or not account.name.isdecimal()
            or remote != account / "1465360" / "remote"):
        raise ValueError("Expected the selected account under this installation's Steam userdata")
    game = steam_bin()
    if game is None:
        raise ValueError("Expected one installed Steam copy of SnowRunner")
    game = verify_game(game)
    # These existing exclusive image handles also prevent a new launch racing
    # the file transaction. Process enumeration catches a previously mapped image.
    with exclude_game(game / "SnowRunner.exe"), exclude_game(steam / "steam.exe"):
        processes = subprocess.run(
            [str(Path(os.environ["SystemRoot"]) / "System32/tasklist.exe"), "/fo", "csv", "/nh",
             "/fi", "IMAGENAME eq steam.exe"], check=True, capture_output=True)
        rows = csv.reader(processes.stdout.decode("mbcs", errors="replace").splitlines())
        if any(row and row[0].lower() == "steam.exe" for row in rows):
            raise ValueError("Exit Steam completely before mounting or restoring a managed campaign")
        require_cloud_off(remote)
        yield
