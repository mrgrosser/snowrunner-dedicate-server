"""Experimental in-memory projection for one observed Black River disposable campaign family.

The donor envelope must be independently approved by its SHA-256 before projecting
it. Structural checks here do not make arbitrary player-supplied native data safe.
The caller retains the original compressed map and controls any writes to disk.
"""
import hashlib
import json
import math
import re
import struct
import zlib
from dataclasses import dataclass

from compare_truck_motion import GUID, MATRIX, MODEL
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
_PARKED_AUX = bytes(0 if i in (13,18,23,28) else v for i,v in enumerate(_AUX))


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
    layout: str
    driver: int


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
    if not STOCK_COUNT <= count <= STOCK_COUNT + 16:
        raise ValueError("Unsupported number of Black River objects")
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
            any(data[i:i+AUX_SIZE] not in (_AUX,_PARKED_AUX) for i in range(aux_at,active_at,AUX_SIZE))):
        raise ValueError("Unrecognized per-object data or active player index")
    driver = _I32.unpack_from(data, active_at)[0]
    if driver != -1 and not STOCK_COUNT <= driver < count:
        raise ValueError("Unrecognized current player truck index")
    seed = hashlib.sha256(b"".join(h[0] for h in headers[:STOCK_COUNT])).digest()
    layout = hashlib.sha256(b"".join(b"".join(h[i] for i in (1,2,3,4))
                                      for h in headers[:STOCK_COUNT])).hexdigest()
    return _Table(data, count_at, tuple(_identity(h) for h in headers), seed, index_at, active_at,
                  layout, driver)


def extract_parked(donor_raw, donor_identity):
    """Export one actual game-authored, formerly player-controlled stock pickup."""
    table = _read(donor_raw)
    if table.driver < STOCK_COUNT or table.identities[table.driver] != donor_identity:
        raise ValueError("Donor identity does not match the saved driver pickup")
    record = _record(table, table.driver)
    return MAGIC + table.seed + record + _AUX


def project_descriptor(receiver_raw, descriptor, donor_identity):
    """Build a new compressed map in memory while retaining the receiver's driver index."""
    if len(descriptor) != ENVELOPE_SIZE or not descriptor.startswith(MAGIC):
        raise ValueError("Invalid parked descriptor envelope")
    table = _read(receiver_raw)
    if donor_identity in table.identities:
        raise ValueError("Parked vehicle identity already present")
    if len(table.identities) != STOCK_COUNT + 1 or table.driver != STOCK_COUNT:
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


# Typed v1 was observed in four game-authored saves. Each entry names a
# complete 4x4 body frame in this particular CK1500 record. No serialized
# length, offset or native record byte comes from the remote peer.
LAYOUT_V1 = "df119f0597f82f7e5688baf8b2c959ca0b5a40235899ff4f255df208d3697f29"
CONFIG_V1 = "393b38ab8f5ba12bb256cd3f2c003e539d9dd24c8f2dbf8724ecb3b78433f58e"
_EQUIPMENT = (73,112,315,355,558,595,833,857,875,893,909,917,933)
_BODIES = (1491,1572,1636,1700,1764,1828,1892,1960,2024,2216,
           2472,2792,2856,2984,3112,3496,3560,3624,3789,3998)
_ANCHOR = str(_BODIES[0] - 2 - len(MODEL))


def _record(table, index):
    end = table.index_at - (len(table.identities)-1-index)*TRUCK_SIZE
    return table.data[end-TRUCK_SIZE:end]


def _aux(table, index):
    end = table.active_at - (len(table.identities)-1-index)*AUX_SIZE
    return table.data[end-AUX_SIZE:end]


def _pose(position, orientation):
    if not all(isinstance(v, (tuple,list)) and len(v) == size and
               all(type(x) in (float,int) and math.isfinite(x) for x in v)
               for v,size in ((position,3),(orientation,9))):
        raise ValueError("Invalid typed pickup pose")
    a,b,c = (orientation[i:i+3] for i in (0,3,6))
    cross = [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]
    if (any(abs(x) >= 10000 for x in position) or any(abs(math.hypot(*r)-1) > .005 for r in (a,b,c))
            or math.dist(cross,c) > .005):
        raise ValueError("Pickup pose outside supported map or rotation range")


def _configuration(record):
    items = []
    for offset in _EQUIPMENT:
        size = struct.unpack_from("<H", record, offset-2)[0]
        if size not in range(2,129) or not re.fullmatch(rb"[A-Za-z_0-9]+\x00", record[offset:offset+size]):
            raise ValueError("Unsupported native pickup configuration")
        items.append(record[offset-2:offset+size])
    return hashlib.sha256(b"".join(items)).hexdigest()


def _body(record, offset):
    frame = MATRIX.unpack_from(record, offset)
    if frame[3:12:4] != (0,0,0) or abs(frame[15]-1) > .00001:
        raise ValueError("Invalid local pickup body matrix")
    position = frame[12:15]
    rotation = tuple(x for i in (0,4,8) for x in frame[i:i+3])
    _pose(position, rotation)
    return position, rotation


def _typed(table, index):
    record = _record(table,index)
    if table.layout != LAYOUT_V1 or _configuration(record) != CONFIG_V1:
        raise ValueError("Unsupported Black River map or CK1500 equipment")
    position, orientation = _body(record,_BODIES[0])
    for offset in _BODIES[1:]:
        body, _ = _body(record,offset)
        if math.dist(body,position) > 6:
            raise ValueError("Unsupported pickup body assembly")
    guid = _HEADER.match(record)[5][:-1].decode("ascii")
    return dict(version=1, model="chevrolet_ck1500", guid=guid, seed_sha256=table.layout,
                config_sha256=CONFIG_V1, position=list(position), orientation=list(orientation), anchor=_ANCHOR)


