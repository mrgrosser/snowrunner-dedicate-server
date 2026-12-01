"""Authenticated LAN world clock experiment. Credentials stay outside the checkout."""
import argparse
import hashlib
import hmac
import json
from pathlib import Path
import re
import secrets
import socket
import sqlite3
import time
from contextlib import closing

from world_store import dispatch, migrate


def signed(key, body):
    return body + b" " + hmac.digest(key, body, hashlib.sha256).hex().encode()


def change(db, world, level, hour):
    current = dispatch(db, {"op": "get", "world": world})
    state = current.get("state", {"entities": {}, "players": {}, "maps": {}, "missions": {}})
    state["maps"].setdefault(level, {"region": level.rsplit("_", 1)[0], "discovery": {}})
    state["active_map"] = level
    state["clock_hour"] = hour
    return dispatch(db, {"op": "commit", "world": world, "expected_revision": current.get("revision", 0),
                         "state": state})


class WorldEndpoint:
    def __init__(self, db, world, keys, report=True):
        self.db, self.world, self.keys = db, world, keys
        self.seen = {}
        self.last_report = {}
        self.live_poses = {}
        self.report = report

    def motion(self, packet, now):
        # Positions are millimetres, heading is hundredths of a degree.
        # Each authenticated identity owns a single current driver pose.
        match = re.fullmatch(rb"SRP1 ([a-z0-9_-]{1,32}) ([0-9]{13}) ([a-f0-9]{32}) ((?:mod_)?level_[a-z0-9_]{1,64}) (peers|get [a-z0-9_-]{1,32}|put(?: -?[0-9]{1,9}){4}) ([a-f0-9]{64})", packet)
        if not match:
            return
        player, stamp, nonce, level, command = match.groups()[:5]
        key = self.keys.get(player.decode())
        stamp = int(stamp)
        if not key or abs(stamp - now * 1000) > 2000 or not hmac.compare_digest(signed(key, packet.rsplit(b" ", 1)[0]), packet):
            return
        action, *args = command.split()
        result = b"empty"
        if action == b"put":
            x, y, z, heading = map(int, args)
            if max(abs(x), abs(y), abs(z)) > 100000000 or abs(heading) > 18000:
                return
            previous = self.live_poses.get(player)
            if previous and stamp <= previous[0]:
                return
            self.live_poses[player] = stamp, level, b" ".join(args)
            result = b"ok"
        elif action == b"peers":
            peers = sorted(p for p, (ts, map_id, _) in self.live_poses.items()
                           if p != player and map_id == level and abs(now * 1000 - ts) <= 2000)
            result = b" ".join([b"peers", *peers[:32]])
        else:
            pose = self.live_poses.get(args[0])
            if pose and pose[1] == level and abs(now * 1000 - pose[0]) <= 2000:
                result = str(pose[0]).encode() + b" " + pose[2]
        return signed(key, b"SRP1 " + nonce + b" " + result)

    def handle(self, packet, now):
        if packet.startswith(b"SRM1 "):
            match = re.fullmatch(rb"SRM1 ([a-z0-9_-]{1,32}) ([0-9]{13}) ([a-f0-9]{32}) (?:mod_)?level_[a-z0-9_]{1,64} [A-Za-z0-9_.-]{1,64} [A-Za-z0-9_.-]{1,64}(?: [0-9]{1,12})? [a-f0-9]{64}", packet)
            if not match or abs(int(match[2]) - now * 1000) > 2000:
                return
            player = match[1].decode()
            key = self.keys.get(player)
            if not key or not hmac.compare_digest(signed(key, packet.rsplit(b" ", 1)[0]), packet):
                return
            if self.replay(player, match[3], now, now + 4):
                return
            return signed(key, b"SRM1 " + match[3] + b" ok")
        if packet.startswith(b"SRP1 "):
            return self.motion(packet, now)
        match = re.fullmatch(rb"SRW[12] ([a-z0-9_-]{1,32}) (\d{10}) ([0-9a-f]{32}) ([a-zA-Z0-9_-]{1,128}) (-?\d{1,4}) (\d{1,12}) ([0-9a-f]{64})", packet)
        if not match:
            return
        player = match[1].decode()
        key = self.keys.get(player)
        if key is None or abs(int(match[2]) - now) > 30:
            return
        body = packet.rsplit(b" ", 1)[0]
        if not hmac.compare_digest(signed(key, body), packet):
            return
        if self.replay(player, match[3], now, int(match[2]) + 30):
            return
        record = dispatch(self.db, {"op": "get", "world": self.world})
        state = record["state"]
        level = match[4].decode()
        report = (level, int(match[6]), record["revision"])
        if self.report and self.last_report.get(player) != report:
            self.last_report[player] = report
            print(f"{player} map={level} observed_clock_minutes={int(match[5])} applied_revision={report[1]} server_revision={report[2]}", flush=True)
        protocol = packet[:4].decode()
        reply = f"{protocol} {match[3].decode()} {self.world} {state['active_map']} {record['revision']} {state['clock_hour']}"
        if protocol == "SRW2":
            reply += f" {int(now * 1000)}"
        return signed(key, reply.encode())

    def replay(self, player, nonce, now, expiry):
        self.seen = {k: until for k, until in self.seen.items() if until >= now}
        token = (player, nonce)
        if token in self.seen:
            return True
        self.seen[token] = expiry
        return False


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=("set", "serve", "enroll"))
    p.add_argument("--directory", type=Path, required=True)
    p.add_argument("--world", default="expedition")
    p.add_argument("--map", default="level_us_01_01")
    p.add_argument("--hour", type=int, choices=range(24), default=12)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=37622)
    p.add_argument("--player", default="development")
    a = p.parse_args()
    for label in (a.world, a.player, a.map):
        if not re.fullmatch(r"[a-z0-9_-]{1,32}", label):
            p.error("Invalid identifier")
    a.directory.mkdir(parents=True, exist_ok=True)
    if a.command == "enroll":
        with (a.directory / (a.player + ".ini")).open("x", encoding="ascii") as f:
            f.write(f"[world]\nhost={a.host}\nport={a.port}\nplayer={a.player}\nkey={secrets.token_hex(32)}\n")
        return
    with closing(sqlite3.connect(a.directory / "world.sqlite")) as db:
        migrate(db)
        if a.command == "set":
            result = change(db, a.world, a.map, a.hour)
            if "error" in result:
                raise RuntimeError(result["error"])
            print(json.dumps(result))
            return
        if "error" in dispatch(db, {"op": "get", "world": a.world}):
            p.error("Initialize the world with set first")
        import configparser
        keys = {}
        for path in a.directory.glob("*.ini"):
            cfg = configparser.ConfigParser()
            cfg.read(path, encoding="ascii")
            keys[cfg["world"]["player"]] = bytes.fromhex(cfg["world"]["key"])
        if not keys:
            p.error("Enroll at least one player first")
        endpoint = WorldEndpoint(db, a.world, keys)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind((a.host, a.port))
            print(f"World {a.world} listening on UDP {sock.getsockname()[1]}", flush=True)
            while True:
                data, addr = sock.recvfrom(2048)
                reply = endpoint.handle(data, time.time())
                if reply:
                    sock.sendto(reply, addr)


if __name__ == "__main__":
    main()
