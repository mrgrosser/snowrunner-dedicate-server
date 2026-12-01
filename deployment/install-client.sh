#!/bin/sh
# Publish a generic kit to the admin portal. Personal enrollments are separate.
set -eu
archive=$(realpath "${1:?supply the generic Windows client ZIP}")
expected=${2:?supply its trusted SHA256}
cd "$(dirname "$0")/.."
. ./deployment/compose.sh
compose exec -T server python -c '
import hashlib, os, pathlib, shutil, sys, tempfile, zipfile
root = pathlib.Path(os.environ["SR_CONFIG_DIR"]) / "client"
root.mkdir(mode=0o700, exist_ok=True)
with tempfile.NamedTemporaryFile(dir=root, delete=False) as out:
    staging = pathlib.Path(out.name)
try:
    with staging.open("wb") as out:
        shutil.copyfileobj(sys.stdin.buffer, out)
    with staging.open("rb") as check:
        if hashlib.file_digest(check, "sha256").hexdigest() != sys.argv[1]:
            sys.exit("Client digest differs")
    with zipfile.ZipFile(staging) as z:
        required = {"SnowRunnerClient.exe", "payload/dinput8.dll", "payload/DedicatedLink.asi"}
        allowed = required | {"README.md","Setup.cmd","Connect.cmd","payload/files.json",
                              "licenses/PyInstaller.txt","licenses/Python.txt","licenses/Ultimate-ASI-Loader.txt"}
        names = set(z.namelist())
        if not required <= names <= allowed or len(names) != len(z.infolist()) or z.testzip():
            sys.exit("Unexpected generic client archive contents")
    staging.replace(root / "SnowRunnerClient.zip")
finally:
    staging.unlink(missing_ok=True)
' "$expected" < "$archive"
