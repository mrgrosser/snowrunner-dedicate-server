"""Trace the stock truck descriptor from the simulated truck to the gameplay factory."""
import argparse
from pathlib import Path
import zipfile

from inspect_truck_pose_paths import ScriptModule, fields, has, modules


def verify(bundle):
    raw = next(raw for name, raw in modules(bundle) if name == "network.mr_net_truck")
    module = ScriptModule(raw)
    entity = "NetTruckEntity"
    members = module.members[entity]
    current = (7, 0)
    argument = (7, 1)

    def field(name):
        return [current, (10, members[name][2])]

    def call(name, count):
        return [current, (4, count), (13, members[name][2])]

    def check(method, sequence):
        if not has(module.body(entity, method), sequence):
            raise ValueError(f"Gameplay descriptor data flow changed in {method}")

    capture = [(4, 0), (13, module.foreign["Truck", "CreateDesc"])]
    check("UpdateTruckDescForAll", field("controller") + [(10, module.members["TruckController"]["truck"][2])]
          + capture + call("TryUpdateDescs", 1))
    check("UpdateTruckDescRecieve", [argument] + call("TryUpdateDescs", 1))
    check("TryUpdateDescs", [argument, current, (60, members["desc"][2])])
    check("TryUpdateDescs", [argument] + field("truckCoopInfo")
          + [(8, 0), (4, 2), (13, module.globals["VerifyTruckCoopInfoMatchDesc"]),
             current, (60, members["truckCoopInfo"][2])])
    check("TryUpdateDescs", field("truckCoopInfo") + call("CacheDescData", 1))
    for name in ("id", "globalId", "isPacked", "type"):
        check("CacheDescData", [argument, (10, module.foreign["TruckCoopInfo", name]),
                                current, (60, members[name][2])])

    load = module.body(entity, "Load")
    factory = (13, module.foreign["TrucksManager", "CreateTruck"])
    inputs = [current] + field("desc") + field("trucksManager") + [(4, 2)]
    sites = [index for index, op in enumerate(load) if op == factory]
    if len(sites) != 2 or any(load[index-len(inputs):index] != inputs for index in sites):
        raise ValueError("Load no longer passes the entity and stored descriptor at both ordinary factory sites")

    # VM pushes substitution arguments in reverse order. Match the actual
    # logger call, its category and its format literal together at each site.
    methods = [v for k, v in fields(raw) if k == 8]
    for method, template, push_order in (
        ("OnReplicated", "Replicated host truck %s %s, are initial entities loaded: %s", ["globalId", "type"]),
        ("Load", "Loaded: %s %s", ["type", "globalId"]),
        ("Unload", "Unloaded: %s", ["globalId"]),
    ):
        constants = [dict(fields(v)) for k, v in fields(methods[members[method][4]]) if k == 4]
        strings = {module.strings[c[5]]: i for i, c in enumerate(constants) if c.get(1) == 4}
        args = [op for name in push_order for op in field(name)]
        check(method, args + [(6, strings[template]), (6, strings["NetTruckLogs"]), (8, 0), (4, 12),
                              (13, module.globals["LogBackend"])])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial_pak", type=Path)
    with zipfile.ZipFile(parser.parse_args().initial_pak) as archive:
        for variant in ("release", "profile", "debug"):
            verify(archive.read(f"[ssl_cache]/initial_{variant}.sslbundle"))
            print(f"{variant}: truck capture and descriptor receipt converge on the same stored descriptor; "
                  "four cached gameplay fields, both ordinary factory uses and truck log ID fields verified")
