"""Check per-method party-code dispatch and its installed SDK boundary, offline."""
import argparse
from collections import defaultdict
from pathlib import Path
import zipfile

import pefile

from inspect_truck_scripts import fields, modules, varint


CONTROLLER = "network.backend.crossplay.crossplay_party_controller"
POPUP = "ui.main_menu.recent_players.popup_crossplay_invite_by_code_controller"
HOST = "network.matchmaking.fsm.host.states.game_host_fsm_state_starting_server"
GUEST = "network.matchmaking.fsm.lobby.states.game_lobby_fsm_state_connect"
CHAINS = {
    (POPUP, "Connect"): (
        "GetMatchmakingSession", "GetCrossplayPartyController", "AcceptInviteByCodeAsync"),
    (CONTROLLER, "GetActiveInviteCode"): ("GetParty", "GetInvites", "InviteCodeGetActive"),
    (CONTROLLER, "HandleJoinableChanged"): ("GetParty", "GetInvites", "GetInviteCode", "AddCallbacks"),
    (CONTROLLER, "AcceptInviteByCodeAsync"): ("GetParty", "GetInvites", "AcceptInviteCode", "AddCallbacks"),
    (CONTROLLER, "ResetInviteCode"): ("GetParty", "GetInvites", "ResetInviteCode"),
    (HOST, "RequestStartServer"): ("SetServerAddress", "RequestHostServer"),
    (GUEST, "ConnectToServer"): ("SetServerAddress", "RequestConnectToServer"),
}
PARTY_EXPORTS = {f"hydra5_party_join_code_{verb}" for verb in ("generate", "reset", "use")}
SESSION_EXPORTS = {"hydra5_matchmake_session_join", "hydra5_matchmake_session_create",
                   "hydra5_matchmake_session_request_turn_server"}
SERVER_EXPORTS = {"hydra5_server_create_once", "hydra5_server_simple_activate",
                  "hydra5_server_simple_client_accept", "hydra5_standalone_create_once",
                  "hydra5_standalone_connect_code", "hydra5_standalone_set_server_session_data"}


def message_fields(data, name):
    """Read complete embedded DescriptorProto records with a matching name."""
    encoded = name.encode("ascii")
    marker = bytes((10, len(encoded))) + encoded
    candidates = set()
    offset = data.find(marker)
    while offset >= 0:
        # FileDescriptorProto.message_type is a length-delimited field four.
        for start in range(max(0, offset - 6), offset - 1):
            if data[start] != 0x22:
                continue
            length, payload = varint(data, start + 1)
            if payload != offset or length > len(data) - payload:
                continue
            try:
                record = list(fields(data[payload:payload + length]))
                if record[0] != (1, encoded):
                    continue
                candidates.add(tuple(dict(fields(value))[1].decode("ascii")
                                     for field, value in record if field == 2))
            except (IndexError, KeyError, ValueError):
                continue
        offset = data.find(marker, offset + len(marker))
    if len(candidates) != 1:
        raise ValueError(f"Missing or ambiguous descriptor: {name}")
    return candidates.pop()


def check_bundle(data):
    verified = set()
    for name, module in modules(data):
        if name not in (CONTROLLER, POPUP, HOST, GUEST):
            continue
        records = list(fields(module))
        strings = [value.decode() for field, value in records if field == 6]
        slots = defaultdict(set)
        for field, table in records:
            if field != 4:
                continue
            for kind, entry in fields(table):
                if kind == 4:
                    member = dict(fields(entry))
                    if member[1] in (1, 2):
                        slots[member[4]].add(strings[member[2]])
        for field, definition in records:
            if field != 8:
                continue
            method = dict(fields(definition))
            key = name, strings[dict(fields(method[2]))[1]]
            if key not in CHAINS:
                continue
            # Slot numbers are local to the module and can collide across types.
            # Retain every call in sequence, including unresolved calls. A member
            # that shares a slot with another imported member cannot pass.
            dispatch = [slots[(word - 0x80000000) >> 8] for tag, word in fields(method[5])
                        if tag == 1 and word & 0xff == 13]
            expected = [{member} for member in CHAINS[key]]
            if not any(dispatch[i:i + len(expected)] == expected for i in range(len(dispatch))):
                raise ValueError(f"Dispatch differs in {key}")
            verified.add(key)
    if verified != set(CHAINS):
        raise ValueError("Missing crossplay method")


def check_native(bin_dir):
    with pefile.PE(str(bin_dir / "SnowRunner.exe"), fast_load=True) as exe:
        exe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
        imports = {symbol.name.decode() for dll in exe.DIRECTORY_ENTRY_IMPORT
                   if dll.dll.lower() == b"pros.sdk.x64.dll" for symbol in dll.imports if symbol.name}
    with pefile.PE(str(bin_dir / "pros.sdk.x64.dll"), fast_load=True) as sdk:
        sdk.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_EXPORT"]])
        exports = {symbol.name.decode() for symbol in sdk.DIRECTORY_ENTRY_EXPORT.symbols if symbol.name}
    missing = (PARTY_EXPORTS | SESSION_EXPORTS) - (imports & exports)
    if missing:
        raise ValueError(f"Native binding differs: {sorted(missing)}")
    if SERVER_EXPORTS - exports or any(n.startswith(("hydra5_standalone_", "hydra5_server_"))
                                       for n in imports):
        raise ValueError("Server/standalone SDK surface or the retail binding changed")
    print("Native imports matched to SDK exports:", ", ".join(sorted(PARTY_EXPORTS | SESSION_EXPORTS)))
    print(f"{len(SERVER_EXPORTS)} separate SDK server/standalone exports verified; "
          "retail executable has zero direct imports from those families")
    sdk_data = (bin_dir / "pros.sdk.x64.dll").read_bytes()
    if (message_fields(sdk_data, "PartyGenerateJoinCodeResponse") != ()
            or message_fields(sdk_data, "PartyUseJoinCodeResponse") != ("correlation_id",)
            or "join_code" not in message_fields(sdk_data, "PresencePartyUpdate")
            or "join_code" not in message_fields(sdk_data, "GameSessionData")):
        raise ValueError("Party or session code lifecycle descriptor changed")
    print("Generation, use, party update and session data descriptors match")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game_directory", type=Path)
    args = parser.parse_args()
    with zipfile.ZipFile(args.game_directory / "preload/paks/client/initial.pak") as archive:
        for variant in ("release", "profile", "debug"):
            check_bundle(archive.read(f"[ssl_cache]/initial_{variant}.sslbundle"))
            print(f"{variant}: {len(CHAINS)} ordered call sequences match")
    check_native(args.game_directory / "Sources/Bin")


if __name__ == "__main__":
    main()
