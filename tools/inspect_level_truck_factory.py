"""Trace stock objective truck creation and validate the Black River placement anchors."""
import argparse
import math
from pathlib import Path
import re
import struct
import xml.etree.ElementTree as ET
import zipfile

from inspect_remote_truck import inspect
from inspect_truck_scripts import fields, modules
from inspect_yard_restart import named_scene_record


TYPE = "chevrolet_ck1500"
FARM = "FARMER_TRUCK_02"
ROUTES = {
    ("game.game_modes.coop_single_master_logic", "CoopSingleMasterLogic"): {
        "HandleBeforeObjectiveRestarted": {"GameSession.ReviveTrucksForObjective"}},
    ("game.game_modes.game_session", "GameSession"): {
        "ReviveTrucksForObjective": {"ObjectiveTruckResolver.TryGetTruckLevelData", "GameSession.ReviveTruck"},
        "ReviveTruck": {"GameSession.FinishRevive", "GameSession.FinishReviveInCoop"},
        "FinishRevive": {"GameSession.DestroyObjectiveTruck", "TrucksManager.CreateTruckFromLevelData"},
        "RequestTeleportToZone": {"MrLevelLoadManager.CreateLoadToLevelAndZoneWithCurrentTruckData",
                                  "LevelStatesController.GatewayLogic"}},
    ("game.missions.objective_truck_resolver", "ObjectiveTruckResolver"): {
        "Init": {"ObjectiveTruckResolver.Cache"},
        "Cache": {"LevelDataCache.GetLevelNameAndTrucksInfo", "ObjectiveTruckResolver.IsObjectiveTruck"},
        "TryGetTruckPlacement": {"TrucksManager.TryGetTruckByEditorUid"}},
    ("game.truck_manager.trucks_manager", "TrucksManager"): {
        "CreateTruckFromLevelData": {"TrucksManager.AddTruck"}},
}


def method_info(module, name):
    records = list(fields(module))
    strings = [v.decode() for k,v in records if k == 6]
    body, = [row for k,raw in records if k == 8 for row in [dict(fields(raw))] if strings[dict(fields(row[2]))[1]] == name]
    ops = [(w & 255, (w - 0x80000000) >> 8) for k,w in fields(body[5]) if k == 1]
    imports = list(fields(next(v for k,v in records if k == 4)))
    global_slots = {strings[row[1]]:row[3] for k,raw in imports if k == 2 for row in [dict(fields(raw))]}
    imported_types = [strings[dict(fields(v))[1]] for k,v in imports if k == 1]
    types = [dict(fields(v)) for k,v in records if k == 5]
    slots = {}
    for k,raw in imports:
        if k == 4:
            row = dict(fields(raw))
            typ = types[row[3]]
            if typ[1] == 4:
                slots[imported_types[dict(fields(typ[9]))[1]], strings[row[2]]] = row[4]
    for k,raw in records:
        if k == 7:
            cls = dict(fields(raw))
            for tag,field in fields(raw):
                if tag == 3:
                    item = dict(fields(field))
                    slots[strings[cls[1]], strings[item[1]]] = item[2]
    return ops, slots, global_slots


def verify_targets(session, controller, transition, loader):
    def site(ops, pattern):
        index, = [i for i in range(len(ops)) if ops[i:i+len(pattern)] == pattern]
        return index

    revive, slots, native = method_info(session, "FinishRevive")
    destroy = site(revive, [(7,0),(4,2),(13,slots["GameSession","DestroyObjectiveTruck"])])
    factory = site(revive, [(7,0),(10,slots["GameSession","trucksManager"]),(4,4),
                            (13,slots["TrucksManager","CreateTruckFromLevelData"])])
    store, result = revive[factory+4]
    move = site(revive, [(7,5),(7,result),(8,0),(4,4),(13,native["ForceMoveTruckTo"])])
    if not (store == 59 and result < 0 and destroy < factory < move and (59,result) not in revive[factory+5:move]):
        raise ValueError("Re-check objective restart object lifetime")

    getter, slots, _ = method_info(transition, "GetTruck")
    site(getter, [(7,0),(10,slots["LoadedTruckLevelTransitionData","truckId"]),(7,1),(63,0),(18,2)])
    gate, slots, native = method_info(controller, "GatewayLogic")
    move, = [i for i,p in enumerate(gate) if p == (13,native["ForceMoveTruckTo"]) and gate[i-2:i] == [(8,0),(4,4)]]
    for target, method in ((gate[move-4], "GetWorldTransform"), (gate[move-3], "GetTruck")):
        if target[0] != 7 or target[1] >= 0:
            raise ValueError("Expected a retained gateway argument")
        saved = max(i for i,p in enumerate(gate[:move]) if p == (59,target[1]))
        if gate[saved-2:saved] != [(4,1),(13,slots["LoadedTruckLevelTransitionData",method])]:
            raise ValueError(f"Gateway target no longer comes from {method}")

    seed, slots, _ = method_info(loader, "CreateLoadToLevelAndZoneWithCurrentTruckData")
    get_current = site(seed, [(4,0),(13,slots["TrucksManager","GetCurrentTruck"])])
    store, player = seed[get_current+2]
    arg = site(seed, [(7,5)])
    store_list, output = seed[arg+1]
    insert = site(seed, [(7,player),(7,output),(66,0)])
    if not (store == store_list == 59 and player < 0 and output < 0 and get_current < arg < insert):
        raise ValueError("Transition list is no longer seeded with the current truck")
    for method, count in (("GetTrailer",0),("GetWinchTruck",2)):
        access = [(7,player),(4,count),(13,slots["Truck",method])]
        if not any(seed[i:i+3] == access for i in range(len(seed))):
            raise ValueError("Recheck transition handling of attached trucks")


