"""Private HTTPS administration for the headless host."""
import base64
import binascii
import hmac
import json
import logging
import os
import re
import secrets
import shutil
import sqlite3
import ssl
import stat
import tempfile
import threading
import time
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from world_store import dispatch


WEB = Path(__file__).resolve().parents[1] / "web"
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/admin.css": ("admin.css", "text/css; charset=utf-8"),
    "/admin.js": ("admin.js", "text/javascript; charset=utf-8"),
}
PLAYER = re.compile(r"[a-z0-9_-]{1,32}")
LEVEL = re.compile(r"level_[a-z0-9_]{1,64}")
ROUTES = {
    "/api/codes/issue": ("issue_code", {"world", "access", "player", "ttl_seconds"}),
    "/api/codes/revoke": ("revoke_code", {"code_id"}),
    "/api/campaign/approve-seed": ("approve_campaign_seed", {"world", "player", "source_sha256"}),
    "/api/campaign/reward-policy": ("configure_campaign_rewards", {"world", "policy", "expected_revision"}),
    "/api/worlds/create": ("create_world", {"world", "map", "hour"}),
    "/api/worlds/select": ("select_world", {"world"}),
    "/api/players/enroll": ("enroll", {"player"}),
    "/api/players/revoke": ("revoke", {"player"}),
    "/api/players/disconnect": ("disconnect", {"player"}),
    "/api/settings": ("settings", {"world", "map", "hour"}),
    "/api/backups": ("backup", set()),
}
EVENT_TYPES = {"server_ready", "server_stopped", "session_authenticated", "session_left", "session_expired",
               "authentication_or_packet_rejected", *(action for action, _ in ROUTES.values())}


def public_events(snapshot, include_membership=False):
    result = []
    for event in snapshot.get("recent_events", [])[:100]:
        if event.get("event") not in EVENT_TYPES or type(event.get("timestamp")) not in (int,float):
            continue
        item = {"timestamp":event["timestamp"], "event":event["event"]}
        if (include_membership and item["event"] in ("session_authenticated","session_left")
                and re.fullmatch(r"[a-z0-9_-]{1,32}",event.get("world") or "")
                and re.fullmatch(r"[a-f0-9]{32}",event.get("player_id") or "")):
            item.update(world=event["world"],player_id=event["player_id"])
        result.append(item)
    return result


