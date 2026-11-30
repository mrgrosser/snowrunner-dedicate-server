"""Fetch and apply a server parking target to an explicitly selected test slot."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from join_world import fetch_checkpoint

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from parked_truck import body_frames, candidates, orientation_at, translate


def inspect_restore(path, kit, target):
    current = path.read_bytes()
    identity, anchor, position = target["identity"], target["anchor"], target["position"]
    def distance(raw):
        frames = candidates(raw).get(identity, {})
        if anchor not in frames:
            return "truck or anchor absent"
        message = f"{math.dist(frames[anchor], position):.2f} m from reserved position"
        if "orientation" in target:
            basis = orientation_at(raw, identity, anchor)
            trace = sum(x*y for x,y in zip(basis, target["orientation"]))
            angle = math.degrees(math.acos(max(-1, min(1, (trace-1)/2))))
            message += f", {angle:.2f} degrees from reserved orientation"
        return message
    print("Current slot:", distance(current))
    backups = sorted((kit / "local-backups").glob(path.name + "-*.bak"),
                     key=lambda file: file.stat().st_mtime_ns, reverse=True)
    print("Pre-apply map backups:", len(backups))
    for index, backup in enumerate(backups[:3], 1):
        raw = backup.read_bytes()
        print(f"Backup {index}:", distance(raw))
        if hashlib.sha256(raw).hexdigest() != backup.name.split("-")[-1][:-4]:
            print("Backup checksum mismatch")
            continue
        try:
            reconstructed, _ = translate(raw, identity, anchor, position, target.get("orientation"))
        except (ValueError, KeyError) as exc:
            print("Cannot reconstruct the prepared map:", str(exc))
            continue
        print("Current bytes match pre-apply backup:", current == raw)
        print("Current bytes match prepared map:", current == reconstructed)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--kit", type=Path, default=Path.cwd())
    p.add_argument("--development-remote", type=Path)
    p.add_argument("--reserve", metavar="TRUCK", help="Reserve the position captured before the controlled drive")
    p.add_argument("--inspect", action="store_true", help="Compare the saved map and pre-apply backups without changing them")
    p.add_argument("--capture-pose", metavar="TRUCK", help="Reserve this truck's current position and orientation")
    p.add_argument("--pose", action="store_true", help="Use the stored full pose")
    args = p.parse_args()
    if args.reserve:
        frames = json.loads((args.kit / "truck-motion-baseline.json").read_text())[args.reserve]
        anchor = body_frames(frames)[0]
        target = {"identity": args.reserve, "anchor": anchor, "position": frames[anchor], "map": "level_us_01_01"}
        response = json.loads(fetch_checkpoint(args.kit, "parking", json.dumps(target)))
        print(f"Parking position reserved at revision {response['revision']}.")
        return
    if not args.inspect and b"snowrunner.exe" in subprocess.check_output(["tasklist", "/fi", "imagename eq SnowRunner.exe"]).lower():
        p.error("Close the game before restoring a truck")
    if args.development_remote:
        path = args.development_remote / "1_sts_level_us_01_01.cfg"
    else:
        remote = Path((args.kit / "reserved-slot-three.txt").read_text(encoding="utf-8-sig").strip())
        path = remote / "2_sts_level_us_01_01.cfg"
    if args.capture_pose:
        raw = path.read_bytes()
        identity = args.capture_pose
        frames = candidates(raw)[identity]
        anchor = body_frames(frames)[0]
        target = {"identity": identity, "map": "level_us_01_01", "anchor": anchor,
                  "position": frames[anchor], "orientation": orientation_at(raw, identity, anchor)}
        record = json.loads(fetch_checkpoint(args.kit, "pose", json.dumps(target)))
        print(f"Captured position and orientation at revision {record['revision']}.")
        return
    record = json.loads(fetch_checkpoint(args.kit, "pose" if args.pose else "parking"))
    target = record["target"]
    if target["map"] != "level_us_01_01":
        p.error("Expected Black River parking target")
    if args.inspect:
        print(f"Server revision {record['revision']}, truck {target['identity']}, anchor {target['anchor']}.")
        inspect_restore(path, args.kit, target)
        return
    raw = path.read_bytes()
    new, count = translate(raw, target["identity"], target["anchor"], target["position"], target.get("orientation"))
    backup = args.kit / "local-backups" / (path.name + "-" + hashlib.sha256(raw).hexdigest() + ".bak")
    backup.parent.mkdir(exist_ok=True)
    if not backup.exists():
        with backup.open("xb") as f:
            f.write(raw)
    if backup.read_bytes() != raw:
        raise ValueError("Backup verification failed")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        f.write(new)
    try:
        if raw != path.read_bytes():
            raise ValueError("Map changed during preparation")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    print(f"Applied parking target from revision {record['revision']} to {count} candidate frames.")


if __name__ == "__main__":
    main()
