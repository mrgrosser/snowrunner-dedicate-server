"""Loopback compatibility experiment. Run before starting the plugin-enabled client."""
import argparse
import re
import secrets
import socket
import time


def serve(port, *, expect_level=None, seconds=30, reject_other_level=False):
    sessions = {}
    deadline = time.monotonic() + seconds if expect_level else None
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1", port))
        sock.settimeout(1)
        print(f"Listening for the local SnowRunner extension on port {sock.getsockname()[1]}", flush=True)
        while True:
            now = time.monotonic()
            if deadline is not None and now >= deadline:
                print("Expected live level was not observed before timeout", flush=True)
                return False
            for addr, (_, _, last_seen) in list(sessions.items()):
                if now - last_seen > 10:
                    del sessions[addr]
                    print("Session expired", flush=True)
            try:
                data, addr = sock.recvfrom(2048)
            except socket.timeout:
                continue
            if data == b"SR1 HELLO":
                nonce = secrets.token_hex(16).encode("ascii")
                sessions[addr] = nonce, None, time.monotonic()
                sock.sendto(b"SR1 LEVEL? " + nonce, addr)
                continue
            match = re.fullmatch(rb"SR1 LEVEL ([0-9a-f]{32}) ([A-Za-z0-9_-]{1,128})", data)
            if not match or addr not in sessions:
                continue
            nonce, previous, _ = sessions[addr]
            if not secrets.compare_digest(match[1], nonce):
                continue
            level = match[2]
            if level != previous:
                print("Client reported level " + level.decode("ascii"), flush=True)
            sessions[addr] = nonce, level, time.monotonic()
            sock.sendto(b"SR1 ACK " + nonce + b" " + level, addr)
            if expect_level is not None:
                if level.decode("ascii") == expect_level:
                    return True
                if reject_other_level:
                    return False


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=37621)
    parser.add_argument("--expect-level", help="Exit successfully when a challenged local client reports this exact level")
    parser.add_argument("--seconds", type=int, choices=range(1, 121), metavar="1-120", default=30,
                        help="Timeout for --expect-level")
    args = parser.parse_args()
    if args.expect_level is not None and not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", args.expect_level):
        parser.error("Invalid expected level name")
    if serve(args.port, expect_level=args.expect_level, seconds=args.seconds) is False:
        raise SystemExit(1)
