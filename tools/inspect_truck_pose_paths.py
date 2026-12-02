"""Verify how the stock scripts place a new truck and apply its chassis calibration."""
import argparse
from pathlib import Path
import zipfile

from inspect_remote_truck import inspect
from inspect_truck_scripts import fields, modules


class ScriptModule:
    def __init__(self, data):
        records = list(fields(data))
        self.strings = [v.decode() for k, v in records if k == 6]
        self.types = [dict(fields(v)) for k, v in records if k == 5]
        self.methods = [dict(fields(v)) for k, v in records if k == 8]
        self.members = {}
        for kind, value in records:
            if kind == 7:
                cls = list(fields(value))
                self.members[self.strings[dict(cls)[1]]] = {
                    self.strings[row[1]]: row for k, raw in cls if k == 3 for row in [dict(fields(raw))]}
        catalog = list(fields(next(v for k, v in records if k == 4)))
        imports = [self.strings[dict(fields(v))[1]] for k, v in catalog if k == 1]
        self.globals = {}
        self.foreign = {}
        for kind, value in catalog:
            row = dict(fields(value))
            if kind == 2:
                self.globals[self.strings[row[1]]] = row[3]
            if kind == 4:
                typ = self.types[row[3]]
                if typ[1] == 4:
                    owner = imports[dict(fields(typ[9]))[1]]
                    self.foreign[owner, self.strings[row[2]]] = row[4]

    def body(self, owner, name):
        method = self.methods[self.members[owner][name][4]]
        if self.strings[dict(fields(method[2]))[1]] != name:
            raise ValueError(f"Class/method mismatch for {owner}.{name}")
        return [(w & 255, (w - 0x80000000) >> 8) for k, w in fields(method[5]) if k == 1]


def has(ops, sequence):
    return any(ops[i:i+len(sequence)] == sequence for i in range(len(ops)))


