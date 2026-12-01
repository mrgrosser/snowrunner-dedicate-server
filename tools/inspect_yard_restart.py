"""Verify the packed disposable yard against its local editor inputs."""

import argparse
import copy
import json
import zipfile
from pathlib import Path


MAP = "level_sr_center_yard"


def inspect(media: Path, archive: Path | None = None) -> None:
    level = media / "levels" / MAP
    with zipfile.ZipFile(archive or media / "Mods" / f"{MAP}.pak") as package:
        scene = package.read("[scene]/data_for_ssl.bin")
        objective = package.read("objective_settings.json")
        if scene != (level / "data_for_ssl.bin").read_bytes():
            raise ValueError("Packed scene differs from the stock editor's current compiled scene")
        if json.loads(objective) != json.loads((level / "objective_settings.json").read_bytes()):
            raise ValueError("Packed objective settings differ from the current editor source")
    for name in ("yard_player", "yard_replica", "yard_delivery", "yard_restart_a", "yard_restart_b"):
        if scene.count(name.encode("ascii")) != 1:
            raise ValueError(f"Expected exactly one {name} in the compiled scene")
    settings = json.loads(objective)["SslValue"]["contractsSettings"]
    if len(settings) != 1:
        raise ValueError("Expected a single named contract")
    values = settings[0]["SslValue"]
    if values["name"] != "yard_replica_restart" or len(values["stages"]) != 1:
        raise ValueError("Unexpected contract name or stage count")
    deliveries = values["stages"][0]["truckDelivery"]
    if len(deliveries) != 1 or deliveries[0]["truckId"] != "yard_replica":
        raise ValueError("Expected a single delivery for the replica")
    delivery = deliveries[0]
    for field, zone in (("globalZoneDeliveryId", "yard_delivery"), ("alternativeRestartZoneId", "yard_restart_a")):
        if delivery[field]["SslValue"]["globalZoneId"] != f"{MAP} || {zone}":
            raise ValueError(f"Unexpected {field}")
    print(f"{MAP}: editor scene and objective match the package; two trucks, three locators, one replica contract")


def build(media: Path, original: Path, output: Path) -> None:
    """Create a new archive alongside a private backup or in a staging directory."""
    level = media / "levels" / MAP
    sources = {
        "[scene]/data_for_ssl.bin": (level / "data_for_ssl.bin").read_bytes(),
        "objective_settings.json": (level / "objective_settings.json").read_bytes(),
    }
    metadata = ("filename", "date_time", "compress_type", "comment", "extra", "create_system",
                "create_version", "extract_version", "flag_bits", "volume", "internal_attr", "external_attr")
    # Exclusive creation also protects the original if the two paths resolve to the same file.
    with output.open("xb") as new_file:
        with zipfile.ZipFile(original) as base, zipfile.ZipFile(new_file, "w") as packed:
            names = base.namelist()
            if len(names) != len(set(names)) or not sources.keys() <= set(names):
                raise ValueError("Missing or ambiguous source members")
            packed.comment = base.comment
            for entry in base.infolist():
                packed.writestr(copy.copy(entry), sources.get(entry.filename, base.read(entry)))
    with zipfile.ZipFile(original) as base, zipfile.ZipFile(output) as packed:
        if base.namelist() != packed.namelist() or base.comment != packed.comment or packed.testzip():
            raise ValueError("Archive entry order, ZIP comment, or checksum changed unexpectedly")
        changed = set()
        for a, b in zip(base.infolist(), packed.infolist()):
            if any(getattr(a, key) != getattr(b, key) for key in metadata):
                raise ValueError(f"Unexpected ZIP metadata change for {a.filename}")
            before, after = base.read(a), packed.read(b)
            if before != after:
                changed.add(a.filename)
            if after != sources.get(a.filename, before):
                raise ValueError(f"Unexpected payload change for {a.filename}")
        if changed != set(sources):
            raise ValueError("Expected exactly the objective and the compiled locator scene to change")
    inspect(media, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("media", type=Path, help="SnowRunner editor Media directory")
    parser.add_argument("--original", type=Path, help="Original stock yard PAK from its private backup")
    parser.add_argument("--output", type=Path, help="New staging file. Existing paths are refused.")
    args = parser.parse_args()
    if (args.original is None) != (args.output is None):
        parser.error("Use --original and --output together")
    if args.original is None:
        inspect(args.media)
    else:
        build(args.media, args.original, args.output)
