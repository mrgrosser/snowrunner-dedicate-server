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
    # First look up the supplied truck's global ID. Only the still-unbound
    # branch creates a new net entity. The other branch reattaches to it.
    require(has(ensure, [(7,1),(10,m.foreign["Truck","globalId"]),(7,0),(10,slot("netEntityManager")),
                         (4,1),(13,m.foreign["MrNetEntityManager","TryGetTruckNetEntityByGUID"]),
                         (7,1),(60,truck_entity)]), "Existing entity lookup changed")
    require(has(ensure, [(7,3),(7,2),(7,1),(7,0),(4,3),(13,slot("MakeLocalTruckAsShared"))]) and
            has(ensure, [(7,3),(7,2),(7,1),(7,1),(10,truck_entity),(4,3),
                         (13,m.foreign[entity,"ReAttachToTruck"])]), "Share/reattach receivers changed")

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
    net = ScriptModule(assets["network.mr_net_truck"])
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
            print(f"{variant}: existing truck, peer ID and spawn policy verified; normal creation gates on trailer")
