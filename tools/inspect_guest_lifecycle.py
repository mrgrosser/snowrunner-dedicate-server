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
    # Peer identities belong to this connection's current node table and expire
    # with the connection. A durable save or project vehicle ID cannot supply one.
    nodes = (10, member["nodes"][2])
    current_id = member["currentNodeId"][2]
    if connection.body(owner, "GetNetId") != [(7, 0), (10, current_id), (18, 1)]:
        raise ValueError("Local network identity accessor changed")
    joined = connection.body(owner, "HandleNodeConnected")
    left = connection.body(owner, "HandleNodeDisconnected")
    reset = connection.body(owner, "ClearState")
    if (not has(joined, [(7, 1), (7, 0), nodes, (66, 0)]) or
            not has(left, [(7, 0), nodes, (4, 1), (13, connection.foreign["array", "Remove"])]) or
            not has(reset, [(7, 0), nodes, (4, 0), (13, connection.foreign["array", "Clear"])]) or
            not has(reset, [(4, -1), (7, 0), (60, current_id)])):
        raise ValueError("Connection-scoped node admission, departure or identity reset changed")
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


def verify_readiness(raw_client, raw_session, client, session):
    owner = "MrNetDebugClient"
    rows = client.members[owner]
    session_rows = session.members["GameSession"]
    guest = (10, session_rows["client"][2])
    accept_events = (13, session.foreign["MrNetworkConnectionManager", "SetIgnoreReplicationEvents"])
    notify = (13, session.foreign[owner, "NotifyReadyToSpawn"])
    enable_then_notify = [(5, 0), (7, 0), (10, session_rows["host"][2]), (4, 1), accept_events,
                          (2, 0), (1, 1), (7, 0), guest, (4, 0), notify]
    session_init = session.body("GameSession", "Init")
    if not has(session_init, enable_then_notify):
        raise ValueError("Session startup no longer accepts replication immediately before notification")
    declaration = session.methods[session_rows["Init"][4]]
    parameter_type = dict(fields(session.types[declaration[1]][4]))[2]
    class_record = [value for tag, value in fields(raw_session) if tag == 7][session.types[parameter_type][2]]
    if session.strings[dict(fields(class_record))[1]] != "GameSessionInitialData":
        raise ValueError("Session startup parameter changed type")
    member = session.members["GameSessionInitialData"]["multiplayerData"][2]
    start = next(i for i in range(len(session_init)) if session_init[i:i+len(enable_then_notify)] == enable_then_notify)
    guard = session_init[start-9:start-2]
    branch = session_init[start-2]
    if (guard != [(7, 1), (10, member), (59, -5), (2, 0), (7, -5), (3, 0), (48, 8)]
            or branch[0] != 22 or branch[1] <= start + len(enable_then_notify)):
        raise ValueError("Readiness no longer requires non-null multiplayer initial data")
    policy = "MrNetReplicationSpawnPolicy"
    spawn = (10, client.foreign["MrNetProtocolReplication", "spawn"])
    sent = rows["spawned"][2]
    expected = [(7, 0), (10, sent), (22, 4), (19, 1), (1, 1), (7, 0), (10, rows["replication"][2]),
                spawn, (4, 0), (13, client.foreign[policy, "NotifyReadyToSpawn"]), (2, 0),
                (5, 1), (7, 0), (60, sent), (2, 0), (19, 1)]
    if client.body(owner, "NotifyReadyToSpawn") != expected:
        raise ValueError("One-shot readiness declaration changed")
    method_index = rows["Init"][4]
    method = [value for tag, value in fields(raw_client) if tag == 8][method_index]
    constants = [dict(fields(value)) for tag, value in fields(method) if tag == 4]
    bindings = (
        ("OnSpawnAllowed", "HandleSpawnAllowed", "isSpawnAllowed", "IsSpawnAllowed"),
        ("OnAllInitialEntitiesSpawned", "HandleAllInitialEntitiesReplicated",
         "areInitialEntitiesLoaded", "AreInitialEntitiesLoaded"),
    )
    for event, handler, flag, getter in bindings:
        event_slot = client.foreign[policy, event]
        matches = [i for i, value in enumerate(constants) if value == {1: 1, 2: event_slot}]
        if len(matches) != 1:
            raise ValueError(f"Cannot resolve {event} binding")
        binding = [(7, 3), spawn, (4, 0), (6, 3), (4, 0), (4, rows[handler][2]),
                   (7, 0), (20, 6), (16, matches[0])]
        if not has(client.body(owner, "Init"), binding):
            raise ValueError(f"Client no longer subscribes {handler} to the supplied policy's {event}")
        if (not has(client.body(owner, handler), [(5, 1), (7, 0), (60, rows[flag][2])])
                or client.body(owner, getter) != [(7, 0), (10, rows[flag][2]), (18, 1)]):
            raise ValueError(f"Readiness flag or getter changed for {event}")
    completed = (13, session.foreign[owner, "AreInitialEntitiesLoaded"])
    wait = [(7, 0), guest, (3, 0), (48, 8), (24, 12), (2, 0),
            (1, 1), (7, 0), guest, (4, 0), completed, (27, 0), (18, 1)]
    if session.body("GameSession", "IsLoadingScreenNeedToWaitForNetwork") != wait:
        raise ValueError("Loading predicate changed")


def verify(bundle):
    targets = {name: raw for name, raw in modules(bundle) if name in (SESSION, CLIENT, MANAGER, CONNECTION, NATIVE, TRUCK)}
    session = ScriptModule(targets[SESSION])
    client = ScriptModule(targets[CLIENT])
    verify_readiness(targets[CLIENT], targets[SESSION], client, session)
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
