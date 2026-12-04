from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from inspect_truck_state_receiver import verify_power_consumer


class PhysicalReceiverTests(unittest.TestCase):
    def setUp(self):
        self.replica = [(13,701)]
        self.loaded = [(13,702)]
        self.truck = [(7,0),(10,25),(10,26)]
        self.code = (self.replica+[(27,0),(22,4),(19,2)] +
                     self.loaded+[(27,0),(22,8),(19,2)] +
                     self.truck+[(59,-2),(2,0),(7,1),(1,1),(7,-2),(4,0),(13,801),(48,8)] +
                     [(22,26),(1,1),(7,1),(7,-2),(4,1),(13,802),(2,0),(19,2)])

    def check(self, code):
        verify_power_consumer(code,self.replica,self.loaded,self.truck,801,802)

    def test_both_guards_and_one_state_target(self):
        self.check(self.code)

    def test_rejects_wrong_role_guard_or_second_truck(self):
        for index, replacement in ((1,(27,1)),(6,(22,9)),(22,(7,-3))):
            with self.subTest(index=index), self.assertRaises(ValueError):
                code = self.code.copy()
                code[index] = replacement
                self.check(code)
