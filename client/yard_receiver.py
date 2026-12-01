"""Validate a yard command for handoff to a future simulation-thread consumer."""
from contextlib import closing
from dataclasses import dataclass
import hmac
import http.client
import json
import math
import re
import secrets
import ssl
import threading
import time

from client.join_world import checkpoint_credentials


LEVEL = "level_sr_center_yard"
ENTITY = "yard_replica"
BUILD = 26218478
MAX_BODY = 4096


@dataclass(frozen=True)
class YardBinding:
    nonce: str
    level: str
    entity: str
    build: int
    position_mm: tuple[int, int, int]


@dataclass(frozen=True)
class ValidatedMove:
    request_id: str
    binding: str
    origin_mm: tuple[int, int, int]
    target_mm: tuple[int, int, int]
    expires_ms: int


def coordinates(point):
    if (not isinstance(point, (list, tuple)) or len(point) != 3
            or any(type(v) is not int or abs(v) > 100000 for v in point)):
        raise ValueError("Expected three bounded integer millimetre coordinates")
    return tuple(point)


class YardReceiver:
    """One instance per verified live replica lifetime, including a fresh nonce."""

    def __init__(self, kit, world, port=37623):
        self.host, self.player, self.bearer = checkpoint_credentials(kit)
        self.world = world
        self.port = port
        self.nonce = secrets.token_hex(16)
        pem = (kit / "host.pem").read_text(encoding="ascii")
        self.certificate = ssl.PEM_cert_to_DER_cert(pem)
        self.tls = ssl.create_default_context(cadata=pem)
        self.seen = {}
        self.lock = threading.Lock()

    def poll(self, sample_binding):
        """sample_binding returns a fresh YardBinding or raises if identification failed."""
        with self.lock:
            self.check_binding(sample_binding())
            headers = {"Authorization": "Bearer " + self.bearer, "X-Player": self.player,
                       "X-Yard-Binding": self.nonce, "X-Level": LEVEL, "X-Entity": ENTITY,
                       "X-Steam-Build": str(BUILD)}
            with closing(http.client.HTTPSConnection(str(self.host), self.port,
                                                     timeout=3, context=self.tls)) as conn:
                conn.connect()
                if not hmac.compare_digest(conn.sock.getpeercert(binary_form=True), self.certificate):
                    raise ValueError("Checkpoint server certificate differs from the kit")
                conn.request("GET", "/yard-move", headers=headers)
                response = conn.getresponse()
                if response.status != 200:
                    raise ValueError(f"Yard server returned HTTP {response.status}")
                body = response.read(MAX_BODY + 1)
            live = sample_binding()
            return self._validate(body, live, time.time_ns() // 1_000_000)

    def check_binding(self, live):
        if ((live.nonce, live.level, live.entity, live.build) != (self.nonce, LEVEL, ENTITY, BUILD)
                or type(live.build) is not int):
            raise ValueError("Live replica binding changed or is unsupported")
        coordinates(live.position_mm)

    def _validate(self, body, live, now_ms):
        self.check_binding(live)
        if len(body) > MAX_BODY:
            raise ValueError("Oversized yard command")
        reply = json.loads(body)
        if not isinstance(reply, dict) or set(reply) != {"world", "command"} or reply["world"] != self.world:
            raise ValueError("Unexpected yard world or response")
        cmd = reply["command"]
        if cmd is None:
            return "no_pending_command", None
        fields = {"id", "player", "binding", "level", "entity", "build", "origin_mm",
                  "target_mm", "issued_ms", "expires_ms"}
        if not isinstance(cmd, dict) or set(cmd) != fields:
            raise ValueError("Unexpected yard command fields")
        if (cmd["player"] != self.player or cmd["binding"] != self.nonce or cmd["level"] != LEVEL
                or cmd["entity"] != ENTITY or type(cmd["build"]) is not int or cmd["build"] != BUILD
                or not isinstance(cmd["id"], str) or not re.fullmatch("[0-9a-f]{32}", cmd["id"])):
            raise ValueError("Unexpected yard recipient, entity, build or identifier")
        issued, expires = cmd["issued_ms"], cmd["expires_ms"]
        if (type(issued) is not int or type(expires) is not int or not issued <= now_ms < expires
                or expires - issued > 15000):
            raise ValueError("Yard command outside its validity window")
        origin, target = coordinates(cmd["origin_mm"]), coordinates(cmd["target_mm"])
        if (target != (origin[0] + 1000, origin[1], origin[2])
                or min(math.dist(origin, (x, 20709, 1000)) for x in (-3657, -2657)) > 100):
            raise ValueError("Unexpected yard displacement or origin")
        move = ValidatedMove(cmd["id"], self.nonce, origin, target, expires)
        if move.request_id in self.seen:
            if self.seen[move.request_id] != (move, issued):
                raise ValueError("Yard command ID reused with different parameters")
            return "already_validated", None
        if math.dist(origin, live.position_mm) > 100:
            raise ValueError("Live replica has left the command origin")
        self.seen[move.request_id] = (move, issued)
        return "validated_awaiting_simulation_dispatch", move
