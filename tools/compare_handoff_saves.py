"""Compare two private Black River map copies. Output contains only aggregate evidence."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import sys
import zlib

from black_river_projection import local_pickups
from compare_truck_motion import candidates
from parked_truck import body_frames


FLEETSTAR = b"international_fleetstar_f2070a\0"


class Unverified(ValueError):
    """A fixed diagnostic safe to print alongside the aggregate result."""


def _anchors(before, after, identity):
    if identity not in before or identity not in after:
        raise Unverified("vehicle_identity_missing")
    first, second = before[identity], after[identity]
    old, new = body_frames(first), body_frames(second)
    # Optional fields can shift the group as a whole. Require all dominant-body
    # translations to retain their relative record offsets before matching them.
    if ([int(k) - int(old[0]) for k in old] != [int(k) - int(new[0]) for k in new]):
        raise Unverified("body_layout_changed")
    return first[old[0]], second[new[0]], len(old)


def compare(prepared, gameplay, ledger, receipt=None):
    old_hash = hashlib.sha256(prepared).hexdigest()
    new_hash = hashlib.sha256(gameplay).hexdigest()
    if ledger["mapSha256"] != old_hash:
        raise Unverified("prepared_map_ledger_mismatch")
    scope = ledger["scope"]
    slot = scope["slot"]
    if (type(slot) is not int or not 1 <= slot <= 4 or scope["level"] != "level_us_01_01"
            or not scope["world"] or len(ledger["vehicles"]) != 1):
        raise Unverified("ambiguous_projection_scope")
    if receipt is not None:
        name = (str(slot-1) + "_" if slot > 1 else "") + "sts_level_us_01_01.cfg"
        if (receipt["managed"].get(name) != old_hash or receipt["captured"].get(name) != new_hash):
            raise Unverified("gameplay_receipt_map_mismatch")
    row, = ledger["vehicles"]
    own, deployed, stock = local_pickups(prepared)
    guest = row["local_identity"]
    if (row["level"] != scope["level"] or row["world"] != scope["world"]
            or not all(isinstance(s, str) and re.fullmatch("[a-f0-9]{32}", s)
                       for s in (row["owner_id"], row["vehicle_id"], ledger["owner_id"]))
            or row["owner_id"] == ledger["owner_id"] or row["identity"] != guest or not own
            or own == guest or deployed != {own, guest}):
        raise Unverified("ambiguous_prepared_vehicle_roles")
    pairs = [candidates(raw) for raw in (prepared, gameplay)]
    guest_start, guest_end, guest_count = _anchors(*pairs, guest)
    own_start, own_end, own_count = _anchors(*pairs, own)
    position = row["position"]
    if (not isinstance(position, list) or len(position) != 3
            or not all(type(n) in (int, float) and math.isfinite(n) for n in position)
            or math.dist(guest_start, position) > .01):
        raise Unverified("prepared_vehicle_position_ledger_mismatch")
    fleet = [candidates(raw, model=FLEETSTAR) for raw in (prepared, gameplay)]
    if len(fleet[0]) != 1 or fleet[0].keys() != fleet[1].keys():
        raise Unverified("ambiguous_fleetstar_identity")
    fleet_id, = fleet[0]
    if fleet_id not in stock or fleet_id in deployed:
        raise Unverified("fleetstar_outside_prepared_stock")
    fleet_start, fleet_end, fleet_count = _anchors(*fleet, fleet_id)
    measurements = dict(foreign_displacement=(guest_start, guest_end),
                        initial_driver_displacement=(own_start, own_end),
                        fleetstar_displacement=(fleet_start, fleet_end),
                        foreign_to_fleetstar_before=(guest_start, fleet_start),
                        foreign_to_fleetstar_after=(guest_end, fleet_end),
                        initial_driver_to_fleetstar_after=(own_end, fleet_end))
    return dict(comparison="saved_identity_and_body_anchors_matched",
                receipt_map_hashes="matched" if receipt is not None else "not_supplied",
                retained_truck_identities=3,
                matched_body_transforms=dict(foreign=guest_count, initial_driver=own_count, fleetstar=fleet_count),
                distances_m={k: round(math.dist(*points), 3) for k, points in measurements.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prepared_map", type=Path)
    parser.add_argument("post_gameplay_map", type=Path)
    parser.add_argument("projection_ledger", type=Path)
    parser.add_argument("--receipt", type=Path, help="Optional private managed-slot return receipt")
    args = parser.parse_args()
    try:
        result = compare(args.prepared_map.read_bytes(), args.post_gameplay_map.read_bytes(),
                         json.loads(args.projection_ledger.read_bytes()),
                         json.loads(args.receipt.read_bytes()) if args.receipt else None)
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError,
            struct.error, zlib.error) as exc:
        reason = str(exc) if isinstance(exc, Unverified) else "unreadable_or_unsupported_input"
        print(json.dumps(dict(comparison="unverified", reason=reason)))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
