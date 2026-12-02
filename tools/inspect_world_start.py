"""Validate typed call paths from retail matchmaking selection to host world settings."""
import argparse
from pathlib import Path
import zipfile

from inspect_remote_truck import inspect
from inspect_truck_pose_paths import ScriptModule, has, modules


STARTER = "main.application_modes.mr2_server_starter"
SESSION = "network.matchmaking.session.matchmaking_game_session"
WAIT = "network.matchmaking.fsm.host.states.game_host_fsm_state_starting_server"


def verify(bundle):
    selected = {n: b for n, b in modules(bundle) if n in (STARTER, SESSION, WAIT)}
    expected = (
        (SESSION, "MatchmakingGameSession", "SetActualClientVersionSearchOption",
         {"ApplicationBackendNetworkBlackboard.GetMatchmakingClientVersion", "GameSessionSearchOptions.Set"}),
        (SESSION, "MatchmakingGameSession", "ApplyStartParameters",
         {"MatchmakingGameSession.SetActualClientVersionSearchOption"}),
        (WAIT, "GameHostFsmStateStartingServer", "ServerStartRequestTimeoutExpired",
         {"GameHostFsmStateStartingServer.EmergencyCaseSessionStop"}),
        (WAIT, "GameHostFsmStateStartingServer", "ServerReadyTimeoutExpired",
         {"GameHostFsmStateStartingServer.EmergencyCaseSessionStop"}),
        (STARTER, "Mr2ServerStarter", "HostServer", {"UserSessions.GetMatchmakingSession",
         "UserSessions.GetCurrentExternalSessionUid", "SessionModsManager.SetSessionMods"}),
        (STARTER, "Mr2ServerStarter", "ServerReady", {"ApplicationBackendNetworkBlackboard.LocalServerReady"}),
    )
    for module, cls, name, checked in expected:
        if not checked <= inspect(selected[module], cls, {name})[name]:
            raise ValueError(f"Retail call relationships changed in {cls}.{name}")
    script = ScriptModule(selected[STARTER])
    def call(cls, name):
        return (13, script.foreign[cls, name])

    def setting(name):
        return (60, script.foreign["GameSessionUserSettings", name])

    app = [(8, 0), (4, 0), (13, script.globals["GetAppMode"]), (4, 0)]
    host = script.body("Mr2ServerStarter", "HostServer")
    save_source = app + [call("ApplicationMode", "GetSaveSystem"), (59, -5), (2, 0), (1, 1),
                         (7, -5), (4, 0), call("SaveSystem", "GetCurrentSave"), (59, -6)]
    if not has(host, save_source):
        raise ValueError("Could not identify the current save as the host world source")
    for field, source, arguments in (("mapName", "GetValidLevelToLoad", 2), ("worldId", "GetValidWorldId", 1)):
        source_to_field = [(7, -6), (7, -5), (4, arguments), call("SaveSystem", source), (7, -4), setting(field)]
        if not has(host, source_to_field):
            raise ValueError(f"Could not verify the save-derived {field} assignment")
    hard_mode = [(7, -6), (10, script.foreign["SaveObject", "isHardMode"]), (7, -4), setting("isHardMode")]
    if not has(host, hard_mode) or not has(host, [(5, 1), (7, -4), setting("isServer")]):
        raise ValueError("Server and hard-mode settings changed")
    continuation = script.body("Mr2ServerStarter", "ContinueHostServerAfterReping")
    start = [(7, 1), (1, 1), (1, 1)] + app + [call("ApplicationMode", "GetConnectFsm"),
                                               (4, 1), call("ConnectFsm", "PlayMultiplayer")]
    if not has(continuation, start):
        raise ValueError("Host startup continuation no longer submits its data to the multiplayer FSM")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial_pak", type=Path)
    args = parser.parse_args()
    with zipfile.ZipFile(args.initial_pak) as archive:
        for variant in ("release", "profile", "debug"):
            verify(archive.read(f"[ssl_cache]/initial_{variant}.sslbundle"))
            print(f"{variant}: matchmaking version, save-derived host world, FSM entry and ready checks passed")


if __name__ == "__main__":
    main()
