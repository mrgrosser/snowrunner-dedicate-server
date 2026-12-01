from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

from client.live_yard_binding import LiveYardBinding, SDK_LEVEL
from tools.verify_live_yard_delivery import ready_port


class LiveYardBindingTests(unittest.TestCase):
    def bind(self, sample):
        player = Mock()
        digest = Mock()
        from client import replica_binding
        digest.hexdigest.return_value = replica_binding.BUILD
        with patch("client.live_yard_binding.process_binary", return_value=Path(__file__)), \
                patch("client.live_yard_binding.hashlib.file_digest", return_value=digest), \
                patch.object(replica_binding, "bind_yard_pair", return_value=sample):
            return LiveYardBinding("d" * 32, player, None, (-3.657, 20.709, 1))

    def test_lifetime_loss_during_sdk_check_is_terminal(self):
        coords = ((4.349, 20.564, 0.993), (-3.657, 20.709, 1))
        sample = Mock(side_effect=[coords, coords, RuntimeError("Chassis binding changed"), coords])
        binding = self.bind(sample)
        with patch("client.live_yard_binding.serve", return_value=True) as challenge:
            with self.assertRaisesRegex(RuntimeError, "Chassis binding changed"):
                binding()
            challenge.assert_called_once_with(37621, expect_level=SDK_LEVEL, seconds=8, reject_other_level=True)
        with self.assertRaisesRegex(RuntimeError, "invalidated"):
            binding()
        self.assertEqual(sample.call_count, 3)

    def test_unrelated_sdk_level_invalidates_original_binding(self):
        coords = ((4.349, 20.564, 0.993), (-3.657, 20.709, 1))
        binding = self.bind(Mock(return_value=coords))
        with patch("client.live_yard_binding.serve", return_value=False):
            with self.assertRaisesRegex(RuntimeError, "SDK report"):
                binding()
        with self.assertRaisesRegex(RuntimeError, "invalidated"):
            binding()

    def test_unresponsive_service_startup_is_bounded(self):
        with subprocess.Popen([sys.executable, "-c", "import time; time.sleep(10)"],
                              stdout=subprocess.PIPE, text=True) as process:
            try:
                with self.assertRaisesRegex(RuntimeError, "timed out"):
                    ready_port(process, timeout=0.05)
            finally:
                process.terminate()
                process.wait(timeout=3)
