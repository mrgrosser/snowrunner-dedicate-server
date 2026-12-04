"""Exercise the read-only claim checks with synthetic member numbers."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from inspect_truck_handoff import check_claim_decision, check_claims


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
    def test_resolver_cannot_silently_accept_a_competing_driver(self):
        class Resolver:
            members = {"MrNetEntityManager": {n: {2: i} for i,n in enumerate(
                ("ownershipTable", "SetTruckAsOwned", "ownershipSyncObject"), 100)}}
            foreign = {("TruckOwnershipSyncObject", "SendOwnerShipRequestResultToClient"): 302}

            def body(self, cls, name):
                return self.code

        m = Resolver()
        # Generated decision graph with arbitrary local/member slots. Patch
        # its labels after assembly so they do not depend on a retail build.
        take = [(4,-1),(7,2),(7,0),(10,100),(71,0),(59,-8)]
        empty = [(7,-8),(4,-1),(48,7)]
        same = [(7,-8),(7,1),(48,7)]
        store = [(7,2),(7,1),(7,0),(4,2),(13,101)]
        reply = [(7,-9),(7,1),(7,0),(10,102),(4,2),(13,302)]
        compare = take + empty + [(25,len(take+empty+same)+2),(2,0)] + same
        branch = len(compare)+2
        m.code = compare + [(59,-9),(7,-9),(22,branch+len(store)+1)] + store + [(1,1)] + reply
        check_claim_decision(m)
        for where, mutated in ((len(compare)-1,(48,8)), (branch,(22,branch+1))):
            with self.subTest(where=where):
                original = m.code[where]
                m.code[where] = mutated
                with self.assertRaises(ValueError):
                    check_claim_decision(m)
                m.code[where] = original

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
