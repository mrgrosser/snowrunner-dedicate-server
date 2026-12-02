"""Resolve retail next-frame callbacks and the targets of wheel-height placement."""
import argparse
from pathlib import Path
import zipfile

from inspect_level_truck_factory import method_info
from inspect_truck_scripts import modules


def unique(ops, pattern):
    index, = [i for i in range(len(ops)) if ops[i:i+len(pattern)] == pattern]
    return index


def dispatch_sites(ops, slot, count):
    suffix = [(8,0), (4,count), (13,slot)]
    return [i for i in range(len(ops)) if ops[i:i+3] == suffix]


def check_scheduler(source, truck, debug):
    for method, delay in (("NextFrame",0), ("AfterNextFrame",1)):
        ops, slots, _ = method_info(source, method)
        unique(ops, [(7,1), (4,delay), (7,0), (4,2), (13,slots["AsyncScheduler","Delay"])])
    for method, targets in (("Load",["ReplicateWinch","ReplicateTrailerAttachment"]),
                            ("FinishReplication",["RequestDesc","RequestDesc"])):
        ops, slots, _ = method_info(truck, method)
        queue = [(7,0), (10,slots["NetTruckEntity","scheduler"]), (4,1), (13,slots["AsyncScheduler","NextFrame"])]
        expected = [slots["NetTruckEntity",target] for target in targets]
        actual = []
        for i in range(3,len(ops)):
            if ops[i:i+4] != queue:
                continue
            if ops[i-3][0] != 4 or ops[i-2] != (7,0) or ops[i-1][0] != 20:
                raise ValueError("Next-frame callback's target is no longer statically bound")
            actual.append(ops[i-3][1])
        if expected != actual:
            raise ValueError(f"{method}: deferred callbacks changed")
    ops, slots, _ = method_info(debug, "UpdateMenu")
    unique(ops, [(4,slots["DbgTruckPlacementWindow","UpdatePosUnderCursor"]), (7,0), (20,2),
                 (7,0), (10,slots["DbgTruckPlacementWindow","scheduler"]),
                 (4,1), (13,slots["AsyncScheduler","EachFrame"])])


def check_wheel_height(truck, gateway):
    ops, slots, native = method_info(truck,"Load")
    site, = dispatch_sites(ops, native["ForceMoveTruckKeepingWheelsHeight"], 2)
    if ops[site-1][0] != 7:
        raise ValueError("Unexpected wheel-height placement receiver")
    saved = ops[site-1][1]
    stores = [i for i in range(site) if ops[i] == (59,saved)]
    factories = {slots["TrucksManager",m] for m in ("CreateTruck","CreateTruckFromLevelData")}
    # The first assignment initializes the local. All later writes must be factory results.
    resolved = {ops[i-1] for i in stores[1:]}
    if not stores or ops[stores[0]-1][0] != 56 or resolved != {(13,slot) for slot in factories}:
        raise ValueError("Truck load can receive a previously existing target")
    ops, slots, native = method_info(gateway,"GatewayLogic")
    site, = dispatch_sites(ops, native["ForceMoveTruckKeepingWheelsHeight"], 2)
    value = ops[site-1]
    if value[0] != 7 or ops[site-4:site-1] != [value,(4,0),(13,slots["Truck","GetTransformValue"])]:
        raise ValueError("Gateway no longer passes the truck's own transform")
    unique(ops[:site], [(4,0),(7,2),(63,0),(59,value[1])])
    if sum(op == (59,value[1]) for op in ops[:site]) != 1:
        raise ValueError("Gateway truck slot was reassigned")


def check_default_creation(game):
    ops, slots, native = method_info(game, "OnDefaultTruckCreateRequest")
    descriptor, = dispatch_sites(ops, native["CreateTruckDescBySsl"], 0)
    assign_desc = ops[descriptor+3]
    if assign_desc[0] != 59:
        raise ValueError("Default descriptor is no longer stored locally")
    factory = unique(ops, [(7,assign_desc[1]),(4,0),(13,slots["TruckDesc","CreateTruck"])])
    assign_truck = ops[factory+3]
    if assign_truck[0] != 59:
        raise ValueError("Created default truck is no longer stored locally")
    truck = (7,assign_truck[1])
    move = unique(ops, [(7,1),truck,(8,0),(4,4),(13,native["ForceMoveTruckTo"])])
    select = unique(ops, [truck,(7,0),(4,1),(13,slots["Game","SetCurrentTruck"])])
    if not descriptor < factory < move < select or assign_truck in ops[factory+4:select]:
        raise ValueError("Recheck local control after default creation")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("initial_pak", type=Path)
    pkg = cli.parse_args().initial_pak
    selected = {"ssl.async_scheduler", "network.mr_net_truck", "game.level_states_controller",
                "debug.debug_modules.dbg_truck_placement_window", "game.game"}
    with zipfile.ZipFile(pkg) as z:
        for variant in ("release","profile","debug"):
            bundle = z.read(f"[ssl_cache]/initial_{variant}.sslbundle")
            data = {n:m for n,m in modules(bundle) if n in selected}
            truck = data["network.mr_net_truck"]
            check_scheduler(data["ssl.async_scheduler"], truck, data["debug.debug_modules.dbg_truck_placement_window"])
            check_wheel_height(truck, data["game.level_states_controller"])
            check_default_creation(data["game.game"])
            print(variant, "resolved deferred callbacks, both wheel-height targets, and default truck selection")


if __name__ == "__main__":
    main()
