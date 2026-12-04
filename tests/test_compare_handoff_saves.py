import hashlib
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from compare_handoff_saves import compare, Unverified


def identifier(number):
    return f"{{00000000-0000-0000-0000-{number:012d}}}".encode() + b"\0"


def identity(number):
    return hashlib.sha256(identifier(number)).hexdigest()[:16]


def record(model, number, start, count=9, prefix=b""):
    def counted(raw):
        return struct.pack("<H", len(raw)) + raw
    header = counted(model.encode() + b"\0") + counted(b"\0") + counted(identifier(number))
    poses = [struct.pack("<16f", 1,0,0,0, 0,1,0,0, 0,0,1,0, start+i/16,4,17,1) for i in range(count)]
    return header + prefix + b"".join(poses)


def save(rows):
    data = b"TEST" + b"".join(record(*row) for row in rows)
    return struct.pack("<I", len(data)) + zlib.compress(data) + data[:4]


class HandoffSavesTest(unittest.TestCase):
    def setUp(self):
        ck, fleet = "chevrolet_ck1500", "international_fleetstar_f2070a"
        self.before = save([(ck,1,100), (ck,2,150), (fleet,3,230)])
        self.rows = [(ck,1,110), (ck,2,220), (fleet,3,230,9,b"extra")]
        self.after = save(self.rows)
        self.scope = dict(slot=2, world="world", level="level_us_01_01")
        row = dict(identity=identity(2), local_identity=identity(2), position=[150,4,17],
                   world="world", level=self.scope["level"], vehicle_id="3"*32, owner_id="2"*32)
        self.ledger = dict(scope=self.scope, mapSha256=hashlib.sha256(self.before).hexdigest(),
                           owner_id="1"*32, vehicles=[row])
        name = "1_sts_level_us_01_01.cfg"
        self.receipt = dict(managed={name:self.ledger["mapSha256"]},
                            captured={name:hashlib.sha256(self.after).hexdigest()})
        # The strict retail stock-layout validator has its own tests. Supply
        # its result while exercising real compressed, generated model records.
        roles = patch("compare_handoff_saves.local_pickups",
                      return_value=(identity(1), {identity(1),identity(2)}, {identity(3)}))
        roles.start()
        self.addCleanup(roles.stop)

    def test_unique_models_original_roles_and_sanitized_output(self):
        result = compare(self.before, self.after, self.ledger, self.receipt)
        self.assertEqual(result["receipt_map_hashes"], "matched")
        self.assertEqual(result["distances_m"]["foreign_displacement"], 70)
        self.assertEqual(result["distances_m"]["foreign_to_fleetstar_after"], 10)
        self.assertEqual(result["distances_m"]["foreign_to_fleetstar_before"], 80)
        for sensitive in (identity(1), identity(2), self.ledger["mapSha256"], self.ledger["owner_id"]):
            self.assertNotIn(sensitive, json.dumps(result))

    def test_ignores_nearby_same_model_with_different_identity(self):
        replaced = save([self.rows[0], ("chevrolet_ck1500", 4, 220), self.rows[2]])
        with self.assertRaisesRegex(Unverified, "identity_missing"):
            compare(self.before, replaced, self.ledger)
        with self.assertRaisesRegex(Unverified, "ambiguous_fleetstar"):
            compare(self.before, save([*self.rows, ("international_fleetstar_f2070a", 5, 221)]), self.ledger)
        with self.assertRaisesRegex(Unverified, "body_layout_changed"):
            compare(self.before, save([*self.rows[:2], ("international_fleetstar_f2070a", 3, 230, 8)]), self.ledger)

    def test_ledger_and_receipt_must_describe_these_two_copies(self):
        with self.assertRaisesRegex(Unverified, "receipt_map_mismatch"):
            compare(self.before, self.before, self.ledger, self.receipt)
        with self.assertRaisesRegex(Unverified, "prepared_map_ledger_mismatch"):
            compare(self.after, self.before, self.ledger)
        self.ledger["vehicles"][0]["position"] = [151,4,17]
        with self.assertRaisesRegex(Unverified, "position_ledger_mismatch"):
            compare(self.before, self.after, self.ledger)
        self.ledger["vehicles"][0]["owner_id"] = self.ledger["owner_id"]
        with self.assertRaisesRegex(Unverified, "ambiguous_prepared_vehicle_roles"):
            compare(self.before, self.after, self.ledger)
