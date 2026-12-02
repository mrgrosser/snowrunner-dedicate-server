"""Verify how the retail game session supplies and retires its guest entity manager."""
import argparse
from pathlib import Path
import zipfile

from inspect_remote_truck import inspect
from inspect_truck_pose_paths import ScriptModule, fields, has, modules


SESSION = "game.game_modes.game_session"
CLIENT = "network.mr_net_debug_client"
MANAGER = "network.mr_net_entity_manager"
CONNECTION = "network.mr_network_connection_manager"
NATIVE = "network.mr_native_network"
TRUCK = "network.mr_net_truck"


def verify_construction(raw):
    module = ScriptModule(raw)
    records = list(fields(raw))
    catalog = next(value for tag, value in records if tag == 4)
    imports = [module.strings[dict(fields(value))[1]] for tag, value in fields(catalog) if tag == 1]
    cls = next(dict(fields(value)) for tag, value in records if tag == 7
               and module.strings[dict(fields(value))[1]] == "MrNetworkConnectionManager")
    method = [value for tag, value in records if tag == 8][cls[6]]
    body = dict(fields(method))
    if module.strings[dict(fields(body[2]))[1]] != "__initializer":
        raise ValueError("Connection manager has a different class initializer")
    constants = [dict(fields(value)) for tag, value in fields(method) if tag == 4]
    ops = [(word & 255, (word - 0x80000000) >> 8) for tag, word in fields(body[5]) if tag == 1]
    members = module.members["MrNetworkConnectionManager"]
    for field, expected in (("clientProtocol", "MrNetGameClient"), ("replication", "MrNetProtocolReplication")):
        type_id = dict(fields(members[field][8]))[1]
        typ = module.types[type_id]
        if typ[1] != 4 or imports[dict(fields(typ[9]))[1]] != expected:
            raise ValueError(f"Unexpected declared type for {field}")
        matches = [i for i, row in enumerate(constants) if row.get(1) == 5 and row[6] == type_id]
        if len(matches) != 1:
            raise ValueError(f"Missing unique initializer type constant for {field}")
        index = matches[0]
        ctor = [(57, index), (4, 0), (58, index), (7, 0), (60, members[field][2])]
        if not has(ops, ctor):
            raise ValueError(f"Could not verify typed construction and storage of {field}")


def verify_entity_protocol(raw):
    truck = ScriptModule(raw)
    owner = "NetTruckEntity"
    token = (10, truck.members[owner]["syncToken"][2])
    read_protocol = [(7, 0), token, (4, 0), (13, truck.foreign["NetToken", "GetReplication"])]
    target = truck.foreign["MrNetProtocolReplication", "SetEntityIsPrioritySend"]
    if not has(truck.body(owner, "SetPrioritySend"), read_protocol + [(4, 2), (13, target)]):
        raise ValueError("Truck priority no longer dispatches through its own token's protocol")


def verify_protocols(targets, client):
    verify_construction(targets[CONNECTION])
    verify_entity_protocol(targets[TRUCK])
    connection = ScriptModule(targets[CONNECTION])
    owner = "MrNetworkConnectionManager"
    member = connection.members[owner]
    init = connection.body(owner, "Init")
    host = (10, member["host"][2])
    protocol = (10, member["clientProtocol"][2])
    replication = (10, member["replication"][2])
    add = (13, connection.foreign["MrNetHost", "AddProtocol"])
    for item in (protocol, replication):
        if not has(init, [(7, 0), item, (7, 0), host, (4, 1), add]):
            raise ValueError("Host installation of a connection manager protocol changed")
    link = (13, connection.foreign["MrNetGameClient", "SetReplication"])
    if not has(init, [(7, 0), replication, (7, 0), protocol, (4, 1), link]):
        raise ValueError("Game client no longer receives the installed replication instance")
    if connection.body(owner, "GetReplicationProtocol") != [(7, 0), replication, (18, 1)]:
        raise ValueError("Connection manager replication accessor changed")
    clear = connection.body(owner, "ClearState")
    clear_call = (13, connection.foreign["MrNetProtocolReplication", "Clear"])
    if not has(clear, [(7, 0), replication, (4, 0), clear_call]) or (60, replication[1]) in clear:
        raise ValueError("ClearState no longer clears the retained replication instance in place")

    policy = "MrNetReplicationSpawnPolicy"
    native = ScriptModule(targets[NATIVE])
    policy_api = native.members[policy]
    events = {name for name, row in policy_api.items() if row[3] == 5}
    operations = {name for name, row in policy_api.items() if row[3] == 1}
    if events != {"OnSpawnAllowed", "OnAllInitialEntitiesSpawned"} or operations != {
        "AddEntity", "DestroyEntity", "NotifyReadyToSpawn"
    }:
        raise ValueError("Spawn policy's declared script surface changed")
    controller = "MrNetDebugClient"
    ready = [(7, 0), (10, client.members[controller]["replication"][2]),
             (10, client.foreign["MrNetProtocolReplication", "spawn"]), (4, 0),
             (13, client.foreign[policy, "NotifyReadyToSpawn"])]
    if not has(client.body(controller, "NotifyReadyToSpawn"), ready):
        raise ValueError("Client spawn readiness no longer reaches its own replication policy")


def verify(bundle):
    targets = {name: raw for name, raw in modules(bundle) if name in (SESSION, CLIENT, MANAGER, CONNECTION, NATIVE, TRUCK)}
    session = ScriptModule(targets[SESSION])
    client = ScriptModule(targets[CLIENT])
    verify_protocols(targets, client)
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
            print(f"{variant}: protocol installation, spawn readiness, guest inputs and teardown verified")


if __name__ == "__main__":
    main()
