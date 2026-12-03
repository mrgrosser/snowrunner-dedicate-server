"""Round-trip generated CompleteSave files through the real SQLite campaign operations."""
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / name) for name in ("client/poc", "tools", "server")]
import canonical_sync as bridge
import canonical_campaign as api


class SyncTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE worlds (id TEXT PRIMARY KEY, revision INTEGER, state TEXT)")
        fixture = dict(active_map=bridge.LEVEL, maps={bridge.LEVEL: dict(discovery={})})
        self.db.execute("INSERT INTO worlds VALUES ('test',1,?)", (json.dumps(fixture),))
        api.schema(self.db)
        self.owner = "first"
        self.calls = []
        self.make_slot("a", bridge.LEVEL, 100)
        self.approve()

    def make_slot(self, folder, level, money):
        self.work = self.root / folder
        self.work.mkdir()
        self.path = self.work / "CompleteSave.cfg"
        self.journal = self.root / (folder + ".json")
        save = dict(lastLoadedLevel=level, saveId=1, finishedObjs=["opaque"],
                    persistentProfileData=dict(rank=11, money=money, ownedTrucks={"example": 1},
                                               trucksInWarehouse=[{"accessory": "unchanged"}]),
                    watchPointsData={"data": {level: {"US_01_01_W1": True, "unknown_tower": True}}})
        self.write(save)

    def write(self, save):
        self.path.write_bytes(json.dumps({"CompleteSave": {"SslValue": save, "unknown": [1]}}).encode() + b"\0\0")

    def read(self):
        return json.loads(self.path.read_bytes().rstrip(b"\0"))["CompleteSave"]["SslValue"]

    def approve(self):
        self.db.execute("INSERT INTO campaign_seed_approval VALUES (?,?,?)",
                        ("test", self.owner, hashlib.sha256(self.path.read_bytes()).hexdigest()))
        self.db.commit()

    def exchange(self, path, payload):
        if path == "campaign/state":
            return api.state(self.db, payload["world"], self.owner)
        self.assertEqual(path, "campaign/commit")
        self.calls.append(payload)
        try:
            return api.commit(self.db, self.owner, payload)
        except api.CampaignConflict as error:
            error.status = 409
            raise

    def sync(self, action, exchange=None):
        return bridge.sync(self.work, self.journal, 1, action, "test", exchange or self.exchange,
                           enrollment=self.owner)

    def test_seed_publish_rebuild_and_preserve_unknowns(self):
        original = self.path.read_bytes()
        seeded = self.sync("seed")
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(seeded["towers"], ["US_01_01_W1"])
        save = self.read()
        save["persistentProfileData"]["money"] += 20
        save["watchPointsData"]["data"][bridge.LEVEL]["US_01_01_W3"] = True
        self.write(save)
        result = self.sync("publish")
        self.assertEqual(result["profile"]["money"], 120)
        self.assertIn("US_01_01_W3", result["towers"])
        self.make_slot("reconstructed", bridge.LEVEL, 100)
        self.sync("pull")
        self.assertEqual(self.read(), save)
        self.assertTrue(self.path.read_bytes().endswith(b"\0\0"))
        self.assertTrue(any(self.root.glob("canonical-before-*.bak")))

    def test_reply_loss_reuses_same_transaction_and_local_projection_recovers(self):
        def drop_reply(path, body):
            result = self.exchange(path, body)
            if path.endswith("commit"):
                raise TimeoutError("simulated lost response")
            return result
        with self.assertRaises(TimeoutError):
            self.sync("seed", drop_reply)
        self.sync("seed")
        self.assertEqual(self.calls[0], self.calls[1])
        self.assertEqual(self.exchange("campaign/state", {"world": "test"})["profile_revision"], 1)
        self.make_slot("rebuild", bridge.LEVEL, 1)
        real_json = bridge._json

        def fail_after_write(path, book):
            if book["pending"] is None:
                raise OSError("simulated interruption before journal finalization")
            real_json(path, book)
        with patch.object(bridge, "_json", side_effect=fail_after_write), self.assertRaises(OSError):
            self.sync("pull")
        self.assertEqual(self.read()["persistentProfileData"]["money"], 100)
        self.sync("pull")
        self.assertIsNone(json.loads(self.journal.read_bytes())["pending"])

    def test_independent_import_with_no_black_river_table(self):
        self.sync("seed")
        self.owner = "visitor"
        self.make_slot("visitor", "level_us_02_01", 99)
        original = self.path.read_bytes()
        result = self.sync("import")
        self.assertEqual(result["profile"]["money"], 99)
        self.assertEqual(result["towers"], ["US_01_01_W1"])
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(self.sync("publish")["towers"], ["US_01_01_W1"])
        self.owner = "first"
        with self.assertRaisesRegex(ValueError, "different working copy"):
            self.sync("pull")

    def test_fresh_managed_pull_preserves_untracked_progress_on_disk(self):
        self.sync("seed")
        self.make_slot("fresh", bridge.LEVEL, 7)
        original = self.path.read_bytes()
        manifest = {self.path.name: hashlib.sha256(original).hexdigest()}
        (self.work.parent / "original.json").write_text(json.dumps(manifest))
        save = self.read()
        save["persistentProfileData"]["money"] = 17
        self.write(save)
        untracked = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, "Untracked progression"):
            self.sync("pull")
        self.assertEqual(self.path.read_bytes(), untracked)
        self.assertIn(untracked, [p.read_bytes() for p in self.root.glob("canonical-before-*.bak")])
        self.path.write_bytes(original)
        self.assertEqual(self.sync("pull")["profile"]["money"], 100)

    def test_server_regression_cannot_roll_back_working_discovery(self):
        old = self.sync("seed")
        original = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, "history precedes"):
            self.sync("pull", lambda *args: dict(old, towers=[]))
        self.assertEqual(self.path.read_bytes(), original)

    def test_diverging_progress_and_vehicle_identity(self):
        self.sync("seed")
        independent = self.work, self.path, self.journal
        self.make_slot("second-device", bridge.LEVEL, 100)
        self.sync("pull")
        save = self.read()
        save["persistentProfileData"]["money"] = 200
        self.write(save)
        self.sync("publish")
        self.work, self.path, self.journal = independent
        save = self.read()
        save["persistentProfileData"]["money"] = 101
        self.write(save)
        original = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, "unpublished"):
            self.sync("pull")
        with self.assertRaisesRegex(ValueError, "profile_revision_conflict"):
            self.sync("publish")
        self.assertEqual(self.path.read_bytes(), original)
        self.assertTrue(any(self.root.glob("canonical-conflict-*.json")))
        save["persistentProfileData"]["ownedTrucks"] = {}
        self.write(save)
        with self.assertRaisesRegex(ValueError, "ownership"):
            self.sync("pull")
