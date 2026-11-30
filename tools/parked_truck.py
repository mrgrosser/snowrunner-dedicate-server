"""Apply a stored parking position to a stationary CK1500 in a disposable Black River checkpoint."""
import math
import struct
import zlib

from compare_truck_motion import candidates
from inspect_saves import decode_map


def body_frames(frames):
    # Older checkpoints also contain isolated matrices for accessories.
    # Require one dominant cluster approximately the size of this pickup.
    neighborhoods = [[key for key, pos in frames.items() if math.dist(pos, center) < 6]
                     for center in frames.values()]
    group = max(neighborhoods, key=len, default=[])
    if len(group) < 8 or len(group) <= len(frames) / 2:
        raise ValueError("Cannot isolate a vehicle body")
    return sorted(group, key=int)


def translate(raw, identity, anchor, target):
    starts = {}
    frames = candidates(raw, starts)[identity]
    group = body_frames(frames)
    if group[0] != anchor:
        raise ValueError("Vehicle layout changed")
    shift = [b-a for a,b in zip(frames[anchor], target, strict=True)]
    if not all(math.isfinite(v) for v in shift) or math.hypot(*shift) > 300:
        raise ValueError("Invalid parking displacement")
    decoded = bytearray(decode_map(raw))
    if raw[-4:] != decoded[:4]:
        raise ValueError("Unrecognized map trailer")
    for key in group:
        xyz = [v + change for v, change in zip(frames[key], shift)]
        struct.pack_into("<3f", decoded, starts[identity] + int(key) + 48, *xyz)
    updated = raw[:4] + zlib.compress(decoded) + raw[-4:]
    actual = candidates(updated)[identity][anchor]
    if math.dist(actual, target) > .001:
        raise ValueError("Position readback failed")
    return updated, len(group)
