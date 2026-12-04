"""Follow fresh stock backend log lines and emit only allowlisted lifecycle categories.

Accept plain message lines and bracket-prefixed logger records. Timestamps are
observer times. A replicated-host-truck message alone does not witness a chassis.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time


# Fixed text from initial_release.sslbundle. Ignore generic Loaded/Unloaded messages.
PREFIX = rb"(?:\[[^\[\]\r\n]{1,96}\][ \t]*){0,6}"
PATTERNS = {
    name: re.compile(PREFIX + pattern) for name, pattern in (
        ("recent_player_joined", rb"New player joined\. UserId: [^,\r\n]+, UserPlatform: [^,\r\n]+"),
        ("host_truck_replicated", rb"Replicated host truck [^\s,]+ [^,\r\n]+, are initial entities loaded: \S+"),
        ("peer_disconnected", rb"Peer \[[0-9]+\] disconnected"),
    )
}
MAX_LINE = 8192
CHUNK = 65536
MAX_BYTES = 16 * 1024 * 1024

# Accept only a complete record with the exact stock category. The type and
# globalId arguments change order between the replicated and loaded messages.
TRUCK_LOG = rb"\[NetTruckLogs\][ \t]+"
TRUCK_TYPE = rb"[A-Za-z0-9_.:/-]{1,128}"
GLOBAL_ID = rb"(?P<gid>[A-Za-z0-9_.:{}/-]{1,192})"
TRUCK_MESSAGES = {
    "replicated": re.compile(TRUCK_LOG + rb"Replicated host truck " + TRUCK_TYPE + b" " + GLOBAL_ID
                             + rb", are initial entities loaded: (?:true|false|0|1)"),
    "loaded": re.compile(TRUCK_LOG + rb"Loaded: " + GLOBAL_ID + b" " + TRUCK_TYPE),
    "unloaded": re.compile(TRUCK_LOG + rb"Unloaded: " + GLOBAL_ID),
}


class FreshLog:
    def __init__(self, *, correlate_trucks=False, patterns=PATTERNS):
        self.patterns = patterns
        self.started = False
        self.resets = 0
        self.identity = None
        self.offset = 0
        self.checkpoint = b""
        self.partial = b""
        self.skip_partial = False
        self.total = 0
        self.truck_key = os.urandom(32) if correlate_trucks else None
        self.truck_events = []

    def digest(self, stream):
        stream.seek(max(0, self.offset - 64))
        return hashlib.sha256(stream.read(min(self.offset, 64))).digest()

    def read(self, path):
        self.truck_events = []
        try:
            stream = path.open("rb")
        except FileNotFoundError:
            self.started = True
            return []
        with stream:
            st = os.fstat(stream.fileno())
            identity = (st.st_dev, st.st_ino)
            if not self.started:
                self.offset = st.st_size
                if self.offset:
                    stream.seek(self.offset - 1)
                    self.skip_partial = stream.read(1) != b"\n"
                self.started = True
            elif (self.identity != identity or self.offset > st.st_size
                  or self.checkpoint != self.digest(stream)):
                self.resets += 1
                self.offset = 0
                self.partial = b""
                self.skip_partial = False
            self.identity = identity
            stream.seek(self.offset)
            data = stream.read(min(CHUNK, MAX_BYTES - self.total))
            self.total += len(data)
            self.offset += len(data)
            self.checkpoint = self.digest(stream)

        events = []
        parts = data.split(b"\n")
        for index, part in enumerate(parts):
            complete = index < len(parts) - 1
            if len(self.partial) + len(part) > MAX_LINE:
                self.skip_partial = True
                self.partial = b""
            if not self.skip_partial:
                self.partial += part
                if complete:
                    line = self.partial.rstrip(b"\r")
                    if self.truck_key and line.startswith(b"[NetTruckLogs]"):
                        for kind, pattern in TRUCK_MESSAGES.items():
                            match = pattern.fullmatch(line)
                            if match:
                                gid = match["gid"]
                                if gid.lower() not in {b"null", b"none", b"unknown", b"invalid", b"-1"} and gid.strip(b"{}0-"):
                                    alias = hashlib.blake2s(gid, key=self.truck_key, digest_size=12).hexdigest()
                                    self.truck_events.append({"event": kind, "log_truck_alias": alias})
                                break
                    for name, pattern in self.patterns.items():
                        if pattern.fullmatch(line):
                            events.append(name)
                            break
            if complete:
                self.partial = b""
                self.skip_partial = False
        return events


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--correlate-trucks", action="store_true",
                        help="Emit per-run truck aliases only for exact [NetTruckLogs] records")
    parser.add_argument("--seconds", type=int, default=60, choices=range(1, 901), metavar="1..900")
    args = parser.parse_args()
    reader = FreshLog(correlate_trucks=args.correlate_trucks)
    end = time.monotonic() + args.seconds
    counts = dict.fromkeys(PATTERNS, 0)
    while True:
        try:
            events = reader.read(args.file)
        except OSError:
            print("Unable to read the stock log.", file=sys.stderr)
            return 1
        for event in events:
            counts[event] += 1
            print(json.dumps({"observed_utc_ms": time.time_ns() // 1000000, "event": event}), flush=True)
        for event in reader.truck_events:
            print(json.dumps({"observed_utc_ms": time.time_ns() // 1000000, **event}), flush=True)
        remaining = end - time.monotonic()
        if remaining <= 0 or reader.total >= MAX_BYTES:
            break
        time.sleep(min(0.1, remaining))
    print(json.dumps({"opened": reader.identity is not None, "new_bytes": reader.total,
                      "byte_limit_reached": reader.total >= MAX_BYTES, "counts": counts}))
    return 0 if reader.identity is not None else 1


if __name__ == "__main__":
    sys.exit(main())
