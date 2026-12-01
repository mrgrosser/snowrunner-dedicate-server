"""Verify the packed disposable yard against its local editor inputs."""

import argparse
import copy
import json
import os
import re
import struct
import tempfile
import zipfile
from pathlib import Path


MAP = "level_sr_center_yard"


def named_scene_record(model, instance):
    def encoded(name):
        raw = name.encode("ascii") + b"\0"
        return struct.pack("<H", len(raw)) + raw
    return encoded(model) + encoded(instance)


def inspect_stock_controls(game, media):
    """Check two publisher-authored objective/scene pairs against the local yard bindings."""
    def archive(name):
        matches = list(game.rglob(name + ".pak"))
        if len(matches) != 1:
            raise ValueError(f"Expected exactly one installed {name} archive")
        return zipfile.ZipFile(matches[0])

    with archive("initial") as package:
        cache = package.read("initial.cache_block").decode("latin1")
    stages = re.findall(r"(?ms)^([ ]+)truckDelivery[ ]*=[ ]*\[\r?\n(.*?)^\1\]", cache)
    controls = [
        ("level_us_01_03", "chevrolet_ck1500", "dropped_vechicle_2",
         "US_01_03_CAR_02_ZONE_DROP_DELIVERY", None),
        ("level_ru_13_01", "semitrailer_heavy_construction_equipment", "RU_13_CAREER_01",
         "RU_13_01_SILVER_CAREER", "RU_13_01_SUPPLY_CAREER_DELIVERY"),
    ]
    for level, model, truck, delivery, restart in controls:
        def zone(field, value):
            return (field + r'\s*=\s*\{\s*globalZoneId\s*=\s*"'
                    + re.escape(level + " || " + value) + r'"\s*__type\s*=\s*"ZoneGlobalIdentificator"')

        hits = [stage for _, stage in stages if stage.count("truckId") == 1
                and re.search(r'truckId\s*=\s*"' + re.escape(truck) + '"',stage)
                and re.search(zone("globalZoneDeliveryId", delivery),stage)
                and (restart is None or re.search(zone("alternativeRestartZoneId", restart),stage))]
        if not hits:
            raise ValueError(f"Stock delivery reference missing or changed for {model}")
        with archive(level) as package:
            scene, = [entry for entry in package.namelist() if entry.replace("\\","/").endswith("/data_for_ssl.bin")]
            data = package.read(scene)
        if data.count(named_scene_record(model,truck)) != 1:
            raise ValueError(f"Stock scene object binding missing or ambiguous for {model}")
        for locator in (delivery, restart):
            if locator and locator.encode("ascii") + b"\0" not in data:
                raise ValueError(f"Stock scene locator missing for {model}")
        print(f"{level}: matched delivery target {model} and " + ("both zone references" if restart else "delivery zone"))
    scene = (media / "levels" / MAP / "data_for_ssl.bin").read_bytes()
    if any(scene.count(named_scene_record("chevrolet_ck1500", instance)) != 1
           for instance in ("yard_player", "yard_replica")):
        raise ValueError("The two yard IDs do not resolve uniquely to compiled CK1500 placements")
    print("Local compiled scene resolves both named CK1500 placements")


def inspect(media: Path, archive: Path | None = None) -> None:
    level = media / "levels" / MAP
    with zipfile.ZipFile(archive or media / "Mods" / f"{MAP}.pak") as package:
        entries = {entry.filename.replace("\\", "/"): entry for entry in package.infolist()}
        if len(entries) != len(package.infolist()):
            raise ValueError("Duplicate normalized member names")
        scene = package.read(entries["[scene]/data_for_ssl.bin"])
        objective = package.read(entries["objective_settings.json"])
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


def build(media: Path, original: Path, output: Path, variant: str = "contract") -> None:
    """Publish a verified staging file without replacing any existing path."""
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        candidate = Path(temporary) / "candidate.pak"
        write_candidate(media, original, candidate, variant)
        if os.name == "nt":
            candidate.rename(output)  # Windows refuses an existing destination.
        else:
            os.link(candidate, output)


def write_candidate(media: Path, original: Path, output: Path, variant: str) -> None:
    level = media / "levels" / MAP
    sources = {}
    if variant in ("locators", "contract"):
        sources["[scene]/data_for_ssl.bin"] = (level / "data_for_ssl.bin").read_bytes()
    if variant == "contract":
        sources["objective_settings.json"] = (level / "objective_settings.json").read_bytes()
    metadata = ("filename", "date_time", "compress_type", "comment", "extra", "create_system",
                "create_version", "extract_version", "flag_bits", "volume", "internal_attr", "external_attr")
    with output.open("xb") as new_file:
        with zipfile.ZipFile(original) as base, zipfile.ZipFile(new_file, "w") as packed:
            names = [name.replace("\\", "/") for name in base.namelist()]
            if len(names) != len(set(names)) or not sources.keys() <= set(names):
                raise ValueError("Missing or ambiguous source members")
            packed.comment = base.comment
            for entry in base.infolist():
                # ZipInfo.filename is normalized by Python on Windows. Keep the editor's exact spelling.
                authored = copy.copy(entry)
                authored.filename = entry.orig_filename
                key = entry.filename.replace("\\", "/")
                packed.writestr(authored, sources.get(key, base.read(entry)))
        new_file.write(bytes(-new_file.tell() % 4096))
    with zipfile.ZipFile(original) as base, zipfile.ZipFile(output) as packed:
        if base.namelist() != packed.namelist() or base.comment != packed.comment or packed.testzip():
            raise ValueError("Archive entry order, ZIP comment, or checksum changed unexpectedly")
        changed = set()
        for a, b in zip(base.infolist(), packed.infolist()):
            if a.orig_filename != b.orig_filename or any(getattr(a, key) != getattr(b, key) for key in metadata):
                raise ValueError(f"Unexpected ZIP metadata change for {a.filename}")
            before, after = base.read(a), packed.read(b)
            if before != after:
                changed.add(a.filename.replace("\\", "/"))
            if after != sources.get(a.filename.replace("\\", "/"), before):
                raise ValueError(f"Unexpected payload change for {a.filename}")
        if changed != set(sources):
            raise ValueError(f"Unexpected changed members for {variant}: {sorted(changed)}")
    if variant == "control" and output.read_bytes() != original.read_bytes():
        raise ValueError("Unmodified rebuild differs from the stock editor package")
    if variant == "contract":
        inspect(media, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("media", type=Path, help="SnowRunner editor Media directory")
    parser.add_argument("--original", type=Path, help="Original stock yard PAK from its private backup")
    parser.add_argument("--output", type=Path, help="New staging file. Existing paths are refused.")
    parser.add_argument("--variant", choices=("control", "locators", "contract"), default="contract")
    parser.add_argument("--stock-controls", type=Path, metavar="GAME_DIR",
                        help="Check installed retail truck delivery controls and compiled local actor IDs")
    args = parser.parse_args()
    if (args.original is None) != (args.output is None):
        parser.error("Use --original and --output together")
    if args.stock_controls:
        if args.original or args.output:
            parser.error("Use --stock-controls separately from staging")
        inspect_stock_controls(args.stock_controls, args.media)
    elif args.original is None:
        inspect(args.media)
    else:
        build(args.media, args.original, args.output, args.variant)
