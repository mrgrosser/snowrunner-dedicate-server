"""Read-only adapter from the live development yard to YardReceiver.poll()."""
import hashlib
import math
from pathlib import Path
import time

from client import replica_binding
from client.yard_receiver import BUILD, ENTITY, LEVEL, YardBinding
from server.level_session import serve


SDK_LEVEL = "mod_level_sr_center_yard"


def process_binary(process):
    import ctypes
    from ctypes import wintypes as wt
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    query = kernel.QueryFullProcessImageNameW
    query.argtypes = (wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD))
    path = ctypes.create_unicode_buffer(32768)
    length = wt.DWORD(len(path))
    if not query(process.h, 0, path, ctypes.byref(length)):
        raise ctypes.WinError(ctypes.get_last_error())
    return Path(path.value)


class LiveYardBinding:
    def __init__(self, nonce, reader, rtti, origin_m):
        with process_binary(reader.P).open("rb") as exe:
            if hashlib.file_digest(exe, "sha256").hexdigest() != replica_binding.BUILD:
                raise RuntimeError("Unverified retail executable")
        self._alive = reader.P.alive
        self._sample = replica_binding.bind_yard_pair(reader, rtti, origin_m)
        self._nonce = nonce
        self._invalid = False
        self._level_seen = None
        player, _ = self._sample()
        if math.dist(player, (4.349, 20.564, 0.993)) > 0.25:
            raise RuntimeError("The player truck is outside its surveyed yard placement")
        self._player_start = player

    def __call__(self):
        if self._invalid:
            raise RuntimeError("This live yard binding has been invalidated")
        try:
            if not self._alive():
                raise RuntimeError("The original game process exited")
            self._sample()
            if self._level_seen is None or time.monotonic() - self._level_seen >= 1:
                if not serve(37621, expect_level=SDK_LEVEL, seconds=8, reject_other_level=True):
                    raise RuntimeError("No fresh SDK report for the centred yard")
                self._level_seen = time.monotonic()
            player, replica = self._sample()
            if math.dist(player, self._player_start) > 0.05:
                raise RuntimeError("The player truck moved")
            return YardBinding(self._nonce, LEVEL, ENTITY, BUILD, tuple(round(v * 1000) for v in replica))
        except (RuntimeError, OSError):
            self._invalid = True
            raise
