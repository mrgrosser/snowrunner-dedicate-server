"""Check compiled blueprint-labelled modules for typed remote construction references."""
import argparse
from pathlib import Path
import zipfile

from inspect_truck_pose_paths import ScriptModule, has, modules


def check(bundle):
    sources = {name: raw for name, raw in modules(bundle) if "blueprint" in name}
    names = (b"NetTruckEntity", b"MrNetDebugClient", b"MrNetReplicationSpawnPolicy",
             b"CreateNetTruckFromTruckDesc", b"MakeTruckDescAsShared")
    candidates = {name for name, raw in sources.items() if any(symbol in raw for symbol in names)}
    control = "autotest.blueprint_node.blueprint_node_autotest_check_truck_vs_trailers"
    if candidates != {control}:
        raise ValueError("Review changed blueprint references to network creation")
    script = ScriptModule(sources[control])
    owner = "BlueprintNodeAutotestCheckTruckVsTrailers"
    rows = script.members[owner]
    factory = [(3, 0), (7, -2), (7, 0), (10, rows["truckMgr"][2]), (4, 2),
               (13, script.foreign["TrucksManager", "CreateTruck"]), (59, -3)]
    if not has(script.body(owner, "IterateTrucks"), factory):
        raise ValueError("Autotest factory no longer passes a null network argument")
    if any(cls == "NetTruckEntity" for cls, _ in script.foreign):
        raise ValueError("Review a truck entity member imported by the blueprint")
    return len(sources)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial_pak", type=Path)
    with zipfile.ZipFile(parser.parse_args().initial_pak) as archive:
        for variant in ("release", "profile", "debug"):
            count = check(archive.read(f"[ssl_cache]/initial_{variant}.sslbundle"))
            print(f"{variant}: {count} blueprint-labelled modules, autotest factory supplies null network entity")
