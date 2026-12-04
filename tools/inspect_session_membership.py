"""Read-only check of the host's in-game join message and session teardown."""
import argparse
from pathlib import Path
import zipfile

from inspect_truck_pose_paths import ScriptModule, has
from inspect_truck_scripts import fields, modules


def require(condition, message):
    if not condition:
        raise ValueError(message)


def constants(raw, module, owner, name):
    methods = [v for k,v in fields(raw) if k==8]
    record = methods[module.members[owner][name][4]]
    return [dict(fields(v)) for k,v in fields(record) if k==4]


def check_host_continuity(data):
    """Test whether the stock migration wait can bootstrap from outside a match."""
    owner = "HostMigrationDetector"
    detector = ScriptModule(data["network.matchmaking.session.host_migration_detector"])
    slots = detector.members[owner]
    wait = detector.body(owner, "IsNeedToWaitForHostMigration")
    # The first guard returns false unless the endgame record is disconnected.
    # The later guard independently returns false if the bound session is outside a match.
    def false_if_absent(expr):
        positions = [i for i in range(len(wait)) if wait[i:i+len(expr)] == expr]
        if len(positions) != 1:
            return False
        end = positions[0] + len(expr)
        return wait[end:end+4] == [(27, 0), (22, end+4), (5, 0), (18, 2)]

    require(false_if_absent([(7, 1), (10, detector.foreign["ClientEndgameInfo", "isDisconnected"])]),
            "Migration wait no longer requires a disconnect")
    require(false_if_absent([(7, 0), (10, slots["session"][2]), (4, 0),
                             (13, detector.foreign["MatchmakingGameSession", "IsInMatch"])]),
            "Migration wait no longer requires an existing match")
    flag = slots["isHostMigrationDetected"][2]
    require(has(detector.body(owner, "HostMigrationDetected"), [(5, 1), (7, 0), (60, flag)]),
            "Migration detection no longer records its affirmative decision")

    session = ScriptModule(data["network.matchmaking.session.matchmaking_game_session"])
    member = session.members["MatchmakingGameSession"]["hostMigrationDetector"][2]
    for method, action in (("Stop", "Reset"), ("Terminate", "Terminate")):
        require(has(session.body("MatchmakingGameSession", method),
                    [(7, 0), (10, member), (4, 0), (13, session.foreign[owner, action])]),
                f"Migration detector lifecycle changed in {method}")


