"""Run two native transport clients on loopback using a synthetic chassis on a banked slope."""
import json
import math
from pathlib import Path
import queue
import shutil
import subprocess
import threading

from manager import request, validated, write_config


class NativeClient:
    def __init__(self, fixture, home):
        self.process = subprocess.Popen([str(fixture), str(home)], text=True, stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
        self.replies = queue.Queue()
        self.reader = threading.Thread(target=self.read, daemon=True)
        self.reader.start()

    def read(self):
        for line in self.process.stdout:
            self.replies.put(line.strip())

    def send(self, command):
        self.process.stdin.write(command + "\n")
        self.process.stdin.flush()
        try:
            reply = self.replies.get(timeout=4)
        except queue.Empty as exc:
            status = self.process.poll()
            if status is not None:
                raise RuntimeError(f"Native transport fixture exited with code {status:#x}") from exc
            raise RuntimeError("Native transport test client timed out") from exc
        if reply != "ok":
            raise RuntimeError("Native transport test command failed: " + command.split()[0])

    def close(self):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=3)
        self.reader.join(timeout=2)
        self.process.stdout.close()


def run(fixture, root, runtime):
    from contextlib import ExitStack
    with ExitStack() as stack:
        clients = {}
        for role in ("sender", "receiver"):
            home = root / role
            home.mkdir()
            shutil.copyfile(runtime.cfg.config/"host.pem", home/"host.pem")
            cfg = validated(runtime.enroll(role))
            session = request(home, cfg, "world-session", json.dumps({"world":cfg["world"]}), scoped=False)
            cfg.update(session=session["session"], udp_key=session["udp_key"], require_session="1")
            client = NativeClient(fixture,home)
            stack.callback(client.close)
            if role == "sender":
                vehicle = request(home, cfg, "vehicles/register", json.dumps(
                    {"identity":"000000000000abcd","anchor":"64","map":"level_us_01_01"}))["vehicle"]
                cfg.update(vehicle=vehicle, verified_pid=str(client.process.pid), verified_binding="1")
            write_config(home,cfg)
            client.send("connect")
            clients[role] = client
        samples = [([12000,50000,-10000,0], [1,0,0,0,1,0,0,0,1]),
                   ([32000,51900,-10340,4500], [.707106781,-.707106781,0,.612372436,.612372436,-.5,
                                                 .353553391,.353553391,.866025404])]
        for sequence, (position, basis) in enumerate(samples, 1):
            clients["sender"].send("put 1 " + " ".join(map(str,position+basis)))
            clients["receiver"].send("receive")
            status = json.loads((root/"receiver/native-state.json").read_bytes())
            peer, = status["peers"]
            assert status["authenticated"] and status["world"] == runtime.world and status["level"] == "level_us_01_01"
            assert peer["player"] == "sender" and peer["vehicle"] == vehicle and peer["updates"] == sequence
            assert peer["position_mm"] == position[:3] and peer["heading_centideg"] == position[3]
            assert math.dist(peer["orientation"],basis) < .000002
        assert peer["changes"] == 1
        clients["sender"].send("put 2 " + " ".join(map(str,position+basis)))
        clients["receiver"].send("receive")
        peer, = json.loads((root/"receiver/native-state.json").read_bytes())["peers"]
        assert peer["updates"] == 3 and "vehicle" not in peer and "orientation" not in peer
        print("Two native clients exchanged two signed XYZ, heading and complete basis samples over UDP. "
              "The registered vehicle persisted across the turn and slope. Changing chassis generation "
              "removed its ID and basis from the next receiver sample.", flush=True)


