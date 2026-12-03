"""Correlate fresh stock messages and independent chassis surveys on one clock.

Redirect private JSONL output to a new file. Actor numbers are local to this
capture. They refer to reader identities, not network entities or peer IDs.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import time

from observe_backend_log import FreshLog, MAX_BYTES
from survey_proving_trucks import survey


class SurveyTimeline:
    def __init__(self):
        self.pid = None
        self.aliases = {}
        self.previous = {}
        self.player = None
        self.next_actor = 1

    def sample(self, snapshot):
        pid = snapshot["pid"]
        if self.pid is not None and pid != self.pid:
            raise ValueError("Game process changed")
        rows = snapshot["trucks"]
        current = {row["identity"]: row for row in rows}
        if len(current) != len(rows) or sum(row["player"] for row in rows) != 1:
            raise ValueError("Ambiguous chassis survey")
        player = next(key for key, row in current.items() if row["player"])
        if self.player is not None and self.player != player:
            raise ValueError("Local chassis changed")
        if any(len(row["xyz"]) != 3 or len(row["basis"]) != 9 or
               not all(map(math.isfinite, row["xyz"] + row["basis"])) for row in rows):
            raise ValueError("Incomplete chassis pose")
        baseline = self.pid is None
        events = []
        for key, row in current.items():
            old = self.previous.get(key)
            if old is None:
                self.aliases[key] = self.next_actor
                self.next_actor += 1
            actor = self.aliases[key]
            pose = {k: row[k] for k in ("xyz", "basis", "player", "registered", "in_player_world")}
            if old is None or any(old[k] != v for k, v in pose.items()):
                kind = "baseline" if baseline else "appeared" if old is None else "changed"
                events.append(dict(kind=kind, actor=actor, **pose))
        for key in self.previous.keys() - current.keys():
            events.append(dict(kind="absent_from_survey", actor=self.aliases.pop(key)))
        self.pid = pid
        self.player = player
        self.previous = current
        return events


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--reader-dir", type=Path, required=True)
    cli.add_argument("--backend-log", type=Path, required=True)
    cli.add_argument("--seconds", type=int, choices=range(1, 901), metavar="1..900", default=180)
    args = cli.parse_args()
    log = FreshLog(correlate_trucks=True)
    timeline = SurveyTimeline()
    start = time.monotonic()

    def elapsed():
        return round(1000 * (time.monotonic() - start))

    def emit(**data):
        print(json.dumps(dict(observed_ms=elapsed(), **data)), flush=True)

    last_poll = 0
    last_log_status = None
    pending = None
    with ThreadPoolExecutor(max_workers=1) as worker:
        while True:
            poll_start = elapsed()
            categories = log.read(args.backend_log)
            status = (log.total, log.identity is not None)
            if categories or status != last_log_status:
                emit(source="backend", window_start_ms=last_poll, categories=categories,
                     truck_events=log.truck_events,
                     bytes_read=log.total, file_opened=status[1])
            last_poll = poll_start
            last_log_status = status
            if log.total >= MAX_BYTES:
                emit(source="stopped", reason="log_byte_limit")
                return 1
            if pending is not None and pending.done():
                try:
                    events = timeline.sample(pending.result())
                except Exception as error:
                    emit(source="survey_error", window_start_ms=begin, reason=type(error).__name__)
                    return 1
                emit(source="chassis", window_start_ms=begin, events=events)
                pending = None
            if pending is None:
                if elapsed() >= args.seconds * 1000:
                    break
                begin = elapsed()
                pending = worker.submit(survey, args.reader_dir)
            time.sleep(0.1)
    emit(source="finished", bytes_read=log.total)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
