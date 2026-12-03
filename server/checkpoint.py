"""Serve the server-owned world, map, revision and hour over authenticated TLS."""
import argparse
import configparser
import datetime
import hashlib
import hmac
import ipaddress
import json
import math
import os
import re
from pathlib import Path
import secrets
import sqlite3
import ssl
import time
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from world_store import dispatch
from yard_move import BUILD, ENTITY, LEVEL, pending

TOWERS = {f"US_01_01_W{i}" for i in (1, 3, 4, 5, 6, 7, 8, 9)}
BLACK_RIVER = "level_us_01_01"


def discover(db, world, tower):
    if tower not in TOWERS:
        raise ValueError("Unknown Black River tower")
    for _ in range(5):
        record = dispatch(db, {"op": "get", "world": world})
        state = record["state"]
        if state["active_map"] != BLACK_RIVER:
            raise ValueError("World is on another map")
        if (db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='canonical_campaigns'").fetchone()
                and db.execute("SELECT 1 FROM canonical_campaigns WHERE world=?", (world,)).fetchone()):
            raise ValueError("Canonical worlds use invitation-scoped campaign transactions")
        discoveries = state["maps"][BLACK_RIVER]["discovery"]
        if discoveries.get(tower) is True:
            return record["revision"]
        discoveries[tower] = True
        result = dispatch(db, {"op": "commit", "world": world, "state": state,
                               "expected_revision": record["revision"]})
        if "error" not in result:
            return result["revision"]
    raise ValueError("World is busy, retry")


def validate_target(target, pose=False, level=BLACK_RIVER):
    fields = {"identity", "map", "anchor", "position"}
    if pose:
        fields.add("orientation")
    if (not isinstance(target, dict) or set(target) != fields
            or target["map"] != level or not isinstance(target["identity"], str)
            or not re.fullmatch("[a-f0-9]{16}", target["identity"])
            or not isinstance(target["anchor"], str) or not re.fullmatch(r"[0-9]{1,4}", target["anchor"])
            or not isinstance(target["position"], list) or len(target["position"]) != 3
            or not all(type(n) in (int, float) and math.isfinite(n) and abs(n) < 10000 for n in target["position"])):
        raise ValueError("Invalid parking record")
    if pose:
        matrix = target["orientation"]
        if not isinstance(matrix, list) or len(matrix) != 9 or not all(type(x) in (float,int) and abs(x)<=1.01 for x in matrix):
            raise ValueError("Invalid rotation")
        a,b,c = matrix[:3],matrix[3:6],matrix[6:]
        cross = [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]
        if max(abs(math.hypot(*axis)-1) for axis in (a,b,c)) > .005 or math.dist(cross,c) > .005:
            raise ValueError("Expected a right-handed rotation")


def reserve_parking(db, world, player, target, pose=False):
    validate_target(target, pose)
    record = dispatch(db, {"op": "get", "world": world})
    targets = record["state"].setdefault("pose_targets" if pose else "parking_targets", {})
    if player in targets:
        if targets[player] != target:
            raise ValueError("Parking position already reserved")
        return record["revision"]
    targets[player] = target
    result = dispatch(db, {"op": "commit", "world": world, "state": record["state"],
                           "expected_revision": record["revision"]})
    if "error" in result:
        raise ValueError("Retry parking reservation")
    return result["revision"]


