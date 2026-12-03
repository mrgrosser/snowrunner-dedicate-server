"""Check concrete script class construction before multiplayer entity registration."""
import argparse
from pathlib import Path
import zipfile

from inspect_truck_pose_paths import ScriptModule, fields, has, modules


def verify_class_annotations(assets):
    marked = set()
    control = None
    for module_name, raw in assets.items():
        if b"net_entity" not in raw and module_name != "game.truck_manager.trucks_manager":
            continue
        records = list(fields(raw))
        strings = [v.decode() for k, v in records if k == 6]
        methods = [dict(fields(v)) for k, v in records if k == 8]
        for tag, value in records:
            if tag != 7:
                continue
            cls = list(fields(value))
            name = strings[dict(cls)[1]]
            annotations = [list(fields(annotation)) for k, item in cls if k == 9
                           for kind, annotation in fields(item) if kind == 1]
            names = {strings[dict(entry)[1]] for entry in annotations}
            if name == "TrucksManager" and module_name == "game.truck_manager.trucks_manager":
                control = names
            if "net_entity" not in names:
                continue
            if not any(entry == [(1, strings.index("net_entity"))] for entry in annotations):
                raise ValueError("Network class annotation now has arguments")
            marked.add((module_name, name))
            if name in ("NetTruckEntity", "NetPhysicsEntity"):
                constructor = methods[dict(cls)[5]]
                if strings[dict(fields(constructor[2]))[1]] != name or 5 not in constructor:
                    raise ValueError("Network class record no longer references its own compiled constructor")
    expected = {("network.mr_net_truck", "NetEntity"), ("network.mr_net_truck", "NetTruckEntity"),
                ("game.physics", "NetPhysicsEntity"), ("game.game_modes.net_truck_effects_entity", "NetTruckEffectsEntity")}
    if marked != expected or control != {"brand"}:
        raise ValueError("Review changed network class declarations or local control")


def verify_receiver(raw):
    script = ScriptModule(raw)
    truck = "NetTruckEntity"
    members = script.members[truck]
    def annotations(row):
        return {script.strings[dict(fields(entry))[1]]:
                [list(fields(arg)) for key, arg in fields(entry) if key == 2]
                for kind, entry in fields(row[7]) if kind == 1}
    update = {"public": [], "net_update": [[(1, 1), (2, 0)]]}
    for name in ("ownerPeerId", "initialDesc", "transformRef", "truckCoopInfo", "chassisToTruckTransform"):
        if annotations(members[name]) != update:
            raise ValueError(f"Replication annotation changed for {name}")
    if (annotations(script.members["NetEntity"]["levelName"]) != update
            or annotations(members["syncToken"]) != {"public": [], "net_token": []}
            or any(annotations(members[name]) != {"public": []} for name in ("desc", "type", "globalId"))
            or annotations(members["controller"]) != {"public": [], "approximated": [], "net_update": [[(1, 1), (2, 1)]]}):
        raise ValueError("Token, local fields, level or controller annotations changed")
    slot = lambda name: members[name][2]
    call = lambda name: (13, slot(name))
    trailer = script.body(truck, "ReplicateTrailerAttachment")
    ref = (10, slot("trailerRef"))
    getter = (13, script.foreign["MrNetEntityRef", "GetEntity"])
    valid = (13, script.foreign["MrNetEntityRef", "IsValid"])
    if (trailer[15:19] != [(7, 0), ref, (4, 0), valid] or trailer[19][0] != 22
            or not 27 < trailer[19][1] < len(trailer)
            or trailer[20:27] != [(1, 1), (7, 0), ref, (4, 0), getter, (55, 0), (59, -1)]):
        raise ValueError("Typed entity reference guard or conversion changed")
    method_records = [v for k, v in fields(raw) if k == 8]
    trailer_method = method_records[members["ReplicateTrailerAttachment"][4]]
    constants = [dict(fields(v)) for k, v in fields(trailer_method) if k == 4]
    typ = script.types[constants[0][6]]
    classes = [script.strings[dict(fields(v))[1]] for k, v in fields(raw) if k == 7]
    if typ[1] != 1 or classes[typ[2]] != truck or not has(trailer, [(7, -1), (4, 0), call("IsLoaded"), (27, 0)]):
        raise ValueError("Reference no longer resolves to a truck checked for physical loading")
    current = (13, script.globals["GetCurrentGameSession"])
    constructor, = [method for method in script.methods if script.strings[dict(fields(method[2]))[1]] == truck]
    ops = [(word & 255, (word - 0x80000000) >> 8) for k, word in fields(constructor[5]) if k == 1]
    if ops[1:13] != [(8, 0), (4, 0), current, (3, 0), (48, 8), (22, 13), (1, 1), (7, 0),
                      (4, 0), call("InitWithGameSession"), (2, 0), (26, 45)]:
        raise ValueError("Review direct current-session initialization")
    if ops[32:44] != [(8, 0), (4, 0), (13, script.globals["GetAppMode"]), (4, 0),
                      (13, script.foreign["ApplicationMode", "GetMrNetworkConnectionManager"]),
                      (4, 0), (6, 2), (4, 0), (4, slot("InitWithGameSession")), (7, 0), (20, 3), (16, 4)]:
        raise ValueError("Review pending initialization on the connection manager")
    init = script.body(truck, "InitWithGameSession")
    session = slot("gameSession")
    manager = slot("netEntityManager")
    if not has(init, [current, (7, 0), (60, session), (2, 0), (1, 1), (7, 0), (10, session), (4, 0),
                      (13, script.foreign["GameSession", "GetMrNetEntityManager"]), (7, 0), (60, manager)]):
        raise ValueError("Stored manager no longer comes from the global current session")
    callbacks = [slot("OnSpawned"), slot("OnReplicated")]
    if not all(has(init, [(4, callback), (7, 0), (20, 2)]) for callback in callbacks) or not has(init, [
        (4, callbacks[-1]), (7, 0), (20, 2), (7, 0), (10, slot("syncToken")), (4, 5),
        (13, script.foreign["NetToken", "Subscribe"])
    ]):
        raise ValueError("Token callback subscription changed")
    if script.body(truck, "OnReplicated")[1:4] != [(7, 0), (4, 0), call("CheckDataAndFinishReplicationIfValid")]:
        raise ValueError("Token replication no longer checks constant fields first")
    if [v for op, v in script.body(truck, "OnSpawned") if op == 13] != [slot("SetPrioritySend"), slot("SubscribePhantom")]:
        raise ValueError("Spawn notification responsibilities changed")
    gate = script.body(truck, "CheckDataAndFinishReplicationIfValid")
    if not has(gate, [call("CheckAllConstantFieldsAreValid"), (22, 11), (1, 1), (7, 0), (4, 0), call("FinishReplication")]):
        raise ValueError("Replication completion no longer gated by field validity")
    if not has(gate, [(4, script.foreign["NetToken", "RequestConstantFields"]), (7, 0), (10, slot("syncToken")),
                      (20, 1), (4, 10000), (7, 0), (10, slot("scheduler")), (4, 2),
                      (13, script.foreign["AsyncScheduler", "Delay"])]):
        raise ValueError("Deferred token constant-data request changed")
    if not has(script.body(truck, "FinishReplication"), [(5, 1), (7, 0), (10, 4), (7, 0),
               (7, 0), (10, manager), (4, 3), (13, script.foreign["MrNetEntityManager", "AddNetEntityToLevelPool"])]):
        raise ValueError("Receiver no longer adds itself through the stored session manager")


