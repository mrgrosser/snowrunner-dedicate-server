import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from uuid import UUID

TOOLS = Path(__file__).resolve().parents[1] / 'tools'
sys.path.insert(0, str(TOOLS))
from compare_recent_players import compare


class RecentPlayersTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def write(self, name, entries):
        records = [dict(backendId=str(UUID(int=n)), platform=1, dateTime=hex(t), nickName='private')
                   for n, t in entries]
        path = self.root / name
        path.write_bytes(json.dumps({'UserSocialData': {'RecentPlayers': records}}).encode() + b'\0')
        return path

    def test_reordering_and_changed_timestamps(self):
        before = self.write('before', [(3, 2), (4, 2), (5, 2), (6, 2)])
        after = self.write('after', [(7, 3), (5, 3), (4, 2), (3, 1)])
        self.assertEqual(compare(before, after), dict(before=4, after=4, added=1, removed=1,
                         timestamp_advanced=1, timestamp_unchanged=1, timestamp_receded=1))

    def test_duplicate_is_unknown_and_cli_keeps_identity_private(self):
        before = self.write('before', [])
        duplicate = self.write('after', [(9, 1), (9, 2)])
        proc = subprocess.run([sys.executable, str(TOOLS/'compare_recent_players.py'), str(before), str(duplicate)],
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stdout, '')
        self.assertEqual(proc.stderr.strip(), 'Unable to compare the supplied social history copies.')
