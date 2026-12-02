"""Exercise an alpha deployment with two temporary protocol clients from outside Docker."""
import argparse
from contextlib import ExitStack
from functools import partial
import hashlib
import hmac
from pathlib import Path
import secrets
import socket
import ssl
import time

from protocol_smoke import exchange, request, require


def player_request(tls, host, port, headers, path, body=None, expected=200):
    return request(tls, host, port, path, headers, body, expected)


def player_exchange(sock, key, player, level, offset, protocol, args):
    return exchange(sock, key, protocol, player, level, args, offset)


def verify(host, admin_port, ca, token, restart_timeout, snapshots=False, restart=None, admin_host=None):
    tls = ssl.create_default_context(cafile=str(ca))
    admin = {"Authorization": "Bearer " + token.read_text().strip(), "Content-Type": "application/json"}

    def manage(path, data=None):
        return request(tls, admin_host or host, admin_port, "/api/" + path, admin, data)

    with ExitStack() as cleanup:
        peers = []
        for _ in range(2):
            player = "alpha_" + secrets.token_hex(8)
            receipt = manage("players/enroll", {"player": player})
            cleanup.callback(manage, "players/revoke", {"player": player})
            key = bytes.fromhex(receipt["key"])
            auth = {"X-Player": player, "Content-Type": "application/json",
                    "Authorization": "Bearer " + hmac.digest(key, b"checkpoint-v1", hashlib.sha256).hex()}
            port = receipt["https_port"]
            api = partial(player_request, tls, host, port, auth)
            world = receipt["world"]
            catalog = api("/worlds")
            require(any(row["world"] == world for row in catalog["worlds"]), "Selected world absent")
            join = {"world": world}
            if snapshots:
                require(2 in catalog["protocol_versions"], "Snapshot protocol unavailable")
                join["protocol_versions"] = [2, 1]
            session = api("/world-session", join)
            if snapshots:
                require(session["protocol_version"] == 2, "Snapshot negotiation failed")
            auth.update({"X-Session": session["session"], "X-World": world})
            level = session["level"]
            binding = {"identity": secrets.token_hex(8), "map": level, "anchor": "1488"}
            vehicle = api("/vehicles/register", binding)["vehicle"]
            auth["X-Vehicle"] = vehicle
            sock = cleanup.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
            sock.connect((host, int(receipt["port"])))
            sock.settimeout(1.5)
            _, offset = request(tls, host, port, "/worlds", auth, sample_clock=True)
            udp = partial(player_exchange, sock, bytes.fromhex(session["udp_key"]), player, level, offset)
            require(udp("SRW1", "-1 0")[0].decode() == world, "Unexpected heartbeat world")
            peers.append((player, api, udp, auth, binding, vehicle))
        require(peers[0][5] != peers[1][5], "Vehicle registrations collided")
        for i, (player, api, udp, _, _, _) in enumerate(peers):
            other = peers[1-i][0]
            require(other in api("/peers")["players"], "Peer discovery failed")
            require(udp("SRP1", f"put {100+i} 200 300 400") == [b"ok"], "Pose rejected")
            rx = peers[1-i][2]("SRP1", "get " + player)
            require(list(map(int, rx[1:])) == [100+i,200,300,400], "Relayed pose mismatch")
        _, api, _, auth, binding, vehicle = peers[0]
        if snapshots:
            basis = [1000000, 0, 0, 0, 1000000, 0, 0, 0, 1000000]
            for player, _, udp, _, _, uid in peers:
                args = " ".join(map(str, ["put", 125, 220, -330, 0, uid, *basis]))
                require(udp("SRP2", args) == [b"ok"], "Scoped 3D pose rejected")
            first = api("/world-snapshot")
            second = peers[1][1]("/world-snapshot")
            require(first["boot_id"] == second["boot_id"] and first["sequence"] < second["sequence"],
                    "Snapshots could not be ordered across receivers")
            for snapshot in (first, second):
                require(snapshot["world"] == world and snapshot["level"] == level, "Wrong snapshot scene")
                for player, _, _, _, _, uid in peers:
                    owner = next(p for p in snapshot["players"] if p["player"] == player)
                    entity = next(e for e in snapshot["entities"] if e["vehicle_id"] == uid)
                    require(owner["vehicle_id"] == uid and entity["player_id"] == owner["player_id"]
                            and entity["position_mm"] == [125, 220, -330] and entity["basis_millionths"] == basis,
                            "Snapshot owner, position or orientation differs")
            print("Two enrolled protocol clients verified both full 3D world snapshots.", flush=True)
        target = dict(binding, position=[1.0,2.0,3.0], orientation=[1,0,0,0,1,0,0,0,1])
        update = {"expected_revision": 0, "target": target}
        saved = api("/vehicles/checkpoint", update)
        require(saved["checkpoint"] == target and saved["revision"] == 1, "Checkpoint differs")
        require(saved == api("/vehicles/checkpoint", update), "Retry changed checkpoint")
        api("/vehicles/checkpoint", dict(update, target=dict(target, position=[3,2,1])), 409)
        for header in ("X-Session", "X-World", "X-Vehicle"):
            del auth[header]
        if restart_timeout:
            print("Checkpoint committed. Waiting for Docker restart.", flush=True)
            if restart:
                restart()
            deadline = time.monotonic() + restart_timeout
            while time.monotonic() < deadline:
                try:
                    if api("/worlds")["boot_id"] != catalog["boot_id"]:
                        break
                except OSError:
                    pass
                time.sleep(1)
            else:
                raise TimeoutError("No new server boot observed")
        session = api("/world-session", {"world": world})
        auth.update({"X-Session": session["session"], "X-World": world})
        require(api("/vehicles/register", binding)["vehicle"] == vehicle, "Identity changed on reconnect")
        auth["X-Vehicle"] = vehicle
        require(api("/vehicles/checkpoint") == saved, "Durable checkpoint changed")
        api("/world-session/leave", {})
    print("Two synthetic world joins, bidirectional UDP, guarded checkpoint and reconnect passed.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--host", required=True)
    p.add_argument("--ca", type=Path, required=True)
    p.add_argument("--token", type=Path, required=True)
    p.add_argument("--admin-port", type=int, default=8080)
    p.add_argument("--wait-for-restart", type=int, default=0)
    p.add_argument("--snapshots", action="store_true", help="Also require negotiated v2 world snapshots")
    args = p.parse_args()
    verify(args.host, args.admin_port, args.ca, args.token, args.wait_for_restart, args.snapshots)
