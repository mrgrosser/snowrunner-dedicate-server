"""Verify selected replication RTTI from disk and optionally from the running retail image."""
import argparse
import hashlib
from pathlib import Path
import struct
import sys

import pefile


BUILD = "d46623b23808d19a40f7ebeec15332d11f97317637ec4d4e072a501bc78a77c8"
TYPE = b".?AVNetProtocolReplication@@\0"
BASES = [
    TYPE[:-1], b".?AUnetNODE_GAME_PROTOCOL@@", b".?AUINetProtocol@@",
    b".?AV?$dsREF_COUNT@UINetProtocol@@VdsREF_COUNT_POLICY_HEAP_ONLY@@@@",
    b".?AVdsREF_COUNT_POLICY_HEAP_ONLY@@",
]


def occurrences(data, needle):
    offset = data.find(needle)
    while offset >= 0:
        yield offset
        offset = data.find(needle, offset + 1)


def locate(image, data):
    names = list(occurrences(data, TYPE))
    if len(names) != 1:
        raise ValueError("Expected unique native replication type")
    descriptor = image.get_rva_from_offset(names[0] - 16)
    rva = image.get_rva_from_offset
    offset = image.get_offset_from_rva
    locators = []
    for match in occurrences(data, struct.pack("<I", descriptor)):
        if match < 12 or match + 12 > len(data):
            continue
        start = match - 12
        sig, subobject, _, _, hierarchy, self_rva = struct.unpack_from("<6I", data, start)
        if sig == 1 and subobject == 0 and self_rva == rva(start):
            locators.append((self_rva, hierarchy))
    if len(locators) != 1:
        raise ValueError("Expected a unique primary complete-object locator")
    locator, hierarchy = locators[0]
    _, _, count, array_rva = struct.unpack_from("<4I", data, offset(hierarchy))
    if count != len(BASES):
        raise ValueError("Unexpected base-class count")
    bases = []
    for base in struct.unpack_from(f"<{count}I", data, offset(array_rva)):
        type_rva, = struct.unpack_from("<I", data, offset(base))
        begin = offset(type_rva) + 16
        bases.append(data[begin:data.index(0, begin, begin + 160)])
    if bases != BASES:
        raise ValueError("Unexpected native class hierarchy")
    preferred = image.OPTIONAL_HEADER.ImageBase
    candidates = []
    for match in occurrences(data, struct.pack("<Q", preferred + locator)):
        vtable = rva(match + 8)
        first, = struct.unpack_from("<Q", data, match + 8)
        section = image.get_section_by_rva(first - preferred)
        if section and section.Characteristics & 0x20000000:
            candidates.append((vtable, first - preferred))
    if len(candidates) != 1:
        raise ValueError("Missing unique vtable with executable first entry")
    vtable, first_function = candidates[0]
    writable_sections = [s for s in image.sections if s.Characteristics & 0x80000000]
    direct_objects = sum(s.get_data().count(struct.pack("<Q", preferred + vtable)) for s in writable_sections)
    return descriptor, locator, vtable, first_function, direct_objects


def verify_loaded(reader_directory, expected_path, shape, image_size):
    import ctypes
    from ctypes import wintypes

    sys.path.insert(0, str(reader_directory.resolve()))
    import procmem
    pid = procmem.find_pid()
    if not pid:
        raise ValueError("SnowRunner is not running")
    process = procmem.Proc(pid)
    try:
        name = ctypes.create_unicode_buffer(32768)
        length = wintypes.DWORD(len(name))
        if not procmem.k32.QueryFullProcessImageNameW(process.h, 0, name, ctypes.byref(length)):
            raise ctypes.WinError()
        base, size = process.module_base()
        if not Path(name.value).samefile(expected_path) or not base or size != image_size:
            raise ValueError("Running executable differs from the checked file")
        descriptor, locator, vtable, first_function, _ = shape
        if (process.read(base + descriptor + 16, len(TYPE)) != TYPE
                or process.u64(base + vtable - 8) != base + locator
                or process.u64(base + vtable) != base + first_function):
            raise ValueError("Loaded replication metadata differed from the build")
        print("Loaded image matches the type name, primary locator and executable vtable entry.")
    finally:
        process.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--reader-dir", type=Path, help="Directory containing the existing read-only procmem reader")
    args = parser.parse_args()
    data = args.executable.read_bytes()
    if hashlib.sha256(data).hexdigest() != BUILD:
        raise ValueError("Unsupported retail build")
    with pefile.PE(data=data, fast_load=True) as image:
        shape = locate(image, data)
        print(f"Primary RTTI and {len(BASES)} hierarchy entries verified. On-disk writable vtable literals: {shape[-1]}.")
        if args.reader_dir:
            verify_loaded(args.reader_dir, args.executable, shape, image.OPTIONAL_HEADER.SizeOfImage)


if __name__ == "__main__":
    main()
