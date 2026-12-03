"""Exercise the read-only claim checks with synthetic member numbers."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from inspect_truck_handoff import check_claims


class SyntheticClaims:
    def __init__(self):
        names = ("isShared", "globalId", "netEntityManager", "ownerPeerId", "instanceOwnerPeerId")
        self.members = {"NetTruckEntity": {name: {2: i} for i, name in enumerate(names, 41)}}
        self.foreign = {("MrNetEntityManager", "SetTruckAsOwned"): 57,
                        ("MrNetEntityManager", "ResetTruckOwnership"): 58}
        self.claim = [(5, 0), (7, 0), (60, 41), (7, 0), (10, 42), (7, 1),
                      (7, 0), (10, 43), (4, 2), (13, 57)]
        self.release = [(5, 1), (7, 0), (60, 41), (7, 0), (10, 42),
                        (7, 0), (10, 43), (4, 1), (13, 58)]

    def body(self, cls, name):
        return {"OnTruckClaimed": self.claim, "OnTruckReleased": self.release}[name]


class HandoffTest(unittest.TestCase):
    def test_distinguishes_claim_from_rewriting_owner_or_identity(self):
        check_claims(SyntheticClaims())
        for field in (42, 44, 45):
            with self.subTest(field=field):
                module = SyntheticClaims()
                module.release.extend([(7, 0), (60, field)])
                with self.assertRaisesRegex(ValueError, "identity"):
                    check_claims(module)

    def test_requires_same_truck_key_in_claim_and_release(self):
        module = SyntheticClaims()
        module.release[4] = (10, 45)
        with self.assertRaisesRegex(ValueError, "global ID"):
            check_claims(module)
