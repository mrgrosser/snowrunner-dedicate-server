import unittest
from unittest.mock import Mock

from tools.survey_proving_trucks import player_world


class PhysicalSurveyTests(unittest.TestCase):
    def test_world_is_selected_by_player_identity(self):
        process = Mock()
        process.u64.side_effect = {116: 800, 216: 900}.__getitem__
        rows = [((), 11, 100, 31, 41), ((), 12, 200, 32, 42)]
        self.assertEqual(player_world(process, 12, rows), 900)

    def test_missing_player_or_shared_chassis_refuses_survey(self):
        process = Mock()
        first = ((), 11, 100, 31, 41)
        with self.assertRaisesRegex(RuntimeError, "Selected truck missing"):
            player_world(process, 12, [first])
        with self.assertRaisesRegex(RuntimeError, "Ambiguous"):
            player_world(process, 11, [first, ((), 12, 200, 32, 41)])
        process.u64.return_value = 0
        with self.assertRaisesRegex(RuntimeError, "no observable physics world"):
            player_world(process, 11, [first])
