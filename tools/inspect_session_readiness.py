"""Compare initial-entity flags emitted by retail during two private trial windows."""
import argparse
import json
from pathlib import Path
import re
import time

from observe_backend_log import FreshLog, GLOBAL_ID, MAX_BYTES, PATTERNS, PREFIX, TRUCK_LOG, TRUCK_TYPE


# Keep the category and the entire stock format, including the two argument tokens.
# Prefixes can contain timestamps and accounts. No capture group leaves the parser.
BASE = PREFIX + TRUCK_LOG + rb"Replicated host truck " + TRUCK_TYPE + b" " + GLOBAL_ID + rb", are initial entities loaded: "
READINESS = {
    "recent_player_joined": PATTERNS["recent_player_joined"],
    "peer_disconnected": PATTERNS["peer_disconnected"],
    "initial_entities_true": re.compile(BASE + rb"(?:true|1)"),
    "initial_entities_false": re.compile(BASE + rb"(?:false|0)"),
    "initial_entities_unrecognized": re.compile(BASE + rb"[A-Za-z0-9_-]{1,32}"),
}


def measure(file, seconds):
    reader = FreshLog(patterns=READINESS)
    counts = dict.fromkeys(READINESS, 0)
    end = time.monotonic() + seconds
    while True:
        for category in reader.read(file):
            counts[category] += 1
        remaining = end - time.monotonic()
        if remaining <= 0 or reader.total >= MAX_BYTES:
            return dict(version=1, opened=reader.identity is not None, bytes_read=reader.total,
                        seconds=seconds, counts=counts)
        time.sleep(min(remaining, 0.1))


def flag_result(report):
    counts = report["counts"]
    if not report["opened"]:
        return "file_unavailable"
    if report["bytes_read"] == 0:
        return "no_fresh_bytes"
    if counts["initial_entities_true"]:
        return "true_and_false_observed" if counts["initial_entities_false"] else "true_observed"
    if counts["initial_entities_false"]:
        return "false_observed"
    return "no_recognized_flag"


def load_report(path):
    with path.open("rb") as stream:
        raw = stream.read(4097)
    if len(raw) > 4096:
        raise ValueError("Oversized report")
    report = json.loads(raw)
    if (not isinstance(report, dict) or set(report) != {"version","opened","bytes_read","seconds","counts"}
            or type(report["version"]) is not int or report["version"] != 1 or type(report["opened"]) is not bool
            or type(report["bytes_read"]) is not int or not 0 <= report["bytes_read"] <= MAX_BYTES
            or type(report["seconds"]) is not int or not 1 <= report["seconds"] <= 900
            or not isinstance(report["counts"], dict) or set(report["counts"]) != set(READINESS)
            or any(type(n) is not int or n < 0 for n in report["counts"].values())
            or sum(report["counts"].values()) > report["bytes_read"]
            or (not report["opened"] and report["bytes_read"])):
        raise ValueError("Invalid readiness report")
    return report


def compare(reference, candidate):
    result = {}
    for name, report in (("retail_reference", reference), ("candidate", candidate)):
        result[name] = dict(flag=flag_result(report), byte_limit_reached=report["bytes_read"] >= MAX_BYTES,
                            **report)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    capture = subs.add_parser("capture", help="Follow only fresh records in the stock backend log")
    capture.add_argument("file", type=Path)
    capture.add_argument("--seconds", type=int, choices=range(1,901), metavar="1..900", default=60)
    compare_args = subs.add_parser("compare", help="Compare two sanitized capture reports")
    compare_args.add_argument("reference", type=Path)
    compare_args.add_argument("candidate", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "capture":
            result = measure(args.file, args.seconds)
        else:
            result = compare(load_report(args.reference), load_report(args.candidate))
        print(json.dumps(result))
    except (OSError, ValueError, RecursionError):
        parser.exit(2, "Unable to read the supplied log or sanitized report.\n")


if __name__ == "__main__":
    main()
