"""Read the installed script bundle and check stock join event and node lifetime."""
import argparse
from pathlib import Path
import zipfile

from inspect_truck_pose_paths import ScriptModule, fields, has, modules


JOIN = "main.connect_fsm.connect_fsm_state_join"
BASE = "main.connect_fsm.connect_fsm_state_base"
CONNECTION = "network.mr_network_connection_manager"
NATIVE = "network.mr_native_network"
DISPLAY = "network.mr_net_debug_client"
USER_DATA = "network.net_user_data_manager"
HUD_LOG = "ui.game_log_controller"


def check_operator_readout(selected, variant):
    display = ScriptModule(selected[DISPLAY])
    owner = "MrNetDebugClient"
    text = display.body(owner, "ShowClientMessage")
    local_id = [(8, 0), (4, 0), (13, display.globals["GetAppMode"]), (4, 0),
                (13, display.foreign["ApplicationMode", "GetMrNetworkConnectionManager"]),
                (4, 0), (13, display.foreign["MrNetworkConnectionManager", "GetNetId"])]
    formatted = [(59, -1), (2, 0), (6, 0), (7, -1), (53, 1), (34, 0), (59, -2)]
    draw = [(7, -2), (1, 1), (8, 0), (4, 0), (13, display.globals["GetDbgRenderer"]), (4, 4),
            (13, display.foreign["DbgRenderer", "DbgRenderStringTime"])]
    if not has(text, local_id + formatted) or not has(text, draw):
        raise ValueError("Local node no longer flows into timed diagnostic text")

    members = display.members[owner]
    target = members["ShowClientMessage"][2]
    delegates = set()
    for method, row in members.items():
        if row[3] != 2:
            continue
        code = display.body(owner, method)
        if (13, target) in code:
            raise ValueError("Possible new direct diagnostic display call needs review")
        for i in range(len(code) - 2):
            if code[i:i + 2] == [(4, target), (7, 0)] and code[i + 2][0] == 20:
                delegates.add(method)
    starter = display.body(owner, "StartShowClientMessage")
    if variant in ("release", "profile"):
        if starter != [(19, 1)] or delegates:
            raise ValueError("Recheck availability of the normal diagnostic display")
    elif variant == "debug":
        if delegates != {"StartShowClientMessage"}:
            raise ValueError("Debug variant no longer binds the diagnostic callback")
        schedule = [(7, 0), (10, members["renderScheduler"][2]), (4, 3),
                    (13, display.foreign["AsyncScheduler", "Schedule"])]
        if not has(starter, schedule):
            raise ValueError("Debug variant no longer schedules the diagnostic callback")
    else:
        raise ValueError("Unknown script variant")

    data = ScriptModule(selected[USER_DATA])
    connection = data.members["NetUserDataManager"]["connection"][2]
    peer = data.foreign["MrNetworkConnectionManager", "GetNetId"]
    if not has(data.body("NetUserDataManager", "GetSelfId"), [(7, 0), (10, connection), (4, 0), (13, peer), (18, 1)]):
        raise ValueError("HUD's local-user identity source changed")
    hud = ScriptModule(selected[HUD_LOG])
    members = hud.members["GameLogController"]
    code = hud.body("GameLogController", "HandlePlayerChangeSessionStatus")
    select = [(7, 1), (1, 1), (7, 0), (10, members["netUserDataManager"][2]), (4, 0),
              (13, hud.foreign["NetUserDataManager", "GetSelfId"]), (48, 7), (22, 10), (19, 3)]
    nickname = [(1, 1), (7, 1), (7, 0), (4, 1), (13, members["GetPlayerNickname"][2])]
    if not has(code, select + nickname) or (13, members["AddLogMessage"][2]) not in code:
        raise ValueError("Party notification no longer filters self before resolving the remote nickname")


def event_index(raw, module, owner, method):
    methods = [value for tag, value in fields(raw) if tag == 8]
    body = methods[module.members[owner][method][4]]
    constants = [dict(fields(value)) for tag, value in fields(body) if tag == 4]
    slot = module.foreign["MrNetGameClient", "OnJoin"]
    matches = [i for i, item in enumerate(constants) if item == {1: 1, 2: slot}]
    if len(matches) != 1:
        raise ValueError(f"Cannot identify the stock join event in {method}")
    return matches[0]


