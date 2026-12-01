"""Read the local editor experiment and report what survived packing."""

import argparse
import json
import zipfile
from pathlib import Path


MAP = "level_sr_descriptor_probe"


def inspect(media: Path) -> None:
    archive_path = media / "Mods" / f"{MAP}.pak"
    packed_at = archive_path.stat().st_mtime_ns
    markers = {}
    for location in ("prebuild", "levels"):
        directory = media / location / MAP
        stem = f"sr_descriptor_probe_{location}"
        descriptor_path = directory / f"{stem}.prop"
        control_path = directory / f"{stem}.txt"
        if max(descriptor_path.stat().st_mtime_ns, control_path.stat().st_mtime_ns) >= packed_at:
            raise ValueError(f"Repack the probe after changing {location} controls")
        descriptor = json.loads(descriptor_path.read_text(encoding="utf-8"))
        if descriptor != {"SslType": "PropBlueprints", "SslValue": {"name": stem, "blueprints": []}}:
            raise ValueError(f"Unexpected descriptor in {location}")
        markers[f"{stem}.prop"] = stem
        control = control_path.read_text(encoding="utf-8").strip()
        if control != f"sr_text_control_{location}":
            raise ValueError(f"Unexpected text control in {location}")
        markers[f"{stem}.txt"] = control

    with zipfile.ZipFile(archive_path) as archive:
        names = {}
        for entry in archive.infolist():
            name = entry.filename.replace("\\", "/")
            if name in names:
                raise ValueError(f"Ambiguous archive member {name}")
            names[name] = entry
        scene = archive.read(names["[scene]/data_for_ssl.bin"])
        for expected in (b"yard_player", b"yard_replica"):
            if scene.count(expected) != 1:
                raise ValueError(f"Unexpected scene, missing unique {expected.decode()}")
        print(f"{MAP}: {len(names)} packed members, both yard IDs present")
        matches = {filename: [] for filename in markers}
        for name, entry in names.items():
            data = archive.read(entry)
            for filename, marker in markers.items():
                if any(marker.encode(encoding) in data for encoding in ("utf-8", "utf-16-le")):
                    matches[filename].append(name)
        for filename in markers:
            by_name = [name for name in names if name.rsplit("/", 1)[-1] == filename]
            print(f"{filename}: archive name={by_name}, marker in contents={matches[filename]}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("media", type=Path, help="SnowRunner editor Media directory")
    inspect(parser.parse_args().media)
