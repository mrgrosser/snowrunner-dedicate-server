"""Run the production pinned launcher and frozen witness against a temporary campaign."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zipfile
import zlib

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1] / "tools")]
from manager import install, replace
from witness_pickup import enroll
from world_connection import saved_target


def verify(archive_path, launcher):
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        profile = root / "profile" / "SnowRunnerDedicatedPOC"
        game = root / "game"
        remote = root / "1465360" / "remote"
        profile.mkdir(parents=True)
        game.mkdir()
        remote.mkdir(parents=True)
        with zipfile.ZipFile(archive_path) as archive:
            archive.extractall(root / "kit")
        install(game, root / "kit/payload", profile)
        runner = Path(shutil.copy2(launcher, game))
        cfg = dict(world="test_world", player="test_driver")
        cert = b"synthetic pin"
        (profile / "host.pem").write_bytes(cert)
        slot = 2
        registry = dict(cfg, slot=slot, remote=str(remote), server_cert=hashlib.sha256(cert).hexdigest())
        (profile / "disposable.json").write_text(json.dumps(registry))
        level = "level_us_01_01"
        campaign = remote / "CompleteSave1.cfg"
        campaign.write_text(json.dumps({"CompleteSave1": {"SslValue": {"saveId": slot, "lastLoadedLevel": level}}}))
        env = dict(os.environ, LOCALAPPDATA=str(profile.parent))
        def refused():
            p = subprocess.run([runner, profile], input="start\n", text=True, capture_output=True,
                               timeout=10, check=True, env=env)
            assert p.stdout.strip() == "refused", p.stdout
        refused()  # No opt-in.
        enroll(profile, None, cfg, {cfg["world"]})
        helper = game / "PickupWitness.exe"
        with helper.open("ab") as stream:
            stream.write(b"X")
        refused()  # Installed executable no longer matches the extension pin.
        shutil.copyfile(root / "kit/SnowRunnerClient.exe", helper)
        fixture = subprocess.Popen([runner, profile], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   text=True, env=env)
        try:
            entry = "0"*31+"1"
            base = dict(cfg, entry_session=entry, game_pid=fixture.pid, authenticated=True,
                        assigned_level=level, observation_id="")
            def publish(**values):
                value = dict(base, captured_at_ms=time.time_ns()//1_000_000)
                value.update(values)
                replace(profile / "native-state.json", json.dumps(value).encode())
            publish(level="level_main_menu")
            fixture.stdin.write("start\n")
            fixture.stdin.flush()
            assert fixture.stdout.readline().strip() == "started"
            for unused in range(4):
                publish(level="", authenticated=False, assigned_level="", entry_session="")
                time.sleep(.55)
            guid = b"{00000000-0000-0000-0000-000000000001}\0"
            truck = hashlib.sha256(guid).hexdigest()[:16]
            content = bytearray(b"test\x11\x00chevrolet_ck1500\0\x01\x00\0\x27\x00" + guid)
            for i in range(9):
                content.extend(struct.pack("<16f", 1,0,0,0, 0,1,0,0, 0,0,1,0, 100+i/4,20,100,1))
            raw = struct.pack("<I", len(content)) + zlib.compress(content) + content[:4]
            map_file = remote / f"1_sts_{level}.cfg"
            map_file.write_bytes(raw)
            original = campaign.read_bytes()
            target = saved_target(raw, truck, level)
            receipt = profile / "pickup-witness.txt"
            for unused in range(24):
                publish(level=level, binding=3, position_m=target["position"], orientation=target["orientation"])
                time.sleep(.55)
                if receipt.exists():
                    break
                # Keep the synthetic save within the game's autosave correlation window.
                if unused == 12:
                    os.utime(map_file)
            values = receipt.read_text().split()
            assert values[:3] == [entry, str(fixture.pid), "3"] and values[4:] == [truck, str(target["anchor"])]
            assert campaign.read_bytes() == original and map_file.read_bytes() == raw
        finally:
            fixture.stdin.close()
            fixture.wait(timeout=5)
        # Windows keeps a frozen process image open briefly after its receipt is flushed.
        for attempt in range(20):
            try:
                helper.rename(game / "released-helper.exe")
                break
            except PermissionError:
                time.sleep(.15)
        print("Packaged automatic witness passed no-consent refusal, changed-helper refusal, title-scoped "
              "background launch, saved/live pickup association, and read-only campaign verification.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("zip", type=Path)
    p.add_argument("fixture", type=Path)
    args = p.parse_args()
    verify(args.zip, args.fixture)
