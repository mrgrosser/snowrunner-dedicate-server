import tempfile
import unittest
from pathlib import Path

from tools.observe_backend_log import FreshLog, MAX_LINE


JOIN = b"New player joined. UserId: PRIVATE_USER, UserPlatform: PRIVATE_PLATFORM\r\n"
REPLICATED = b"[Backend] Replicated host truck PRIVATE_MODEL PRIVATE_ENTITY, are initial entities loaded: true\n"
LEFT = b"Peer [123] disconnected\n"


class ObserverTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "log"
        self.reader = FreshLog()

    def poll(self):
        return self.reader.read(self.path)

    def append(self, data):
        with self.path.open("ab") as stream:
            stream.write(data)

    def test_fresh_only_and_private(self):
        self.path.write_bytes(JOIN + b"old partial:")
        self.assertEqual(self.poll(), [])
        self.append(LEFT + b"Loaded: PRIVATE_ENTITY\nUnloaded: PRIVATE_ENTITY\n")
        self.assertEqual(self.poll(), [])
        self.append(JOIN + REPLICATED[:-4])
        self.assertEqual(self.poll(), ["recent_player_joined"])
        self.append(REPLICATED[-4:] + LEFT)
        self.assertEqual(self.poll(), ["host_truck_replicated", "peer_disconnected"])
        self.assertEqual(self.poll(), [])

    def test_rotation_and_truncation(self):
        self.assertEqual(self.poll(), [])
        self.append(JOIN + REPLICATED[:-1])
        self.assertEqual(self.poll(), ["recent_player_joined"])
        self.path.rename(self.path.with_suffix(".old"))
        self.path.write_bytes(LEFT)
        self.assertEqual(self.poll(), ["peer_disconnected"])
        self.path.write_bytes(JOIN)
        self.assertEqual(self.poll(), ["recent_player_joined"])
        self.path.write_bytes(LEFT)
        self.assertEqual(self.poll(), ["peer_disconnected"])

    def test_discard_large_unrelated_lines(self):
        self.assertEqual(self.poll(), [])
        self.append(b"x" * (MAX_LINE + 2))
        self.assertEqual(self.poll(), [])
        self.append(LEFT + b"arbitrary chat: " + LEFT + LEFT)
        self.assertEqual(self.poll(), ["peer_disconnected"])

    def test_same_game_id_scoped_to_one_reader(self):
        first = FreshLog(correlate_trucks=True)
        second = FreshLog(correlate_trucks=True)
        for reader in [self.reader, first, second]:
            reader.read(self.path)
        self.append(b"[NetTruckLogs] Replicated host truck pickup PRIVATE_A, are initial entities loaded: true\n"
                    b"[NetTruckLogs] Loaded: PRIVATE_A pickup\n"
                    b"[NetTruckLogs] Unloaded: PRIVATE_B\n"
                    b"[NetTruckLogs] Unloaded: PRIVATE_A\n"
                    b"[SomethingElse] Unloaded: PRIVATE_A\n"
                    b"[Chat] [NetTruckLogs] Unloaded: PRIVATE_A\n"
                    b"[NetTruckLogs] Unloaded: {00000000-0000-0000-0000-000000000000}\n")
        for reader in [self.reader, first, second]:
            reader.read(self.path)
        self.assertEqual(self.reader.truck_events, [])
        self.assertEqual([e["event"] for e in first.truck_events], ["replicated", "loaded", "unloaded", "unloaded"])
        aliases = [e["log_truck_alias"] for e in first.truck_events]
        self.assertEqual(aliases[0], aliases[1])
        self.assertEqual(aliases[0], aliases[3])
        self.assertNotEqual(aliases[0], aliases[2])
        self.assertNotEqual(aliases[0], second.truck_events[0]["log_truck_alias"])
        self.assertNotIn("PRIVATE", repr(first.truck_events))
