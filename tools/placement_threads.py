"""Bounded process-scoped control-context sampling for the stock placement observer."""
import ctypes as c
from ctypes import wintypes as w


class ThreadEntry(c.Structure):
    # x64 Windows SDK PSS_THREAD_ENTRY, used with PSS_WALK_THREADS.
    _fields_ = [
        ("exit_status", w.DWORD), ("teb", c.c_void_p), ("process_id", w.DWORD),
        ("thread_id", w.DWORD), ("affinity", c.c_size_t), ("priority", c.c_int),
        ("base_priority", c.c_int), ("last_syscall_argument", c.c_void_p),
        ("last_syscall", w.WORD), ("created", w.FILETIME), ("exited", w.FILETIME),
        ("kernel_time", w.FILETIME), ("user_time", w.FILETIME), ("start", c.c_void_p),
        ("captured", w.FILETIME), ("flags", w.DWORD), ("suspend_count", w.WORD),
        ("context_size", w.WORD), ("context", c.c_void_p),
    ]


class ThreadSampler:
    def __init__(self, process, image_base, image_size):
        if c.sizeof(c.c_void_p) != 8:
            raise ValueError("Thread sampling requires x64 Python")
        self.process = process
        self.image_base = image_base
        self.image_size = image_size
        self.aliases = {}
        self.window_threads = set()
        user = c.WinDLL("user32", use_last_error=True)
        user.GetWindowThreadProcessId.argtypes = [w.HWND, c.POINTER(w.DWORD)]
        user.IsWindowVisible.argtypes = [w.HWND]
        callback = c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)

        @callback
        def visit(hwnd, unused):
            pid = w.DWORD()
            tid = user.GetWindowThreadProcessId(hwnd, c.byref(pid))
            if pid.value == process.pid and user.IsWindowVisible(hwnd):
                self.window_threads.add(tid)
            return True

        user.EnumWindows(visit, 0)
        api = c.WinDLL("kernel32", use_last_error=True)

        def bind(name, arguments):
            function = getattr(api, name)
            function.argtypes = arguments
            function.restype = w.DWORD
            return function

        self.capture = bind("PssCaptureSnapshot", [w.HANDLE, w.DWORD, w.DWORD, c.POINTER(w.HANDLE)])
        self.free = bind("PssFreeSnapshot", [w.HANDLE, w.HANDLE])
        self.marker = bind("PssWalkMarkerCreate", [c.c_void_p, c.POINTER(w.HANDLE)])
        self.walk = bind("PssWalkSnapshot", [w.HANDLE, c.c_int, w.HANDLE, c.c_void_p, w.DWORD])
        self.close_marker = bind("PssWalkMarkerFree", [w.HANDLE])

    def sample(self):
        snapshot = w.HANDLE()
        # THREADS + THREAD_CONTEXT; AMD64 CONTEXT_CONTROL. No handle, VA, stack or heap capture.
        status = self.capture(self.process.h, 0x180, 0x100001, c.byref(snapshot))
        if status:
            raise OSError(status, "Windows could not sample thread context with query/read access")
        try:
            cursor = w.HANDLE()
            status = self.marker(None, c.byref(cursor))
            if status:
                raise OSError(status, "Cannot create snapshot walk marker")
            try:
                active = []
                count = 0
                while True:
                    row = ThreadEntry()
                    status = self.walk(snapshot, 3, cursor, c.byref(row), c.sizeof(row))
                    if status == 259:  # ERROR_NO_MORE_ITEMS
                        break
                    if status:
                        raise OSError(status, "Cannot walk thread snapshot")
                    if row.process_id != self.process.pid or row.context_size < 256 or not row.context:
                        continue
                    count += 1
                    # Only inspect RIP. Never retain register values, PCs, or OS thread IDs.
                    ip = c.c_uint64.from_address(row.context + 248).value
                    if self.image_base <= ip < self.image_base + self.image_size:
                        label = self.aliases.setdefault(row.thread_id, len(self.aliases) + 1)
                        active.append({"thread": label, "window_owner": row.thread_id in self.window_threads})
                return {"contexts": count, "in_game_image": active}
            finally:
                self.close_marker(cursor)
        finally:
            self.free(w.HANDLE(-1), snapshot)  # Snapshot object resides in this observer process.
