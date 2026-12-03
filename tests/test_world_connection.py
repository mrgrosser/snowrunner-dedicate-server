import hashlib
import json
from pathlib import Path
import os
import time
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
from association import associated_identity
from witness_pickup import entry_checkpoints


def map_bytes(x, turn=False, uid=1):
    guid = ("{00000000-0000-0000-0000-%012d}\0" % uid).encode()
    raw = bytearray(b"test\x11\0chevrolet_ck1500\0\x01\0\0\x27\0" + guid)
    basis = (0,0,1,0, 0,1,0,0, -1,0,0,0) if turn else (1,0,0,0, 0,1,0,0, 0,0,1,0)
    for i in range(9):
        raw.extend(struct.pack("<16f", *basis, x+i/4,20,100,1))
    return struct.pack("<I", len(raw)) + zlib.compress(raw) + b"test"


class WorldConnectionTest(unittest.TestCase):
    def test_title_reconciliation_requires_checkpoint_or_attributed_server_pose(self):
        level = self.manifest["level"]
        truck = next(iter(candidates(self.base)))
        saved = saved_target(self.base, truck, level)
        moved = saved_target(self.moved, truck, level)
        map_file = self.remote / ("2_sts_" + level + ".cfg")
        permit_file = self.home / "pickup-permit.json"
        permit_file.write_text(json.dumps(dict(level=level, world="world", player="guest")))
        row = dict(vehicle_id=self.vehicle, level=level, identity=truck, checkpoint_revision=2,
                   checkpoint=saved, pose_source="bound_client_pose", position=moved["position"],
                   orientation=moved["orientation"])
        with (patch("witness_pickup.campaign_scope", return_value=(self.remote,3,None,None)),
              patch("manager.settings", return_value=self.cfg),
              patch("manager.request", return_value={"vehicles":[row]})):
            map_file.write_bytes(self.base)
            self.assertEqual(entry_checkpoints(self.home, permit_file, "session"), {self.vehicle:(2,saved)})
            map_file.write_bytes(self.moved)
            self.assertEqual(entry_checkpoints(self.home, permit_file, "session"), {})
            receipt = dict(vehicle_id=self.vehicle, revision=2, position=saved["position"], orientation=saved["orientation"])
            (self.home/"registry-receipt.json").write_text(json.dumps(receipt))
            self.assertEqual(entry_checkpoints(self.home, permit_file, "session"), {self.vehicle:(2,moved)})
            row["pose_source"] = "client_checkpoint"
            self.assertEqual(entry_checkpoints(self.home, permit_file, "session"), {})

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
        self.cfg = {"world":"world", "player":"guest", "key":"11"*32}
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

    def witness(self, conn, raw=None, **overrides):
        raw = raw or self.base
        conn.map_file.write_bytes(raw)
        now = time.time_ns()
        os.utime(conn.map_file, ns=(now,now))
        conn.started_ns = now - 2_000_000_000
        identity, = candidates(raw)
        target = saved_target(raw, identity, self.level)
        receipt = dict(position_m=target["position"], orientation=target["orientation"],
                       observation_id=conn.cfg["observation_id"], game_pid=7, binding=1,
                       player="guest", world="world", level=self.level, authenticated=True)
        for delay in (1000,100):
            receipt["captured_at_ms"] = now//1_000_000-delay
            (self.home/"native-state.json").write_text(json.dumps(dict(receipt, **overrides)))
            conn.capture()

    def test_legacy_unproven_binding_is_archived_without_touching_checkpoint(self):
        conn = self.connect()
        identity, = candidates(self.base)
        conn.state.update(identity=identity, vehicle=self.vehicle, pending={"target":"legacy"}, revision=12)
        conn.save()
        conn = self.connect()
        self.assertNotIn("vehicle", conn.state)
        self.assertNotIn("pending", conn.state)
        self.assertEqual(self.revision, 0)
        self.assertEqual(conn.map_file.read_bytes(), self.base)
        self.assertEqual(len(list((self.home/"backups").glob("binding-*.json"))), 1)
        self.witness(conn, position_m=[650,20,100])
        self.assertNotIn("identity",conn.state)
        self.assertEqual(self.revision, 0)

    def test_nearby_competing_bodies_and_single_stale_frame_do_not_match(self):
        receipt = dict(position_m=[100,20,100], orientation=[1,0,0,0,1,0,0,0,1])
        def joined(second):
            body = zlib.decompress(self.base[4:]) + bytes(4100) + zlib.decompress(second[4:])
            return struct.pack("<I",len(body)) + zlib.compress(body) + b"test"
        self.assertIsNone(associated_identity(joined(map_bytes(102, uid=2)),receipt))
        identity, = candidates(self.base)
        self.assertEqual(associated_identity(joined(map_bytes(650, uid=2)),receipt),identity)
        self.assertIsNone(associated_identity(self.base, dict(receipt,position_m=[105,20,100])))

    def test_duplicate_receipt_and_unwitnessed_map_do_not_register(self):
        conn = self.connect()
        now = time.time_ns()//1000000
        self.witness(conn,captured_at_ms=now)
        self.assertEqual(self.revision, 0)
        conn.started_ns = time.time_ns()+1_000_000_000
        conn.capture()
        self.assertIsNone(conn.active)

    def test_fresh_scoped_native_body_match_required(self):
        conn = self.connect()
        for bad in [dict(world="other"),dict(binding=0),dict(observation_id="old"),
                    dict(captured_at_ms=0),dict(orientation=[-1,0,0,0,1,0,0,0,1])]:
            self.witness(conn, **bad)
            self.assertEqual(self.revision, 0)
        self.witness(conn)
        self.assertEqual(self.revision, 1)
        self.witness(conn, self.moved, position_m=[100,20,100], binding=2)
        self.assertEqual(self.revision, 1)
        self.assertIsNone(conn.active)
        self.assertNotIn("verified_binding", conn.cfg)
        self.assertNotIn("verified_pid", conn.cfg)

    def test_garage_and_changed_generation_suspend_restore_until_rebound(self):
        conn = self.connect()
        self.witness(conn)
        # The manager samples the garage before the next deployment.
        self.witness(conn, orientation=None)
        self.assertIsNone(conn.active)
        self.witness(conn, self.moved, binding=2, position_m=[300,20,100])
        self.assertTrue(conn.state["awaiting_rebind"])
        parked = self.connect()
        self.assertEqual(parked.map_file.read_bytes(), self.moved)
        self.witness(parked,self.moved,binding=2)
        self.assertNotIn("awaiting_rebind", parked.state)
        self.assertEqual(self.revision,2)

    def test_switch_to_another_saved_identity_keeps_separate_checkpoints(self):
        records = {}
        def scoped_api(conn, route, body=None):
            if route == "vehicles/unbind":
                return {}
            if route == "vehicles/register":
                vid = body["identity"]*2
                return records.setdefault(vid, {"vehicle":vid, "revision":0, "checkpoint":None})
            record = records[conn.cfg["vehicle"]]
            if body:
                self.assertEqual(body["expected_revision"],record["revision"])
                self.assertEqual(body["target"]["identity"]*2,record["vehicle"])
                record.update(checkpoint=body["target"], revision=record["revision"]+1)
            return record.copy()
        with patch.object(Connection,"api",scoped_api):
            conn = self.connect()
            self.witness(conn)
            first = conn.state["vehicle"]
            self.witness(conn,map_bytes(190, uid=2),binding=2)
            second = conn.state["vehicle"]
            self.assertNotEqual(first,second)
            self.assertEqual(records[first]["revision"],1)
            self.assertEqual(records[first]["checkpoint"]["position"][0],100)
            self.assertEqual(records[second]["checkpoint"]["position"][0],190)
            self.assertEqual(len(list((self.home/"backups").glob("binding-*.json"))),1)

    def test_map_change_and_requested_other_truck_do_not_restore(self):
        conn = self.connect()
        self.witness(conn)
        self.witness(conn,self.moved,level="level_us_02_01")
        self.assertIsNone(conn.active)
        self.args.truck = "f"*16
        self.assertEqual(self.connect().map_file.read_bytes(),self.moved)
        self.assertEqual(self.revision,1)

    def test_divergent_local_and_remote_poses_are_preserved_on_reconnect(self):
        conn = self.connect()
        self.witness(conn)
        conn.map_file.write_bytes(self.moved)
        identity, = candidates(self.base)
        self.checkpoint = saved_target(map_bytes(160),identity,self.level)
        self.revision += 1
        with self.assertRaisesRegex(ValueError, "both changed"):
            self.connect()
        self.assertEqual(conn.map_file.read_bytes(),self.moved)
        self.assertEqual(self.revision,2)

    def test_capture_reconnect_restores_position_and_orientation_with_backup(self):
        conn = self.connect()
        self.assertEqual(self.revision, 0)
        self.witness(conn)
        self.assertEqual(self.revision, 1)
        self.assertEqual(conn.cfg["verified_pid"], "7")
        self.assertEqual(conn.cfg["verified_binding"], "1")
        self.witness(conn,self.moved)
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
        self.witness(conn)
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
        self.witness(conn)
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

    def test_unrelated_or_distant_chassis_cannot_witness_a_campaign_change(self):
        conn = self.connect()
        self.witness(conn)
        original = conn.state["campaign_hash"]
        conn.campaign.write_bytes(conn.campaign.read_bytes() + b"\0")
        self.witness(conn, level="level_us_02_01")
        self.witness(conn, position_m=[650,20,100])
        self.assertEqual(json.loads(conn.ledger.read_bytes())["campaign_hash"], original)
        with self.assertRaisesRegex(ValueError, "outside a witnessed session"):
            self.connect()
        self.witness(conn)
        self.assertEqual(conn.state["campaign_hash"], hashlib.sha256(conn.campaign.read_bytes()).hexdigest())

    def test_adjacent_records_do_not_merge_two_trucks_separated_by_550_metres(self):
        from inspect_saves import decode_map
        from compare_truck_motion import MODEL
        from parked_truck import translate
        first = decode_map(self.base)
        second = decode_map(map_bytes(650, uid=2))
        for other_model in (MODEL, b"example_truck\0"):
            other = second.replace(struct.pack("<H",len(MODEL))+MODEL,
                                   struct.pack("<H",len(other_model))+other_model)
            body = first + other
            raw = struct.pack("<I",len(body)) + zlib.compress(body) + b"test"
            identity, = candidates(self.base)
            self.assertEqual(candidates(raw)[identity], candidates(self.base)[identity])
            target = saved_target(raw,identity,self.level)
            updated, _ = translate(raw,identity,target["anchor"],[110,20,100],target["orientation"])
            self.assertEqual(decode_map(updated)[len(first):],other)

    def test_empty_registered_slot_is_never_staged_for_another_world(self):
        conn = self.connect()
        conn.campaign.unlink()
        conn.map_file.unlink()
        self.cfg["world"] = "other"
        original = conn.ledger.read_bytes()
        with self.assertRaisesRegex(ValueError, "No empty slot"):
            self.connect()
        self.assertFalse(conn.campaign.exists())
        self.assertFalse(conn.map_file.exists())
        self.assertEqual(conn.ledger.read_bytes(), original)

    def test_reenrollment_under_same_name_cannot_claim_an_existing_checkpoint(self):
        conn = self.connect()
        self.witness(conn)
        ledger, raw = conn.ledger.read_bytes(), conn.map_file.read_bytes()
        self.cfg["key"] = "22"*32
        with self.assertRaisesRegex(ValueError, "different player enrollment"):
            self.connect()
        self.assertEqual(conn.ledger.read_bytes(), ledger)
        self.assertEqual(conn.map_file.read_bytes(), raw)


if __name__ == "__main__":
    unittest.main()