def verify_steam_start(fixture, managed_home, runtime):
    original_pem = (managed_home/"host.pem").read_bytes()
    (managed_home/"host.pem").write_text("invalid test certificate")
    native = NativeClient(fixture,managed_home)
    try:
        native.send("expect-denied")
    finally:
        native.close()
        (managed_home/"host.pem").write_bytes(original_pem)
    assert "test_guest" not in runtime.world_api.selected
    native = NativeClient(fixture,managed_home)
    try:
        native.send("connect-title")
        status = json.loads((managed_home/"native-state.json").read_bytes())
        assert status["authenticated"] and status["level"] == "level_main_menu" and status["world"] == runtime.world
        assert status["assigned_level"] == "level_us_01_01" and len(status["entry_session"]) == 32
        active = runtime.world_api.selected["test_guest"]["session"]
        assert status["entry_session"] != active
        other = NativeClient(fixture,managed_home)
        try:
            other.send("expect-denied")
        finally:
            other.close()
        assert runtime.world_api.selected["test_guest"]["session"] == active
        assert "udp_key" not in (managed_home/"connection.ini").read_text()
        from lan_world import change
        with runtime.lock:
            change(runtime.db, "title_alaska", "level_us_02_01", 8)
        native.send("choose-title title_alaska")
        switched = json.loads((managed_home/"native-state.json").read_bytes())
        assert switched["authenticated"] and switched["world"] == "title_alaska"
        assert switched["level"] == "level_main_menu" and switched["assigned_level"] == "level_us_02_01"
        assert switched["entry_session"] != status["entry_session"]
        assert runtime.world_api.selected["test_guest"]["session"] != active
        assert "title_alaska" not in (managed_home/"connection.ini").read_text()
        invitation = runtime.world_api.codes.issue(runtime.world, "private", "test_guest", 60)
        native.send("redeem-title " + invitation["code"])
        redeemed = json.loads((managed_home/"native-state.json").read_bytes())
        assert redeemed["authenticated"] and redeemed["world"] == runtime.world
        assert redeemed["assigned_level"] == "level_us_01_01"
        assert redeemed["entry_session"] != switched["entry_session"]
        assert invitation["code"] not in (managed_home/"connection.ini").read_text()
    finally:
        native.close()


def verify_owned_pair(fixture, root, certificate, enroll, issue, revoke, players_to_test):
    """Run the actual code-to-session and witness consumers with synthetic CK1500 inputs."""
    from contextlib import ExitStack
    import time
    from manager import enable_steam_start
    with ExitStack() as stack:
        players = {}
        for player in players_to_test:
            home = root / player
            home.mkdir()
            shutil.copyfile(certificate,home/"host.pem")
            enable_steam_start(home,validated(enroll(player)))
            private = issue(player)
            native = NativeClient(fixture,home)
            stack.callback(native.close)
            native.send("connect-title")
            native.send("redeem-title "+private["code"])
            entry = json.loads((home/"native-state.json").read_bytes())["entry_session"]
            native.send("enter-pickup-map")
            # Same native descriptor on both clients must still yield two independent owners.
            (home/"pickup-witness.txt").write_text(
                f"{entry} {native.process.pid} 1 {time.time_ns()//1_000_000} 000000000000abcd 64\n")
            native.send("witness 1")
            players[player] = native,home
        orientation="1 0 0 0 1 0 0 0 1"
        for i,(native,_) in enumerate(players.values()):
            native.send(f"put 1 {i*2000} 500 0 0 "+orientation)
        ids=set()
        for i,(who,(native,home)) in enumerate(players.items()):
            native.send("receive")
            state=json.loads((home/"native-state.json").read_bytes())
            peer,=state["peers"]
            assert peer["player"]!=who and peer["vehicle"]!=state["vehicle"]
            assert peer["position_mm"]==[(1-i)*2000,500,0]
            ids.add(peer["vehicle"])
        assert len(ids)==2
        left,right=players_to_test
        players[left][0].send("put 1 20000 500 1000 9000 0 0 1 0 1 0 -1 0 0")
        players[right][0].send("receive")
        turned,=json.loads((players[right][1]/"native-state.json").read_bytes())["peers"]
        assert turned["player"]==left and turned["position_mm"]==[20000,500,1000]
        assert turned["heading_centideg"]==9000 and turned["orientation"]==[0,0,1,0,1,0,-1,0,0]
        revoke(left)
        players[right][0].send("receive")
        assert not json.loads((players[right][1]/"native-state.json").read_bytes())["peers"]
    print("Two code-joined Windows transports registered distinct owned entities and observed removal on revocation.")
