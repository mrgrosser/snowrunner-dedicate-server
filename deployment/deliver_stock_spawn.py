"""Deliver the code lab's one-shot Summer Proving Grounds grant over pinned SSH."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile


def deliver(host, identity, known_hosts, directory):
    request = json.loads((directory / "challenge.json").read_bytes())
    challenge, pid = request["challenge"], request["game_pid"]
    if not re.fullmatch("[0-9a-f]{32}", challenge) or type(pid) is not int or not 0 < pid <= 0xffffffff:
        raise ValueError("Unexpected challenge")
    if not re.fullmatch(r"[a-zA-Z0-9_]+@[a-zA-Z0-9][.a-zA-Z0-9-]*", host):
        raise ValueError("Expected a user@host SSH destination")
    issuer = Path(__file__).resolve().parents[1] / "tools/issue_stock_spawn.py"
    response = subprocess.run(
        ["ssh", "-T", "-i", str(identity), "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
         "-o", "StrictHostKeyChecking=yes", "-o", "UserKnownHostsFile=" + str(known_hosts),
         host, "sudo", "-n", "docker", "exec", "-i", "snowrunner-code-lab-server-1",
         "python", "-", challenge, str(pid)],
        input=issuer.read_bytes(), stdout=subprocess.PIPE, check=True, timeout=20).stdout
    grant = json.loads(response)
    if (grant["challenge"], grant["game_pid"], grant["operation"]) != (challenge, pid, "spawn_ck1500"):
        raise ValueError("Lab reply does not match request")
    with tempfile.NamedTemporaryFile(dir=directory, delete=False) as out:
        out.write(response)
    temporary = Path(out.name)
    try:
        temporary.replace(directory / "grant.json")
    finally:
        temporary.unlink(missing_ok=True)
    print(f"Lab revision {grant['revision']}; SHA256 {hashlib.sha256(response).hexdigest()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host")
    for name in ("identity", "known_hosts", "directory"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    deliver(args.host, args.identity, args.known_hosts, args.directory)
