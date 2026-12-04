"""Read-only checks on the retail Change Truck UI and driving-claim callbacks."""
import argparse
from pathlib import Path
import zipfile

from inspect_remote_truck import inspect as script_calls
from inspect_retained_ownership import check as check_existing_entity
from inspect_truck_pose_paths import ScriptModule, has
from inspect_truck_scripts import fields, modules


def require(code, pattern, evidence):
    if not has(code, pattern):
        raise ValueError(evidence)


def check_claims(m):
    cls = "NetTruckEntity"
    field = lambda name: m.members[cls][name][2]
    key = [(7, 0), (10, field("globalId"))]
    manager = [(7, 0), (10, field("netEntityManager"))]
    claimed = m.body(cls, "OnTruckClaimed")
    released = m.body(cls, "OnTruckReleased")
    require(claimed, key + [(7, 1)] + manager + [(4, 2), (13, m.foreign["MrNetEntityManager", "SetTruckAsOwned"])],
            "Claim no longer associates the incoming peer with this truck's global ID")
    require(released, key + manager + [(4, 1), (13, m.foreign["MrNetEntityManager", "ResetTruckOwnership"])],
            "Release no longer resets the claim for the same global ID")
    for code, shared in ((claimed, 0), (released, 1)):
        require(code, [(5, shared), (7, 0), (60, field("isShared"))], "Shared-state transition changed")
        for identity in ("globalId", "ownerPeerId", "instanceOwnerPeerId"):
            if has(code, [(7, 0), (60, field(identity))]):
                raise ValueError("Claim callback directly changes an identity field")


def _find_once(code, pattern):
    sites = [i for i in range(len(code)) if code[i:i+len(pattern)] == pattern]
    if len(sites) != 1:
        raise ValueError("Expected one matching decision edge")
    return sites[0]


def check_claim_decision(m):
    cls = "MrNetEntityManager"
    members = m.members[cls]
    code = m.body(cls, "ResolveOwnership")
    read = [(4, -1), (7, 2), (7, 0), (10, members["ownershipTable"][2]), (71, 0)]
    lookup = _find_once(code, read) + len(read)
    if code[lookup][0] != 59:
        raise ValueError("Claim table result is not retained")
    incumbent = (7, code[lookup][1])
    check = _find_once(code, [incumbent, (4, -1), (48, 7)])
    compare_peer = _find_once(code, [incumbent, (7, 1), (48, 7)])
    merged = compare_peer + 3
    if (check <= lookup or code[check+3:compare_peer] != [(25, merged), (2, 0)]
            or code[merged][0] != 59):
        raise ValueError("Unclaimed or same-peer decision changed")
    decision = (7, code[merged][1])
    write = [(7, 2), (7, 1), (7, 0), (4, 2), (13, members["SetTruckAsOwned"][2])]
    call = _find_once(code, write)
    notify = _find_once(code, [decision, (7, 1), (7, 0), (10, members["ownershipSyncObject"][2]),
                               (4, 2), (13, m.foreign["TruckOwnershipSyncObject", "SendOwnerShipRequestResultToClient"])])
    guard = _find_once(code, [decision, (22, notify-1)])
    if (not merged < guard < call < notify or code[notify-1][0] != 1
            or [op for op,arg in code if op in (13, 69, 70)] != [13, 13]):
        raise ValueError("Denial no longer skips the only ownership write before reporting the result")


