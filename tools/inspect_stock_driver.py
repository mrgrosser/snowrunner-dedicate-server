"""Verify active-truck control and winched-engine receiver in licensed SnowRunner scripts."""
import argparse
from pathlib import Path
import zipfile

from inspect_remote_truck import inspect
from inspect_truck_pose_paths import ScriptModule, has
from inspect_truck_scripts import modules


def check(bundle):
    base = "game.truck_manager."
    assets = dict(modules(bundle))
    control = "TruckInputController"
    m = ScriptModule(assets[base + "truck_input_controller"])
    rows = m.members[control]
    current = rows["currTruck"][2]
    if not has(m.body(control, "SetActiveTruck"), [(7,1), (7,0), (60,current)]):
        raise ValueError("Active truck is no longer the controller's input subject")
    for name, field in (("Move","pedals"),("UpdateSteeringWheelInputs","pedals"),
                        ("ProcessSteeringInput","steer"),("ProcessWheelInput","steer")):
        if not has(m.body(control,name), [(7,0),(10,current),(60,m.foreign["Truck",field])]):
            raise ValueError(f"Review {name} receiver")
    writers = {name for name,row in rows.items() if row[3]==2 and 5 in m.methods[row[4]]
               and has(m.body(control,name),[(7,0),(60,current)])}
    if writers != {"SetActiveTruck"}:
        raise ValueError("Review additional active-truck setters")
    sites = set()
    for name,raw in assets.items():
        if b"SetActiveTruck" not in raw or b"TruckInputController" not in raw:
            continue
        script = ScriptModule(raw)
        for cls, table in script.members.items():
            methods = {key for key,val in table.items() if val[3]==2 and 5 in script.methods[val[4]]}
            for method, edges in inspect(raw,cls,methods).items():
                if control + ".SetActiveTruck" in edges:
                    sites.add((cls,method))
    if sites != {(control,"HandleOnTermLevel"),("TrucksManager","SetCurrentTruckImpl"),("TrucksManager","LeaveTruck")}:
        raise ValueError("Review additional active-truck callers")
    winch = ScriptModule(assets[base + "winch_controller"])
    target = winch.members["WinchController"]["winchTruck"][2]
    if not has(winch.body("WinchController","TryEnableWinchTruckEngine"),
               [(7,1),(7,0),(10,target),(4,2),(13,winch.foreign["Truck","EnableEngine"])]):
        raise ValueError("Winch engine receiver changed")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial_pak",type=Path)
    with zipfile.ZipFile(parser.parse_args().initial_pak) as archive:
        for variant in ("release","profile","debug"):
            check(archive.read(f"[ssl_cache]/initial_{variant}.sslbundle"))
            print(f"{variant}: throttle and steering target the active truck; secondary engine targets the winched truck")
