"""Read-only checks on the retail Change Truck UI and driving-claim callbacks."""
import argparse
from pathlib import Path
import zipfile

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


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("initial_pak", type=Path)
    with zipfile.ZipFile(cli.parse_args().initial_pak) as archive:
        for variant in ("release", "profile", "debug"):
            check(archive.read(f"[ssl_cache]/initial_{variant}.sslbundle"))
            print(variant, "selection callback, current truck and global-ID claim/reset verified")
