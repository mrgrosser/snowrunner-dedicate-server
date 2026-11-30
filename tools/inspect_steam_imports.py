"""List Steam functions statically imported by the installed game executable."""
import argparse
import json
from pathlib import Path

import pefile


def steam_imports(executable):
    directories = ("IMAGE_DIRECTORY_ENTRY_IMPORT", "IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT")
    with pefile.PE(str(executable), fast_load=True) as image:
        image.parse_data_directories(
            directories=[pefile.DIRECTORY_ENTRY[name] for name in directories]
        )
        return sorted({
            symbol.name.decode("ascii")
            for table in ("DIRECTORY_ENTRY_IMPORT", "DIRECTORY_ENTRY_DELAY_IMPORT")
            for library in getattr(image, table, ())
            if library.dll.lower() == b"steam_api64.dll"
            for symbol in library.imports if symbol.name
        })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    print(json.dumps(steam_imports(parser.parse_args().executable), indent=2))
