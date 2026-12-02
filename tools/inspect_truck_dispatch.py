"""Locate method-level references to the stock move operation in licensed SSL bundles."""
import argparse
from pathlib import Path
import zipfile

from inspect_truck_scripts import fields, modules


SYMBOL = b"ForceMoveTruckTo"
EXPECTED_NODES = {
    ("blueprint_nodes.trucks.blueprint_node_truck_set_transform", "Start"),
    ("blueprint_nodes.trucks.blueprint_node_current_truck_teleport", "Teleport"),
    ("network.mr_net_truck", "OnTruckReviveAndReInit"),
}


def callers(bundle):
    result = {}
    for module_name, module in modules(bundle):
        if SYMBOL not in module:
            continue
        records = list(fields(module))
        strings = [value for number, value in records if number == 6]
        slots = set()
        for number, value in records:
            if number == 4:
                for kind, entry in fields(value):
                    if kind == 2:
                        imported = dict(fields(entry))
                        if strings[imported[1]] == SYMBOL:
                            slots.add(imported[3])
        if not slots:
            continue
        for number, value in records:
            if number != 8:
                continue
            method = dict(fields(value))
            if 5 not in method:
                continue
            words = [word for tag, word in fields(method[5]) if tag == 1]
            # Three consecutive words shared by both reference nodes: global
            # receiver, four arguments, then dispatch using this import's slot.
            sites = sum(
                (first, second) == (0x80000008, 0x80000404)
                and third & 255 == 13 and (third - 0x80000000) >> 8 in slots
                for first, second, third in zip(words, words[1:], words[2:])
            )
            if sites:
                name = strings[dict(fields(method[2]))[1]].decode()
                result[module_name, name] = sites
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial_pak", type=Path)
    args = parser.parse_args()
    baseline = None
    with zipfile.ZipFile(args.initial_pak) as archive:
        for variant in ("release", "profile", "debug"):
            found = callers(archive.read(f"[ssl_cache]/initial_{variant}.sslbundle"))
            if not EXPECTED_NODES.issubset(found):
                raise SystemExit(f"{variant}: expected blueprint dispatch controls are missing")
            if baseline is None:
                baseline = found
                for (module_name, method), count in sorted(found.items()):
                    print(f"{module_name}.{method}  {count}")
            else:
                for key, count in baseline.items():
                    if found.get(key) != count:
                        raise SystemExit(f"{variant}: release dispatch control differs in {key}")
                for (module_name, method), count in sorted(found.items()):
                    if (module_name, method) not in baseline:
                        print(f"{variant} only vs release: {module_name}.{method}  {count}")
            print(f"{variant}: {len(found)} matching methods, {sum(found.values())} sites")


if __name__ == "__main__":
    main()
