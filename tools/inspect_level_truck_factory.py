"""Trace stock objective truck creation and validate the Black River placement anchors."""
import argparse
import math
from pathlib import Path
import re
import struct
import xml.etree.ElementTree as ET
import zipfile

from inspect_remote_truck import inspect
from inspect_truck_scripts import modules
from inspect_yard_restart import named_scene_record


TYPE = "chevrolet_ck1500"
FARM = "FARMER_TRUCK_02"
ROUTES = {
    ("game.game_modes.coop_single_master_logic", "CoopSingleMasterLogic"): {
        "HandleBeforeObjectiveRestarted": {"GameSession.ReviveTrucksForObjective"}},
    ("game.game_modes.game_session", "GameSession"): {
        "ReviveTrucksForObjective": {"ObjectiveTruckResolver.TryGetTruckLevelData", "GameSession.ReviveTruck"},
        "ReviveTruck": {"GameSession.FinishRevive", "GameSession.FinishReviveInCoop"},
        "FinishRevive": {"GameSession.DestroyObjectiveTruck", "TrucksManager.CreateTruckFromLevelData"}},
    ("game.missions.objective_truck_resolver", "ObjectiveTruckResolver"): {
        "Init": {"ObjectiveTruckResolver.Cache"},
        "Cache": {"LevelDataCache.GetLevelNameAndTrucksInfo", "ObjectiveTruckResolver.IsObjectiveTruck"},
        "TryGetTruckPlacement": {"TrucksManager.TryGetTruckByEditorUid"}},
    ("game.truck_manager.trucks_manager", "TrucksManager"): {
        "CreateTruckFromLevelData": {"TrucksManager.AddTruck"}},
}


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
            selected = {n:m for n,m in modules(bundle) if any(n == key[0] for key in ROUTES)}
            for (name, cls), required in ROUTES.items():
                calls = inspect(selected[name], cls, required)
                for caller, targets in required.items():
                    if not targets <= calls.get(caller, set()):
                        raise ValueError(f"{variant}: factory route changed at {cls}.{caller}")
            print(f"{variant}: verified objective lookup, restart, creation and registration routes")
    with zipfile.ZipFile(next(args.game.rglob("level_us_01_01.pak"))) as pak:
        member, = [name for name in pak.namelist() if name.replace("\\","/").endswith("/data_for_ssl.bin")]
        scene = pak.read(member)
        for instance in ("", FARM):
            print(instance or "Unnamed CK1500", "authored xyz:", *(round(v, 3) for v in position(scene, instance)))


if __name__ == "__main__":
    main()
