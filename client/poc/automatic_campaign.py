"""Reconcile a pinned disposable map. The Steam caller excludes the game for the transaction."""
import hmac
import json
import math
import re

from black_river_projection import descriptor_digest, local_pickups, rebuild_parked
from campaign import BLACK_RIVER, scoped_record
from manager import game_closed, replace
from witness_pickup import campaign_scope, digest
from world_connection import saved_target


class TemplateRequired(ValueError):
    """The enrolled slot needs its first locally deployed, game-authored pickup."""


def _encoded(obj):
    return json.dumps(obj, sort_keys=True, separators=(",",":"), allow_nan=False).encode()


def _scope(home, cfg):
    path = home / "pickup-permit.json"
    permit = json.loads(path.read_bytes())
    remote, slot, _, _ = campaign_scope(home, permit)
    if (json.loads((home / "disposable.json").read_bytes()) != scoped_record(cfg, home, remote, slot)
            or (cfg["world"],cfg["player"]) != (permit["world"],permit["player"])):
        raise ValueError("Automatic preparation has a different enrollment or disposable slot")
    marker = dict(world=cfg["world"],player=cfg["player"],registration=permit["sourceRegistrationSha256"],
                  server_cert=permit["serverCertificateSha256"])
    if json.loads((home/"automatic-world.json").read_bytes()) != marker or "mapSha256" not in permit:
        raise ValueError("Automatic preparation does not have an approved campaign fingerprint")
    return permit,dict(marker,slot=slot,level=BLACK_RIVER),remote/f"{slot-1}_sts_{BLACK_RIVER}.cfg"


def _catalog(cfg, catalog):
    owner = hmac.digest(bytes.fromhex(cfg["key"]), b"snowrunner-public-player-id-v1\0"+
                        cfg["player"].encode("ascii"), "sha256")[:16].hex()
    if ((catalog["world"],catalog["level"],catalog["full"],catalog["owner_id"]) !=
            (cfg["world"],BLACK_RIVER,True,owner) or type(catalog["revision"]) is not int
            or catalog["revision"] < 0 or len(catalog["vehicles"]) > 64):
        raise ValueError("Invalid full catalog or recipient enrollment")
    rows = {}
    ids = set()
    for row in catalog["vehicles"]:
        v, who, identity = row["vehicle_id"],row["owner_id"],row["identity"]
        if (not all(isinstance(s,str) and re.fullmatch(r"[0-9a-f]{32}",s) for s in (v,who))
                or row["level"] != BLACK_RIVER or row["state"] not in ("parked","online","stale","stored","unknown")
                or type(row["checkpoint_revision"]) is not int or row["checkpoint_revision"] < 0
                or v in rows or identity is not None and (not isinstance(identity,str)
                    or not re.fullmatch(r"[0-9a-f]{16}", identity) or identity in ids)):
            raise ValueError("Ambiguous vehicle identity or assignment in full catalog")
        if identity is not None:
            ids.add(identity)
        desc = row.get("descriptor")
        if row["state"] == "parked":
            if (not identity or not desc or descriptor_digest(desc) != row["descriptor_sha256"]
                    or row["checkpoint_revision"] < 1 or who != owner and row["owner_online"]):
                raise ValueError("Parked descriptor is missing, superseded or owned by a connected player")
        elif desc is not None or row.get("descriptor_sha256") is not None:
            raise ValueError("Non-parked catalog row contains a descriptor")
        rows[v] = row
    return owner,rows


def _ledger(home, scope):
    path = home / "automatic-map.json"
    if not path.is_file():
        return dict(scope=scope,revision=-1,vehicles=[])
    saved = json.loads(path.read_bytes())
    if saved["scope"] != scope:
        raise ValueError("Previous map representations belong to a different enrollment or campaign")
    return saved


def _mapping(scope, row):
    return dict(world=scope["world"],level=scope["level"],vehicle_id=row["vehicle_id"],
                owner_id=row["owner_id"],identity=row["identity"],local_identity=row["identity"],
                checkpoint_revision=row["checkpoint_revision"],descriptor_sha256=row["descriptor_sha256"],
                position=row["descriptor"]["position"],orientation=row["descriptor"]["orientation"])


