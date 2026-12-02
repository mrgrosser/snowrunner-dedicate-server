"""Check post-spawn typed load dispatch and late truck descriptor handling in stock scripts."""
import argparse
from pathlib import Path
import zipfile

from inspect_remote_truck import inspect
from inspect_truck_pose_paths import ScriptModule, has, modules


def check_departure(manager, owner):
    ops = manager.body(owner, "UnloadAndReleaseEntitiesOwnedByUser")
    members = manager.members[owner]
    foreign = manager.foreign
    entity = "NetTruckEntity"
    token = (10, foreign[entity, "syncToken"])
    if ops[2:6] != [(7, 0), (10, members["entityPools"][2]), (4, 0), (13, foreign["dict", "Iterator"])]:
        raise ValueError("Departure no longer walks the manager's entity pools")
    # Non-truck cast jumps to loop advancement. Owner mismatch jumps to tracking release.
    if ops[46:55] != [(7, -7), (3, 0), (48, 8), (22, 104), (7, -7),
                      (10, foreign[entity, "ownerPeerId"]), (7, 1), (48, 7), (22, 97)]:
        raise ValueError("Departure truck and owner guards changed")
    if ops[55:69] != [(1, 1), (7, -7), token, (4, 0), (13, foreign["NetToken", "IsReplicated"]),
                       (59, -8), (2, 0), (1, 1), (7, -7), token, (4, 0),
                       (13, foreign["NetToken", "IsValid"]), (59, -9), (2, 0)]:
        raise ValueError("Pre-unload token sampling changed")
    if ops[71:82] != [(7, -6), (7, 0), (4, 2), (13, members["UnloadEnity"][2]), (2, 0),
                       (7, -9), (24, 81), (2, 0), (7, -8), (27, 0), (22, 96)]:
        raise ValueError("Unload or conditional destruction changed")
    if ops[88:97] != [(7, -7), token, (4, 0), (13, foreign["NetToken", "GetReplication"]),
                       (10, foreign["MrNetProtocolReplication", "spawn"]), (4, 4),
                       (13, foreign["MrNetReplicationSpawnPolicy", "DestroyEntity"]), (2, 0), (26, 104)]:
        raise ValueError("Destruction no longer routes through this token's spawn policy")
    if ops[97:104] != [(1, 1), (7, 1), (7, -7), (10, foreign[entity, "trackingController"]),
                        (4, 1), (13, foreign["TruckTrackingController", "ReleaseFromUser"]), (2, 0)]:
        raise ValueError("Surviving truck tracking release changed")


def check(bundle):
    assets = dict(modules(bundle))
    manager_raw = assets["network.mr_net_entity_manager"]
    owner = "MrNetEntityManager"
    mgr = ScriptModule(manager_raw)
    check_departure(mgr, owner)
    dispatch = mgr.body(owner, "LoadEntity")
    types = ("NetTruckEntity", "NetPhysicsEntity")
    if inspect(manager_raw, owner, {"LoadEntity"})["LoadEntity"] != {t + ".Load" for t in types}:
        raise ValueError("Typed entity dispatch changed")
    for index, typ in enumerate(types):
        local = -1-index
        start = index * 13 + 1
        sequence = [(7, 1), (55, index), (59, local), (2, 0), (7, local), (3, 0),
                    (48, 8), (22, start+13), (1, 1), (7, local), (4, 0),
                    (13, mgr.foreign[typ, "Load"]), (2, 0)]
        if dispatch[start:start+13] != sequence:
            raise ValueError("Load no longer receives the successfully converted original object")

    typ = types[0]
    truck = ScriptModule(assets["network.mr_net_truck"])
    row = truck.members[typ]
    def member(name):
        return (10, row[name][2])
    valid = truck.body(typ, "CheckAllConstantFieldsAreValid")
    finish = truck.body(typ, "FinishReplication")
    end = len(valid)-1
    for name in ("truckCoopInfo", "winch", "trackingController", "phantomMode", "phantomSpawnZone"):
        if not has(valid, [member(name), (3, 0), (48, 8), (24, end)]):
            raise ValueError(f"Required replicated field check changed for {name}")
    if not has(valid, [member("ownerPeerId"), (4, 10000), (49, 9), (24, end)]):
        raise ValueError("Owner ID comparison changed")
    expected_tail = []
    for name in ("desc", "initialDesc"):
        expected_tail.extend([(7, 0), member(name), (3, 0), (48, 8), (25, end), (2, 0)])
    expected_tail.extend([(7, 0), member("netEntityManager"), (10, truck.foreign[owner, "allDescsObtained"]),
                          (27, 0), (18, 1)])
    if valid[-len(expected_tail):] != expected_tail:
        raise ValueError("Descriptor deferral decision changed")
    if not has(finish, [(7, 0), member("initialDesc"), (7, 0), (60, row["desc"][2])]):
        raise ValueError("No initial descriptor promotion")
    request = [(4, row["RequestDesc"][2]), (7, 0), (20, 1), (7, 0), member("scheduler"),
               (4, 1), (13, truck.foreign["AsyncScheduler", "NextFrame"])]
    if sum(finish[i:i+len(request)] == request for i in range(len(finish))) != 2:
        raise ValueError("Deferred self descriptor request branches changed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial_pak", type=Path)
    with zipfile.ZipFile(parser.parse_args().initial_pak) as archive:
        for variant in ("release", "profile", "debug"):
            check(archive.read(f"[ssl_cache]/initial_{variant}.sslbundle"))
            print(f"{variant}: typed load, deferred descriptor and owner-scoped departure verified")