def check_authority_context(data):
    cls = "MrNetEntityManager"
    m = ScriptModule(data)
    records = list(fields(data))
    imports = [m.strings[dict(fields(v))[1]] for k,v in fields(dict(records)[4]) if k == 1]
    methods = [v for k,v in records if k == 8]
    def constants(method):
        index = m.members[cls][method][4]
        return [dict(fields(v)) for k,v in fields(methods[index]) if k == 4]
    consts = constants("Init")

    def imported_type(index):
        c = consts[index]
        t = m.types[c[6]]
        if c[1] != 5 or t[1] != 4:
            raise ValueError("Expected an imported object type")
        return imports[dict(fields(t[9]))[1]]

    init = m.body(cls, "Init")
    slots = m.members[cls]
    require(init, [(8, 0), (4, 0), (13, m.globals["GetAppMode"]), (4, 0),
                   (13, m.foreign["ApplicationMode", "GetSyncObjectHolder"]), (59, -1)],
            "Ownership context no longer originates in the current application mode")
    lookup = _find_once(init, [(7, -1), (4, 1), (13, m.foreign["SyncObjectHolder", "GetSyncObject"])]) + 3
    if (init[lookup][0] != 53 or imported_type(init[lookup][1]) != "TruckOwnershipSyncObject" or
            init[lookup+1:lookup+3] != [(7, 0), (60, slots["ownershipSyncObject"][2])]):
        raise ValueError("Manager no longer retains the holder's typed ownership object")
    role = _find_once(init, [(7, 0), (10, slots["ownershipSyncObject"][2])]) + 2
    if (init[role][0] != 54 or imported_type(init[role][1]) != "TruckOwnershipMaster"
            or init[role+1:role+3] != [(7, 0), (60, slots["isMaster"][2])]):
        raise ValueError("Master role no longer comes from the retained ownership object's dynamic type")
    require(init[role+3:], [(7, 0), (4, 0), (13, slots["SubscribeSyncObject"][2])],
            "Manager no longer subscribes after selecting its authority context")
    subscriptions = m.body(cls, "SubscribeSyncObject")
    handlers = constants("SubscribeSyncObject")
    for event, handler in (("OnOwnershipRequest", "ResolveOwnership"), ("OnOwnershipRequestResultAcquired", "FinishRequest")):
        handler_pos = _find_once(subscriptions, [(4, slots[handler][2]), (7, 0)])
        bind, subscribe = subscriptions[handler_pos+2:handler_pos+4]
        event_slot = m.foreign["TruckOwnershipSyncObject", event]
        if (subscriptions[handler_pos-5:handler_pos-3] != [(7, 0), (10, slots["ownershipSyncObject"][2])]
                or bind[0] != 20 or subscribe[0] != 16 or handlers[subscribe[1]] != {1: 1, 2: event_slot}):
            raise ValueError("Ownership request/result callback binding changed")
    request = m.body(cls, "RequestTruckOwnership")
    pending = _find_once(request, [(7, 0), (10, slots["cbSuccess"][2]), (3, 0), (48, 8)]) + 4
    branch, fresh = request[pending]
    if branch != 22 or not pending < fresh < len(request) or request[fresh-1] != (19, 3):
        raise ValueError("Overlapping selection request no longer exits early")
    for op, arg in request[pending+1:fresh-1]:
        if op not in (1, 2, 3, 4, 6, 8) and (op, arg) != (13, m.globals.get("Log")):
            raise ValueError("Pending selection request now has a side effect beyond debug logging")
    check_existing_entity(data)
    check_claim_decision(m)


