"""Operate one enrolled synthetic CK1500 in the isolated Docker trial."""
import argparse
import hmac
import json
import math
import re
import secrets
import signal
import socket
import ssl
import sys
import threading
import time
from pathlib import Path

from protocol_smoke import exchange, request, require

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"server"), str(ROOT/"tools")]
from lan_world import valid_basis
from verify_snapshot_replay import read_capture


def trial_pose(trial):
    position, heading, basis = (trial[k] for k in ("position_mm","heading_centideg","basis_millionths"))
    require(len(position) == 3 and all(type(x) is int and abs(x) <= 100000000 for x in position),
            "Expected integer millimetre XYZ")
    require(type(heading) is int and abs(heading) <= 18000 and len(basis) == 9
            and all(type(x) is int for x in basis) and valid_basis([x/1000000 for x in basis]),
            "Expected a valid heading and full rigid-body basis")
    require(re.fullmatch("[0-9a-f]{16}",trial["identity"]), "Invalid stable vehicle identity")
    return position, heading, basis


def rotate(x, z, delta):
    angle = math.radians(delta / 100)
    return round(x*math.cos(angle)+z*math.sin(angle)), round(z*math.cos(angle)-x*math.sin(angle))


def replay_frames(start, capture, seconds):
    if not capture:
        return []
    rows = read_capture(capture)
    t0, _, x0, y0, z0, h0 = rows[0]
    position, heading, basis = start
    out = []
    for t, _, x, y, z, h in rows[1:]:
        if t-t0 > seconds*1000:
            break
        dx, dz = rotate(x-x0,z-z0,heading-h0)
        new_basis = []
        for hx, hy, hz in zip(basis[::3],basis[1::3],basis[2::3]):
            nx, nz = rotate(hx,hz,h-h0)
            new_basis.extend((nx,hy,nz))
        pose = ([position[0]+dx,position[1]+y-y0,position[2]+dz],
                (heading+h-h0+18000)%36000-18000,new_basis)
        out.append(((t-t0)/1000,pose))
    require(out, "No complete recorded frames inside the requested time interval")
    return out


def run(trial, ca, host, hold, park, replay, stop, stop_file=None):
    pose = trial_pose(trial)
    player, world, level = (trial[k] for k in ("player","world","level"))
    credential = bytes.fromhex(trial["key"])
    require(len(credential) == 32, "Expected a 32-byte enrollment key")
    tls = ssl.create_default_context(cafile=str(ca))
    headers = {"X-Player":player, "Authorization":"Bearer "+hmac.digest(credential,b"checkpoint-v1","sha256").hex(),
               "Content-Type":"application/json"}
    def api(path, data=None, **kwargs):
        return request(tls,host,trial["https_port"],path,headers,data,**kwargs)
    _, offset = api("/worlds",sample_clock=True)
    grant = api("/world-session/code", dict(code=trial["code"],request_id=secrets.token_hex(16)))
    headers.update({"X-Session":grant["session"], "X-World":grant["world"]})
    try:
        require((grant["world"],grant["level"],grant["protocol_version"]) == (world,level,2),
                "World, map or negotiated protocol mismatch")
        vehicle = api("/vehicles/register",dict(identity=trial["identity"],map=level,anchor="1488"))["vehicle"]
        session_key = bytes.fromhex(grant["udp_key"])
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
            sock.connect((host,trial["port"]))
            sock.settimeout(1)
            def udp(kind, args):
                return exchange(sock,session_key,kind,player,level,args,offset)
            def publish(value):
                xyz, yaw, axes = value
                payload = [*xyz,yaw,vehicle,*axes]
                require(udp("SRP2","put "+" ".join(map(str,payload))) == [b"ok"],"Snapshot pose refused")
            def verify(value):
                view = api("/world-snapshot")
                entity, = [e for e in view["entities"] if e["vehicle_id"] == vehicle]
                require(view["boot_id"] == grant["boot_id"] and view["world"] == world
                        and (entity["player"],entity["player_id"],entity["level"]) == (player,grant["player_id"],level)
                        and (entity["position_mm"],entity["heading_centideg"],entity["basis_millionths"]) == value,
                        "Snapshot does not match synthetic owner and submitted pose")
            def heartbeat():
                require(udp("SRW1","-1 0")[0].decode() == world,"Heartbeat world mismatch")
            heartbeat()
            require(udp("SRM1","synthetic-test chevrolet_ck1500") == [b"ok"],"CK1500 metadata refused")
            publish(pose)
            verify(pose)
            print(json.dumps(dict(event="synthetic_parked",world=world,level=level,player=player,
                                  player_id=grant["player_id"],vehicle_id=vehicle)),flush=True)
            start = time.monotonic()
            index = 0
            last_pose = start
            last_heartbeat = start
            replay_end = replay[-1][0] if replay else 0
            while not stop.is_set() and not (stop_file and stop_file.exists()):
                now = time.monotonic()
                elapsed = now-start
                if replay and index < len(replay) and elapsed >= park+replay[index][0]:
                    pose = replay[index][1]
                    publish(pose)
                    index += 1
                    last_pose = now
                    if index == len(replay):
                        verify(pose)
                        print(json.dumps(dict(event="replay_complete",frames=index)),flush=True)
                elif elapsed >= park+replay_end+hold:
                    break
                elif now-last_pose >= 0.4:
                    publish(pose)
                    last_pose = now
                if now-last_heartbeat >= 3:
                    heartbeat()
                    last_heartbeat = now
                next_due = park+replay[index][0]-elapsed if index < len(replay) else 0.1
                stop.wait(max(0.002,min(0.1,next_due)))
    finally:
        require(api("/world-session/leave",{})["world"] == grant["world"], "Leave not acknowledged")
        print(json.dumps(dict(event="synthetic_left",player=player)),flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trial",type=Path,required=True,help="Private enrollment, invitation and parked pose JSON")
    parser.add_argument("--ca",type=Path,required=True)
    parser.add_argument("--host",default="127.0.0.1")
    parser.add_argument("--hold-seconds",type=int,default=60)
    parser.add_argument("--park-seconds",type=int,default=0,help="Park before starting replay")
    parser.add_argument("--replay",type=Path,help="Existing server_ms/receiver_ms/XYZ/heading CSV")
    parser.add_argument("--replay-seconds",type=int,default=5,choices=range(1,31))
    parser.add_argument("--stop-file",type=Path,help="Presence ends the session gracefully")
    args = parser.parse_args()
    if args.park_seconds < 0 or args.hold_seconds < 0:
        parser.error("Durations must be nonnegative")
    config = json.loads(args.trial.read_text(encoding="utf-8-sig"))
    motion = replay_frames(trial_pose(config),args.replay,args.replay_seconds)
    stopped = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig,lambda *_:stopped.set())
    run(config,args.ca,args.host,args.hold_seconds,args.park_seconds,motion,stopped,args.stop_file)
