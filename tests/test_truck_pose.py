import math
import sqlite3
from pathlib import Path
import struct
import sys
import unittest
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from parked_truck import body_frames, candidates, orientation_at, translate
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from checkpoint import reserve_parking
from lan_world import change
from world_store import migrate


class PoseTest(unittest.TestCase):
    def test_pose_reservation_rejects_reflection_and_accepts_repeat(self):
        with sqlite3.connect(":memory:") as db:
            migrate(db)
            change(db, "test", "level_us_01_01", 12)
            target = {"map": "level_us_01_01", "position": [1,2,3],
                      "anchor": "123", "identity": "a"*16, "orientation": [1,0,0,0,1,0,0,0,-1]}
            with self.assertRaises(ValueError):
                reserve_parking(db, "test", "driver", target, pose=True)
            target["orientation"][-1] = 1
            for _ in range(2):
                self.assertEqual(reserve_parking(db, "test", "driver", target, pose=True), 2)

    def test_quarter_turn_rotates_parts_around_the_saved_anchor(self):
        version = b"test"
        descriptor = (b"\x11\x00chevrolet_ck1500\0\x01\x00\0\x27\x00"
                      b"{00000000-0000-0000-0000-000000000001}\0")
        data = bytearray(version + descriptor)
        for i in range(9):
            data.extend(struct.pack("<16f", 1,0,0,0, 0,1,0,0, 0,0,1,0, 100+i/4,20,100,1))
        raw = struct.pack("<I", len(data)) + zlib.compress(data) + version
        identity, = candidates(raw)
        before = candidates(raw)[identity]
        group = body_frames(before)
        anchor = group[0]
        target = [120, 20, 105]
        rotation = [0,0,1, 0,1,0, -1,0,0]
        updated, count = translate(raw, identity, anchor, target, rotation)
        after = candidates(updated)[identity]
        self.assertGreaterEqual(count, 9)
        self.assertEqual(orientation_at(updated, identity, anchor), rotation)
        for key in group:
            dx,dy,dz = [a-b for a,b in zip(before[key], before[anchor])]
            expected = [target[0]-dz, target[1]+dy, target[2]+dx]
            self.assertLess(math.dist(after[key], expected), .001)
