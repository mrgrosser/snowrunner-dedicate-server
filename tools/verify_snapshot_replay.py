"""Replay a private Black River XYZ/heading CSV through a temporary loopback server at recorded speed."""
import argparse
from contextlib import ExitStack
import csv
import hashlib
import hmac
import json
import math
from pathlib import Path
import platform
import secrets
import socket
import ssl
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "server"), str(ROOT / "deployment")]
from protocol_smoke import exchange, request, require
from runtime import Config, Runtime, serve


HOST = "127.0.0.1"
WORLD = "replay"
LEVEL = "level_us_01_01"


def read_capture(path):
    columns = ["server_ms", "receiver_ms", "x_mm", "y_mm", "z_mm", "heading_centideg"]
    with path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        require(reader.fieldnames == columns, "Unexpected capture columns")
        frames = [tuple(int(row[field]) for field in columns) for row in reader]
    require(len(frames) >= 2, "At least two captured samples are required")
    require(all(a[0] < b[0] for a, b in zip(frames, frames[1:])), "Sample times must strictly increase")
    return frames


def yaw_basis(heading):
    # Retail heading is atan2(first body-axis X, first body-axis Z).
    # This capture contains no pitch or roll. Choose a level right-handed basis.
    angle = math.radians(heading / 100)
    sine, cosine = (round(v * 1_000_000) for v in (math.sin(angle), math.cos(angle)))
    return [sine, 0, cosine, 0, 1_000_000, 0, -cosine, 0, sine]


def unused_ports():
    with ExitStack() as stack:
        ports = []
        for kind in (socket.SOCK_DGRAM, socket.SOCK_STREAM, socket.SOCK_STREAM):
            sock = stack.enter_context(socket.socket(socket.AF_INET, kind))
            sock.bind((HOST, 0))
            ports.append(sock.getsockname()[1])
        return ports


def replay(root, frames):
    config = Config(root / "data", root / "config", WORLD, HOST, *unused_ports(),
                    root / "config" / "admin.token", "loopback-replay")
    runtime = Runtime(config)
    stop = threading.Event()
    errors = []

    def server_thread():
        try:
            serve(runtime, stop, HOST)
        except Exception as exc:
            errors.append(exc)

    with ExitStack() as stack:
        stack.callback(runtime.db.close)
        thread = threading.Thread(target=server_thread)
        thread.start()
        stack.callback(thread.join)
        stack.callback(stop.set)
        tls = ssl.create_default_context(cafile=str(config.config / "host.pem"))
        deadline = time.monotonic() + 8
        while True:
            try:
                request(tls, HOST, config.admin_port, "/healthz", {})
                break
            except OSError:
                if errors:
                    raise RuntimeError("Loopback runtime failed to start") from errors[0]
                if time.monotonic() > deadline:
                    raise
                time.sleep(.05)
        admin = {"Authorization":"Bearer " + config.token.read_text().strip(), "Content-Type":"application/json"}
        clients = {}
        for player in ("driver", "observer"):
            enrolled = request(tls, HOST, config.admin_port, "/api/players/enroll", admin, {"player":player})
            bearer = hmac.digest(bytes.fromhex(enrolled["key"]), b"checkpoint-v1", hashlib.sha256).hex()
            headers = {"Authorization":"Bearer "+bearer, "X-Player":player, "Content-Type":"application/json"}
            def api(path, body=None, *, headers=headers):
                return request(tls, HOST, config.https, path, headers, body)
            grant = api("/world-session", {"world":WORLD, "protocol_versions":[2]})
            require(grant["protocol_version"] == 2 and grant["level"] == LEVEL, "Unexpected grant")
            headers.update({"X-World":WORLD, "X-Session":grant["session"]})
            vehicle = api("/vehicles/register", {"identity":secrets.token_hex(8), "map":LEVEL, "anchor":"1488"})
            sock = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
            sock.settimeout(1)
            sock.connect((HOST, config.udp))
            def udp(proto, args, *, key=bytes.fromhex(grant["udp_key"]), player=player, sock=sock):
                return exchange(sock, key, proto, player, LEVEL, args, 0)
            clients[player] = (api, udp, grant, vehicle["vehicle"])
        _, send, grant, vehicle_id = clients["driver"]
        snapshot, _, observer, observer_vehicle = clients["observer"]
        require(grant["player_id"] != observer["player_id"] and vehicle_id != observer_vehicle,
                "Synthetic clients require independent player and vehicle identities")
        start = time.monotonic()
        next_heartbeat = start
        sequence = 0
        last_sample = 0
        max_late_ms = 0
        for index, (source_ms, _, x, y, z, heading) in enumerate(frames):
            due = start + (source_ms - frames[0][0]) / 1000
            while True:
                now = time.monotonic()
                if now >= next_heartbeat:
                    for _, udp, _, _ in clients.values():
                        require(udp("SRW1","-1 0")[0].decode() == WORLD, "Heartbeat reported another world")
                    next_heartbeat = now + 4
                if now >= due:
                    break
                time.sleep(max(0, min(due, next_heartbeat) - time.monotonic()))
            basis = yaw_basis(heading)
            args = "put " + " ".join(map(str, [x, y, z, heading, vehicle_id, *basis]))
            max_late_ms = max(max_late_ms, (time.monotonic()-due)*1000)
            require(send("SRP2", args) == [b"ok"], f"Frame {index}: full transform rejected")
            view = snapshot("/world-snapshot")
            require(view["world"] == WORLD and view["level"] == LEVEL and view["boot_id"] == grant["boot_id"]
                    and view["protocol_version"] == 2 and view["sequence"] > sequence, "Out-of-order snapshot")
            sequence = view["sequence"]
            owners = {p["player_id"]:p["vehicle_id"] for p in view["players"]}
            require(owners == {grant["player_id"]:vehicle_id, observer["player_id"]:observer_vehicle},
                    "Snapshot lost or reassigned a participant")
            require(len(view["entities"]) == 1, "Unexpected replicated vehicle count")
            entity = view["entities"][0]
            require((entity["player"],entity["player_id"],entity["vehicle_id"],entity["level"]) ==
                    ("driver",grant["player_id"],vehicle_id,LEVEL), "Vehicle owner/map mismatch")
            require((entity["position_mm"],entity["heading_centideg"],entity["basis_millionths"]) ==
                    ([x,y,z],heading,basis), f"Frame {index}: transform mismatch")
            require(entity["sample_time_ms"] > last_sample, "Duplicate or reordered transform")
            last_sample = entity["sample_time_ms"]
        clients["driver"][0]("/world-session/leave", {})
        after = snapshot("/world-snapshot")
        require(not after["entities"] and [p["player"] for p in after["players"]] == ["observer"],
                "Departed owner still replicated")
        gaps = [b[0]-a[0] for a,b in zip(frames,frames[1:])]
        return dict(platform=platform.system(), acknowledged_frames=len(frames), verified_snapshots=len(frames),
                    source_duration_ms=frames[-1][0]-frames[0][0], source_gap_ms=[min(gaps),max(gaps)],
                    max_scheduling_delay_ms=round(max_late_ms,1),
                    max_displacement_m=round(max(math.dist(frames[0][2:5],f[2:5]) for f in frames)/1000,3),
                    xyz_and_heading="capture_exact", basis="derived_from_heading_assuming_level",
                    leave_verified=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        print(json.dumps(replay(Path(directory),read_capture(args.capture)),sort_keys=True))