def check(bundle, variant):
    targets = {JOIN, BASE, CONNECTION, NATIVE, DISPLAY, USER_DATA, HUD_LOG}
    selected = {}
    for name, raw in modules(bundle):
        if name in targets:
            selected[name] = raw
        if name != DISPLAY and b"ShowClientMessage" in raw:
            module = ScriptModule(raw)
            if any(owner == "MrNetDebugClient" and symbol in {"StartShowClientMessage", "ShowClientMessage"}
                   for owner, symbol in module.foreign):
                raise ValueError("A new external diagnostic display consumer needs review")
    check_operator_readout(selected, variant)
    manager = ScriptModule(selected[CONNECTION])
    owner = "MrNetworkConnectionManager"
    slot = manager.members[owner]["currentNodeId"][2]
    if manager.body(owner, "GetNetId") != [(7, 0), (10, slot), (18, 1)]:
        raise ValueError("Local node accessor changed")
    if not has(manager.body(owner, "ClearState"), [(4, -1), (7, 0), (60, slot)]):
        raise ValueError("Connection cleanup no longer invalidates the local node")
    protocol = manager.members[owner]["clientProtocol"][2]
    if manager.body(owner, "GetMrNetGameClient") != [(7, 0), (10, protocol), (18, 1)]:
        raise ValueError("Connection manager no longer supplies its own game client")
    base = ScriptModule(selected[BASE])
    mode_manager = [(8, 0), (4, 0), (13, base.globals["GetAppMode"]), (4, 0),
                    (13, base.foreign["ApplicationMode", "GetMrNetworkConnectionManager"]), (18, 1)]
    if not has(base.body("ConnectFsmStateBase", "GetMrNetDebugHost"), mode_manager):
        raise ValueError("The join state no longer uses the active application mode's manager")

    native = ScriptModule(selected[NATIVE])
    if native.members["MrNetGameClient"]["OnJoin"][3] != 5:
        raise ValueError("Game client's stock join event declaration changed")
    join = ScriptModule(selected[JOIN])
    owner = "ConnectFsmStateJoin"
    members = join.members[owner]
    client = [(7, 0), (4, 0), (13, join.foreign["ConnectFsmStateBase", "GetMrNetDebugHost"]),
              (4, 0), (13, join.foreign["MrNetworkConnectionManager", "GetMrNetGameClient"])]
    for state_event, operation in (("OnEnter", "Subscribe"), ("OnExit", "Unsubscribe")):
        if not has(join.body(owner, state_event), [(7, 0), (4, 0), (13, members[operation][2])]):
            raise ValueError(f"Join state no longer calls {operation} in {state_event}")
    install = join.body(owner, "Subscribe")
    bind = event_index(selected[JOIN], join, owner, "Subscribe")
    bindings = [i for i, op in enumerate(install) if op == (16, bind)]
    if len(bindings) != 1:
        raise ValueError("Expected exactly one join event subscription")
    at = bindings[0]
    client_end = at - 6  # Constructing the handler delegate consumes the next six instructions.
    handler = [(4, 1), (4, members["HandleJoin"][2]), (7, 0)]
    if (client_end < len(client) or install[client_end-len(client):client_end] != client
            or install[at-4:at-1] != handler or install[at-1][0] != 20):
        raise ValueError("Stock join event no longer binds the join-state handler on the game client")
    release = event_index(selected[JOIN], join, owner, "Unsubscribe")
    if not has(join.body(owner, "Unsubscribe"), client + [(17, release)]):
        raise ValueError("Leaving the join state no longer unbinds this client's event")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial_pak", type=Path)
    args = parser.parse_args()
    with zipfile.ZipFile(args.initial_pak) as archive:
        for name in ("release", "profile", "debug"):
            check(archive.read(f"[ssl_cache]/initial_{name}.sslbundle"), name)
            print(f"{name} verified join lifetime, local node accessor, diagnostic display and party notification")


if __name__ == "__main__":
    main()
