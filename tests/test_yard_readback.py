from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "client"))
from yard_readback import measure


class YardReadbackTest(unittest.TestCase):
    def check(self, replica_x, player_x=lambda i: 8.0, skip=()):
        samples = [(i / 20, (player_x(i), 0, 0), (replica_x(i), 0, 0))
                   for i in range(81) if i not in skip]
        return measure((8, 0, 0), (0, 0, 0), samples)["position_check"]

    def test_stable_directed_motion(self):
        self.assertTrue(self.check(lambda i: float(i >= 10)))

    def test_false_positives(self):
        for movement in (lambda i: 0, lambda i: -1, lambda i: float(10 < i < 80),
                         lambda i: 1 + 0.07 * (-1) ** i):
            self.assertFalse(self.check(movement))
        self.assertFalse(self.check(lambda i: 1, lambda i: 8.25 if i == 20 else 8))
        self.assertFalse(self.check(lambda i: 1, skip=range(30, 40)))