def check(bundle):
    data = dict(modules(bundle))
    check_host_continuity(data)
    raw = data["network.backend.crossplay.recent_players_controller"]
    recent = ScriptModule(raw)
    owner = "RecentPlayersController"
    name = "SubscribeGameSession"
    subscribe = recent.body(owner,name)
    event = constants(raw,recent,owner,name).index({1:1,2:recent.foreign["SessionMembers","OnMembersChanged"]})
    require(has(subscribe,[(7,1),(4,0),(13,recent.foreign["MatchmakingGameSession","GetSessionMembers"]),
                (59,-1),(2,0),(7,-1),(7,1),(4,1),(6,0),(4,1),(4,recent.members[owner]["PlayersUpdated"][2]),
                (7,0),(20,1),(16,event)]),"Recent-player log no longer listens to matchmaking members")
    remember = recent.members[owner]["RememberRecentPlayer"][2]
    require(has(recent.body(owner,"PlayersUpdated"),[(7,0),(4,1),(13,remember)]),
            "Matchmaking member update no longer reaches recent-player tracking")
    fmt = "New player joined. UserId: %s, UserPlatform: %s"
    log = constants(raw,recent,owner,"RememberRecentPlayer").index({1:4,5:recent.strings.index(fmt)})
    require((6,log) in recent.body(owner,"RememberRecentPlayer"),"Recent-player log origin changed")
    raw = data["ui.game_log_controller"]
    hud = ScriptModule(raw)
    owner = "GameLogController"
    rows = hud.members[owner]
    user_data = [(7,0),(10,rows["netUserDataManager"][2])]
    subs = constants(raw,hud,owner,"Subscribe")
    subscribe = hud.body(owner,"Subscribe")
    callback = rows["HandlePlayerChangeSessionStatus"][2]
    user = "NetUserDataManager"
    for event, flag in (("OnPlayerJoinedSession",1),("OnPlayerLeftSession",0)):
        key = {1:1,2:hud.foreign[user,event]}
        binding, = (i for i,c in enumerate(subs) if c==key)
        require(any(subscribe[i:i+7]==user_data+[(5,flag),(4,1),(6,0),(4,2),(4,callback)]
                    and subscribe[i+7]==(7,0) and subscribe[i+8][0]==20 and subscribe[i+9]==(16,binding)
                    for i in range(len(subscribe)-9)), "HUD event binding or join/leave flag changed")
    handler = hud.body(owner,"HandlePlayerChangeSessionStatus")
    require(has(handler,[(7,1),(1,1)]+user_data+[(4,0),(13,hud.foreign[user,"GetSelfId"]),
                (48,7),(22,10),(19,3)]), "HUD no longer suppresses the local peer")
    text = constants(raw,hud,owner,"HandlePlayerChangeSessionStatus")
    join, leave = [text.index({1:4,5:hud.strings.index("UI_HUD_EVENT_PLAYER_"+word)})
                   for word in ("JOINED","LEFT")]
    require(has(handler,[(7,2),(22,21),(6,join),(26,22),(6,leave),(59,-2)]) and
            has(handler,[(7,0),(4,2),(13,rows["AddLogMessage"][2])]), "HUD event message changed")

    raw = data["network.net_user_data_manager"]
    users = ScriptModule(raw)
    rows = users.members[user]
    source = [(7,0),(10,rows["userDataSyncObject"][2])]
    init = users.body(user,"InitServerData")
    cb = rows["HandleUserConnected"][2]
    incoming = {1:1,2:users.foreign["NetUserDataManagerSyncObject","OnUserConnected"]}
    event = constants(raw,users,user,"InitServerData").index(incoming)
    require(has(init,source+[(4,0),(6,1),(4,2),(4,cb),(7,0),(20,2),(16,event)]),
            "Host user-data receiver binding changed")
    handler = users.body(user,"HandleUserConnected")
    store = [(7,2),(7,1),(53,0),(7,0),(10,rows["userDatas"][2]),(69,0)]
    require(has(handler,store), "Incoming data is no longer keyed by the supplied peer")
    joined = constants(raw,users,user,"HandleUserConnected").index({1:1,2:hud.foreign[user,"OnPlayerJoinedSession"]})
    require(has(handler,[(7,1),(7,0),(4,1),(15,joined)]), "Host no longer emits the incoming peer ID")

    session = ScriptModule(data["game.game_modes.game_session"])
    rows = session.members["GameSession"]
    host = [(7,0),(10,rows["host"][2]),(4,1)]
    conn = "MrNetworkConnectionManager"
    drop = [(13,session.foreign[conn,"SetIgnoreReplicationEvents"])]
    require(has(session.body("GameSession","Init"),[(5,0)]+host+drop),"Session acceptance changed")
    require(has(session.body("GameSession","Terminate"),[(5,1)]+host+drop+[(2,0),(1,1),(7,1)]+host+
                [(13,session.foreign[conn,"Disconnect"])]), "Session no longer drops events before disconnect")
    manager = ScriptModule(data["network.mr_network_connection_manager"])
    require(has(manager.body(conn,"SetIgnoreReplicationEvents"),[(7,1),(7,0),
                (10,manager.members[conn]["replication"][2]),(4,1),
                (13,manager.foreign["MrNetProtocolReplication","SetIncomingEventsDropMode"])]),
            "Drop flag no longer reaches installed replication object")

    raw = data["network.mr_net_entity_manager"]
    entities = ScriptModule(raw)
    entity = "MrNetEntityManager"
    rows = entities.members[entity]
    unsubscribe = entities.body(entity,"UnsubscribeSyncObject")
    tokens = constants(raw,entities,entity,"UnsubscribeSyncObject")
    for name in ("OnOwnershipRequest","OnOwnershipRequestResultAcquired"):
        event = tokens.index({1:1,2:entities.foreign["TruckOwnershipSyncObject",name]})
        require(has(unsubscribe,[(7,0),(7,0),(10,rows["ownershipSyncObject"][2]),(17,event)]),
                "Ownership subscription teardown changed")
    require(has(entities.body(entity,"Terminate"),[(7,0),(4,0),(13,rows["UnsubscribeSyncObject"][2])]),
            "Entity manager no longer unsubscribes during teardown")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("initial_pak",type=Path)
    with zipfile.ZipFile(cli.parse_args().initial_pak) as archive:
        for variant in ("release","profile","debug"):
            check(archive.read(f"[ssl_cache]/initial_{variant}.sslbundle"))
            print(variant,"host user record, other-player HUD message, session event gate and ownership teardown verified")