def init_certificate(directory, host):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    pem = serialization.Encoding.PEM
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "SnowRunner private test")])
    now = datetime.datetime.now(datetime.timezone.utc)
    names = [x509.IPAddress(ipaddress.ip_address("127.0.0.1")), x509.DNSName("localhost")]
    try:
        public_name = x509.IPAddress(ipaddress.ip_address(host))
    except ValueError:
        public_name = x509.DNSName(host)
    if public_name not in names:
        names.append(public_name)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(minutes=5))
            .not_valid_after(now + datetime.timedelta(days=365))
            .add_extension(x509.SubjectAlternativeName(names), False)
            .sign(key, hashes.SHA256()))
    with os.fdopen(os.open(directory / "tls.key", os.O_WRONLY | os.O_EXCL | os.O_CREAT, 0o600), "wb") as f:
        f.write(key.private_bytes(pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    with (directory / "host.pem").open("xb") as f:
        f.write(cert.public_bytes(pem))


def manifest(directory, world):
    with closing(sqlite3.connect(directory / "world.sqlite")) as db:
        record = dispatch(db, {"op": "get", "world": world})
    state = record["state"]
    return json.dumps({"world": world, "revision": record["revision"],
                       "level": state["active_map"], "hour": state["clock_hour"]}).encode()


def make_checkpoint_server(host, port, directory, active_world, credential, cert_dir, *, last_pose=None,
                           auth_error=None, response_sent=None, world_api=None, private_owner=None):
    from world_api import Conflict, ROUTES, StaleSession
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert_dir / "host.pem", cert_dir / "tls.key")

    class Download(BaseHTTPRequestHandler):
        def authorized(self):
            player = self.headers.get("X-Player", "")
            token = self.headers.get("Authorization", "")
            key = credential(player)
            expected = "Bearer " + hmac.digest(key, b"checkpoint-v1", hashlib.sha256).hex() if key else None
            if expected is None or not secrets.compare_digest(token.encode(), expected.encode()):
                if auth_error is not None:
                    auth_error()
                self.send_error(403)
                return False
            self.authorized_key = key
            try:
                self.owner = private_owner(player,key) if private_owner else player
            except PermissionError:
                self.send_error(403)
                return False
            self.world = active_world()
            sessions = self.headers.get_all("X-Session")
            catalog = world_api is not None and self.path == "/worlds" and self.command == "GET"
            # A switch validates the current grant or an exact retry of its predecessor under one lock.
            switching = world_api is not None and self.path in ("/world-session/switch", "/world-session/code") and self.command == "POST"
            if sessions is not None and not catalog and not switching:
                try:
                    if world_api is None or len(sessions) != 1:
                        raise StaleSession("stale_session")
                    self.world = world_api.resolve(player, sessions[0])
                except StaleSession:
                    self.api_error(401,"stale_session")
                    return False
            expected = self.headers.get_all("X-World")
            selecting = world_api is not None and self.path == "/world-session" and self.command == "POST"
            if expected is not None and not selecting and not catalog and not switching and expected != [self.world]:
                self.send_error(409, "Selected world differs from requested world")
                return False
            self.scope = {"world": self.world} if expected else {}
            return True

        def api_error(self, code, error):
            data = json.dumps({"error":error}).encode()
            self.send_response(code)
            self.send_header("Content-Type","application/json")
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Length",str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def world_request(self):
            try:
                body = None
                if self.command == "POST":
                    length = int(self.headers.get("Content-Length","0"))
                    limit = 65536 if self.path == "/campaign/commit" else 4096
                    if self.headers.get("Transfer-Encoding") or not 1 <= length <= limit:
                        raise ValueError("Invalid body length")
                    body = json.loads(self.rfile.read(length))
                result = world_api.handle(self.path, self.command, self.headers["X-Player"],
                    self.authorized_key, self.headers, body)
            except StaleSession:
                self.api_error(401,"stale_session")
            except Conflict as err:
                self.api_error(409,str(err))
            except PermissionError:
                self.api_error(403,"invalid_enrollment")
            except LookupError:
                self.api_error(404,"not_found")
            except (ValueError,TypeError,OverflowError,RecursionError):
                self.api_error(400,"invalid_request")
            else:
                self.world = result.get("world",self.world)
                self.reply(json.dumps(result).encode())

        def reply(self, data):
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Server-Time-Ms", str(time.time_ns() // 1_000_000))
            self.end_headers()
            self.wfile.write(data)
            if response_sent and self.path not in ("/world-snapshot", "/persistent-world", "/vehicles"):
                response_sent(self.world, self.headers["X-Player"], self.authorized_key, self.command, self.path)

        def do_GET(self):
            if not self.authorized():
                return
            world = self.world
            if world_api is not None and self.path in ROUTES:
                self.world_request()
            elif self.path == "/checkpoint":
                self.reply(manifest(directory, world))
            elif self.path == "/vehicle-checkpoint" and last_pose is not None:
                player = self.headers["X-Player"]
                self.reply(json.dumps({"world": world, "player": player,
                                       "telemetry": last_pose(world, self.owner)}).encode())
            elif self.path == "/yard-move":
                binding = self.headers.get("X-Yard-Binding", "")
                if (not re.fullmatch("[0-9a-f]{32}", binding)
                        or self.headers.get("X-Level") != LEVEL
                        or self.headers.get("X-Entity") != ENTITY
                        or self.headers.get("X-Steam-Build") != str(BUILD)):
                    self.send_error(400)
                    return
                with closing(sqlite3.connect(directory / "world.sqlite")) as db:
                    command = pending(db, world, self.headers["X-Player"], binding,
                                      time.time_ns() // 1_000_000)
                self.reply(json.dumps({"world": world, "command": command}).encode())
            elif self.path in ("/parking", "/pose"):
                with closing(sqlite3.connect(directory / "world.sqlite")) as db:
                    record = dispatch(db, {"op": "get", "world": world})
                field = "pose_targets" if self.path == "/pose" else "parking_targets"
                target = record["state"].get(field, {}).get(self.owner)
                if target is None:
                    self.send_error(404)
                    return
                self.reply(json.dumps({**self.scope, "revision": record["revision"], "target": target}).encode())
            elif self.path == "/discovery":
                with closing(sqlite3.connect(directory / "world.sqlite")) as db:
                    record = dispatch(db, {"op": "get", "world": world})
                flags = record["state"]["maps"].get(BLACK_RIVER, {}).get("discovery", {})
                self.reply(json.dumps({**self.scope, "revision": record["revision"], "level": BLACK_RIVER,
                                       "towers": sorted(k for k in TOWERS if flags.get(k) is True)}).encode())
            else:
                self.send_error(404)

        def do_POST(self):
            if not self.authorized():
                return
            world = self.world
            if world_api is not None and self.path in ROUTES:
                self.world_request()
                return
            if self.path not in ("/discovery", "/parking", "/pose"):
                self.send_error(404)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 1 <= length <= (32 if self.path == "/discovery" else 512):
                    raise ValueError("Invalid length")
                body = self.rfile.read(length).decode("ascii")
                with closing(sqlite3.connect(directory / "world.sqlite")) as db:
                    if self.path in ("/parking", "/pose"):
                        revision = reserve_parking(db, world, self.owner, json.loads(body), self.path == "/pose")
                    else:
                        revision = discover(db, world, body)
            except ValueError:
                self.send_error(400)
                return
            self.reply(json.dumps({**self.scope, "revision": revision}).encode())

        def log_message(self, *args):
            pass

    class Service(ThreadingHTTPServer):
        daemon_threads = False

        def get_request(self):
            sock, addr = super().get_request()
            sock.settimeout(5)
            return sock, addr

    service = Service((host, port), Download)
    try:
        service.socket = ctx.wrap_socket(service.socket, server_side=True, do_handshake_on_connect=False)
    except BaseException:
        service.server_close()
        raise
    return service


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--directory", type=Path, required=True)
    p.add_argument("--world", default="expedition")
    p.add_argument("--host", required=True)
    p.add_argument("--port", type=int, default=37623)
    a = p.parse_args()
    if not (a.directory / "host.pem").exists():
        init_certificate(a.directory, a.host)
    keys = {}
    for ini in a.directory.glob("*.ini"):
        cfg = configparser.ConfigParser()
        cfg.read(ini)
        keys[cfg["world"]["player"]] = bytes.fromhex(cfg["world"]["key"])
    with make_checkpoint_server(a.host, a.port, a.directory, lambda: a.world, keys.get, a.directory) as server:
        print(f"Serving private world checkpoint on HTTPS {server.server_port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
