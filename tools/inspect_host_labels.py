"""Find direct references to the retail hosting labels in a local x64 PE."""
import argparse
import json
import re
import struct
from pathlib import Path

import capstone
import pefile


def inspect(path):
    data = path.read_bytes()
    image = pefile.PE(data=data, fast_load=True)
    section = next(s for s in image.sections if s.Name.rstrip(b'\0') == b'.text')
    code = section.get_data()
    decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    labels = ('Multiplayer.IsDedicatedServer', 'Debug.IsDedicatedServerDll', '+connect_lobby')
    targets = {}
    for label in labels:
        for match in re.finditer(re.escape(label.encode() + b'\0'), data):
            targets[image.get_rva_from_offset(match.start())] = label
    # Config descriptors can hold a relocated pointer to the label. Follow one
    # such indirection as well as direct instructions.
    results = {label: {'descriptor_candidates': [], 'references': []} for label in labels}
    for rva, label in list(targets.items()):
        pointer = struct.pack('<Q', image.OPTIONAL_HEADER.ImageBase + rva)
        for match in re.finditer(re.escape(pointer), data):
            slot = image.get_rva_from_offset(match.start())
            results[label]['descriptor_candidates'].append(hex(slot))
            targets[slot] = label
    # x64 LEA reg,[RIP+disp32]. Other ways of referencing a string are possible.
    for match in re.finditer(rb'[\x48\x4c]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d]', code):
        offset = match.start()
        rva = section.VirtualAddress + offset
        label = targets.get(rva + 7 + struct.unpack_from('<i', code, offset + 3)[0])
        if label:
            following = list(decoder.disasm(code[offset:offset+96], rva, count=12))
            calls = [ins.op_str for ins in following if ins.mnemonic == 'call']
            results[label]['references'].append({'reference_rva': hex(rva), 'nearby_calls': calls})
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('executable', type=Path)
    print(json.dumps(inspect(parser.parse_args().executable), indent=2))
