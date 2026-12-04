import hashlib
import hmac
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / p) for p in ("client/poc", "client", "tools")]
from shared_world import reconcile
from witness_pickup import registration_is_unambiguous, read_state


class SharedWorldTest(unittest.TestCase):
    def setUp(self):
        self.cfg = dict(key="42"*32, player="driver", world="test")
        self.owner = hmac.digest(bytes.fromhex(self.cfg["key"]),
                                 b"snowrunner-public-player-id-v1\0driver", hashlib.sha256)[:16].hex()
        def row(vehicle, owner):
            return dict(world="test", level="river", vehicle_id=vehicle, owner_id=owner,
                        deployment_status="last_known_on_map")
        own = [row("driven", self.owner), row("parked", self.owner)]
        self.snapshot = dict(world="test", level="river", boot_id="boot", full=True,
                             online_owners=[dict(owner_id="guest")],
                             vehicles=[*own, row("peer", "guest"), row("remote", "absent")])
        self.inventory = dict(self.snapshot, vehicles=[dict(r, identity=r["vehicle_id"]) for r in own])

    def read(self, saved=None, active=None):
        return reconcile(self.snapshot, self.inventory, self.cfg, "river", saved, active)

    def test_saved_descriptor_and_unrelated_local_truck_do_not_prove_peer_visibility(self):
        result = self.read({"driven", "parked", "unrelated"}, "driven")
        self.assertEqual([(r["role"], r["representation"]) for r in result["vehicles"]], [
            ("own_active", "live_controlled_chassis"), ("own_last_known_on_map", "saved_descriptor"),
            ("other_owner_online", "unresolved"), ("other_owner_offline", "unresolved")])
        self.assertEqual(result["unmatched_saved_ck1500_count"], 1)

    def test_unknown_save_differs_from_absent_descriptor(self):
        self.assertIsNone(self.read()["unmatched_saved_ck1500_count"])
        self.assertEqual(self.read()["vehicles"][0]["representation"], "unresolved")
        self.assertEqual(self.read(set())["vehicles"][0]["representation"], "no_matching_saved_ck1500")
        self.assertEqual(self.read(active="remote")["vehicles"][-1]["representation"], "unresolved")

    def test_session_binding_expires_without_removing_persistent_vehicle(self):
        member, = self.snapshot["online_owners"]
        def peer():
            return self.read()["vehicles"][2]
        self.assertEqual(peer()["session_binding"], "unknown")
        member.update(vehicle_id=None, level="river")
        self.assertEqual(peer()["session_binding"], "unbound")
        member["vehicle_id"] = "peer"
        self.assertEqual(peer()["session_binding"], "owner_session_bound")
        member["level"] = "elsewhere"
        self.assertEqual(peer()["session_binding"], "unbound")
        self.snapshot["online_owners"].clear()
        row = peer()
        self.assertEqual((row["owner_id"], row["vehicle_id"], row["session_binding"]),
                         ("guest", "peer", "unbound"))
        self.snapshot["online_owners"].append(dict(owner_id="another", vehicle_id="peer", level="river"))
        with self.assertRaisesRegex(ValueError, "differs from persistent owner"):
            self.read()

    def test_garage_reissued_descriptor_cannot_create_second_registration(self):
        rows = [dict(level="river", identity="prior"), dict(level="other", identity="elsewhere")]
        self.assertFalse(registration_is_unambiguous("new", rows, {"new", "mission"}, "river"))
        self.assertTrue(registration_is_unambiguous("prior", rows, {"prior", "mission"}, "river"))
        self.assertTrue(registration_is_unambiguous("new", rows, {"prior", "new"}, "river"))

    def test_heartbeat_can_be_replaced_during_read(self):
        path = Mock()
        path.read_bytes.side_effect = [PermissionError(), b'{"binding":2}']
        with patch("witness_pickup.time.sleep"):
            self.assertEqual(read_state(path), {"binding": 2})

    def test_refuses_mixed_map_restart_and_delta(self):
        for key, changed in (("world", "other"), ("level", "other"), ("boot_id", "new"), ("full", False)):
            with self.subTest(key=key):
                existing = self.inventory[key]
                self.inventory[key] = changed
                with self.assertRaises(ValueError):
                    self.read()
                self.inventory[key] = existing
