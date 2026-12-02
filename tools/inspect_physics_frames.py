"""Check static relationships between the stock physics frame codecs."""
import argparse
from bisect import bisect_right
import hashlib
from pathlib import Path
import re

import capstone
import pefile


OPERATIONS = {
    "write_scene": b"mpPackSceneMatrix(stream, state.tmFrames[0])",
    "write_local": b"mpPackLocalMatrix(stream, state.tmFrames[i])",
    "read_scene": b"mpUnpackSceneMatrix(stream, state.tmFrames[0])",
    "read_local": b"mpUnpackLocalMatrix(stream, state.tmFrames[i])",
    "read_velocity": b"mpUnpackVelocities(stream, state.linVelocities, velCount)",
    "read_truck_chassis": (
        b"mpUnpackModelState(stream, state.chassis, truckInfo->syncFrames.syncPositionFrames.size(), "
        b"truckInfo->syncFrames.syncVelocityFrames.size())"
    ),
    "read_truck_addon": (
        b"mpUnpackModelState(stream, addon, addonSyncFrames.syncPositionFrames.size(), "
        b"addonSyncFrames.syncVelocityFrames.size(), false)"
    ),
}


def inspect(path):
    image = pefile.PE(str(path), fast_load=True)
    try:
        image.parse_data_directories(directories=[
            pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_EXCEPTION"]
        ])
        code_section = next(s for s in image.sections if s.Name.rstrip(b"\0") == b".text")
        code = code_section.get_data()
        base = code_section.VirtualAddress
        ranges = sorted((e.struct.BeginAddress, e.struct.EndAddress)
                        for e in image.DIRECTORY_ENTRY_EXCEPTION)
        starts = [start for start, _ in ranges]
        targets = {}
        for label, marker in OPERATIONS.items():
            matches = []
            for section in image.sections:
                data = section.get_data()
                for match in re.finditer(re.escape(marker), data):
                    begin = data.rfind(b"\0", 0, match.start()) + 1
                    matches.append(section.VirtualAddress + begin)
            if len(matches) != 1:
                raise ValueError(f"{label}: expected a unique diagnostic")
            targets[matches[0]] = label

        decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
        owners = {name: set() for name in OPERATIONS}
        pattern = rb"(?=([\x48\x4c]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d](.{4})))"
        for match in re.finditer(pattern, code, re.DOTALL):
            source = base + match.start()
            dest = source + 7 + int.from_bytes(match[2], "little", signed=True)
            if dest not in targets:
                continue
            index = bisect_right(starts, source) - 1
            if index < 0 or not ranges[index][0] <= source < ranges[index][1]:
                continue
            start, end = ranges[index]
            # Accept only instructions reached by sequential decoding from a
            # Windows unwind entry. A match inside an immediate is insufficient.
            for insn in decoder.disasm(code[start - base:end - base], start):
                if insn.address >= source:
                    if insn.address == source and insn.mnemonic == "lea" and insn.size == 7:
                        owners[targets[dest]].add(start)
                    break
        return owners, code_section.get_entropy()
    finally:
        image.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    args = parser.parse_args()
    print("SHA-256", hashlib.sha256(args.executable.read_bytes()).hexdigest())
    owners, entropy = inspect(args.executable)
    print(f"On-disk .text entropy: {entropy:.5f} bits per byte")
    for name, ranges in owners.items():
        print(f"{name}: unique diagnostic, {len(ranges)} decoded referencing unwind ranges")
    for direction in ("read", "write"):
        scene, local = owners[direction + "_scene"], owners[direction + "_local"]
        if len(scene) == len(local) == 1:
            shared = scene == local
            print(f"{direction}: root and local references share unwind range: {shared}")


if __name__ == "__main__":
    main()
