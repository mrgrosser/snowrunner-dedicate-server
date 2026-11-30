"""Count selected SDK exports in a licensed SnowRunner session. Requires frida 17.5.1."""
import argparse
import json
from pathlib import Path
import subprocess
import threading
import time
from datetime import datetime, timezone

import frida


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("steam", type=Path, help="Installed steam.exe")
    parser.add_argument("--seconds", type=int, default=300)
    args = parser.parse_args()
    device = frida.get_local_device()

    def clients():
        return [p for p in device.enumerate_processes() if p.name.lower() == "snowrunner.exe"]

    if clients():
        parser.error("Exit SnowRunner from the main menu before starting the trace")
    subprocess.run([str(args.steam), "-applaunch", "1465360"], check=True)
    deadline = time.monotonic() + 90
    while not (games := clients()):
        if time.monotonic() >= deadline:
            raise TimeoutError("Steam did not start SnowRunner within 90 seconds")
        time.sleep(0.03)
    if len(games) != 1:
        raise RuntimeError("Expected one SnowRunner process")
    ended = threading.Event()
    session = device.attach(games[0].pid)
    try:
        session.on("detached", lambda *_: ended.set())
        script = session.create_script(Path(__file__).with_suffix(".js").read_text())
        def record(message, _):
            print(datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  json.dumps(message.get("payload", message)), flush=True)
        script.on("message", record)
        script.load()
        ended.wait(args.seconds)
        if not ended.is_set():
            print("Final counts:", script.exports_sync.snapshot(), flush=True)
    finally:
        if not ended.is_set():
            session.detach()


if __name__ == "__main__":
    main()
