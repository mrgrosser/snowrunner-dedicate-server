"""Synchronize the supported CompleteSave fields in a detached managed copy."""
import hashlib
import json
import re
import secrets
from pathlib import Path

from managed_slot import _json, _lock, _plain, _read, _stem, _write


LEVEL = "level_us_01_01"
TOWERS = {f"US_01_01_W{n}" for n in (1, 3, 4, 5, 6, 7, 8, 9)}
FIELDS = ("rank", "money", "ownedTrucks")


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _profile(value):
    if not isinstance(value, dict) or any(k not in value for k in FIELDS):
        raise ValueError("The supported personal profile is incomplete")
    rank, money, owned = (value[k] for k in FIELDS)
    if (type(rank) is not int or not 0 <= rank < 2**31 or type(money) is not int
            or not -2**31 <= money < 2**31 or not isinstance(owned, dict) or len(owned) > 512
            or any(not re.fullmatch(r"[A-Za-z0-9_.-]{1,96}", name) or type(n) is not int or
                   not 0 <= n < 2**31 for name, n in owned.items())):
        raise ValueError("Unsupported profile or truck counts")
    return {k: value[k] for k in FIELDS}


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Ambiguous duplicate field in campaign")
    return result


def _source(working, slot):
    _plain(working)
    path = working / (_stem(slot) + ".cfg")
    _plain(path)
    raw = path.read_bytes()
    doc = json.loads(raw.rstrip(b"\0"), object_pairs_hook=_unique)
    value = doc[path.stem]["SslValue"]
    if type(value.get("saveId")) is not int or value["saveId"] != slot:
        raise ValueError("Campaign save ID differs from its working slot")
    profile = _profile(value["persistentProfileData"])
    maps = value.get("watchPointsData", {}).get("data", {})
    flags = maps.get(LEVEL) if isinstance(maps, dict) else None
    if not isinstance(maps, dict) or (LEVEL in maps and (not isinstance(flags, dict)
            or any(type(flags[k]) is not bool for k in TOWERS.intersection(flags)))):
        raise ValueError("Unsupported Black River watchpoint records")
    towers = sorted(k for k in TOWERS if flags and flags.get(k) is True)
    source = dict(source_sha256=_sha(raw), level=value["lastLoadedLevel"], profile=profile,
                  towers=towers, has_tower_table=flags is not None)
    return path, raw, doc, flags, source


def inspect_source(working: Path, slot: int):
    return _source(working, slot)[-1]


def _state(exchange, world):
    state = exchange("campaign/state", dict(world=world))
    if (state["world"] != world or state["level"] != LEVEL
            or type(state["initialized"]) is not bool or type(state["revision"]) is not int
            or type(state["profile_revision"]) is not int or not isinstance(state["towers"], list)
            or not set(state["towers"]) <= TOWERS):
        raise ValueError("Unexpected canonical campaign state")
    if state["profile"] is not None:
        _profile(state["profile"])
    return state


