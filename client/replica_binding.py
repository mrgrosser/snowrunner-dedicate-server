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


def enumerate_trucks(reader, rtti, *, reject_capped_scan=False):
    process = reader.P
    base, size = process.module_base()
    image = rtti.read_module(process, base, size)
    listener_type, = [vt for vt, offset in rtti.vtables_for(
        image, base, "combineTruckPostSimulationListener@combine") if offset == 0]
    control = process.u64(reader.slot)
    if not control or process.u64(control) != reader.tc_vt:
        raise RuntimeError("Cannot identify the local player controller")
    selected = process.u64(control + 8)
    if not selected:
        raise RuntimeError("Cannot read the local player truck")
    matches = []
    listeners = rtti.find_instances(process, listener_type, max_hits=512)
    if reject_capped_scan:
        listeners = list(listeners)
        if len(listeners) >= 512:
            raise RuntimeError("Listener candidate scan reached its limit")
    for listener in listeners:
        action = process.u64(listener + 8)
        if not action or rtti.class_name(process, action) != ".?AVcombineTruckAction@combine@@":
            continue
        truck = process.u64(action + 48)
        if not truck:
            continue
        if process.u64(truck + 104) != action or process.u64(truck + 112) != listener:
            continue
        model, chassis = process.u64(truck + 96), process.u64(truck + 1488)
        if not model or rtti.class_name(process, model) != ".?AVTRUCK_ADDON_MODEL@combine@@":
            continue
        if not chassis or rtti.class_name(process, chassis) != ".?AVhkpRigidBody@@":
            continue
        position = process.f32(chassis + 0x1a0, 3)
        if position is None or not all(map(math.isfinite, position)):
            continue
        matches.append((position, truck, action, listener, chassis))
    if process.u64(reader.slot) != control or process.u64(control + 8) != selected:
        raise RuntimeError("Local player changed trucks during selection")
    return control, selected, matches


def survey(reader, rtti):
    process = reader.P
    _, selected, trucks = enumerate_trucks(reader, rtti)
    local_position, = [position for position, truck, *_ in trucks if truck == selected]
    for position, truck, action, _, chassis in trucks:
        role = "player" if truck == selected else "separate"
        forward = process.f32(chassis + 0x170, 3)
        world = process.u64(action + 16)
        world_state = ("absent" if world == 0 else "verified" if world and
                       rtti.class_name(process, world) == ".?AVhkpWorld@@" else "unknown")
        print(f"{role} xyz={tuple(position)} basis_x={forward} "
              f"distance={math.dist(local_position, position):.3f} m action_world={world_state}")


def bind_yard_pair(reader, rtti, baseline):
    """Identify the two centred-yard chassis and return their lifetime-checked sampler."""
    process = reader.P
    control, selected, trucks = enumerate_trucks(reader, rtti)
    if len(trucks) != 2:
        raise RuntimeError("Expected exactly two trucks in the development yard")
    player, = [row for row in trucks if row[1] == selected]
    targets = [row for row in trucks if row[1] != selected
               and math.dist(row[0], baseline) <= 0.25]
    if len(targets) != 1:
        raise RuntimeError("Expected one non-player chassis at the supplied yard baseline")
    target = targets[0]
    if math.dist(player[0], target[0]) < 3:
        raise RuntimeError("Insufficient separation between the trucks")
    bindings = []
    for _, truck, action, listener, chassis in (player, target):
        world = process.u64(action + 16)
        if not world or rtti.class_name(process, world) != ".?AVhkpWorld@@":
            raise RuntimeError("Both trucks require an active physics world")
        bindings.append((truck, action, listener, chassis, world))
    if bindings[0][-1] != bindings[1][-1]:
        raise RuntimeError("Trucks belong to different physics worlds")

    def sample():
        if process.u64(reader.slot) != control or process.u64(control + 8) != selected:
            raise RuntimeError("Player binding changed during observation")
        result = []
        for truck, action, listener, chassis, world in bindings:
            if (process.u64(truck + 1488) != chassis or process.u64(truck + 104) != action
                    or process.u64(truck + 112) != listener or process.u64(listener + 8) != action
                    or process.u64(action + 48) != truck or process.u64(action + 16) != world):
                raise RuntimeError("Chassis binding changed during observation")
            coords = process.f32(chassis + 0x1a0, 3)
            if coords is None or not all(map(math.isfinite, coords)):
                raise RuntimeError("Invalid live chassis coordinates")
            result.append(tuple(map(float, coords)))
        return result

    return sample


def watch_yard(reader, rtti, baseline, seconds):
    """Measure the two existing chassis. A positive result is positional evidence only."""
    from yard_readback import measure

    sample = bind_yard_pair(reader, rtti, baseline)

    def samples(duration):
        start = time.monotonic()
        while True:
            positions = sample()
            now = time.monotonic() - start
            yield now, *positions
            if now >= duration:
                break
            time.sleep(0.05)

    rest = list(samples(1))
    for _, observed_player, observed_target in rest:
        if max(math.dist(observed_player, rest[0][1]),
               math.dist(observed_target, rest[0][2])) > 0.02:
            raise RuntimeError("Starting trucks did not settle")
    _, start_player, start_target = rest[-1]
    print(f"Observer armed: player={start_player} replica={start_target}", flush=True)
    result = measure(start_player, start_target, samples(seconds))
    print(result, flush=True)
    return result["position_check"]


def locate(reader, rtti, point, radius, *, watch_replay=None):
    process = reader.P
    control, selected, trucks = enumerate_trucks(reader, rtti)
    matches = []
    for position, truck, action, listener, chassis in trucks:
        distance = math.dist(point, position)
        if truck != selected and distance <= radius:
            matches.append((distance, truck, action, listener, chassis))
    if len(matches) != 1:
        raise RuntimeError(f"Expected one matching truck, found {len(matches)}")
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
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--point", nargs=3, type=float)
    mode.add_argument("--survey", action="store_true", help="List parked trucks and action-world membership")
    mode.add_argument("--watch-yard", nargs=3, type=float, metavar=("X", "Y", "Z"),
                      help="Observe a one-metre +X move from this replica baseline")
    parser.add_argument("--seconds", type=float, default=10, help="Yard observation window (3–120 seconds)")
    parser.add_argument("--radius", type=float, default=2)
    parser.add_argument("--watch-alaska-replay", type=Path,
                        help="Measure this truck while the authenticated Alaska reference replay runs")
    args = parser.parse_args()
    if not args.point and args.watch_alaska_replay:
        parser.error("Replay measurement requires --point")
    if not 0 < args.radius <= 8 or not all(map(math.isfinite, args.point or ())):
        parser.error("Expected a finite point and a radius of at most eight metres")
    if not 3 <= args.seconds <= 120 or not all(map(math.isfinite, args.watch_yard or ())):
        parser.error("Expected finite yard coordinates and an observation window of 3–120 seconds")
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
        if args.survey:
            survey(reader, rtti)
            return
        if args.watch_yard:
            if not watch_yard(reader, rtti, args.watch_yard, args.seconds):
                raise SystemExit(1)
            return
        distance = locate(reader, rtti, args.point, args.radius, watch_replay=args.watch_alaska_replay)
        print(f"One truck other than the local player's matched within {distance:.3f} m "
              "of the reference point. Its chassis, action and registered physics listener were verified.")
    finally:
        reader.detach()


if __name__ == "__main__":
    main()