def _current(home, cfg, catalog):
    permit,scope,path = _scope(home,cfg)
    owner,rows = _catalog(cfg,catalog)
    ledger = _ledger(home,scope)
    if ledger["revision"] > catalog["revision"]:
        raise ValueError("Catalog revision precedes the applied world revision")
    previous = {r["vehicle_id"]:r for r in ledger["vehicles"]}
    if len(previous) != len(ledger["vehicles"]) or len({r["identity"] for r in previous.values()}) != len(previous):
        raise ValueError("Duplicate local projection mapping")
    desired = {v:_mapping(scope,r) for v,r in rows.items() if r["owner_id"] != owner and r["state"] == "parked"}
    return permit,scope,path,ledger,previous,desired,rows


def needs_preparation(home, cfg, catalog):
    """Read-only comparison for title admission against the durable applied mapping."""
    _,_,_,_,previous,desired,_ = _current(home,cfg,catalog)
    return (home/"automatic-map-pending.json").exists() or previous != desired


def title_preparation(home, cfg, catalog):
    """Read the latest assignment and the reserved save without changing the open game."""
    permit, _, path, _, previous, desired, _ = _current(home, cfg, catalog)
    if (home / "automatic-map-pending.json").exists():
        return "restart"
    if not path.is_file():
        if not previous and permit["mapSha256"] is None:
            return "deploy"
        raise ValueError("Previously pinned map file is missing")
    raw = path.read_bytes()
    if digest(raw) != permit["mapSha256"]:
        raise ValueError("The map fingerprint differs at title entry")
    if not previous:
        driver, deployed, _ = local_pickups(raw)
        if not driver and not deployed:
            return "deploy"
    return "ready" if previous == desired else "restart"


def _recover(home,cfg,permit,scope,path):
    journal = home/"automatic-map-pending.json"
    if not journal.exists():
        return
    j = json.loads(journal.read_bytes())
    if (j["scope"] != scope or permit["campaignSha256"] != j["campaign"] or
            permit.get("mapSha256") not in (j["before"],j["after"])):
        raise ValueError("An interrupted preparation belongs to a different campaign")
    current = digest(path.read_bytes())
    ledger = home/"automatic-map.json"
    old_ledger = digest(ledger.read_bytes()) if ledger.exists() else None
    final = _encoded(j["ledger"])
    if old_ledger not in (j["prior_ledger"],digest(final)):
        raise ValueError("Projection mapping changed during interrupted preparation")
    if current == j["after"]:
        game_closed()
        replace(ledger,final)
        replace(home/"pickup-permit.json",_encoded(dict(permit,mapSha256=current)))
    elif current != j["before"] or permit["mapSha256"] != current or old_ledger != j["prior_ledger"]:
        raise ValueError("Map changed during interrupted preparation; original backup retained")
    journal.unlink()


def _plan(home,owner,scope,raw,previous,desired,rows):
    driver,present,stock = local_pickups(raw)
    owned = {r["identity"] for r in rows.values() if r["owner_id"] == owner}
    if driver and any(r["identity"] == driver and driver not in owned for r in rows.values()):
        raise ValueError("Current driver is bound to another owner")
    legacy = home/"campaign-entry-receipt.json"
    if legacy.exists() and not (home/"automatic-map.json").exists():
        item = json.loads(legacy.read_bytes())
        v = item.get("vehicle_id")
        if (v not in previous and item.get("identity") in present
                and all(item.get(k) == scope[k] for k in ("world","player","level","slot","registration"))
                and item["owner_id"] != owner):
            local = saved_target(raw,item["identity"],BLACK_RIVER)
            previous[v] = dict(world=scope["world"],level=BLACK_RIVER,vehicle_id=v,
                    owner_id=item["owner_id"],identity=item["identity"],local_identity=item["identity"],
                    checkpoint_revision=item["checkpoint_revision"],descriptor_sha256=item["descriptor_sha256"],
                    position=local["position"],orientation=local["orientation"])
            if v in desired and all(previous[v][k] == desired[v][k] for k in
                    ("identity","owner_id","checkpoint_revision")):
                if (math.dist(local["position"],desired[v]["position"]) > 2 or
                        math.dist(local["orientation"],desired[v]["orientation"]) > .25):
                    raise ValueError("Prior approved representation has a conflicting pose")
                previous[v] = desired[v]
    remove, upsert = set(), {}
    for v, old in previous.items():
        i = old["identity"]
        row = rows.get(v)
        if (old["local_identity"] != i or i in stock or i == driver or i in owned or i not in present
                or (row and (row["owner_id"] != old["owner_id"] or row["identity"] not in (None,i)
                             or row["checkpoint_revision"] < old["checkpoint_revision"]))):
            raise ValueError("Conflicting local representation, driver, owner or checkpoint")
        local = saved_target(raw,i,BLACK_RIVER)
        if math.dist(local["position"],old["position"]) > 2 or math.dist(local["orientation"],old["orientation"]) > .25:
            raise ValueError("Previously projected parked truck moved locally")
        if v not in desired:
            remove.add(i)
    for v, item in desired.items():
        i = item["identity"]
        if i in owned or i in stock or i == driver or i in present and v not in previous:
            raise ValueError("Remote vehicle conflicts with an existing genuine local entity")
        if v in previous and previous[v]["checkpoint_revision"] == item["checkpoint_revision"] and previous[v] != item:
            raise ValueError("Conflicting descriptor for the same checkpoint revision")
        if previous.get(v) != item:
            upsert[i] = rows[v]["descriptor"]
    if not driver and upsert:
        if not previous and not present:
            raise TemplateRequired("Deploy the first local CK1500 before preparing foreign pickups")
        raise ValueError("An existing representation has no verified local driver template")
    return rebuild_parked(raw,remove,upsert)