def _projection(raw, doc, flags, source, slot, state):
    personal = state["profile"]
    if not personal or personal["ownedTrucks"] != source["profile"]["ownedTrucks"]:
        raise ValueError("Truck ownership differs; a verified vehicle inventory is required")
    # A progressed campaign can have no native record for Black River. In that
    # case its personal fields are still usable and we leave other maps intact.
    towers = set(state["towers"]) if flags is not None else set()
    if personal == source["profile"] and towers == set(source["towers"]):
        return raw
    save = doc[_stem(slot)]["SslValue"]
    save["persistentProfileData"].update(_profile(personal))
    if towers != set(source["towers"]):
        for tower in towers | set(source["towers"]):
            flags[tower] = tower in towers
    return json.dumps(doc, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode() + raw[len(raw.rstrip(b"\0")):]


def _requests(action, source, current, base):
    profile = dict(profile=source["profile"], source_sha256=source["source_sha256"])
    if action in ("seed", "import"):
        if current["profile"] is not None or (action == "seed") == current["initialized"]:
            raise ValueError("The requested enrollment import or world seed is already initialized or unavailable")
        if action == "seed" and (source["level"] != LEVEL or not source["has_tower_table"]):
            raise ValueError("Shared world seeding requires an active Black River campaign with watchpoints")
        return [dict(operation=action, **profile, **({"towers": source["towers"]} if action == "seed" else {}))]
    if not current["initialized"] or not current["profile"]:
        raise ValueError("Seed the campaign or import this enrollment before synchronizing")
    if current["profile"]["ownedTrucks"] != source["profile"]["ownedTrucks"]:
        raise ValueError("Truck ownership differs; cannot reconcile vehicles from counts")
    if action == "pull":
        if base and source["profile"] not in (base["profile"], current["profile"]):
            raise ValueError("Working copy contains unpublished personal progression")
        if base and set(source["towers"]).difference(base["towers"], current["towers"]):
            raise ValueError("Working copy contains unpublished discoveries")
        return []
    if base is None:
        raise ValueError("Pull the campaign before publishing gameplay")
    if source["has_tower_table"] and not set(base["towers"]) <= set(source["towers"]):
        raise ValueError("A previously synchronized watchpoint regressed")
    requests = []
    if source["profile"] != base["profile"] and source["profile"] != current["profile"]:
        requests.append(dict(operation="profile", **profile))
    discoveries = sorted(set(source["towers"]).difference(base["towers"]))
    if discoveries:
        requests.append(dict(operation="discover", towers=discoveries))
    return requests


def _retain(journal, raw):
    dest = journal.parent / ("canonical-before-" + _sha(raw) + ".bak")
    if not dest.exists():
        _write(dest, raw)
    if dest.read_bytes() != raw:
        raise ValueError("Campaign recovery copy failed verification")


def sync(working: Path, journal: Path, slot: int, action: str, world: str, exchange, *, enrollment=None):
    if action not in ("seed", "import", "pull", "publish"):
        raise ValueError("Unknown campaign action")
    working = working.resolve(strict=True)
    if any(p.name.casefold() == "remote" and p.parent.name == "1465360" for p in (working, *working.parents)):
        raise ValueError("Canonical changes require a detached working copy")
    if journal.resolve().is_relative_to(working):
        raise ValueError("Keep the journal outside the managed files")
    with _lock(working, slot):
        path, raw, doc, flags, source = _source(working, slot)
        current = _state(exchange, world)
        scope = dict(working=str(working), slot=slot, world=world, enrollment=enrollment)
        book = _read(journal) if journal.exists() else dict(scope=scope, baseline=None, pending=None)
        if book["scope"] != scope:
            raise ValueError("Journal belongs to a different working copy, enrollment, slot or world")
        baseline = book["baseline"]
        if baseline and (current["revision"] < baseline["revision"]
                         or current["profile_revision"] < baseline["profile_revision"]
                         or not set(baseline["towers"]) <= set(current["towers"])):
            raise ValueError("Canonical history precedes this working copy; verify server recovery")
        pending = book["pending"]
        if pending is None:
            entries = _requests(action, source, current, baseline)
            reference = baseline if action == "publish" else current
            for entry in entries:
                entry.update(world=world, transaction_id=secrets.token_hex(16),
                             expected_revision=reference["revision"],
                             expected_profile_revision=reference["profile_revision"])
            pending = dict(action=action, before=source["source_sha256"], requests=entries)
            book["pending"] = pending
            _json(journal, book)
        if pending["action"] != action:
            raise ValueError("Resume the pending campaign action first")
        if "after" not in pending:
            if source["source_sha256"] != pending["before"]:
                raise ValueError("Working copy changed during synchronization")
            for entry in pending["requests"]:
                try:
                    reply = exchange("campaign/commit", entry)
                except ValueError as error:
                    if getattr(error, "status", None) == 409:
                        _retain(journal, raw)
                        _json(journal.parent / ("canonical-conflict-" + entry["transaction_id"] + ".json"), book)
                        book["pending"] = None
                        _json(journal, book)
                    raise
                if reply["world"] != world or reply["transaction_id"] != entry["transaction_id"]:
                    raise ValueError("Unexpected transaction acknowledgement")
            if pending["requests"]:
                current = _state(exchange, world)
            updated = _projection(raw, doc, flags, source, slot, current)
            original_manifest = working.parent / "original.json"
            if (action == "pull" and book["baseline"] is None and updated != raw and original_manifest.is_file()
                    and _read(original_manifest).get(path.name) != _sha(raw)):
                _retain(journal, raw)
                book["pending"] = None
                _json(journal, book)
                raise ValueError("Untracked progression differs from the verified import; recovery copy retained")
            pending.update(after=_sha(updated), state=current)
            _json(journal, book)
        state = pending["state"]
        if source["source_sha256"] != pending["after"]:
            if source["source_sha256"] != pending["before"]:
                raise ValueError("Working copy differs from both journaled versions")
            # Re-read the untouched input because projection can update the decoded document.
            path, raw, doc, flags, source = _source(working, slot)
            updated = _projection(raw, doc, flags, source, slot, state)
            if _sha(updated) != pending["after"] or _sha(path.read_bytes()) != pending["before"]:
                raise ValueError("Working copy changed during projection")
            _retain(journal, raw)
            _write(path, updated)
        if _sha(path.read_bytes()) != pending["after"]:
            raise ValueError("Working copy verification failed")
        book.update(baseline=state, pending=None)
        _json(journal, book)
        return state
