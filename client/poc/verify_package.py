"""Exercise the actual ZIP against an isolated loopback server and temporary Steam layout."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import struct
import sys
import tempfile
import time
from types import SimpleNamespace
import threading
import zipfile
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "server"))
from runtime import Config, Runtime, serve

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parents[1] / "tools")]
from manager import request, settings
from world_connection import Connection, same_pose, saved_target


def port(kind=socket.SOCK_STREAM):
    with socket.socket(type=kind) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--zip", type=Path, required=True)
    p.add_argument("--licensed-exe", type=Path, required=True)
    p.add_argument("--transport-fixture", type=Path, required=True,
                   help="Release build of the native transport test executable")
    p.add_argument("--verify-play-mode", action="store_true",
                   help="Also switch the temporary installation's modes (Steam signed in, no live game or lease)")
    a = p.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        with zipfile.ZipFile(a.zip) as archive:
            archive.extractall(root / "kit")
        game = root / "game"
        game.mkdir()
        shutil.copyfile(a.licensed_exe, game / "SnowRunner.exe")
        env = dict(os.environ, LOCALAPPDATA=str(root / "profile"))
        exe = root / "kit/SnowRunnerClient.exe"

        def client(*args, succeeds=True, input_text=None):
            result = subprocess.run([str(exe), *map(str, args)], capture_output=True, text=True,
                                    timeout=20, env=env, input=input_text)
            if (result.returncode == 0) != succeeds:
                raise RuntimeError(result.stdout + result.stderr)
            return result.stdout

        loader = game / "dinput8.dll"
        loader.write_bytes(b"unrelated existing loader")
        client("install", "--game-bin", game, succeeds=False)
        assert loader.read_bytes() == b"unrelated existing loader"
        shutil.copyfile(root / "kit/payload/dinput8.dll", loader)
        client("install", "--game-bin", game)
        client("install", "--game-bin", game)
        if a.verify_play_mode:
            marker = root / "profile/SnowRunnerDedicatedPOC/ordinary-play"
            assert "ordinary" in client("play-mode", "ordinary") and marker.is_file()
            assert "managed" in client("play-mode", "managed") and not marker.exists()
        cfg = Config(root/"data", root/"config", "testing", "127.0.0.1", port(socket.SOCK_DGRAM),
                     port(), port(), root/"config/admin.token", "test")
        runtime = Runtime(cfg)
        stop = threading.Event()
        worker = threading.Thread(target=serve, args=(runtime, stop, "127.0.0.1"))
        worker.start()
        try:
            enrollment = root / "player.json"
            enrollment.write_text(json.dumps(runtime.enroll("test_guest")))
            client("configure", "--enrollment", enrollment, "--cert", cfg.config/"host.pem")
            assert "Authenticated HTTPS" in client("diagnose")
            shutil.copyfile(enrollment, root/"kit/enrollment.json")
            shutil.copyfile(cfg.config/"host.pem", root/"kit/host.pem")
            assert "authenticated" in client("setup", "--game-bin", game)
            (root/"kit/enrollment.json").unlink()
            client("setup", "--game-bin", game, succeeds=False)
            (root/"kit/host.pem").unlink()
            assert "Installed and authenticated to testing." in client("setup", "--game-bin", game)
            remote = root / "1465360/remote"
            remote.mkdir(parents=True)
            level = "level_us_01_01"
            flags = {"US_01_01_W1":True, "US_01_01_W3":False}
            original = json.dumps({"CompleteSave":{"SslValue":{"garagesData":{},
                "watchPointsData":{"data":{level:flags}}}}}).encode()
            (remote / "CompleteSave.cfg").write_bytes(original)
            guid = b"{00000000-0000-0000-0000-000000000001}\0"
            contents = bytearray(b"test\x11\x00chevrolet_ck1500\0\x01\x00\0\x27\x00" + guid)
            for i in range(9):
                contents.extend(struct.pack("<16f", 1,0,0,0, 0,1,0,0, 0,0,1,0, 100+i/4,20,100,1))
            raw_map = struct.pack("<I", len(contents)) + zlib.compress(contents) + contents[:4]
            (remote / f"sts_{level}.cfg").write_bytes(raw_map)
            client("prepare", "--slot", 4, "--remote", remote)
            assert (remote / "CompleteSave3.cfg").is_file()
            client("prepare", "--slot", 4, "--remote", remote, succeeds=False)
            assert (remote / "CompleteSave.cfg").read_bytes() == original
            truck = hashlib.sha256(guid).hexdigest()[:16]
            assert truck in client("campaign", "inspect")
            current = remote / "CompleteSave3.cfg"
            expected = hashlib.sha256(current.read_bytes()).hexdigest()
            client("campaign", "clock-apply", "--expected", "0"*64, succeeds=False)
            client("campaign", "clock-apply", "--expected", expected)
            client("campaign", "discovery-report")
            expected = hashlib.sha256(current.read_bytes()).hexdigest()
            client("campaign", "discovery-apply", "--expected", expected)
            client("campaign", "pose-capture", "--truck", truck)
            client("campaign", "pose-apply", "--truck", truck, "--expected", hashlib.sha256(raw_map).hexdigest())
            assert (remote / f"sts_{level}.cfg").read_bytes() == raw_map
            assert "testing" in client("worlds")
            assert "Installed and authenticated to testing." in client("setup","--game-bin",game,"--choose-launch",input_text="\n")
            assert not (root/"profile/SnowRunnerDedicatedPOC/steam-start.ini").exists()
            assert "Steam launch" in client("setup","--game-bin",game,"--choose-launch",input_text="y\n")
            marker = root/"profile/SnowRunnerDedicatedPOC/steam-start.ini"
            enabled = marker.read_bytes()
            client("setup","--game-bin",game,"--choose-launch",input_text="\n")
            assert marker.read_bytes() == enabled
            assert "disabled" in client("setup","--game-bin",game,"--choose-launch",input_text="n\n")
            assert not marker.exists()
            client("setup","--game-bin",game,"--choose-launch",input_text="y\n")
            assert marker.read_bytes() == enabled
            managed_home = root/"profile/SnowRunnerDedicatedPOC"
            from verify_transport import verify_steam_start
            verify_steam_start(a.transport_fixture.resolve(), managed_home, runtime)
            assert "disabled" in client("steam-start","disable")
            assert not (managed_home/"steam-start.ini").exists()
            print("Native startup authenticated the title map. Wrong certificate and competing launch were rejected.",flush=True)
            join = ("connect", "--world", "testing", "--remote", remote, "--slot", 4, "--prepare-only")
            client(*join)
            from verify_transport import run as verify_transport
            verify_transport(a.transport_fixture.resolve(strict=True),root,runtime)
            home = root/"profile/SnowRunnerDedicatedPOC"
            player = settings(home)
            binding = request(home, player, "world-session", json.dumps({"world":"testing"}), scoped=False)
            player["session"] = binding["session"]
            initial = saved_target(raw_map, truck, level)
            args = SimpleNamespace(remote=remote,slot=4,truck=None,reserve_existing=None)
            manager = Connection(home,player,args,binding)
            manager.enter()
            assert "vehicle" not in manager.state
            manager.map_file.write_bytes(raw_map)
            # Both events can land on one Windows wall-clock tick in this synthetic fixture.
            stamp = max(time.time_ns(), manager.started_ns + 50_000_000)
            os.utime(manager.map_file, ns=(stamp, stamp))
            assert manager.map_file.stat().st_mtime_ns > manager.started_ns
            for unused in range(2):
                time.sleep(.55)
                receipt = dict(world="testing",player=player["player"],level=level,authenticated=True,
                               observation_id=player["observation_id"], binding=1,game_pid=1,
                               captured_at_ms=time.time_ns()//1000000, position_m=initial["position"],
                               orientation=initial["orientation"])
                (home/"native-state.json").write_text(json.dumps(receipt))
                manager.capture()
            reg = request(home, player, "vehicles/register", json.dumps({k:initial[k] for k in ("map","anchor","identity")}))
            assert reg["revision"] == 1 and same_pose(reg["checkpoint"], initial)
            player["vehicle"] = reg["vehicle"]
            target = dict(initial, position=[120,20,105], orientation=[0,0,1,0,1,0,-1,0,0])
            request(home, player, "vehicles/checkpoint", json.dumps({"target":target,"expected_revision":1}))
            request(home, player, "world-session/leave", "{}")
            stop.set()
            worker.join(5)
            assert not worker.is_alive()
            runtime.db.close()
            runtime = Runtime(cfg)
            stop = threading.Event()
            worker = threading.Thread(target=serve,args=(runtime,stop,"127.0.0.1"))
            worker.start()
            assert "Restored verified vehicle checkpoint at revision 2" in client(*join)
            dst = remote / f"3_sts_{level}.cfg"
            assert same_pose(saved_target(dst.read_bytes(), truck, level), target)
            assert (remote / f"sts_{level}.cfg").read_bytes() == raw_map
            assert (remote/"CompleteSave.cfg").read_bytes() == original
            stale = current.read_bytes() + b"\0"
            current.write_bytes(stale)
            client(*join, succeeds=False)
            assert current.read_bytes() == stale
            runtime.revoke("test_guest")
            client("diagnose", succeeds=False)
        finally:
            stop.set()
            worker.join(5)
            runtime.db.close()
        client("uninstall")
        assert loader.exists() and not (game / "DedicatedLink.asi").exists()
        assert not (game / "PickupWitness.exe").exists()
        assert (remote / "CompleteSave3.cfg").is_file()
        assert not (root / "profile/SnowRunnerDedicatedPOC/connection.ini").exists()
        print("Packaged EXE passed collision refusal, shared loader preservation, install, upgrade, enrollment, "
              "authenticated TLS, checkpoint staging, clock, discovery and CK1500 pose round-trip, "
              "managed world selection, owned vehicle registration, full-pose restore after a real service restart, "
              "foreign campaign, stale hash and occupied-slot refusal, revoked credential and uninstall.")


if __name__ == "__main__":
    main()
