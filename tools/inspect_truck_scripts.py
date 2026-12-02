"""Inspect truck method metadata in a locally installed SnowRunner script bundle."""
import argparse
from collections import Counter
from pathlib import Path
import struct
import zipfile


METHODS = {
    "TeleportTruckToGarageEntrance", "TeleportTruckToPos", "TeleportTruckToZone",
    "DbgTeleportTruckToCursor", "OnChassisToTruckTransformUpdated",
    "SetAsRemotelyControlled", "SetChassisToTruckTransform", "ForceMoveTruckTo",
}

# Inspect the lifecycle separately from blueprint and controller operations.
LIFECYCLE = {
    "network.mr_net_entity_manager": {
        "AddNetEntityToLevelPool", "EnableSpawnAndLoadEntities", "ResolveOwnership",
        "TryGetTruckNetEntityByGUID", "UnloadAndReleaseEntitiesOwnedByUser",
    },
    "network.mr_net_truck": {
        "OnSpawned", "OnReplicated", "CheckDataAndFinishReplicationIfValid",
        "FinishReplication", "GetTokenOwnerPeerId", "SetAsRemotelyTracked",
        "OnChassisToTruckTransformUpdated", "SetChassisToTruckTransform",
        "SetAsRemotelyControlled",
    },
}


def varint(data, offset):
    result = 0
    for shift in range(0, 70, 7):
        if offset >= len(data):
            break
        value = data[offset]
        offset += 1
        result |= (value & 127) << shift
        if value < 128:
            return result, offset
    raise ValueError("Invalid metadata integer")


def fields(data):
    offset = 0
    while offset < len(data):
        tag, offset = varint(data, offset)
        kind = tag & 7
        if tag >> 3 == 0:
            raise ValueError("Invalid field number")
        if kind == 0:
            value, offset = varint(data, offset)
        else:
            if kind == 2:
                size, offset = varint(data, offset)
            elif kind in (1, 5):
                size = 8 if kind == 1 else 4
            else:
                raise ValueError("Unsupported metadata field")
            if size > len(data) - offset:
                raise ValueError("Truncated metadata field")
            value = data[offset:offset + size]
            offset += size
        yield tag >> 3, value


def modules(data):
    if data[:11] != bytes.fromhex("5333444201000200010001"):
        raise ValueError("Unrecognized bundle format")
    count, = struct.unpack_from("<I", data, 11)
    offset = 20
    names = []
    for _ in range(count):
        size, = struct.unpack_from("<I", data, offset)
        offset += 4
        if not 0 < size <= len(data) - offset:
            raise ValueError("Invalid module name length")
        names.append(data[offset:offset + size].decode())
        offset += size
    if data[offset:offset + 1] != b"\x01":
        raise ValueError("Unknown module directory")
    sizes = struct.unpack_from(f"<{count}I", data, offset + 1)
    offset += 1 + count * 4
    if offset + sum(sizes) != len(data):
        raise ValueError("Module directory does not cover bundle")
    for name, size in zip(names, sizes):
        module = data[offset:offset + size]
        offset += size
        if module[:8] != bytes.fromhex("53534c4202000200") or size < 16:
            raise ValueError(f"Invalid module header in {name}")
        length, = struct.unpack_from("<I", module, 12)
        if length != size - 16:
            raise ValueError(f"Invalid module size in {name}")
        yield name, module[16:]


def inspect_module(module, methods=METHODS):
    records = list(fields(module))
    strings = [value for number, value in records if number == 6]
    for number, value in records:
        if number == 4:
            for kind, entry in fields(value):
                if kind == 2 and strings[dict(fields(entry))[1]] == b"ForceMoveTruckTo":
                    yield "import", "ForceMoveTruckTo"
    for number, value in records:
        if number != 8:
            continue
        header = list(fields(dict(fields(value))[2]))
        method = strings[next(index for field, index in header if field == 1)].decode()
        if method in methods:
            arguments = [strings[dict(fields(arg))[1]].decode()
                         for field, arg in header if field == 2]
            record = dict(fields(value))
            if record.get(3) == 1 and 5 not in record:
                implementation = "declaration only"
            elif record.get(3) == 0 and 5 in record:
                implementation = "script body"
            else:
                raise ValueError(f"Unknown implementation record for {method}")
            yield implementation, f"{method}({', '.join(arguments)})"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial_pak", type=Path)
    parser.add_argument("--lifecycle", action="store_true",
                        help="Inspect level membership, ownership and replication method records")
    args = parser.parse_args()
    needles = [name.encode() for name in METHODS]
    with zipfile.ZipFile(args.initial_pak) as archive:
        for variant in ("release", "profile", "debug"):
            counts = Counter()
            for name, module in modules(archive.read(f"[ssl_cache]/initial_{variant}.sslbundle")):
                counts["modules"] += 1
                if args.lifecycle:
                    if name in LIFECYCLE:
                        for kind, signature in inspect_module(module, LIFECYCLE[name]):
                            if kind != "import":
                                counts[kind] += 1
                                print(f"{kind:16} {name}  {signature}")
                    continue
                if any(token in module for token in needles):
                    for kind, signature in inspect_module(module):
                        counts[kind] += 1
                        print(f"{kind:16} {name}  {signature}")
            print(variant, dict(counts))


if __name__ == "__main__":
    main()
