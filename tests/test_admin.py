import base64
import http.client
import json
import sqlite3
import ssl
import sys
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from admin import make_server
from checkpoint import init_certificate
from world_store import migrate


class AdminTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / "world.sqlite"
        with closing(sqlite3.connect(self.db)) as db:
            migrate(db)
        token_file = self.root / "admin.token"
        self.token = "admin-test-token-only-for-local-https"
        token_file.write_text(self.token)
        self.roster = set()
        self.calls = []
        self.active = "base"
        init_certificate(self.root, "127.0.0.1")
        server = make_server("127.0.0.1", 0, lambda: self.active, self.db, token_file,
                             lambda: {"version": "test", "recent_events": [
                                 {"event": "server_ready", "timestamp": 1, "token": "secret"},
                                {"event": "session_left", "timestamp": 3, "world": "test_world",
                                 "player_id": "b"*32, "session":"secret"},
                                 {"event": "untrusted user-controlled event", "timestamp": 2}]},
                             cert_file=self.root / "host.pem", key_file=self.root / "tls.key",
                             settings={"enroll_player": self.enroll, "list_players": lambda: sorted(self.roster),
                                       "select_world": lambda name: setattr(self, "active", name),
                                       "revoke_player": self.roster.remove},
                             disconnect=self.calls.append)
        self.port = server.server_port
        self.tls = ssl.create_default_context(cafile=str(self.root / "host.pem"))
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

    def enroll(self, player):
        if player in self.roster:
            raise FileExistsError()
        self.roster.add(player)
        return {"player": player, "key": "private-test-key"}

    def request(self, path, data=None, *, token=True, extra=None):
        headers = {"Authorization": "Bearer " + self.token} if token else {}
        if data is not None:
            headers["Content-Type"] = "application/json"
        headers.update(extra or {})
        with closing(http.client.HTTPSConnection("127.0.0.1", self.port, context=self.tls, timeout=3)) as client:
            client.request("GET" if data is None else "POST", path,
                           json.dumps(data) if data is not None else None, headers)
            res = client.getresponse()
            body = res.read()
            return res.status, json.loads(body) if res.getheader("Content-Type") == "application/json" else body

    def test_dashboard_authentication_certificate_and_origin(self):
        self.assertEqual(self.request("/healthz", token=False), (200, {"status": "ok"}))
        for path in ("/", "/admin.js", "/api/status", "/api/host.pem", "/api/client.zip", "/api/events.json"):
            self.assertEqual(self.request(path, token=False)[0], 401)
        basic = base64.b64encode(("admin:" + self.token).encode()).decode()
        self.assertIn(b"Server overview", self.request("/", extra={"Authorization": "Basic " + basic})[1])
        self.assertEqual(self.request("/api/host.pem")[1], (self.root / "host.pem").read_bytes())
        self.assertEqual(self.request("/api/backups", {}, extra={"Origin": "https://unrelated.invalid"})[0], 403)
        self.assertEqual(self.request("/api/backups", {}, extra={"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.request("/api/players/enroll", {"player": "../bad"})[0], 400)
        clean = [{"event": "server_ready", "timestamp": 1}]
        left = {"event":"session_left","timestamp":3}
        self.assertEqual(self.request("/api/status")[1]["recent_events"],
                         clean+[dict(left,world="test_world",player_id="b"*32)])
        self.assertEqual(self.request("/api/events.json")[1], {"events": clean+[left]})

    def test_client_archive_is_protected_and_path_fixed(self):
        self.assertFalse(self.request("/api/status")[1]["client_archive_available"])
        self.assertEqual(self.request("/api/client.zip")[0], 404)
        directory = self.root / "client"
        directory.mkdir()
        archive = directory / "SnowRunnerClient.zip"
        archive.write_bytes(b"test archive")
        self.assertTrue(self.request("/api/status")[1]["client_archive_available"])
        self.assertEqual(self.request("/api/client.zip", token=False)[0], 401)
        self.assertEqual(self.request("/api/client.zip"), (200, b"test archive"))
        for path in ("/api/client.zip?file=../admin.token", "/api/client/../tls.key", "/api/%2e%2e/admin.token"):
            self.assertEqual(self.request(path)[0], 404)

    def test_world_access_actions_and_consistent_backup(self):
        new = {"world": "testworld", "map": "level_us_01_01", "hour": 4}
        self.assertEqual(self.request("/api/worlds/create", new)[1]["revision"], 1)
        self.assertEqual(self.request("/api/worlds/create", new)[0], 409)
        self.assertEqual(self.request("/api/worlds/select", {"world": "testworld"})[0], 200)
        self.assertEqual(self.request("/api/settings", {**new, "hour": 6})[1]["revision"], 2)
        self.assertEqual(self.request("/api/players/enroll", {"player": "guest"})[1]["key"], "private-test-key")
        self.assertEqual(self.request("/api/players/enroll", {"player": "guest"})[0], 409)
        state = self.request("/api/status")[1]
        self.assertEqual((state["world"], state["worlds"][0]["hour"], state["enrolled_players"]),
                         ("testworld", 6, ["guest"]))
        self.assertNotIn("private-test-key", json.dumps(state))
        self.assertEqual(self.request("/api/players/disconnect", {"player": "guest"})[0], 200)
        self.assertEqual(self.calls, ["guest"])
        self.assertEqual(self.request("/api/players/revoke", {"player": "guest"})[0], 200)
        self.assertEqual(self.request("/api/status")[1]["enrolled_players"], [])
        result = self.request("/api/backups", {})[1]
        with closing(sqlite3.connect(self.root / "backups" / result["backup"])) as db:
            self.assertEqual(db.execute("SELECT id,revision FROM worlds").fetchone(), ("testworld", 2))
