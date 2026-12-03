"""Report process-local chassis identities for the stock Summer Proving Grounds Add test."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "client"))
from replica_binding import BUILD, enumerate_trucks


def player_world(process, player, objects):
    for index in (1, 2, 3, 4):
        if len({row[index] for row in objects}) != len(objects):
            raise RuntimeError("Ambiguous truck graph")
    local = [action for _, truck, action, _, _ in objects if truck == player]
    if len(local) != 1:
        raise RuntimeError("Selected truck missing from physical survey")
    world = process.u64(local[0] + 16)
    if not world:
        raise RuntimeError("Selected truck has no observable physics world")
    return world


def survey(reader_dir):
    sys.path.insert(0, str(reader_dir.resolve(strict=True)))
    import paths
    import rtti
    from reader import Reader
    with (Path(paths.game_dir()) / "Sources/Bin/SnowRunner.exe").open("rb") as executable:
        if hashlib.file_digest(executable, "sha256").hexdigest() != BUILD:
            raise ValueError("Retail build differs from the surveyed build")
    reader = Reader(log=lambda _: None)
    try:
        if not reader.attach():
            raise RuntimeError(reader.status)
        process = reader.P
        controller, player, objects = enumerate_trucks(reader, rtti, reject_capped_scan=True)
        local_world = player_world(process, player, objects)
        trucks = []
        for _, truck, action, listener, chassis in objects:
            matrix = process.f32(chassis + 0x170, 16)
            if matrix is None or not all(math.isfinite(i) for i in matrix):
                raise ValueError("Invalid chassis transform")
            world = process.u64(action + 16)
            if world is None:
                raise RuntimeError("Cannot read the truck physics world")
            registered = False
            if world:
                if rtti.class_name(process, world) != ".?AVhkpWorld@@":
                    raise ValueError("Unknown physical world")
                table, count, _ = struct.unpack("<QII", process.read(world + 504, 16))
                if not table or not 0 < count < 8192:
                    raise ValueError("Invalid listener table")
                registered = listener in struct.unpack(f"<{count}Q", process.read(table, count * 8))
            if (process.u64(truck + 1488) != chassis or process.u64(truck + 104) != action
                    or process.u64(truck + 112) != listener or process.u64(action + 48) != truck
                    or process.u64(listener + 8) != action or process.u64(action + 16) != world):
                raise RuntimeError("Truck graph changed during survey")
            key = struct.pack("<QQQQ", process.pid, truck, chassis, listener)
            trucks.append(dict(identity=hashlib.sha256(key).hexdigest()[:24], player=truck == player,
                registered=registered, in_player_world=world == local_world, xyz=list(map(float,matrix[12:15])),
                basis=[float(matrix[i+j]) for i in (0,4,8) for j in range(3)]))
        if process.u64(reader.slot) != controller or process.u64(controller + 8) != player:
            raise RuntimeError("Player changed during survey")
        if not any(row["player"] and row["registered"] and row["in_player_world"] for row in trucks):
            raise RuntimeError("Selected truck lacks a verified listener in its original physics world")
        return dict(pid=process.pid, timestamp_ms=time.time_ns() // 1_000_000, trucks=trucks)
    finally:
        reader.detach()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reader-dir", required=True, type=Path)
    print(json.dumps(survey(parser.parse_args().reader_dir)))
