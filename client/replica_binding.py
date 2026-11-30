"""Bind a reference capture to one non-player truck in a running development game."""
import argparse
import hashlib
import math
from pathlib import Path
import struct
import subprocess
import sys
import time


BUILD = "d46623b23808d19a40f7ebeec15332d11f97317637ec4d4e072a501bc78a77c8"


def locate(reader, rtti, point, radius, *, watch_replay=None):
    process = reader.P
    base, size = process.module_base()
    image = rtti.read_module(process, base, size)
    listener_type, = [vt for vt, offset in rtti.vtables_for(
        image, base, "combineTruckPostSimulationListener@combine") if offset == 0]
    control = process.u64(reader.slot)
    if not control or process.u64(control) != reader.tc_vt:
        raise RuntimeError("Cannot identify the local player controller")
    selected = process.u64(control + 8)
    if selected is None:
        raise RuntimeError("Cannot read the local player truck")
    matches = []
    for listener in rtti.find_instances(process, listener_type, max_hits=512):
        action = process.u64(listener + 8)
        if not action or rtti.class_name(process, action) != ".?AVcombineTruckAction@combine@@":
            continue
        truck = process.u64(action + 48)
        if not truck or truck == selected:
            continue
        if process.u64(truck + 104) != action or process.u64(truck + 112) != listener:
            continue
        model, chassis = process.u64(truck + 96), process.u64(truck + 1488)
        if not model or rtti.class_name(process, model) != ".?AVTRUCK_ADDON_MODEL@combine@@":
            continue
        if not chassis or rtti.class_name(process, chassis) != ".?AVhkpRigidBody@@":
            continue
        position = process.f32(chassis + 0x1a0, 3)
        if position is None:
            continue
        distance = math.dist(point, position)
        if distance <= radius:
            matches.append((distance, truck, action, listener, chassis))
    if len(matches) != 1:
        raise RuntimeError(f"Expected one matching truck, found {len(matches)}")
    if process.u64(reader.slot) != control or process.u64(control + 8) != selected:
        raise RuntimeError("Local player changed trucks during selection")
    distance, truck, action, listener, chassis = matches[0]
    world = process.u64(action + 16)
    if not world or rtti.class_name(process, world) != ".?AVhkpWorld@@":
        raise RuntimeError("Truck action is inactive")
    table = process.read(world + 504, 16)
    if not table or len(table) != 16:
        raise RuntimeError("Cannot read the physics listener table")
    items, count, flags = struct.unpack("<QII", table)
    if not items or not 0 < count <= (flags & 0x3fffffff) <= 1024:
        raise RuntimeError("Invalid listener table")
    entries = process.read(items, count * 8)
    if not entries or len(entries) != count * 8 or listener not in struct.unpack(f"<{count}Q", entries):
        raise RuntimeError("Truck listener is absent from its physics world")
    if process.u64(truck + 1488) != chassis or process.u64(truck + 112) != listener:
        raise RuntimeError("Truck changed during registration check")
    if watch_replay:
        def sample():
            if (process.u64(reader.slot) != control or process.u64(control + 8) != selected
                    or process.u64(truck + 1488) != chassis or process.u64(truck + 112) != listener
                    or process.u64(truck + 104) != action or process.u64(action + 16) != world):
                raise RuntimeError("Receiver binding changed during replay")
            coords = process.f32(chassis + 0x1a0, 3)
            if coords is None or not all(map(math.isfinite, coords)):
                raise RuntimeError("Invalid chassis position during replay")
            return tuple(map(float, coords))

        initial = sample()
        peak = 0.0
        samples = 0
        verifier = Path(__file__).resolve().parents[1] / "tools" / "verify_motion_replay.py"
        with subprocess.Popen([sys.executable, str(verifier), str(watch_replay), "19", "20", "32"]) as run:
            try:
                while True:
                    point_now = sample()
                    samples += 1
                    peak = max(peak, math.dist(initial, point_now))
                    if run.poll() is not None:
                        break
                    time.sleep(0.02)
            finally:
                if run.poll() is None:
                    run.terminate()
            if run.returncode:
                raise RuntimeError("Standalone replay failed")
        print(f"Live chassis: {samples} samples, {peak:.5f} m maximum displacement, "
              f"{math.dist(initial, point_now):.5f} m final displacement.")
    return distance


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reader-dir", required=True, type=Path)
    parser.add_argument("--point", nargs=3, type=float, required=True)
    parser.add_argument("--radius", type=float, default=2)
    parser.add_argument("--watch-alaska-replay", type=Path,
                        help="Measure this truck while the authenticated Alaska reference replay runs")
    args = parser.parse_args()
    if not 0 < args.radius <= 8 or not all(map(math.isfinite, args.point)):
        parser.error("Expected a finite point and a radius of at most eight metres")
    sys.path.insert(0, str(args.reader_dir.resolve()))
    import paths
    import rtti
    from reader import Reader
    binary = Path(paths.game_dir()) / "Sources" / "Bin" / "SnowRunner.exe"
    with binary.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != BUILD:
            raise RuntimeError("Unverified SnowRunner build")
    reader = Reader(log=lambda message: None)
    try:
        if not reader.attach():
            raise RuntimeError(reader.status)
        distance = locate(reader, rtti, args.point, args.radius, watch_replay=args.watch_alaska_replay)
        print(f"One truck other than the local player's matched within {distance:.3f} m "
              "of the reference point. Its chassis, action and registered physics listener were verified.")
    finally:
        reader.detach()


if __name__ == "__main__":
    main()
