"""Drive the isolated Black River lab and compare the licensed retail receiver's independent reports."""
import argparse
import ctypes
from ctypes import wintypes
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import secrets
import socket
import ssl
import time

from verify_snapshot_replay import LEVEL, ROOT, read_capture, yaw_basis
from protocol_smoke import exchange, packet, request, require


WORLD = "native_lab"


def verify_process(pid):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x1000, False, pid)
    require(handle, "Cannot inspect the receiver PID")
    try:
        name = ctypes.create_unicode_buffer(32768)
        size = wintypes.DWORD(len(name))
        require(kernel.QueryFullProcessImageNameW(handle, 0, name, ctypes.byref(size))
                and Path(name.value).name.lower() == "snowrunner.exe", "Receiver PID is not SnowRunner")
    finally:
        kernel.CloseHandle(handle)


def read_state(path, world=WORLD):
    data = json.loads(path.read_bytes())
    require(data.get("authenticated") is True and data.get("world") == world and data.get("level") == LEVEL
            and 0 <= time.time_ns()//1_000_000 - data["captured_at_ms"] < 3000,
            "Retail receiver is stale or outside the authenticated Black River lab")
    return data


def observe(path, original, player, vehicle, sent, observed):
    state = read_state(path,original["world"])
    require((state["player"], state["game_pid"]) == (original["player"], original["game_pid"]),
            "Retail receiver changed during playback")
    for peer in state["peers"]:
        if peer["player"] != player:
            continue
        idx, position, heading, basis = sent[peer["timestamp_ms"]]
        require(peer["vehicle"] == vehicle and peer["position_mm"] == position
                and peer["heading_centideg"] == heading and len(peer["orientation"]) == 9
                and all(abs(axis*1_000_000-fixed) < 0.0001 for axis, fixed in zip(peer["orientation"], basis)),
                "Native receiver full transform or vehicle identity differs from sent frame")
        require(original["captured_at_ms"] <= peer["received_at_ms"] <= state["captured_at_ms"]
                and (not observed or idx >= max(observed)), "Stale or reordered retail receipt")
        observed.add(idx)


def run(capture, kit, path, *, code=None):
    frames = read_capture(capture)
    world,port,https = ("code_yard",40622,40623) if code else (WORLD,38622,38623)
    original = read_state(path,world)
    verify_process(original["game_pid"])
    cfg = json.loads((kit/"enrollment.json").read_bytes())
    require(cfg["world"] == WORLD and int(cfg["port"]) == port and int(cfg["https_port"]) == https
            and cfg["player"] != original["player"], "Expected separate isolated lab enrollment")
    player = cfg["player"]
    tls = ssl.create_default_context(cafile=str(kit/"host.pem"))
    bearer = hmac.digest(bytes.fromhex(cfg["key"]), b"checkpoint-v1", hashlib.sha256).hex()
    headers = {"X-Player":player, "Authorization":"Bearer "+bearer, "Content-Type":"application/json"}
    def api(path, body=None, **kwargs):
        return request(tls, cfg["host"], int(cfg["https_port"]), path, headers, body, **kwargs)
    _, offset = api("/worlds", sample_clock=True)
    grant = (api("/world-session/code",dict(code=code,request_id=secrets.token_hex(16))) if code else
             api("/world-session", {"world":world, "protocol_versions":[2],
                                     "if_idle":True, "request_id":secrets.token_hex(16)}))
    headers.update({"X-Session":grant["session"], "X-World":world})
    sent, observed = {}, set()
    try:
        require(grant["world"] == world and grant["protocol_version"] == 2 and grant["level"] == LEVEL, "Unexpected lab session")
        vehicle = api("/vehicles/register", {"identity":"00000000b1ac0001","map":LEVEL,"anchor":"1488"})["vehicle"]
        key = bytes.fromhex(grant["udp_key"])
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect((cfg["host"], int(cfg["port"])))
            sock.settimeout(1.0)
            start = time.monotonic()
            heartbeat = start
            for idx, (stamp, _, x, y, z, heading) in enumerate(frames):
                due = start + (stamp-frames[0][0])/1000
                while True:
                    observe(path, original, player, vehicle, sent, observed)
                    now = time.monotonic()
                    if now >= heartbeat:
                        require(exchange(sock,key,"SRW1",player,LEVEL,"-1 0",offset)[0].decode() == world,
                                "Lab heartbeat did not confirm world")
                        heartbeat = now + 4
                    if now >= due:
                        break
                    time.sleep(min(.05, due-now))
                basis = yaw_basis(heading)
                values = [x,y,z,heading,vehicle,*basis]
                msg, nonce = packet(key,"SRP2",player,LEVEL,"put "+" ".join(map(str,values)),offset)
                sock.send(msg)
                body = b"SRP2 "+nonce+b" ok"
                require(hmac.compare_digest(sock.recv(1024),body+b" "+hmac.digest(key,body,"sha256").hex().encode()),
                        "Full transform acknowledgement failed authentication")
                sent[int(msg.split()[2])] = (idx,[x,y,z],heading,basis)
            deadline = time.monotonic()+1.8
            while time.monotonic() < deadline and len(frames)-1 not in observed:
                observe(path, original, player, vehicle, sent, observed)
                time.sleep(.04)
    finally:
        api("/world-session/leave", {})
    if code:
        deadline=time.monotonic()+4
        while time.monotonic()<deadline:
            final=read_state(path,world)
            if not any(peer["player"]==player for peer in final["peers"]):
                break
            time.sleep(.1)
        require(not any(peer["player"]==player for peer in final["peers"]), "Replay sender was not removed")
        require(original.get("vehicle") and final.get("vehicle")==original["vehicle"]
                and final["entry_session"]==original["entry_session"]
                and math.dist(original["position_m"],final["position_m"]) < .1,
                "Parked local truck changed during replay")
    indices = sorted(observed)
    require(len(indices) >= 2, "No changing sequence reached the retail receiver")
    span = max(math.dist(frames[indices[0]][2:5],frames[i][2:5]) for i in indices)/1000
    require(span > 1, "Receiver displacement did not exceed one metre")
    gaps = [b-a-1 for a,b in zip([-1,*indices],[*indices,len(frames)])]
    return dict(acknowledged=len(sent), retail_frames_matched=len(indices), frames_missing=len(frames)-len(indices),
                longest_gap_frames=max(gaps), first_matched=indices[0]+1, last_matched=indices[-1]+1,
                distinct_positions=len({frames[i][2:5] for i in indices}), peak_displacement_m=round(span,3),
                source_duration_s=(frames[-1][0]-frames[0][0])/1000, basis="derived_from_recorded_heading")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, default=ROOT/"deployment/private/black-river-received-drive.csv")
    parser.add_argument("--kit", type=Path, default=ROOT/"deployment/private/native-lab-driver")
    args = parser.parse_args()
    state_path = Path(os.environ["LOCALAPPDATA"])/"SnowRunnerDedicatedPOC/native-state.json"
    print(json.dumps(run(args.capture,args.kit,state_path),indent=2))
