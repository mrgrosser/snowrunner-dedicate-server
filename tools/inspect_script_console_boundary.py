"""Compare the stock script console's actual keymap call sites across retail variants."""
import argparse
from pathlib import Path
import zipfile

from inspect_truck_pose_paths import ScriptModule, fields, modules


def global_calls(module, targets):
    slots = {slot: name for name, slot in module.globals.items() if name in targets}
    calls = set()
    for method in module.methods:
        if 5 not in method:
            continue
        name = module.strings[dict(fields(method[2]))[1]]
        ops = [(word & 255, (word - 0x80000000) >> 8)
               for kind, word in fields(method[5]) if kind == 1]
        for i in range(2, len(ops)):
            opcode, slot = ops[i]
            if opcode == 13 and slot in slots and ops[i-2] == (8, 0) and ops[i-1][0] == 4:
                calls.add((name, slots[slot]))
    return calls


def verify(data, variant):
    assets = dict(modules(data))
    keymap = ScriptModule(assets["extensions.keymap.keymap_common"])
    console = ScriptModule(assets["extensions.debug.dbg_ssl_console_window"])
    expected = {("InitDbgLogic", "CreateDbgSslConsoleWindow"),
                ("ShowConsole", "GetDbgSslConsoleWindow"),
                ("TerminateDbgLogic", "TerminateDbgSslConsoleWindow")} if variant == "debug" else set()
    calls = global_calls(keymap, {"CreateDbgSslConsoleWindow", "GetDbgSslConsoleWindow", "TerminateDbgSslConsoleWindow"})
    if calls != expected or global_calls(console, {"ExecuteScript"}) != {("ExecutePressed", "ExecuteScript")}:
        raise ValueError("Review changed console initialization or execution paths")
    invocation_modules = {name for name, raw in assets.items() if b"InvokeFunc" in raw}
    if invocation_modules != {"ssl.lib.global_engine"}:
        raise ValueError("Review possible new dynamic invocation consumer")
    reflection = ScriptModule(assets["ssl.reflection"])
    if set(reflection.members["TypeInfo"]) != {"GetName", "GetFieldIterator", "GetFieldsCount", "GetField", "GetFieldByName"}:
        raise ValueError("TypeInfo reflection surface changed")
    return len(calls)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial_pak", type=Path)
    with zipfile.ZipFile(parser.parse_args().initial_pak) as archive:
        for variant in ("release", "profile", "debug"):
            count = verify(archive.read(f"[ssl_cache]/initial_{variant}.sslbundle"), variant)
            print(f"{variant}: {count} keymap console lifecycle calls; ExecutePressed dispatch checked")
