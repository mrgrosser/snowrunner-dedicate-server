"""Check the deployed host from a client machine using a temporary synthetic player."""
import argparse
import hashlib
import hmac
import http.client
import json
import secrets
import socket
import ssl
import time
from contextlib import closing
from email.utils import parsedate_to_datetime
from pathlib import Path


def require(ok, problem):
    if not ok:
        raise RuntimeError(problem)


def request(context, host, port, path, headers, data=None, expected=200, sample_clock=False):
    with closing(http.client.HTTPSConnection(host, port, context=context, timeout=5)) as client:
        start = time.time()
        client.request("GET" if data is None else "POST", path, headers=headers,
                       body=None if data is None else json.dumps(data))
        response = client.getresponse()
        require(response.status == expected, f"{path} returned HTTP {response.status}; expected {expected}")
        end = time.time()
        raw = response.read(1_048_577)
        require(len(raw) <= 1_048_576, f"Oversized response at {path}")
        payload = json.loads(raw) if expected == 200 else None
        if sample_clock:
            require(0 <= end - start < 1.5, "HTTPS round trip too slow to estimate the server clock")
            # HTTP Date is truncated to whole seconds; use the centre of its one-second interval.
            offset = parsedate_to_datetime(response.getheader("Date")).timestamp() + 0.5 - (start + end) / 2
            require(abs(offset) <= 30, "Server and client clocks differ by more than 30 seconds")
            return payload, offset
        return payload


def packet(key, protocol, player, level, args, clock_offset):
    nonce = secrets.token_hex(16)
    stamp = int((time.time() + clock_offset) * (1 if protocol == "SRW1" else 1000))
    body = f"{protocol} {player} {stamp} {nonce} {level} {args}".encode("ascii")
    mac = hmac.digest(key, body, hashlib.sha256).hex().encode("ascii")
    return body + b" " + mac, nonce.encode("ascii")


def exchange(sock, key, protocol, player, level, args, clock_offset):
    for _ in range(3):
        msg, nonce = packet(key, protocol, player, level, args, clock_offset)
        sock.send(msg)
        try:
            response = sock.recv(1024)
        except TimeoutError:
            continue
        body, _, signature = response.rpartition(b" ")
        expected = hmac.digest(key, body, hashlib.sha256).hex().encode("ascii")
        require(hmac.compare_digest(signature, expected), "UDP reply failed authentication")
        parts = body.split()
        if len(parts) >= 3 and parts[:2] == [protocol.encode(), nonce]:
            return parts[2:]
    raise RuntimeError(f"No matching authenticated {protocol} response after three attempts")


def run(host, admin_port, token_path, cert_path, admin_host=None):
    context = ssl.create_default_context(cafile=str(cert_path))
    admin = {"Authorization": "Bearer " + token_path.read_text(encoding="ascii").strip(),
             "Content-Type": "application/json"}
    def manage(path, data=None):
        return request(context, admin_host or host, admin_port, path, admin, data)
    before, offset = request(context, admin_host or host, admin_port, "/api/status", admin, sample_clock=True)
    world = before["world"]
    level = "level_smoke"
    player = "probe_" + secrets.token_hex(9)
    require(player not in before["enrolled_players"], "Temporary identity already exists")
    receipt = manage("/api/players/enroll", {"player": player})
    try:
        require(receipt["player"] == player and receipt["world"] == world, "Unexpected enrollment receipt")
        key = bytes.fromhex(receipt["key"])
        require(len(key) == 32, "Invalid enrollment key")
        udp_port, checkpoint_port = int(receipt["port"]), int(receipt["https_port"])
        player_auth = {"X-Player": player, "Authorization": "Bearer " +
                       hmac.digest(key, b"checkpoint-v1", hashlib.sha256).hex()}
        position = [1200, 300, -4500]
        heading = 1234
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect((host, udp_port))
            sock.settimeout(1.5)
            joined = exchange(sock, key, "SRW1", player, level, "-1 0", offset)
            require(joined[0].decode("ascii") == world, "UDP heartbeat returned another world")
            require(exchange(sock, key, "SRM1", player, level, "synthetic-smoke test_vehicle", offset) == [b"ok"],
                    "Metadata not acknowledged")
            pose = "put " + " ".join(str(v) for v in [*position, heading])
            require(exchange(sock, key, "SRP1", player, level, pose, offset) == [b"ok"], "Pose not acknowledged")
            observed = exchange(sock, key, "SRP1", player, level, "get " + player, offset)
            require(len(observed) == 5 and list(map(int, observed[1:])) == [*position, heading],
                    "Published UDP pose did not match")
        snapshot = manage("/api/status")
        current = next((p for p in snapshot["connected_players"] if p["player"] == player), {})
        require(current.get("authenticated") is True and current.get("level") == level
                and current.get("position_mm") == position and current.get("heading_centideg") == heading
                and current.get("client_version") == "synthetic-smoke" and current.get("vehicle_model") == "test_vehicle",
                "Dashboard session did not match authenticated telemetry")
        manifest = request(context, host, checkpoint_port, "/checkpoint", player_auth)
        require(manifest["world"] == world and manifest["revision"] >= 1, "Invalid checkpoint manifest")
        saved = request(context, host, checkpoint_port, "/vehicle-checkpoint", player_auth)
        require(saved["player"] == player and saved["world"] == world and saved["telemetry"]["position_mm"] == position
                and saved["telemetry"]["heading_centideg"] == heading, "Stored vehicle checkpoint did not match")
    finally:
        manage("/api/players/revoke", {"player": player})
    request(context, host, checkpoint_port, "/checkpoint", player_auth, expected=403)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.connect((host, udp_port))
        sock.settimeout(1.0)
        sock.send(packet(key, "SRW1", player, level, "-1 0", offset)[0])
        try:
            sock.recv(1024)
        except TimeoutError:
            pass
        else:
            raise RuntimeError("Revoked player received a UDP response")
    after = manage("/api/status")
    require(player not in after["enrolled_players"] and
            not any(p["player"] == player for p in after["connected_players"]), "Revoked identity still present")
    return {"world": world, "revision": manifest["revision"], "git_revision": before["git_revision"],
            "server_clock_offset_seconds": round(offset, 2),
            "synthetic_udp_heartbeat": True, "synthetic_pose": True, "dashboard": True, "checkpoint": True,
            "revocation": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True)
    parser.add_argument("--admin-host", help="Optional separate admin TLS hostname")
    parser.add_argument("--admin-port", type=int, default=8080)
    parser.add_argument("--token-file", required=True, type=Path)
    parser.add_argument("--ca-file", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.host, args.admin_port, args.token_file, args.ca_file, args.admin_host)))