def check(bundle):
    entity = "NetTruckEntity"
    session = "game.game_modes.game_session"
    net = "network.mr_net_truck"
    client = "network.mr_net_debug_client"
    native = "network.mr_native_network"
    absolute = "ForceMoveTruckKeepingWheelsHeight"
    sites = set()
    selected = {}
    native_signature = None
    for name, raw in modules(bundle):
        if name in (net, client, session, native):
            selected[name] = raw
        if absolute.encode() not in raw:
            continue
        mod = ScriptModule(raw)
        for method in mod.methods:
            header = list(fields(method[2]))
            method_name = mod.strings[dict(header)[1]]
            if method_name == absolute:
                native_signature = (name, method.get(3), 5 in method,
                                    [mod.strings[dict(fields(v))[1]] for k, v in header if k == 2])
            if absolute in mod.globals and 5 in method:
                ops = [(w & 255, (w - 0x80000000) >> 8) for k, w in fields(method[5]) if k == 1]
                if has(ops, [(8, 0), (4, 2), (13, mod.globals[absolute])]):
                    sites.add((name, method_name))
    if native_signature != ("game.truck", 1, False, ["truck", "transform"]):
        raise ValueError("Native declaration changed")
    if sites != {(net, "Load"), ("game.level_states_controller", "GatewayLogic")}:
        raise ValueError("Absolute movement call sites changed")
    mod = ScriptModule(selected[net])
    members = {name: row[2] for name, row in mod.members[entity].items()}
    controller = mod.members["TruckController"]
    init = mod.body(entity, "Init")
    relative = members["chassisToTruckTransform"]
    setter = [(7, 0), (10, members["controller"]), (4, 1), (13, controller["SetChassisToTruckTransform"][2])]
    calibration = [(7, 1), (4, 0), (13, mod.foreign["Truck", "GetChassisWorldTransformValue"]),
                   (8, 0), (4, 1), (13, mod.globals["Transform3dInvert"]), (1, 1), (7, 1), (4, 0),
                   (13, mod.foreign["Truck", "GetTransformValue"]), (8, 0), (4, 2),
                   (13, mod.globals["Transform3dMultiply"]), (7, 0), (60, relative)]
    if not has(init, calibration) or not has(init, [(7, 0), (10, relative)] + setter):
        raise ValueError("Relative chassis calibration changed")
    updated = mod.body(entity, "OnChassisToTruckTransformUpdated")
    if not has(updated, [(7, 1), (7, 0), (60, relative), (2, 0), (1, 1), (7, 1)] + setter):
        raise ValueError("Updated calibration is no longer stored and forwarded")
    desc = mod.body(entity, "InitWithDescAndTransform")
    for argument, member in ((1, "desc"), (2, "ownerPeerId"), (3, "transformRef")):
        if not has(desc, [(7, argument), (7, 0), (60, members[member])]):
            raise ValueError(f"Spawn initializer no longer assigns {member}")
    load = mod.body(entity, "Load")
    def assigned(sequence):
        return {load[i+len(sequence)][1] for i in range(len(load)-len(sequence))
                if load[i:i+len(sequence)] == sequence and load[i+len(sequence)][0] == 59}
    trucks = assigned([(7, 0), (10, members["trucksManager"]), (4, 2), (13, mod.foreign["TrucksManager", "CreateTruck"])])
    trucks &= assigned([(7, 0), (10, members["trucksManager"]), (4, 4), (13, mod.foreign["TrucksManager", "CreateTruckFromLevelData"])])
    poses = assigned([(7, 0), (10, members["transformRef"])])
    poses &= assigned([(7, 0), (10, members["controller"]), (4, 0), (13, controller["GetTransformValue"][2])])
    if not any(has(load, [(7, pose), (7, truck), (8, 0), (4, 2), (13, mod.globals[absolute])])
               for pose in poses for truck in trucks if pose != truck):
        raise ValueError("Factory result and placement transform no longer reach absolute movement together")
    for method in ("FinishReviveInCoop", "AddSavedTrucksToNetEntityManager"):
        if "MrNetDebugClient.MakeTruckDescAsShared" not in inspect(selected[session], "GameSession", {method})[method]:
            raise ValueError("Missing game-session path to shared truck construction")
    factory = ScriptModule(selected[client])
    owner = "MrNetDebugClient"
    local = factory.members[owner]
    share = factory.body(owner, "MakeTruckDescAsShared")
    create = [(7, 0), (4, 4), (13, local["CreateNetTruckFromTruckDesc"][2])]
    # The four-argument creation result is saved to a local. The same object
    # is the first argument to AddEntity (VM arguments are pushed in reverse).
    registration = [(7, 0), (10, local["replication"][2]), (10, factory.foreign["MrNetProtocolReplication", "spawn"]),
                    (4, 4), (13, factory.foreign["MrNetReplicationSpawnPolicy", "AddEntity"])]
    if not any(share[i:i+3] == create and share[i+3][0] == 59
               and has(share[i+4:], [(7, share[i+3][1])] + registration) for i in range(len(share)-3)):
        raise ValueError("New NetTruckEntity no longer flows into replication.spawn.AddEntity")
    policy = ScriptModule(selected[native])
    method = policy.methods[policy.members["MrNetReplicationSpawnPolicy"]["AddEntity"][4]]
    args = [policy.strings[dict(fields(v))[1]] for k, v in fields(method[2]) if k == 2]
    if method.get(3) != 1 or 5 in method or args != ["entity", "desiredType", "isShared", "exclusive"]:
        raise ValueError("Replication admission declaration changed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial_pak", type=Path)
    with zipfile.ZipFile(parser.parse_args().initial_pak) as archive:
        for variant in ("release", "profile", "debug"):
            check(archive.read(f"[ssl_cache]/initial_{variant}.sslbundle"))
            print(f"{variant}: shared entity reaches spawn policy; factory truck and world pose reach "
                  "native placement; chassis calibration verified separately")
