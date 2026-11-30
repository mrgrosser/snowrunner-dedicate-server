import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest


SERVER = Path(__file__).resolve().parents[1] / "server" / "world_store.py"


def truck():
    return {"kind": "vehicle", "model": "test_truck", "owner": "p1",
            "map": "port", "location": "world", "position": [1, -2, 9.5],
            "orientation": [0, 0, 0, 1], "fuel": 98.25, "cargo": ["crate"],
            "damage": {"engine": 7}}


class WorldStoreTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "world.sqlite"
        self.state = {"players": {"p1": {}, "p2": {}},
                      "maps": {"port": {"region": "alaska", "discovery": {"tower": True}}},
                      "missions": {"delivery": {"stage": 2}},
                      "entities": {"v1": truck(), "t1": dict(truck(), kind="trailer",
                                  model="flatbed", owner="p2", location="garage")}}

    def start(self):
        process = subprocess.Popen([sys.executable, str(SERVER), str(self.path)],
                                   text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.addCleanup(self.stop, process)
        return process

    def stop(self, process):
        if not process.stdin.closed:
            process.stdin.close()
        process.wait(timeout=10)
        process.stdout.close()

    def call(self, process, op, **params):
        process.stdin.write(json.dumps(dict(op=op, world="campaign", **params)) + "\n")
        process.stdin.flush()
        return json.loads(process.stdout.readline())

    def commit(self, process, revision):
        return self.call(process, "commit", expected_revision=revision, state=self.state)

    def test_clean_and_abrupt_restart(self):
        first = self.start()
        self.assertEqual(self.commit(first, 0)["revision"], 1)
        self.stop(first)
        second = self.start()
        self.assertEqual(self.call(second, "get")["state"], self.state)
        self.state["entities"]["v1"]["position"] = [9, 8, 7]
        self.assertEqual(self.commit(second, 1)["revision"], 2)
        second.kill()
        second.wait(timeout=10)
        third = self.start()
        self.assertEqual(self.call(third, "get"),
                         {"world": "campaign", "revision": 2, "state": self.state})

    def test_stale_writer_and_invalid_snapshot(self):
        first, second = self.start(), self.start()
        self.assertEqual(self.commit(first, 0)["revision"], 1)
        self.assertEqual(self.commit(second, 0), {"error": "revision_conflict", "revision": 1})
        saved = self.call(first, "get")
        self.state["entities"]["v1"]["owner"] = "missing"
        self.assertEqual(self.commit(second, 1)["error"], "invalid_request")
        self.assertEqual(self.call(second, "get"), saved)

    def test_newer_schema_preserved(self):
        with sqlite3.connect(self.path) as db:
            db.execute("PRAGMA user_version=2")
        db.close()
        result = subprocess.run([sys.executable, str(SERVER), str(self.path)],
                                input="", text=True, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (2,))
        db.close()
