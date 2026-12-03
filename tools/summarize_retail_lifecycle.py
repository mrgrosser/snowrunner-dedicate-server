"""Summarize a private lifecycle capture without exporting identifiers or positions."""
from collections import Counter
import json
import math
import sys


def summarize(records):
    chassis, initial, peak = {}, {}, {}
    backend, truck_events, associations = Counter(), Counter(), {}
    ordered_events = ("replicated", "loaded", "unloaded")
    baseline_count = disappeared = surveys = last = longest = 0
    finished = False
    for record in records:
        now = record["observed_ms"]
        if finished or now < last or not 0 <= record.get("window_start_ms", now) <= now:
            raise ValueError("Invalid capture ordering")
        last = now
        source = record["source"]
        if source == "backend":
            backend.update(record["categories"])
            for event in record["truck_events"]:
                name = event["event"]
                truck_events[name] += 1
                alias = event["log_truck_alias"]
                step = associations.get(alias, 0)
                if step < len(ordered_events) and name == ordered_events[step]:
                    associations[alias] = step + 1
        elif source == "chassis":
            longest = max(longest, now - record["window_start_ms"])
            for event in record["events"]:
                key, kind = event["actor"], event["kind"]
                if kind == "absent_from_survey":
                    del chassis[key]
                    disappeared += 1
                elif kind in ("baseline", "appeared", "changed"):
                    if (kind == "changed") != (key in chassis):
                        raise ValueError("Invalid actor lifetime")
                    if (kind == "baseline") != (surveys == 0):
                        raise ValueError("Unexpected baseline")
                    chassis[key] = event
                    if kind == "baseline":
                        baseline_count += 1
                    elif kind == "appeared" and event["in_player_world"] and event["registered"] and not event["player"]:
                        initial[key] = event["xyz"]
                        peak[key] = 0.0
                    if key in initial and event["in_player_world"] and event["registered"]:
                        peak[key] = max(peak[key], math.dist(initial[key], event["xyz"]))
                else:
                    raise ValueError("Unknown physical event")
            surveys += 1
        elif source == "finished":
            finished = True
        else:
            raise ValueError("Incomplete or failed capture")
    if not finished or not surveys:
        raise ValueError("Missing final observation")
    return dict(surveys=surveys, baseline_chassis=baseline_count, longest_survey_ms=longest,
                registered_nonplayer_arrivals=len(initial), absent_from_survey=disappeared,
                maximum_arrival_displacement_m=max(peak.values(), default=None),
                backend_categories=dict(backend), truck_log_categories=dict(truck_events),
                logged_trucks_with_ordered_lifecycle=sum(
                    step == len(ordered_events) for step in associations.values()))


if __name__ == "__main__":
    print(json.dumps(summarize(json.loads(line) for line in sys.stdin if line.strip())))
