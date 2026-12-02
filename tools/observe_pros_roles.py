"""Sample the two creation predicates in the installed Windows PROS SDK, read-only."""
import argparse
import ctypes
from ctypes import wintypes
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import time

import pefile


SDK_DIGEST = "6139903904312820db05a6941115ffe5872d8d2a194425677cbbe2d424962614"
PREDICATES = {"server": "hydra5_server_is_created", "standalone": "hydra5_standalone_is_created"}


def game_module():
    query = """
    $ErrorActionPreference = 'Stop'
    $games = @(Get-Process -Name SnowRunner)
    if ($games.Count -ne 1) {throw 'Exactly one SnowRunner process is required'}
    $sdk = @($games[0].Modules | Where-Object ModuleName -eq 'pros.sdk.x64.dll')
    if ($sdk.Count -ne 1) {throw 'Expected one loaded PROS SDK'}
    @{id=$games[0].Id; path=$sdk[0].FileName; base=$sdk[0].BaseAddress.ToInt64()} | ConvertTo-Json
    """
    output = subprocess.check_output(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", query])
    return json.loads(output)


def layout(module, read):
    data = Path(module["path"]).read_bytes()
    if hashlib.sha256(data).hexdigest() != SDK_DIGEST:
        raise ValueError("Unknown SDK build")
    with pefile.PE(data=data, fast_load=True) as sdk:
        sdk.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_EXPORT"]])
        exports = {s.name: s.address for s in sdk.DIRECTORY_ENTRY_EXPORT.symbols}
        roots = set()
        slots = {}
        for role, name in PREDICATES.items():
            rva = exports[name.encode()]
            body = sdk.get_data(rva, 22)
            # mov rax,[rip+disp32]; test rax,rax; je null-return;
            # cmp qword ptr [rax+member],0; setne al; ret; ret.
            if (body[:3] != bytes.fromhex("488b05") or body[7:15] != bytes.fromhex("4885c07409488378")
                    or body[16:] != bytes.fromhex("000f95c0c3c3")
                    or read(module["base"] + rva, len(body)) != body):
                raise ValueError("Loaded creation predicate differs from validated implementation")
            roots.add(module["base"] + rva + 7 + struct.unpack_from("<i", body, 3)[0])
            slots[role] = body[15]
    if len(roots) != 1 or slots != {"server": 24, "standalone": 32}:
        raise ValueError("Creation predicates disagree with the reviewed SDK layout")
    return roots.pop(), slots


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, choices=range(1, 601), metavar="1..600", default=3)
    args = parser.parse_args()
    if ctypes.sizeof(ctypes.c_void_p) != 8:
        raise RuntimeError("Run the observer with 64-bit Python")
    module = game_module()
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.ReadProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                         ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x0010, False, module["id"])  # PROCESS_VM_READ only
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())

    def read(address, size):
        buffer = ctypes.create_string_buffer(size)
        count = ctypes.c_size_t()
        if not kernel.ReadProcessMemory(handle, address, buffer, size, ctypes.byref(count)):
            raise ctypes.WinError(ctypes.get_last_error())
        if count.value != size:
            raise ValueError("Incomplete read")
        return buffer.raw

    try:
        root, slots = layout(module, read)
        for sample in range(args.samples):
            context = int.from_bytes(read(root, 8), "little")
            observed = {role: bool(context and int.from_bytes(read(context + offset, 8), "little"))
                        for role, offset in slots.items()}
            if context != int.from_bytes(read(root, 8), "little"):
                raise RuntimeError("SDK context changed during the sample")
            print(json.dumps({"sample": sample + 1, "utc_ms": time.time_ns() // 1_000_000,
                              "initialized": bool(context), **observed}), flush=True)
            if sample + 1 < args.samples:
                time.sleep(1)
    finally:
        kernel.CloseHandle(handle)


if __name__ == "__main__":
    main()
