"""Measure candidate CK1500 transforms across two saves of the reserved guest campaign."""
import argparse
import collections
import hashlib
import json
import math
from pathlib import Path
import re
import struct

from inspect_saves import decode_map


MODEL = b"chevrolet_ck1500\0"
GUID = re.compile(rb"\{[0-9A-Fa-f]{8}(?:-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}\}\0")
MATRIX = struct.Struct("<16f")
MODEL_NAME = re.compile(rb"[a-zA-Z0-9_.-]{1,128}\0")


def frame_limit(data, first_frame, limit):
    """End the scan at the next positively identified named descriptor, including another model."""
    for name in MODEL_NAME.finditer(data, first_frame, limit):
        header = name.start() - 2
        if header < first_frame or name.end() + 2 > len(data):
            continue
        if struct.unpack_from("<H", data, header)[0] != len(name[0]):
            continue
        tag_length, = struct.unpack_from("<H", data, name.end())
        guid = name.end() + 2 + tag_length
        if data[guid:guid + 2] == b"\x27\0" and GUID.match(data, guid + 2):
            return header
    return limit


def candidates(raw, starts=None, *, model=MODEL, guids=None):
    data = decode_map(raw)
    records = {}
    for match in re.finditer(re.escape(struct.pack("<H", len(model)) + model), data):
        start = match.end()
        if start + 2 > len(data):
            continue
        tag_length, = struct.unpack_from("<H", data, start)
        guid_start = start + 2 + tag_length
        if data[guid_start:guid_start + 2] != b"\x27\0":
            continue
        guid = GUID.match(data, guid_start + 2)
        if not guid:
            continue
        identity = hashlib.sha256(guid[0]).hexdigest()[:16]
        if identity in records:
            raise ValueError("Ambiguous duplicate vehicle identity")
        if guids is not None:
            guids[identity] = guid[0][:-1]
        frames = {}
        if starts is not None:
            starts[identity] = start
        # Search a bounded window following the descriptor. Matrix candidates
        # are provisional until they track the player's measured movement.
        last_start = min(len(data) - MATRIX.size, start + 4095)
        end = frame_limit(data, guid.end(), min(len(data), last_start + MATRIX.size))
        for offset in range(guid.end(), end - MATRIX.size + 1):
            frame = MATRIX.unpack_from(data, offset)
            if frame[3:12:4] != (0, 0, 0) or abs(frame[15] - 1) > 1e-5:
                continue
            axes = [frame[n:n+3] for n in (0, 4, 8)]
            if not all(abs(math.hypot(*axis) - 1) < .005 for axis in axes):
                continue
            if not all(abs(sum(x*y for x,y in zip(axes[i], axes[j]))) < .005
                       for i,j in ((0,1),(0,2),(1,2))):
                continue
            xyz = frame[12:15]
            if all(math.isfinite(n) for n in xyz) and 10 < max(map(abs, xyz)) < 10000:
                frames[str(offset - start)] = xyz
        records[identity] = frames
    return records


def compare(before, after):
    results = []
    for identity in sorted(before.keys() & after.keys()):
        old, new = before[identity], after[identity]
        groups = collections.Counter()
        for key in old.keys() & new.keys():
            delta = tuple(round(b-a) for a,b in zip(old[key], new[key]))
            groups[delta] += 1
        results.append((identity, groups.most_common(3)))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["before", "after"])
    parser.add_argument("--kit", type=Path, default=Path.cwd())
    args = parser.parse_args()
    remote = Path((args.kit / "reserved-slot-three.txt").read_text(encoding="utf-8-sig").strip())
    raw = (remote / "2_sts_level_us_01_01.cfg").read_bytes()
    frames = candidates(raw)
    if not any(frames.values()):
        raise ValueError("No supported CK1500 transform candidates in the slot")
    path = args.kit / "truck-motion-baseline.json"
    if args.phase == "before":
        with path.open("x") as f:
            json.dump(frames, f)
        print("Baseline saved.", sum(map(len, frames.values())), "candidate frames.")
    else:
        results = compare(json.loads(path.read_text()), frames)
        if not any(groups for _, groups in results):
            raise ValueError("No comparable frames across the two saves")
        for identity, groups in results:
            print(identity, "rounded XYZ displacements and frame counts:", groups)


if __name__ == "__main__":
    main()
