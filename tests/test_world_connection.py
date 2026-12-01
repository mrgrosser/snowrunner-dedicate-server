import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"client/poc"), str(ROOT/"client"), str(ROOT/"tools")]
from world_connection import Connection, saved_target, same_pose
from parked_truck import candidates


def map_bytes(x, turn=False, uid=1):
    guid = ("{00000000-0000-0000-0000-%012d}\0" % uid).encode()
    raw = bytearray(b"test\x11\0chevrolet_ck1500\0\x01\0\0\x27\0" + guid)
    basis = (0,0,1,0, 0,1,0,0, -1,0,0,0) if turn else (1,0,0,0, 0,1,0,0, 0,0,1,0)
    for i in range(9):
        raw.extend(struct.pack("<16f", *basis, x+i/4,20,100,1))
    return struct.pack("<I", len(raw)) + zlib.compress(raw) + b"test"


class WorldConnectionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        (self.home/"host.pem").write_text("test")
        self.remote = self.home/"1465360/remote"
        self.remote.mkdir(parents=True)
        (self.remote/"CompleteSave.cfg").write_text(json.dumps({"CompleteSave":{"SslValue":{"garagesData":{}}}}))
        self.level = "level_us_01_01"
        self.base = map_bytes(100)
        self.moved = map_bytes(120, True)
        (self.remote/f"sts_{self.level}.cfg").write_bytes(self.base)
        self.args = SimpleNamespace(remote=self.remote, slot=3, truck=None, reserve_existing=None)
        self.cfg = {"world":"world", "player":"guest"}
        self.manifest = {"level":self.level, "world":"world", "hour":12, "revision":1}
        self.checkpoint = None
        self.revision = 0
        self.vehicle = "a"*32

        def api(conn, route, body=None):
            if route == "vehicles/checkpoint" and body is not None:
                self.assertEqual(body["expected_revision"], self.revision)
                self.checkpoint = json.loads(json.dumps(body["target"]))
                self.revision += 1
            return {"world":"world","vehicle":self.vehicle,"revision":self.revision,"checkpoint":self.checkpoint}
        self.addCleanup(patch.stopall)
        patch.object(Connection, "api", api).start()
        patch("world_connection.game_closed").start()
        patch("world_connection.time.sleep").start()
        patch("world_connection.write_config").start()

    def connect(self):
        conn = Connection(self.home, self.cfg, self.args, self.manifest)
        conn.enter()
        return conn

    def test_capture_reconnect_restores_position_and_orientation_with_backup(self):
        conn = self.connect()
        self.assertEqual(self.revision, 1)
        conn.map_file.write_bytes(self.moved)
        conn.capture()
        self.assertEqual(self.revision, 2)
        self.assertEqual(self.checkpoint["orientation"], [0,0,1,0,1,0,-1,0,0])
        conn.capture()
        self.assertEqual(self.revision, 2)
        conn.map_file.write_bytes(self.base)
        restored = self.connect()
        identity, = candidates(self.base)
        self.assertTrue(same_pose(saved_target(restored.map_file.read_bytes(), identity, self.level), self.checkpoint))
        self.assertEqual(next((self.home/"backups").glob("*.bak")).read_bytes(), self.base)
        self.assertEqual((self.remote/f"sts_{self.level}.cfg").read_bytes(), self.base)
        self.assertEqual(self.revision, 2)

    def test_unwitnessed_campaign_and_foreign_vehicle_are_never_restored(self):
        conn = self.connect()
        original = conn.campaign.read_bytes()
        conn.campaign.write_bytes(original + b"\0")
        with self.assertRaisesRegex(ValueError, "outside a witnessed session"):
            self.connect()
        conn.campaign.write_bytes(original)
        foreign = map_bytes(88, uid=2)
        conn.map_file.write_bytes(foreign)
        with self.assertRaisesRegex(ValueError, "absent"):
            self.connect()
        self.assertEqual(conn.map_file.read_bytes(), foreign)

    def test_lost_reply_and_conflicting_pending_update(self):
        conn = self.connect()
        identity, = candidates(self.base)
        moved = saved_target(self.moved, identity, self.level)
        conn.state["pending"] = {"target":moved,"expected_revision":self.revision}
        conn.save()
        self.revision += 1
        self.checkpoint = moved
        self.connect()
        self.assertEqual(self.revision, 2)
        conn.state["pending"] = {"target":saved_target(self.base, identity,self.level),"expected_revision":1}
        conn.save()
        with self.assertRaisesRegex(ValueError,"conflicting"):
            self.connect()

    def test_only_explicit_digest_can_adopt_an_existing_test_slot(self):
        dest = self.remote/"CompleteSave2.cfg"
        dest.write_text(json.dumps({"CompleteSave2":{"SslValue":{"lastLoadedLevel":self.level,"saveId":42}}}))
        with self.assertRaisesRegex(ValueError, "No empty slot"):
            self.connect()
        self.args.reserve_existing = "0"*64
        with self.assertRaisesRegex(ValueError, "approval hash"):
            self.connect()
        data = dest.read_bytes()
        self.args.reserve_existing = hashlib.sha256(data).hexdigest()
        self.connect()
        self.assertEqual(dest.read_bytes(), data)


if __name__ == "__main__":
    unittest.main()