def verify(bundle):
    assets = dict(modules(bundle))
    verify_class_annotations(assets)
    verify_receiver(assets["network.mr_net_truck"])
    raw = assets["network.mr_net_debug_client"]
    records = list(fields(raw))
    methods = [value for kind, value in records if kind == 8]
    catalog = next(value for kind, value in records if kind == 4)
    client = ScriptModule(raw)
    imports = [client.strings[dict(fields(value))[1]] for kind, value in fields(catalog) if kind == 1]
    owner = "MrNetDebugClient"
    rows = client.members[owner]
    for method, expected, initializer in (
        ("CreateNetTruckFromTruckDesc", "NetTruckEntity", "InitWithDescAndTransform"),
        ("MakeNetPhysicsEntityFromCargoData", "NetPhysicsEntity", "InitWithCargoData"),
    ):
        body = client.body(owner, method)
        constants = [dict(fields(v)) for k, v in fields(methods[rows[method][4]]) if k == 4]
        if body[2:7] != [(57, 0), (4, 0), (58, 0), (59, -1), (2, 0)] or constants[0][1] != 5:
            raise ValueError("Script construction sequence changed")
        typ = client.types[constants[0][6]]
        if typ[1] != 4 or imports[dict(fields(typ[9]))[1]] != expected:
            raise ValueError("Constructor references a different imported class")
        init = [(7, -1), (4, 5), (13, client.foreign[expected, initializer])]
        pool = [(7, -1), (7, 0), (10, rows["netEntityManager"][2]), (4, 3),
                (13, client.foreign["MrNetEntityManager", "AddNetEntityToLevelPool"])]
        if not has(body, init) or not has(body, pool) or body.index(init[-1]) >= body.index(pool[-1]):
            raise ValueError("New entity not initialized then submitted to its level pool")
    native = ScriptModule(assets["network.mr_native_network"])
    if set(native.members["MrNetEntityType"]) != {"Inactive", "Tracked"}:
        raise ValueError("Review the stock replication policy enum")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial_pak", type=Path)
    with zipfile.ZipFile(parser.parse_args().initial_pak) as archive:
        for variant in ("release", "profile", "debug"):
            verify(archive.read(f"[ssl_cache]/initial_{variant}.sslbundle"))
            print(f"{variant}: concrete truck and cargo constructor types and pool registration verified")
