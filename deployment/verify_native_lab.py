"""Run on the Docker VM to verify the loopback native lab across a real container restart."""
from pathlib import Path
import argparse
import json
import ssl
import subprocess
import tempfile

from verify_alpha import verify
from protocol_smoke import request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--traffic", action="store_true",
                        help="Read the current UDP counters without creating players or restarting the lab")
    parser.add_argument("--persistence", action="store_true", help="Use the isolated persistent-world lab")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    docker = ["docker"]
    if subprocess.run([*docker, "info"], capture_output=True).returncode:
        docker = ["sudo", "-n", *docker]
    project = "snowrunner-persistence-lab" if args.persistence else "snowrunner-native-lab"
    admin_port = 8480 if args.persistence else 8180
    ids = subprocess.check_output([*docker, "ps", "-q", "--filter",
        "label=com.docker.compose.project=" + project, "--filter",
        "label=com.docker.compose.service=server"], text=True).split()
    if len(ids) != 1:
        raise RuntimeError("Expected exactly one running native lab server")
    inside = [*docker, "exec", ids[0]]
    with tempfile.TemporaryDirectory() as directory:
        token, ca = [Path(directory) / name for name in ("admin.token", "host.pem")]
        for destination in (token, ca):
            destination.write_bytes(subprocess.check_output([*inside, "cat", "/srv/config/" + destination.name]))
        if args.traffic:
            view = request(ssl.create_default_context(cafile=str(ca)), "127.0.0.1", admin_port, "/api/status",
                           {"Authorization": "Bearer " + token.read_text().strip()})
            started = subprocess.check_output([*docker, "inspect", "-f", "{{.State.StartedAt}}", ids[0]], text=True)
            print(json.dumps(dict(container_started=started.strip(), received=view["udp_received"],
                                  authenticated=view["udp_authenticated"])))
            return
        def restart():
            mode = ["--persistence"] if args.persistence else []
            subprocess.run(["sh", "deployment/native-lab.sh", *mode, "restart"], cwd=root, check=True)
        game_host = subprocess.check_output([*inside, "printenv", "SR_PUBLIC_HOST"], text=True).strip()
        verify(game_host, admin_port, ca, token, 60, snapshots=True, restart=restart, admin_host="127.0.0.1",
               persistence=args.persistence)
    check = "import sqlite3; print(sqlite3.connect('file:/srv/data/world.sqlite?mode=ro',uri=True).execute('PRAGMA integrity_check').fetchall())"
    result = subprocess.check_output([*inside, "python", "-c", check], text=True).strip()
    if result != "[('ok',)]":
        raise RuntimeError("Lab database integrity check failed")
    print("Lab SQLite integrity check passed.")


if __name__ == "__main__":
    main()
