"""Issue one temporary server command to the read-only receiver bound to the retail yard."""
import argparse
from contextlib import closing
from pathlib import Path
import queue
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "server"))
from client.live_yard_binding import LiveYardBinding
from client.yard_receiver import YardReceiver
from lan_world import change
from world_store import migrate
from yard_move import LEVEL, START_MM, issue


def ready_port(service, timeout=10):
    waiting = queue.Queue(maxsize=1)
    threading.Thread(target=lambda: waiting.put(service.stdout.readline()), daemon=True).start()
    try:
        line = waiting.get(timeout=timeout).strip()
    except queue.Empty:
        raise RuntimeError("Local checkpoint service startup timed out") from None
    if not line.startswith("Serving private world checkpoint on HTTPS "):
        raise RuntimeError("Local checkpoint service failed to start")
    port = int(line.split()[-1])
    if not 0 < port <= 65535:
        raise RuntimeError("Invalid checkpoint listener port")
    return port


def verify(reader, rtti, kit, origin_m):
    identity = "yard_observer"
    ini = f"[world]\nhost=127.0.0.1\nplayer={identity}\nkey={secrets.token_hex(32)}\n"
    (kit / "observer.ini").write_text(ini)
    (kit / "SnowLoader").mkdir()
    (kit / "SnowLoader/world.ini").write_text(ini)
    with closing(sqlite3.connect(kit / "world.sqlite")) as db:
        migrate(db)
        change(db, "yard", LEVEL, 12)
        with subprocess.Popen([sys.executable, str(ROOT / "server/checkpoint.py"),
                               "--directory", str(kit), "--host", "127.0.0.1", "--port", "0",
                               "--world", "yard"], stdout=subprocess.PIPE, text=True) as service:
            try:
                receiver = YardReceiver(kit, "yard", ready_port(service))
                binding = LiveYardBinding(receiver.nonce, reader, rtti, origin_m)
                live = binding()
                command = issue(db, "yard", identity, receiver.nonce, secrets.token_hex(16),
                                live.position_mm, time.time_ns() // 1_000_000)
                status, move = receiver.poll(binding)
                if status != "validated_awaiting_simulation_dispatch" or move.request_id != command["id"]:
                    raise RuntimeError("The command did not reach the bound live receiver")
                second, duplicate = receiver.poll(binding)
                if second != "already_validated" or duplicate is not None:
                    raise RuntimeError("Unexpected repeat delivery")
                print(f"{status}: origin_mm={move.origin_mm} target_mm={move.target_mm}; retry={second}",
                      flush=True)
            finally:
                if service.poll() is None:
                    service.terminate()
                try:
                    service.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    service.kill()
                    service.wait(timeout=3)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reader-dir", type=Path, required=True)
    parser.add_argument("--second-origin", action="store_true",
                        help="Use the surveyed first target after a successful movement trial")
    args = parser.parse_args()
    sys.path.insert(0, str(args.reader_dir.resolve()))
    import rtti
    from reader import Reader
    reader = Reader(log=lambda message: None)
    try:
        if not reader.attach():
            raise RuntimeError(reader.status)
        origin = [(START_MM[0] + 1000 * int(args.second_origin)) / 1000,
                  START_MM[1] / 1000, START_MM[2] / 1000]
        with tempfile.TemporaryDirectory() as temporary:
            verify(reader, rtti, Path(temporary), origin)
    finally:
        reader.detach()


if __name__ == "__main__":
    main()
