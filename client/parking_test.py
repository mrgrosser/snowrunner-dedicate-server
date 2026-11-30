"""Fetch and apply a server parking target to an explicitly selected test slot."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from join_world import fetch_checkpoint

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from parked_truck import body_frames, translate


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--kit", type=Path, default=Path.cwd())
    p.add_argument("--development-remote", type=Path)
    p.add_argument("--reserve", metavar="TRUCK", help="Reserve the position captured before the controlled drive")
    args = p.parse_args()
    if args.reserve:
        frames = json.loads((args.kit / "truck-motion-baseline.json").read_text())[args.reserve]
        anchor = body_frames(frames)[0]
        target = {"identity": args.reserve, "anchor": anchor, "position": frames[anchor], "map": "level_us_01_01"}
        response = json.loads(fetch_checkpoint(args.kit, "parking", json.dumps(target)))
        print(f"Parking position reserved at revision {response['revision']}.")
        return
    if b"snowrunner.exe" in subprocess.check_output(["tasklist", "/fi", "imagename eq SnowRunner.exe"]).lower():
        p.error("Close the game before restoring a truck")
    if args.development_remote:
        path = args.development_remote / "1_sts_level_us_01_01.cfg"
    else:
        remote = Path((args.kit / "reserved-slot-three.txt").read_text(encoding="utf-8-sig").strip())
        path = remote / "2_sts_level_us_01_01.cfg"
    record = json.loads(fetch_checkpoint(args.kit, "parking"))
    target = record["target"]
    if target["map"] != "level_us_01_01":
        p.error("Expected Black River parking target")
    raw = path.read_bytes()
    new, count = translate(raw, target["identity"], target["anchor"], target["position"])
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
