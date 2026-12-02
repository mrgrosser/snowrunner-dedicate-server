"""Check the stock creation event's subscriber, object flow and local yard trigger."""
import argparse
import json
from pathlib import Path
import zipfile

from inspect_remote_truck import inspect
from inspect_level_truck_factory import method_info
from inspect_truck_scripts import fields, modules
from inspect_yard_restart import named_scene_record


def locate(sequence, target):
    hit, = [i for i in range(len(sequence)) if sequence[i:i+len(target)] == target]
    return hit


def check(data):
    records = list(fields(data))
    strings = [v.decode() for k,v in records if k == 6]
    cls = next(v for k,v in records if k == 7 and strings[dict(fields(v))[1]] == "TrucksManager")
    members = {strings[row[1]]:row for k,raw in fields(cls) if k == 3 for row in [dict(fields(raw))]}
    methods = [list(fields(v)) for k,v in records if k == 8]
    imports = list(fields(next(v for k,v in records if k == 4)))
    native = {strings[row[1]]:row[3] for k,raw in imports if k == 2 for row in [dict(fields(raw))]}
    event, = [row[4] for k,raw in imports if k == 4 for row in [dict(fields(raw))]
              if strings[row[1]] == "game.game" and strings[row[2]] == "OnTruckCreateRequest"]
    def body(name):
        record = methods[members[name][4]]
        method = dict(record)
        if strings[dict(fields(method[2]))[1]] != name:
            raise ValueError("Method ownership changed")
        return ([(w & 255, (w - 0x80000000) >> 8) for k,w in fields(method[5]) if k == 1],
                [dict(fields(raw)) for k,raw in record if k == 4])

    register = "SubscribeOnTruckCreateRequest"
    unregister = "UnsubscribeOnTruckCreateRequest"
    handler = "HandleOnCreateRequest"
    lifecycle = inspect(data, "TrucksManager", {"Init", "Terminate"})
    if ("TrucksManager." + register not in lifecycle["Init"]
            or "TrucksManager." + unregister not in lifecycle["Terminate"]):
        raise ValueError("Truck manager startup/teardown no longer owns this subscription")
    for name, opcode in ((register,16), (unregister,17)):
        code, constants = body(name)
        i, = [i for i,p in enumerate(code) if p[0] == opcode]
        if constants[code[i][1]] != {1:1, 2:event}:
            raise ValueError("A different event is registered")
        if name == register:
            locate(code[:i], [(4,members[handler][2]), (7,0), (20,1)])
        locate(code[:i], [(8,0), (4,0), (13,native["GetGameEngine"])])
    code, _ = body(handler)
    create = locate(code, [(3,0),(7,1),(7,0),(4,2),(13,members["CreateTruck"][2])])
    store, truck = code[create+5]
    if store != 59 or truck >= 0:
        raise ValueError("Factory result is no longer stored in a local")
    move = locate(code, [(7,2),(7,truck),(8,0),(4,4),(13,native["ForceMoveTruckTo"])])
    add = locate(code, [(7,truck),(7,0),(4,1),(13,members["AddTruck"][2])])
    if not create < move < add or (59,truck) in code[create+6:add]:
        raise ValueError("Returned truck identity changed before registration")
    if [v for op,v in code if op == 13] != [members["CreateTruck"][2],native["ForceMoveTruckTo"],members["AddTruck"][2]]:
        raise ValueError("Handler dispatch changed; re-check scheduling")


def check_network_revive(data):
    name = "OnTruckReviveAndReInit"
    ops, slots, native = method_info(data, name)
    def field(owner, key):
        return 10, slots[owner, key]
    def call(owner, key):
        return 13, slots[owner, key]
    def read_member(key):
        return [(7,0), field("NetTruckEntity",key)]
    chassis_truck = read_member("controller") + [field("TruckController","truck")]
    saved = next(i for i in range(len(ops)) if ops[i:i+3] == chassis_truck and ops[i+3][0] == 59)
    local = ops[saved+3][1]
    destroy = locate(ops, [(7,local)] + read_member("trucksManager") + [(4,1),call("TrucksManager","DestroyTruck")])
    records = list(fields(data))
    strings = [v.decode() for k,v in records if k == 6]
    method, = [list(fields(v)) for k,v in records if k == 8 and strings[dict(fields(dict(fields(v))[2]))[1]] == name]
    constants = [dict(fields(raw)) for k,raw in method if k == 4]
    types = [dict(fields(raw)) for k,raw in records if k == 5]
    classes = [strings[dict(fields(raw))[1]] for k,raw in records if k == 7]
    ctor, = [i for i,c in enumerate(constants) if c[1] == 5 and types[c[6]][1] == 1
             and classes[types[c[6]][2]] == "TruckController"]
    replace = locate(ops, [(57,ctor),(4,0),(58,ctor),(7,0),(60,slots["NetTruckEntity","controller"])])
    pool = locate(ops, read_member("netEntityManager") + [(4,3),call("MrNetEntityManager","AddNetEntityToLevelPool")])
    move = locate(ops, chassis_truck + [(8,0),(4,4),(13,native["ForceMoveTruckTo"])])
    if not saved < destroy < replace < pool < move or (59,local) in ops[saved+4:destroy]:
        raise ValueError("Re-check which physical truck receives the revive move")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial_pak", type=Path)
    parser.add_argument("--yard", type=Path, help="Inspect objective and truck controls in the local packed yard")
    args = parser.parse_args()
    with zipfile.ZipFile(args.initial_pak) as pak:
        for variant in ("release","profile","debug"):
            bundle = pak.read(f"[ssl_cache]/initial_{variant}.sslbundle")
            selected = {n:v for n,v in modules(bundle) if n in ("game.truck_manager.trucks_manager","network.mr_net_truck")}
            check(selected["game.truck_manager.trucks_manager"])
            check_network_revive(selected["network.mr_net_truck"])
            print(variant, "verified subscription and same-object create/move/add; network revive replaces controller before move")
    if args.yard:
        with zipfile.ZipFile(args.yard) as pak:
            scene, = [p for p in pak.namelist() if p.replace("\\","/").endswith("/data_for_ssl.bin")]
            objectives, = [p for p in pak.namelist() if p.replace("\\","/").endswith("objective_settings.json")]
            content = pak.read(scene)
            for truck in ("yard_player", "yard_replica"):
                if content.count(named_scene_record("chevrolet_ck1500", truck)) != 1:
                    raise ValueError("Expected the named two-truck yard")
            settings = json.loads(pak.read(objectives))
            for key in ("tasksSettings", "contractsSettings", "contestSettings"):
                print(key, len(settings["SslValue"][key]))
            print("Objective ExternalData", len(settings["ExternalData"]))


if __name__ == "__main__":
    main()
