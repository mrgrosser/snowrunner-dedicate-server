import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from client.join_world import apply_clock, apply_discovery


class ClockTest(unittest.TestCase):
    def test_discovery_preserves_existing_tower_and_retries_without_writing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "CompleteSave1.cfg"
            level = "level_us_01_01"
            flags = {"US_01_01_W3": False, "US_01_01_W1": True}
            save = {"lastLoadedLevel": level, "watchPointsData": {"data": {level: flags}}}
            path.write_text(json.dumps({"CompleteSave1": {"SslValue": save}}))
            payload = json.dumps({"revision": 7, "level": level, "towers": ["US_01_01_W3"]})
            for expected in (["US_01_01_W3"], []):
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                self.assertEqual(apply_discovery(root, payload, 2, digest, root / "backup"), (7, expected))
            value = json.loads(path.read_bytes())["CompleteSave1"]["SslValue"]
            self.assertTrue(all(value["watchPointsData"]["data"][level].values()))
            self.assertEqual(len(list((root / "backup").glob("*.bak"))), 1)

    def test_changes_only_native_hour_and_keeps_local_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "CompleteSave2.cfg"
            save = {"gameTime": 9.5, "lastLoadedLevel": "level_us_01_01", "saveId": 18}
            wrapper = {"CompleteSave2": {"SslValue": save}, "cfg_version": 1}
            raw = json.dumps(wrapper).encode() + b"\0"
            path.write_bytes(raw)
            payload = json.dumps({"hour": 23, "level": save["lastLoadedLevel"]})
            digest = hashlib.sha256(raw).hexdigest()
            apply_clock(root, payload, 3, digest, root / "backup")
            result = path.read_bytes()
            wrapper["CompleteSave2"]["SslValue"]["gameTime"] = 23.0
            self.assertTrue(result.endswith(b"\0"))
            self.assertEqual(json.loads(result[:-1]), wrapper)
            self.assertEqual(next((root / "backup").glob("*.bak")).read_bytes(), raw)
            with self.assertRaises(ValueError):
                apply_clock(root, payload, 3, digest, root / "backup")
            self.assertEqual(path.read_bytes(), result)
