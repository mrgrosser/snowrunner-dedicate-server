"""Exercise the opt-in Black River preplaced actor binding, leaving the game in control of both trucks."""
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import secrets
import socket
import sys
import time

from protocol_smoke import exchange, request, require
from verify_native_replay import read_state, verify_process


def run(reader_dir, config, code, tls):
    root=Path(__file__).resolve().parents[1]
    sys.path[:0]=[str(root/"client"/"poc"),str(root/"client"),str(reader_dir.resolve())]
    import paths
    import rtti
    from reader import Reader
    from replica_binding import BUILD, enumerate_trucks, locate
    from association import associated_identity
    from world_connection import saved_target

    level,world="level_us_01_01","code_yard"
    profile=Path(os.environ["LOCALAPPDATA"])/"SnowRunnerDedicatedPOC"
    state_file=profile/"native-state.json"
    state=read_state(state_file,world)
    verify_process(state["game_pid"])
    require(state.get("entry_session") and state.get("live_vehicle_identity_verified"),"Local CK1500 must be registered")
    with (Path(paths.game_dir())/"Sources/Bin/SnowRunner.exe").open("rb") as binary:
        require(hashlib.file_digest(binary,"sha256").hexdigest()==BUILD,"Unexpected game build")
    registry=json.loads((profile/"disposable.json").read_bytes())
    slot=registry["slot"]
    remote=Path(registry["remote"]).resolve(strict=True)
    require(slot in (2,3,4) and remote.name=="remote" and remote.parent.name=="1465360","Unexpected test slot")
    save=remote/f"{slot-1}_sts_{level}.cfg"
    raw=save.read_bytes()
    reader=Reader(log=lambda _:None)
    try:
        require(reader.attach() and reader.P.pid==state["game_pid"],"Independent observer must attach to the receiver")
        _,local,rows=enumerate_trucks(reader,rtti)
        picks=[]
        for pos,truck,action,listener,chassis in rows:
            m=reader.P.f32(chassis+0x170,16)
            if not m: continue
            axes=[m[n+j] for n in (0,4,8) for j in range(3)]
            ident=associated_identity(raw,dict(position_m=pos,orientation=axes))
            if ident and math.dist(pos,state["position_m"])<=30:
                picks.append((truck==local,ident,pos,axes,chassis))
        local_picks=[p for p in picks if p[0]]
        replicas=[p for p in picks if not p[0]]
        require(len(local_picks)==1 and len(replicas)==1,
                f"Saved/live CK1500 matches inside 30 metres: {len(local_picks)} local, {len(replicas)} separate")
        local_pick,=local_picks
        replica,=replicas
        require(replica[1]!=local_pick[1] and replica[4]!=local_pick[4] and
                math.dist(replica[2],local_pick[2])>2,"Expected separate saved and live pickup identities")
        locate(reader,rtti,replica[2],.25)
        require(save.read_bytes()==raw,"Map changed during independent identification")
        position=[round(x*1000) for x in replica[2]]
        basis=[round(x*1_000_000) for x in replica[3]]
        target=saved_target(raw,replica[1],level)
        heading=round(math.degrees(math.atan2(replica[3][0],replica[3][2]))*100)
        player=config["player"]
        auth={"Authorization":"Bearer "+hmac.digest(bytes.fromhex(config["key"]),b"checkpoint-v1","sha256").hex(),
              "X-Player":player,"Content-Type":"application/json"}
        def api(route,body):
            return request(tls,config["host"],int(config["https_port"]),route,auth,body)
        _,offset=request(tls,config["host"],int(config["https_port"]),"/worlds",auth,sample_clock=True)
        grant=api("/world-session/code",dict(code=code,request_id=secrets.token_hex(16)))
        require(grant["world"]==world and grant["level"]==level,"Unexpected assignment")
        auth.update({"X-World":world,"X-Session":grant["session"]})
        permit=profile/"preplaced-pickup.txt"
        require(not permit.exists(),"Another preplacement permit exists")
        line=None
        left=False
        try:
            entity=api("/vehicles/register",dict(identity=replica[1],map=level,anchor=target["anchor"]))["vehicle"]
            require(entity!=state["vehicle"],"Unexpected local vehicle alias")
            key=bytes.fromhex(grant["udp_key"])
            line=" ".join(map(str,[state["entry_session"],player,entity,*position]))
            with permit.open("x") as out:
                out.write(line+"\n")
            log=profile/"connection.log"
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
                sock.connect((config["host"],int(config["port"])))
                sock.settimeout(1.5)
                args="put "+" ".join(map(str,[*position,heading,entity,*basis]))
                for i in range(20):
                    if i%8==0: exchange(sock,key,"SRW2",player,level,"-1 0",offset)
                    exchange(sock,key,"SRP2",player,level,args,offset)
                    time.sleep(.25)
            require("Bound distinct preplaced physics actor, owner="+player+" entity="+entity in log.read_text(),
                    "Experimental extension did not bind the observed chassis")
            api("/world-session/leave",{})
            left=True
            for _ in range(20):
                if "Released preplaced actor association, entity="+entity in log.read_text():
                    break
                time.sleep(.25)
            else:
                raise ValueError("Server despawn did not release the association")
        finally:
            if line and permit.exists() and permit.read_text().strip()==line:
                permit.unlink()
            if not left:
                api("/world-session/leave",{})
        final=read_state(state_file,world)
        require(final["entry_session"]==state["entry_session"] and final["vehicle"]==state["vehicle"] and
                math.dist(final["position_m"],state["position_m"])<.1,"Local control or parked pose changed")
        locate(reader,rtti,replica[2],.25)
        print("Bound and released the independently identified borrowed pickup. The local truck remained selected.")
    finally:
        reader.detach()
