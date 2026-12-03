"""Mark an operator-observed transition on the receiver running the capture."""
import argparse
import os
from pathlib import Path

from capture_retail_lifecycle import PHASES


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase_file", type=Path)
    parser.add_argument("phase", choices=PHASES)
    args = parser.parse_args()
    # Open an existing file only. Markers entered before capture would have no time reference.
    with os.fdopen(os.open(args.phase_file, os.O_WRONLY | os.O_APPEND), "wb") as output:
        output.write((args.phase + "\n").encode("ascii"))