def verify_creation_bindings(selected):
    manager = selected["game.truck_manager.trucks_manager"]
    records = list(fields(manager))
    strings = [v.decode() for k,v in records if k == 6]
    types = [dict(fields(v)) for k,v in records if k == 5]
    imports = list(fields(next(v for k,v in records if k == 4)))
    type_names = [strings[dict(fields(v))[1]] for k,v in imports if k == 1]
    def type_name(index):
        typ = types[index]
        return type_names[dict(fields(typ[9]))[1]] if typ[1] == 4 else None
    prop, = [row for k,raw in imports if k == 4 for row in [dict(fields(raw))]
             if strings[row[2]] == "netEntity" and type_name(row[3]) == "Truck"]
    if type_name(prop[5]) != "NetTruckEntity":
        raise ValueError("Physical truck association type changed")
    for name, receiver, argc in (("CreateTruck","TruckDesc",0), ("CreateTruckFromLevelData","TruckLevelData",1)):
        ops, slots, _ = method_info(manager,name)
        def unique(seq, body=ops):
            pos, = [i for i in range(len(body)) if body[i:i+len(seq)] == seq]
            return pos
        extract = unique([(7,1),(4,argc),(13,slots[receiver,"CreateTruck"])])
        store, truck = ops[extract+3]
        bind = unique([(7,2),(7,truck),(60,prop[4])])
        register = unique([(7,truck),(7,0),(4,1),(13,slots["TrucksManager","AddTruck"])])
        if (store != 59 or truck >= 0 or not extract < bind < register
                or ops[-2] != (7,truck) or ops[-1][0] != 18
                or (59,truck) in ops[extract+4:]):
            raise ValueError("Physical actor identity changed between native creation, binding and return")
    remote, s, _ = method_info(selected["network.mr_net_truck"],"Load")
    for member, factory, argc in (("desc","CreateTruck",2), ("levelData","CreateTruckFromLevelData",4)):
        seq = [(7,0),(7,0),(10,s["NetTruckEntity",member]),(7,0),(10,s["NetTruckEntity","trucksManager"]),
               (4,argc),(13,s["TrucksManager",factory])]
        if sum(remote[i:i+len(seq)] == seq for i in range(len(remote))) != 2:
            raise ValueError("Recheck network entity supplied during factory registration")
    for module, name, receiver in (("game.game_states.garage_slot","SetTruckByDesc","GarageSlot"),
                                   ("game.truck_manager.trucks_manager","HandleOnCreateRequest","TrucksManager"),
                                   ("game.truck_manager.trucks_manager","CreateTruckAtZone","TrucksManager")):
        ops, s, _ = method_info(selected[module],name)
        callee = [(7,0)] if receiver == "TrucksManager" else [(7,0),(10,s[receiver,"truckManager"])]
        seq = [(3,0),(7,1)] + callee + [(4,2),(13,s["TrucksManager","CreateTruck"])]
        if not any(ops[i:i+len(seq)] == seq for i in range(len(ops))):
            raise ValueError(f"Expected a null network entity in {name}")


