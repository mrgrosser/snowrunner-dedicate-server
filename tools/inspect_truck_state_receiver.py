"""Read-only checks on the stock controller binding and its physical state consumer."""
import argparse
from pathlib import Path
import zipfile

from inspect_truck_pose_paths import ScriptModule, has
from inspect_truck_scripts import fields, modules


def require(condition, description):
    if not condition:
        raise ValueError(description)


def verify_power_consumer(code, replica, loaded, physical, power, change):
    # Each false predicate returns before reading the controller's truck.
    for predicate in (replica, loaded):
        start = next((i for i in range(len(code)) if code[i:i+len(predicate)] == predicate), None)
        require(start is not None, "Missing replica or loaded predicate")
        end = start + len(predicate)
        require(code[end:end+3] == [(27,0),(22,end+3),(19,2)], "Receiver early return changed")
        require(not has(code[:end], physical), "Physical truck accessed before receiver guards")
    starts = [i for i in range(len(code)) if code[i:i+len(physical)] == physical]
    require(len(starts) == 1, "Expected one bound physical truck")
    start = starts[0]+len(physical)
    require(code[start][0] == 59, "Receiver no longer stores the controller's truck")
    truck = code[start][1]
    compare = [(7,1),(1,1),(7,truck),(4,0),(13,power),(48,8)]
    require(code[start+2:start+2+len(compare)] == compare, "Power comparison lost its receiver or incoming value")
    pos = start+2+len(compare)
    expected = [(1,1),(7,1),(7,truck),(4,1),(13,change),(2,0)]
    require(code[pos:pos+1+len(expected)] == [(22,pos+1+len(expected))]+expected,
            "Power update must use the same truck and incoming value only on a difference")


def check(bundle):
    module = ScriptModule(dict(modules(bundle))["network.mr_net_truck"])
    entity, controller = "NetTruckEntity", "TruckController"
    current = [(7,0),(10,module.members[entity]["controller"][2])]
    physical = current + [(10,module.members[controller]["truck"][2])]
    require(has(module.body(entity,"Init"), [(7,3),(7,1)] + current +
                [(4,2),(13,module.members[controller]["Init"][2])]), "Controller binding changed")
    for owner, expected in ((entity, ["truck","truckDesc","usePositionFromNet"]), (controller, ["truck","isReplica"])):
        method = module.methods[module.members[owner]["Init"][4]]
        require([module.strings[dict(fields(v))[1]] for k,v in fields(method[2]) if k==2] == expected,
                "Controller initializer argument semantics changed")
        if owner == controller:
            require(5 not in method, "Controller initializer now has a script body")
    token = [(7,0),(10,module.members[entity]["syncToken"][2]),(4,0)]
    replica = token + [(13,module.foreign["NetToken","IsReplicated"])]
    owner = token + [(13,module.foreign["NetToken","GetOwner"]),(10,module.foreign["MrNetNodeId","nonce"])]
    recorded = [(7,0),(10,module.members[entity]["instanceOwnerPeerId"][2])]
    require(has(module.body(entity,"IsSyncTokenOwned"),owner+recorded+[(48,7),(18,1)]),
            "Ownership predicate no longer compares token owner with the instance owner")
    loaded = [(7,0),(4,0),(13,module.members[entity]["IsLoaded"][2])]
    require(has(module.body(entity,"IsLoaded"),physical+[(3,0),(48,8)]),
            "Loaded predicate no longer checks for the controller's physical truck")
    verify_power_consumer(module.body(entity,"OnGeneratorWorkChanged"), replica, loaded, physical,
                          module.foreign["Truck","IsPowerOn"],module.foreign["Truck","ChangeGeneratorPower"])
    local = module.body(entity,"HandleGeneratorWorkChanged")
    # A short-circuit test combines a valid token with the negated replica flag.
    valid = token+[(13,module.foreign["NetToken","IsValid"])]
    gate = 1+len(valid)+3+len(replica)+1
    require(local[:gate+1] == [(1,1)] + valid + [(24,gate),(2,0),(1,1)] + replica +
            [(27,0),(22,len(local)-1)] and local[-1] == (19,2), "Local sender role guard changed")
    require(has(local[gate+1:],[(4,module.members[entity]["OnGeneratorWorkChanged"][2]),(7,0),(20,1)]),
            "Local generator change no longer binds the checked receiver callback")
    require(has(module.body(entity,"OnIsActiveForAnimationChanged"),
                [(7,1)]+physical+[(4,1),(13,module.foreign["Truck","SetActiveForAnimation"])]),
            "Animation operation lost the controller's truck or incoming state")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("initial_pak", type=Path)
    with zipfile.ZipFile(cli.parse_args().initial_pak) as archive:
        for variant in ("release","profile","debug"):
            check(archive.read(f"[ssl_cache]/initial_{variant}.sslbundle"))
            print(variant, "controller binding, replica guards, physical power and animation consumers verified")
