"""Check title-world selection against the native fixture, independently of an installed game."""
import argparse
from pathlib import Path
import shutil
import tempfile
import threading
import time

from verify_package import Config, Runtime, port, serve
from manager import enable_steam_start, validated
from verify_transport import verify_owned_pair, verify_steam_start
from lan_world import change
import socket


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture",type=Path)
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        cfg=Config(root/"data",root/"config","testing","127.0.0.1",port(socket.SOCK_DGRAM),port(),port(),
                   root/"config/admin.token","title-fixture")
        runtime=Runtime(cfg)
        stop=threading.Event()
        worker=threading.Thread(target=serve,args=(runtime,stop,"127.0.0.1"))
        worker.start()
        try:
            home=root/"profile"
            home.mkdir()
            shutil.copyfile(cfg.config/"host.pem",home/"host.pem")
            enable_steam_start(home,validated(runtime.enroll("test_guest")))
            deadline=time.monotonic()+5
            while True:
                try:
                    with socket.create_connection(("127.0.0.1",cfg.https),.2):
                        break
                except OSError:
                    if time.monotonic()>=deadline:
                        raise
                    time.sleep(.05)
            verify_steam_start(args.fixture.resolve(),home,runtime)
            with runtime.lock:
                change(runtime.db,"pickup_yard","level_us_01_01",12)
            verify_owned_pair(args.fixture.resolve(),root,cfg.config/"host.pem",runtime.enroll,
                              lambda name: runtime.world_api.codes.issue("pickup_yard","private",name,60),
                              runtime.revoke,("left","right"))
            print("Native fixture authenticated two different assigned maps from the title and preserved the saved default.")
        finally:
            stop.set()
            worker.join(10)
            runtime.db.close()


if __name__=="__main__":
    main()
