"""Local, reversible lease of one existing Steam save slot for a managed campaign."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import tempfile

from inspect_saves import campaign_data


def _stem(slot):
    if type(slot) is not int or not 1 <= slot <= 4:
        raise ValueError("Select a slot from 1 through 4")
    return "CompleteSave" + (str(slot - 1) if slot > 1 else "")


def _sidecar(name, slot):
    # Map and fog are unprefixed for slot 1; account-wide configuration lives
    # beside them. Numbered sidecars of later slots may also contain opaque data.
    if slot == 1:
        return re.fullmatch(r"(?:sts|fog)_[a-zA-Z0-9_-]+\.cfg", name) is not None
    return name.startswith(str(slot - 1) + "_")


def _plain(path):
    attrs = path.lstat()
    if path.is_symlink() or getattr(attrs, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("Linked files or directories are unsupported")
    return attrs


def _files(folder, slot):
    if not stat.S_ISDIR(_plain(folder).st_mode):
        raise ValueError("Expected a real directory")
    campaign = _stem(slot) + ".cfg"
    result = {}
    for p in folder.iterdir():
        name = p.name
        if name.casefold() != campaign.casefold() and not _sidecar(name.lower(), slot):
            continue
        if (not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,239}", name)
                or name.endswith(".") or not stat.S_ISREG(_plain(p).st_mode)):
            raise ValueError("Unexpected slot entry")
        if ((name.casefold() == campaign.casefold() and name != campaign)
                or not _sidecar(name, slot) and name != campaign):
            raise ValueError("Unexpected slot filename case")
        result[name] = p
    if len(result) != len({n.casefold() for n in result}):
        raise ValueError("Ambiguous slot filenames")
    return result


def _level(folder, slot):
    p = folder / (_stem(slot) + ".cfg")
    save = campaign_data(p, p.read_bytes())
    level = save["lastLoadedLevel"]
    if type(save.get("saveId")) is not int or save["saveId"] != slot:
        raise ValueError("Campaign saveId differs from its slot")
    if not isinstance(level, str) or not level or not isinstance(save.get("persistentProfileData"), dict):
        raise ValueError("Missing campaign map or profile")
    return level


def scan(remote):
    """Describe the file-level evidence for each slot. Retail card visibility is independent."""
    rows = []
    for slot in range(1, 5):
        row = dict(slot=slot, state="empty", level=None, reason=None)
        try:
            files = _files(remote, slot)
            if files:
                if _stem(slot) + ".cfg" not in files:
                    raise ValueError("Slot sidecars exist without a campaign")
                row.update(state="occupied", level=_level(remote, slot))
        except (KeyError, TypeError, OSError, ValueError) as exc:
            row.update(state="inconsistent", reason=str(exc))
        rows.append(row)
    return rows


def _digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _write(path, data):
    """Publish a closed, flushed temporary file on the same filesystem."""
    staging = path.parent
    if staging.name == "remote" and staging.parent.name == "1465360":
        staging = staging.parent
    with tempfile.NamedTemporaryFile(dir=staging, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _json(path, data):
    _write(path, json.dumps(data, sort_keys=True).encode())


def _read(path):
    _plain(path)
    return json.loads(path.read_bytes())


def _scope(vault, remote, slot):
    _stem(slot)
    _plain(remote)
    remote = remote.resolve(strict=True)
    vault = vault.resolve()
    if remote.name != "remote" or remote.parent.name != "1465360":
        raise ValueError("Expected a SnowRunner 1465360/remote directory")
    if vault.is_relative_to(remote.parent) or remote.is_relative_to(vault):
        raise ValueError("Keep the private vault separate from Steam storage")
    key = hashlib.sha256(os.path.normcase(str(remote)).encode()).hexdigest()
    folder = vault / key / str(slot)
    if os.name == "nt":
        # Enrollment/slot keys and full blob hashes can exceed legacy MAX_PATH.
        value = str(folder)
        if value.startswith("\\\\") and not value.startswith("\\\\?\\"):
            folder = Path("\\\\?\\UNC\\" + value[2:])
        elif not value.startswith("\\\\?\\"):
            folder = Path("\\\\?\\" + value)
    return folder, remote


@contextmanager
def _lock(remote, slot):
    # Shared between enrollments and vaults. OS releases the lock after a crash.
    key = hashlib.sha256(os.path.normcase(str(remote)).encode()).hexdigest()
    locks = Path(tempfile.gettempdir()) / "SnowRunnerManagedSlotLocks"
    locks.mkdir(exist_ok=True)
    with (locks / f"{key}-{slot}.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def _lease_path(remote, slot):
    # Durable across vaults and reboots, outside the cloud-managed remote tree.
    return remote.parent / f".snowrunner-managed-slot-{slot}.json"


def _owner(folder):
    return hashlib.sha256(os.path.normcase(str(folder)).encode()).hexdigest()


_UNSPECIFIED = object()


def launch_slot(remote, *, ticket=_UNSPECIFIED):
    """Return the one fully mounted slot, or None. Block all partial transitions."""
    from managed_steam_guard import require_cloud_off
    try:
        remote = remote.resolve(strict=True)
    except FileNotFoundError:
        # Steam can start before a new account has a save directory. Lease
        # records live in its parent and must still block an interrupted mount.
        if (ticket not in (_UNSPECIFIED, None) or
                any(os.path.lexists(_lease_path(remote, s)) for s in range(1, 5))):
            raise ValueError("Restore the managed campaign before launching with a missing save directory")
        return None
    active = []
    for slot in range(1, 5):
        with _lock(remote, slot):
            path = _lease_path(remote, slot)
            if not os.path.lexists(path):
                continue
            lease = _read(path)
            if lease.get("phase") != "mounted":
                raise ValueError("Finish the interrupted slot transaction before launching")
            if ticket is not _UNSPECIFIED and lease.get("ticket") != ticket:
                raise ValueError("The active gameplay ticket differs from the mounted slot")
            active.append(slot)
    if len(active) > 1:
        raise ValueError("Restore other managed slots before launching")
    if active:
        require_cloud_off(remote)
        return active[0]
    if ticket is not _UNSPECIFIED and ticket is not None:
        raise ValueError("The active gameplay ticket has no mounted slot")
    return None


def _lease(folder, remote, slot):
    path = _lease_path(remote, slot)
    if not os.path.lexists(path):
        return None
    lease = _read(path)
    if lease["owner"] != _owner(folder):
        raise ValueError("Another managed campaign owns this slot")
    return lease


def status(vault, remote, slot):
    folder, remote = _scope(vault, remote, slot)
    with _lock(remote, slot):
        path = _lease_path(remote, slot)
        if path.exists():
            lease = _read(path)
            return lease["phase"] if lease["owner"] == _owner(folder) else "other-owner"
        return "detached" if (folder / "original.json").exists() else "new"


def _hashes(folder, slot):
    return {name: _digest(p) for name, p in _files(folder, slot).items()}


def _store_files(folder, files):
    manifest = {}
    for name, p in files.items():
        raw = p.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        dest = folder / "blobs" / digest
        if not dest.exists():
            _write(dest, raw)
        if _digest(dest) != digest:
            raise ValueError("A stored slot backup failed integrity verification")
        manifest[name] = digest
    return manifest


def _store(folder, source, slot):
    """Copy native files by content, then verify a second traversal of the source."""
    manifest = _store_files(folder, _files(source, slot))
    if manifest != _hashes(source, slot):
        raise ValueError("Source files changed while making a verified copy")
    return manifest


_ACCOUNT_FILES = ("CommonSslSave.cfg", "GameVersionSave.cfg", "user_profile.cfg", "user_social_data.cfg")


def _account_files(remote):
    files = {}
    for name in _ACCOUNT_FILES:
        path = remote / name
        if os.path.lexists(path):
            if not stat.S_ISREG(_plain(path).st_mode):
                raise ValueError("Unexpected account-wide save entry")
            files[name] = path
    return files


def _account_snapshot(folder, remote):
    manifest = _store_files(folder, _account_files(remote))
    if manifest != {name: _digest(p) for name, p in _account_files(remote).items()}:
        raise ValueError("Account-wide saves changed during capture")
    return manifest


def _account_start(folder, remote=None):
    # An older active lease has no trustworthy pre-mount observation.
    baseline = None if remote is None else _account_snapshot(folder, remote)
    history = folder / "account-files"
    history.mkdir(exist_ok=True)
    run = secrets.token_hex(16)
    (history / run).mkdir()
    _json(history / run / "before.json", baseline)
    return run


def _account_result(folder, remote, run):
    result = dict(status="baseline_unavailable", changed=[], added=[], removed=[])
    if run is None:
        return result
    if not isinstance(run, str) or not re.fullmatch(r"[0-9a-f]{32}", run):
        raise ValueError("Invalid account-wide save history reference")
    history = folder / "account-files" / run
    before = _read(history / "before.json")
    after = _account_snapshot(folder, remote)
    if before is not None:
        result["changed"] = sorted(n for n in before.keys() & after.keys() if before[n] != after[n])
        result["added"] = sorted(after.keys() - before.keys())
        result["removed"] = sorted(before.keys() - after.keys())
        result["status"] = "changed" if result["changed"] or result["added"] or result["removed"] else "unchanged"
    # An interrupted restore can be retried after another account-level write.
    # Retain each distinct post-lease observation and the bytes behind its hashes.
    observed = hashlib.sha256(json.dumps(after, sort_keys=True).encode()).hexdigest()
    _json(history / ("after-" + observed + ".json"), dict(files=after, result=result))
    _json(folder / "account-latest.json", run)
    return result


def _apply(folder, target, slot, before, after):
    """Repeatable unit of recovery. Only complete old/new bytes are accepted."""
    expected = set(before) | set(after)
    present = _hashes(target, slot)
    if set(present) - expected:
        raise ValueError("Unrecognized files appeared in the selected slot")
    for name in expected:
        if (not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,239}", name)
                or name.endswith(".") or (name != _stem(slot) + ".cfg" and not _sidecar(name, slot))):
            raise ValueError("Invalid filename in the slot journal")
        if present.get(name) not in (before.get(name), after.get(name)):
            raise ValueError("Slot content differs from both journalled versions")
    # Validate ALL target backups before touching the first destination file.
    for digest in set(after.values()):
        if (not isinstance(digest, str) or not re.fullmatch("[a-f0-9]{64}", digest)
                or _digest(folder / "blobs" / digest) != digest):
            raise ValueError("Slot backup is missing or corrupt")
    for name in sorted(expected, key=lambda n: (n == _stem(slot) + ".cfg", n)):
        old, new = present.get(name), after.get(name)
        if old == new:
            continue
        p = target / name
        if (_digest(p) if os.path.lexists(p) else None) != old:
            raise ValueError("File changed during slot transition")
        if new is None:
            p.unlink()
        else:
            raw = (folder / "blobs" / new).read_bytes()
            if hashlib.sha256(raw).hexdigest() != new:
                raise ValueError("Backup changed during slot transition")
            _write(p, raw)
    if _hashes(target, slot) != after:
        raise ValueError("Slot transition failed verification")


def import_slot(vault, remote, slot):
    """Import an existing campaign to a separate working directory. Never changes the source."""
    folder, remote = _scope(vault, remote, slot)
    with _lock(remote, slot):
        if _lease(folder, remote, slot):
            raise ValueError("Restore the personal campaign before importing")
        if scan(remote)[slot-1]["state"] != "occupied":
            raise ValueError("Select an occupied, consistent source slot")
        manifest = folder / "original.json"
        if manifest.exists():
            original = _read(manifest)
            if original != _hashes(remote, slot):
                raise ValueError("Personal campaign changed since import; select a new import vault")
            return folder / "working"
        folder.parent.mkdir(parents=True, exist_ok=True)
        # A temporary import cannot become an authorized mount after a crash.
        tmp = Path(tempfile.mkdtemp(dir=folder.parent))
        try:
            (tmp / "blobs").mkdir()
            (tmp / "working").mkdir()
            original = _store(tmp, remote, slot)
            _apply(tmp, tmp / "working", slot, {}, original)
            _level(tmp / "working", slot)
            _json(tmp / "original.json", original)
            tmp.rename(folder)
        finally:
            if tmp.exists():
                shutil.rmtree(tmp)
        return folder / "working"


def working_dir(vault, remote, slot):
    folder, _ = _scope(vault, remote, slot)
    if not (folder / "original.json").is_file():
        raise ValueError("Import the slot before opening the working copy")
    return folder / "working"


@contextmanager
def edit_working(vault, remote, slot):
    folder, remote = _scope(vault, remote, slot)
    with _lock(remote, slot):
        if _lease(folder, remote, slot):
            raise ValueError("Restore the slot before editing its detached working copy")
        yield working_dir(vault, remote, slot)


@contextmanager
def _offline_guard(remote):
    from managed_steam_guard import exclude_steam_and_game
    with exclude_steam_and_game(remote):
        yield


def mount(vault, remote, slot, confirmation, *, ticket=None):
    """Temporarily materialize the managed campaign in its explicitly chosen slot."""
    if confirmation != f"MOUNT {slot}":
        raise ValueError(f"Explicit authorization requires MOUNT {slot}")
    if ticket is not None and (not isinstance(ticket, str) or not re.fullmatch("[0-9a-f]{32}", ticket)):
        raise ValueError("Invalid managed gameplay ticket")
    folder, remote = _scope(vault, remote, slot)
    with _lock(remote, slot), _offline_guard(remote):
        lease = _lease(folder, remote, slot)
        if lease is None:
            original = _read(folder / "original.json")
            if original != _hashes(remote, slot):
                raise ValueError("The personal campaign changed since import")
            # Revalidate every original blob before replacing the live copy.
            _apply(folder, remote, slot, original, original)
            _level(folder / "working", slot)
            managed = _store(folder, folder / "working", slot)
            if ticket is not None:
                book = _read(folder / "canonical-sync.json")
                approved = book.get("mount") or {}
                if approved.get("ticket") != ticket or approved.get("manifest") != managed:
                    raise ValueError("Managed files or gameplay ticket changed after server preparation")
            mtimes = {name:p.stat().st_mtime_ns for name,p in _files(remote,slot).items()}
            lease = dict(phase="mounting", owner=_owner(folder), managed=managed, original_mtimes=mtimes)
            lease["account_history"] = _account_start(folder, remote)
            if ticket is not None:
                lease["ticket"] = ticket
            _json(_lease_path(remote, slot), lease)
        elif ticket != lease.get("ticket"):
            raise ValueError("This slot was mounted with a different gameplay ticket")
        if lease["phase"] == "mounted":
            return
        if lease["phase"] != "mounting":
            raise ValueError("Finish restoring the personal campaign first")
        _apply(folder, remote, slot, _read(folder / "original.json"), lease["managed"])
        _json(_lease_path(remote, slot), dict(lease, phase="mounted"))


def restore(vault, remote, slot, confirmation):
    """Capture gameplay in the detached working copy, then restore the personal bytes."""
    if confirmation != f"RESTORE {slot}":
        raise ValueError(f"Explicit authorization requires RESTORE {slot}")
    folder, remote = _scope(vault, remote, slot)
    with _lock(remote, slot), _offline_guard(remote):
        lease = _lease(folder, remote, slot)
        original = _read(folder / "original.json")
        if lease is None:
            if _hashes(remote, slot) != original:
                raise ValueError("No active lease; the personal slot has since changed")
            latest = folder / "account-latest.json"
            return _account_result(folder, remote, _read(latest) if latest.is_file() else None)
        if "account_history" not in lease:
            lease["account_history"] = _account_start(folder)
            _json(_lease_path(remote, slot), lease)
        if lease["phase"] == "mounted":
            captured = _store(folder, remote, slot)
            # Preserve even a damaged game-authored save before giving the slot back.
            lease = dict(lease, phase="restoring", captured=captured)
            _json(_lease_path(remote, slot), lease)
        if lease["phase"] == "restoring":
            _apply(folder, folder / "working", slot, lease["managed"], lease["captured"])
            _apply(folder, remote, slot, lease["captured"], original)
        elif lease["phase"] == "mounting":
            # Restore partial mounts without letting a subsequent mount resume halfway.
            lease = dict(lease, phase="canceling")
            _json(_lease_path(remote, slot), lease)
            _apply(folder, remote, slot, lease["managed"], original)
        elif lease["phase"] == "canceling":
            _apply(folder, remote, slot, lease["managed"], original)
        else:
            raise ValueError("Unrecognized working-copy transaction phase")
        for name in original:
            p = remote / name
            mtime = lease["original_mtimes"][name]
            if p.stat().st_mtime_ns != mtime:
                os.utime(p, ns=(p.stat().st_atime_ns, mtime))
        if lease["phase"] == "restoring" and lease.get("ticket") is not None:
            receipt = {k: lease[k] for k in ("ticket", "managed", "captured")}
            _json(folder / "canonical-gameplay.json", receipt)
        result = _account_result(folder, remote, lease["account_history"])
        _lease_path(remote, slot).unlink()
        return result
