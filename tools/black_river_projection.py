"""Experimental in-memory projection for one observed Black River disposable campaign family.

The donor envelope must be independently approved by its SHA-256 before projecting
it. Structural checks here do not make arbitrary player-supplied native data safe.
The caller retains the original compressed map and controls any writes to disk.
"""
import hashlib
import re
import struct
import zlib
from dataclasses import dataclass

from compare_truck_motion import GUID, MODEL
from inspect_saves import decode_map


MAGIC = b"SRBRPK1\0"
STOCK_COUNT = 24
TRUCK_SIZE = 4468
AUX_SIZE = 131
ENVELOPE_SIZE = len(MAGIC) + 32 + TRUCK_SIZE + AUX_SIZE
_U32 = struct.Struct("<I")
_I32 = struct.Struct("<i")
_HEADER = re.compile(
    rb"([\x01-\x80]\x00)([a-zA-Z0-9_.-]{1,127}\x00)"
    rb"([\x01-\x80]\x00)([a-zA-Z0-9_.-]{0,127}\x00)\x27\x00(" + GUID.pattern + rb")"
)
_SCENERY = b"\x12\x00concrete_block_04\x00\x20\x00landmarks/concrete_block_04_lmk\x00"
# Observed on four ordinary deployments. Fail closed on a different attachment
# layout, towing relationship, mission record or unobserved auxiliary format.
_AUX = bytes(5 if i == 0 else int(i in (8, 13, 18, 23, 28, 49, 57, 78, 86))
             for i in range(AUX_SIZE))


def _identity(header):
    return hashlib.sha256(header[5]).hexdigest()[:16]


def _pickup(header):
    return (header is not None and header[1] == b"\x11\x00" and header[2] == MODEL
            and header[3] == b"\x01\x00" and header[4] == b"\x00")


@dataclass(frozen=True)
class _Table:
    data: bytes
    count_at: int
    identities: tuple
    seed: bytes
    index_at: int
    active_at: int


def _read(raw):
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError("Black River map exceeds lab size limit")
    data = decode_map(raw, limit=2 * 1024 * 1024)
    if len(data) < 4 or data[:4] != raw[-4:]:
        raise ValueError("Unrecognized map trailer")
    marker = data.find(_SCENERY)
    if marker < 24 or data.find(_SCENERY, marker + 1) >= 0:
        raise ValueError("Missing Black River scenery boundary")
    headers = list(_HEADER.finditer(data, 0, marker))
    count = len(headers)
    if count not in (STOCK_COUNT + 1, STOCK_COUNT + 2):
        raise ValueError("Expected the witnessed stock objects and one or two pickups")
    if len(GUID.findall(data[:marker])) != count or len(set(h[5] for h in headers)) != count:
        raise ValueError("Ambiguous object GUIDs")
    if any(int.from_bytes(h[1], "little") != len(h[2]) or
           int.from_bytes(h[3], "little") != len(h[4]) for h in headers):
        raise ValueError("Invalid counted object header")
    count_at = headers[0].start() - _U32.size
    if (count_at < 0 or _U32.unpack_from(data, count_at)[0] != count or
            headers[0][2] != b"trailer_service_2\0" or
            headers[STOCK_COUNT-1][2] != b"chevrolet_kodiakc70\0" or
            sum(h[2] == MODEL and h[4] == b"FARMER_TRUCK_02\0" for h in headers[:STOCK_COUNT]) != 1):
        raise ValueError("Unexpected stock object table")
    indices = list(re.finditer(b"\xff{48,}", data[:marker]))
    if len(indices) != 1 or len(indices[0][0]) != _I32.size * count:
        raise ValueError("Unsupported object index table")
    index_at = indices[0].start()
    owner_headers = headers[STOCK_COUNT:]
    for n, header in enumerate(reversed(owner_headers), 1):
        if not _pickup(header) or index_at - header.start() != n * TRUCK_SIZE:
            raise ValueError("Unrecognized deployed CK1500 record")
    # In this seed, stock auxiliary state occupies 3248 bytes. One 131-byte
    # element per fresh pickup precedes the current player vehicle index.
    active_at = marker - 22
    aux_at = indices[0].end() + 3248
    if (active_at - aux_at != AUX_SIZE * len(owner_headers) or
            data[aux_at:active_at] != _AUX * len(owner_headers) or
            _I32.unpack_from(data, active_at)[0] != STOCK_COUNT):
        raise ValueError("Unrecognized per-object data or active player index")
    seed = hashlib.sha256(b"".join(h[0] for h in headers[:STOCK_COUNT])).digest()
    return _Table(data, count_at, tuple(_identity(h) for h in headers), seed, index_at, active_at)


def extract_parked(donor_raw, donor_identity):
    """Export one actual game-authored, formerly player-controlled stock pickup."""
    table = _read(donor_raw)
    if len(table.identities) != STOCK_COUNT + 1 or table.identities[-1] != donor_identity:
        raise ValueError("Donor identity does not match the saved driver pickup")
    record = table.data[table.index_at - TRUCK_SIZE:table.index_at]
    aux = table.data[table.active_at - AUX_SIZE:table.active_at]
    return MAGIC + table.seed + record + aux


def project_descriptor(receiver_raw, descriptor, donor_identity):
    """Build a new compressed map in memory while retaining the receiver's driver index."""
    if len(descriptor) != ENVELOPE_SIZE or not descriptor.startswith(MAGIC):
        raise ValueError("Invalid parked descriptor envelope")
    table = _read(receiver_raw)
    if donor_identity in table.identities:
        raise ValueError("Parked vehicle identity already present")
    if len(table.identities) != STOCK_COUNT + 1:
        raise ValueError("Receiver already contains a second deployed pickup")
    record_at = len(MAGIC) + 32
    if descriptor[len(MAGIC):record_at] != table.seed:
        raise ValueError("Donor and receiver have different stock object identities")
    record, aux = descriptor[record_at:-AUX_SIZE], descriptor[-AUX_SIZE:]
    header = _HEADER.match(record)
    if (not _pickup(header) or _identity(header) != donor_identity or
            len(GUID.findall(record)) != 1 or aux != _AUX):
        raise ValueError("Invalid untagged pickup identity or auxiliary record")
    data = table.data
    # Insert from back to front; offsets are all in the untouched receiver.
    projected = bytearray(data)
    projected[table.active_at:table.active_at] = aux
    index_end = table.index_at + len(table.identities) * _I32.size
    projected[index_end:index_end] = _I32.pack(-1)
    projected[table.index_at:table.index_at] = record
    _U32.pack_into(projected, table.count_at, len(table.identities) + 1)
    raw = _U32.pack(len(projected)) + zlib.compress(projected) + receiver_raw[-4:]
    readback = _read(raw)
    if readback.identities != table.identities + (donor_identity,) or readback.seed != table.seed:
        raise ValueError("Projected truck list failed independent readback")
    return raw


def project_parked(receiver_raw, donor_raw, donor_identity):
    return project_descriptor(receiver_raw, extract_parked(donor_raw, donor_identity), donor_identity)
