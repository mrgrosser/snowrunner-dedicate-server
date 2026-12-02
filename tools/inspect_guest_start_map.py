"""Check the retail co-op guest start-map decision and garage status enum."""
import argparse
from pathlib import Path
import zipfile

from inspect_truck_pose_paths import ScriptModule, fields, modules
from guest_start_map import guest_map


SETTINGS = "game.game_modes.game_settings_creator"
GARAGE = "game.garage_status_controller"
ZONE = "game.terrain_descs_storage.zone_desc_storage_container_base"
IDENTITY = "game.terrain_descs_storage.zone_identificator_utils"


def string_constants(raw, script, method_index):
    methods = [value for tag, value in fields(raw) if tag == 8]
    constants = [dict(fields(value)) for tag, value in fields(methods[method_index]) if tag == 4]
    return {i: script.strings[constant[5]] for i, constant in enumerate(constants) if constant[1] == 4}


def check_hub(raw):
    script = ScriptModule(raw)
    owner = "ZoneDescStorageContainerBase"
    method = "TryGetHubLevelInSameRegionAs"
    members = script.members[owner]
    strings = string_constants(raw, script, members[method][4])
    if strings.get(0) != "null" or strings.get(1) != "":
        raise ValueError("Hub region sentinel strings changed")

    def call(name):
        return (13, members[name][2])

    expected = [
        (1, 2), (1, 1), (7, 1), (7, 0), (4, 1), call("GetRegion"), (59, -1), (2, 0),
        (7, -1), (6, 0), (48, 8), (24, 16), (2, 0), (7, -1), (6, 1), (48, 8), (22, 35),
        (1, 1), (7, -1), (7, 0), (4, 1), call("GetHubIndxInRegion"), (59, -2), (2, 0),
        (7, -2), (4, -1), (48, 8), (22, 35),
        (1, 1), (7, -2), (7, -1), (7, 0), (4, 2), call("GetMapNameByIndexInRegion"), (18, 2),
        (6, 1), (18, 2),
    ]
    ops = script.body(owner, method)
    if len(ops) != len(expected):
        # Debug additionally reports a missing hub index and a failed region lookup.
        expected[16] = (22, 49)
        expected[27:28] = [(27, 0), (22, 38), (1, 1), (4, 793), (6, 2), (6, 3), (6, 4),
                           (8, 0), (4, 4), (13, 0), (2, 0), (7, -2), (4, -1), (48, 8), (22, 49)]
        expected[49:49] = [(1, 1), (6, 5), (7, 1), (34, 0), (8, 0), (4, 1),
                           (13, script.globals["AssertFail"]), (2, 0)]
    if ops != expected:
        raise ValueError("Same-region hub resolution or its empty fallback changed")


def compare_outcomes(code):
    # Interpret the three comparisons and their actual destinations in the verified block.
    # The getter calls are modeled as resolved fixtures. No game VM is invoked.
    for current_status, hub, hub_status in ((2, "hub", 1), (0, "hub", 2), (1, "hub", 1), (1, "", None)):
        statuses = {"current": current_status}
        if hub:
            statuses[hub] = hub_status
        values = {-1: "master", -3: "current", -5: hub}
        if current_status == code[65][1]:
            chosen = values[code[68][1]]
        else:
            if code[67] != (22, 73):
                raise ValueError("Unexpected first failure destination")
            failed = (hub == "") or (statuses[hub] != code[96][1])
            branch = code[86][1] if not hub else 98
            assign_pc = branch + 1 if failed else code[branch][1]
            chosen = values[code[assign_pc][1]]
        if guest_map("master", "current", statuses, hub) != chosen:
            raise ValueError("Portable guest selection differs from the compiled branch")


def verify(bundle):
    raw = {n: m for n, m in modules(bundle) if n in (SETTINGS, GARAGE, ZONE, IDENTITY)}
    garages = ScriptModule(raw[GARAGE]).members["MapGarageStatus"]
    enum = {name: dict(fields(row[5]))[2] for name, row in garages.items() if row[3] == 6}
    if enum != {"NONE": 0, "CLOSED": 1, "OPENED": 2}:
        raise ValueError("Garage status enum changed")
    identity = ScriptModule(raw[IDENTITY])
    equal = identity.body("ZoneGlobalIdentificator", "IsEqual")
    if len(equal) != 6 or equal != [(7, 1), equal[1], (7, 0), equal[1], (48, 7), (18, 2)] or equal[1][0] != 10:
        raise ValueError("Independent equality operation witness changed")
    check_hub(raw[ZONE])

    script = ScriptModule(raw[SETTINGS])
    owner, method = "GameSettingsCreator", "CreateCoopClientSettings"
    index = script.members[owner][method][4]
    args = [script.strings[dict(fields(v))[1]] for tag, v in fields(script.methods[index][2]) if tag == 2]
    constants = string_constants(raw[SETTINGS], script, index)
    if args != ["masterSettings", "gameSession"] or constants.get(1) != "":
        raise ValueError("Unexpected selector inputs")
    def call(cls, name):
        return (13, script.foreign[cls, name])

    map_slot = script.foreign["GameSessionCoopClientSettings", "mapName"]
    code = script.body(owner, method)
    if code[1:4] != [(7, 1), (10, map_slot), (59, -1)]:
        raise ValueError("Master's fallback map source changed")
    current = [(8, 0), (4, 0), (13, script.globals["GetGameEngine"]), (4, 0),
               call("Game", "GetLevelName"), (59, -3), (2, 0)]
    if code[47:54] != current:
        raise ValueError("Current level no longer comes from the running game")
    def garage(level):
        return [(7, level), (1, 1), (7, 2), (4, 0), call("GameSession", "GetGarageStatusCtrl"),
                (4, 1), call("GarageStatusController", "GetGarageStatusOnLevel")]

    def assign(level):
        return [(7, level), (7, -2), (60, map_slot), (2, 0)]

    expected = (
        [(1, 1)] + garage(-3) + [(59, -4), (2, 0), (7, -4), (4, enum["OPENED"]), (48, 7), (22, 73)]
        + assign(-3) + [(26, 108), (1, 1), (7, -3), (1, 1), (7, 2), (4, 0),
                         call("GameSession", "GetZoneDescStorage"), (4, 1),
                         call("ZoneDescStorageContainerBase", "TryGetHubLevelInSameRegionAs"),
                         (59, -5), (2, 0), (7, -5), (6, 1), (48, 7), (25, 98), (2, 0), (1, 1)]
        + garage(-5) + [(4, enum["OPENED"]), (48, 8), (22, 104)]
        + assign(-1) + [(26, 108)] + assign(-5)
    )
    end = code[72][1]
    if end == 114:
        expected[72 - 54] = (26, 114)
        expected[98 - 54] = (22, 110)
        expected[103 - 54:104 - 54] = [
            (1, 1), (6, 2), (8, 0), (4, 1), (13, script.globals["AssertFail"]), (2, 0), (26, 114)
        ]
    if code[54:end] != expected:
        raise ValueError("Guest map sources, comparisons or branch destinations changed")
    if any(op == 60 and slot == map_slot for op, slot in code[end:]):
        raise ValueError("Later member store may replace the selected guest map")
    compare_outcomes(code)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial_pak", type=Path)
    args = parser.parse_args()
    with zipfile.ZipFile(args.initial_pak) as archive:
        for variant in ("release", "profile", "debug"):
            verify(archive.read(f"[ssl_cache]/initial_{variant}.sslbundle"))
            print(f"{variant}: current level, opened garage, same-region hub and master fallback verified")


if __name__ == "__main__":
    main()
