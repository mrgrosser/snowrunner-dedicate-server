import copy
import hashlib
import hmac
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "client"))
import experimental_driver_claim as claim


class DriverClaimTest(unittest.TestCase):
    def setUp(self):
        level = "level_us_01_01"
        self.cfg = dict(player="receiver", world="lab", key="22"*32)
        owner = hmac.digest(bytes.fromhex(self.cfg["key"]), b"snowrunner-public-player-id-v1\0receiver",
                            hashlib.sha256)[:16].hex()
        target = dict(vehicle_id="a"*32, owner_id="b"*32, identity="a"*16, checkpoint_revision=1,
                      level=level)
        self.ledger = dict(scope=dict(player="receiver", world="lab", level=level, server_cert="pin"),
                           revision=1, owner_id=owner,
                           vehicles=[dict(target, world="lab", local_identity=target["identity"])])
        common = dict(world="lab", level=level, full=True, boot_id="c"*32, revision=2)
        self.catalog = dict(common, owner_id=owner, vehicles=[dict(target, state="stale", owner_online=True)])
        self.snapshot = dict(common, online_owners=[dict(owner_id=target["owner_id"], level=level,
                                                         vehicle_id=target["vehicle_id"]),
                                                   dict(owner_id=owner, level=level, vehicle_id=None)],
                             vehicles=[dict(target, world="lab")])

    def target(self):
        return claim.claim_target(self.cfg, "pin", self.ledger, self.snapshot, self.catalog)

    def test_only_explicit_same_map_binding_qualifies(self):
        bound = self.target()
        self.assertTrue(bound[-1])
        self.snapshot["online_owners"][0]["vehicle_id"] = None
        unbound = self.target()
        with self.assertRaises(ValueError):
            claim.resolve_chassis(b"", {}, None, bound, unbound)
        self.assertEqual(claim.resolve_chassis(b"", {}, None, unbound, unbound), {"stage": "no_bound_driver"})
        self.snapshot["online_owners"].pop(0)
        self.assertEqual(self.target(), unbound)
        self.snapshot["online_owners"].clear()
        with self.assertRaises(ValueError):
            self.target()

    def test_lost_scope_or_ambiguous_driver_is_rejected(self):
        member = self.snapshot["online_owners"][0]
        for changes in (dict(owner_id="f"*32), dict(level="other")):
            with self.subTest(changes=changes), patch.dict(member, changes), self.assertRaises(ValueError):
                self.target()
        self.snapshot["online_owners"].append(copy.deepcopy(member))
        with self.assertRaises(ValueError):
            self.target()
        self.snapshot["online_owners"].pop()
        for data, changes in ((self.snapshot, dict(boot_id="d"*32)), (self.ledger["scope"], dict(player="other")),
                              (self.catalog["vehicles"][0], dict(identity="b"*16)),
                              (self.ledger["vehicles"][0], dict(checkpoint_revision=0))):
            with self.subTest(changes=changes), patch.dict(data, changes), self.assertRaises(ValueError):
                self.target()

    def test_physical_match_never_grants_control(self):
        target = self.target()
        row = dict(actor=2, registered=True, in_player_world=True, player=False, xyz=[], basis=[])
        with (patch.object(claim, "baseline_rows", return_value=[row]),
              patch.object(claim, "parked_pair", return_value=("local", "target")),
              patch.object(claim, "associated_identity", return_value="target")):
            for changes, stage in (({}, "native_peer_and_entity_unresolved"),
                                   (dict(player=True), "receiver_already_drives_target"),
                                   (dict(registered=False), "parked_chassis_outside_active_physics")):
                with patch.dict(row, changes):
                    self.assertEqual(claim.resolve_chassis(b"", {}, {}, target, target)["stage"], stage)

    def test_stock_lookup_ignores_old_events_other_trucks_and_unloaded_entities(self):
        target = b"{AAAAAAAA-1111-2222-3333-AAAAAAAAAAAA}"
        def guids(raw, *, guids):
            guids["target"] = target
        def messages(gid):
            return (b"[NetTruckLogs] Replicated host truck chevrolet_ck1500 " + gid
                    + b", are initial entities loaded: true\n[NetTruckLogs] Loaded: " + gid + b" chevrolet_ck1500\n")
        with tempfile.TemporaryDirectory() as folder, patch.object(claim, "candidates", guids):
            path = Path(folder) / "stock.log"
            path.write_bytes(messages(target))
            lookup = claim.StockTruckLookup(path, b"", "target")
            with path.open("ab") as stream:
                stream.write(messages(target.replace(b"A", b"B")))
            self.assertEqual(lookup.finish(), "no_matching_fresh_event")
            for departure, expected in ((b"", "matching_replication_and_load"),
                                        (b"[NetTruckLogs] Unloaded: " + target + b"\n", "no_matching_fresh_event")):
                lookup = claim.StockTruckLookup(path, b"", "target")
                with path.open("ab") as stream:
                    stream.write(messages(target.lower()) + departure)
                self.assertEqual(lookup.finish(), expected)
            lookup = claim.StockTruckLookup(path, b"", "target")
            path.write_bytes(messages(target))
            self.assertEqual(lookup.finish(), "log_changed")
