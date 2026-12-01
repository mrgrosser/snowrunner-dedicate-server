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
import threading
import zipfile
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "server"))
from runtime import Config, Runtime, serve


def port(kind=socket.SOCK_STREAM):
    with socket.socket(type=kind) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--zip", type=Path, required=True)
    p.add_argument("--licensed-exe", type=Path, required=True)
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

        def client(*args, succeeds=True):
            result = subprocess.run([str(exe), *map(str, args)], capture_output=True, text=True,
                                    timeout=20, env=env)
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
            runtime.revoke("test_guest")
            client("diagnose", succeeds=False)
        finally:
            stop.set()
            worker.join(5)
            runtime.db.close()
        client("uninstall")
        assert loader.exists() and not (game / "DedicatedLink.asi").exists()
        assert (remote / "CompleteSave3.cfg").is_file()
        assert not (root / "profile/SnowRunnerDedicatedPOC/connection.ini").exists()
        print("Packaged EXE passed collision refusal, shared loader preservation, install, upgrade, enrollment, "
              "authenticated TLS, checkpoint staging, clock, discovery and CK1500 pose round-trip, "
              "stale hash and occupied-slot refusal, revoked credential and uninstall.")


if __name__ == "__main__":
    main()
