"""Development witness for a designated Black River slot after a normal title-screen join."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import time

sys.path[:0] = [str(Path(__file__).resolve().parents[2] / "tools"), str(Path(__file__).resolve().parents[1])]
from association import associated_identity, valid_receipt
from manager import replace
from world_connection import saved_target


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def campaign_scope(home, permit):
    registry = (home / "disposable.json").read_bytes()
    if (digest(registry) != permit["sourceRegistrationSha256"] or
            digest((home / "host.pem").read_bytes()) != permit["serverCertificateSha256"]):
        raise ValueError("Disposable registration or server certificate changed")
    registered = json.loads(registry)
    slot, level = registered["slot"], "level_us_01_01"
    remote = Path(registered["remote"]).resolve(strict=True)
    if slot != permit["slot"] or slot not in (2,3,4) or remote.name != "remote" or remote.parent.name != "1465360":
        raise ValueError("Unexpected disposable slot")
    stem = f"CompleteSave{slot-1}"
    campaign = remote / (stem + ".cfg")
    initial = campaign.read_bytes()
    def saved_level(raw):
        return json.loads(raw.rstrip(b"\0"))[stem]["SslValue"]["lastLoadedLevel"]
    if permit["level"] != level or digest(initial) != permit["campaignSha256"] or saved_level(initial) != level:
        raise ValueError("Campaign differs from designated Black River slot")
    return remote, slot, campaign, saved_level


def enroll(home, source, profile, accessible):
    if source:
        raw = source.read_bytes()
        permit = json.loads(raw)
    else:
        raw_registry = (home / "disposable.json").read_bytes()
        registered = json.loads(raw_registry)
        cert = digest((home / "host.pem").read_bytes())
        remote = Path(registered["remote"]).resolve(strict=True)
        slot = registered["slot"]
        if (registered["player"] != profile["player"] or registered["world"] != profile["world"]
                or registered["server_cert"] != cert or remote.name != "remote"
                or remote.parent.name != "1465360" or type(slot) != int or slot not in (2, 3, 4)):
            raise ValueError("Existing disposable registration differs from this enrollment")
        permit = {"world": registered["world"], "player": profile["player"], "slot": slot,
                  "level": "level_us_01_01", "sourceRegistrationSha256": digest(raw_registry),
                  "serverCertificateSha256": cert,
                  "campaignSha256": digest((remote / f"CompleteSave{slot-1}.cfg").read_bytes())}
        raw = json.dumps(permit).encode()
    if permit["player"] != profile["player"] or permit["world"] not in accessible:
        raise ValueError("Pickup permit does not match the authenticated enrollment")
    campaign_scope(home, permit)
    replace(home / "pickup-permit.json", raw)
    print(f"Automatic pickup witness enabled for designated disposable slot {permit['slot']}.")


def witness(home, permit_file, seconds, entry=None, pid=None):
    permit_raw = permit_file.read_bytes()
    permit = json.loads(permit_raw)
    remote, slot, campaign, saved_level = campaign_scope(home, permit)
    level = permit["level"]
    status = home / "native-state.json"
    title = json.loads(((home / "pickup-title.json") if entry else status).read_bytes())
    if entry is not None and (title.get("entry_session") != entry or title.get("game_pid") != pid):
        raise ValueError("Superseded title selection")
    now = time.time_ns() // 1_000_000
    start = title["captured_at_ms"]
    def scoped(s):
        return (s.get("authenticated") is True and s.get("world") == permit["world"] and
                s.get("player") == permit["player"] and s.get("assigned_level") == level)
    if (not scoped(title) or not re.fullmatch(r"level_main_menu(?:_[a-z0-9]+)*",title["level"]) or
            not re.fullmatch("[a-f0-9]{32}",title["entry_session"]) or
            not 0 <= now-start <= (15000 if entry else 3000)):
        raise ValueError("Start the witness after code confirmation, while still at the title")
    print("Watching the designated slot for an in-game Black River autosave.", flush=True)
    end = time.monotonic()+seconds
    map_file = remote / f"{slot-1}_sts_{level}.cfg"
    proof = None
    last_authenticated = time.monotonic()
    while time.monotonic() < end:
        time.sleep(.55)
        state = json.loads(status.read_bytes())
        now = time.time_ns() // 1_000_000
        if state.get("game_pid") != title["game_pid"] or permit_file.read_bytes() != permit_raw:
            raise ValueError("Game process or pickup authorization changed")
        if state.get("authenticated") and (not scoped(state) or state.get("entry_session") != title["entry_session"]):
            raise ValueError("Authenticated world or grant changed")
        if not state.get("authenticated") or not 0 <= now-state["captured_at_ms"] <= 5000:
            proof = None
            if time.monotonic()-last_authenticated > 60:
                raise ValueError("No fresh authenticated heartbeat after the loading interval")
            continue
        last_authenticated = time.monotonic()
        cfg = dict(world=permit["world"], player=permit["player"], observation_id="")
        if not valid_receipt(state,cfg,level,start,now) or not map_file.is_file():
            proof = None
            continue
        stamp = map_file.stat().st_mtime_ns // 1_000_000
        if stamp < start or abs(stamp-state["captured_at_ms"]) > 10000:
            proof = None
            continue
        raw = map_file.read_bytes()
        current = campaign.read_bytes()
        if saved_level(current) != level:
            raise ValueError("Disposable campaign changed map")
        identity = associated_identity(raw,state)
        if not identity or stamp != map_file.stat().st_mtime_ns // 1_000_000:
            proof = None
            continue
        key = (state["binding"],identity,digest(raw),digest(current))
        when = state["captured_at_ms"]
        if proof and proof[0]==key and 500<=when-proof[1]<=10000:
            anchor = saved_target(raw,identity,level)["anchor"]
            latest = json.loads(status.read_bytes())
            if (any(latest.get(k) != state[k] for k in ("game_pid","entry_session","binding"))
                    or not scoped(latest) or latest.get("level") != level
                    or permit_file.read_bytes() != permit_raw
                    or digest((home / "disposable.json").read_bytes()) != permit["sourceRegistrationSha256"]
                    or digest((home / "host.pem").read_bytes()) != permit["serverCertificateSha256"]):
                raise ValueError("Scope changed during verification")
            receipt = f'{state["entry_session"]} {state["game_pid"]} {state["binding"]} {when} {identity} {anchor}\n'
            replace(home / "pickup-witness.txt", receipt.encode("ascii"))
            if entry and digest(current) != permit["campaignSha256"]:
                # Only carry forward campaign bytes witnessed alongside this active binding.
                replace(permit_file, json.dumps(dict(permit, campaignSha256=digest(current))).encode())
            print("Matched the active chassis to a unique saved CK1500 on two fresh readings.")
            return
        if not proof or proof[0]!=key or when-proof[1]>10000:
            proof = key,when
    raise TimeoutError("No contemporaneous saved CK1500 matched the active game vehicle")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile",type=Path)
    parser.add_argument("permit",type=Path)
    parser.add_argument("--seconds",type=int,default=240,choices=range(10,601),metavar="10..600")
    args = parser.parse_args()
    witness(args.profile,args.permit,args.seconds)
