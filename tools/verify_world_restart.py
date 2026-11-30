"""Round-trip occupied garages from a copied retail campaign through two server processes."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from inspect_saves import inspect


def verify(source):
    campaigns = inspect(source)["campaigns"]
    maps, entities = {}, {}
    for campaign in campaigns:
        for occupied in campaign["garages"]:
            level = occupied["map"]
            match = re.fullmatch(r"level_(.+)_\d+", level)
            if not match:
                raise ValueError("Unrecognized map identifier")
            maps[level] = {"region": match[1], "discovery": {}}
            desc = occupied["truck"]
            # Test-local ID identifies the source slot, not an authenticated owner.
            key = "/".join([campaign["file"], level, occupied["slot"]])
            entities[key] = {"kind": "vehicle", "model": desc["type"], "owner": None,
                             "map": level, "location": "garage", "fuel": desc["fuel"],
                             "damage": {k: v for k, v in desc.items() if "damage" in k.lower()},
                             "cargo": None, "retail_descriptor": desc}
    if not entities:
        raise ValueError("Select a copied campaign with an occupied garage")
    state = {"maps": maps, "entities": entities, "players": {}, "missions": {}}
    with tempfile.TemporaryDirectory() as folder:
        command = [sys.executable, str(Path(__file__).resolve().parents[1] / "server/world_store.py"),
                   str(Path(folder) / "test.sqlite")]

        def request(payload):
            result = subprocess.run(command, input=json.dumps(payload) + "\n", text=True,
                                    capture_output=True, check=True, timeout=30)
            return json.loads(result.stdout)

        committed = request({"op": "commit", "world": "garage-verification",
                             "expected_revision": 0, "state": state})
        if committed.get("revision") != 1:
            raise RuntimeError("Retail descriptor commit failed")
        restored = request({"op": "get", "world": "garage-verification"})
        if restored.get("revision") != 1 or restored.get("state") != state:
            raise RuntimeError("World changed across process restart")
    print(f"Verified {len(entities)} occupied garage slot(s) across a full process restart")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("copied_save_directory", type=Path)
    verify(parser.parse_args().copied_save_directory)
