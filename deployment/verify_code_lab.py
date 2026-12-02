"""Exercise the built Windows extension transport against the isolated Docker code lab."""
import argparse
import hmac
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
from verify_transport import NativeClient, verify_owned_pair


def verify(ssh, fixture, pair=False, retail_capture=None, preplaced_reader=None):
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
        if pair:
            # Keep generated poses out of the world used by the retail trial.
            world = "pair_transport"
        if not any(w["world"] == world for w in catalog["worlds"]):
            manage("worlds/create", dict(world=world, map=level, hour=12))
        if pair:
            enrolled = set()
            owners = {}
            def revoke(name):
                if name in enrolled:
                    manage("players/revoke", dict(player=name))
                    enrolled.remove(name)
            def enroll(name):
                result = manage("players/enroll", dict(player=name))
                subject = b"snowrunner-public-player-id-v1\0" + name.encode("ascii")
                owners[name] = hmac.digest(bytes.fromhex(result["key"]),subject,"sha256")[:16].hex()
                enrolled.add(name)
                cleanup.callback(revoke, name)
                return result
            def issue(name):
                result=manage("codes/issue",dict(world=world,access="private",player=name,ttl_seconds=120))
                cleanup.callback(manage,"codes/revoke",dict(code_id=result["code_id"]))
                return result
            players = tuple("pair_" + secrets.token_hex(6) for _ in range(2))
            verify_owned_pair(fixture.resolve(),home,cert,enroll,issue,revoke,players)
            revoke(players[1])
            events=manage("status")["recent_events"]
            for owner in owners.values():
                transitions=[e["event"] for e in reversed(events) if e.get("player_id")==owner and e.get("world")==world]
                require(transitions==["session_authenticated","session_left"],"Missing or duplicate membership transition")
            return
        player = "codecheck_" + secrets.token_hex(5)
        config = validated(manage("players/enroll", dict(player=player)))
        cleanup.callback(manage, "players/revoke", dict(player=player))
        require(config["world"] != world, "Expected distinct origin and destination worlds")
        invitation = manage("codes/issue", dict(world=world, access="private", player=player, ttl_seconds=120))
        cleanup.callback(manage, "codes/revoke", dict(code_id=invitation["code_id"]))
        if preplaced_reader:
            sys.path.insert(0,str(client_dir.parent/"tools"))
            from verify_preplaced_actor import run
            run(preplaced_reader,config,invitation["code"],context)
            return
        if retail_capture:
            import os
            sys.path.insert(0,str(client_dir.parent/"tools"))
            from verify_native_replay import run
            (home/"enrollment.json").write_text(json.dumps(config))
            state_path=Path(os.environ["LOCALAPPDATA"])/"SnowRunnerDedicatedPOC/native-state.json"
            print(json.dumps(run(retail_capture,home,state_path,code=invitation["code"])))
            return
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
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--pair", action="store_true", help="Verify two native transports, independent entity IDs, a turn and removal")
    mode.add_argument("--retail-capture",type=Path, help="Replay a recorded Black River drive to the parked registered retail receiver")
    mode.add_argument("--preplaced-reader",type=Path,help="Test binding in the opt-in development build using the independent minimap reader directory")
    args = parser.parse_args()
    verify(["ssh", "-i", str(args.identity), "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
            "-o", "StrictHostKeyChecking=yes", "-o", "UserKnownHostsFile=" + str(args.known_hosts),
            args.ssh_host], args.fixture,args.pair,args.retail_capture,args.preplaced_reader)
