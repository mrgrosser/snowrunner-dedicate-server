"""Report the game and computer-use helper session and integrity levels (Windows)."""
import csv
import ctypes
from ctypes import wintypes as wt
import os
import subprocess
import sys


def integrity(pid):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    security = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel.OpenProcess.argtypes = (wt.DWORD, wt.BOOL, wt.DWORD)
    kernel.OpenProcess.restype = wt.HANDLE
    kernel.CloseHandle.argtypes = (wt.HANDLE,)
    security.OpenProcessToken.argtypes = (wt.HANDLE, wt.DWORD, ctypes.POINTER(wt.HANDLE))
    security.GetTokenInformation.argtypes = (wt.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                             wt.DWORD, ctypes.POINTER(wt.DWORD))
    security.GetSidSubAuthorityCount.argtypes = (ctypes.c_void_p,)
    security.GetSidSubAuthorityCount.restype = ctypes.POINTER(ctypes.c_ubyte)
    security.GetSidSubAuthority.argtypes = (ctypes.c_void_p, wt.DWORD)
    security.GetSidSubAuthority.restype = ctypes.POINTER(wt.DWORD)
    process = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not process:
        raise ctypes.WinError(ctypes.get_last_error())
    token = wt.HANDLE()
    try:
        if not security.OpenProcessToken(process, 0x8, ctypes.byref(token)):  # TOKEN_QUERY
            raise ctypes.WinError(ctypes.get_last_error())
        length = wt.DWORD()
        security.GetTokenInformation(token, 25, None, 0, ctypes.byref(length))  # TokenIntegrityLevel
        if ctypes.get_last_error() != 122 or not length.value:
            raise ctypes.WinError(ctypes.get_last_error())
        label = ctypes.create_string_buffer(length.value)
        if not security.GetTokenInformation(token, 25, label, len(label), ctypes.byref(length)):
            raise ctypes.WinError(ctypes.get_last_error())
        sid = ctypes.c_void_p.from_buffer(label).value
        count = security.GetSidSubAuthorityCount(sid).contents.value
        return security.GetSidSubAuthority(sid, count - 1).contents.value
    finally:
        if token:
            kernel.CloseHandle(token)
        kernel.CloseHandle(process)


def main():
    if os.name != "nt":
        sys.exit("This diagnostic requires Windows.")
    for name in ("SnowRunner.exe", "codex-computer-use.exe"):
        listing = subprocess.check_output(["tasklist", "/FO", "CSV", "/NH", "/FI",
                                           f"IMAGENAME eq {name}"], encoding="oem")
        found = False
        for row in csv.reader(listing.splitlines()):
            if len(row) < 4 or row[0].lower() != name.lower():
                continue
            found = True
            try:
                rid = integrity(int(row[1]))
            except OSError as exc:
                print(f"{name} session={row[3]} integrity unavailable ({exc.winerror})")
                continue
            print(f"{name} session={row[3]} integrity_rid=0x{rid:x}")
        if not found:
            print(f"{name} absent")


if __name__ == "__main__":
    main()