def backup_database(database, directory):
    """SQLite's online backup API captures committed content including the WAL."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    filename = f"world-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}-{secrets.token_hex(6)}.sqlite"
    fd, temporary = tempfile.mkstemp(dir=directory, prefix=".backup-")
    os.close(fd)
    try:
        with closing(sqlite3.connect(Path(database).resolve().as_uri() + "?mode=ro", uri=True)) as source:
            with closing(sqlite3.connect(temporary)) as destination:
                source.backup(destination)
                if destination.execute("PRAGMA quick_check").fetchone() != ("ok",):
                    raise RuntimeError("Backup integrity check failed")
        os.replace(temporary, directory / filename)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return {"backup": filename}


def authorized(header, token):
    scheme, _, value = (header or "").partition(" ")
    if scheme.lower() == "basic":
        try:
            raw = base64.b64decode(value, validate=True)
        except (ValueError, binascii.Error):
            return False
        username, split, password = raw.partition(b":")
        return username == b"admin" and bool(split) and hmac.compare_digest(token, password)
    return scheme.lower() == "bearer" and hmac.compare_digest(token, value.encode("utf-8"))


def validate_action(path, data):
    op, keys = ROUTES[path]
    if not isinstance(data, dict) or set(data) != keys:
        raise ValueError("Unexpected request fields")
    for key in ("world", "player"):
        if op == "issue_code" and key == "player" and data.get(key) is None:
            continue
        if key in data and not (isinstance(data[key], str) and PLAYER.fullmatch(data[key])):
            raise ValueError(f"Invalid {key} identifier")
    if "map" in data and not (isinstance(data["map"], str) and LEVEL.fullmatch(data["map"])):
        raise ValueError("Invalid map identifier")
    if "hour" in data and (type(data["hour"]) is not int or not 0 <= data["hour"] <= 23):
        raise ValueError("Hour must be an integer from 0 through 23")
    return op


def worlds(db):
    return [{"world": name, "revision": rev, "map": state.get("active_map"), "hour": state.get("clock_hour"),
             "maps": sorted(state["maps"])}
            for name, rev, raw in db.execute("SELECT id,revision,state FROM worlds ORDER BY id")
            for state in (json.loads(raw),)]


def edit_world(db, op, body):
    name, level, hour = body["world"], body["map"], body["hour"]
    if op == "create_world":
        revision = 0
        state = {"entities": {}, "maps": {}, "players": {}, "missions": {}}
    else:
        record = dispatch(db, {"world": name, "op": "get"})
        if "error" in record:
            raise KeyError(name)
        revision, state = record["revision"], record["state"]
    state["active_map"] = level
    state["maps"].setdefault(level, {"region": level.rsplit("_", 1)[0], "discovery": {}})
    state["clock_hour"] = hour
    result = dispatch(db, {"world": name, "op": "commit", "expected_revision": revision, "state": state})
    if "error" in result:
        raise FileExistsError("World revision conflict")
    return result


def make_server(bind, port, world, db_path, token_file, metrics, *, cert_file, key_file,
                backup_dir=None, disconnect=None, settings=None):
    token = Path(token_file).read_bytes().strip()
    if len(token) < 24 or len(token) > 512:
        raise ValueError("Admin token must contain 24 to 512 bytes")
    backup_dir = Path(backup_dir) if backup_dir else Path(db_path).parent / "backups"
    backup_lock = threading.Lock()
    settings = settings or {}
    archive_path = Path(cert_file).resolve().parent / "client" / "SnowRunnerClient.zip"

    def open_archive():
        if archive_path.resolve() != archive_path:
            raise FileNotFoundError("Client archive is unavailable")
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        if os.open in os.supports_dir_fd:
            directory = os.open(archive_path.parent, os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                fd = os.open(archive_path.name, flags, dir_fd=directory)
            finally:
                os.close(directory)
        else:
            fd = os.open(archive_path, flags)
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            os.close(fd)
            raise FileNotFoundError("Client archive is unavailable")
        return os.fdopen(fd, "rb")

    class Handler(BaseHTTPRequestHandler):
        server_version = "SnowRunnerAdmin"
        sys_version = ""

        def log_message(self, *unused):
            # Access lines may contain arbitrary query strings and client identifiers.
            pass

        def send_body(self, status, body, kind="application/json", *, challenge=False):
            if kind == "application/json":
                body = json.dumps(body, allow_nan=False, separators=(",", ":")).encode()
            self.send_response(status)
            if challenge:
                self.send_header("WWW-Authenticate", 'Basic realm="SnowRunner administration", charset="UTF-8"')
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            self.end_headers()
            self.wfile.write(body)

        def authenticate(self):
            if authorized(self.headers.get("Authorization"), token):
                return True
            self.send_body(401, {"error": "Authentication required"}, challenge=True)
            return False

        def do_GET(self):
            if self.path == "/healthz":
                self.send_body(200, {"status": "ok"})
                return
            if not self.authenticate():
                return
            if self.path in ASSETS:
                filename, kind = ASSETS[self.path]
                self.send_body(200, (WEB / filename).read_bytes(), kind)
            elif self.path == "/api/host.pem":
                self.send_body(200, Path(cert_file).read_bytes(), "application/x-pem-file")
            elif self.path == "/api/events.json":
                self.send_body(200, {"events": public_events(metrics())})
            elif self.path == "/api/client.zip":
                try:
                    archive = open_archive()
                except (OSError, RuntimeError):
                    self.send_body(404, {"error": "Client archive unavailable"})
                    return
                with archive:
                    self.send_response(200)
                    self.send_header("Content-Type", "application/zip")
                    self.send_header("Content-Disposition", 'attachment; filename="SnowRunnerClient.zip"')
                    self.send_header("Content-Length", str(os.fstat(archive.fileno()).st_size))
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.end_headers()
                    shutil.copyfileobj(archive, self.wfile, length=128 * 1024)
            elif self.path == "/api/status":
                try:
                    snapshot = dict(metrics())
                    try:
                        with open_archive():
                            snapshot["client_archive_available"] = True
                    except (OSError, RuntimeError):
                        snapshot["client_archive_available"] = False
                    # Keep the admin history limited to event names, times and validated membership fields.
                    snapshot["recent_events"] = public_events(snapshot, include_membership=True)
                    with closing(sqlite3.connect(db_path, timeout=5)) as db:
                        snapshot["worlds"] = worlds(db)
                    snapshot["world"] = world() if callable(world) else world
                    snapshot["enrolled_players"] = settings["list_players"]() if "list_players" in settings else []
                    self.send_body(200, snapshot)
                except (RuntimeError, OSError, sqlite3.Error):
                    self.send_body(503, {"error": "Status unavailable"})
            else:
                self.send_body(404, {"error": "Unknown endpoint"})

        def do_POST(self):
            if not self.authenticate():
                return
            if self.path not in ROUTES:
                self.send_body(404, {"error": "Unknown endpoint"})
                return
            origin = self.headers.get("Origin")
            if origin and origin != "https://" + self.headers.get("Host", ""):
                self.send_body(403, {"error": "Origin mismatch"})
                return
            if self.headers.get_content_type() != "application/json":
                self.send_body(415, {"error": "Expected application/json"})
                return
            try:
                size = int(self.headers.get("Content-Length", "-1"))
                if not 0 <= size <= 4096 or self.headers.get("Transfer-Encoding"):
                    raise ValueError("Invalid body length")
                body = json.loads(self.rfile.read(size))
                op = validate_action(self.path, body)
                if op == "backup":
                    if not backup_lock.acquire(blocking=False):
                        self.send_body(409, {"error": "Backup in progress"})
                        return
                    try:
                        result = backup_database(db_path, backup_dir)
                    finally:
                        backup_lock.release()
                elif op in ("issue_code", "revoke_code", "approve_campaign_seed", "configure_campaign_rewards"):
                    result = settings[op](**body)
                elif op in ("create_world", "settings"):
                    with closing(sqlite3.connect(db_path, timeout=5)) as db:
                        result = edit_world(db, op, body)
                elif op == "select_world":
                    settings["select_world"](body["world"])
                    result = {"world": body["world"]}
                elif op == "enroll":
                    result = settings["enroll_player"](body["player"])
                elif op == "revoke":
                    settings["revoke_player"](body["player"])
                    result = {"player": body["player"]}
                else:
                    disconnect(body["player"])
                    result = {"player": body["player"]}
                if "record_event" in settings:
                    settings["record_event"](op)
            except (ValueError, KeyError, UnicodeError, RecursionError):
                # Do not echo credentials or an untrusted request body in an error.
                self.send_body(400, {"error": "Invalid request or unavailable resource"})
                return
            except (FileExistsError, sqlite3.IntegrityError):
                self.send_body(409, {"error": "Resource already exists"})
                return
            except (OSError, RuntimeError, sqlite3.Error):
                logging.getLogger(__name__).error("Administrative operation failed")
                self.send_body(503, {"error": "Administrative operation unavailable"})
                return
            self.send_body(200, result or {"ok": True})

    class Server(ThreadingHTTPServer):
        daemon_threads = False

        def get_request(self):
            sock, peer = super().get_request()
            sock.settimeout(10)
            return sock, peer

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(cert_file, key_file)
    instance = Server((bind, port), Handler)
    instance.socket = context.wrap_socket(instance.socket, server_side=True, do_handshake_on_connect=False)
    return instance
