import sqlite3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from lan_world import WorldEndpoint, change, signed
from world_store import migrate


class LanWorldTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        migrate(self.db)
        self.key = b"k" * 32
        self.endpoint = WorldEndpoint(self.db, "test", {"driver": self.key})
        self.body = b"SRW1 driver 1700000000 " + b"a" * 32 + b" level_us_01_01 600 0"
        change(self.db, "test", "level_us_01_01", 12)

    def test_authenticated_revision_and_replay(self):
        packet = signed(self.key, self.body)
        expected = b"SRW1 " + b"a" * 32 + b" test level_us_01_01 1 12"
        self.assertEqual(self.endpoint.handle(packet, 1700000000), signed(self.key, expected))
        self.assertIsNone(self.endpoint.handle(packet, 1700000000))
        change(self.db, "test", "level_us_01_01", 22)
        fresh = self.body.replace(b"a" * 32, b"b" * 32)
        self.assertEqual(self.endpoint.handle(signed(self.key, fresh), 1700000000),
                         signed(self.key, expected.replace(b"a" * 32, b"b" * 32).replace(b"1 12", b"2 22")))

    def test_invalid_requests(self):
        self.assertIsNone(self.endpoint.handle(signed(b"wrong", self.body), 1700000000))
        self.assertIsNone(self.endpoint.handle(signed(self.key, self.body), 1700000040))
        self.assertIsNone(self.endpoint.handle(b"", 1700000000))

    def test_live_driver_pose_is_ordered_authenticated_and_expires(self):
        timestamp = 1700000000
        nonce = b"a" * 32
        observer_key = b"o" * 32
        self.endpoint.keys["observer"] = observer_key
        def request(player, key, stamp, level, command, now=timestamp):
            body = b" ".join((b"SRP1", player, str(stamp).encode(), nonce, level, command))
            return self.endpoint.handle(signed(key, body), now)

        level = b"level_us_01_01"
        stamp = timestamp * 1000
        pose = b"-1200 3000 4000 -9000"
        put = b"put " + pose
        self.assertIsNone(request(b"driver", observer_key, stamp, level, put))
        self.assertIsNotNone(request(b"driver", self.key, stamp, level, put))
        self.assertIsNone(request(b"driver", self.key, stamp-1, level, put))
        expected = signed(observer_key, b"SRP1 " + nonce + b" " + str(stamp).encode() + b" " + pose)
        self.assertEqual(request(b"observer", observer_key, stamp, level, b"get driver"), expected)
        empty = signed(observer_key, b"SRP1 " + nonce + b" empty")
        self.assertEqual(request(b"observer", observer_key, stamp, b"level_other", b"get driver"), empty)
        self.assertEqual(request(b"observer", observer_key, stamp+3000, level, b"get driver", timestamp+3), empty)
