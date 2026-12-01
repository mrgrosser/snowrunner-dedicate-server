from contextlib import closing
import hashlib
import hmac
import http.client
from importlib.util import find_spec
import json
from pathlib import Path
import sqlite3
import ssl
import subprocess
import sys
import tempfile
import time
import unittest

from client.yard_receiver import YardBinding, YardReceiver
SERVER = Path(__file__).resolve().parents[1] / "server"
sys.path.insert(0, str(SERVER))
from lan_world import change
from world_store import migrate
from yard_move import BUILD, ENTITY, LEVEL, START_MM, WINDOW_MS, issue, pending


class YardMoveTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.db = self.enterContext(closing(sqlite3.connect(self.directory / "world.sqlite")))
        migrate(self.db)
        change(self.db, "test", LEVEL, 12)
        self.binding = "a" * 32
        self.request_id = "b" * 32

    def issue(self, origin=START_MM, now=100, request_id=None):
        return issue(self.db, "test", "driver", self.binding,
                     request_id or self.request_id, origin, now)

    def test_idempotence_across_restart_and_expiry(self):
        command = self.issue()
        self.assertEqual(command["target_mm"], [-2657, 20709, 1000])
        with closing(sqlite3.connect(self.directory / "world.sqlite")) as reopened:
            self.assertEqual(pending(reopened, "test", "driver", self.binding, 101), command)
            self.assertIsNone(pending(reopened, "test", "driver", self.binding, 99))
        for now in (101, 100 + WINDOW_MS):
            self.assertEqual(self.issue(now=now), command)
        self.assertIsNone(pending(self.db, "test", "driver", self.binding, 100 + WINDOW_MS))
        self.assertIsNone(pending(self.db, "test", "driver", "f" * 32, 101))
        self.assertIsNone(pending(self.db, "test", "other", self.binding, 101))
        with self.assertRaisesRegex(ValueError, "different parameters"):
            self.issue(origin=command["target_mm"])
        with self.assertRaisesRegex(ValueError, "pending"):
            self.issue(request_id="c" * 32)
        second = self.issue(command["target_mm"], 100 + WINDOW_MS, "c" * 32)
        self.assertEqual(second["target_mm"], [-1657, 20709, 1000])

    def test_wrong_origin_and_level(self):
        with self.assertRaisesRegex(ValueError, "outside"):
            self.issue(origin=[4349, 20564, 993])
        change(self.db, "test", "level_us_01_01", 12)
        with self.assertRaisesRegex(ValueError, "centred yard"):
            self.issue()

    def test_receiver_rejects_unsafe_commands(self):
        receiver = YardReceiver.__new__(YardReceiver)
        receiver.nonce, receiver.world, receiver.player, receiver.seen = self.binding, "test", "driver", {}
        live = YardBinding(self.binding, LEVEL, ENTITY, BUILD, START_MM)
        command = self.issue()

        def validate(changes, now=101, binding=live):
            body = json.dumps({"world": "test", "command": command | changes}).encode()
            return receiver._validate(body, binding, now)

        with self.assertRaisesRegex(ValueError, "Oversized"):
            receiver._validate(b" " * 4097, live, 101)
        with self.assertRaisesRegex(ValueError, "world"):
            receiver._validate(b'{"world":"other","command":null}', live, 101)
        for changes in ({"entity": "yard_player"}, {"build": BUILD + 1}, {"binding": "d" * 32},
                        {"target_mm": list(START_MM)}, {"player": "other"}, {"level": "another_yard"},
                        {"origin_mm": [True, 0, 0]}, {"expires_ms": 100000}, {"id": ""}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate(changes)
        with self.assertRaisesRegex(ValueError, "validity"):
            validate({}, now=command["expires_ms"])
        moved = YardBinding(self.binding, LEVEL, ENTITY, BUILD, tuple(command["target_mm"]))
        with self.assertRaisesRegex(ValueError, "left the command origin"):
            validate({}, binding=moved)
        status, move = validate({})
        self.assertEqual(status, "validated_awaiting_simulation_dispatch")
        self.assertEqual(move.target_mm, tuple(command["target_mm"]))
        self.assertEqual(validate({}, binding=moved), ("already_validated", None))
        with self.assertRaisesRegex(ValueError, "reused"):
            validate({"expires_ms": command["expires_ms"] - 1})

    @unittest.skipUnless(find_spec("cryptography"), "checkpoint certificate dependency is absent")
    def test_authenticated_https_delivery(self):
        key = bytes(range(32))
        (self.directory / "driver.ini").write_text("[world]\nplayer=driver\nkey=" + key.hex())
        with subprocess.Popen([sys.executable, str(SERVER / "checkpoint.py"), "--directory",
                               str(self.directory), "--world", "test", "--host", "127.0.0.1",
                               "--port", "0"], stdout=subprocess.PIPE, text=True) as server:
            try:
                port = int(server.stdout.readline().split()[-1])
                kit_config = self.directory / "SnowLoader/world.ini"
                kit_config.parent.mkdir()
                kit_config.write_text("[world]\nplayer=driver\nhost=127.0.0.1\nkey=" + key.hex())
                receiver = YardReceiver(self.directory, "test", port)
                self.binding = receiver.nonce
                live = YardBinding(self.binding, LEVEL, ENTITY, BUILD, START_MM)
                self.assertEqual(receiver.poll(lambda: live), ("no_pending_command", None))
                ctx = ssl.create_default_context(cafile=str(self.directory / "host.pem"))
                headers = {"Authorization": "Bearer " + hmac.digest(key, b"checkpoint-v1", hashlib.sha256).hex(),
                           "X-Player": "driver", "X-Yard-Binding": self.binding, "X-Level": LEVEL,
                           "X-Entity": ENTITY, "X-Steam-Build": str(BUILD)}

                def get(overrides):
                    with closing(http.client.HTTPSConnection("127.0.0.1", port, timeout=3, context=ctx)) as conn:
                        conn.request("GET", "/yard-move", headers=headers | overrides)
                        response = conn.getresponse()
                        return response.status, response.read()

                command = self.issue(now=time.time_ns() // 1_000_000)
                status, move = receiver.poll(lambda: live)
                self.assertEqual(status, "validated_awaiting_simulation_dispatch")
                self.assertEqual(move.target_mm, tuple(command["target_mm"]))
                self.assertEqual(receiver.poll(lambda: live), ("already_validated", None))
                invalid = YardBinding("c" * 32, LEVEL, ENTITY, BUILD, START_MM)
                samples = iter((live, invalid))
                with self.assertRaisesRegex(ValueError, "binding changed"):
                    receiver.poll(lambda: next(samples))
                for _ in range(2):
                    status, data = get({})
                    self.assertEqual(status, 200)
                    self.assertEqual(json.loads(data), {"world": "test", "command": command})
                self.assertEqual(get({"Authorization": "Bearer invalid"})[0], 403)
                for field in ("X-Entity", "X-Level", "X-Steam-Build"):
                    self.assertEqual(get({field: "wrong"})[0], 400)
                self.assertIsNone(json.loads(get({"X-Yard-Binding": "c" * 32})[1])["command"])
            finally:
                server.terminate()
                server.wait(timeout=10)


if __name__ == "__main__":
    unittest.main()
