"""In-memory layout tests. Uses generated headers and filler, no game save material."""
import hashlib
from pathlib import Path
import struct
import sys
import unittest
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from black_river_projection import ENVELOPE_SIZE, extract_parked, project_descriptor
from inspect_saves import decode_map


def counted(value):
    return struct.pack("<H", len(value) + 1) + value + b"\0"


def guid(number):
    return f"{{00000000-0000-0000-0000-{number:012x}}}".encode()


def identity(number):
    return hashlib.sha256(guid(number) + b"\0").hexdigest()[:16]


def header(model, number, tag=b""):
    return counted(model) + counted(tag) + counted(guid(number))


def sample(owned, *, lineage=0, active=24):
    stock = [header(b"trailer_service_2", 10+lineage)]
    stock.extend(header(b"example", 20+i) for i in range(21))
    stock.append(header(b"chevrolet_ck1500", 48, b"FARMER_TRUCK_02"))
    stock.append(header(b"chevrolet_kodiakc70", 49))
    records = [header(b"chevrolet_ck1500", n).ljust(4468, bytes([65+i]))
               for i, n in enumerate(owned)]
    auxiliary = bytearray(131)
    auxiliary[0] = 5
    for i in [8, 13, 18, 23, 28, 49, 57, 78, 86]:
        auxiliary[i] = 1
    count = 24 + len(owned)
    data = (b"TEST" + struct.pack("<I", count) + b"".join(stock + records)
            + b"\xff" * (4*count) + bytes(3248) + bytes(auxiliary) * len(owned)
            + struct.pack("<i", active) + bytes(18) + counted(b"concrete_block_04")
            + counted(b"landmarks/concrete_block_04_lmk") + b"unrelated trailing scene")
    return struct.pack("<I", len(data)) + zlib.compress(data) + data[:4]


class ParkedMapProjectionTest(unittest.TestCase):
    def setUp(self):
        self.receiver = sample([100])
        self.donor = sample([200])
        self.descriptor = extract_parked(self.donor, identity(200))

    def test_projection_preserves_receiver_and_copies_donor_bytes(self):
        self.assertEqual(len(self.descriptor), ENVELOPE_SIZE)
        projected = project_descriptor(self.receiver, self.descriptor, identity(200))
        expected = decode_map(sample([100, 200]))
        # The second record must carry the donor's bytes, independently of the
        # local order. The mock writer fills the second record with 'B'.
        donor_header = header(b"chevrolet_ck1500", 200)
        expected = expected.replace(donor_header.ljust(4468, b"B"),
                                    donor_header.ljust(4468, b"A"))
        self.assertEqual(decode_map(projected), expected)
        self.assertEqual(self.receiver, sample([100]))
        with self.assertRaisesRegex(ValueError, "already present"):
            project_descriptor(projected, self.descriptor, identity(200))

    def test_rejects_mission_tampering_wrong_seed_and_driver(self):
        with self.assertRaises(ValueError):
            extract_parked(self.donor, identity(48))
        for source, descriptor, wanted in (
                (self.receiver, self.descriptor[:-1], identity(200)),
                (self.receiver, self.descriptor[:-1] + b"?", identity(200)),
                (self.receiver, self.descriptor, identity(201)),
                (sample([100], lineage=1), self.descriptor, identity(200)),
                (sample([100], active=-1), self.descriptor, identity(200)),
                (self.receiver[:-4] + b"oops", self.descriptor, identity(200))):
            with self.subTest(), self.assertRaises(ValueError):
                project_descriptor(source, descriptor, wanted)
