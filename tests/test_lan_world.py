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
