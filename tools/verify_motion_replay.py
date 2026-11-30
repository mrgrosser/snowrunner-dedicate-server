"""Replay a reference drive through an isolated LAN server and measure pose error."""
import argparse
import configparser
import csv
from itertools import groupby
import math
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "client"))
from live_motion import exchange


def frames(path, ids):
    with path.open(newline="") as stream:
        for _, group in groupby(csv.DictReader(stream), key=lambda r: r["elapsed"]):
            points = {int(r["component"]): tuple(float(r[k]) for k in ("x", "y", "z"))
                      for r in group if int(r["component"]) in ids}
            if len(points) == 3:
                yield [points[i] for i in ids]


def bearing(a, b):
    return math.atan2(b[0] - a[0], b[2] - a[2])


def replay(sock, keys, path, ids):
    original = None
    worst = moved = 0.0
    count = 0
    for anchor, axis, check in frames(path, ids):
        angle = bearing(anchor, axis)
        if original is None:
            original = anchor, angle
            offset = tuple(b-a for a, b in zip(anchor, check))
        pose = (*[round(v*1000) for v in anchor], round(math.degrees(angle)*100))
        def call(user, command):
            return exchange(sock, {"player": user}, keys[user], "level_us_02_01", command)
        if call("driver", "put " + " ".join(map(str, pose))) != "ok":
            raise RuntimeError("Server did not acknowledge driver pose")
        reply = call("observer", "get driver")
        if not reply or reply == "empty":
            raise RuntimeError("Observer did not receive a pose")
        _, x, y, z, yaw = map(int, reply.split())
        if (x, y, z, yaw) != pose:
            raise RuntimeError("Observer received a different frame")
        turn = math.radians(yaw / 100) - original[1]
        c, s = math.cos(turn), math.sin(turn)
        predicted = (x/1000 + c*offset[0] + s*offset[2], y/1000 + offset[1],
                     z/1000 - s*offset[0] + c*offset[2])
        worst = max(worst, math.dist(predicted, check))
        moved = max(moved, math.dist(anchor, original[0]))
        count += 1
        time.sleep(.002)  # Driver timestamps have millisecond resolution.
    if count < 2 or moved < 1:
        raise RuntimeError("Capture contains insufficient moving samples")
    print(f"{count} acknowledged frames, {moved:.2f} m maximum anchor displacement, "
          f"{worst:.3f} m maximum error at independent component")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("components", type=int, nargs=3, metavar="ID",
                        help="Anchor, heading reference and independent check")
    args = parser.parse_args()
    if len(set(args.components)) != 3:
        parser.error("Select three distinct component IDs")
    with tempfile.TemporaryDirectory() as directory, socket.socket(type=socket.SOCK_DGRAM) as sock:
        keys = {name: secrets.token_bytes(32) for name in ("driver", "observer")}
        for name, key in keys.items():
            cfg = configparser.ConfigParser()
            cfg["world"] = {"player": name, "key": key.hex()}
            with (Path(directory) / (name + ".ini")).open("x") as stream:
                cfg.write(stream)
        cmd = [sys.executable, str(ROOT / "server" / "lan_world.py")]
        subprocess.run(cmd + ["set", "--directory", directory, "--map", "level_us_02_01"],
                       check=True, stdout=subprocess.DEVNULL)
        proc = subprocess.Popen(cmd + ["serve", "--directory", directory, "--port", "0"],
                                stdout=subprocess.PIPE, text=True)
        try:
            startup = proc.stdout.readline().split()
            if not startup or startup[-2] != "UDP":
                raise RuntimeError("Reference server failed to start")
            sock.connect(("127.0.0.1", int(startup[-1])))
            replay(sock, keys, args.capture, args.components)
        finally:
            proc.terminate()
            proc.wait()
            proc.stdout.close()


if __name__ == "__main__":
    main()
