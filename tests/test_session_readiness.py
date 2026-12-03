import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from inspect_session_readiness import READINESS, compare, flag_result, load_report
from observe_backend_log import FreshLog


class SessionReadinessTests(unittest.TestCase):
    def test_only_new_complete_categorized_records_contribute(self):
        message = b"[NetTruckLogs] Replicated host truck private-model private-entity, are initial entities loaded: "
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "log"
            path.write_bytes(message + b"true\n" + message)
            reader = FreshLog(patterns=READINESS)
            self.assertEqual(reader.read(path), [])
            with path.open("ab") as stream:
                stream.write(b"true\n" + message + b"false\n" + b"[time] " + message + b"1")
            self.assertEqual(reader.read(path), ["initial_entities_false"])
            with path.open("ab") as stream:
                stream.write(b"\r\n" + message + b"UNKNOWN\n" + message + b"1 trailing\n")
                stream.write(message.replace(b"[NetTruckLogs]", b"[Other]") + b"1\n")
                stream.write(b"New player joined. UserId: private, UserPlatform: private\n")
                stream.write(b"Peer [12345] disconnected\n")
            self.assertEqual(reader.read(path), ["initial_entities_true", "initial_entities_unrecognized",
                                                 "recent_player_joined", "peer_disconnected"])

    def test_comparison_preserves_missing_quiet_false_and_mixed_observations(self):
        counts = dict.fromkeys(READINESS, 0)
        sample = dict(version=1, opened=True, bytes_read=0, seconds=5, counts=counts)
        self.assertEqual(flag_result(dict(sample, opened=False)), "file_unavailable")
        self.assertEqual(flag_result(sample), "no_fresh_bytes")
        self.assertEqual(flag_result(dict(sample, bytes_read=5)), "no_recognized_flag")
        reference = dict(sample, bytes_read=500, counts=dict(counts, initial_entities_true=1,initial_entities_false=1))
        candidate = dict(sample, bytes_read=100, counts=dict(counts, initial_entities_false=1))
        report = compare(reference,candidate)
        self.assertEqual(report["retail_reference"]["flag"],"true_and_false_observed")
        self.assertEqual(report["candidate"]["flag"],"false_observed")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.json"
            path.write_text(json.dumps(reference))
            self.assertEqual(load_report(path), reference)
            path.write_text(json.dumps(dict(reference, private_id="secret")))
            with self.assertRaises(ValueError):
                load_report(path)
