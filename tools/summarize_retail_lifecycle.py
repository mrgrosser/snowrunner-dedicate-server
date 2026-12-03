"""Summarize a private lifecycle capture without exporting identifiers or positions."""
from collections import Counter
import argparse
import json
import math
import sys


def _eligible(row):
    return row is not None and row["registered"] and row["in_player_world"]


def _heading(row):
    # Match the retail sensor's projection of chassis axis X into world X/Z.
    x, _, z = row["basis"][:3]
    if math.hypot(x, z) < 0.01:
        return None
    return math.degrees(math.atan2(x, z))


def _motion(frames, actor):
    origin = heading_origin = None
    previous = None
    distance = heading_change = None
    seen = eligible = pairs = 0
    for index, _, _, rows in frames:
        row = rows.get(actor)
        seen += row is not None
        if not _eligible(row):
            previous = None
            continue
        eligible += 1
        heading = _heading(row)
        if previous != index - 1:
            origin = row["xyz"]
            heading_origin = heading
        else:
            pairs += 1
            distance = max(distance or 0, math.dist(origin, row["xyz"]))
            if heading is not None and heading_origin is not None:
                angle = abs((heading - heading_origin + 180) % 360 - 180)
                heading_change = max(heading_change or 0, angle)
            if heading is None or heading_origin is None:
                heading_origin = heading
        previous = index
    return dict(present_frames=seen, registered_frames=eligible, comparable_pairs=pairs,
                peak_displacement_m=distance, peak_heading_change_deg=heading_change)


def _compare_phases(frames, marks, log_windows, baseline_actor, end):
    """Compare observations entirely within each operator window, never stitch actor lifetimes."""
    local = None
    encountered = {}
    for index, _, _, rows in frames:
        drivers = [k for k, row in rows.items() if row["player"]]
        if len(drivers) != 1 or (local is not None and local != drivers[0]):
            raise ValueError("Control requires one unchanged local observer truck")
        local = drivers[0]
        for actor, row in rows.items():
            if actor not in (baseline_actor,local) and _eligible(row):
                encountered.setdefault(actor, index)
    if not marks:
        intervals = [("unmarked", 0, end)]
    else:
        boundaries = [*marks, ("end", end, end)]
        intervals = [("unmarked", 0, marks[0][1])]
        intervals.extend((name, stop, boundaries[i+1][1]) for i,(name, _, stop) in enumerate(marks))
    covered = set()
    covered_logs = set()
    result = []
    for label, start, stop in intervals:
        group = [f for f in frames if start <= f[1] and f[2] <= stop and f[0] not in covered and start < stop]
        covered.update(f[0] for f in group)
        categories = Counter()
        for i, (since, now, names) in enumerate(log_windows):
            if i not in covered_logs and start <= since <= now <= stop and start < stop:
                covered_logs.add(i)
                categories.update(names)
        candidates = []
        for number, (actor, first) in enumerate(encountered.items(), 1):
            eligible = [f[0] for f in group if _eligible(f[3].get(actor))]
            if not eligible:
                continue
            candidates.append(dict(candidate=number, present_at_baseline=actor in frames[0][3],
                first_registered_frame=first, registered_together_frames=sum(
                    _eligible(f[3].get(actor)) and _eligible(f[3].get(baseline_actor)) for f in group),
                **_motion(group,actor)))
        result.append(dict(phase=label, steady_window_ms=[start,stop] if start < stop else None,
            frames=[f[0] for f in group], sample_windows_ms=[[f[1], f[2]] for f in group],
            selected_truck=_motion(group,baseline_actor), local_driver=_motion(group,local),
            other_registered_candidates=candidates, backend_categories=dict(categories)))
    boundary_categories = Counter(name for i,(_,_,names) in enumerate(log_windows) for name in names
                                  if i not in covered_logs)
    return dict(phases=result, operator_windows_ms=[[name,start,stop] for name,start,stop in marks],
                boundary_frames=[f[0] for f in frames if f[0] not in covered],
                backend_categories_across_boundaries=dict(boundary_categories),
                longest_gap_between_surveys_ms=max((b[1]-a[2] for a,b in zip(frames,frames[1:])), default=None),
                longest_frame_end_interval_ms=max((b[2]-a[2] for a,b in zip(frames,frames[1:])), default=None))


