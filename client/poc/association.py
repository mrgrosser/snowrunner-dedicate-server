"""Correlate a fresh authenticated native chassis reading with saved body transforms."""
import math

from compare_truck_motion import MATRIX, candidates
from inspect_saves import decode_map
from parked_truck import basis, body_frames


def vector(value, length):
    return (isinstance(value, list) and len(value) == length and
            all(type(v) in (int, float) and math.isfinite(v) for v in value))


def valid_receipt(receipt, cfg, level, start_ms, now_ms):
    if not isinstance(receipt, dict):
        return False
    orientation = receipt.get("orientation")
    if not vector(orientation, 9) or not vector(receipt.get("position_m"), 3):
        return False
    a, b, c = (orientation[n:n+3] for n in (0, 3, 6))
    cross = [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]
    stamp = receipt.get("captured_at_ms")
    return (receipt.get("authenticated") is True and receipt.get("level") == level
            and all(receipt.get(k) == cfg[k] for k in ("world", "player", "observation_id"))
            and all(type(receipt.get(k)) is int and receipt[k] > 0 for k in ("binding", "game_pid"))
            and type(stamp) is int and start_ms <= stamp <= now_ms and now_ms-stamp <= 3000
            and all(abs(math.hypot(*row)-1) < .01 for row in (a,b,c)) and math.dist(cross,c) < .015)


def associated_identity(raw, receipt):
    starts = {}
    records = candidates(raw, starts)
    decoded = decode_map(raw)
    nearby = [identity for identity, frames in records.items()
              if any(math.dist(point, receipt["position_m"]) <= 3 for point in frames.values())]
    if len(nearby) != 1:
        return None
    identity, = nearby
    frames = records[identity]
    try:
        group = body_frames(frames)
    except ValueError:
        return None
    for offset in group:
        if math.dist(frames[offset], receipt["position_m"]) <= .2:
            matrix = MATRIX.unpack_from(decoded, starts[identity] + int(offset))
            if math.dist([v for axis in basis(matrix) for v in axis], receipt["orientation"]) <= .1:
                return identity
    return None
