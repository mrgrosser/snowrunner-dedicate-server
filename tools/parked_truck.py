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


def basis(matrix):
    return [matrix[i:i+3] for i in (0, 4, 8)]


def orientation_at(raw, identity, anchor):
    starts = {}
    frames = candidates(raw, starts)[identity]
    if body_frames(frames)[0] != anchor:
        raise ValueError("Vehicle layout changed")
    frame = struct.unpack_from("<16f", decode_map(raw), starts[identity] + int(anchor))
    return [x for axis in basis(frame) for x in axis]


def translate(raw, identity, anchor, target, orientation=None):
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
    if orientation is not None:
        if len(orientation) != 9:
            raise ValueError("Expected nine orientation components")
        old = basis(struct.unpack_from("<16f", decoded, starts[identity] + int(anchor)))
        new = [orientation[k:k+3] for k in (0, 3, 6)]
        # Both bases store local axes as rows in world coordinates.
        rotation = [[sum(old[k][i]*new[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
        def rotate(v):
            return [sum(v[i]*rotation[i][j] for i in range(3)) for j in range(3)]
    for key in group:
        xyz = [v + change for v, change in zip(frames[key], shift)]
        offset = starts[identity] + int(key)
        if orientation is not None:
            displacement = [x-y for x,y in zip(frames[key], frames[anchor])]
            xyz = [x+y for x,y in zip(target, rotate(displacement))]
            for n, axis in enumerate(basis(struct.unpack_from("<16f", decoded, offset))):
                struct.pack_into("<3f", decoded, offset + 16*n, *rotate(axis))
        struct.pack_into("<3f", decoded, offset + 48, *xyz)
    updated = raw[:4] + zlib.compress(decoded) + raw[-4:]
    actual = candidates(updated)[identity][anchor]
    if math.dist(actual, target) > .001:
        raise ValueError("Position readback failed")
    if orientation is not None and math.dist(orientation_at(updated, identity, anchor), orientation) > .01:
        raise ValueError("Orientation readback failed")
    return updated, len(group)