def publication_descriptor(raw, identity, target):
    table = _read(raw)
    if table.driver < STOCK_COUNT or table.identities[table.driver] != identity:
        raise ValueError("Only the local controlled pickup can be published")
    desc = _typed(table,table.driver)
    if (target["identity"] != identity or target["map"] != "level_us_01_01" or target["anchor"] != _ANCHOR
            or math.dist(desc["position"], target["position"]) >= .001
            or math.dist(desc["orientation"], target["orientation"]) >= .001):
        raise ValueError("Native descriptor differs from the accepted checkpoint")
    return desc


def descriptor_digest(desc):
    return hashlib.sha256(json.dumps(desc, sort_keys=True, separators=(",",":"), allow_nan=False)
                          .encode("ascii")).hexdigest()


def _new_record(table, descriptor, identity):
    if table.driver < STOCK_COUNT:
        raise ValueError("Deploy a local CK1500 to provide a trusted native template")
    template = _typed(table, table.driver)
    if (set(descriptor) != set(template) or type(descriptor["version"]) is not int
            or any(descriptor[k] != template[k] for k in ("version","model","seed_sha256","config_sha256","anchor"))
            or not isinstance(descriptor["guid"],str) or not descriptor["guid"].isascii()):
        raise ValueError("Unsupported remote parked pickup descriptor")
    guid = descriptor["guid"].encode("ascii") + b"\0"
    if not GUID.fullmatch(guid) or hashlib.sha256(guid).hexdigest()[:16] != identity:
        raise ValueError("Remote native pickup identity differs")
    target, basis = descriptor["position"], descriptor["orientation"]
    _pose(target,basis)
    buf = bytearray(_record(table,table.driver))
    first,last = _HEADER.match(buf).span(5)
    buf[first:last] = guid
    own = template["orientation"]
    def rotate(vec):
        local = [sum(vec[j]*own[k*3+j] for j in range(3)) for k in range(3)]
        return [sum(local[k]*basis[k*3+i] for k in range(3)) for i in range(3)]
    for offset in _BODIES:
        pos, rot = _body(buf,offset)
        d = rotate([p-q for p,q in zip(pos,template["position"])])
        xyz = [p+q for p,q in zip(target,d)]
        axes = [rotate(rot[i:i+3]) for i in (0,3,6)]
        _pose(xyz, [v for axis in axes for v in axis])
        MATRIX.pack_into(buf,offset,*axes[0],0,*axes[1],0,*axes[2],0,*xyz,1)
    return bytes(buf)


def local_pickups(raw):
    table = _read(raw)
    if table.layout != LAYOUT_V1:
        raise ValueError("Unsupported Black River stock map layout")
    driver = table.identities[table.driver] if table.driver >= 0 else None
    return driver, set(table.identities[STOCK_COUNT:]), set(table.identities[:STOCK_COUNT])


def rebuild_parked(raw, remove, upsert):
    """Change only mapped non-driver pickups and their counted parallel tables."""
    if not remove and not upsert:
        return raw
    table = _read(raw)
    tail = table.identities[STOCK_COUNT:]
    if (not set(remove).issubset(tail) or set(upsert) & set(table.identities[:STOCK_COUNT])
            or set(remove) & set(upsert) or table.driver >= 0 and
            table.identities[table.driver] in set(remove) | set(upsert)):
        raise ValueError("Conflicting projection affects a protected map object")
    keep = [i for i in tail if i not in remove]
    order = keep + sorted(set(upsert) - set(tail))
    if len(order) > 16:
        raise ValueError("Too many parked CK1500 records for this format")
    records = {i:_record(table, n) for n,i in enumerate(tail,STOCK_COUNT)}
    for identity, descriptor in upsert.items():
        records[identity] = _new_record(table,descriptor,identity)
    data = bytearray(table.data)
    n = len(tail)
    if table.driver >= 0:
        _I32.pack_into(data, table.active_at, STOCK_COUNT+order.index(table.identities[table.driver]))
    auxiliary = {i:_aux(table,k) for k,i in enumerate(tail,STOCK_COUNT)}
    data[table.active_at-n*AUX_SIZE:table.active_at] = b"".join(auxiliary.get(i,_AUX) for i in order)
    data[table.index_at:table.index_at+len(table.identities)*4] = _I32.pack(-1)*(STOCK_COUNT+len(order))
    data[table.index_at-n*TRUCK_SIZE:table.index_at] = b"".join(records[i] for i in order)
    _U32.pack_into(data, table.count_at, STOCK_COUNT+len(order))
    output = _U32.pack(len(data))+zlib.compress(data)+raw[-4:]
    checked = _read(output)
    if (checked.seed != table.seed or checked.identities != table.identities[:STOCK_COUNT]+tuple(order)
            or (checked.driver < 0) != (table.driver < 0)
            or checked.driver >= 0 and checked.identities[checked.driver] != table.identities[table.driver]):
        raise ValueError("Projected map did not preserve local selection or object identities")
    for identity, desc in upsert.items():
        actual = _typed(checked, checked.identities.index(identity))
        if math.dist(actual["position"], desc["position"]) >= .001 or math.dist(actual["orientation"], desc["orientation"]) >= .001:
            raise ValueError("Projected native body does not match the requested parked position")
    return output
