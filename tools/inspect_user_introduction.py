"""Verify user-introduction and level-clock dispatch independently of entity loading."""
import argparse
from pathlib import Path
import zipfile

from inspect_truck_pose_paths import ScriptModule, has, modules


def verify(bundle):
    assets = dict(modules(bundle))
    sync = ScriptModule(assets["network.net_user_data_manager_sync_object"])
    master = "NetUserDataManagerSyncObjectMaster"
    forward = [(7, 2), (7, 1), (7, 0), (4, 2)]
    if sync.body(master, "ReceiveIntroduce") != [
        (1, 1), *forward, (15, 0), (2, 0), (1, 1), *forward,
        (13, sync.members[master]["SendNewUser"][2]), (2, 0), (19, 3)
    ]:
        raise ValueError("Introduction event and subsequent new-user distribution changed")
    users = ScriptModule(assets["network.net_user_data_manager"])
    cls = "NetUserDataManager"
    slots = {name: row[2] for name, row in users.members[cls].items()}
    body = users.body(cls, "HandleUserConnected")
    if not has(users.body(cls, "InitServerData"), [(4, slots["HandleUserConnected"]), (7, 0), (20, 2), (16, 3)]):
        raise ValueError("Server handler subscription changed")
    storage = [(7, 2), (7, 1), (53, 0), (7, 0), (10, slots["userDatas"]), (69, 0)]
    if not has(body, storage):
        raise ValueError("User data no longer stored under supplied ID")
    if (7, 2) not in body or not has(body, [(7, 2), (10, users.members["NetUserData"]["level"][2]), (7, 1)]):
        raise ValueError("Level and user ID no longer supplied together")
    # Cover all method-call instructions in the handler, including the master-only response.
    calls = [arg for op, arg in body if op == 13]
    if calls != [slots["UpdateAvatarCache"], users.foreign["GameSession", "GetNetDayTimeInfoController"],
                 users.foreign["NetDayTimeInfoController", "HandleUserConnected"],
                 slots["GetAllUsersData"], users.foreign[master, "SendAllData"]]:
        raise ValueError("Review changed roster handler calls")
    clock = ScriptModule(assets["network.net_day_time_info_controller"])
    cls = "NetDayTimeInfoController"
    if clock.body(cls, "HandleUserConnected") != [
        (1, 1), *forward, (13, clock.members[cls]["SendTimeTo"][2]), (2, 0), (19, 3)
    ]:
        raise ValueError("Level time is no longer forwarded to the supplied user")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial_pak", type=Path)
    with zipfile.ZipFile(parser.parse_args().initial_pak) as archive:
        for variant in ("release", "profile", "debug"):
            verify(archive.read(f"[ssl_cache]/initial_{variant}.sslbundle"))
            print(f"{variant}: user data, level clock and roster distribution verified")
