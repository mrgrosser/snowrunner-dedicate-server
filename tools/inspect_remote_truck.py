"""Resolve retail network truck script calls using their class and receiver types."""
import argparse
from collections import defaultdict
from pathlib import Path
import zipfile

from inspect_truck_scripts import fields, modules


ENTITY = "NetTruckEntity"
METHODS = {"OnSpawned", "OnReplicated", "CheckDataAndFinishReplicationIfValid", "FinishReplication",
           "Load", "Unload", "Init", "OnChassisToTruckTransformUpdated"}


def inspect(data, entity=ENTITY, methods_of_interest=METHODS):
    records = list(fields(data))
    strings = [v.decode() for k, v in records if k == 6]
    types = [dict(fields(v)) for k, v in records if k == 5]
    methods = [list(fields(v)) for k, v in records if k == 8]
    classes = [list(fields(v)) for k, v in records if k == 7]
    imports = list(fields(next(v for k, v in records if k == 4)))
    imported_types = [strings[dict(fields(v))[1]] for k, v in imports if k == 1]
    members = {}
    for cls in classes:
        name = strings[dict(cls)[1]]
        members[name] = {row[2]: row for k, raw in cls if k == 3 for row in [dict(fields(raw))]}

    foreign = defaultdict(dict)
    for k, raw in imports:
        if k == 4:
            row = dict(fields(raw))
            foreign[row[3]][row[4]] = strings[row[2]]

    def receiver_member(row, slot):
        if row[3] == 4:
            type_id = row[4]
        elif row[3] == 5 and 8 in row:
            type_id = dict(fields(row[8]))[1]
        else:
            return None
        typ = types[type_id]
        if typ[1] == 1:
            owner = strings[dict(classes[typ[2]])[1]]
            item = members[owner].get(slot)
            if item and item[3] in (1, 2):
                return owner + "." + strings[item[1]]
        if typ[1] == 4 and slot in foreign[type_id]:
            owner = imported_types[dict(fields(typ[9]))[1]]
            return owner + "." + foreign[type_id][slot]
        return None

    calls = {}
    for row in members[entity].values():
        name = strings[row[1]]
        if name not in methods_of_interest or row[3] != 2:
            continue
        method_record = methods[row[4]]
        body = dict(method_record)
        if strings[dict(fields(body[2]))[1]] != name:
            raise ValueError("Class and method records disagree")
        ops = [(word & 255, (word - 0x80000000) >> 8) for tag, word in fields(body[5]) if tag == 1]
        edges = set()
        constants = [dict(fields(raw)) for tag, raw in method_record if tag == 4]
        local_types = {}
        for i in range(2, len(ops)):
            op, slot = ops[i]
            if op == 59:  # Store to local. Track only an immediately preceding checked type conversion.
                local_types.pop(slot, None)
                prev_op, prev_slot = ops[i-1]
                if prev_op == 55 and 0 <= prev_slot < len(constants):
                    const = constants[prev_slot]
                    if const[1] == 5 and 6 in const and types[const[6]][1] == 4:
                        local_types[slot] = const[6]
            if op != 13 or ops[i-1][0] != 4:
                continue
            if ops[i-2] == (7, 0) and slot in members[entity]:
                target = members[entity][slot]
                if target[3] in (1, 2):
                    edges.add(entity + "." + strings[target[1]])
            elif i >= 3 and ops[i-3] == (7, 0) and ops[i-2][0] == 10:
                member = members[entity].get(ops[i-2][1])
                target = receiver_member(member, slot) if member else None
                if target:
                    edges.add(target)
            elif ops[i-2][0] == 7 and ops[i-2][1] in local_types:
                typ = local_types[ops[i-2][1]]
                if slot in foreign[typ]:
                    owner = imported_types[dict(fields(types[typ][9]))[1]]
                    edges.add(owner + "." + foreign[typ][slot])
        calls[name] = edges
    return calls


def check_tracking(data):
    records = list(fields(data))
    strings = [v.decode() for k, v in records if k == 6]
    classes = [list(fields(v)) for k, v in records if k == 7]
    cls = next(c for c in classes if strings[dict(c)[1]] == "TruckTrackingController")
    local = {strings[row[1]]: row for k, value in cls if k == 3 for row in [dict(fields(value))]}
    imports = list(fields(next(v for k, v in records if k == 4)))
    imported_types = [strings[dict(fields(v))[1]] for k, v in imports if k == 1]
    types = [dict(fields(v)) for k, v in records if k == 5]
    slots = {}
    for k, raw in imports:
        if k == 4:
            row = dict(fields(raw))
            typ = types[row[3]]
            if typ[1] == 4:
                owner = imported_types[dict(fields(typ[9]))[1]]
                slots[owner, strings[row[2]]] = row[4]
    method = [dict(fields(v)) for k, v in records if k == 8][local["UpdateTrackingState"][4]]
    ops = [(word & 255, (word - 0x80000000) >> 8) for tag, word in fields(method[5]) if tag == 1]
    getter = [(7, 0), (4, 0), (13, local["IsRemotelyTracked"][2])]
    for i in range(len(ops) - len(getter)):
        assign = ops[i+3]
        if ops[i:i+3] != getter or assign[0] != 59:
            continue
        control = [(7, assign[1]), (7, 0), (10, local["netTruck"][2]),
                   (10, slots["NetTruckEntity", "controller"]), (4, 1),
                   (13, slots["TruckController", "SetAsRemotelyControlled"])]
        for j in range(i + 4, len(ops)):
            if ops[j] == assign:
                break
            if ops[j:j+len(control)] == control:
                return
    raise ValueError("Could not trace remote tracking result to the controller argument")


