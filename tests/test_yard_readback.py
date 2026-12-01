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

    def test_binding_loss_preserves_only_original_chassis_measurements(self):
        def interrupted():
            for i in range(51):
                yield i / 20, (8.01, 0, 0), (1, 0, 0)
            raise RuntimeError("Chassis binding changed")

        result = measure((8, 0, 0), (0, 0, 0), interrupted())
        self.assertFalse(result["position_check"])
        self.assertEqual(result["samples"], 51)
        self.assertEqual(result["replica_delta_m"], (1, 0, 0))
        self.assertAlmostEqual(result["player_peak_m"], 0.01)
        self.assertEqual(result["readback_error"], "Chassis binding changed")