def position(scene, instance):
    marker = named_scene_record(TYPE, instance)
    if scene.count(marker) != 1:
        raise ValueError(f"Missing or ambiguous CK1500 scene entry for {instance!r}")
    frame = struct.unpack_from("<16f", scene, scene.index(marker) + len(marker))
    axes = [frame[i:i+3] for i in (0, 4, 8)]
    if (not all(math.isfinite(x) for x in frame)
            or any(abs(math.hypot(*axis) - 1) > 0.005 for axis in axes)
            or any(abs(sum(a*b for a, b in zip(axes[i], axes[j]))) > 0.005 for i,j in ((0,1),(0,2),(1,2)))
            or any(abs(frame[i]) > 1e-4 for i in (3,7,11)) or abs(frame[15] - 1) > 1e-4):
        raise ValueError("Expected an affine placement frame")
    return frame[12:15]


def check_yard(media, yard):
    scene = (media/"levels"/yard/"data_for_ssl.bin").read_bytes()
    matched = set()
    for file in (media/"prebuild"/yard/"data").rglob("*.xml"):
        root = ET.parse(file).getroot()
        if root.tag == "Truck" and root.get("Type") == TYPE:
            name = root.attrib["Id"]
            coords = [float(n) for n in root.find("Position").attrib["Org"].strip("()").split(";")]
            if name in matched or math.dist(coords, position(scene, name)) > 0.001:
                raise ValueError(f"{yard}: scene position differs from editor source")
            matched.add(name)
    if matched != {"yard_player", "yard_replica"}:
        raise ValueError(f"{yard}: missing CK1500 editor controls")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    parser.add_argument("editor_media", type=Path, help="Local editor media containing the two existing test yards")
    args = parser.parse_args()
    for yard in ("level_sr_center_yard", "level_sr_replica_yard"):
        check_yard(args.editor_media, yard)
    with zipfile.ZipFile(next(args.game.rglob("initial.pak"))) as initial:
        cache = initial.read("initial.cache_block").decode("latin1")
        # Restrict the match to the same task and the same delivery element.
        rule = (r'__type\s*=\s*"TaskSettings"\s*uiDesc\s*=\s*"US_01_01_DROWNED_TRUCKS_DESC"'
                r'\s*stages\s*=\s*\[\s*\{\s*truckDelivery\s*=\s*\[\s*\{'
                r'\s*truckId\s*=\s*"FARMER_TRUCK_02"\s*afterStageFinished\s*=\s*"DESTROY"')
        if len(re.findall(rule, cache)) != 1:
            raise ValueError("Expected Black River objective cleanup did not match")
        for variant in ("release", "profile", "debug"):
            bundle = initial.read(f"[ssl_cache]/initial_{variant}.sslbundle")
            needed = {key[0] for key in ROUTES} | {"game.level_states_controller", "game.level_transition_data",
                                                   "game.mr_level_load_manager", "network.mr_net_truck",
                                                   "game.game_states.garage_slot", "ui.components.popups.trailer.popup_trailer_ui_controller"}
            selected = {n:m for n,m in modules(bundle) if n in needed}
            for (name, cls), required in ROUTES.items():
                calls = inspect(selected[name], cls, required)
                for caller, targets in required.items():
                    if not targets <= calls.get(caller, set()):
                        raise ValueError(f"{variant}: factory route changed at {cls}.{caller}")
            verify_targets(selected["game.game_modes.game_session"], selected["game.level_states_controller"],
                           selected["game.level_transition_data"], selected["game.mr_level_load_manager"])
            verify_creation_bindings(selected)
            trailer = inspect(selected["ui.components.popups.trailer.popup_trailer_ui_controller"],
                              "PopupTrailerUiController", {"Buy","Attach"})
            if ("PopupTrailerUiController.Attach" not in trailer["Buy"]
                    or not {"TruckAddonsUtils.InstallTrailer","TrucksManager.GetCurrentTruck"} <= trailer["Attach"]):
                raise ValueError("Recheck whether trailer purchase creates an independent network actor")
            print(f"{variant}: verified factory association, local and remote inputs, trailer and movement targets")
    with zipfile.ZipFile(next(args.game.rglob("level_us_01_01.pak"))) as pak:
        member, = [name for name in pak.namelist() if name.replace("\\","/").endswith("/data_for_ssl.bin")]
        scene = pak.read(member)
        for instance in ("", FARM):
            print(instance or "Unnamed CK1500", "authored xyz:", *(round(v, 3) for v in position(scene, instance)))


if __name__ == "__main__":
    main()
