"""Exercise the built Windows extension transport against the isolated Docker code lab."""
import argparse
import json
from pathlib import Path
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack

from protocol_smoke import request, require

client_dir = Path(__file__).resolve().parents[1] / "client"
sys.path[:0] = [str(client_dir / "poc"), str(client_dir)]
from manager import enable_steam_start, validated
from verify_transport import NativeClient


def verify(ssh, fixture):
    container = "snowrunner-code-lab-server-1"
    def read_config(name):
        return subprocess.check_output([*ssh, "sudo", "-n", "docker", "exec", container,
                                        "cat", "/srv/config/" + name], text=True).strip()

    with tempfile.TemporaryDirectory() as tmp, ExitStack() as cleanup:
        home = Path(tmp)
        cert = home / "host.pem"
        cert.write_text(read_config("host.pem") + "\n", encoding="ascii")
        context = ssl.create_default_context(cafile=str(cert))
        admin = {"Authorization": "Bearer " + read_config("admin.token"), "Content-Type": "application/json"}
        with socket.socket() as reserve:
            reserve.bind(("127.0.0.1", 0))
            port = reserve.getsockname()[1]
        tunnel = subprocess.Popen([*ssh[:-1], "-o", "ExitOnForwardFailure=yes", "-N",
                                   "-L", f"127.0.0.1:{port}:127.0.0.1:8380", ssh[-1]])
        cleanup.callback(tunnel.wait, 5)
        cleanup.callback(tunnel.terminate)
        def manage(path, data=None):
            return request(context, "127.0.0.1", port, "/api/" + path, admin, data)

        for _ in range(30):
            try:
                catalog = manage("status")
                break
            except (ConnectionError, OSError):
                if tunnel.poll() is not None:
                    raise RuntimeError("Management SSH tunnel closed")
                time.sleep(.2)
        else:
            raise RuntimeError("Management SSH tunnel never became ready")
        world, level = "code_yard", "level_us_01_01"
        if not any(w["world"] == world for w in catalog["worlds"]):
            manage("worlds/create", dict(world=world, map=level, hour=12))
        player = "codecheck_" + secrets.token_hex(5)
        config = validated(manage("players/enroll", dict(player=player)))
        cleanup.callback(manage, "players/revoke", dict(player=player))
        require(config["world"] != world, "Expected distinct origin and destination worlds")
        invitation = manage("codes/issue", dict(world=world, access="private", player=player, ttl_seconds=120))
        cleanup.callback(manage, "codes/revoke", dict(code_id=invitation["code_id"]))
        enable_steam_start(home, config)
        native = NativeClient(fixture.resolve(), home)
        cleanup.callback(native.close)
        native.send("connect-title")
        def state():
            return json.loads((home / "native-state.json").read_bytes())
        old = state()
        native.send("redeem-title " + invitation["code"])
        new = state()
        require(old["world"] == config["world"] and new["world"] == world and new["assigned_level"] == level
                and new["authenticated"] and new["entry_session"] != old["entry_session"],
                "Native receipt or signed UDP heartbeat did not confirm the assigned world")
    print("Windows extension transport redeemed a private Docker code and verified the new world over UDP.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ssh_host")
    parser.add_argument("identity", type=Path)
    parser.add_argument("known_hosts", type=Path)
    parser.add_argument("fixture", type=Path)
    args = parser.parse_args()
    verify(["ssh", "-i", str(args.identity), "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
            "-o", "StrictHostKeyChecking=yes", "-o", "UserKnownHostsFile=" + str(args.known_hosts),
            args.ssh_host], args.fixture)
