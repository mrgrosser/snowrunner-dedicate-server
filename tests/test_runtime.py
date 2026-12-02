import hashlib
import hmac
import http.client
import json
from pathlib import Path
import secrets
import socket
import ssl
import sys
import tempfile
import threading
import time
import unittest
from contextlib import closing

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from runtime import Config, LEASE_SECONDS, Runtime, serve
from lan_world import signed


class RuntimeTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.cfg = Config(root / "data", root / "config", "first", "test.invalid", 0, 0, 0,
                          root / "config" / "admin.token", "test")
        self.runtime = Runtime(self.cfg)
        self.addCleanup(lambda: self.runtime.db.close())
        self.level = "mod_level_test"
        self.key = bytes.fromhex(self.runtime.enroll("guest")["key"])

    def message(self, kind, *args, now=None):
        now = time.time() if now is None else now
        stamp = int(now if kind in ("SRW1","SRW2") else now * 1000)
        body = " ".join(map(str, (kind, "guest", stamp, secrets.token_hex(16), self.level, *args)))
        return signed(self.key, body.encode())

    def test_authenticated_clock_sample_corrects_skew_without_relaxing_pose_freshness(self):
        server_now = time.time()
        client_now = server_now - 3.8
        request = self.message("SRW2", -1, 0, now=client_now)
        reply = self.runtime.packet(request, server_now)
        body, signature = reply.rsplit(b" ", 1)
        self.assertEqual(reply, signed(self.key, body))
        proto, nonce, world, map_id, revision, hour, server_ms = body.split()
        self.assertEqual((proto, nonce, world), (b"SRW2", request.split()[3], b"first"))
        self.assertIsNone(self.runtime.packet(self.message("SRP1", "put", 1, 2, 3, 4, now=client_now), server_now))
        self.assertTrue(self.runtime.packet(self.message("SRP1", "put", 1, 2, 3, 4, now=int(server_ms)/1000), server_now))
        self.assertEqual(self.runtime.last_pose("first", "guest")["position_mm"], [1, 2, 3])

    def test_upgrade_preserves_preexisting_enrollment_private_records(self):
        # Recreate the on-disk version before enrollment-scoped private records.
        with self.runtime.db:
            self.runtime.db.execute("DROP TABLE legacy_record_owners")
            self.runtime.db.execute("INSERT INTO vehicle_telemetry VALUES (?,?,?,?,?,?,?,?)",
                                    ("first", "guest", self.level, 100, 200, 300, 450, time.time()))
        self.runtime.db.close()
        self.runtime = Runtime(self.cfg)
        self.assertEqual(self.runtime.private_owner("guest",self.key),"guest")
        self.assertEqual(self.runtime.last_pose("first","guest")["position_mm"], [100,200,300])
        self.runtime.revoke("guest")
        replacement = bytes.fromhex(self.runtime.enroll("guest")["key"])
        self.runtime.db.close()
        self.runtime = Runtime(self.cfg)
        self.assertNotEqual(self.runtime.private_owner("guest",replacement),"guest")
        self.assertIsNone(self.runtime.last_pose("first","guest"))

    def test_lease_auth_and_metadata(self):
        now = time.time()
        meta = self.message("SRM1", "0.1.0", "unknown", 123456, now=now)
        self.assertIsNone(self.runtime.packet(meta, now))
        self.assertTrue(self.runtime.packet(self.message("SRW1", -1, 0, now=now), now))
        self.assertTrue(self.runtime.packet(meta, now))
        self.assertIsNone(self.runtime.packet(meta, now))
        metrics = self.runtime.metrics()
        self.assertEqual((metrics["udp_received"], metrics["udp_authenticated"]), (4, 2))
        session, = metrics["connected_players"]
        self.assertEqual(session["client_version"], "0.1.0")
        self.assertIsNone(session["vehicle_model"])
        self.assertEqual(session["steam_build"], "123456")
        self.assertEqual(session["accepted_packets"], 2)
        self.assertEqual(session["packet_counts"], {"SRW1":1, "SRM1":1})
        self.assertEqual((session["last_packet_at"], session["last_protocol"]), (now, "SRM1"))
        self.runtime.expire(now + LEASE_SECONDS)
        self.assertEqual(self.runtime.metrics()["connected_players"], [])
        self.assertEqual(self.runtime.metrics()["previous_sessions"][0]["accepted_packets"], 2)
        self.runtime.disconnect("guest")
        self.assertIsNone(self.runtime.packet(self.message("SRW1", -1, 0, now=now), now))
        later = now + LEASE_SECONDS + 1
        self.assertTrue(self.runtime.packet(self.message("SRW1", -1, 0, now=later), later))
        self.runtime.revoke("guest")
        self.assertIsNone(self.runtime.packet(self.message("SRW1", -1, 0, now=later), later))
        self.assertEqual(self.runtime.metrics()["previous_sessions"], [])
        self.runtime.enroll("guest")
        self.assertEqual(self.runtime.metrics()["previous_sessions"], [])

    def test_real_udp_https_and_restart(self):
        # Pick three unused loopback ports while the sockets are all reserved.
        sockets = [socket.socket(type=kind) for kind in (socket.SOCK_DGRAM, socket.SOCK_STREAM, socket.SOCK_STREAM)]
        try:
            for sock in sockets:
                sock.bind(("127.0.0.1", 0))
            self.cfg.udp, self.cfg.https, self.cfg.admin_port = [s.getsockname()[1] for s in sockets]
        finally:
            for sock in sockets:
                sock.close()
        stop = threading.Event()
        worker = threading.Thread(target=serve, args=(self.runtime, stop, "127.0.0.1"), daemon=True)
        worker.start()
        context = ssl.create_default_context(cafile=str(self.cfg.config / "host.pem"))
        headers = {"Authorization": "Bearer " + self.cfg.token.read_text().strip()}

        def request(port, path, headers, payload=None):
            with closing(http.client.HTTPSConnection("127.0.0.1", port, context=context, timeout=2)) as conn:
                conn.request("GET" if payload is None else "POST", path, headers=headers,
                             body=json.dumps(payload) if isinstance(payload, dict) else payload)
                response = conn.getresponse()
                if port == self.cfg.https and response.status == 200:
                    self.assertLess(abs(time.time()*1000 - int(response.getheader("X-Server-Time-Ms"))), 2000)
                return response.status, response.read()

        try:
            deadline = time.monotonic() + 5
            while True:
                try:
                    self.assertEqual(request(self.cfg.admin_port, "/healthz", {})[0], 200)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(0.05)
            with socket.socket(type=socket.SOCK_DGRAM) as peer:
                peer.settimeout(2)
                for msg in (self.message("SRW1", -1, 0), self.message("SRP1", "put", 1000, 2000, -3000, 100)):
                    peer.sendto(msg, ("127.0.0.1", self.cfg.udp))
                    reply = peer.recv(1024)
                    self.assertEqual(reply, signed(self.key, reply.rsplit(b" ", 1)[0]))
                other = bytes.fromhex(self.runtime.enroll("observer")["key"])
                for kind, args in (("SRW1", "-1 0"), ("SRP1", "get guest")):
                    stamp = int(time.time() * (1 if kind == "SRW1" else 1000))
                    nonce = secrets.token_hex(16)
                    msg = signed(other, f"{kind} observer {stamp} {nonce} {self.level} {args}".encode())
                    peer.sendto(msg, ("127.0.0.1", self.cfg.udp))
                    reply = peer.recv(1024)
                    body = reply.rsplit(b" ", 1)[0]
                    self.assertEqual(reply, signed(other, body))
                    self.assertEqual(body.split()[1].decode(), nonce)
                    if kind == "SRP1":
                        self.assertEqual(body.split()[3:], [b"1000", b"2000", b"-3000", b"100"])
            player_auth = {"X-Player":"guest", "Authorization":"Bearer " + hmac.digest(
                self.key, b"checkpoint-v1", hashlib.sha256).hex()}
            self.assertEqual(request(self.cfg.https, "/vehicle-checkpoint", headers)[0], 403)
            status, body = request(self.cfg.https, "/vehicle-checkpoint", player_auth)
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body)["telemetry"]["position_mm"], [1000, 2000, -3000])
            status, body = request(self.cfg.admin_port, "/api/status", headers)
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(body)["connected_players"][0]["player"], "guest")
            headers["Content-Type"] = "application/json"
            self.assertEqual(request(self.cfg.admin_port, "/api/worlds/create", headers,
                             dict(world="second", map="level_us_01_01", hour=8))[0], 200)
            self.assertEqual(request(self.cfg.admin_port, "/api/worlds/select", headers, dict(world="second"))[0], 200)
            self.assertIsNone(json.loads(request(self.cfg.https, "/vehicle-checkpoint", player_auth)[1])["telemetry"])
            wrong = {**player_auth, "X-World":"first"}
            scoped = {**player_auth, "X-World":"second"}
            target = dict(identity="0123456789abcdef", map="level_us_01_01", anchor="1488", position=[1,2,3])
            pose = dict(target, orientation=[1,0,0,0,1,0,0,0,1])
            for path, payload in (("/discovery", b"US_01_01_W3"), ("/parking", target), ("/pose", pose)):
                self.assertEqual(request(self.cfg.https, path, wrong)[0], 409)
                self.assertEqual(request(self.cfg.https, path, wrong, payload)[0], 409)
            self.assertEqual(json.loads(request(self.cfg.https, "/checkpoint", scoped)[1])["revision"], 1)
            for path, payload in (("/discovery", b"US_01_01_W3"), ("/parking", target), ("/pose", pose)):
                status, body = request(self.cfg.https, path, scoped, payload)
                self.assertEqual((status, json.loads(body)["world"]), (200,"second"))
                self.assertEqual(json.loads(request(self.cfg.https, path, scoped)[1])["world"], "second")
                self.assertNotIn("world", json.loads(request(self.cfg.https, path, player_auth)[1]))
            self.runtime.revoke("guest")
            new_key = bytes.fromhex(self.runtime.enroll("guest")["key"])
            replacement = {"X-Player":"guest", "Authorization":"Bearer "+hmac.digest(
                new_key,b"checkpoint-v1",hashlib.sha256).hex()}
            for path in ("/pose", "/parking"):
                self.assertEqual(request(self.cfg.https,path,replacement)[0],404)
                self.assertEqual(request(self.cfg.https,path,player_auth)[0],403)
            self.assertIn("US_01_01_W3",json.loads(request(self.cfg.https,"/discovery",replacement)[1])["towers"])
            self.runtime.select("first")
            self.assertIsNone(json.loads(request(self.cfg.https,"/vehicle-checkpoint",replacement)[1])["telemetry"])
            self.runtime.select("second")
            issue = {"world":"second", "access":"private", "player":"guest", "ttl_seconds":300}
            self.assertEqual(request(self.cfg.admin_port, "/api/codes/issue", {}, issue)[0], 401)
            status, raw = request(self.cfg.admin_port, "/api/codes/issue", headers, issue)
            self.assertEqual(status, 200)
            invitation = json.loads(raw)
            code_request = {"code":invitation["code"], "request_id":secrets.token_hex(16)}
            self.assertEqual(request(self.cfg.https, "/world-session/code", {}, code_request)[0], 403)
            status, raw = request(self.cfg.https, "/world-session/code", replacement, code_request)
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(raw)["world"], "second")
            self.assertEqual(request(self.cfg.admin_port, "/api/codes/revoke", headers,
                                     {"code_id":invitation["code_id"]})[0], 200)
            self.assertEqual(request(self.cfg.https, "/world-session/code", replacement, code_request)[0], 404)
        finally:
            stop.set()
            worker.join(5)
        self.assertFalse(worker.is_alive())
        self.runtime.db.close()
        self.runtime = Runtime(self.cfg)
        self.assertEqual(self.runtime.world, "second")
        self.assertEqual(self.runtime.metrics()["connected_players"], [])
        self.assertEqual(self.runtime.metrics()["previous_sessions"], [])
        self.runtime.select("first")
        stats = self.runtime.metrics()
        self.assertEqual(stats["world_revision"], 1)
        self.assertEqual({p["player"] for p in stats["previous_sessions"]}, {"observer"})
        activity, = stats["checkpoint_activity"]
        self.assertEqual((activity["player"],activity["response_count"]), ("guest",1))
        self.runtime.revoke("guest")
        self.runtime.enroll("guest")
        self.assertEqual(self.runtime.metrics()["checkpoint_activity"], [])
        self.assertEqual([p["player"] for p in self.runtime.metrics()["previous_sessions"]], ["observer"])
        self.assertIsNone(self.runtime.last_pose("first", "guest"))
        self.assertNotEqual(self.runtime.credential("guest"), self.key)