def summarize(records, baseline_actor=None, *, phases=False):
    if phases and baseline_actor is None:
        raise ValueError("Phase comparison requires an independently identified baseline actor")
    chassis, initial, peak = {}, {}, {}
    frames, markers, log_windows = [], [], []
    seen_aliases = set()
    correlated_logs = False
    baseline_origin = None
    baseline_report = None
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
            if phases and record["categories"]:
                log_windows.append((record.get("window_start_ms", now),now,record["categories"]))
            correlated_logs |= "truck_events" in record
            for event in record.get("truck_events", []):
                name = event["event"]
                truck_events[name] += 1
                alias = event["log_truck_alias"]
                step = associations.get(alias, 0)
                if step < len(ordered_events) and name == ordered_events[step]:
                    associations[alias] = step + 1
        elif source == "chassis":
            if record.get("frame",surveys+1) != surveys+1:
                raise ValueError("A survey frame is missing or out of order")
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
                    if kind != "changed" and key in seen_aliases:
                        raise ValueError("Survey alias reused across lifetimes")
                    seen_aliases.add(key)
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
            if baseline_actor is not None:
                target = chassis.get(baseline_actor)
                if surveys == 0:
                    if not target or target["player"]:
                        raise ValueError("Choose a non-player actor present in the first survey")
                    baseline_origin = target["xyz"]
                    baseline_report = dict(surveys_present=0, surveys_registered_in_player_world=0,
                                           present_in_final_survey=False, maximum_displacement_m=None)
                baseline_report["present_in_final_survey"] = target is not None
                if target is not None:
                    if baseline_report["surveys_present"] != surveys or target["player"]:
                        raise ValueError("Selected actor lifetime or local control changed")
                    baseline_report["surveys_present"] += 1
                    if target["in_player_world"] and target["registered"]:
                        baseline_report["surveys_registered_in_player_world"] += 1
                        displacement = math.dist(baseline_origin, target["xyz"])
                        baseline_report["maximum_displacement_m"] = max(
                            baseline_report["maximum_displacement_m"] or 0.0, displacement)
            surveys += 1
            if phases:
                start = record["window_start_ms"]
                if frames and start < frames[-1][2]:
                    raise ValueError("Overlapping surveys")
                frames.append((surveys,start,now,chassis.copy()))
        elif source == "operator":
            from capture_retail_lifecycle import PHASES
            if record["phase"] not in PHASES:
                raise ValueError("Invalid operator phase")
            markers.append((record["phase"],record["window_start_ms"],now))
        elif source == "clock":
            if surveys or not isinstance(record.get("utc_ms"), int):
                raise ValueError("Invalid capture clock")
        elif source == "finished":
            finished = True
        else:
            raise ValueError("Incomplete or failed capture")
    if not finished or not surveys:
        raise ValueError("Missing final observation")
    result = dict(surveys=surveys, baseline_chassis=baseline_count, longest_survey_ms=longest,
                registered_nonplayer_arrivals=len(initial), absent_from_survey=disappeared,
                maximum_arrival_displacement_m=max(peak.values(), default=None),
                backend_categories=dict(backend),
                truck_log_categories=dict(truck_events) if correlated_logs else None,
                logged_trucks_with_ordered_lifecycle=(sum(step == len(ordered_events) for step in associations.values())
                                                      if correlated_logs else None))
    if baseline_report is not None:
        result["selected_baseline_chassis"] = baseline_report
    if phases:
        result["phase_comparison"] = _compare_phases(frames,markers,log_windows,baseline_actor,last)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-actor", type=int,
                        help="Private survey alias for a non-driver already present in the first sample")
    parser.add_argument("--phases", action="store_true",
                        help="Compare receiver motion within marked intervals; requires --baseline-actor")
    args = parser.parse_args()
    print(json.dumps(summarize((json.loads(line) for line in sys.stdin if line.strip()),
                               args.baseline_actor, phases=args.phases)))
