"""Time changes to the current game's registered truck graph during stock placement."""
import argparse
import ctypes
from ctypes import wintypes
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
import time


BUILD = "d46623b23808d19a40f7ebeec15332d11f97317637ec4d4e072a501bc78a77c8"


def graph(process, base, size):
    def is_class(obj, name):
        vt = process.u64(obj) if obj else None
        if not vt or not base+8 <= vt < base+size:
            return False
        locator = process.u64(vt-8)
        if not locator or not base <= locator < base+size-24:
            return False
        raw = process.read(locator+12, 4)
        if not raw:
            return False
        offset, = struct.unpack("<I", raw)
        return 0 < offset < size-96 and process.read(base+offset+16,len(name)+1) == name+b"\0"
    control = process.u64(base+0x2a93bf8)
    if not is_class(control,b".?AVTRUCK_CONTROL@combine@@"):
        return None
    local = process.u64(control+8)
    action = process.u64(local+104) if local else None
    if not is_class(action,b".?AVcombineTruckAction@combine@@") or process.u64(action+48) != local:
        return None
    world = process.u64(action+16)
    if not is_class(world,b".?AVhkpWorld@@"):
        return None
    table = process.read(world+504,16)
    if not table:
        return None
    items,count,flags = struct.unpack("<QII",table)
    if not items or not 0 < count <= (flags & 0x3fffffff) <= 1024:
        return None
    members = process.read(items,8*count)
    if not members:
        return None
    trucks = {}
    for listener in struct.unpack(f"<{count}Q",members):
        if not is_class(listener,b".?AVcombineTruckPostSimulationListener@combine@@"):
            continue
        owner = process.u64(listener+8)
        if not is_class(owner,b".?AVcombineTruckAction@combine@@") or process.u64(owner+16)!=world:
            continue
        truck = process.u64(owner+48)
        if not truck or process.u64(truck+104)!=owner or process.u64(truck+112)!=listener:
            continue
        body = process.u64(truck+1488)
        if not is_class(body,b".?AVhkpRigidBody@@"):
            continue
        raw = process.read(body+0x1a0,12)
        if raw:
            position = struct.unpack("<3f",raw)
            if all(map(math.isfinite,position)):
                trucks[(world, truck, listener, owner, body)] = (truck==local, tuple(round(v,2) for v in position))
    if process.read(world+504,16)!=table or process.read(items,8*count)!=members or process.u64(control+8)!=local:
        return None
    return trucks


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reader-dir",type=Path,required=True)
    parser.add_argument("--seconds",type=int,choices=range(5,601),metavar="5..600",default=120)
    parser.add_argument("--sample-threads",action="store_true",
                        help="Also sample control contexts; report only anonymous threads currently in the game image")
    args=parser.parse_args()
    sys.path.insert(0,str(args.reader_dir.resolve()))
    import procmem
    pid=procmem.find_pid()
    if not pid:
        raise ValueError("No running SnowRunner process")
    process=procmem.Proc(pid)
    try:
        name=ctypes.create_unicode_buffer(32768)
        length=wintypes.DWORD(len(name))
        if not procmem.k32.QueryFullProcessImageNameW(process.h,0,name,ctypes.byref(length)):
            raise ctypes.WinError(ctypes.get_last_error())
        with Path(name.value).open("rb") as f:
            if hashlib.file_digest(f,"sha256").hexdigest()!=BUILD:
                raise ValueError("Unsupported SnowRunner build")
        base,size=process.module_base()
        if not base or size!=0x2e07000:
            raise ValueError("Unexpected loaded image")
        threads=None
        if args.sample_threads:
            from placement_threads import ThreadSampler
            threads=ThreadSampler(process,base,size)
        slow=0
        aliases={}
        previous=object()
        next_checkpoint=0.0
        end=time.monotonic()+args.seconds
        while time.monotonic()<end and process.alive():
            observed=graph(process,base,size)
            key=None if observed is None else frozenset((t,local) for t,(local,_) in observed.items())
            tick=time.monotonic()
            if key!=previous or tick>=next_checkpoint:
                event={"utc":datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                       "verified_graph":observed is not None}
                if observed is not None:
                    event["actors"]=[{"id":aliases.setdefault(t,len(aliases)+1),"local":local,"xyz":pos}
                                     for t,(local,pos) in observed.items()]
                print(json.dumps(event),flush=True)
                previous=key
                next_checkpoint=tick+2
            if threads:
                started=time.perf_counter()
                sample=threads.sample()
                sample["utc"]=datetime.now(timezone.utc).isoformat(timespec="milliseconds")
                print(json.dumps(sample),flush=True)
                slow=slow+1 if time.perf_counter()-started>.03 else 0
                if slow>=3:
                    raise RuntimeError("Stopped after three slow thread samples")
            time.sleep(.04 if threads else .1)
    finally:
        process.close()


if __name__=="__main__":
    main()
