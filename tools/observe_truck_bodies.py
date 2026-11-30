"""Read development-build truck component positions during a private reference drive."""
import argparse
import csv
import math
from pathlib import Path
import sys
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reader-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seconds", type=int, default=300)
    args = parser.parse_args()
    sys.path.insert(0, str(args.reader_dir.resolve()))
    import procmem
    import rtti

    process = procmem.Proc(procmem.find_pid("SnowRunner.exe"))
    try:
        base, size = process.module_base()
        image = rtti.read_module(process, base, size)
        model_type, = [v for v, offset in rtti.vtables_for(image, base, "TRUCK_ADDON_MODEL@combine") if offset == 0]
        models = rtti.find_instances(process, model_type, max_hits=512)
        bodies = {}
        for model in models:
            body = process.u64(model + 560)
            if body and rtti.class_name(process, body) == ".?AVhkpRigidBody@@":
                bodies.setdefault(body, model)
        if not bodies:
            raise RuntimeError("No truck component bodies matched this build")
        with args.output.open("x", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(("elapsed", "component", "x", "y", "z"))
            print(f"Recording {len(bodies)} distinct truck component bodies.", flush=True)
            start = time.monotonic()
            while (elapsed := time.monotonic() - start) < args.seconds and process.alive():
                for index, (body, model) in enumerate(bodies.items()):
                    if process.u64(model) != model_type or process.u64(model + 560) != body:
                        continue
                    point = process.f32(body + 0x1A0, 3)
                    if point is not None and all(math.isfinite(v) and abs(v) < 100000 for v in point):
                        writer.writerow((round(elapsed, 3), index, *map(float, point)))
                stream.flush()
                time.sleep(0.2)
    finally:
        process.close()


if __name__ == "__main__":
    main()
