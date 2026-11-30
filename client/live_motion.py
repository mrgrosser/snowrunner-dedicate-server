"""Stream a development truck or inspect one authenticated driver's live samples."""
import argparse
import configparser
import hmac
from pathlib import Path
import secrets
import socket
import sys
import time


def exchange(sock, config, key, level, command):
    nonce = secrets.token_hex(16)
    stamp = time.time_ns() // 1_000_000
    body = f"SRP1 {config['player']} {stamp} {nonce} {level} {command}".encode("ascii")
    sock.send(body + b" " + hmac.digest(key, body, "sha256").hex().encode())
    deadline = time.monotonic() + 0.4
    while (remaining := deadline - time.monotonic()) > 0:
        sock.settimeout(remaining)
        try:
            packet = sock.recv(512)
        except TimeoutError:
            return None
        reply, _, sig = packet.rpartition(b" ")
        prefix = f"SRP1 {nonce} ".encode()
        if reply.startswith(prefix) and hmac.compare_digest(hmac.digest(key, reply, "sha256").hex().encode(), sig):
            return reply[len(prefix):].decode("ascii")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--level", required=True, help="Test map loaded on both PCs")
    parser.add_argument("--samples", type=int, default=100)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--reader-dir", type=Path, help="Minimap reference directory containing reader.py")
    mode.add_argument("--observe", help="Enrolled driver identifier")
    args = parser.parse_args()
    cfg = configparser.ConfigParser()
    cfg.read(args.config, encoding="ascii")
    config = cfg["world"]
    key = bytes.fromhex(config["key"])
    reader = None
    if args.reader_dir:
        sys.path.insert(0, str(args.reader_dir.resolve()))
        from reader import Reader
        reader = Reader()
        if not reader.attach():
            parser.exit(1, reader.status + "\n")
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect((config["host"], int(config["port"])))
            for _ in range(args.samples):
                if reader:
                    pose = reader.read()
                    command = None if pose is None else "put {} {} {} {}".format(
                        round(pose.x * 1000), round(pose.y * 1000), round(pose.z * 1000), round(pose.heading * 100))
                else:
                    command = "get " + args.observe
                if command:
                    print(exchange(sock, config, key, args.level, command) or "timeout", flush=True)
                time.sleep(0.1)
    finally:
        if reader:
            reader.detach()


if __name__ == "__main__":
    main()
