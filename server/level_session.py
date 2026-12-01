"""Loopback compatibility experiment. Run before starting the plugin-enabled client."""
import argparse
import re
import secrets
import socket
import time


def observe_activity(port, level, activity, seconds, hold_seconds):
    """Require fresh local SDK reports for the named level throughout a bounded interval."""
    expected = (level.encode("ascii"), b"1", b"1" if activity == "paused" else b"0")
    deadline = time.monotonic() + seconds
    peer = nonce = first_match = last_match = last_report = None
    next_probe = 0
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1", port))
        sock.settimeout(0.2)
        print(f"Listening for SDK activity on port {sock.getsockname()[1]}", flush=True)
        while time.monotonic() < deadline:
            now = time.monotonic()
            if peer is not None and now >= next_probe:
                nonce = secrets.token_hex(16).encode()
                sock.sendto(b"SR1 STATE? " + nonce, peer)
                next_probe = now + 0.5
            try:
                data, addr = sock.recvfrom(512)
            except socket.timeout:
                continue
            if peer is None and data == b"SR1 HELLO":
                peer = addr
                continue
            reply = data.split(b" ")
            if addr != peer or len(reply) != 6 or reply[:3] != [b"SR1", b"STATE", nonce]:
                continue
            if not re.fullmatch(rb"[A-Za-z0-9_-]{1,128}", reply[3]) or any(
                    flag not in (b"0", b"1") for flag in reply[4:]):
                continue
            nonce = None
            now = time.monotonic()
            report = tuple(reply[3:])
            if report != last_report:
                print("Observed {} in_game={} paused={}".format(*(v.decode() for v in report)), flush=True)
                last_report = report
            if report != expected:
                first_match = last_match = None
                continue
            if last_match is None or now - last_match > 1.25:
                first_match = now
            last_match = now
            if now - first_match >= hold_seconds:
                print(f"SDK reported {level}, in_game=1, paused={expected[-1].decode()} "
                      f"across {now-first_match:.2f}s", flush=True)
                return True
    print("SDK activity condition timed out", flush=True)
    return False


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
    parser.add_argument("--expect-activity", choices=("paused", "running"), help="Require matching SDK activity reports")
    parser.add_argument("--hold-seconds", type=int, choices=range(1, 31), default=2, metavar="1-30")
    parser.add_argument("--seconds", type=int, choices=range(1, 121), metavar="1-120", default=30,
                        help="Timeout for --expect-level")
    args = parser.parse_args()
    if args.expect_level is not None and not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", args.expect_level):
        parser.error("Invalid expected level name")
    if args.expect_activity:
        if not args.expect_level or args.hold_seconds >= args.seconds:
            parser.error("Activity observation needs --expect-level and a timeout longer than the hold interval")
        ok = observe_activity(args.port, args.expect_level, args.expect_activity, args.seconds, args.hold_seconds)
    else:
        ok = serve(args.port, expect_level=args.expect_level, seconds=args.seconds)
    if ok is False:
        raise SystemExit(1)
