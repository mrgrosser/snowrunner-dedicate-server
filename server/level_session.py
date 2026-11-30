"""Loopback compatibility experiment. Run before starting the plugin-enabled client."""
import argparse
import re
import secrets
import socket
import time


def serve(port):
    sessions = {}
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1", port))
        sock.settimeout(1)
        print(f"Listening for the local SnowRunner extension on port {sock.getsockname()[1]}", flush=True)
        while True:
            now = time.monotonic()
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=37621)
    serve(parser.parse_args().port)
