"""Verify the stock script path that shares an existing truck and the stock creation filter."""
import argparse
from pathlib import Path
import zipfile

from inspect_remote_truck import inspect
from inspect_truck_pose_paths import ScriptModule, has
from inspect_truck_scripts import modules


def require(condition, description):
    if not condition:
        raise ValueError(description)


def check(bundle):
    client = "MrNetDebugClient"
    entity = "NetTruckEntity"
    assets = dict(modules(bundle))
    raw = assets["network.mr_net_debug_client"]
    m = ScriptModule(raw)
    slot = lambda name: m.members[client][name][2]
    truck_entity = m.foreign["Truck", "netEntity"]
    ensure = m.body(client, "EnsureHasNetEntity")
    missing = [(7,1),(10,truck_entity),(3,0),(48,7)]
    require(ensure[:5] == missing+[(22,len(ensure)-1)] and ensure[-1] == (19,4),
            "A truck with an assigned entity no longer returns directly")
    # First look up the supplied truck's global ID. Only the still-unbound
    # branch creates a new net entity. The other branch reattaches to it.
    require(has(ensure, [(7,1),(10,m.foreign["Truck","globalId"]),(7,0),(10,slot("netEntityManager")),
                         (4,1),(13,m.foreign["MrNetEntityManager","TryGetTruckNetEntityByGUID"]),
                         (7,1),(60,truck_entity)]), "Existing entity lookup changed")
    require(has(ensure, [(7,3),(7,2),(7,1),(7,0),(4,3),(13,slot("MakeLocalTruckAsShared"))]) and
            has(ensure, [(7,3),(7,2),(7,1),(7,1),(10,truck_entity),(4,3),
                         (13,m.foreign[entity,"ReAttachToTruck"])]), "Share/reattach receivers changed")
    again, = (i for i in range(5,len(ensure)) if ensure[i:i+4] == missing)
    op, found = ensure[again+4]
    require(op == 22 and ensure[again+5:found] == [(1,1),(7,3),(7,2),(7,1),(7,0),(4,3),
            (13,slot("MakeLocalTruckAsShared")),(2,0),(26,len(ensure)-1)] and
            ensure[found:-1] == [(1,1),(7,3),(7,2),(7,1),(7,1),(10,truck_entity),(4,3),
            (13,m.foreign[entity,"ReAttachToTruck"]),(2,0)], "Found and missing lookup branches changed")

    net = ScriptModule(assets["network.mr_net_truck"])
    reattach = net.body(entity,"ReAttachToTruck")
    require(has(reattach,[(5,0),(1,1),(7,1),(4,0),(13,net.foreign["Truck","CreateDesc"]),
                          (7,1),(7,0),(4,3),(13,net.members[entity]["Init"][2]),(2,0),
                          (5,1),(7,0),(60,net.members[entity]["isActive"][2])]),
            "Existing entity no longer initializes from the same truck and its description")

    session = ScriptModule(assets["game.game_modes.game_session"])
    client_field = session.members["GameSession"]["client"][2]
    saved = session.body("GameSession","AddSavedTrucksToNetEntityManager")
    def saved_calls(method, arguments):
        call = [(7,0),(10,client_field),(4,arguments),(13,session.foreign[client,method])]
        return sum(saved[i:i+len(call)] == call for i in range(len(saved)))
    require(saved_calls("MakeTruckDescAsShared",4) == 2 and saved_calls("MakeTruckLevelDataAsShared",2) == 1,
            "Saved entry sharing through the session client changed")
    level = m.body(client,"MakeTruckLevelDataAsShared")
    require(has(level,[(7,2),(7,1),(7,0),(4,2),(13,slot("CreateNetTruckFromTruckLevelData")),(59,-1)]),
            "Saved level sharing no longer uses the level-data factory")
    factory = m.body(client,"CreateNetTruckFromTruckLevelData")
    require(has(factory,[(7,2),(1,1),(7,0),(10,slot("connectionManager")),(4,0),
                         (13,m.foreign["MrNetworkConnectionManager","GetNetId"]),(7,1),(7,-1),(4,3),
                         (13,m.foreign[entity,"InitWithLevelData"])]), "Saved level entry initialization changed")

    create = m.body(client, "CreateNetTruckFromTruck")
    require(has(create, [(7,0),(10,slot("connectionManager")),(4,0),
                         (13,m.foreign["MrNetworkConnectionManager","GetNetId"]),(7,1),(7,-1),(4,4),
                         (13,m.foreign[entity,"InitWithTruck"])]), "Existing truck/peer did not reach initialization")
    require("MrNetEntityManager.AddNetEntityToLevelPool" in
            inspect(raw,client,{"CreateNetTruckFromTruck"})["CreateNetTruckFromTruck"],
            "Level-pool registration changed")
    share = m.body(client,"MakeLocalTruckAsShared")
    require(has(share, [(7,3),(7,2),(7,1),(7,0),(4,3),(13,slot("CreateNetTruckFromTruck")),(59,-1)]) and
            has(share, [(7,-1),(7,0),(10,slot("replication")),(10,m.foreign["MrNetProtocolReplication","spawn"]),
                        (4,4),(13,m.foreign["MrNetReplicationSpawnPolicy","AddEntity"])]), "Spawn-policy subject changed")
    require(has(share,[(7,-1),(7,1),(60,truck_entity)]), "Original truck association changed")
    require(has(net.body(entity,"InitWithTruck"),[(7,0),(7,1),(60,net.foreign["Truck","netEntity"])]),
            "Initializer stopped binding its own entity to the supplied truck")

    session = ScriptModule(assets["game.game_modes.game_session"])
    created = session.body("GameSession","HandleTruckCreated")
    trailer = [(7,1),(4,0),(13,session.foreign["Truck","IsTrailer"])]
    present = [(7,1),(4,0),(13,session.foreign["Truck","HasNetEntity"])]
    require(has(created, trailer + [(24,22),(2,0),(1,1)] + present +
                [(27,0),(22,29),(1,1),(7,1),(7,0),(4,1),
                 (13,session.members["GameSession"]["NetHandleTrailerCreated"][2])]),
            "Truck-created trailer filter changed")

    sites = set()
    for name, data in assets.items():
        if b"EnsureHasNetEntity" not in data and b"ClaimTruck" not in data:
            continue
        mod = ScriptModule(data)
        for cls, rows in mod.members.items():
            methods = {k for k,v in rows.items() if v[3]==2 and 5 in mod.methods[v[4]]}
            for caller, targets in inspect(data,cls,methods).items():
                for target in targets & {client+".EnsureHasNetEntity", client+".ClaimTruck"}:
                    sites.add((cls,caller,target.split(".")[-1]))
    require(sites == {("GameSession","NetHandleTrailerCreated","ClaimTruck"),
                      ("GameSession","NetHandleCurrentTruckChanged","ClaimTruck"),
                      ("LevelStatesController","ExitGarageWithTruck","ClaimTruck"),
                      ("LevelStatesController","GatewayLogic","EnsureHasNetEntity"),
                      (client,"ClaimTruck","EnsureHasNetEntity")}, "Review script callers before continuing")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial_pak",type=Path)
    with zipfile.ZipFile(parser.parse_args().initial_pak) as archive:
        for variant in ("release","profile","debug"):
            check(archive.read(f"[ssl_cache]/initial_{variant}.sslbundle"))
            print(f"{variant}: saved records, GUID lookup, same-truck reattachment, creation and trailer gate verified")
