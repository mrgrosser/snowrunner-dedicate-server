"""Exercise the actual ZIP against an isolated loopback server and temporary Steam layout."""
import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import zipfile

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
            original = json.dumps({"CompleteSave":{"SslValue":{"garagesData":{}}}}).encode()
            (remote / "CompleteSave.cfg").write_bytes(original)
            client("prepare", "--slot", 4, "--remote", remote)
            assert (remote / "CompleteSave3.cfg").is_file()
            client("prepare", "--slot", 4, "--remote", remote, succeeds=False)
            assert (remote / "CompleteSave.cfg").read_bytes() == original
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
              "authenticated TLS, disposable checkpoint, occupied-slot refusal, revoked credential and uninstall.")


if __name__ == "__main__":
    main()
