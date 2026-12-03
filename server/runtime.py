"""Unified authenticated UDP, checkpoint and administrative HTTPS services."""
import configparser
from contextlib import ExitStack, closing
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import signal
import socket
import sqlite3
import threading
import time

import admin
import canonical_campaign
import checkpoint
from lan_world import WorldEndpoint, change
from world_store import dispatch, migrate
from world_api import WorldAPI
from world_snapshot import WorldSnapshots, player_id


LEASE_SECONDS = 15
VERSION = "0.1.0"


def ident(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9_-]{1,32}", value):
        raise ValueError("Invalid identifier")
    return value


def new_secret(path, contents):
    # Publish a complete file without replacing a credential from another startup.
    temporary = path.with_name("." + secrets.token_hex(16) + ".tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(contents.encode("ascii"))
            out.flush()
            os.fsync(out.fileno())
        os.link(temporary, path)
    finally:
        temporary.unlink()


@dataclass
class Config:
    data: Path
    config: Path
    world: str
    public_host: str
    udp: int
    https: int
    admin_port: int
    token: Path
    revision: str

    @classmethod
    def from_env(cls):
        env = os.environ
        config = Path(env.get("SR_CONFIG_DIR", "/srv/config"))
        host = env.get("SR_PUBLIC_HOST", "localhost")
        if len(host) > 253 or not all(re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", part)
                                       for part in host.split(".")):
            raise ValueError("SR_PUBLIC_HOST must be an IPv4 address or DNS hostname")
        ports = [int(env.get("SR_" + name + "_PORT", default))
                 for name, default in (("UDP", 37622), ("HTTPS", 37623), ("ADMIN", 8080))]
        if not all(1 <= p <= 65535 for p in ports) or ports[1] == ports[2]:
            raise ValueError("Invalid service port configuration")
        return cls(Path(env.get("SR_DATA_DIR", "/srv/data")), config, ident(env.get("SR_WORLD", "expedition")),
                   host, *ports, Path(env.get("SR_ADMIN_TOKEN_FILE", config / "admin.token")),
                   env.get("SR_GIT_REVISION", "unknown"))


class Runtime:
    def __init__(self, cfg):
        self.cfg = cfg
        self.lock = threading.RLock()
        self.started = time.monotonic()
        self.sessions = {}
        self.blocked = {}
        self.keys = {}
        self.files = {}
        self.errors = 0
        self.udp_received = 0
        self.udp_authenticated = 0
        self.last_error_log = None
        cfg.data.mkdir(parents=True, exist_ok=True)
        cfg.config.mkdir(parents=True, exist_ok=True)
        if not cfg.token.exists():
            try:
                new_secret(cfg.token, secrets.token_urlsafe(32) + "\n")
            except FileExistsError:
                pass
        if len(cfg.token.read_bytes().strip()) < 32:
            raise ValueError("Admin token must contain at least 32 characters")
        cert = cfg.config / "host.pem"
        key = cfg.config / "tls.key"
        if key.exists() != cert.exists():
            raise ValueError("Incomplete TLS identity; restore the certificate and key together")
        if not key.exists():
            checkpoint.init_certificate(cfg.config, cfg.public_host)
        for path in cfg.config.glob("*.ini"):
            parser = configparser.ConfigParser(interpolation=None)
            parser.read(path, encoding="ascii")
            player = ident(parser["world"]["player"])
            encoded = parser["world"]["key"]
            if player in self.keys or not re.fullmatch(r"[0-9A-Fa-f]{64}", encoded):
                raise ValueError("Invalid or duplicate player credential")
            self.keys[player] = bytes.fromhex(encoded)
            self.files[player] = path
        self.db_path = cfg.data / "world.sqlite"
        self.db = sqlite3.connect(self.db_path, check_same_thread=False, timeout=10)
        self.db.execute("PRAGMA journal_mode=WAL")
        migrate(self.db)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self.db.execute("CREATE TABLE IF NOT EXISTS runtime_settings (name TEXT PRIMARY KEY, value TEXT NOT NULL)")
            self.db.execute("CREATE TABLE IF NOT EXISTS runtime_events (id INTEGER PRIMARY KEY, stamp REAL, event TEXT)")
            columns = {row[1] for row in self.db.execute("PRAGMA table_info(runtime_events)")}
            for column in ("world", "player_id"):
                if column not in columns:
                    self.db.execute(f"ALTER TABLE runtime_events ADD COLUMN {column} TEXT")
            self.db.execute("""CREATE TABLE IF NOT EXISTS vehicle_telemetry
                (world TEXT, player TEXT, level TEXT, x INTEGER, y INTEGER, z INTEGER, heading INTEGER,
                stamp REAL, PRIMARY KEY(world,player))""")
            # Older records used the display name. Bind those names once, to the
            # enrollment present at migration. New credentials get a distinct namespace.
            if self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='legacy_record_owners'").fetchone() is None:
                self.db.execute("CREATE TABLE legacy_record_owners (player TEXT PRIMARY KEY, enrollment TEXT NOT NULL)")
                self.db.executemany("INSERT INTO legacy_record_owners VALUES (?,?)",
                                    [(name, self.enrollment(name)) for name in self.keys])
            self.db.execute("""CREATE TABLE IF NOT EXISTS session_diagnostics
                (world TEXT, player TEXT, enrollment TEXT NOT NULL, summary TEXT NOT NULL,
                 PRIMARY KEY(world,player))""")
            self.db.execute("""CREATE TABLE IF NOT EXISTS checkpoint_activity
                (world TEXT, player TEXT, enrollment TEXT NOT NULL, response_count INTEGER NOT NULL,
                 last_response_at REAL NOT NULL, method TEXT NOT NULL, endpoint TEXT NOT NULL,
                 PRIMARY KEY(world,player))""")
            self.db.execute("INSERT OR IGNORE INTO runtime_settings VALUES ('selected_world',?)", (cfg.world,))
        self.world = self.db.execute("SELECT value FROM runtime_settings WHERE name='selected_world'").fetchone()[0]
        self.legacy_owners = dict(self.db.execute("SELECT player,enrollment FROM legacy_record_owners"))
        if "error" in self.read_world():
            result = change(self.db, self.world, "level_us_01_01", 12)
            if "error" in result:
                raise RuntimeError("Failed to initialize selected world")
        self.wire_keys = self.keys.copy()
        self.endpoints = {}
        self.world_api = WorldAPI(self)
        self.snapshots = WorldSnapshots()

    def endpoint_for(self, world, managed):
        pool = (world, managed)
        if pool not in self.endpoints:
            self.endpoints[pool] = WorldEndpoint(self.db, world, self.wire_keys, report=False)
        return self.endpoints[pool]

    def read_world(self):
        return dispatch(self.db, {"op": "get", "world": self.world})

    def event(self, name, membership=None):
        with self.lock, self.db:
            stamp = time.time()
            self.db.execute("INSERT INTO runtime_events(stamp,event,world,player_id) VALUES (?,?,?,?)",
                            (stamp,name,membership["world"] if membership else None,
                             membership["player_id"] if membership else None))
            self.db.execute("DELETE FROM runtime_events WHERE id <= (SELECT MAX(id)-200 FROM runtime_events)")
            print(json.dumps({"timestamp": stamp, "event": name}), flush=True)

    def credential(self, player):
        with self.lock:
            if self.blocked.get(player, 0) > time.time():
                return None
            return self.keys.get(player)

    def list_players(self):
        with self.lock:
            return sorted(self.keys)

    def enroll(self, player):
        ident(player)
        with self.lock:
            if player in self.keys:
                raise FileExistsError("Player already enrolled")
            key = secrets.token_hex(32)
            path = self.cfg.config / (player + ".ini")
            new_secret(path, f"[world]\nplayer={player}\nkey={key}\n")
            self.keys[player] = bytes.fromhex(key)
            self.wire_keys[player] = self.keys[player]
            self.files[player] = path
            return dict(player=player, key=key, host=self.cfg.public_host, port=self.cfg.udp,
                        https_port=self.cfg.https, world=self.world)

    def forget_session(self, player):
        self.snapshots.forget(player)
        session = self.sessions.pop(player, None)
        if session:
            endpoint = self.endpoint_for(session["world"], session["managed"])
            endpoint.live_poses.pop(player.encode(), None)
            endpoint.last_report.pop(player, None)
            if session["managed"]:
                self.event("session_left",session)

    def revoke(self, player):
        with self.lock:
            if player not in self.files:
                raise ValueError("Unknown player")
            self.files[player].unlink()
            del self.files[player], self.keys[player]
            self.world_api.close(player)

    def disconnect(self, player):
        with self.lock:
            if player not in self.keys:
                raise ValueError("Unknown player")
            self.blocked[player] = time.time() + LEASE_SECONDS
            self.world_api.close(player)

    def select(self, name):
        ident(name)
        with self.lock:
            if "error" in dispatch(self.db, {"op": "get", "world": name}):
                raise ValueError("Unknown world")
            if self.world == name:
                return
            with self.db:
                self.db.execute("UPDATE runtime_settings SET value=? WHERE name='selected_world'", (name,))
            for player in list(self.sessions):
                if player not in self.world_api.selected:
                    self.forget_session(player)
            self.world = name

    def expire(self, now):
        for player, binding in list(self.world_api.selected.items()):
            if "startup_expires_at" in binding and binding["startup_expires_at"] <= now:
                self.world_api.close(player)
                self.event("session_expired")
        for player in list(self.sessions):
            if now - self.sessions[player]["last_heartbeat"] >= LEASE_SECONDS:
                self.forget_session(player)
                binding = self.world_api.selected.get(player, {})
                if binding.get("protocol_version") == 2:
                    binding.pop("vehicle", None)
                    binding.pop("vehicle_level", None)
                    binding.pop("reported_model", None)
                self.event("session_expired")
        self.blocked = {p: until for p, until in self.blocked.items() if until > now}

    def rejected(self):
        with self.lock:
            self.errors += 1
            now = time.monotonic()
            if self.last_error_log is None or now - self.last_error_log >= 30:
                self.event("authentication_or_packet_rejected")
                self.last_error_log = now

    def packet(self, data, now):
        with self.lock:
            self.udp_received += 1
            self.expire(now)
            fields = data.split()
            player = fields[1].decode("ascii", "replace") if len(fields) > 1 else ""
            heartbeat = data.startswith((b"SRW1 ", b"SRW2 "))
            if (player in self.blocked or (not heartbeat and
                    (player not in self.sessions or len(fields) < 5 or
                     fields[4] != self.sessions[player]["level"].encode("ascii")))):
                self.rejected()
                return
            binding = self.world_api.selected.get(player,{})
            world = binding.get("world",self.world)
            endpoint = self.endpoint_for(world, bool(binding))
            reply = endpoint.handle(data, now, binding)
            if reply is None:
                self.rejected()
                return
            self.udp_authenticated += 1
            level = fields[4].decode("ascii")
            if player not in self.sessions:
                self.sessions[player] = dict(player=player, player_id=player_id(player,self.keys[player]),
                    world=world, managed=bool(binding), vehicle_id=binding.get("vehicle"),
                    authenticated=True, connected_at=now,
                    last_heartbeat=now, level=level, client_version=None, vehicle_model=None,
                    steam_build=None, position_mm=None, heading_centideg=None, last_telemetry=None,
                    accepted_packets=0, packet_counts={}, last_packet_at=None, last_protocol=None)
                self.event("session_authenticated", self.sessions[player] if binding else None)
            session = self.sessions[player]
            protocol = fields[0].decode("ascii")
            session["accepted_packets"] += 1
            counts = session["packet_counts"]
            counts[protocol] = counts.get(protocol, 0) + 1
            session.update(last_protocol=protocol, last_packet_at=now)
            if heartbeat:
                session["last_heartbeat"] = now
                if "startup_expires_at" in binding:
                    binding["startup_expires_at"] = now + LEASE_SECONDS
                if (binding.get("protocol_version") == 2 and "vehicle" in binding
                        and binding["vehicle_level"] != level):
                    binding.pop("vehicle")
                    binding.pop("vehicle_level")
                    binding.pop("reported_model", None)
                    session["vehicle_id"] = None
                    self.snapshots.forget(player)
                if level != session["level"]:
                    session.update(level=level, position_mm=None, heading_centideg=None,
                                   vehicle_model=None, last_telemetry=None)
                    endpoint.live_poses.pop(player.encode(), None)
                    self.snapshots.forget(player)
            elif fields[0] == b"SRM1":
                model = fields[6].decode()
                session.update(client_version=fields[5].decode(), vehicle_model=None if model == "unknown" else model,
                               steam_build=fields[7].decode() if len(fields) == 9 else None)
                if binding.get("vehicle_level") == level:
                    binding["reported_model"] = session["vehicle_model"]
            elif fields[5] == b"put" and fields[0] in (b"SRP1",b"SRP2"):
                x, y, z, heading = map(int, fields[6:10])
                session.update(position_mm=[x, y, z], heading_centideg=heading, last_telemetry=now)
                if fields[0] == b"SRP2":
                    basis = list(map(int, fields[11:20]))
                    self.snapshots.record(player, world, level, binding["vehicle"], int(fields[2]),
                                          (x, y, z), heading, basis)
                else:
                    self.snapshots.forget(player)
            with self.db:
                if fields[0] in (b"SRP1",b"SRP2") and fields[5] == b"put":
                    self.db.execute("INSERT OR REPLACE INTO vehicle_telemetry VALUES (?,?,?,?,?,?,?,?)",
                                    (world, self.private_owner(player,self.keys[player]), level, x, y, z, heading, now))
                    if fields[0] == b"SRP2":
                        stamp = int(now * 1000)
                        self.world_api.record_pose(world, player, binding, session,
                            dict(position_mm=[x, y, z], basis_millionths=basis,
                                 received_at_ms=stamp, sample_time_ms=int(fields[2])), stamp)
                self.db.execute("INSERT OR REPLACE INTO session_diagnostics VALUES (?,?,?,?)",
                                (world, player, self.enrollment(player), json.dumps(session)))
            return reply

    def enrollment(self, player):
        key = self.keys.get(player)
        return hashlib.sha256(key).hexdigest() if key is not None else None

    def private_owner(self, player, key):
        with self.lock:
            if key is None or self.keys.get(player) != key:
                raise PermissionError("Enrollment changed")
            owner = self.enrollment(player)
            return player if self.legacy_owners.get(player) == owner else owner

    def checkpoint_sent(self, world, player, key, method, endpoint):
        with self.lock, self.db:
            if self.keys.get(player) != key:
                return
            self.db.execute("""INSERT INTO checkpoint_activity VALUES (?,?,?,1,?,?,?)
                ON CONFLICT(world,player) DO UPDATE SET
                response_count=CASE WHEN enrollment=excluded.enrollment THEN response_count+1 ELSE 1 END,
                enrollment=excluded.enrollment,last_response_at=excluded.last_response_at,
                method=excluded.method,endpoint=excluded.endpoint""",
                (world, player, self.enrollment(player), time.time(), method, endpoint))

    def last_pose(self, world, player):
        with self.lock:
            if player not in self.keys:
                return None
            return self.stored_pose(world, self.private_owner(player,self.keys[player]))

    def stored_pose(self, world, owner):
        with self.lock:
            row = self.db.execute("SELECT level,x,y,z,heading,stamp FROM vehicle_telemetry WHERE world=? AND player=?",
                                  (world, owner)).fetchone()
            if row:
                return dict(level=row[0], position_mm=list(row[1:4]), heading_centideg=row[4], recorded_at=row[5])

    def metrics(self):
        with self.lock:
            now = time.time()
            self.expire(now)
            record = self.read_world()
            recent = self.db.execute("SELECT stamp,event,world,player_id FROM runtime_events ORDER BY id DESC LIMIT 100").fetchall()
            previous = []
            for player, owner, summary in self.db.execute(
                    "SELECT player,enrollment,summary FROM session_diagnostics WHERE world=?", (self.world,)):
                if self.sessions.get(player,{}).get("world") != self.world and self.enrollment(player) == owner:
                    previous.append(json.loads(summary))
            activity = [dict(player=p, response_count=count, last_response_at=stamp, method=verb, endpoint=path)
                        for p, owner, count, stamp, verb, path in self.db.execute(
                            "SELECT player,enrollment,response_count,last_response_at,method,endpoint "
                            "FROM checkpoint_activity WHERE world=?", (self.world,)) if self.enrollment(p) == owner]
            return dict(status="running", version=VERSION, git_revision=self.cfg.revision, world=self.world,
                        world_revision=record["revision"], active_map=record["state"]["active_map"],
                        uptime_seconds=int(time.monotonic()-self.started), connection_errors=self.errors,
                        udp_received=self.udp_received, udp_authenticated=self.udp_authenticated,
                        recent_events=[dict(timestamp=t,event=e,**({"world":w,"player_id":p} if w else {}))
                                       for t,e,w,p in recent],
                        previous_sessions=previous, checkpoint_activity=activity,
                        connected_players=[dict(s, packet_counts=dict(s["packet_counts"]),
                            duration_seconds=int(now-s["connected_at"])) for s in self.sessions.values()])


def serve(runtime, stop, bind="0.0.0.0"):
    cfg = runtime.cfg
    with ExitStack() as stack:
        current = lambda: runtime.world
        sock = stack.enter_context(closing(socket.socket(socket.AF_INET, socket.SOCK_DGRAM)))
        sock.bind((bind, cfg.udp))
        sock.settimeout(0.5)
        http = stack.enter_context(checkpoint.make_checkpoint_server(bind, cfg.https, cfg.data, current,
            runtime.credential, cfg.config, last_pose=runtime.stored_pose, auth_error=runtime.rejected,
            response_sent=runtime.checkpoint_sent, world_api=runtime.world_api, private_owner=runtime.private_owner))
        ui = stack.enter_context(admin.make_server(bind, cfg.admin_port, current, runtime.db_path, cfg.token,
            runtime.metrics, cert_file=cfg.config / "host.pem", key_file=cfg.config / "tls.key",
            backup_dir=cfg.data / "backups", disconnect=runtime.disconnect, settings={
                "select_world": runtime.select, "enroll_player": runtime.enroll, "revoke_player": runtime.revoke,
                "issue_code": runtime.world_api.codes.issue, "revoke_code": runtime.world_api.codes.revoke,
                "approve_campaign_seed": lambda **body: canonical_campaign.approve_seed(runtime, **body),
                "configure_campaign_rewards": lambda **body: canonical_campaign.configure_rewards(runtime, **body),
                "list_players": runtime.list_players, "record_event": runtime.event, "public_host": cfg.public_host,
                "udp_port": cfg.udp, "https_port": cfg.https}))
        for service in (http, ui):
            thread = threading.Thread(target=service.serve_forever, daemon=True)
            thread.start()
            stack.callback(thread.join)
            stack.callback(service.shutdown)
        runtime.event("server_ready")
        while not stop.is_set():
            try:
                packet, address = sock.recvfrom(2048)
            except socket.timeout:
                with runtime.lock:
                    runtime.expire(time.time())
                continue
            reply = runtime.packet(packet, time.time())
            if reply:
                sock.sendto(reply, address)


def main():
    if os.name == "posix":
        os.umask(0o077)
    cfg = Config.from_env()
    runtime = Runtime(cfg)
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    try:
        serve(runtime, stop)
    finally:
        runtime.event("server_stopped")
        runtime.db.close()


if __name__ == "__main__":
    main()
