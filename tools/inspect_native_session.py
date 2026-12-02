"""Compare native session lifecycle metadata in the three installed script variants."""
import argparse
from pathlib import Path
import zipfile

from inspect_truck_scripts import fields, inspect_module, modules
from inspect_truck_pose_paths import ScriptModule


# Match complete symbol-table entries. Do not emit account, endpoint or game data.
STAGES = {
    "ui.main_menu.recent_players.popup_crossplay_invite_by_code_controller": (
        {"InviteSucceeded", "InviteFailed"}, {"AcceptInviteByCodeAsync"}),
    "network.backend.crossplay.crossplay_party_controller": (
        {"GetActiveInviteCode", "AcceptInviteByCodeAsync", "FireOnCodeGenerated", "CodeGenerationFailed"},
        {"InviteCodeGetActive", "AcceptInviteCode"}),
    "backend.matchmaking.matchmaking_party_invites": (
        {"GetInviteCode", "ResetInviteCode", "InviteCodeGetActive", "AcceptInviteCode"}, set()),
    "network.party_invite_handler": (
        {"HandleInviteReceived", "ProcessInviteReceived", "InviteAccept"}, set()),
    "network.matchmaking.session.user_matchmaking_session": (
        {"IsConfigured", "IsReadyToSearch", "FireOnGameSessionStarted"}, set()),
    "network.matchmaking.fsm.host.states.game_host_fsm_state_starting_server": (
        {"RequestStartServer", "ServerReady", "ServerReadyTimeoutExpired"},
        {"SessionServerData", "SetServerAddress", "OnServerReady", "OnAddressesUpdated"}),
    "network.matchmaking.data.session_server_data": (
        {"GetServerAddress", "HasServerAddress", "UpdateCustomServerAddress"},
        {"MrNetAddress", "StringToNetAddresses"}),
    "network.matchmaking.fsm.lobby.states.game_lobby_fsm_state_connect": (
        {"GameCreated", "ServerDataUpdated", "ConnectToServer", "GameReady"},
        {"SessionServerData", "GetServerAddress", "RequestConnectToServer"}),
}


def inspect(bundle):
    found = {}
    for name, module in modules(bundle):
        if name not in STAGES:
            continue
        methods, references = STAGES[name]
        strings = {v for k, v in fields(module) if k == 6}
        declarations = sorted((kind, sig) for kind, sig in inspect_module(module, methods) if kind != "import")
        found[name] = declarations, sorted(ref for ref in references if ref.encode() in strings)
    return found


def check_address_source(bundle):
    """Determine whether the retail guest's custom address is a separate user input."""
    data = dict(modules(bundle))
    state = ScriptModule(data["network.matchmaking.data.session_server_data"])
    update = state.body("SessionServerData", "Update")
    read = state.foreign["MatchmakingStateInMatch", "GetSessionCustomDataAsString"]
    parse = state.globals["StringToNetAddresses"]
    write = state.members["SessionServerData"]["UpdateCustomServerAddress"][2]

    def site(body, pattern):
        hit, = [i for i in range(len(body)) if body[i:i + len(pattern)] == pattern]
        return hit + len(pattern)

    after_read = site(update, [(7, 1), (4, 2), (13, read)])
    saved_string = update[after_read]
    after_parse = site(update, [(7, saved_string[1]), (8, 0), (4, 1), (13, parse)])
    saved_addresses = update[after_parse]
    after_write = site(update, [(7, saved_addresses[1]), (7, 0), (4, 1), (13, write)])
    if (not after_read < after_parse < after_write or saved_string[0] != 59 or saved_addresses[0] != 59
            or saved_string in update[after_read+1:after_parse]
            or saved_addresses in update[after_parse+1:after_write]):
        raise ValueError("Matchmaking address dataflow changed")
    lobby = ScriptModule(data["network.matchmaking.fsm.lobby.states.game_lobby_fsm_state_connect"])
    body = lobby.body("GameLobbyFsmStateConnect", "ConnectToServer")
    blackboard = lobby.foreign["GameLobbyFsmState", "appBackendNetworkBlackboard"]
    addresses = lobby.foreign["MatchmakingServerAddress", "addresses"]
    setter = lobby.foreign["ApplicationBackendNetworkBlackboard", "SetServerAddress"]
    connect = lobby.foreign["ApplicationBackendNetworkBlackboard", "RequestConnectToServer"]
    configured = site(body, [(7, 1), (10, addresses), (7, 0), (10, blackboard), (4, 1), (13, setter)])
    requested = site(body, [(7, 0), (10, blackboard), (4, 0), (13, connect)])
    if configured >= requested:
        raise ValueError("Retail client connection order changed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial_pak", type=Path)
    args = parser.parse_args()
    with zipfile.ZipFile(args.initial_pak) as archive:
        baseline = None
        for variant in ("release", "profile", "debug"):
            bundle = archive.read(f"[ssl_cache]/initial_{variant}.sslbundle")
            check_address_source(bundle)
            result = inspect(bundle)
            print(f"{variant}: checked in-match address source and stock connection request")
            for name, (methods, refs) in STAGES.items():
                declared, symbols = result.get(name, ([], []))
                if methods != {s.partition("(")[0] for _, s in declared} or refs != set(symbols):
                    raise SystemExit(f"{variant}: expected lifecycle evidence differs in {name}")
            if baseline is None:
                baseline = result
                for name, (declared, refs) in result.items():
                    print(name, *[f"  {kind}: {sig}" for kind, sig in declared], sep="\n")
                    if refs:
                        print("  module symbols:", ", ".join(refs))
            elif result != baseline:
                raise SystemExit(f"Variant differs: {variant}")
            print(f"{variant}: {len(result)} expected stage modules confirmed")


if __name__ == "__main__":
    main()
