"""Select the guest start map from already resolved co-op session settings."""
import argparse
import json
from pathlib import Path
import sys


def guest_map(host_start, current, garage_status, same_region_hub):
    if not all(isinstance(level, str) and level for level in (host_start, current)):
        raise ValueError("Host start and current map are required")
    if not isinstance(garage_status, dict) or any(type(v) is not int for v in garage_status.values()):
        raise ValueError("Expected resolved integer garage statuses")
    if garage_status[current] == 2:
        return current
    if not isinstance(same_region_hub, str):
        raise ValueError("Supply the zone storage result, including an empty string for no hub")
    if same_region_hub and garage_status[same_region_hub] == 2:
        return same_region_hub
    return host_start


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export-open-garage", type=Path, metavar="COPIED_SLOT",
                        help="Export only the currently loaded map and its open garage status for replay")
    args = parser.parse_args()
    if args.export_open_garage:
        from inspect_saves import campaign_data
        path = args.export_open_garage
        save = campaign_data(path, path.read_bytes())
        current = save["lastLoadedLevel"]
        status = save["levelGarageStatuses"][current]
        if status != 2:
            parser.error("This fixture requires an open garage on the saved level")
        print(json.dumps([{"name": "retail-slot-open", "expected": current, "settings": {
            "current": current, "garage_status": {current: status}, "host_start": "fixture_fallback",
            "same_region_hub": ""}}]))
        sys.exit(0)
    # Each fixture declares the expected result independently of the selector.
    for case in json.load(sys.stdin):
        selected = guest_map(**case["settings"])
        if selected != case["expected"]:
            raise SystemExit("Unexpected guest start map")
        print(case["name"], selected)
