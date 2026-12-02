"""Operate the persistent synthetic pickup inside the isolated code-lab container."""
import argparse
import configparser
import fcntl
import json
import os
from pathlib import Path
import re
import secrets
import signal
import ssl
import threading

from protocol_smoke import request
from synthetic_player import replay_frames, run, trial_pose


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("park", "replay"))
    parser.add_argument("--hold-seconds", type=int, default=30, choices=range(1, 301), metavar="1..300")
    args = parser.parse_args()
    if (os.environ.get("SR_WORLD"), os.environ.get("SR_ADMIN_PORT")) != ("native_lab", "8380"):
        raise SystemExit("Run this experiment only in the code lab")
    root = Path(__file__).resolve().parent
    config = Path(os.environ["SR_CONFIG_DIR"])
    ca = config / "host.pem"
    context = ssl.create_default_context(cafile=str(ca))
    headers = {"Authorization": "Bearer " + (config / "admin.token").read_text().strip(),
               "Content-Type": "application/json"}

    def manage(route, body):
        return request(context, "127.0.0.1", 8380, "/api/" + route, headers, body)

    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    # Keep one durable enrollment for this fixture. Its secret remains in the
    # server-managed .ini created by the normal enrollment API.
    with (root / ".participant").open("a+") as marker:
        fcntl.flock(marker, fcntl.LOCK_EX | fcntl.LOCK_NB)
        marker.seek(0)
        name = marker.read().strip()
        if not name:
            name = "labtruck_" + secrets.token_hex(8)
            marker.write(name)
            marker.flush()
            os.fsync(marker.fileno())
        if not re.fullmatch(r"labtruck_[a-f0-9]{16}", name):
            raise ValueError("Invalid fixture owner")
        ini = config / (name + ".ini")
        if not ini.exists():
            manage("players/enroll", {"player": name})
        registered = configparser.ConfigParser()
        registered.read(ini)
        if registered["world"]["player"] != name:
            raise ValueError("Fixture enrollment mismatch")
        fixture = json.loads((root / "pose.json").read_bytes())
        trial = dict(player=name, key=registered["world"]["key"], world="code_yard",
                     level="level_us_01_01", identity="00000000b1ac0510",
                     port=40622, https_port=40623, **fixture)
        pose = trial_pose(trial)
        motion = replay_frames(pose, root / "recording.csv", 5) if args.action == "replay" else []
        invitation = manage("codes/issue", dict(world=trial["world"], access="private",
                                                player=name, ttl_seconds=300))
        try:
            trial["code"] = invitation["code"]
            run(trial, ca, "127.0.0.1", args.hold_seconds, 0, motion, stop)
        finally:
            manage("codes/revoke", {"code_id": invitation["code_id"]})


if __name__ == "__main__":
    main()
