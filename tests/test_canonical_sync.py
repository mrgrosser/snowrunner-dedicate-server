"""Round-trip generated CompleteSave files through the real SQLite campaign operations."""
import hashlib
import json
from contextlib import nullcontext
import os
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
import managed_slot


class SyncTest(unittest.TestCase):
    def setUp(self):
        parent = tempfile.gettempdir()
        if os.name == "nt" and not parent.startswith("\\\\?\\"):
            parent = "\\\\?\\" + parent
        tmp = tempfile.TemporaryDirectory(dir=parent)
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

    def sync(self, action, exchange=None, **options):
        return bridge.sync(self.work, self.journal, 1, action, "test", exchange or self.exchange,
                           enrollment=self.owner, **options)

    def restored(self):
        # Simulate the evidence emitted by the separately tested native-slot
        # mount/restore. The client has no authority to infer a return receipt.
        mount = json.loads(self.journal.read_bytes())["mount"]
        captured = bridge.inspect_source(self.work, 1)["manifest"]
        (self.journal.parent / "canonical-gameplay.json").write_text(json.dumps(
            dict(ticket=mount["ticket"], managed=mount["manifest"], captured=captured)))

    def test_seed_publish_rebuild_and_preserve_unknowns(self):
        original = self.path.read_bytes()
        seeded = self.sync("seed")
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(seeded["towers"], ["US_01_01_W1"])
        self.sync("mount")
        save = self.read()
        save["persistentProfileData"]["money"] += 20
        save["watchPointsData"]["data"][bridge.LEVEL]["US_01_01_W3"] = True
        self.write(save)
        self.restored()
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

    def test_strict_template_prevents_reselling_detached_accessory(self):
        sidecar = self.work / "sts_level_us_01_01.cfg"
        sidecar.write_bytes(b"original deployed equipment")
        start = self.path.read_bytes()
        seeded = self.sync("seed")
        mounted = self.sync("mount")
        self.assertRegex(mounted["mount_ticket"], r"^[a-f0-9]{32}$")
        save = self.read()
        del save["persistentProfileData"]["trucksInWarehouse"][0]["accessory"]
        save["persistentProfileData"]["money"] += 30
        self.write(save)
        sidecar.write_bytes(b"gameplay after accessory sale")
        with self.assertRaisesRegex(ValueError, "restore receipt"):
            self.sync("publish")
        self.restored()
        updated = self.sync("publish")
        self.assertEqual(updated["profile"]["money"], 130)
        self.assertNotEqual(seeded["template_sha256"], updated["template_sha256"])
        self.assertEqual(self.sync("mount")["profile"]["money"], 130)
        sold = self.path.read_bytes()
        self.make_slot("pre-sale", bridge.LEVEL, 100)
        self.path.write_bytes(start)
        target = self.work / sidecar.name
        target.write_bytes(b"original deployed equipment")
        self.sync("pull")
        self.assertEqual(self.read()["persistentProfileData"]["money"], 130)
        for action in ("mount", "publish"):
            with self.assertRaises(ValueError):
                self.sync(action)
        self.path.write_bytes(sold)
        with self.assertRaisesRegex(ValueError, "template differs"):
            self.sync("mount")
        target.write_bytes(sidecar.read_bytes())
        self.assertEqual(self.sync("mount")["profile"]["money"], 130)

    def test_missing_witness_and_mismatched_play_receipt_fail_closed(self):
        self.sync("seed")
        checked = self.exchange("campaign/state", {"world":"test"})
        for action in ("publish", "mount"):
            with self.assertRaisesRegex(ValueError, "Missing verified"):
                self.sync(action, lambda *args: dict(checked, template_sha256=None))
        self.sync("mount")
        self.restored()
        save = self.read()
        save["persistentProfileData"]["trucksInWarehouse"].clear()
        self.write(save)
        with self.assertRaisesRegex(ValueError, "receipt does not match"):
            self.sync("publish")
        self.restored()
        inventory_only = self.sync("publish")
        self.assertEqual(inventory_only["profile"], checked["profile"])
        self.assertGreater(inventory_only["profile_revision"], checked["profile_revision"])

    def test_slot_lease_receipt_authorizes_sale_after_restore(self):
        remote = self.root / "1465360" / "remote"
        remote.mkdir(parents=True)
        personal = self.path.read_bytes()
        selected = remote / self.path.name
        selected.write_bytes(personal)
        vault = self.root / "vault"
        self.work = managed_slot.import_slot(vault, remote, 1)
        self.path = self.work / selected.name
        self.journal = self.work.parent / "canonical-sync.json"
        self.sync("seed")
        approved = self.sync("mount")
        with patch.object(managed_slot, "_offline_guard", side_effect=lambda _: nullcontext()):
            managed_slot.mount(vault, remote, 1, "MOUNT 1", ticket=approved["mount_ticket"])
            doc = json.loads(selected.read_bytes().rstrip(b"\0"))
            profile = doc["CompleteSave"]["SslValue"]["persistentProfileData"]
            profile["money"] += 30
            profile["trucksInWarehouse"][0].pop("accessory")
            selected.write_bytes(json.dumps(doc).encode() + b"\0\0")
            managed_slot.restore(vault, remote, 1, "RESTORE 1")
        self.assertEqual(selected.read_bytes(), personal)
        self.assertEqual(self.sync("publish")["profile"]["money"], 130)
        self.assertEqual(self.sync("mount")["profile"]["money"], 130)

    def test_legacy_attestation_requires_full_independent_manifest_and_accepted_source(self):
        sidecar = self.work / "sts_level_us_01_01.cfg"
        sidecar.write_bytes(b"private fixture")
        original = self.path.read_bytes()
        source = bridge.inspect_source(self.work, 1)
        self.exchange("campaign/commit", dict(world="test", operation="seed",
            expected_revision=1, expected_profile_revision=0, transaction_id="0"*32,
            profile=source["profile"], towers=source["towers"], source_sha256=source["source_sha256"]))
        proof = self.root / "retained-slot-manifest.json"
        for evidence in ({}, {self.path.name: source["source_sha256"]}):
            proof.write_text(json.dumps(evidence))
            with self.assertRaisesRegex(ValueError, "independently retained"):
                self.sync("attest", trusted_manifest=proof)
        self.path.write_bytes(original + b"\0")
        proof.write_text(json.dumps(bridge.inspect_source(self.work, 1)["manifest"]))
        with self.assertRaisesRegex(ValueError, "source"):
            self.sync("attest", trusted_manifest=proof)
        self.path.write_bytes(original)
        proof.write_text(json.dumps(source["manifest"]))
        with self.assertRaisesRegex(ValueError, "Missing verified"):
            self.sync("mount")
        confirmed = self.sync("attest", trusted_manifest=proof)
        self.assertEqual(confirmed["template_sha256"], source["template_sha256"])
        self.assertEqual(self.sync("mount")["profile"], source["profile"])

    def test_detached_pull_quarantines_older_unbound_outbox(self):
        self.sync("seed")
        book = json.loads(self.journal.read_bytes())
        book["pending"] = dict(action="publish", before=bridge.inspect_source(self.work, 1)["source_sha256"],
                               requests=[{"legacy": True}])
        self.journal.write_text(json.dumps(book))
        calls = len(self.calls)
        self.sync("pull")
        self.assertEqual(len(self.calls), calls)
        self.assertEqual(json.loads(next(self.root.glob("canonical-legacy-*.json")).read_bytes()), book)

    def test_diverging_progress_and_vehicle_identity(self):
        self.sync("seed")
        self.sync("mount")
        independent = self.work, self.path, self.journal
        self.make_slot("second-device", bridge.LEVEL, 100)
        self.sync("mount")
        save = self.read()
        save["persistentProfileData"]["money"] = 200
        self.write(save)
        self.restored()
        self.sync("publish")
        self.work, self.path, self.journal = independent
        save = self.read()
        save["persistentProfileData"]["money"] = 101
        self.write(save)
        self.restored()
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
