"""Evaluate independent chassis samples for the centred yard's +X movement test."""
import math


def measure(player, replica, samples):
    goal = (replica[0] + 1.0, replica[1], replica[2])
    previous = None
    settled_since = None
    settled_at = None
    max_player_drift = 0.0
    max_gap = 0.0
    count = 0
    interrupted = None
    iterator = iter(samples)
    while True:
        try:
            elapsed, local, remote = next(iterator)
        except StopIteration:
            break
        except RuntimeError as exc:
            # Preserve the last measurements of the original chassis. A
            # replacement vehicle must never extend this sample sequence.
            interrupted = str(exc) or "Live readback interrupted"
            break
        if not all(map(math.isfinite, (elapsed, *local, *remote))):
            raise ValueError("Non-finite chassis measurement")
        if previous is not None:
            if elapsed <= previous:
                raise ValueError("Measurement clock did not advance")
            max_gap = max(max_gap, elapsed - previous)
        previous = elapsed
        count += 1
        max_player_drift = max(max_player_drift, math.dist(local, player))
        error = math.dist(remote, goal)
        if error > 0.10:
            settled_since = settled_at = None
        elif settled_since is None or math.dist(remote, settled_at) > 0.02:
            settled_since, settled_at = elapsed, remote
    if not count:
        if interrupted:
            return {"position_check": False, "samples": 0, "readback_error": interrupted}
        raise ValueError("No chassis samples")
    settled = 0.0 if settled_since is None else previous - settled_since
    return {"position_check": interrupted is None and settled >= 2 and max_gap <= 0.25 and max_player_drift <= 0.05,
            "readback_error": interrupted,
            "samples": count, "max_gap_seconds": max_gap, "settled_seconds": settled,
            "target_error_m": error, "player_peak_m": max_player_drift,
            "replica_delta_m": tuple(b - a for a, b in zip(replica, remote))}
