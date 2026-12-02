"""Verify how the retail game session supplies and retires its guest entity manager."""
import argparse
from pathlib import Path
import zipfile

from inspect_remote_truck import inspect
from inspect_truck_pose_paths import ScriptModule, fields, has, modules


SESSION = "game.game_modes.game_session"
CLIENT = "network.mr_net_debug_client"
MANAGER = "network.mr_net_entity_manager"


def verify(bundle):
    targets = {name: raw for name, raw in modules(bundle) if name in (SESSION, CLIENT, MANAGER)}
    session = ScriptModule(targets[SESSION])
    client = ScriptModule(targets[CLIENT])
    members = session.members["GameSession"]
    owner = (10, members["host"][2])
    entity_manager = (10, members["netEntityManager"][2])
    local_client = (10, members["client"][2])

    def call(method):
        return (13, session.foreign["MrNetworkConnectionManager", method])

    dispatch = session.foreign["MrNetDebugClient", "Init"]
    create_client = [
        (7, 0), entity_manager, (1, 1), (7, 0), owner, (4, 0), call("GetReplicationProtocol"),
        (1, 1), (7, 0), owner, (4, 0), call("GetMrNetGameClient"), (7, 0), owner,
        (7, 0), local_client, (4, 4), (13, dispatch),
    ]
    if not has(session.body("GameSession", "CreateClient"), create_client):
        raise ValueError("Client construction no longer uses the same session-owned inputs")
    if session.body("GameSession", "GetMrNetEntityManager") != [(7, 0), entity_manager, (18, 1)]:
        raise ValueError("Session manager accessor changed")

    rows = client.members["MrNetDebugClient"]
    init = client.methods[rows["Init"][4]]
    params = [client.strings[dict(fields(raw))[1]] for kind, raw in fields(init[2]) if kind == 2]
    if params != ["connectionManager", "client", "replication", "netEntityManager"]:
        raise ValueError("Client initializer signature changed")
    for index, name in enumerate(params, 1):
        if not has(client.body("MrNetDebugClient", "Init"), [(7, index), (7, 0), (60, rows[name][2])]):
            raise ValueError(f"Client initializer no longer stores {name}")

    expected = {
        "CreateMultiplayer": {"MrNetEntityManager.Init", "MrNetEntityManager.SetActiveRegion", "GameSession.CreateClient"},
        "NetPrepareToLeave": {"MrNetEntityManager.SafeDisableSpawnAndUnloadEntities", "MrNetDebugClient.ReleaseTruck"},
        "NetDeleteDisconnectedUserTrucks": {"MrNetEntityManager.UnloadAndReleaseEntitiesOwnedByUser",
                                           "MrNetworkConnectionManager.GetNetId"},
        "NetTermConnection": {"GameSession.TermClient", "GameSession.TermServer"},
        "TermClient": {"MrNetDebugClient.Term"},
    }
    edges = inspect(targets[SESSION], "GameSession", set(expected))
    for method, checked in expected.items():
        if not checked <= edges[method]:
            raise ValueError(f"Lifecycle edges changed in {method}")
    removal = inspect(targets[MANAGER], "MrNetEntityManager", {"UnloadAndReleaseEntitiesOwnedByUser"})
    if "MrNetEntityManager.UnloadEnity" not in removal["UnloadAndReleaseEntitiesOwnedByUser"]:
        raise ValueError("Per-owner unload changed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial_pak", type=Path)
    args = parser.parse_args()
    with zipfile.ZipFile(args.initial_pak) as archive:
        for variant in ("release", "profile", "debug"):
            verify(archive.read(f"[ssl_cache]/initial_{variant}.sslbundle"))
            print(f"{variant}: guest client inputs, manager identity and teardown paths verified")


if __name__ == "__main__":
    main()
