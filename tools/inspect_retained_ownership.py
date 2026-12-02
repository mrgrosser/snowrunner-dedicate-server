"""Check whether the retail ownership request can acquire a bare physical truck."""
import argparse
from pathlib import Path
import zipfile

from inspect_remote_truck import inspect
from inspect_truck_pose_paths import ScriptModule
from inspect_truck_scripts import fields, modules


def check(data):
    script = ScriptModule(data)
    cls = "MrNetEntityManager"
    rows = script.members[cls]
    lookup = "TryGetTruckNetEntityByGUID"
    request = "RequestTruckOwnership"
    method = script.methods[rows[request][4]]
    args = [script.strings[dict(fields(v))[1]] for k, v in fields(method[2]) if k == 2]
    if args != ["globalId", "cbSuccess"]:
        raise ValueError("Ownership request signature changed")
    # This lookup is one indexed read from a manager field followed by return.
    # A physical actor factory would introduce another dispatch.
    getter = script.body(cls, lookup)
    if len(getter) != 6 or getter[:3] != [(3, 0), (7, 1), (7, 0)] or getter[3][0] != 10 or getter[4:] != [(71, 0), (18, 2)]:
        raise ValueError("Network entity lookup no longer has the checked indexed-read form")
    ops = script.body(cls, request)
    idx, = [i for i in range(len(ops)) if ops[i:i+4] == [(7, 1), (7, 0), (4, 1), (13, rows[lookup][2])]]
    idx += 4
    if ops[idx][0] != 59 or ops[idx+1:idx+5] != [(2, 0), (7, ops[idx][1]), (3, 0), (48, 7)]:
        raise ValueError("Looked-up object no longer feeds the null check")
    if ops[idx+5:idx+7] != [(22, idx+7), (19, 3)]:
        raise ValueError("Lookup guard no longer branches around an early return")
    member = ("TruckOwnershipSyncObject", "RequestOwnershipFromMaster")
    send = [(7, 1), (7, 0), (10, rows["ownershipSyncObject"][2]), (4, 1), (13, script.foreign[member])]
    if ops[-7:-2] != send or ".".join(member) not in inspect(data, cls, {request})[request]:
        raise ValueError("The surviving path no longer sends the original global ID")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial_pak", type=Path)
    args = parser.parse_args()
    with zipfile.ZipFile(args.initial_pak) as pak:
        for variant in ("release", "profile", "debug"):
            bundle = pak.read(f"[ssl_cache]/initial_{variant}.sslbundle")
            data, = [data for name, data in modules(bundle) if name == "network.mr_net_entity_manager"]
            check(data)
            print(variant, "ownership request looks up an existing entity by global ID before asking the master")
