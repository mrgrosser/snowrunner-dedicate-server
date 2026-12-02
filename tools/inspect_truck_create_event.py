"""Check the stock creation event's subscriber, object flow and local yard trigger."""
import argparse
import json
from pathlib import Path
import zipfile

from inspect_remote_truck import inspect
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial_pak", type=Path)
    parser.add_argument("--yard", type=Path, help="Inspect objective and truck controls in the local packed yard")
    args = parser.parse_args()
    with zipfile.ZipFile(args.initial_pak) as pak:
        for variant in ("release","profile","debug"):
            bundle = pak.read(f"[ssl_cache]/initial_{variant}.sslbundle")
            data = next(v for n,v in modules(bundle) if n == "game.truck_manager.trucks_manager")
            check(data)
            print(variant, "verified registration, deregistration, and same-object create/move/add")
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
