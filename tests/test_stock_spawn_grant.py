import sqlite3
import unittest

from server.world_store import dispatch, migrate
from tools.issue_stock_spawn import WORLD, issue


class StockSpawnGrantTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        migrate(self.db)

    def test_one_destination_one_receiver_one_window(self):
        challenge = "a" * 32
        grant = issue(self.db, dispatch, challenge, 123, 1000)
        self.assertEqual(grant["target_mm"], [91829, 31968, 14339])
        self.assertEqual(issue(self.db, dispatch, challenge, 123, 1001), grant)
        for nonce, pid, now in ((challenge, 124, 1001), ("b" * 32, 123, 1001),
                                (challenge, 123, grant["expires_ms"])):
            with self.subTest(pid=pid, now=now), self.assertRaises(ValueError):
                issue(self.db, dispatch, nonce, pid, now)
        record = dispatch(self.db, {"op": "get", "world": WORLD})
        self.assertEqual(record["revision"], 1)
        self.assertEqual(record["state"]["clock_hour"], 12)
        self.assertEqual(record["state"]["stock_spawn_grants"], {challenge: grant})
        next_grant = issue(self.db, dispatch, "b" * 32, 124, grant["expires_ms"])
        self.assertEqual(next_grant["revision"], 2)