def check(bundle):
    assets = dict(modules(bundle))
    ui = ScriptModule(assets["game.truck_manager.truck_changer"])
    cls = "TruckChanger"
    member = lambda name: ui.members[cls][name][2]
    session = [(7, 0), (10, member("session"))]
    switch = ui.body(cls, "SwitchTruck")
    # The binding instruction consumes this method and receiver. The selected
    # truck is the callback's bound argument and the source of the requested ID.
    multiplayer = session + [(4, 0), (13, ui.foreign["GameSession", "IsMultiplayer"])]
    offset, = (i for i in range(len(switch)) if switch[i:i+len(multiplayer)] == multiplayer)
    branch, target = switch[offset+len(multiplayer)]
    if branch != 22 or not offset + len(multiplayer) < target < len(switch):
        raise ValueError("Unexpected game mode selection")
    callback = [(7, 1), (4, 1), (6, 0), (4, 1), (4, member("FinishChangingTruck")), (7, 0), (20, 1)]
    request = [(7, 1), (10, ui.foreign["Truck", "globalId"]), (1, 1)] + session + [
        (4, 0), (13, ui.foreign["GameSession", "GetMrNetEntityManager"]),
        (4, 2), (13, ui.foreign["MrNetEntityManager", "RequestTruckOwnership"])]
    require(switch[offset+len(multiplayer)+1:target], callback + request, "Multiplayer selection binding changed")
    require(switch[target:target+7], [(7, 1), (7, 0), (4, 1), (13, member("FinishChangingTruck"))],
            "Direct local selection branch changed")
    require(ui.body(cls, "FinishChangingTruck"), [(7, 1), (1, 1)] + session + [
        (4, 0), (13, ui.foreign["GameSession", "GetTrucksManager"]), (4, 1), (13, ui.foreign["TrucksManager", "SetCurrentTruck"])],
        "Selection completion no longer sets the same truck as current")

    check_claims(ScriptModule(assets["network.mr_net_truck"]))
    check_authority_context(assets["network.mr_net_entity_manager"])
    em = ScriptModule(assets["network.mr_net_entity_manager"])
    cls = "MrNetEntityManager"
    for method, expected in (("FinishRequest", ["isPermitted"]), ("SetTruckAsOwned", ["peerId", "truckGlobalId"]),
                             ("ResetTruckOwnership", ["truckGlobalId"])):
        header = em.methods[em.members[cls][method][4]][2]
        actual = [em.strings[dict(fields(v))[1]] for k, v in fields(header) if k == 2]
        if actual != expected:
            raise ValueError("Claim manager argument meanings changed")
    success = em.members[cls]["cbSuccess"][2]
    require(em.body(cls, "RequestTruckOwnership"), [(7, 2), (7, 0), (60, success)],
            "Manager stopped retaining the supplied completion callback")
    finish = em.body(cls, "FinishRequest")
    if finish[:2] != [(7, 1), (22, 7)] or finish[2:7] != [(1, 1), (7, 0), (10, success), (21, 0), (2, 0)]:
        raise ValueError("Permission result no longer gates completion")
    require(finish[7:], [(3, 0), (7, 0), (60, success)], "Completion callback no longer clears after the result")
    table = [(7, 0), (10, em.members[cls]["ownershipTable"][2])]
    master = [(7, 0), (10, em.members[cls]["isMaster"][2]), (27, 0)]
    require(em.body(cls, "SetTruckAsOwned")[:6], master + [(22, 6), (19, 3)], "Claim master guard changed")
    require(em.body(cls, "ResetTruckOwnership")[:5], master + [(22, 5), (19, 2)], "Release master guard changed")
    require(em.body(cls, "SetTruckAsOwned"), [(7, 1), (7, 2)] + table + [(69, 0)],
            "Manager no longer stores the peer under the truck global ID")
    require(em.body(cls, "ResetTruckOwnership"), [(7, 1)] + table + [(4, 1), (13, em.foreign["dict", "Remove"])],
            "Manager no longer removes the truck's entry on release")

    game = ScriptModule(assets["game.game_modes.game_session"])
    slots = game.members["GameSession"]
    changed = game.body("GameSession", "NetHandleCurrentTruckChanged")
    cached = slots["cachedCurrentTruck"][2]
    client = [(7, 0), (10, slots["client"][2])]
    store = changed.index((60, cached))
    require(changed[:store], [(7, 0), (10, cached)] + client + [
        (4, 1), (13, game.foreign["MrNetDebugClient", "ReleaseTruck"])], "Previous truck release changed")
    require(changed, [(7, 1), (7, 0), (60, cached)], "Game did not cache the incoming current truck")
    require(changed[store+1:], [(7, 1)] + client + [
        (4, 3), (13, game.foreign["MrNetDebugClient", "ClaimTruck"])], "New truck claim changed")
    manager_calls = script_calls(assets["network.mr_net_entity_manager"], "MrNetEntityManager",
                                 {"UnloadAndReleaseEntitiesOwnedByUser", "UnloadEnity", "ResetTruckOwnership"})
    entity_calls = script_calls(assets["network.mr_net_truck"], "NetTruckEntity", {"Unload", "OnTruckReleased"})
    if ("MrNetEntityManager.UnloadEnity" not in manager_calls["UnloadAndReleaseEntitiesOwnedByUser"]
            or "NetTruckEntity.Unload" not in manager_calls["UnloadEnity"]
            or "TrucksManager.DestroyTruck" not in entity_calls["Unload"]
            or entity_calls["OnTruckReleased"] & {"NetTruckEntity.Unload", "TrucksManager.DestroyTruck"}
            or manager_calls["ResetTruckOwnership"] & {"MrNetEntityManager.UnloadEnity", "NetTruckEntity.Unload"}):
        raise ValueError("Review claim release and the separate owner-unload path")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("initial_pak", type=Path)
    with zipfile.ZipFile(cli.parse_args().initial_pak) as archive:
        for variant in ("release", "profile", "debug"):
            check(archive.read(f"[ssl_cache]/initial_{variant}.sslbundle"))
            print(variant, "selection, master role, competing claim decision, release and distinct unload path verified")