def reconcile(home, cfg, catalog, expected_map_sha256, *, check_catalog=None):
    """Apply the complete authenticated catalog. Caller holds the process-exclusion lock."""
    game_closed()
    permit,scope,path = _scope(home,cfg)
    if expected_map_sha256 != permit["mapSha256"]:
        raise ValueError("Map authorization changed since prelaunch")
    _recover(home,cfg,permit,scope,path)
    permit,scope,path,ledger,previous,desired,rows = _current(home,cfg,catalog)
    if not path.is_file():
        if permit["mapSha256"] is None and not previous:
            raise TemplateRequired("First deployment must create the designated Black River map")
        raise ValueError("Previously pinned map file is missing")
    raw = path.read_bytes()
    before = digest(raw)
    if before != permit["mapSha256"]:
        raise ValueError("Receiving map differs from its witnessed fingerprint")
    if not desired and not previous and not (home/"campaign-entry-receipt.json").exists():
        projected = raw
    else:
        projected = _plan(home,catalog["owner_id"],scope,raw,previous,desired,rows)
    after = digest(projected)
    mapped = [desired[v] for v in sorted(desired)]
    final = dict(scope=scope,owner_id=catalog["owner_id"],revision=catalog["revision"],vehicles=mapped,
                 mapSha256=after)
    result = dict(world=scope["world"],level=BLACK_RIVER,revision=catalog["revision"],vehicles=mapped,
                  changed=before!=after)
    if final == ledger:
        return result
    if check_catalog and check_catalog() != catalog:
        raise ValueError("World snapshot changed during preparation")
    if _scope(home,cfg) != (permit,scope,path) or path.read_bytes() != raw or _ledger(home,scope) != ledger:
        raise ValueError("Campaign, map or registration changed during preparation")
    game_closed()
    ledger_path = home/"automatic-map.json"
    if after == before:
        replace(ledger_path,_encoded(final))
        return result
    backup = home/"backups"/(path.name+"-"+before+".bak")
    backup.parent.mkdir(parents=True,exist_ok=True)
    if not backup.exists():
        with backup.open("xb") as stream:
            stream.write(raw)
    if backup.read_bytes() != raw:
        raise ValueError("Saved pre-change backup differs from approved map")
    journal = home/"automatic-map-pending.json"
    previous_digest = digest(ledger_path.read_bytes()) if ledger_path.exists() else None
    replace(journal,_encoded(dict(scope=scope,campaign=permit["campaignSha256"],before=before,
            after=after,prior_ledger=previous_digest,ledger=final)))
    game_closed()
    if path.read_bytes() != raw or _scope(home,cfg) != (permit,scope,path):
        raise ValueError("Map changed before final replacement")
    replace(path,projected)
    _recover(home,cfg,permit,scope,path)
    return result