def check_blueprint_event(data):
    records = list(fields(data))
    strings = [v.decode() for k, v in records if k == 6]
    imports = list(fields(next(v for k, v in records if k == 4)))
    by_name = {strings[row[2]]: row[4] for k, v in imports if k == 4 for row in [dict(fields(v))]}
    sequence = [(7, 0), (4, 0), (13, by_name["GetBlueprint"]), (4, 1), (13, by_name["TriggerBlueprintEvent"])]
    for k, value in records:
        if k == 8:
            method = dict(fields(value))
            if strings[dict(fields(method[2]))[1]] != "TriggerBlueprintEvent":
                continue
            ops = [(w & 255, (w - 0x80000000) >> 8) for tag, w in fields(method[5]) if tag == 1]
            if any(ops[i:i+len(sequence)] == sequence for i in range(len(ops))):
                return
    raise ValueError("Blueprint event dispatcher no longer uses the node's own blueprint")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("initial_pak", type=Path)
    args = cli.parse_args()
    required = {
        "OnReplicated": {ENTITY + ".CheckDataAndFinishReplicationIfValid"},
        "CheckDataAndFinishReplicationIfValid": {ENTITY + ".FinishReplication",
                                                ENTITY + ".CheckAllConstantFieldsAreValid"},
        "Load": {"TrucksManager.CreateTruck", "TrucksManager.CreateTruckFromLevelData", ENTITY + ".Init"},
        "Init": {"TruckController.Init", "TruckController.SetChassisToTruckTransform"},
        "OnChassisToTruckTransformUpdated": {"TruckController.SetChassisToTruckTransform"},
        "FinishReplication": {"TruckController.SetChassisToTruckTransform", "MrNetEntityManager.AddNetEntityToLevelPool"},
        "Unload": {"TruckController.Term", "TruckController.RecordState", "TrucksManager.DestroyTruck"},
    }
    manager = "MrNetEntityManager"
    manager_edges = {
        "AddNetEntityToLevelPool": {manager + ".CheckIsStillLoadingCurrentRegion", manager + ".LoadEntity"},
        "LoadEntity": {ENTITY + ".Load", "NetPhysicsEntity.Load"},
        "EnableSpawnAndLoadEntities": {manager + ".LoadEntitiesForLevel", manager + ".StartLoadEntitiesAsync"},
        "RequestTruckOwnership": {manager + ".TryGetTruckNetEntityByGUID", "TruckOwnershipSyncObject.RequestOwnershipFromMaster"},
    }
    with zipfile.ZipFile(args.initial_pak) as pak:
        for variant in ("release", "profile", "debug"):
            bundle = pak.read(f"[ssl_cache]/initial_{variant}.sslbundle")
            trigger = "extensions.blueprints.flow.blueprint_node_trigger_custom_event"
            selected = {}
            event_modules = set()
            for name, data in modules(bundle):
                if name in {trigger, "network.mr_net_truck", "network.truck_tracking_controller", "network.mr_net_entity_manager"}:
                    selected[name] = data
                if b"TriggerBlueprintEvent" in data and any(k == 6 and v == b"TriggerBlueprintEvent" for k,v in fields(data)):
                    event_modules.add(name)
            check_blueprint_event(selected[trigger])
            found = inspect(selected["network.mr_net_truck"])
            found.update(inspect(selected["network.mr_net_entity_manager"], manager, manager_edges))
            check_tracking(selected["network.truck_tracking_controller"])
            expected_calls = required | manager_edges
            for method, expected in expected_calls.items():
                missing = expected - found.get(method, set())
                if missing:
                    raise ValueError(f"{variant}: missing expected {method} calls {sorted(missing)}")
            if variant == "release":
                for name, edges in sorted(found.items()):
                    print(name, "->", ", ".join(sorted(edges)))
            print(f"{variant}: verified {sum(map(len, expected_calls.values()))} typed call edges "
                  "and tracking-to-controller argument")
            print(f"{variant}: blueprint event named in", ", ".join(sorted(event_modules)))


if __name__ == "__main__":
    main()
